"""UI tests; skipped automatically when no display is available (use xvfb-run on Linux)."""
import os
import tkinter as tk

import pytest

from app.settings import Settings
from app.ui import SimpleFileApp


@pytest.fixture
def app(tmp_path):
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display available")
    root.withdraw()
    folder = tmp_path / "files"
    folder.mkdir()
    for name in ("a.txt", "b.txt", "c.txt"):
        (folder / name).write_text(name)
    a = SimpleFileApp(root, str(folder), settings=Settings(tmp_path / "s.json"), quiet=True)
    a.folder_path = folder
    yield a
    try:
        root.destroy()
    except tk.TclError:
        pass


def test_rename_updates_disk_and_list(app):
    app.next_after.set(False)
    app.select_path(str(app.folder_path / "a.txt"))
    app.new_name.set("alpha.txt")
    assert app.do_rename()
    assert (app.folder_path / "alpha.txt").exists() and not (app.folder_path / "a.txt").exists()
    assert app.selected == str(app.folder_path / "alpha.txt")


def test_success_message_survives_queued_select_event(app):
    app.next_after.set(False)
    app.select_path(str(app.folder_path / "a.txt"))
    app.new_name.set("alpha.txt")
    app.do_rename()
    app.root.update()  # lets Tk deliver the queued <<TreeviewSelect>>
    assert app.message.cget("text").startswith("Renamed to")


def test_next_file_after_rename(app):
    app.next_after.set(True)
    app.select_path(str(app.folder_path / "a.txt"))
    app.new_name.set("zzz.txt")
    app.do_rename()
    # list is now b.txt, c.txt, zzz.txt; the file after a.txt was b.txt
    assert app.selected == str(app.folder_path / "b.txt")


def test_rename_button_tracks_validity(app):
    app.select_path(str(app.folder_path / "a.txt"))
    app.new_name.set("b.txt")  # collision
    assert "disabled" in app.rename_btn.state()
    app.new_name.set("fine.txt")
    assert "disabled" not in app.rename_btn.state()
    app.new_name.set("bad?.txt")
    assert "disabled" in app.rename_btn.state()


def test_undo_button_flow(app):
    app.next_after.set(False)
    app.select_path(str(app.folder_path / "a.txt"))
    app.new_name.set("alpha.txt")
    app.do_rename()
    assert app.do_undo()
    assert (app.folder_path / "a.txt").exists()


@pytest.fixture
def media_app(tmp_path, builders):
    from PIL import Image

    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display available")
    root.withdraw()
    folder = tmp_path / "media"
    folder.mkdir()
    Image.new("RGB", (300, 200), (20, 90, 160)).save(folder / "a photo.png")
    builders.avi(folder / "b clip.avi", frames=30, fps=10)
    builders.docx(folder / "c doc.docx", ["Hello"])
    (folder / "d archive.zip").write_bytes(b"PK")
    a = SimpleFileApp(root, str(folder), settings=Settings(tmp_path / "s.json"), quiet=True)
    a.folder_path = folder
    yield a
    try:
        a.close()
    except tk.TclError:
        pass


def _settle(app, ms=300):
    import time

    end = time.time() + ms / 1000
    while time.time() < end:
        app.root.update()
        time.sleep(0.01)


def test_slide_mode_navigation_and_filter(media_app):
    app = media_app
    app.set_slide_mode(True)
    assert app.slide_mode.get() and app.selected == str(app.folder_path / "a photo.png")
    assert app.counter.cget("text") == "1 of 3"  # the zip is filtered out
    app.step(1)
    assert app.selected == str(app.folder_path / "b clip.avi")
    app.step(1)
    app.step(1)  # clamps at the last item
    assert app.selected == str(app.folder_path / "c doc.docx") and app.counter.cget("text") == "3 of 3"
    app.media_only.set(False)
    app._on_filter_change()
    assert app.counter.cget("text") == "3 of 4"
    app.set_slide_mode(False)
    assert not app.slide_mode.get()


def test_filmstrip_thumbnails_load_in_background(media_app):
    app = media_app
    app.set_slide_mode(True)
    assert not app._thumb_labels  # thumbnails are off in the simple view
    app.show_strip.set(True)
    app._on_strip_toggle()
    _settle(app, 1500)
    assert set(app._thumb_labels) == {str(app.folder_path / n) for n in ("a photo.png", "b clip.avi", "c doc.docx")}
    assert all(str(app.folder_path / n) in app._thumbs for n in ("a photo.png", "b clip.avi", "c doc.docx"))


def test_video_plays_and_scrubs_then_stops_on_navigation(media_app):
    app = media_app
    app.set_slide_mode(True)
    app.step(1)
    app.refresh_preview()
    assert app.video is not None and app.preview.kind == "video"
    app.toggle_play()
    _settle(app, 500)
    assert app.playing and app.video.pos > 2
    app.toggle_play()
    assert not app.playing
    app.scrub.set(800)
    _settle(app, 100)
    assert 20 <= app.video.pos <= 26
    app.step(1)  # moving to another slide releases the video
    assert app.video is None and not app.playing


def test_rename_from_slide_view_advances_and_keeps_thumbnail(media_app):
    app = media_app
    app.set_slide_mode(True)
    app.show_strip.set(True)
    app._on_strip_toggle()
    _settle(app, 1200)
    old = str(app.folder_path / "a photo.png")
    assert old in app._thumbs
    app.new_name.set("Sunrise.png")
    assert app.do_rename()
    new = str(app.folder_path / "Sunrise.png")
    assert (app.folder_path / "Sunrise.png").exists() and new in app._thumbs and old not in app._thumbs
    assert app.selected == str(app.folder_path / "b clip.avi")  # advanced to the next slide


def test_document_pager(media_app, builders):
    app = media_app
    builders.pptx(app.folder_path / "e deck.pptx", [["One"], ["Two"], ["Three"]])
    app.refresh()
    app.select_path(str(app.folder_path / "e deck.pptx"))
    app.refresh_preview()
    assert app.preview.kind == "doc" and app.preview.pages == 3
    app.change_page(1)
    assert "Two" in app.text_widget.get("1.0", "end")
    assert app.page_label.cget("text") == "Slide 2 of 3"


def test_simple_view_hides_list_chrome_and_restores_it(media_app):
    app = media_app
    app.set_slide_mode(True)
    app.root.update()
    assert not app.bar.winfo_manager() and not app.bottom.winfo_manager()
    assert app.simple_top.winfo_manager() and app.folder_strip.winfo_manager() and app.actions.winfo_manager()
    assert app.folder_name.get() == app.folder_path.name
    app.set_slide_mode(False)
    app.root.update()
    assert app.bar.winfo_manager() and app.bottom.winfo_manager() and not app.simple_top.winfo_manager()


def test_rename_dialog_renames_and_closes(media_app):
    app = media_app
    app.set_slide_mode(True)
    app.open_rename_dialog()
    assert app._dialog_open()
    app.new_name.set("con.png")  # reserved Windows name is rejected and the window stays open
    assert not app.submit_rename_dialog() and app._dialog_open()
    app.new_name.set("Sunrise.png")
    assert app.submit_rename_dialog() and not app._dialog_open()
    assert (app.folder_path / "Sunrise.png").exists()


def test_settings_dialog_opens_and_closes(media_app):
    app = media_app
    app.open_settings()
    assert app._dialog_open()
    app._close_dialog()
    assert not app._dialog_open()
    assert app.undo_top.instate(["disabled"])


class _Ev:
    def __init__(self, keysym, state=0):
        self.keysym, self.state = keysym, state


def test_default_keys_navigate_in_simple_view(media_app):
    app = media_app
    app.set_slide_mode(True)
    assert app._on_key(_Ev("Right")) == "break"
    assert app.selected == str(app.folder_path / "b clip.avi")
    app._on_key(_Ev("Left"))
    assert app.selected == str(app.folder_path / "a photo.png")
    app._on_key(_Ev("Down"))
    assert app._dialog_open()
    app._close_dialog()


def test_custom_keys_take_effect_persist_and_update_tiles(media_app):
    app = media_app
    app.set_slide_mode(True)
    ok, _ = app.set_key("next", "d")
    assert ok and app._tile_keys["next"].cget("text") == "D"
    assert app._on_key(_Ev("d")) == "break" and app.selected == str(app.folder_path / "b clip.avi")
    assert app._on_key(_Ev("Right")) is None  # the old key no longer does anything
    assert app.selected == str(app.folder_path / "b clip.avi")
    assert app.settings.get("keys")["next"] == "d"
    app.reset_keys()
    assert app.keys == dict(__import__("app.keys", fromlist=["x"]).DEFAULTS)
    assert app._tile_keys["next"].cget("text") == "Right"


def test_custom_keys_are_ignored_while_typing_in_a_box(media_app):
    app = media_app
    app.set_slide_mode(True)
    app.set_key("next", "d")
    app._focus_class = lambda: "TEntry"  # the test window is withdrawn, so it cannot really take focus
    assert app._on_key(_Ev("d")) is None  # plain keys must not steal typing
    assert app.selected == str(app.folder_path / "a photo.png")


def test_recording_a_key_in_settings(media_app):
    app = media_app
    app.open_settings()
    app._start_recording("previous")
    assert app._record_key(_Ev("Shift_L", 1)) == "break" and app._recording == "previous"  # modifier alone waits
    assert app._record_key(_Ev("a")) == "break" and app._recording is None
    assert app.keys["previous"] == "a"
    app._start_recording("previous")
    app._record_key(_Ev("Escape"))  # cancel keeps the old key
    assert app.keys["previous"] == "a" and app._recording is None
    app._start_recording("next")
    app._record_key(_Ev("Tab"))  # reserved key is refused with a message
    assert app.keys["next"] == "Right"
    app._close_dialog()


def _button_texts(app):
    return [b.cget("text") for b in app.empty_buttons.winfo_children() if b.winfo_class() == "TButton"]


def test_folder_with_only_subfolders_explains_itself_and_lets_you_open_one(media_app):
    app = media_app
    root = app.folder_path.parent / "only_folders"
    (root / "Taxes 2026").mkdir(parents=True)
    (root / "Taxes 2026" / "return.png").write_bytes((app.folder_path / "a photo.png").read_bytes())
    app.set_slide_mode(True)
    app.load_folder(str(root))
    app.root.update()
    assert app.empty_frame.winfo_manager() == "place"
    assert "only folders" in app.empty_title.cget("text")
    assert "Taxes 2026" in _button_texts(app)
    app.load_folder(str(root / "Taxes 2026"))  # what the button does
    app.root.update()
    assert not app.empty_frame.winfo_manager()
    assert app.selected == str(root / "Taxes 2026" / "return.png")  # first item is selected automatically
    assert app.counter.cget("text") == "1 of 1"


def test_filter_hides_other_files_and_one_click_shows_them(media_app):
    app = media_app
    other = app.folder_path.parent / "other_files"
    other.mkdir()
    (other / "data.bin").write_bytes(b"\x00\x01")
    app.set_slide_mode(True)
    app.load_folder(str(other))
    app.root.update()
    assert "No photos, videos or documents" in app.empty_title.cget("text")
    assert "Show all file types" in _button_texts(app)
    app._show_all_types()
    assert app.selected == str(other / "data.bin") and not app.empty_frame.winfo_manager()


def _arrows(app, **assign):
    for arrow, action in assign.items():
        app.set_arrow(arrow, action)


def test_delete_arrow_moves_file_to_delete_folder_and_undo_restores_it(media_app):
    app = media_app
    app.set_slide_mode(True)
    _arrows(app, Left="delete")
    assert app.keys["delete"] == "Left" and app.keys["previous"] == ""
    first = app.folder_path / "a photo.png"
    assert app.selected == str(first)
    assert app._on_key(_Ev("Left")) == "break"
    assert not first.exists() and (app.folder_path / "Delete" / "a photo.png").exists()
    assert app.selected == str(app.folder_path / "b clip.avi")  # moved on to the next file
    assert app.undo_top.instate(["!disabled"])
    assert app.do_undo()
    assert first.exists() and not (app.folder_path / "Delete" / "a photo.png").exists()


def test_organize_and_send_to_chosen_folder(media_app, tmp_path):
    app = media_app
    app.set_slide_mode(True)
    _arrows(app, Up="organize", Right="move")
    assert app.send_selected("organize")
    assert (app.folder_path / "Organize" / "a photo.png").exists()
    dest = tmp_path / "Keep"
    app.set_destination(str(dest))
    assert app.dest_name.get() == "Keep"
    assert app.selected == str(app.folder_path / "b clip.avi")
    assert app._on_key(_Ev("Right")) == "break"
    assert (dest / "b clip.avi").exists()
    # the destination is remembered for this working folder and the tile names it
    assert "Keep" in app._tile_label("move")


def test_send_to_without_a_destination_reports_instead_of_moving(media_app):
    app = media_app
    app.set_slide_mode(True)
    before = sorted(p.name for p in app.folder_path.iterdir())
    assert not app.send_selected("move")  # quiet test mode never opens a dialog
    assert sorted(p.name for p in app.folder_path.iterdir()) == before


def test_neophoto_layout_changes_tiles_and_keeps_page_keys(media_app):
    app = media_app
    app.set_slide_mode(True)
    app.apply_preset("neophoto")
    assert app._tile_order() == ["delete", "organize", "rename", "move"]
    assert set(app._tile_keys) == {"delete", "organize", "rename", "move"}
    assert app._on_key(_Ev("Right")) == "break"  # now "send to", but no destination yet, so nothing moves
    assert (app.folder_path / "a photo.png").exists()
    app.reset_keys()
    assert app._tile_order() == ["previous", "next", "rename", "open"] or app._tile_order()[0] == "previous"


def test_arrow_dropdown_in_settings_updates_keys(media_app):
    app = media_app
    app.open_settings()
    box = app._arrow_boxes["Left"]
    assert box.get() == "Previous file"
    box.set("Delete (to Delete folder)")
    box.event_generate("<<ComboboxSelected>>")
    app.root.update()
    assert app.keys["delete"] == "Left" and app.keys["previous"] == ""
    app._arrow_boxes["Up"].set("Nothing")
    app._arrow_boxes["Up"].event_generate("<<ComboboxSelected>>")
    app.root.update()
    assert app.keys["open"] == ""
    app._close_dialog()


def test_rename_box_edits_only_the_name_and_keeps_the_extension(media_app):
    app = media_app
    app.set_slide_mode(True)
    start = app.selected
    ext = os.path.splitext(start)[1]
    assert app.new_stem.get() == os.path.splitext(os.path.basename(start))[0]
    app.new_stem.set("Sunset by the lake")
    assert app.new_name.get() == "Sunset by the lake" + ext
    app.new_stem.set("Sunset by the lake" + ext)  # typing the extension too does not double it
    assert app.new_name.get() == "Sunset by the lake" + ext
    app.new_stem.set("Sunset.txt")  # a different extension is only part of the name
    assert app.new_name.get() == "Sunset.txt" + ext
    app.new_stem.set("")
    assert app.new_name.get() == ""
    app.new_stem.set("Sunset by the lake")
    assert app.do_rename()
    assert (app.folder_path / ("Sunset by the lake" + ext)).exists()


def test_rename_window_shows_the_fixed_extension(media_app):
    app = media_app
    app.set_slide_mode(True)
    app.open_rename_dialog()
    app.root.update()
    labels = [w.cget("text") for w in _all_widgets(app._dialog) if w.winfo_class() == "Label"]
    assert os.path.splitext(app.selected)[1] in labels
    app._close_dialog()


def _all_widgets(w):
    for c in w.winfo_children():
        yield c
        yield from _all_widgets(c)
