import logging
import re
import time
from pathlib import Path
from typing import Dict, List, Set, Tuple

from app.agents.security import read_safe_text
from app.agents.state import ReviewAgentState
from app.config import settings
from app.schemas.agent import (
    ClaimCategory,
    ClaimEvidenceResult,
    CodeEvidenceItem,
    CodeSnippet,
    EvidenceStatus,
    ExtractedClaim,
    NodeExecutionTrace,
)
from app.services.llm_service import BaseLLMProvider

logger = logging.getLogger("partspilot.agents.evidence_analyzer")

MAX_SNIPPETS_PER_CLAIM = 6
SNIPPET_CONTEXT_LINES = 2


def _load_searchable_files(repo_root: Path, file_paths: List[str]) -> Dict[str, List[str]]:
    """Safely loads text lines for all searchable repository files within size caps."""
    file_lines: Dict[str, List[str]] = {}
    for rel_path in file_paths:
        content = read_safe_text(
            repo_root,
            rel_path,
            max_size_bytes=settings.AGENT_MAX_FILE_SIZE_BYTES,
        )
        if content is not None:
            file_lines[rel_path] = content.splitlines()
    return file_lines


def _build_search_terms(claim: ExtractedClaim) -> List[str]:
    terms: List[str] = []
    seen: Set[str] = set()

    # Backtick symbols first
    for sym in re.findall(r"`([^`]+)`", claim.original_text):
        cleaned = sym.strip("() ").strip()
        if len(cleaned) >= 2 and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            terms.append(cleaned)

    for kw in claim.keywords:
        cleaned = kw.strip()
        if len(cleaned) >= 2 and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            terms.append(cleaned)

    # Category-specific structural indicators
    if claim.category == ClaimCategory.HARDWARE_PIN:
        for extra in ["PIN", "pinMode", "analogWrite", "digitalWrite", "Serial.begin", "GPIO"]:
            if extra.lower() not in seen:
                seen.add(extra.lower())
                terms.append(extra)
    elif claim.category == ClaimCategory.BUILD_TEST:
        for extra in ["def test_", "pytest", "unittest", "describe(", "test("]:
            if extra.lower() not in seen:
                seen.add(extra.lower())
                terms.append(extra)

    return terms


def retrieve_candidate_snippets(
    claim: ExtractedClaim,
    file_lines: Dict[str, List[str]],
    max_snippets: int = MAX_SNIPPETS_PER_CLAIM,
) -> List[CodeSnippet]:
    """
    Deterministically searches repository files for code lines matching claim terms
    and returns bounded, line-numbered snippets sorted by relevance.
    """
    terms = _build_search_terms(claim)
    if not terms:
        return []

    compiled = [(term, re.compile(re.escape(term), re.IGNORECASE)) for term in terms]
    scored_matches: List[Tuple[int, str, int, List[str]]] = []

    for rel_path, lines in file_lines.items():
        for idx, line in enumerate(lines):
            if not line.strip():
                continue
            matched = [term for term, pattern in compiled if pattern.search(line)]
            if matched:
                # Prefer non-comment source code lines
                stripped = line.strip()
                is_comment = stripped.startswith("//") or stripped.startswith("# ") or stripped.startswith("*")
                score = len(matched) * (1 if is_comment else 3)
                scored_matches.append((score, rel_path, idx + 1, matched))

    scored_matches.sort(key=lambda item: (-item[0], item[1], item[2]))

    snippets: List[CodeSnippet] = []
    used_ranges: List[Tuple[str, int, int]] = []

    for _score, rel_path, line_no, matched in scored_matches:
        if len(snippets) >= max_snippets:
            break
        # Skip if already covered by an existing snippet window in the same file
        if any(f == rel_path and start <= line_no <= end for f, start, end in used_ranges):
            continue

        lines = file_lines[rel_path]
        start_idx = max(0, line_no - 1 - SNIPPET_CONTEXT_LINES)
        end_idx = min(len(lines), line_no + SNIPPET_CONTEXT_LINES)
        snippet_text = "\n".join(lines[start_idx:end_idx])

        snippets.append(
            CodeSnippet(
                file_path=rel_path,
                line_start=start_idx + 1,
                line_end=end_idx,
                content=snippet_text,
                matched_terms=matched,
            )
        )
        used_ranges.append((rel_path, start_idx + 1, end_idx))

    return snippets


def _enforce_evidence_grounding(
    result: ClaimEvidenceResult,
    file_lines: Dict[str, List[str]],
) -> ClaimEvidenceResult:
    """
    Deterministic anti-hallucination guardrail:
    Verifies that every cited file_path and line_number actually exists in the
    scanned repository. Downgrades VERIFIED/CONTRADICTED claims without valid
    file/line evidence to INSUFFICIENT_EVIDENCE.
    """
    valid_items: List[CodeEvidenceItem] = []
    for item in result.evidence_items:
        lines = file_lines.get(item.file_path)
        if lines is None:
            logger.warning(
                "Dropped ungrounded evidence citing unknown file '%s' for %s",
                item.file_path,
                result.claim_id,
            )
            continue
        if item.line_number < 1 or item.line_number > max(len(lines), 1):
            logger.warning(
                "Dropped ungrounded evidence citing out-of-range line %d in '%s' for %s",
                item.line_number,
                item.file_path,
                result.claim_id,
            )
            continue
        valid_items.append(item)

    if result.status in (EvidenceStatus.VERIFIED, EvidenceStatus.CONTRADICTED) and not valid_items:
        return result.model_copy(
            update={
                "status": EvidenceStatus.INSUFFICIENT_EVIDENCE,
                "confidence": min(result.confidence, 0.35),
                "evidence_items": [],
                "reasoning": (
                    f"{result.reasoning} [Grounding check: downgraded to INSUFFICIENT_EVIDENCE "
                    "because no validated repository file/line evidence was attached.]"
                ),
            }
        )

    return result.model_copy(update={"evidence_items": valid_items})


def make_evidence_analyzer_node(llm_provider: BaseLLMProvider):
    """Creates the LangGraph node callable for Node 3: Code Evidence Analyzer."""

    def evidence_analyzer_node(state: ReviewAgentState) -> Dict:
        start = time.time()
        traces = list(state.traces)

        if state.fatal_error or state.inventory is None:
            return {"traces": traces}

        if not state.claims:
            duration_ms = int((time.time() - start) * 1000)
            traces.append(
                NodeExecutionTrace(
                    node="evidence_analyzer",
                    status="SKIPPED",
                    duration_ms=duration_ms,
                    summary="No extracted claims to verify.",
                )
            )
            return {"evidence_results": [], "traces": traces}

        try:
            repo_root = Path(state.inventory.repo_root)
            searchable_paths = (
                state.inventory.source_files
                + state.inventory.test_files
                + state.inventory.manifest_files
                + state.inventory.config_files
            )
            # Deduplicate preserving order
            unique_paths = list(dict.fromkeys(searchable_paths))
            file_lines = _load_searchable_files(repo_root, unique_paths)

            evidence_results: List[ClaimEvidenceResult] = []
            for claim in state.claims:
                snippets = retrieve_candidate_snippets(claim, file_lines)
                raw_result = llm_provider.analyze_claim_evidence(
                    claim=claim,
                    candidate_snippets=snippets,
                    execution_context=state.execution_context,
                )
                grounded_result = _enforce_evidence_grounding(raw_result, file_lines)
                evidence_results.append(grounded_result)

            verified = sum(1 for r in evidence_results if r.status == EvidenceStatus.VERIFIED)
            contradicted = sum(1 for r in evidence_results if r.status == EvidenceStatus.CONTRADICTED)
            insufficient = sum(1 for r in evidence_results if r.status == EvidenceStatus.INSUFFICIENT_EVIDENCE)

            duration_ms = int((time.time() - start) * 1000)
            traces.append(
                NodeExecutionTrace(
                    node="evidence_analyzer",
                    status="SUCCESS",
                    duration_ms=duration_ms,
                    summary=(
                        f"Evaluated {len(evidence_results)} claim(s) across {len(file_lines)} files: "
                        f"{verified} verified, {contradicted} contradicted, {insufficient} insufficient evidence."
                    ),
                )
            )
            return {"evidence_results": evidence_results, "traces": traces}

        except Exception as exc:
            duration_ms = int((time.time() - start) * 1000)
            logger.error("Code evidence analysis failed: %s", exc)
            traces.append(
                NodeExecutionTrace(
                    node="evidence_analyzer",
                    status="FAILED",
                    duration_ms=duration_ms,
                    summary="Code evidence analysis failed.",
                    error=str(exc),
                )
            )
            return {
                "fatal_error": f"Code evidence analysis failed: {exc}",
                "traces": traces,
            }

    return evidence_analyzer_node
