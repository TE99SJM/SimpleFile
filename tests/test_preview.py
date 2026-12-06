import pymupdf
from PIL import Image

from app.preview import build_preview, file_details


def test_text_preview(tmp_path):
    f = tmp_path / "n.txt"
    f.write_text("hello\nworld\n", encoding="utf-8")
    pv = build_preview(str(f))
    assert pv.kind == "text" and "hello" in pv.text


def test_text_without_known_extension(tmp_path):
    f = tmp_path / "README"
    f.write_text("plain words", encoding="utf-8")
    assert build_preview(str(f)).kind == "text"


def test_cp1252_text(tmp_path):
    f = tmp_path / "old.log"
    f.write_bytes("caf\xe9".encode("cp1252"))
    pv = build_preview(str(f))
    assert pv.kind == "text" and "caf" in pv.text


def test_long_text_is_shortened(tmp_path):
    f = tmp_path / "big.txt"
    f.write_text("\n".join(f"line {i}" for i in range(2000)))
    pv = build_preview(str(f))
    assert "shortened" in pv.text and "line 1999" not in pv.text


def test_binary_has_no_preview(tmp_path):
    f = tmp_path / "x.bin"
    f.write_bytes(bytes(range(256)))
    assert build_preview(str(f)).kind == "info"


def test_image_preview_scales(tmp_path):
    f = tmp_path / "p.png"
    Image.new("RGB", (2000, 1000), (255, 0, 0)).save(f)
    pv = build_preview(str(f), 400, 400)
    assert pv.kind == "image"
    import io

    w, h = Image.open(io.BytesIO(pv.png)).size
    assert w <= 400 and h <= 400 and "2000 x 1000" in pv.info


def test_corrupt_image_is_error_not_crash(tmp_path):
    f = tmp_path / "bad.png"
    f.write_bytes(b"not a png")
    assert build_preview(str(f)).kind == "error"


def make_pdf(path, pages=3):
    doc = pymupdf.open()
    for i in range(pages):
        doc.new_page().insert_text((72, 100), f"Page {i + 1}")
    doc.set_metadata({"title": "My Title"})
    doc.save(path)
    doc.close()


def test_pdf_preview_and_paging(tmp_path):
    f = tmp_path / "d.pdf"
    make_pdf(str(f))
    pv = build_preview(str(f), 500, 500, page=0)
    assert pv.kind == "pdf" and pv.pages == 3 and pv.png[:4] == b"\x89PNG" and "My Title" in pv.info
    assert build_preview(str(f), 500, 500, page=2).page == 2
    assert build_preview(str(f), 500, 500, page=99).page == 2  # clamped


def test_encrypted_pdf(tmp_path):
    src = tmp_path / "s.pdf"
    make_pdf(str(src), 1)
    doc = pymupdf.open(str(src))
    enc = tmp_path / "e.pdf"
    doc.save(str(enc), encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="pw", owner_pw="pw")
    doc.close()
    assert build_preview(str(enc)).kind == "info"


def test_corrupt_pdf(tmp_path):
    f = tmp_path / "bad.pdf"
    f.write_bytes(b"%PDF-garbage")
    assert build_preview(str(f)).kind in ("error", "info")


def test_folder_preview(tmp_path):
    (tmp_path / "a").write_text("1")
    pv = build_preview(str(tmp_path))
    assert pv.kind == "folder" and "1 item" in pv.info


def test_file_details(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("12345")
    assert "TXT file" in file_details(str(f)) and "5 B" in file_details(str(f))
