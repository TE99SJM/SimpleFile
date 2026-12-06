"""Rename and folder-listing logic. No UI code here so it can be tested headless."""

from __future__ import annotations

import os
import shutil
import stat
from dataclasses import dataclass
from datetime import datetime

INVALID_CHARS = '<>:"/\\|?*'
RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"} | {
    f"{base}{i}" for base in ("COM", "LPT") for i in range(1, 10)
}
MAX_NAME_LENGTH = 255
MAX_PATH_LENGTH = 259  # classic Windows MAX_PATH minus the terminator


class RenameError(Exception):
    """A rename could not be done; the message is safe to show the user."""


def validate_name(name: str) -> str | None:
    """Return a plain-language problem with `name`, or None if it is a legal Windows file name."""
    if name == "" or name.strip() == "":
        return "The name cannot be empty."
    bad = sorted({c for c in name if c in INVALID_CHARS})
    if bad:
        return "These characters are not allowed in Windows file names: " + " ".join(bad)
    if any(ord(c) < 32 for c in name):
        return "The name contains a control character."
    if len(name) > MAX_NAME_LENGTH:
        return f"The name is too long ({len(name)} characters; the limit is {MAX_NAME_LENGTH})."
    if name.endswith((" ", ".")):
        return "Windows does not allow a name to end with a space or a dot."
    if name.startswith(" "):
        return "The name cannot start with a space."
    if name in (".", ".."):
        return "That is not a valid file name."
    stem = name.split(".", 1)[0].rstrip(" ").upper()
    if stem in RESERVED_NAMES:
        return f'"{stem}" is a reserved Windows device name.'
    return None


@dataclass
class RenameCheck:
    ok: bool
    message: str
    new_path: str = ""
    warning: str = ""
    unchanged: bool = False


def _same_file(a: str, b: str) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def check_rename(old_path: str, new_name: str) -> RenameCheck:
    """Decide whether `old_path` can be renamed to `new_name`, without touching the disk."""
    old_path = os.path.abspath(old_path)
    old_name = os.path.basename(old_path)
    if not os.path.lexists(old_path):
        return RenameCheck(False, "The selected item no longer exists. Refresh the list.")
    if new_name == old_name:
        return RenameCheck(False, "That is already the name.", old_path, unchanged=True)
    problem = validate_name(new_name)
    if problem:
        return RenameCheck(False, problem)
    new_path = os.path.join(os.path.dirname(old_path), new_name)
    if os.name == "nt" and len(new_path) > MAX_PATH_LENGTH:
        return RenameCheck(
            False, f"The full path would be {len(new_path)} characters; Windows allows {MAX_PATH_LENGTH}."
        )
    if os.path.lexists(new_path) and not _same_file(old_path, new_path):
        return RenameCheck(False, f'"{new_name}" already exists in this folder.')
    warning = ""
    if not os.path.isdir(old_path):
        old_ext = os.path.splitext(old_name)[1].lower()
        new_ext = os.path.splitext(new_name)[1].lower()
        if old_ext != new_ext:
            warning = (
                f"The file type changes from '{old_ext or 'none'}' to '{new_ext or 'none'}'. "
                "The file may not open correctly."
            )
    return RenameCheck(True, "Ready to rename.", new_path, warning)


def rename_path(old_path: str, new_name: str) -> str:
    """Rename `old_path` to `new_name` in the same folder. Returns the new full path. Never overwrites."""
    check = check_rename(old_path, new_name)
    if not check.ok:
        raise RenameError(check.message)
    old_path = os.path.abspath(old_path)
    try:
        os.rename(old_path, check.new_path)  # fails if the target exists on Windows
    except PermissionError:
        raise RenameError(
            "Windows would not allow the rename. The file may be open in another program, "
            "or you may not have permission."
        ) from None
    except FileNotFoundError:
        raise RenameError("The file was moved or deleted before it could be renamed.") from None
    except OSError as exc:
        raise RenameError(f"The rename failed: {exc.strerror or exc}") from None
    return check.new_path


def unique_destination(dest_dir: str, name: str) -> str:
    """A path in `dest_dir` for `name` that does not exist yet: 'name', then 'name (2)', 'name (3)', ..."""
    stem, ext = os.path.splitext(name)
    candidate = os.path.join(dest_dir, name)
    n = 2
    while os.path.lexists(candidate):
        candidate = os.path.join(dest_dir, f"{stem} ({n}){ext}")
        n += 1
    return candidate


def move_path(path: str, dest_dir: str) -> str:
    """Move a file or folder into `dest_dir` (made if missing). Never overwrites: a clash gets ' (2)'.

    Returns the new full path. Raises RenameError with a plain-language message."""
    path = os.path.abspath(path)
    dest_dir = os.path.abspath(dest_dir)
    if not os.path.lexists(path):
        raise RenameError("The file was moved or deleted before it could be moved.")
    if os.path.dirname(path) == dest_dir:
        raise RenameError("That file is already in that folder.")
    if os.path.isdir(path) and (dest_dir + os.sep).startswith(path + os.sep):
        raise RenameError("A folder cannot be moved into itself.")
    try:
        os.makedirs(dest_dir, exist_ok=True)
        target = unique_destination(dest_dir, os.path.basename(path))
        if len(target) > MAX_PATH_LENGTH and os.name == "nt":
            raise RenameError("The destination path would be too long for Windows.")
        shutil.move(path, target)
    except RenameError:
        raise
    except PermissionError:
        raise RenameError("Windows would not allow the move. The file may be open in another program, "
                          "or you may not have permission.") from None
    except OSError as exc:
        raise RenameError(f"The move failed: {exc.strerror or exc}") from None
    return target


class RenameHistory:
    """Remembers renames and moves made in this session so they can be undone, newest first."""

    def __init__(self) -> None:
        self._stack: list[tuple[str, str]] = []

    def __len__(self) -> int:
        return len(self._stack)

    def record(self, old_path: str, new_path: str) -> None:
        self._stack.append((os.path.abspath(old_path), os.path.abspath(new_path)))

    def peek(self) -> tuple[str, str] | None:
        return self._stack[-1] if self._stack else None

    def undo(self) -> tuple[str, str]:
        """Revert the newest rename. Returns (path_it_has_now, path_it_had_before)."""
        if not self._stack:
            raise RenameError("There is nothing to undo.")
        old_path, new_path = self._stack[-1]
        if not os.path.lexists(new_path):
            self._stack.pop()
            raise RenameError("The renamed file is no longer there, so it cannot be undone.")
        if os.path.lexists(old_path) and not _same_file(old_path, new_path):
            raise RenameError("Something already uses the original name, so the undo was skipped.")
        try:
            shutil.move(new_path, old_path)  # works across folders and drives, unlike os.rename
        except OSError as exc:
            raise RenameError(f"Undo failed: {exc.strerror or exc}") from None
        self._stack.pop()
        return new_path, old_path


@dataclass
class Entry:
    name: str
    path: str
    is_dir: bool
    size: int
    modified: float
    hidden: bool

    @property
    def kind(self) -> str:
        if self.is_dir:
            return "Folder"
        ext = os.path.splitext(self.name)[1]
        return f"{ext[1:].upper()} file" if ext else "File"


def _is_hidden(name: str, st: os.stat_result | None) -> bool:
    if st is not None and hasattr(st, "st_file_attributes"):
        attrs = st.st_file_attributes
        if attrs & (stat.FILE_ATTRIBUTE_HIDDEN | getattr(stat, "FILE_ATTRIBUTE_SYSTEM", 0)):
            return True
    return name.startswith(".")


def list_folder(folder: str, show_hidden: bool = False) -> list[Entry]:
    """List a folder: folders first, then files, each sorted case-insensitively."""
    entries: list[Entry] = []
    with os.scandir(folder) as it:
        for de in it:
            try:
                st = de.stat()
                is_dir = de.is_dir()
            except OSError:
                continue
            hidden = _is_hidden(de.name, st)
            if hidden and not show_hidden:
                continue
            entries.append(Entry(de.name, de.path, is_dir, 0 if is_dir else st.st_size, st.st_mtime, hidden))
    entries.sort(key=lambda e: (not e.is_dir, e.name.casefold()))
    return entries


def human_size(n: int) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{int(size)} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{n} B"


def format_time(ts: float) -> str:
    try:
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")
    except (OverflowError, OSError, ValueError):
        return ""
