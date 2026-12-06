"""Build previews of files for the UI. No Tk code here; results are plain data."""

from __future__ import annotations

import io
import os
from dataclasses import dataclass

from .core import format_time, human_size
from .documents import OFFICE_EXTENSIONS, DocumentError
from .documents import extract as extract_document
from .video import (
    VIDEO_EXTENSIONS,
    VideoClip,
    VideoError,
    frame_to_png,
)

DOCUMENT_EXTENSIONS = {
    ".pdf", ".txt", ".md", ".rtf", ".csv", ".log", ".json", ".xml", ".html", ".htm", ".ini", ".cfg", ".yaml", ".yml",
} | OFFICE_EXTENSIONS
THUMB_SIZE = 96
TEXT_LIMIT_BYTES = 64 * 1024
TEXT_LIMIT_LINES = 400
IMAGE_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".ico", ".ppm", ".pgm",
}


@dataclass
class Preview:
    kind: str  # "text", "image", "pdf", "video", "doc", "folder", "info", "error"
    info: str  # short description shown above the preview
    text: str = ""  # for kind == "text" or notes for "info"/"error"
    png: bytes = b""  # for kind == "image", "pdf", or "video" (poster frame)
    page: int = 0  # zero-based page shown (pdf, slides, sheets)
    pages: int = 0  # page count (pdf, slides, sheets)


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


def media_kind(path: str) -> str:
    """Classify by extension: 'folder', 'image', 'video', 'document', or 'other'."""
    if os.path.isdir(path):
        return "folder"
    ext = os.path.splitext(path)[1].lower()
    if ext in IMAGE_EXTENSIONS:
        return "image"
    if ext in VIDEO_EXTENSIONS:
        return "video"
    if ext in DOCUMENT_EXTENSIONS:
        return "document"
    return "other"


def _video_preview(path: str, box_w: int, box_h: int) -> Preview:
    clip = None
    try:
        clip = VideoClip(path)
        frame = clip.poster()
        if frame is None:
            raise VideoError("The first frame of this video could not be decoded.")
        return Preview("video", clip.describe(), png=frame_to_png(frame, box_w, box_h))
    except VideoError as exc:
        return Preview("info", "Video", text=f"{exc}\nUse Open to play it in your default player.")
    except ImportError:
        return Preview("info", "Video", text="Video preview needs OpenCV, which is not available.")
    finally:
        if clip:
            clip.close()


def _office_preview(path: str, ext: str, page: int) -> Preview:
    try:
        doc = extract_document(path, ext, page)
    except DocumentError as exc:
        return Preview("info", "Document", text=str(exc))
    info = doc.label
    if doc.pages > 1 or doc.page_name:
        info += f"  |  {doc.page_name or 'Page'} ({doc.page + 1} of {doc.pages})"
    return Preview("doc", info, text=doc.text, page=doc.page, pages=doc.pages)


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
        if ext in VIDEO_EXTENSIONS:
            return _video_preview(path, box_w, box_h)
        if ext in OFFICE_EXTENSIONS:
            return _office_preview(path, ext, page)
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


def _tile(label: str, color: str = "#d6d6d6"):
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (THUMB_SIZE, THUMB_SIZE), color)
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=20)
    except TypeError:  # very old Pillow
        font = ImageFont.load_default()
    draw.text((THUMB_SIZE / 2, THUMB_SIZE / 2), label[:5], fill="#444444", font=font, anchor="mm")
    return img


def make_thumbnail(path: str) -> bytes:
    """Return a square PNG thumbnail (THUMB_SIZE px) for any item. Never raises."""
    from PIL import Image, ImageDraw, ImageOps

    kind = media_kind(path)
    ext = os.path.splitext(path)[1][1:].upper()
    try:
        inner = None
        if kind == "folder":
            tile = _tile("FOLDER", "#e8d9a8")
        elif kind == "image":
            with Image.open(path) as img:
                img.load()
                inner = ImageOps.exif_transpose(img).convert("RGB")
        elif kind == "video":
            png = _video_preview(path, THUMB_SIZE * 2, THUMB_SIZE * 2).png
            inner = Image.open(io.BytesIO(png)).convert("RGB") if png else None
        elif path.lower().endswith(".pdf"):
            import pymupdf

            with pymupdf.open(path) as doc:
                if doc.needs_pass or doc.page_count == 0:
                    inner = None
                else:
                    pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(0.3, 0.3), alpha=False)
                    inner = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
        if kind == "folder":
            pass
        elif inner is None:
            tile = _tile(ext or "FILE")
        else:
            inner.thumbnail((THUMB_SIZE, THUMB_SIZE))
            tile = Image.new("RGB", (THUMB_SIZE, THUMB_SIZE), "#2b2b2b" if kind == "video" else "#d6d6d6")
            tile.paste(inner, ((THUMB_SIZE - inner.width) // 2, (THUMB_SIZE - inner.height) // 2))
            if kind == "video":
                d = ImageDraw.Draw(tile)
                d.polygon([(8, 70), (8, 90), (24, 80)], fill="#ffffff")
    except Exception:
        tile = _tile(ext or "FILE")
    buf = io.BytesIO()
    tile.save(buf, "PNG")
    return buf.getvalue()
