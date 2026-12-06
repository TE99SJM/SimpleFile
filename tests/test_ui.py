"""UI tests; skipped automatically when no display is available (use xvfb-run on Linux)."""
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
