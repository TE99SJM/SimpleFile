import pytest

from app.documents import DocumentError, extract
from app.preview import THUMB_SIZE, build_preview, make_thumbnail, media_kind
from app.video import (
    VideoClip,
    VideoError,
    fit_size,
    format_duration,
    frame_to_png,
    frame_to_ppm,
)
from tests.conftest import png_size


def test_video_clip_properties_and_playback(tmp_path, builders):
    f = builders.avi(tmp_path / "clip.avi", frames=30, fps=10)
    clip = VideoClip(str(f))
    assert clip.frames == 30 and clip.fps == 10 and (clip.width, clip.height) == (320, 200)
    assert clip.describe().startswith("Video, 0:03")
    first = clip.read_frame()
    assert first is not None and clip.pos == 1
    assert clip.skip_frame() and clip.pos == 2
    clip.seek_fraction(0.5)
    assert 13 <= clip.pos <= 16 and clip.read_frame() is not None
    clip.seek(10_000)  # clamped
    assert clip.pos == 29
    clip.close()


def test_video_reads_to_end(tmp_path, builders):
    clip = VideoClip(str(builders.avi(tmp_path / "c.avi", frames=5)))
    n = 0
    while clip.read_frame() is not None:
        n += 1
    assert n == 5
    clip.close()


def test_ppm_and_png_fit_the_box(tmp_path, builders):
    clip = VideoClip(str(builders.avi(tmp_path / "c.avi", size=(640, 400))))
    frame = clip.poster()
    ppm = frame_to_ppm(frame, 320, 320)
    assert ppm.startswith(b"P6 320 200 255\n") and len(ppm) == len(b"P6 320 200 255\n") + 320 * 200 * 3
    assert png_size(frame_to_png(frame, 1000, 1000)) == (640, 400)  # PNG poster never upscales
    clip.close()


def test_corrupt_video_is_a_friendly_error(tmp_path):
    f = tmp_path / "bad.mp4"
    f.write_bytes(b"this is not a video" * 10)
    with pytest.raises(VideoError):
        VideoClip(str(f))
    pv = build_preview(str(f))
    assert pv.kind == "info" and "Open" in pv.text


def test_video_preview(tmp_path, builders):
    f = builders.avi(tmp_path / "c.avi")
    pv = build_preview(str(f), 400, 300)
    assert pv.kind == "video" and pv.png[:4] == b"\x89PNG" and "320 x 200" in pv.info


def test_helpers():
    assert format_duration(65) == "1:05" and format_duration(3725) == "1:02:05"
    assert fit_size(1000, 500, 100, 100) == (100, 50)


def test_docx(tmp_path, builders):
    f = builders.docx(tmp_path / "a.docx", ["Hello", "World"])
    d = extract(str(f), ".docx")
    assert d.label == "Word document" and d.text == "Hello\nWorld"
    pv = build_preview(str(f))
    assert pv.kind == "doc" and "Hello" in pv.text


def test_pptx_pages(tmp_path, builders):
    f = builders.pptx(tmp_path / "s.pptx", [["Title one"], ["Second", "bullet"], ["Third"]])
    d = extract(str(f), ".pptx", page=1)
    assert d.pages == 3 and d.page == 1 and d.text == "Second\nbullet" and d.page_name == "Slide 2"
    assert extract(str(f), ".pptx", page=99).page == 2  # clamped
    pv = build_preview(str(f), page=2)
    assert pv.kind == "doc" and pv.pages == 3 and "Slide 3" in pv.info


def test_xlsx(tmp_path, builders):
    f = builders.xlsx(tmp_path / "b.xlsx", [["Item", "Cost"], ["Lumber", 120], ["Nails", 8.5]])
    d = extract(str(f), ".xlsx")
    assert d.page_name == "Budget"
    assert d.text.splitlines() == ["Item | Cost", "Lumber | 120", "Nails | 8.5"]


def test_odt(tmp_path, builders):
    f = builders.odt(tmp_path / "a.odt", ["One", "Two"])
    assert extract(str(f), ".odt").text == "One\nTwo"


def test_damaged_documents(tmp_path):
    bad = tmp_path / "bad.docx"
    bad.write_bytes(b"not a zip")
    with pytest.raises(DocumentError):
        extract(str(bad), ".docx")
    pv = build_preview(str(bad))
    assert pv.kind == "info" and "not a valid document" in pv.text


def test_missing_parts_and_xml_errors(tmp_path):
    import zipfile

    f = tmp_path / "empty.docx"
    with zipfile.ZipFile(f, "w") as z:
        z.writestr("other.txt", "x")
    with pytest.raises(DocumentError):
        extract(str(f), ".docx")
    g = tmp_path / "broken.docx"
    with zipfile.ZipFile(g, "w") as z:
        z.writestr("word/document.xml", "<w:document")
    with pytest.raises(DocumentError, match="damaged"):
        extract(str(g), ".docx")


def test_media_kind(tmp_path):
    for name, kind in [("a.PNG", "image"), ("b.mp4", "video"), ("c.docx", "document"), ("d.pdf", "document"),
                       ("e.zip", "other")]:
        (tmp_path / name).write_bytes(b"x")
        assert media_kind(str(tmp_path / name)) == kind
    assert media_kind(str(tmp_path)) == "folder"


def test_thumbnails_are_square_pngs(tmp_path, builders):
    from PIL import Image

    Image.new("RGB", (500, 200), (10, 200, 10)).save(tmp_path / "p.png")
    builders.avi(tmp_path / "v.avi")
    builders.docx(tmp_path / "d.docx", ["x"])
    (tmp_path / "zip.zip").write_bytes(b"PK")
    (tmp_path / "sub").mkdir()
    for name in ("p.png", "v.avi", "d.docx", "zip.zip", "sub"):
        assert png_size(make_thumbnail(str(tmp_path / name))) == (THUMB_SIZE, THUMB_SIZE)


def test_thumbnail_of_corrupt_files_does_not_raise(tmp_path):
    for name in ("bad.png", "bad.pdf", "bad.mp4", "bad.docx"):
        (tmp_path / name).write_bytes(b"garbage")
        assert png_size(make_thumbnail(str(tmp_path / name))) == (THUMB_SIZE, THUMB_SIZE)
