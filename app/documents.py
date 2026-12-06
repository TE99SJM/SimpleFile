"""Plain-text extraction from Office and OpenDocument files using only the standard library."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass

OFFICE_EXTENSIONS = {".docx", ".pptx", ".xlsx", ".odt", ".odp", ".ods"}
MAX_MEMBER_BYTES = 30 * 1024 * 1024
MAX_CHARS = 60_000
MAX_ROWS = 100
MAX_COLS = 20

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
TEXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
DRAW = "{urn:oasis:names:tc:opendocument:xmlns:drawing:1.0}"
TABLE = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"


class DocumentError(Exception):
    """The document could not be read; the message is safe to show the user."""


@dataclass
class DocText:
    label: str  # e.g. "Word document"
    text: str
    page: int = 0
    pages: int = 1
    page_name: str = ""  # e.g. "Slide 2" or sheet name


def _read(zf: zipfile.ZipFile, name: str) -> ET.Element:
    try:
        info = zf.getinfo(name)
    except KeyError:
        raise DocumentError("This file is missing parts that a valid document needs.") from None
    if info.file_size > MAX_MEMBER_BYTES:
        raise DocumentError("This document is too large to preview. You can still open or rename it.")
    try:
        return ET.fromstring(zf.read(name))
    except ET.ParseError:
        raise DocumentError("This document's contents are damaged, so it cannot be previewed.") from None


def _numbered(zf: zipfile.ZipFile, pattern: str) -> list[str]:
    rx = re.compile(pattern)
    found = [(int(m.group(1)), n) for n in zf.namelist() if (m := rx.fullmatch(n))]
    return [n for _, n in sorted(found)]


def _clip(text: str) -> str:
    if len(text) > MAX_CHARS:
        return text[:MAX_CHARS] + "\n\n... (preview shortened)"
    return text


def _docx(zf: zipfile.ZipFile) -> DocText:
    root = _read(zf, "word/document.xml")
    paras = []
    for p in root.iter(W + "p"):
        buf = []
        for el in p.iter():
            if el.tag == W + "t" and el.text:
                buf.append(el.text)
            elif el.tag == W + "tab":
                buf.append("\t")
            elif el.tag in (W + "br", W + "cr"):
                buf.append("\n")
        paras.append("".join(buf))
    text = "\n".join(paras).strip()
    return DocText("Word document", _clip(text or "(This document has no text.)"))


def _pptx(zf: zipfile.ZipFile, page: int) -> DocText:
    slides = _numbered(zf, r"ppt/slides/slide(\d+)\.xml")
    if not slides:
        raise DocumentError("This presentation has no slides.")
    page = max(0, min(page, len(slides) - 1))
    root = _read(zf, slides[page])
    paras = []
    for p in root.iter(A + "p"):
        line = "".join(t.text or "" for t in p.iter(A + "t")).strip()
        if line:
            paras.append(line)
    return DocText("PowerPoint presentation", _clip("\n".join(paras) or "(This slide has no text.)"),
                   page, len(slides), f"Slide {page + 1}")


def _col_index(ref: str) -> int:
    letters = re.match(r"[A-Za-z]+", ref or "")
    n = 0
    for ch in (letters.group(0).upper() if letters else "A"):
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def _grid_text(rows: list[list[str]]) -> str:
    rows = rows[:MAX_ROWS]
    lines = [" | ".join(cell for cell in row[:MAX_COLS]).rstrip(" |") for row in rows]
    return "\n".join(lines).strip() or "(This sheet is empty.)"


def _xlsx(zf: zipfile.ZipFile, page: int) -> DocText:
    sheets = _numbered(zf, r"xl/worksheets/sheet(\d+)\.xml")
    if not sheets:
        raise DocumentError("This workbook has no sheets.")
    page = max(0, min(page, len(sheets) - 1))
    shared: list[str] = []
    if "xl/sharedStrings.xml" in zf.namelist():
        for si in _read(zf, "xl/sharedStrings.xml").iter(S + "si"):
            shared.append("".join(t.text or "" for t in si.iter(S + "t")))
    names: list[str] = []
    if "xl/workbook.xml" in zf.namelist():
        names = [s.get("name", "") for s in _read(zf, "xl/workbook.xml").iter(S + "sheet")]
    root = _read(zf, sheets[page])
    grid: dict[int, dict[int, str]] = {}
    for row in root.iter(S + "row"):
        r = int(row.get("r", len(grid) + 1)) - 1
        if r >= MAX_ROWS:
            break
        for c in row.iter(S + "c"):
            kind = c.get("t")
            if kind == "inlineStr":
                val = "".join(t.text or "" for t in c.iter(S + "t"))
            else:
                v = c.find(S + "v")
                val = v.text if v is not None and v.text else ""
                if kind == "s" and val.isdigit() and int(val) < len(shared):
                    val = shared[int(val)]
            if val != "":
                grid.setdefault(r, {})[_col_index(c.get("r", ""))] = val.replace("\n", " ")
    rows: list[list[str]] = []
    for r in range(max(grid) + 1 if grid else 0):
        cols = grid.get(r, {})
        width = min((max(cols) + 1) if cols else 0, MAX_COLS)
        rows.append([cols.get(i, "") for i in range(width)])
    name = names[page] if page < len(names) else f"Sheet {page + 1}"
    return DocText("Excel workbook", _clip(_grid_text(rows)), page, len(sheets), name)


def _odf_text(el: ET.Element) -> str:
    return "".join(el.itertext()).strip()


def _odf(zf: zipfile.ZipFile, ext: str, page: int) -> DocText:
    root = _read(zf, "content.xml")
    if ext == ".odp":
        pages = list(root.iter(DRAW + "page"))
        if not pages:
            raise DocumentError("This presentation has no slides.")
        page = max(0, min(page, len(pages) - 1))
        paras = [_odf_text(p) for p in pages[page].iter() if p.tag in (TEXT + "p", TEXT + "h")]
        return DocText("OpenDocument presentation", _clip("\n".join(x for x in paras if x) or "(This slide has no text.)"),
                       page, len(pages), f"Slide {page + 1}")
    if ext == ".ods":
        tables = list(root.iter(TABLE + "table"))
        if not tables:
            raise DocumentError("This spreadsheet has no sheets.")
        page = max(0, min(page, len(tables) - 1))
        rows = []
        for row in tables[page].iter(TABLE + "table-row"):
            rows.append([_odf_text(c).replace("\n", " ") for c in row.iter(TABLE + "table-cell")])
            if len(rows) >= MAX_ROWS:
                break
        name = tables[page].get(TABLE + "name") or f"Sheet {page + 1}"
        return DocText("OpenDocument spreadsheet", _clip(_grid_text(rows)), page, len(tables), name)
    paras = [_odf_text(p) for p in root.iter() if p.tag in (TEXT + "p", TEXT + "h")]
    return DocText("OpenDocument text", _clip("\n".join(paras).strip() or "(This document has no text.)"))


def extract(path: str, ext: str, page: int = 0) -> DocText:
    """Return the text of an Office/OpenDocument file. `ext` is the lower-case extension, with the dot."""
    try:
        with zipfile.ZipFile(path) as zf:
            if ext == ".docx":
                return _docx(zf)
            if ext == ".pptx":
                return _pptx(zf, page)
            if ext == ".xlsx":
                return _xlsx(zf, page)
            if ext in (".odt", ".odp", ".ods"):
                return _odf(zf, ext, page)
    except zipfile.BadZipFile:
        raise DocumentError("This file is not a valid document (it may be damaged or password-protected).") from None
    raise DocumentError("Unsupported document type.")
