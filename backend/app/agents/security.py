import os
from pathlib import Path
from typing import Optional, Set

from app.config import settings

EXCLUDED_DIRS: Set[str] = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "dist",
    "build",
    "out",
    "target",
    ".pio",
    ".next",
    ".nuxt",
    ".idea",
    ".vscode",
    "coverage",
    "htmlcov",
    ".eggs",
}

BINARY_EXTENSIONS: Set[str] = {
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".webp", ".svg",
    ".pdf", ".zip", ".tar", ".gz", ".bz2", ".xz", ".7z", ".rar",
    ".exe", ".dll", ".so", ".dylib", ".bin", ".o", ".a", ".elf", ".hex",
    ".pyc", ".pyo", ".class", ".jar", ".wasm", ".sqlite", ".db", ".sqlite3",
    ".mp3", ".mp4", ".wav", ".avi", ".mov", ".ttf", ".woff", ".woff2",
}


class PathSecurityError(ValueError):
    """Raised when a path fails traversal, symlink, or boundary validation."""


def validate_repo_root(repo_path: Path | str, allowed_base: Optional[Path] = None) -> Path:
    """
    Validates that the repository root path is clean, exists, is a directory,
    and (if allowed_base is provided) resides strictly inside allowed_base.
    """
    raw_str = str(repo_path)
    if "\x00" in raw_str:
        raise PathSecurityError("Repository path contains null byte.")

    candidate = Path(raw_str)
    if candidate.is_symlink():
        # Resolve and check boundary carefully
        resolved = candidate.resolve(strict=True)
    else:
        if not candidate.exists():
            raise PathSecurityError(f"Repository path does not exist: {raw_str}")
        resolved = candidate.resolve(strict=True)

    if not resolved.is_dir():
        raise PathSecurityError(f"Repository path is not a directory: {raw_str}")

    if allowed_base is not None:
        base_resolved = Path(allowed_base).resolve(strict=True)
        try:
            resolved.relative_to(base_resolved)
        except ValueError as exc:
            raise PathSecurityError(
                f"Repository path escapes allowed base directory '{base_resolved}'."
            ) from exc

    return resolved


def safe_resolve_repo_file(repo_root: Path, relative_path: str) -> Path:
    """
    Safely resolves a file path within repo_root.
    Blocks path traversal ('..'), absolute paths, null bytes, and symlinks
    escaping repo_root.
    """
    if not relative_path or "\x00" in relative_path:
        raise PathSecurityError("Invalid or empty file path.")

    # Reject explicit absolute paths or Windows drive paths
    if os.path.isabs(relative_path) or relative_path.startswith(("/", "\\")):
        raise PathSecurityError(f"Absolute file paths are not allowed: {relative_path}")

    parts = Path(relative_path).parts
    if ".." in parts:
        raise PathSecurityError(f"Path traversal sequence detected: {relative_path}")

    root_resolved = Path(repo_root).resolve(strict=True)
    joined = root_resolved / relative_path

    # Check every parent component and the target for symlink escapes
    resolved = joined.resolve(strict=False)
    try:
        resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise PathSecurityError(
            f"Resolved path '{relative_path}' escapes repository boundary."
        ) from exc

    return resolved


def is_safe_text_file(file_path: Path, max_size_bytes: Optional[int] = None) -> bool:
    """
    Checks that a file is a regular file within size limits and not a binary asset.
    """
    limit = max_size_bytes if max_size_bytes is not None else settings.AGENT_MAX_FILE_SIZE_BYTES
    if not file_path.exists() or not file_path.is_file():
        return False
    if file_path.suffix.lower() in BINARY_EXTENSIONS:
        return False
    try:
        size = file_path.stat().st_size
    except OSError:
        return False
    if size > limit:
        return False
    return True


def read_safe_text(
    repo_root: Path,
    relative_path: str,
    max_size_bytes: Optional[int] = None,
    max_chars: Optional[int] = None,
) -> Optional[str]:
    """
    Safely reads a UTF-8 text file within repo_root, enforcing boundary checks,
    binary rejection, and size/character caps.
    """
    target = safe_resolve_repo_file(repo_root, relative_path)
    if not is_safe_text_file(target, max_size_bytes=max_size_bytes):
        return None
    try:
        raw = target.read_bytes()
        # Reject files containing NUL bytes (binary content masquerading as text)
        if b"\x00" in raw[:4096]:
            return None
        text = raw.decode("utf-8", errors="replace")
        if max_chars is not None and len(text) > max_chars:
            return text[:max_chars]
        return text
    except OSError:
        return None


def frame_untrusted_content(label: str, content: str, max_chars: int = 50000) -> str:
    """
    Wraps untrusted repository text in unambiguous XML-like data tags and neutralizes
    closing tag breakouts so embedded prompt injections are treated strictly as data.
    """
    safe_label = "".join(c for c in label if c.isalnum() or c in ("_", "-")) or "data"
    truncated = content[:max_chars] if len(content) > max_chars else content
    # Neutralize any attempt to close our data delimiter
    escaped = truncated.replace(f"</untrusted_{safe_label}>", f"</untrusted_{safe_label}_escaped>")
    return f"<untrusted_{safe_label}>\n{escaped}\n</untrusted_{safe_label}>"
