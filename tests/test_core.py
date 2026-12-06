import os

import pytest

from app.core import (
    RenameError,
    RenameHistory,
    check_rename,
    human_size,
    list_folder,
    rename_path,
    validate_name,
)


@pytest.mark.parametrize("name", ["report.pdf", "a b c.txt", "résumé.docx", "no_ext", ".gitignore", "icon.txt.bak2", "COM10.txt"])
def test_valid_names(name):
    assert validate_name(name) is None


@pytest.mark.parametrize(
    "name",
    ["", "   ", "a<b", "a>b", 'a"b', "a/b", "a\\b", "a|b", "a?b", "a*b", "a:b", "bad\x01name",
     "trailing.", "trailing ", " leading", "CON", "nul.txt", "Lpt1.log", "aux .txt", "x" * 256, ".", ".."],
)
def test_invalid_names(name):
    assert validate_name(name) is not None


def test_rename_success(tmp_path):
    f = tmp_path / "old.txt"
    f.write_text("data")
    new = rename_path(str(f), "new.txt")
    assert new == str(tmp_path / "new.txt")
    assert not f.exists() and (tmp_path / "new.txt").read_text() == "data"


def test_rename_folder(tmp_path):
    d = tmp_path / "dir"
    d.mkdir()
    rename_path(str(d), "dir2")
    assert (tmp_path / "dir2").is_dir()


def test_never_overwrites(tmp_path):
    a, b = tmp_path / "a.txt", tmp_path / "b.txt"
    a.write_text("A")
    b.write_text("B")
    with pytest.raises(RenameError, match="already exists"):
        rename_path(str(a), "b.txt")
    assert a.read_text() == "A" and b.read_text() == "B"


def test_unchanged_and_missing(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("x")
    assert check_rename(str(f), "a.txt").unchanged
    assert not check_rename(str(tmp_path / "ghost.txt"), "x.txt").ok


def test_case_only_rename(tmp_path):
    f = tmp_path / "photo.jpg"
    f.write_text("x")
    rename_path(str(f), "Photo.jpg")
    assert "Photo.jpg" in os.listdir(tmp_path)


def test_extension_cannot_be_changed(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("x")
    for bad in ("a.md", "b", "b.TXT", "b.txt.md"):
        check = check_rename(str(f), bad)
        assert not check.ok and "extension cannot be changed" in check.message
    with pytest.raises(RenameError, match="extension cannot be changed"):
        rename_path(str(f), "a.md")
    assert f.exists()
    assert check_rename(str(f), "b.txt").ok
    assert check_rename(str(f), "b.v2.txt").ok  # dots inside the name are fine


def test_folders_and_extensionless_files_can_take_any_name(tmp_path):
    folder = tmp_path / "Photos"
    folder.mkdir()
    assert check_rename(str(folder), "Photos 2026.final").ok
    plain = tmp_path / "README"
    plain.write_text("x")
    assert check_rename(str(plain), "NOTES").ok
    assert not check_rename(str(plain), "NOTES.txt").ok


def test_illegal_name_rejected_without_changes(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("x")
    with pytest.raises(RenameError):
        rename_path(str(f), "a?.txt")
    assert f.exists()


def test_history_undo_in_order(tmp_path):
    f = tmp_path / "one.txt"
    f.write_text("x")
    h = RenameHistory()
    p2 = rename_path(str(f), "two.txt")
    h.record(str(f), p2)
    p3 = rename_path(p2, "three.txt")
    h.record(p2, p3)
    h.undo()
    assert (tmp_path / "two.txt").exists()
    h.undo()
    assert (tmp_path / "one.txt").exists()
    with pytest.raises(RenameError):
        h.undo()


def test_undo_refuses_to_overwrite(tmp_path):
    f = tmp_path / "one.txt"
    f.write_text("x")
    h = RenameHistory()
    p2 = rename_path(str(f), "two.txt")
    h.record(str(f), p2)
    f.write_text("someone else's file")
    with pytest.raises(RenameError, match="original name"):
        h.undo()
    assert f.read_text() == "someone else's file" and (tmp_path / "two.txt").exists()


def test_list_folder_order_and_hidden(tmp_path):
    (tmp_path / "b.txt").write_text("1")
    (tmp_path / "A.txt").write_text("22")
    (tmp_path / "zdir").mkdir()
    (tmp_path / ".hidden").write_text("h")
    names = [e.name for e in list_folder(str(tmp_path))]
    assert names == ["zdir", "A.txt", "b.txt"]
    assert ".hidden" in [e.name for e in list_folder(str(tmp_path), show_hidden=True)]


def test_human_size():
    assert human_size(512) == "512 B"
    assert human_size(2048) == "2.0 KB"


def test_move_path_moves_into_new_folder_and_never_overwrites(tmp_path):
    from app.core import move_path, unique_destination

    src = tmp_path / "pic.jpg"
    src.write_text("one")
    new = move_path(str(src), str(tmp_path / "Delete"))
    assert new == str(tmp_path / "Delete" / "pic.jpg") and not src.exists()
    src.write_text("two")
    again = move_path(str(src), str(tmp_path / "Delete"))  # same name already there
    assert again == str(tmp_path / "Delete" / "pic (2).jpg")
    assert (tmp_path / "Delete" / "pic.jpg").read_text() == "one"  # the first file was not touched
    assert unique_destination(str(tmp_path / "Delete"), "pic.jpg").endswith("pic (3).jpg")


def test_move_path_refuses_bad_moves(tmp_path):
    import pytest

    from app.core import RenameError, move_path

    f = tmp_path / "a.txt"
    f.write_text("x")
    with pytest.raises(RenameError, match="already in that folder"):
        move_path(str(f), str(tmp_path))
    folder = tmp_path / "Outer"
    (folder / "Inner").mkdir(parents=True)
    with pytest.raises(RenameError, match="into itself"):
        move_path(str(folder), str(folder / "Inner"))
    with pytest.raises(RenameError, match="no longer|moved or deleted"):
        move_path(str(tmp_path / "ghost.txt"), str(tmp_path / "X"))


def test_history_undoes_a_move_into_another_folder(tmp_path):
    from app.core import RenameHistory, move_path

    f = tmp_path / "a.txt"
    f.write_text("x")
    hist = RenameHistory()
    new = move_path(str(f), str(tmp_path / "Delete"))
    hist.record(str(f), new)
    now, before = hist.undo()
    assert f.exists() and not (tmp_path / "Delete" / "a.txt").exists() and before == str(f)
