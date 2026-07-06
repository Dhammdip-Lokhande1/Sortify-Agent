"""
Sortify — Directory Scanner
Recursively walks a target directory and collects file metadata.
Skips hidden/system files and files above size cap.
"""
from __future__ import annotations

import os
import mimetypes
import hashlib
import stat
from pathlib import Path
from typing import Iterator

from .models import FileDocument

# Files larger than this are skipped (metadata-only fallback)
SIZE_CAP_BYTES = 200 * 1024 * 1024  # 200 MB

# Hidden / system file/folder prefixes to skip
SKIP_PREFIXES = {".", "$", "~"}

# Explicit folder names to never enter
SKIP_FOLDERS = {
    "__pycache__", "node_modules", ".git", ".svn", ".hg",
    "venv", ".venv", "env", ".env", "dist", "build",
    "sortify_backups",
}


def _is_hidden(path: Path) -> bool:
    """Return True if the path is a hidden or system file."""
    name = path.name
    if name[0] in SKIP_PREFIXES:
        return True
    # Windows: check hidden attribute
    try:
        attrs = os.stat(path).st_file_attributes  # type: ignore[attr-defined]
        if attrs & stat.FILE_ATTRIBUTE_HIDDEN:  # type: ignore[attr-defined]
            return True
    except (AttributeError, OSError):
        pass
    return False


def _file_hash(path: Path, chunk_size: int = 65536) -> str:
    """Compute a fast SHA-256 hash of a file (first + last 64K for large files)."""
    hasher = hashlib.sha256()
    try:
        size = path.stat().st_size
        with open(path, "rb") as f:
            if size <= chunk_size * 2:
                hasher.update(f.read())
            else:
                hasher.update(f.read(chunk_size))
                f.seek(-chunk_size, 2)
                hasher.update(f.read(chunk_size))
    except OSError:
        hasher.update(str(path).encode())
    return hasher.hexdigest()[:16]


def scan_folder(folder_path: str) -> list[FileDocument]:
    """
    Recursively scan *folder_path* and return a list of FileDocument objects.
    Files above SIZE_CAP_BYTES are included but marked with extracted_text='[TOO_LARGE]'.
    """
    root = Path(folder_path).resolve()
    if not root.is_dir():
        raise ValueError(f"Not a directory: {folder_path}")

    documents: list[FileDocument] = []

    for dirpath, dirnames, filenames in os.walk(root):
        current_dir = Path(dirpath)

        # Prune directories in-place
        dirnames[:] = [
            d for d in dirnames
            if d not in SKIP_FOLDERS and not _is_hidden(current_dir / d)
        ]

        for filename in filenames:
            file_path = current_dir / filename

            if _is_hidden(file_path):
                continue

            try:
                stat_info = file_path.stat()
            except OSError:
                continue

            size = stat_info.st_size
            ext = file_path.suffix.lower()
            mime_type, _ = mimetypes.guess_type(str(file_path))

            # Determine broad file_type category
            file_type = _categorize(ext, mime_type or "")

            doc = FileDocument(
                path=str(file_path),
                filename=filename,
                extension=ext,
                size_bytes=size,
                modified_time=stat_info.st_mtime,
                file_type=file_type,
                file_hash=_file_hash(file_path) if size <= SIZE_CAP_BYTES else None,
                extracted_text="[TOO_LARGE]" if size > SIZE_CAP_BYTES else "",
            )
            documents.append(doc)

    return documents


def _categorize(ext: str, mime: str) -> str:
    """Return a broad category string for a file extension/mime type."""
    text_exts = {".txt", ".md", ".rst", ".log", ".csv"}
    code_exts = {
        ".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".c", ".cpp",
        ".h", ".cs", ".go", ".rb", ".php", ".swift", ".kt", ".rs",
        ".sh", ".bat", ".ps1", ".r", ".m", ".sql",
    }
    doc_exts = {".pdf", ".docx", ".doc", ".odt", ".rtf", ".pages"}
    spreadsheet_exts = {".xlsx", ".xls", ".ods", ".numbers"}
    presentation_exts = {".pptx", ".ppt", ".odp", ".key"}
    image_exts = {
        ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tiff", ".webp",
        ".svg", ".ico", ".psd", ".ai", ".eps",
    }
    config_exts = {
        ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".env",
        ".xml", ".properties",
    }
    archive_exts = {".zip", ".tar", ".gz", ".rar", ".7z", ".bz2"}

    if ext in text_exts:
        return "text"
    if ext in code_exts:
        return "code"
    if ext in doc_exts:
        return "document"
    if ext in spreadsheet_exts:
        return "spreadsheet"
    if ext in presentation_exts:
        return "presentation"
    if ext in image_exts:
        return "image"
    if ext in config_exts:
        return "config"
    if ext in archive_exts:
        return "archive"
    if mime.startswith("text/"):
        return "text"
    if mime.startswith("image/"):
        return "image"
    return "unknown"
