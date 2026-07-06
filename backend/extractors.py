"""
Sortify — Content Extractors
Per-file-type extraction of meaningful text signals for embedding.
All extraction is purely local — no network calls.
"""
from __future__ import annotations

import re
import json
from pathlib import Path
from typing import Optional

from .models import FileDocument

# Max characters to keep per file (keeps embedding overhead low)
MAX_CHARS = 2000


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def extract_content(doc: FileDocument) -> FileDocument:
    """
    Populate *doc.extracted_text* in-place based on *doc.file_type* and extension.
    Returns the same doc for chaining.
    """
    if doc.extracted_text in ("[TOO_LARGE]",):
        # Use filename + metadata only
        doc.extracted_text = _meta_fallback(doc)
        return doc

    path = Path(doc.path)
    ext = doc.extension.lower()

    try:
        text = _dispatch(path, ext, doc.file_type)
    except Exception as exc:  # noqa: BLE001
        # Graceful fallback — never crash the pipeline
        text = _meta_fallback(doc)
        text += f"\n[extraction_error: {type(exc).__name__}]"

    doc.extracted_text = _clean(text)[:MAX_CHARS]
    return doc


# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------

def _dispatch(path: Path, ext: str, file_type: str) -> str:
    # ---------- Plain text / Markdown / code ----------
    if file_type in ("text", "code"):
        return _read_text(path)

    # ---------- PDF ----------
    if ext == ".pdf":
        return _extract_pdf(path)

    # ---------- Word ----------
    if ext in (".docx", ".doc"):
        return _extract_docx(path)

    # ---------- Excel ----------
    if ext in (".xlsx", ".xls"):
        return _extract_xlsx(path)

    # ---------- PowerPoint ----------
    if ext in (".pptx", ".ppt"):
        return _extract_pptx(path)

    # ---------- Images ----------
    if file_type == "image":
        return _extract_image(path)

    # ---------- Config / structured ----------
    if file_type == "config":
        return _extract_config(path, ext)

    # ---------- Fallback ----------
    return _meta_fallback_path(path)


# ---------------------------------------------------------------------------
# Individual extractors
# ---------------------------------------------------------------------------

def _read_text(path: Path, encoding: str = "utf-8") -> str:
    """Read a plain-text file, trying multiple encodings."""
    for enc in (encoding, "latin-1", "cp1252"):
        try:
            return path.read_text(encoding=enc, errors="replace")
        except Exception:  # noqa: BLE001
            continue
    return ""


def _extract_pdf(path: Path) -> str:
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(str(path))
        pages_text = []
        for page_num in range(min(5, len(doc))):
            pages_text.append(doc[page_num].get_text())
        doc.close()
        text = "\n".join(pages_text)
        if len(text.strip()) < 50:
            # Possibly a scanned PDF — try OCR on first page
            text = _ocr_pdf_first_page(path)
        return text
    except ImportError:
        return _meta_fallback_path(path) + "\n[pdf_lib_missing]"
    except Exception as e:  # noqa: BLE001
        return _meta_fallback_path(path) + f"\n[pdf_error: {e}]"


def _ocr_pdf_first_page(path: Path) -> str:
    """OCR the first page of a scanned PDF via Pillow + pytesseract."""
    try:
        import fitz
        import pytesseract
        from PIL import Image
        import io

        doc = fitz.open(str(path))
        pix = doc[0].get_pixmap(dpi=150)
        img = Image.open(io.BytesIO(pix.tobytes("png")))
        doc.close()
        return pytesseract.image_to_string(img)
    except Exception:  # noqa: BLE001
        return ""


def _extract_docx(path: Path) -> str:
    try:
        from docx import Document
        doc = Document(str(path))
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        return "\n".join(paragraphs)
    except ImportError:
        return _meta_fallback_path(path) + "\n[docx_lib_missing]"
    except Exception:  # noqa: BLE001
        return _read_text(path)  # last resort


def _extract_xlsx(path: Path) -> str:
    try:
        import openpyxl
        wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
        parts: list[str] = []
        for sheet in wb.worksheets[:3]:  # first 3 sheets
            for row in sheet.iter_rows(max_row=20, values_only=True):
                row_str = " | ".join(str(c) for c in row if c is not None)
                if row_str.strip():
                    parts.append(row_str)
            if len(parts) > 60:
                break
        wb.close()
        return "\n".join(parts)
    except ImportError:
        return _meta_fallback_path(path) + "\n[xlsx_lib_missing]"
    except Exception:  # noqa: BLE001
        return _meta_fallback_path(path)


def _extract_pptx(path: Path) -> str:
    try:
        from pptx import Presentation
        prs = Presentation(str(path))
        parts: list[str] = []
        for slide in prs.slides[:10]:
            for shape in slide.shapes:
                if hasattr(shape, "text") and shape.text.strip():
                    parts.append(shape.text)
        return "\n".join(parts)
    except ImportError:
        return _meta_fallback_path(path) + "\n[pptx_lib_missing]"
    except Exception:  # noqa: BLE001
        return _meta_fallback_path(path)


def _extract_image(path: Path) -> str:
    """Extract text signal from images: EXIF data + OCR if available."""
    parts: list[str] = [f"image: {path.name}"]

    # EXIF metadata
    try:
        from PIL import Image
        from PIL.ExifTags import TAGS
        img = Image.open(str(path))
        exif_data = img._getexif()  # type: ignore[attr-defined]
        if exif_data:
            for tag_id, value in list(exif_data.items())[:10]:
                tag = TAGS.get(tag_id, str(tag_id))
                if isinstance(value, str) and value.strip():
                    parts.append(f"{tag}: {value}")
        img.close()
    except Exception:  # noqa: BLE001
        pass

    # OCR
    try:
        import pytesseract
        from PIL import Image
        img = Image.open(str(path))
        ocr_text = pytesseract.image_to_string(img, timeout=10)
        img.close()
        if ocr_text.strip():
            parts.append("ocr_text: " + ocr_text[:500])
    except Exception:  # noqa: BLE001
        pass  # OCR is optional

    return "\n".join(parts)


def _extract_config(path: Path, ext: str) -> str:
    """Extract key/value signals from JSON/YAML/TOML config files."""
    raw = _read_text(path)
    if ext == ".json":
        try:
            obj = json.loads(raw)
            return json.dumps(obj, indent=None)[:MAX_CHARS]
        except Exception:  # noqa: BLE001
            return raw
    if ext in (".yaml", ".yml"):
        try:
            import yaml
            obj = yaml.safe_load(raw)
            return json.dumps(obj, default=str)[:MAX_CHARS]
        except Exception:  # noqa: BLE001
            return raw
    if ext == ".toml":
        try:
            import tomllib  # Python 3.11+
            obj = tomllib.loads(raw)
            return json.dumps(obj, default=str)[:MAX_CHARS]
        except Exception:  # noqa: BLE001
            try:
                import tomli
                obj = tomli.loads(raw)
                return json.dumps(obj, default=str)[:MAX_CHARS]
            except Exception:  # noqa: BLE001
                return raw
    return raw


# ---------------------------------------------------------------------------
# Fallbacks
# ---------------------------------------------------------------------------

def _meta_fallback(doc: FileDocument) -> str:
    return (
        f"filename: {doc.filename}\n"
        f"extension: {doc.extension}\n"
        f"file_type: {doc.file_type}\n"
        f"size_bytes: {doc.size_bytes}\n"
    )


def _meta_fallback_path(path: Path) -> str:
    return f"filename: {path.name}\nextension: {path.suffix}"


def _clean(text: str) -> str:
    """Normalize whitespace and remove control characters."""
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()
