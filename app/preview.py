"""Build previews of files for the UI. No Tk code here; results are plain data."""

from __future__ import annotations

import io
import os
from dataclasses import dataclass

from .core import format_time, human_size

TEXT_LIMIT_BYTES = 64 * 1024
TEXT_LIMIT_LINES = 400
IMAGE_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".ico", ".ppm", ".pgm",
}


@dataclass
class Preview:
    kind: str  # "text", "image", "pdf", "folder", "info", "error"
    info: str  # short description shown above the preview
    text: str = ""  # for kind == "text" or notes for "info"/"error"
    png: bytes = b""  # for kind == "image" or "pdf"
    page: int = 0  # zero-based page shown (pdf)
    pages: int = 0  # page count (pdf)


def file_details(path: str) -> str:
    try:
        st = os.stat(path)
    except OSError as exc:
        return f"Cannot read details: {exc.strerror or exc}"
    kind = "Folder" if os.path.isdir(path) else (os.path.splitext(path)[1][1:].upper() + " file").strip()
    parts = [kind or "File"]
    if not os.path.isdir(path):
        parts.append(human_size(st.st_size))
    parts.append("modified " + format_time(st.st_mtime))
    return "  |  ".join(parts)


def _decode_text(data: bytes) -> str | None:
    """Return text if `data` looks like readable text, otherwise None."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return data.decode("utf-16")
        except UnicodeError:
            return None
    if b"\x00" in data:
        return None
    for enc in ("utf-8-sig", "cp1252"):
        try:
            text = data.decode(enc)
            break
        except UnicodeError:
            continue
    else:
        return None
    control = sum(1 for c in text if ord(c) < 32 and c not in "\t\r\n\f")
    if text and control / len(text) > 0.02:
        return None
    return text


def _fit_scale(w: float, h: float, box_w: int, box_h: int) -> float:
    return max(0.05, min(box_w / max(w, 1), box_h / max(h, 1), 4.0))


def _image_preview(path: str, box_w: int, box_h: int) -> Preview:
    from PIL import Image, ImageOps

    with Image.open(path) as img:
        fmt = img.format or "image"
        width, height = img.size
        frames = getattr(img, "n_frames", 1)
        img.load()
        img = ImageOps.exif_transpose(img)
        if img.mode not in ("RGB", "RGBA", "L"):
            img = img.convert("RGBA")
        img.thumbnail((max(box_w, 50), max(box_h, 50)))
        buf = io.BytesIO()
        img.save(buf, "PNG")
    extra = f", {frames} frames (first shown)" if frames > 1 else ""
    return Preview("image", f"{fmt} image, {width} x {height} px{extra}", png=buf.getvalue())


def _pdf_preview(path: str, box_w: int, box_h: int, page: int) -> Preview:
    import pymupdf

    with pymupdf.open(path) as doc:
        if doc.needs_pass:
            return Preview("info", "Password-protected PDF", text="This PDF is encrypted, so no preview is available.")
        pages = doc.page_count
        if pages == 0:
            return Preview("info", "PDF with no pages", text="This PDF has no pages.")
        page = max(0, min(page, pages - 1))
        pg = doc[page]
        scale = _fit_scale(pg.rect.width, pg.rect.height, box_w, box_h)
        pix = pg.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
        title = (doc.metadata or {}).get("title") or ""
        info = f"PDF, {pages} page{'s' if pages != 1 else ''}"
        if title.strip():
            info += f'  |  title: "{title.strip()}"'
        return Preview("pdf", info, png=pix.tobytes("png"), page=page, pages=pages)


def _text_preview(data: bytes, truncated: bool) -> Preview | None:
    text = _decode_text(data)
    if text is None:
        return None
    lines = text.splitlines()
    cut = truncated or len(lines) > TEXT_LIMIT_LINES
    shown = "\n".join(lines[:TEXT_LIMIT_LINES])
    if cut:
        shown += "\n\n... (preview shortened)"
    return Preview("text", f"Text, showing first {min(len(lines), TEXT_LIMIT_LINES)} line(s)", text=shown)


def build_preview(path: str, box_w: int = 600, box_h: int = 500, page: int = 0) -> Preview:
    """Return a preview for `path`. Never raises; problems become kind == 'error' or 'info'."""
    try:
        if os.path.isdir(path):
            try:
                count = sum(1 for _ in os.scandir(path))
                return Preview("folder", f"Folder with {count} item{'s' if count != 1 else ''}",
                               text="Double-click the folder to open it.")
            except OSError as exc:
                return Preview("error", "Folder", text=f"Cannot read this folder: {exc.strerror or exc}")
        ext = os.path.splitext(path)[1].lower()
        if ext == ".pdf":
            try:
                return _pdf_preview(path, box_w, box_h, page)
            except ImportError:
                return Preview("info", "PDF", text="PDF preview needs PyMuPDF, which is not available.")
            except Exception as exc:  # corrupt PDFs raise many kinds of errors
                return Preview("error", "PDF", text=f"This PDF could not be previewed: {exc}")
        if ext in IMAGE_EXTENSIONS:
            try:
                return _image_preview(path, box_w, box_h)
            except ImportError:
                return Preview("info", "Image", text="Image preview needs Pillow, which is not available.")
            except Exception as exc:
                return Preview("error", "Image", text=f"This image could not be previewed: {exc}")
        with open(path, "rb") as fh:
            data = fh.read(TEXT_LIMIT_BYTES + 1)
        truncated = len(data) > TEXT_LIMIT_BYTES
        pv = _text_preview(data[:TEXT_LIMIT_BYTES], truncated)
        if pv:
            return pv
        return Preview("info", "No preview available",
                       text="SimpleFile cannot show the contents of this kind of file.\nYou can still open it or rename it.")
    except PermissionError:
        return Preview("error", "Cannot open", text="Windows will not let SimpleFile read this file.")
    except OSError as exc:
        return Preview("error", "Cannot open", text=f"Cannot read this file: {exc.strerror or exc}")
