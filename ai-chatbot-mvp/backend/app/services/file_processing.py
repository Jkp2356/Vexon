"""
File extraction: turns an uploaded file into (a) plain text per page/section
and (b) for images, a base64 payload to hand to Gemma 3's vision input.

Everything here is synchronous/CPU-bound on purpose — callers (routers) run
it inside FastAPI's threadpool via `run_in_threadpool` so the event loop
never blocks on a big PDF or a slow OCR pass.
"""
from __future__ import annotations

import base64
import csv
import io
import logging
import os
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

# Each Tesseract process should use one thread: we run several in parallel
# (one per page), which is much faster than letting each one fan out.
os.environ.setdefault("OMP_THREAD_LIMIT", "1")

OCR_LANG = os.getenv("OCR_LANG", "eng")  # e.g. "eng+hin" if those packs are installed
OCR_DPI = int(os.getenv("OCR_DPI", "200"))
OCR_MAX_PAGES = int(os.getenv("OCR_MAX_PAGES", "500"))
OCR_WORKERS = int(os.getenv("OCR_WORKERS", str(max(1, min(4, os.cpu_count() or 1)))))

# --- Supported file types -------------------------------------------------

EXTENSION_TO_TYPE = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".pptx": "pptx",
    ".xlsx": "xlsx",
    ".csv": "csv",
    ".tsv": "csv",
    ".zip": "zip",
    # Images (OCR + Gemma 3 vision)
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
    ".webp": "image",
    ".gif": "image",
    ".bmp": "image",
    ".tif": "image",
    ".tiff": "image",
    # Structured documents readable without extra dependencies
    ".html": "html",
    ".htm": "html",
    ".rtf": "rtf",
    ".odt": "odf",
    ".ods": "odf",
    ".odp": "odf",
    ".epub": "epub",
    # Old binary Office formats and media: recognised so we can explain clearly
    ".doc": "legacy",
    ".xls": "legacy",
    ".ppt": "legacy",
    ".mp3": "media",
    ".wav": "media",
    ".m4a": "media",
    ".mp4": "media",
    ".mov": "media",
    ".avi": "media",
    ".mkv": "media",
}

# Plain-text-like files: notes, logs, config and source code. Anything else
# with an unknown extension is sniffed (see extract_other) instead of rejected.
_TEXT_EXTENSIONS = {
    ".txt", ".md", ".markdown", ".rst", ".log", ".json", ".jsonl", ".xml", ".yaml", ".yml",
    ".toml", ".ini", ".cfg", ".conf", ".env", ".properties", ".sql", ".tex", ".bib",
    ".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".c", ".h", ".cpp", ".hpp", ".cc", ".cs",
    ".go", ".rs", ".rb", ".php", ".swift", ".kt", ".kts", ".scala", ".r", ".m", ".lua",
    ".pl", ".sh", ".bash", ".zsh", ".bat", ".ps1", ".css", ".scss", ".less", ".vue",
    ".svelte", ".dart", ".gradle", ".dockerfile", ".makefile", ".ipynb", ".srt", ".vtt",
}
EXTENSION_TO_TYPE.update({ext: "txt" for ext in _TEXT_EXTENSIONS})


class UnsupportedFileError(Exception):
    """Raised when the uploaded file's extension isn't one we handle."""


class ExtractionError(Exception):
    """Raised when a file looks supported but couldn't actually be read
    (corrupted, empty, password-protected, etc). Callers turn this into a
    friendly, non-crashing message rather than a 500."""


def detect_file_type(filename: str) -> str:
    """Maps a filename to one of our extractor types. Unknown extensions (and
    extension-less files like `Dockerfile`) are NOT rejected: they get type
    "other" and are sniffed for text content at extraction time."""
    ext = Path(filename).suffix.lower()
    return EXTENSION_TO_TYPE.get(ext, "other")


@dataclass
class PageResult:
    page_number: int
    text: str
    was_ocr: bool = False


@dataclass
class ExtractionResult:
    file_type: str
    full_text: str
    pages: list[PageResult] = field(default_factory=list)
    page_count: int | None = None
    # Base64-encoded image bytes, only set for file_type == "image".
    image_b64: str | None = None
    image_mime: str | None = None
    # Non-fatal caveats about the extraction (e.g. "pages 3, 5 had no readable
    # text"). Stored on the attachment and passed to the model so it can tell
    # the user honestly what it could and couldn't read.
    notes: list[str] = field(default_factory=list)


_TESSERACT_OK: bool | None = None


def tesseract_available() -> bool:
    """True if pytesseract AND the tesseract binary are usable (cached)."""
    global _TESSERACT_OK
    if _TESSERACT_OK is None:
        try:
            import pytesseract

            pytesseract.get_tesseract_version()
            _TESSERACT_OK = True
        except Exception:
            logger.warning("Tesseract OCR is not available; scanned pages can't be read.")
            _TESSERACT_OK = False
    return _TESSERACT_OK


def _format_page_list(nums: list[int], limit: int = 12) -> str:
    shown = ", ".join(str(n) for n in nums[:limit])
    return shown + (f" (and {len(nums) - limit} more)" if len(nums) > limit else "")


def _ocr_image_bytes(image_bytes: bytes) -> str:
    """Run Tesseract OCR over raw image bytes. Never raises -- OCR failures
    just mean no extra text, they shouldn't crash the upload."""
    try:
        import pytesseract
        from PIL import Image

        img = Image.open(io.BytesIO(image_bytes))
        return pytesseract.image_to_string(img, lang=OCR_LANG).strip()
    except Exception:
        logger.warning("OCR failed for an image; continuing without OCR text.", exc_info=True)
        return ""


def image_for_vision_b64(path: Path, max_side: int = 1600) -> str:
    """Base64 image for the vision model. Normalizes any format Pillow can read
    (BMP/TIFF/WEBP/GIF/...) to JPEG, flattens transparency, and downsizes huge
    photos so the request stays fast. Falls back to the raw bytes if Pillow
    can't open it."""
    raw = path.read_bytes()
    try:
        from PIL import Image, ImageOps

        img = ImageOps.exif_transpose(Image.open(io.BytesIO(raw)))
        if img.mode in ("RGBA", "LA", "P"):
            img = img.convert("RGBA")
            bg = Image.new("RGB", img.size, (255, 255, 255))
            bg.paste(img, mask=img.split()[-1])
            img = bg
        else:
            img = img.convert("RGB")
        img.thumbnail((max_side, max_side))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=90)
        return base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        logger.warning("Could not normalize image for vision; sending raw bytes.", exc_info=True)
        return base64.b64encode(raw).decode("ascii")


def extract_image(path: Path, mime_type: str | None) -> ExtractionResult:
    raw = path.read_bytes()
    if not raw:
        raise ExtractionError("This image file is empty.")

    ocr_text = _ocr_image_bytes(raw)
    return ExtractionResult(
        file_type="image",
        full_text=ocr_text,
        image_b64=base64.b64encode(raw).decode("ascii"),
        image_mime=mime_type or "image/png",
    )


def extract_pdf(path: Path) -> ExtractionResult:
    try:
        import fitz  # PyMuPDF
    except ImportError as exc:  # pragma: no cover
        raise ExtractionError(
            "PDF support isn't installed on the server (missing PyMuPDF)."
        ) from exc

    try:
        doc = fitz.open(path)
    except Exception as exc:
        raise ExtractionError("This PDF looks corrupted and couldn't be opened.") from exc

    if doc.page_count == 0:
        raise ExtractionError("This PDF has no pages.")
    if doc.is_encrypted:
        try:
            doc.authenticate("")  # try an empty password before giving up
        except Exception:
            pass
        if doc.is_encrypted:
            raise ExtractionError("This PDF is password-protected and can't be read.")

    ocr_ok = tesseract_available()
    scanned_without_ocr: list[int] = []  # image-only pages we could not OCR
    over_limit: list[int] = []  # scanned pages beyond OCR_MAX_PAGES
    texts: dict[int, str] = {}
    ocr_flags: dict[int, bool] = {}

    def _needs_ocr(page, text: str) -> bool:
        if len(text) < 20:
            return True
        # A page that is mostly one big image but carries a little text (a
        # header, page number, caption) is still a scan: its body is in the
        # picture. Treat "little text + large image coverage" as scanned.
        if len(text) < 400:
            try:
                area = page.rect.width * page.rect.height or 1.0
                covered = sum(
                    (fitz.Rect(info["bbox"]) & page.rect).get_area()
                    for info in page.get_image_info()
                )
                return covered / area > 0.5
            except Exception:
                return False
        return False

    # Tesseract runs as a subprocess, so threads give real parallelism. Pages
    # are rasterized one at a time (PyMuPDF isn't thread-safe per document)
    # and only a few images are kept in flight to bound memory.
    from collections import deque
    from concurrent.futures import ThreadPoolExecutor

    inflight: deque = deque()
    ocr_started = 0

    def _collect(item) -> None:
        idx, original_text, future = item
        ocr_text = future.result()
        if len(ocr_text) > len(original_text):
            texts[idx], ocr_flags[idx] = ocr_text, True
        else:
            texts[idx], ocr_flags[idx] = original_text, False

    with ThreadPoolExecutor(max_workers=OCR_WORKERS) as pool:
        for i in range(doc.page_count):
            page = doc.load_page(i)
            text = page.get_text("text").strip()
            texts[i], ocr_flags[i] = text, False

            if not _needs_ocr(page, text):
                continue
            if not ocr_ok:
                if len(text) < 20:
                    scanned_without_ocr.append(i + 1)
                continue
            if ocr_started >= OCR_MAX_PAGES:
                if len(text) < 20:
                    over_limit.append(i + 1)
                continue
            try:
                pix = page.get_pixmap(dpi=OCR_DPI, colorspace=fitz.csGRAY)
                png = pix.tobytes("png")
            except Exception:
                logger.warning("Page rasterization failed for page %d", i + 1, exc_info=True)
                continue
            ocr_started += 1
            inflight.append((i, text, pool.submit(_ocr_image_bytes, png)))
            while len(inflight) >= OCR_WORKERS * 2:
                _collect(inflight.popleft())
        while inflight:
            _collect(inflight.popleft())

    pages: list[PageResult] = [
        PageResult(page_number=i + 1, text=texts[i], was_ocr=ocr_flags[i])
        for i in range(doc.page_count)
    ]
    if ocr_started:
        logger.info("OCR'd %d page(s) of %s", ocr_started, path.name)

    doc.close()

    if not any(p.text.strip() for p in pages):
        if scanned_without_ocr:
            raise ExtractionError(
                "This looks like a scanned PDF (the pages are images with no text layer), "
                "and OCR isn't available on the server because Tesseract isn't installed. "
                "Install it (e.g. `sudo apt-get install tesseract-ocr`) and upload the file again."
            )
        raise ExtractionError(
            "Couldn't find any readable text in this PDF. Text recognition (OCR) ran on its "
            "pages but found nothing - the scan may be blank, too blurry/low-resolution, or in "
            "a language OCR can't read."
        )

    notes: list[str] = []
    if over_limit:
        notes.append(
            f"Only the first {OCR_MAX_PAGES} scanned pages were OCR'd; pages "
            f"{_format_page_list(over_limit)} were not read."
        )
    if scanned_without_ocr:
        notes.append(
            f"Pages {_format_page_list(scanned_without_ocr)} are scanned images and OCR "
            "isn't installed on the server, so their content could not be read."
        )
    elif not over_limit:
        blank = [p.page_number for p in pages if not p.text.strip()]
        if blank:
            notes.append(
                f"Pages {_format_page_list(blank)} had no readable text (blank, image-only, "
                "or unrecognizable), so their content is not available."
            )

    full_text = "\n\n".join(f"[Page {p.page_number}]\n{p.text}" for p in pages if p.text.strip())
    return ExtractionResult(
        file_type="pdf", full_text=full_text, pages=pages, page_count=len(pages), notes=notes
    )


def extract_docx(path: Path) -> ExtractionResult:
    try:
        import docx
    except ImportError as exc:  # pragma: no cover
        raise ExtractionError("DOCX support isn't installed on the server.") from exc

    try:
        document = docx.Document(str(path))
    except Exception as exc:
        raise ExtractionError("This Word document looks corrupted and couldn't be opened.") from exc

    parts = [p.text for p in document.paragraphs if p.text.strip()]
    for table in document.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells]
            if any(cells):
                parts.append(" | ".join(cells))

    text = "\n".join(parts).strip()
    if not text:
        raise ExtractionError("This Word document appears to be empty.")
    return ExtractionResult(file_type="docx", full_text=text)


def extract_txt(path: Path) -> ExtractionResult:
    try:
        text = path.read_text(encoding="utf-8", errors="replace").strip()
    except Exception as exc:
        raise ExtractionError("Couldn't read this text file.") from exc
    if not text:
        raise ExtractionError("This text file is empty.")
    return ExtractionResult(file_type="txt", full_text=text)


def extract_csv(path: Path) -> ExtractionResult:
    try:
        with path.open(newline="", encoding="utf-8", errors="replace") as f:
            reader = csv.reader(f)
            rows = list(reader)
    except Exception as exc:
        raise ExtractionError("Couldn't parse this CSV file.") from exc

    if not rows:
        raise ExtractionError("This CSV file is empty.")

    lines = [", ".join(row) for row in rows]
    text = "\n".join(lines)
    return ExtractionResult(file_type="csv", full_text=text)


def extract_xlsx(path: Path) -> ExtractionResult:
    try:
        import openpyxl
    except ImportError as exc:  # pragma: no cover
        raise ExtractionError("Excel support isn't installed on the server.") from exc

    try:
        wb = openpyxl.load_workbook(str(path), data_only=True, read_only=True)
    except Exception as exc:
        raise ExtractionError("This Excel file looks corrupted and couldn't be opened.") from exc

    sections = []
    for sheet in wb.worksheets:
        lines = [f"--- Sheet: {sheet.title} ---"]
        has_data = False
        for row in sheet.iter_rows(values_only=True):
            if any(cell is not None for cell in row):
                has_data = True
                lines.append(", ".join("" if c is None else str(c) for c in row))
        if has_data:
            sections.append("\n".join(lines))

    if not sections:
        raise ExtractionError("This spreadsheet appears to be empty.")
    return ExtractionResult(file_type="xlsx", full_text="\n\n".join(sections))


def extract_pptx(path: Path) -> ExtractionResult:
    try:
        from pptx import Presentation
    except ImportError as exc:  # pragma: no cover
        raise ExtractionError("PowerPoint support isn't installed on the server.") from exc

    try:
        prs = Presentation(str(path))
    except Exception as exc:
        raise ExtractionError("This PowerPoint file looks corrupted and couldn't be opened.") from exc

    pages: list[PageResult] = []
    for i, slide in enumerate(prs.slides):
        chunks = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                t = shape.text_frame.text.strip()
                if t:
                    chunks.append(t)
        pages.append(PageResult(page_number=i + 1, text="\n".join(chunks)))

    if not any(p.text.strip() for p in pages):
        raise ExtractionError("Couldn't find any text on the slides in this presentation.")

    full_text = "\n\n".join(f"[Slide {p.page_number}]\n{p.text}" for p in pages if p.text.strip())
    return ExtractionResult(file_type="pptx", full_text=full_text, pages=pages, page_count=len(pages))


def extract_zip(path: Path) -> ExtractionResult:
    """Per spec: ZIP files just get their contents listed, not extracted."""
    try:
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
    except Exception as exc:
        raise ExtractionError("This ZIP file looks corrupted and couldn't be opened.") from exc

    if not names:
        raise ExtractionError("This ZIP file is empty.")

    listing = "\n".join(names[:500])
    if len(names) > 500:
        listing += f"\n… and {len(names) - 500} more files."
    return ExtractionResult(file_type="zip", full_text=f"Contents of archive:\n{listing}")


_OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def _strip_markup(markup: str) -> str:
    """HTML/XML -> readable text using only the stdlib."""
    import re
    from html import unescape

    markup = re.sub(r"(?is)<(script|style|head)[^>]*>.*?</\1>", " ", markup)
    markup = re.sub(r"(?i)<br\s*/?>|</(p|div|h[1-6]|li|tr|text:p|text:h|table)>", "\n", markup)
    text = unescape(re.sub(r"<[^>]+>", " ", markup))
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
    return "\n".join(ln for ln in lines if ln)


def extract_html(path: Path) -> ExtractionResult:
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:
        raise ExtractionError("Couldn't read this HTML file.") from exc
    text = _strip_markup(raw)
    if not text:
        raise ExtractionError("This HTML file has no readable text.")
    return ExtractionResult(file_type="html", full_text=text)


def extract_rtf(path: Path) -> ExtractionResult:
    import re

    try:
        raw = path.read_text(encoding="latin-1", errors="replace")
    except Exception as exc:
        raise ExtractionError("Couldn't read this RTF file.") from exc
    raw = re.sub(r"\\'([0-9a-fA-F]{2})", lambda m: bytes.fromhex(m.group(1)).decode("cp1252", "replace"), raw)
    raw = re.sub(r"\\(par|line)\b", "\n", raw)
    raw = re.sub(r"\{\\\*[^{}]*\}", "", raw)
    raw = re.sub(r"\\[a-zA-Z]+-?\d* ?", "", raw)
    text = re.sub(r"[{}]", "", raw)
    text = "\n".join(ln.strip() for ln in text.splitlines() if ln.strip())
    if not text:
        raise ExtractionError("This RTF file has no readable text.")
    return ExtractionResult(file_type="rtf", full_text=text)


def extract_odf(path: Path) -> ExtractionResult:
    """OpenDocument text/spreadsheet/presentation: text lives in content.xml."""
    try:
        with zipfile.ZipFile(path) as zf:
            xml = zf.read("content.xml").decode("utf-8", errors="replace")
    except Exception as exc:
        raise ExtractionError("This OpenDocument file looks corrupted and couldn't be opened.") from exc
    text = _strip_markup(xml)
    if not text:
        raise ExtractionError("This OpenDocument file appears to be empty.")
    return ExtractionResult(file_type="odf", full_text=text)


def extract_epub(path: Path) -> ExtractionResult:
    try:
        with zipfile.ZipFile(path) as zf:
            names = sorted(
                n for n in zf.namelist() if n.lower().endswith((".xhtml", ".html", ".htm"))
            )
            parts = [_strip_markup(zf.read(n).decode("utf-8", errors="replace")) for n in names]
    except Exception as exc:
        raise ExtractionError("This EPUB looks corrupted and couldn't be opened.") from exc
    text = "\n\n".join(p for p in parts if p)
    if not text:
        raise ExtractionError("Couldn't find any readable text in this EPUB.")
    return ExtractionResult(file_type="epub", full_text=text)


def extract_legacy(path: Path) -> ExtractionResult:
    raise ExtractionError(
        "This is an old binary Office format (.doc, .xls or .ppt) that can't be read directly. "
        "Open it and use Save As to convert it to .docx / .xlsx / .pptx (or PDF), then upload it again."
    )


def extract_media(path: Path) -> ExtractionResult:
    raise ExtractionError(
        "Audio and video files can't be transcribed or analyzed here. "
        "Upload a transcript (.txt/.srt) or a screenshot/frame as an image instead."
    )


def extract_other(path: Path) -> ExtractionResult:
    """Unknown extension: if the bytes look like text, read it as text (covers
    most source/config/log files); otherwise explain that it's unreadable."""
    try:
        head = path.read_bytes()[:8192]
    except Exception as exc:
        raise ExtractionError("Couldn't read this file.") from exc
    if head.startswith(_OLE_MAGIC):
        return extract_legacy(path)
    if head.startswith(b"%PDF"):
        return extract_pdf(path)
    if head.startswith(b"PK"):
        raise ExtractionError(
            f"'{path.suffix or 'This file'}' is a compressed/binary container I don't recognize, "
            "so I can't read its contents."
        )
    sample = head.decode("utf-8", errors="replace")
    bad = sample.count("\ufffd") + sum(1 for ch in sample if ord(ch) < 9 or 13 < ord(ch) < 32)
    if b"\x00" in head or (sample and bad / len(sample) > 0.05):
        raise ExtractionError(
            f"I can't read this file type ({path.suffix or 'no extension'}): it's a binary format "
            "that isn't text, a document, or an image."
        )
    result = extract_txt(path)
    result.file_type = "other"
    return result


_EXTRACTORS = {
    "pdf": extract_pdf,
    "docx": extract_docx,
    "txt": extract_txt,
    "csv": extract_csv,
    "xlsx": extract_xlsx,
    "pptx": extract_pptx,
    "zip": extract_zip,
    "html": extract_html,
    "rtf": extract_rtf,
    "odf": extract_odf,
    "epub": extract_epub,
    "legacy": extract_legacy,
    "media": extract_media,
    "other": extract_other,
}


def extract(path: Path, file_type: str, mime_type: str | None) -> ExtractionResult:
    if file_type == "image":
        return extract_image(path, mime_type)
    fn = _EXTRACTORS.get(file_type)
    if fn is None:
        raise UnsupportedFileError(f"No extractor registered for file type '{file_type}'.")
    return fn(path)


# --- Chunking --------------------------------------------------------------


@dataclass
class Chunk:
    text: str
    page_number: int | None


def _split_end(text: str, start: int, chunk_size: int) -> int:
    """End index for a chunk starting at `start`: prefers a paragraph, then
    sentence, then whitespace boundary in the back half of the window, so
    chunks don't cut words/sentences in half. Always > start + chunk_size/2."""
    hard_end = min(start + chunk_size, len(text))
    if hard_end == len(text):
        return hard_end
    floor = start + chunk_size // 2
    window = text[floor:hard_end]
    for sep in ("\n\n", "\n", ". ", " "):
        idx = window.rfind(sep)
        if idx != -1:
            return floor + idx + len(sep)
    return hard_end


def chunk_pages(
    pages: list[PageResult], chunk_size: int, overlap: int
) -> list[Chunk]:
    """Splits page text into overlapping chunks, keeping page numbers so
    retrieval results can cite "page N" and neighboring chunks can be merged."""
    chunks: list[Chunk] = []
    for page in pages:
        text = page.text.strip()
        if not text:
            continue
        if len(text) <= chunk_size:
            chunks.append(Chunk(text=text, page_number=page.page_number))
            continue
        start = 0
        while start < len(text):
            end = _split_end(text, start, chunk_size)
            piece = text[start:end].strip()
            if piece:
                chunks.append(Chunk(text=piece, page_number=page.page_number))
            if end >= len(text):
                break
            start = max(end - overlap, start + 1)
    return chunks


def chunk_plain_text(text: str, chunk_size: int, overlap: int) -> list[Chunk]:
    text = text.strip()
    chunks: list[Chunk] = []
    start = 0
    while start < len(text):
        end = _split_end(text, start, chunk_size)
        piece = text[start:end].strip()
        if piece:
            chunks.append(Chunk(text=piece, page_number=None))
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return chunks
