import io
import zipfile

import pytest


def make_avi(path, frames=30, size=(320, 200), fps=10):
    import cv2
    import numpy as np

    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, size)
    for i in range(frames):
        frame = np.full((size[1], size[0], 3), (i * 8 % 255, 100, 200 - i * 5), np.uint8)
        cv2.putText(frame, str(i), (20, 100), cv2.FONT_HERSHEY_SIMPLEX, 2, (255, 255, 255), 3)
        w.write(frame)
    w.release()
    return path


def _zip(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return path


def make_docx(path, paragraphs):
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    return _zip(path, {"word/document.xml": f"<w:document {ns}><w:body>{body}</w:body></w:document>"})


def make_pptx(path, slides):
    ns = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
    files = {}
    for i, lines in enumerate(slides, 1):
        paras = "".join(f"<a:p><a:r><a:t>{t}</a:t></a:r></a:p>" for t in lines)
        files[f"ppt/slides/slide{i}.xml"] = f"<sld {ns}>{paras}</sld>"
    return _zip(path, files)


def make_xlsx(path, rows, sheet_name="Budget"):
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    strings, sheet_rows = [], []
    for r, row in enumerate(rows, 1):
        cells = []
        for c, val in enumerate(row):
            ref = f"{chr(65 + c)}{r}"
            if isinstance(val, str):
                strings.append(val)
                cells.append(f'<c r="{ref}" t="s"><v>{len(strings) - 1}</v></c>')
            else:
                cells.append(f'<c r="{ref}"><v>{val}</v></c>')
        sheet_rows.append(f'<row r="{r}">{"".join(cells)}</row>')
    sst = "".join(f"<si><t>{s}</t></si>" for s in strings)
    return _zip(path, {
        "xl/workbook.xml": f'<workbook {ns}><sheets><sheet name="{sheet_name}" sheetId="1"/></sheets></workbook>',
        "xl/sharedStrings.xml": f"<sst {ns}>{sst}</sst>",
        "xl/worksheets/sheet1.xml": f"<worksheet {ns}><sheetData>{''.join(sheet_rows)}</sheetData></worksheet>",
    })


def make_odt(path, paragraphs):
    ns = 'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"'
    body = "".join(f"<text:p>{p}</text:p>" for p in paragraphs)
    return _zip(path, {"content.xml": f"<doc {ns}><body>{body}</body></doc>"})


@pytest.fixture
def builders():
    class B:
        avi = staticmethod(make_avi)
        docx = staticmethod(make_docx)
        pptx = staticmethod(make_pptx)
        xlsx = staticmethod(make_xlsx)
        odt = staticmethod(make_odt)

    return B


def png_size(data):
    from PIL import Image

    return Image.open(io.BytesIO(data)).size
