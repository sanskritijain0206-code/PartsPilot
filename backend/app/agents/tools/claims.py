"""
README claim extraction and evidence-based verification.

A claim is something concrete the README says about the project: a feature, a setup step,
a hardware part or a result (for example "all tests pass"). Each claim is checked against
evidence: code search results, files that exist, and real build/test logs from the sandbox.
"""

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.agents.llm import LLMClient
from app.agents.tools.repo import read_text, search_code

STOPWORDS = set(
    """a an the and or but if then else for to of in on at by with from into over under this that these those it its
    is are was were be been being has have had do does did can could should would will may might must shall
    you your we our they their he she his her them us i me my mine project repo repository code app application
    using use uses used simple easy fast also very more most other some any all each every one two three
    support supports supported provide provides allows allow feature features include includes including
    based built build run runs running make makes made work works working via etc just like new get set""".split()
)
FEATURE_HEADINGS = re.compile(r"feature|capabilit|what (it|this) (does|can)|highlight|functionalit|overview|key", re.I)
SETUP_HEADINGS = re.compile(r"install|setup|set up|getting started|usage|how to (run|use)|build|quick ?start|running", re.I)
HARDWARE_HEADINGS = re.compile(r"hardware|component|parts|bill of materials|\bbom\b|wiring|circuit|pin", re.I)
RESULT_PATTERNS = re.compile(r"(all )?tests? (pass|passing)|100% (test )?coverage|fully tested|unit tested|test suite", re.I)


@dataclass
class Claim:
    id: str
    text: str
    kind: str  # feature | setup | hardware | result
    terms: List[str] = field(default_factory=list)
    command: Optional[str] = None


@dataclass
class ClaimCheck:
    claim: Claim
    status: str  # supported | unsupported | unclear
    classification: str  # VERIFIED | SUGGESTED
    reason: str
    evidence: str
    severity: str = "MEDIUM"
    file_path: Optional[str] = None
    line_number: Optional[int] = None
    rounds: int = 1


# --------------------------------------------------------------------------- extraction


def _clean(line: str) -> str:
    line = re.sub(r"^\s*([-*+]|\d+[.)])\s+", "", line)
    line = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)  # links -> text
    line = re.sub(r"\*{1,3}", "", line)  # bold/italic markers
    line = re.sub(r"(?<![\w`])_{1,2}(?=\w)|(?<=\w)_{1,2}(?![\w`])", "", line)  # _emphasis_ but keep snake_case
    return line.strip()


def extract_terms(text: str, limit: int = 5) -> List[str]:
    """Picks searchable terms: `code spans`, identifiers, then distinctive words."""
    terms: List[str] = []
    for span in re.findall(r"`([^`]{2,60})`", text):
        span = span.strip()
        if " " not in span:
            terms.append(span.strip("()"))
    for ident in re.findall(r"\b([A-Za-z]+(?:_[A-Za-z0-9]+)+|[a-z]+[A-Z][A-Za-z0-9]+|[A-Z][a-z]+[A-Z][A-Za-z0-9]+)\b", text):
        terms.append(ident)
    for part in re.findall(r"\b([A-Z]{2,}[0-9]*[A-Z0-9-]*|[A-Za-z]+[0-9]{2,}[A-Za-z0-9-]*)\b", text):
        if part.upper() not in {"README", "API", "USB", "LED", "CSV", "PDF", "JSON", "HTTP", "HTTPS"}:
            terms.append(part)
    # Unicode-aware so accented words ("círculo") stay whole
    words = [w for w in re.findall(r"[^\W\d_][^\W\d_-]{3,}", text) if w.lower() not in STOPWORDS]
    words.sort(key=lambda w: -len(w))
    terms.extend(words)
    seen, out = set(), []
    for t in terms:
        key = t.lower()
        if key not in seen and len(t) >= 3:
            seen.add(key)
            out.append(t)
        if len(out) >= limit:
            break
    return out


def heuristic_extract_claims(readme: str, max_claims: int = 20) -> List[Claim]:
    claims: List[Claim] = []
    section = ""
    in_code = False
    code_lang_ok = False
    for raw in readme.splitlines():
        line = raw.rstrip()
        if line.strip().startswith("```"):
            in_code = not in_code
            code_lang_ok = in_code and line.strip()[3:].strip().lower() in {"", "bash", "sh", "shell", "console", "cmd", "powershell"}
            continue
        if in_code:
            cmd = line.strip().lstrip("$ ").strip()
            if code_lang_ok and cmd and not cmd.startswith("#") and SETUP_HEADINGS.search(section or "setup"):
                claims.append(Claim(id="", text=f"Setup step: {cmd}", kind="setup", command=cmd, terms=[]))
            continue
        heading = re.match(r"^\s{0,3}#{1,6}\s+(.*)", line)
        if heading:
            section = heading.group(1)
            continue
        is_bullet = re.match(r"^\s*([-*+]|\d+[.)])\s+\S", line)
        text = _clean(line)
        if not text or len(text) < 8:
            continue
        if RESULT_PATTERNS.search(text):
            claims.append(Claim(id="", text=text, kind="result", terms=[]))
        elif is_bullet and FEATURE_HEADINGS.search(section):
            claims.append(Claim(id="", text=text, kind="feature", terms=extract_terms(text)))
        elif is_bullet and HARDWARE_HEADINGS.search(section):
            claims.append(Claim(id="", text=text, kind="hardware", terms=extract_terms(text, 3)))
        elif is_bullet and not section:
            claims.append(Claim(id="", text=text, kind="feature", terms=extract_terms(text)))

    # Fallback for READMEs whose headings aren't in English (or have no headings we recognise):
    # treat bullet points outside setup/hardware sections as feature claims, so they still get checked.
    if not any(c.kind == "feature" for c in claims):
        section = ""
        for raw in readme.splitlines():
            heading = re.match(r"^\s{0,3}#{1,6}\s+(.*)", raw)
            if heading:
                section = heading.group(1)
                continue
            if re.match(r"^\s*([-*+]|\d+[.)])\s+\S", raw) and not (
                SETUP_HEADINGS.search(section) or HARDWARE_HEADINGS.search(section)
            ):
                text = _clean(raw)
                if len(text) >= 8:
                    claims.append(Claim(id="", text=text, kind="feature", terms=extract_terms(text)))

    # Deduplicate and number
    unique: List[Claim] = []
    seen = set()
    for c in claims:
        key = (c.kind, c.text.lower())
        if key in seen:
            continue
        seen.add(key)
        unique.append(c)
    unique = unique[:max_claims]
    for i, c in enumerate(unique, start=1):
        c.id = f"C{i}"
    return unique


CLAIM_SYSTEM = (
    "You are PartsPilot, an assistant that reviews student hardware/software project repositories. "
    "You extract only concrete, checkable claims from README files. Respond with JSON only."
)


def llm_extract_claims(llm: LLMClient, readme: str, max_claims: int = 20) -> Optional[List[Claim]]:
    prompt = f"""Extract the concrete claims this README makes about the project.
Kinds:
- "feature": something the code supposedly does (e.g. "logs temperature to an SD card")
- "setup": an install/build/run command the reader is told to run (put the exact command in "command")
- "hardware": a physical part or pin the project uses
- "result": a claim about results, tests or performance (e.g. "all tests pass")
For each claim give 1-5 short "terms" to search for in source code (function names, library names, identifiers, distinctive words).
Skip vague marketing text. At most {max_claims} claims.
Return JSON: {{"claims": [{{"text": str, "kind": str, "terms": [str], "command": str|null}}]}}

README:
<<<
{readme[:12000]}
>>>"""
    data = llm.generate_json(CLAIM_SYSTEM, prompt)
    if not isinstance(data, dict) or not isinstance(data.get("claims"), list):
        return None
    claims = []
    for i, item in enumerate(data["claims"][:max_claims], start=1):
        if not isinstance(item, dict) or not item.get("text"):
            continue
        kind = str(item.get("kind", "feature")).lower()
        if kind not in {"feature", "setup", "hardware", "result"}:
            kind = "feature"
        terms = [str(t)[:60] for t in (item.get("terms") or []) if str(t).strip()][:5]
        claims.append(
            Claim(id=f"C{i}", text=str(item["text"])[:400], kind=kind, terms=terms, command=item.get("command") or None)
        )
    return claims


# --------------------------------------------------------------------------- verification


def _format_hits(results) -> str:
    parts = []
    for r in results:
        if r.hits:
            locs = "; ".join(f"{h.file}:{h.line} `{h.text[:80]}`" for h in r.hits[:3])
            parts.append(f"'{r.term}': {len(r.hits)} match(es) - {locs}")
        else:
            parts.append(f"'{r.term}': 0 matches")
    scanned = results[0].files_scanned if results else 0
    return f"Code search over {scanned} source files. " + " | ".join(parts)


def check_setup_claim(claim: Claim, root: Path) -> Optional[ClaimCheck]:
    """Checks that files and scripts referenced by a README command actually exist."""
    cmd = (claim.command or claim.text.replace("Setup step:", "")).strip()
    missing: List[str] = []

    for req in re.findall(r"-r\s+([\w./-]+\.txt)", cmd):
        if not (root / req).is_file():
            missing.append(req)
    script = re.match(r"^(?:python3?|py)\s+(?!-)([\w./-]+\.py)", cmd)
    if script and not (root / script.group(1)).is_file():
        missing.append(script.group(1))
    node_script = re.match(r"^node\s+([\w./-]+\.(?:js|mjs|cjs))", cmd)
    if node_script and not (root / node_script.group(1)).is_file():
        missing.append(node_script.group(1))
    npm_run = re.match(r"^npm run\s+([\w:-]+)", cmd)
    if npm_run:
        pkg = root / "package.json"
        scripts = {}
        if pkg.is_file():
            try:
                scripts = json.loads(read_text(pkg) or "{}").get("scripts", {}) or {}
            except (json.JSONDecodeError, AttributeError):
                scripts = {}
        if npm_run.group(1) not in scripts:
            missing.append(f'npm script "{npm_run.group(1)}" in package.json')
    if re.match(r"^npm (install|ci|test|start)\b", cmd) and not (root / "package.json").is_file():
        missing.append("package.json")
    make = re.match(r"^make\s+([\w-]+)", cmd)
    if make:
        mk = root / "Makefile"
        text = (read_text(mk) or "") if mk.is_file() else ""
        if not mk.is_file():
            missing.append("Makefile")
        elif not re.search(rf"^{re.escape(make.group(1))}\s*:", text, re.M):
            missing.append(f'Makefile target "{make.group(1)}"')
    if re.match(r"^pio\b|^platformio\b", cmd) and not (root / "platformio.ini").is_file():
        missing.append("platformio.ini")

    if not missing:
        return None
    return ClaimCheck(
        claim=claim,
        status="unsupported",
        classification="VERIFIED",
        reason=f"The README tells readers to run `{cmd}`, but {', '.join(missing)} does not exist in the repository.",
        evidence=f"Checked the repository tree for: {', '.join(missing)} - not found.",
        severity="HIGH",
    )


def check_result_claim(claim: Claim, test_status: str, test_log: str) -> Optional[ClaimCheck]:
    text = claim.text.lower()
    if "test" not in text:
        return None
    if test_status == "FAILED":
        return ClaimCheck(
            claim=claim,
            status="unsupported",
            classification="VERIFIED",
            reason="The README says the tests pass, but the test run in the sandbox failed.",
            evidence=(test_log or "")[-1500:],
            severity="HIGH",
        )
    if test_status == "NO_TESTS":
        return ClaimCheck(
            claim=claim,
            status="unsupported",
            classification="VERIFIED",
            reason="The README talks about tests, but no runnable tests were found in the repository.",
            evidence="Test discovery found no test files or test cases.",
            severity="MEDIUM",
        )
    return None


VERIFY_SYSTEM = (
    "You are PartsPilot, a careful reviewer. You judge whether a README claim is backed by evidence from code search. "
    "Never guess: if the evidence is not enough, answer 'unclear' and suggest better search terms. Respond with JSON only."
)


def _llm_judge(llm: LLMClient, claim: Claim, evidence: str) -> Optional[Dict[str, Any]]:
    prompt = f"""README claim ({claim.kind}): "{claim.text}"

Evidence gathered by tools:
{evidence[:6000]}

Decide whether the repository's code implements this claim.
- "supported": evidence clearly shows it is implemented
- "unsupported": the searched identifiers are absent or the code clearly does something else
- "unclear": not enough evidence either way
Return JSON: {{"status": "supported|unsupported|unclear", "reason": str (one or two sentences, cite file:line if relevant),
"extra_terms": [up to 4 alternative identifiers/library names to search if unclear]}}"""
    data = llm.generate_json(VERIFY_SYSTEM, prompt)
    if isinstance(data, dict) and data.get("status") in {"supported", "unsupported", "unclear"}:
        return data
    return None


# Claims about the physical build, power or the board itself can't be checked by searching code
# (the BOM check covers parts and boards), so they are left "unclear" and never reported as problems.
NON_CODE_CLAIM_RE = re.compile(
    r"battery|batteries|powered\b|rechargeable|3d[- ]?print|printable|enclosure|\bcase\b|compact|lightweight|"
    r"portable|low[- ]cost|cheap|\bdesign\b|external receiver|no wi-?fi|super mini|"
    r"\b(esp32|esp8266|rp2040|stm32|atmega\w*|arduino (uno|nano|mega|leonardo)|raspberry pi( pico)?)\b",
    re.I,
)
_SUFFIXES = ("ations", "ation", "ings", "ing", "ers", "er", "ed", "es", "s")


def _stem(word: str) -> str:
    w = word.lower()
    for suf in _SUFFIXES:
        if w.endswith(suf) and len(w) - len(suf) >= 4:
            return w[: -len(suf)]
    return w


def _search_terms(terms: List[str]) -> List[str]:
    """Identifiers stay as they are; plain words are stemmed so "calibration" finds calibrateGyro()."""
    out = []
    for t in terms:
        out.append(t if _identifier_like(t) else _stem(t))
    return list(dict.fromkeys(out))


def _identifier_like(term: str) -> bool:
    return bool(re.search(r"[_A-Z0-9.]", term[1:])) or "`" in term


def verify_feature_claim(claim: Claim, root: Path, llm: Optional[LLMClient]) -> ClaimCheck:
    """
    Searches the code for the claim's terms. If the result is ambiguous the agent runs extra
    checks (alternative terms) instead of guessing.
    """
    terms = claim.terms or extract_terms(claim.text)
    if NON_CODE_CLAIM_RE.search(claim.text) and not re.search(r"`[^`]+`", claim.text):
        return ClaimCheck(
            claim=claim, status="unclear", classification="SUGGESTED",
            reason="Physical, power or board claim: it can't be checked by searching the code (the BOM check covers parts).",
            evidence="Not searched: not a code-level claim.", severity="LOW", file_path=None, line_number=None, rounds=1,
        )
    named = [s.strip("()") for s in re.findall(r"`([^`\s]{2,60})`", claim.text)]
    terms = _search_terms(terms)
    results = search_code(root, terms, fuzzy_words=True)
    evidence = _format_hits(results)
    found = [r for r in results if r.hits]
    first_hit = found[0].hits[0] if found else None

    judged = _llm_judge(llm, claim, evidence) if llm and llm.available else None
    rounds = 1

    if judged is None:
        # Heuristic judgement
        if found and (len(found) >= max(1, len(results) // 2) or any(_identifier_like(r.term) for r in found)):
            status, reason = "supported", f"Found matching code for {', '.join(repr(r.term) for r in found[:3])}."
        elif not found and any(_identifier_like(t) for t in terms):
            status, reason = "unsupported", "None of the identifiers named for this claim appear anywhere in the code."
        else:
            status, reason = "unclear", "Only partial or generic matches were found."
    else:
        status, reason = judged["status"], str(judged.get("reason", ""))[:600]

    if status == "unclear":
        # Extra check: try alternative terms (from the LLM, or word stems as a fallback)
        rounds = 2
        extra = [t for t in (judged or {}).get("extra_terms", []) if isinstance(t, str)][:4] if judged else []
        if not extra:
            extra = list({w[:5] for w in terms if len(w) > 6})[:4]
        if extra:
            more = search_code(root, extra, fuzzy_words=True)
            evidence += "\nExtra check with alternative terms: " + _format_hits(more)
            results = results + more
            found = [r for r in results if r.hits]
            first_hit = first_hit or (found[0].hits[0] if found else None)
            re_judged = _llm_judge(llm, claim, evidence) if llm and llm.available else None
            if re_judged is not None:
                status, reason = re_judged["status"], str(re_judged.get("reason", ""))[:600]
            elif not found:
                status, reason = "unsupported", "No code matched the claim's terms, even after searching alternative terms."
            else:
                status, reason = "unclear", "Some related code exists, but it's unclear whether it implements the claim."

    # A README that names a specific function/file in `code` that exists nowhere is a verified problem,
    # even if some generic words of the sentence appear in the code.
    named_missing = [n for n in named if not any(r.hits for r in results if r.term == n)]
    if named and len(named_missing) == len(named) and judged is None:
        status = "unsupported"
        reason = f"The README names {', '.join('`' + n + '`' for n in named)}, but it doesn't exist anywhere in the code."
        found = []
    # Evidence policy: VERIFIED only when the tool evidence alone proves it (zero matches for the claim's terms).
    classification = "VERIFIED" if status == "unsupported" and not found else "SUGGESTED"
    return ClaimCheck(
        claim=claim,
        status=status,
        classification=classification,
        reason=reason,
        evidence=evidence,
        severity="MEDIUM" if classification == "VERIFIED" else "LOW",
        file_path=first_hit.file if first_hit else None,
        line_number=first_hit.line if first_hit else None,
        rounds=rounds,
    )


def claim_to_dict(c: Claim) -> Dict[str, Any]:
    return asdict(c)


def check_to_dict(c: ClaimCheck) -> Dict[str, Any]:
    d = asdict(c)
    d["claim"] = asdict(c.claim)
    return d
