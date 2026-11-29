import logging
import os
import time
from pathlib import Path
from typing import Dict, List, Optional, Set

from app.agents.security import (
    EXCLUDED_DIRS,
    PathSecurityError,
    read_safe_text,
    safe_resolve_repo_file,
    validate_repo_root,
)
from app.agents.state import ReviewAgentState
from app.config import settings
from app.sandbox.detector import BuildStrategyDetector
from app.schemas.agent import FileEntry, NodeExecutionTrace, RepositoryInventory

logger = logging.getLogger("partspilot.agents.repo_analyzer")

EXTENSION_LANGUAGE_MAP: Dict[str, str] = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".c": "C",
    ".h": "C/C++",
    ".cpp": "C++",
    ".hpp": "C++",
    ".cc": "C++",
    ".ino": "Arduino/C++",
    ".rs": "Rust",
    ".go": "Go",
    ".java": "Java",
    ".sh": "Shell",
    ".sql": "SQL",
    ".html": "HTML",
    ".css": "CSS",
}

MANIFEST_FILENAMES: Set[str] = {
    "pyproject.toml",
    "requirements.txt",
    "setup.py",
    "setup.cfg",
    "pipfile",
    "package.json",
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "platformio.ini",
    "cargo.toml",
    "go.mod",
    "cmakelists.txt",
    "makefile",
    "dockerfile",
    "docker-compose.yml",
    "docker-compose.yaml",
}

CONFIG_EXTENSIONS: Set[str] = {".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".xml"}


def _classify_file_role(rel_path: str) -> str:
    lower_path = rel_path.lower()
    name = Path(lower_path).name
    stem = Path(lower_path).stem
    ext = Path(lower_path).suffix

    if name.startswith("readme"):
        return "readme"
    if "bom" in stem and ext in (".csv", ".json", ".md", ".txt", ".tsv", ".yaml", ".yml", ".xlsx"):
        return "bom"
    if name in MANIFEST_FILENAMES:
        return "manifest"
    if (
        name.startswith("test_")
        or name.endswith("_test.py")
        or ".test." in name
        or ".spec." in name
        or "/tests/" in f"/{lower_path}"
        or "/test/" in f"/{lower_path}"
    ):
        return "test"
    if ext in EXTENSION_LANGUAGE_MAP:
        return "source"
    if ext in CONFIG_EXTENSIONS or name.startswith("."):
        return "config"
    return "other"


def analyze_repository(
    repo_path: Path | str,
    allowed_base: Optional[Path | str] = None,
    max_files: Optional[int] = None,
) -> tuple[RepositoryInventory, Optional[str], Optional[str]]:
    """
    Safely inventories repository files, languages, manifests, READMEs, tests, and BOMs.
    Returns (inventory, readme_text, readme_source_file).
    """
    base = Path(allowed_base) if allowed_base else None
    root = validate_repo_root(repo_path, allowed_base=base)
    file_limit = max_files if max_files is not None else settings.AGENT_MAX_FILES

    # Reuse Phase 2 deterministic strategy detector
    detection = BuildStrategyDetector.detect(root)

    files: List[FileEntry] = []
    languages: Set[str] = set()
    readme_files: List[str] = []
    source_files: List[str] = []
    test_files: List[str] = []
    config_files: List[str] = []
    manifest_files: List[str] = []
    bom_files: List[str] = []

    truncated = False
    skipped_count = 0

    for current_dir, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        # Prune excluded and symlinked directories in-place
        safe_dirs = []
        for d in sorted(dirnames):
            if d in EXCLUDED_DIRS:
                continue
            d_path = Path(current_dir) / d
            if d_path.is_symlink():
                skipped_count += 1
                continue
            safe_dirs.append(d)
        dirnames[:] = safe_dirs

        for fname in sorted(filenames):
            if len(files) >= file_limit:
                truncated = True
                break

            full_path = Path(current_dir) / fname
            rel_path = full_path.relative_to(root).as_posix()

            # Ensure file is inside repository root (rejects escaping symlinks)
            try:
                resolved_file = safe_resolve_repo_file(root, rel_path)
            except PathSecurityError:
                skipped_count += 1
                continue

            if full_path.is_symlink() or not resolved_file.is_file():
                skipped_count += 1
                continue

            try:
                size_bytes = resolved_file.stat().st_size
            except OSError:
                skipped_count += 1
                continue

            ext = resolved_file.suffix.lower()
            lang = EXTENSION_LANGUAGE_MAP.get(ext)
            if lang:
                languages.add(lang)

            role = _classify_file_role(rel_path)
            entry = FileEntry(
                relative_path=rel_path,
                size_bytes=size_bytes,
                language=lang,
                role=role,
            )
            files.append(entry)

            if role == "readme":
                readme_files.append(rel_path)
            elif role == "source":
                source_files.append(rel_path)
            elif role == "test":
                test_files.append(rel_path)
            elif role == "config":
                config_files.append(rel_path)
            elif role == "manifest":
                manifest_files.append(rel_path)
            elif role == "bom":
                bom_files.append(rel_path)

        if truncated:
            break

    # Pick primary README (prefer top-level README.md)
    readme_files_sorted = sorted(readme_files, key=lambda p: (p.count("/"), p.lower() != "readme.md", p.lower()))
    readme_text: Optional[str] = None
    readme_source_file: Optional[str] = None
    if readme_files_sorted:
        readme_source_file = readme_files_sorted[0]
        readme_text = read_safe_text(
            root,
            readme_source_file,
            max_size_bytes=settings.AGENT_MAX_FILE_SIZE_BYTES,
            max_chars=settings.AGENT_MAX_README_CHARS,
        )

    inventory = RepositoryInventory(
        repo_root=str(root),
        total_files_scanned=len(files),
        truncated=truncated,
        skipped_files_count=skipped_count,
        languages=sorted(languages),
        project_type=detection.project_type.value,
        build_system=detection.build_system.value,
        readme_files=readme_files_sorted,
        source_files=source_files,
        test_files=test_files,
        config_files=config_files,
        manifest_files=manifest_files,
        bom_files=bom_files,
        files=files,
    )
    return inventory, readme_text, readme_source_file


def make_repo_analyzer_node():
    """Creates the LangGraph node callable for Node 1: Repository Analyzer."""

    def repo_analyzer_node(state: ReviewAgentState) -> Dict:
        start = time.time()
        traces = list(state.traces)
        try:
            inventory, readme_text, readme_source = analyze_repository(
                repo_path=state.repo_path,
                allowed_base=state.allowed_base_dir,
            )
            duration_ms = int((time.time() - start) * 1000)
            traces.append(
                NodeExecutionTrace(
                    node="repo_analyzer",
                    status="SUCCESS",
                    duration_ms=duration_ms,
                    summary=(
                        f"Scanned {inventory.total_files_scanned} files; "
                        f"project_type={inventory.project_type}, languages={inventory.languages}"
                    ),
                )
            )
            return {
                "inventory": inventory,
                "readme_text": readme_text,
                "readme_source_file": readme_source,
                "traces": traces,
            }
        except Exception as exc:
            duration_ms = int((time.time() - start) * 1000)
            logger.error("Repository analyzer failed for '%s': %s", state.repo_path, exc)
            traces.append(
                NodeExecutionTrace(
                    node="repo_analyzer",
                    status="FAILED",
                    duration_ms=duration_ms,
                    summary="Repository analysis failed.",
                    error=str(exc),
                )
            )
            return {
                "fatal_error": f"Repository analysis failed: {exc}",
                "traces": traces,
            }

    return repo_analyzer_node
