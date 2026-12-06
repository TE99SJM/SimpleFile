"""Customizable keyboard shortcuts: actions, defaults, key-name handling, and conflict rules."""

from __future__ import annotations

import sys

# action id -> (label shown in Settings, default key). An empty default means "no key until you choose one".
ACTIONS: dict[str, tuple[str, str]] = {
    "previous": ("Previous file", "Left"),
    "next": ("Next file", "Right"),
    "rename": ("Rename", "Down"),
    "open": ("Open in default app", "Up"),
    "delete": ("Delete (to Delete folder)", ""),
    "organize": ("Organize (to Organize folder)", ""),
    "move": ("Send to chosen folder", ""),
    "play": ("Play / pause video", "space"),
    "undo": ("Undo last rename or move", "Ctrl+z"),
    "list": ("Switch list / simple view", "Ctrl+m"),
}

# Actions that get a tile under the preview, and the arrow keys that Settings lets you assign.
TILE_ACTIONS = ("previous", "next", "rename", "open", "delete", "organize", "move")
ARROWS = (("Left", "Left arrow"), ("Up", "Up arrow"), ("Down", "Down arrow"), ("Right", "Right arrow"))

DEFAULTS: dict[str, str] = {a: d for a, (_, d) in ACTIONS.items()}

# One-click layouts. NeoPhoto: left deletes, up organizes, down renames, right sends to the chosen folder.
PRESETS: dict[str, dict[str, str]] = {
    "neophoto": {"delete": "Left", "organize": "Up", "rename": "Down", "move": "Right",
                 "previous": "", "next": "", "open": ""},
}

# Keys the app already uses for something else, or that a dialog needs. (Page Up/Down and Alt+Left/Right
# always go to the previous / next file, so you can still browse when the arrows are doing other jobs.)
RESERVED = {
    "Escape", "Return", "KP_Enter", "Tab", "BackSpace", "F2", "F5", "Prior", "Next", "Alt+Left", "Alt+Right",
    "Alt+Up", "Ctrl+o", "Ctrl+l",
}

_MODIFIER_KEYSYMS = {
    "Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R", "Meta_L", "Meta_R", "Caps_Lock",
    "Super_L", "Super_R", "Num_Lock", "ISO_Level3_Shift", "Mode_switch",
}

_SHOWN = {"space": "Space", "Prior": "Page Up", "Next": "Page Down", "Return": "Enter", "BackSpace": "Backspace",
          "Escape": "Esc"}


def _alt_mask(windows: bool | None = None) -> int:
    """Alt is 0x20000 on Windows. On Windows 0x8 is NumLock (usually on), so it must not count as Alt."""
    if windows is None:
        windows = sys.platform.startswith("win")
    return 0x20000 if windows else 0x8


def event_to_spec(keysym: str, state: int, windows: bool | None = None) -> str | None:
    """Turn a Tk key event into a spec such as 'Left', 'space' or 'Ctrl+z'. None for lone modifier keys."""
    if not keysym or keysym in _MODIFIER_KEYSYMS:
        return None
    parts = []
    if state & 0x4:
        parts.append("Ctrl")
    if state & _alt_mask(windows):
        parts.append("Alt")
    if len(keysym) == 1 and keysym.isalpha():
        if state & 0x1 or keysym.isupper():
            parts.append("Shift")
        keysym = keysym.lower()
    elif state & 0x1 and (len(keysym) > 1):
        parts.append("Shift")
    return "+".join([*parts, keysym])


def spec_label(spec: str) -> str:
    """Friendly text for a spec, for buttons and tiles."""
    if not spec:
        return "Not set"
    parts = spec.split("+")
    last = parts[-1]
    last = _SHOWN.get(last, last.upper() if len(last) == 1 else last)
    return "+".join([*parts[:-1], last])


def load_keys(saved) -> dict[str, str]:
    """Defaults overlaid with whatever was saved (unknown actions and non-text values are ignored)."""
    keys = dict(DEFAULTS)
    if isinstance(saved, dict):
        for action, spec in saved.items():
            if action in keys and isinstance(spec, str):
                keys[action] = spec
    return keys


def assign(keys: dict[str, str], action: str, spec: str) -> tuple[bool, str]:
    """Give `action` the key `spec`. Returns (ok, message). A key already used elsewhere is taken from that action."""
    if action not in ACTIONS:
        return False, "Unknown action."
    if spec in RESERVED:
        return False, f"{spec_label(spec)} is used by SimpleFile itself. Pick another key."
    note = ""
    for other, current in keys.items():
        if other != action and current == spec:
            keys[other] = ""
            note = f" It was used by \"{ACTIONS[other][0]}\", which now has no key."
    keys[action] = spec
    return True, f"{ACTIONS[action][0]} is now {spec_label(spec)}.{note}"


def clear_key(keys: dict[str, str], spec: str) -> None:
    """Make `spec` do nothing."""
    for action, current in keys.items():
        if current == spec:
            keys[action] = ""


def apply_preset(keys: dict[str, str], name: str) -> None:
    for action, spec in PRESETS[name].items():
        if spec:
            clear_key(keys, spec)
    for action, spec in PRESETS[name].items():
        keys[action] = spec


def action_for(keys: dict[str, str], spec: str | None) -> str | None:
    if not spec:
        return None
    for action, current in keys.items():
        if current and current == spec:
            return action
    return None
