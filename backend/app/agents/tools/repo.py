"""
Repository tools used by the agent: URL validation, safe cloning, inventory and code search.

Cloning runs on the host but never executes repository code: git hooks, submodules and
local-file transports are disabled. Everything that *runs* repository code goes through the
Docker sandbox (see app/sandbox/runner.py).
"""

import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from app.config import settings

GITHUB_URL_RE = re.compile(
    r"^https?://(?:www\.)?github\.com/(?P<owner>[A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/(?P<repo>[A-Za-z0-9._-]{1,100}?)(?:\.git)?/?$"
)
SAMPLE_PREFIX = "sample://"
SAMPLE_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

# Directories that are never interesting for evidence and can be huge
SKIP_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv", "venv", "env", ".pio", ".pio-core", ".pp_deps",
    "dist", "build", ".next", ".pytest_cache", ".mypy_cache", ".idea", ".vscode", "vendor", "target",
}
CODE_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".c", ".cc", ".cpp", ".cxx", ".h", ".hpp",
    ".ino", ".java", ".kt", ".go", ".rs", ".rb", ".php", ".cs", ".swift", ".sh", ".ini", ".toml",
    ".yaml", ".yml", ".json", ".cfg", ".txt", ".html", ".css", ".vue", ".svelte",
}
DOC_NAMES = {"readme", "readme.md", "readme.rst", "readme.txt", "changelog.md", "license", "license.md"}
MAX_FILE_BYTES = 1_000_000
MAX_FILES_SCANNED = 5000


class RepoError(Exception):
    """A repository problem that should be shown to the reviewer as a clear flag."""


@dataclass
class RepoRef:
    kind: str  # "github" or "sample"
    url: str  # canonical URL
    owner: Optional[str] = None
    name: Optional[str] = None
    local_path: Optional[Path] = None


def samples_dir() -> Path:
    return Path(settings.SAMPLE_PROJECTS_DIR).resolve()


def list_samples() -> List[Dict[str, str]]:
    descriptions = {
        "good_python_project": "Healthy Python package with passing tests.",
        "failing_build_project": "Python project with a syntax error, so the build fails.",
        "failing_test_project": "Python project whose unit test fails.",
        "bad_bom_arduino_project": "PlatformIO robot with BOM and README mismatches.",
        "readme_claims_project": "Python project whose README claims features the code lacks.",
        "undeclared_dependency_project": "Imports a library it never declares as a dependency.",
        "no_tests_project": "Working code, but no automated tests at all.",
        "node_project": "Small JavaScript package with passing tests.",
        "arduino_sketch_no_bom": "Arduino sketch with no BOM file; parts only listed in the README.",
        "hanging_test_project": "A test that never finishes (timeout handling).",
        "non_english_readme_project": "README written in Spanish, with one false claim.",
        "unreadable_bom_project": "Firmware whose BOM file is corrupted.",
    }
    root = samples_dir()
    items = []
    if root.is_dir():
        for child in sorted(root.iterdir()):
            if child.is_dir() and SAMPLE_NAME_RE.match(child.name):
                items.append(
                    {
                        "name": child.name,
                        "url": f"{SAMPLE_PREFIX}{child.name}",
                        "description": descriptions.get(child.name, "Bundled sample project."),
                    }
                )
    return items


def parse_repo_url(raw_url: str) -> RepoRef:
    """Validates a repository reference. Raises ValueError with a user-friendly message."""
    url = (raw_url or "").strip()
    if url.startswith(SAMPLE_PREFIX):
        name = url[len(SAMPLE_PREFIX):].strip("/")
        if not SAMPLE_NAME_RE.match(name):
            raise ValueError("Invalid sample project name.")
        path = (samples_dir() / name).resolve()
        if not path.is_dir() or path.parent != samples_dir():
            raise ValueError(f"Sample project '{name}' does not exist.")
        return RepoRef(kind="sample", url=f"{SAMPLE_PREFIX}{name}", name=name, local_path=path)

    match = GITHUB_URL_RE.match(url)
    if not match:
        raise ValueError("Enter a GitHub repository URL like https://github.com/owner/repo")
    owner, repo = match.group("owner"), match.group("repo")
    if repo.endswith(".git"):
        repo = repo[:-4]
    return RepoRef(kind="github", url=f"https://github.com/{owner}/{repo}", owner=owner, name=repo)


def _dir_size_mb(path: Path) -> float:
    total = 0
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d != ".git"]
        for f in files:
            try:
                total += (Path(root) / f).lstat().st_size
            except OSError:
                pass
    return total / (1024 * 1024)


def _safe_git_env() -> Dict[str, str]:
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": os.environ.get("HOME", "/tmp"),
        "GIT_TERMINAL_PROMPT": "0",  # never hang waiting for a password (private repos)
        "GIT_ASKPASS": "echo",
        "GIT_CONFIG_NOSYSTEM": "1",
    }
    # Keep proxy and CA settings so cloning works behind corporate/university proxies
    for key in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "NO_PROXY", "no_proxy",
                "SSL_CERT_FILE", "GIT_SSL_CAINFO", "SYSTEMROOT"):
        if key in os.environ:
            env[key] = os.environ[key]
    return env


def clone_repository(ref: RepoRef, dest: Path, revision: Optional[str] = None) -> Tuple[Path, str]:
    """
    Clones (or copies, for samples) the repository into `dest`.
    Returns (path, commit_sha_or_label). Raises RepoError with a clear message on failure.
    """
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    dest.parent.mkdir(parents=True, exist_ok=True)

    if ref.kind == "sample":
        shutil.copytree(ref.local_path, dest, symlinks=True, ignore=shutil.ignore_patterns(*SKIP_DIRS))
        return dest, "sample"

    hardening = [
        "-c", "core.hooksPath=/dev/null",
        "-c", "protocol.file.allow=never",
        "-c", "core.symlinks=true",
        "-c", "advice.detachedHead=false",
    ]
    cmd = ["git", *hardening, "clone", "--depth", "1", "--no-recurse-submodules", "--single-branch"]
    if revision and not re.fullmatch(r"[0-9a-fA-F]{7,40}", revision):
        cmd += ["--branch", revision]
    cmd += [ref.url + ".git", str(dest)]

    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=settings.CLONE_TIMEOUT_SECONDS, env=_safe_git_env()
        )
    except subprocess.TimeoutExpired:
        shutil.rmtree(dest, ignore_errors=True)
        raise RepoError(f"Cloning timed out after {settings.CLONE_TIMEOUT_SECONDS}s. The repository may be too large.")
    except FileNotFoundError:
        raise RepoError("git is not installed on the server.")

    if proc.returncode != 0:
        err = (proc.stderr or "").strip()
        low = err.lower()
        if "not found" in low or "could not read username" in low or "authentication" in low or "403" in low:
            raise RepoError("Repository is private or does not exist. PartsPilot can only review public repositories.")
        if "remote branch" in low and "not found" in low:
            raise RepoError(f"Branch or tag '{revision}' was not found in the repository.")
        if "could not resolve host" in low or "unable to access" in low:
            raise RepoError("Could not reach GitHub. Check the server's internet connection.")
        raise RepoError(f"git clone failed: {err[-500:]}")

    sha = "unknown"
    if revision and re.fullmatch(r"[0-9a-fA-F]{7,40}", revision):
        fetch = subprocess.run(
            ["git", *hardening, "-C", str(dest), "fetch", "--depth", "1", "origin", revision],
            capture_output=True, text=True, timeout=settings.CLONE_TIMEOUT_SECONDS, env=_safe_git_env(),
        )
        if fetch.returncode != 0:
            raise RepoError(f"Commit '{revision}' could not be fetched from the repository.")
        subprocess.run(["git", "-C", str(dest), "checkout", "-q", "FETCH_HEAD"], capture_output=True,
                       timeout=60, env=_safe_git_env())
    head = subprocess.run(["git", "-C", str(dest), "rev-parse", "HEAD"], capture_output=True, text=True,
                          env=_safe_git_env())
    if head.returncode == 0:
        sha = head.stdout.strip()

    size_mb = _dir_size_mb(dest)
    if size_mb > settings.MAX_REPO_SIZE_MB:
        shutil.rmtree(dest, ignore_errors=True)
        raise RepoError(
            f"Repository is {size_mb:.0f} MB, above the {settings.MAX_REPO_SIZE_MB} MB limit (MAX_REPO_SIZE_MB)."
        )
    return dest, sha


def is_inside(root: Path, candidate: Path) -> bool:
    try:
        candidate.resolve().relative_to(root.resolve())
        return True
    except (ValueError, OSError):
        return False


def iter_files(root: Path, extensions: Optional[set] = None, include_docs: bool = False):
    """Yields repository files (never following symlinks out of the repository)."""
    count = 0
    root = root.resolve()
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".") or d == ".github")
        for name in sorted(filenames):
            path = Path(dirpath) / name
            if path.is_symlink() and not is_inside(root, path):
                continue
            if not include_docs and name.lower() in DOC_NAMES:
                continue
            if extensions is not None and path.suffix.lower() not in extensions:
                continue
            try:
                if path.stat().st_size > MAX_FILE_BYTES:
                    continue
            except OSError:
                continue
            count += 1
            if count > MAX_FILES_SCANNED:
                return
            yield path


def read_text(path: Path, limit: int = MAX_FILE_BYTES) -> Optional[str]:
    """Reads a text file; returns None if unreadable or binary."""
    try:
        data = path.read_bytes()[:limit]
    except OSError:
        return None
    if b"\x00" in data[:4096]:
        return None
    for enc in ("utf-8", "utf-16", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return None


def find_readme(root: Path) -> Optional[Path]:
    for name in ("README.md", "readme.md", "Readme.md", "README.rst", "README.txt", "README"):
        p = root / name
        if p.is_file():
            return p
    for p in root.iterdir():
        if p.is_file() and p.name.lower().startswith("readme"):
            return p
    return None


BOM_NAME_RE = re.compile(r"(^|[_\-. ])(bom|bill[_\- ]?of[_\- ]?materials|parts[_\- ]?list|components)([_\-. ]|$)", re.I)


def find_bom_files(root: Path) -> List[Path]:
    found = []
    for path in iter_files(root, extensions={".csv", ".tsv", ".md", ".txt", ".json", ".xlsx"}, include_docs=False):
        if BOM_NAME_RE.search(path.stem) or path.stem.lower() in {"bom", "parts", "components"}:
            found.append(path)
    return found[:5]


def find_test_files(root: Path) -> List[str]:
    tests = []
    root = root.resolve()
    for path in iter_files(root, extensions=CODE_EXTENSIONS):
        rel = path.relative_to(root).as_posix()
        name = path.name.lower()
        if (
            name.startswith("test_") or name.endswith("_test.py") or ".test." in name or ".spec." in name
            or rel.startswith("tests/") or rel.startswith("test/") or "/tests/" in rel or "/__tests__/" in rel
        ):
            tests.append(rel)
    return tests[:200]


def language_breakdown(root: Path) -> Dict[str, int]:
    mapping = {
        ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript",
        ".c": "C", ".h": "C/C++ header", ".cpp": "C++", ".cc": "C++", ".hpp": "C++", ".ino": "Arduino",
        ".java": "Java", ".go": "Go", ".rs": "Rust", ".rb": "Ruby", ".php": "PHP", ".cs": "C#",
    }
    counts: Dict[str, int] = {}
    for path in iter_files(root, extensions=set(mapping)):
        lang = mapping[path.suffix.lower()]
        counts[lang] = counts.get(lang, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: -kv[1]))


@dataclass
class SearchHit:
    file: str
    line: int
    text: str


@dataclass
class SearchResult:
    term: str
    hits: List[SearchHit] = field(default_factory=list)
    files_scanned: int = 0


def search_code(root: Path, terms: List[str], max_hits_per_term: int = 5,
                fuzzy_words: bool = False) -> List[SearchResult]:
    """
    Case-insensitive search for each term across source files (README and docs excluded).
    With fuzzy_words, plain English words also match inside identifiers ("mouse" in bleMouse / MOUSE_LEFT).
    """
    results = {t: SearchResult(term=t) for t in terms if t and t.strip()}
    if not results:
        return []
    patterns = {}
    for t in results:
        escaped = re.escape(t.strip())
        # Word-boundary match for identifier-like terms, substring match otherwise
        plain_word = re.fullmatch(r"[a-z]+", t.strip().lower()) and not re.search(r"[A-Z]", t.strip()[1:])
        if fuzzy_words and plain_word:
            patterns[t] = re.compile(escaped, re.I)
        elif re.fullmatch(r"[\w.]+", t.strip()):
            patterns[t] = re.compile(rf"(?<![\w]){escaped}(?![\w])", re.I)
        else:
            patterns[t] = re.compile(escaped, re.I)
    scanned = 0
    for path in iter_files(root, extensions=CODE_EXTENSIONS):
        if path.suffix.lower() in {".md", ".rst"}:
            continue
        text = read_text(path)
        if text is None:
            continue
        scanned += 1
        rel = path.relative_to(root.resolve()).as_posix()
        lines = text.splitlines()
        for term, pat in patterns.items():
            res = results[term]
            if len(res.hits) >= max_hits_per_term:
                continue
            for i, line in enumerate(lines, start=1):
                if pat.search(line):
                    res.hits.append(SearchHit(file=rel, line=i, text=line.strip()[:200]))
                    if len(res.hits) >= max_hits_per_term:
                        break
    for res in results.values():
        res.files_scanned = scanned
    return list(results.values())
