"""Customizable keyboard shortcuts: defaults, key-name handling, and conflict rules."""

from __future__ import annotations

# action id -> (label shown in Settings, default key)
ACTIONS: dict[str, tuple[str, str]] = {
    "previous": ("Previous file", "Left"),
    "next": ("Next file", "Right"),
    "rename": ("Rename", "Down"),
    "open": ("Open in default app", "Up"),
    "play": ("Play / pause video", "space"),
    "undo": ("Undo last rename", "Ctrl+z"),
    "list": ("Switch list / simple view", "Ctrl+m"),
}

DEFAULTS: dict[str, str] = {a: d for a, (_, d) in ACTIONS.items()}

# Keys the app already uses for something else, or that a dialog needs.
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


def event_to_spec(keysym: str, state: int) -> str | None:
    """Turn a Tk key event into a spec such as 'Left', 'space' or 'Ctrl+z'. None for lone modifier keys."""
    if not keysym or keysym in _MODIFIER_KEYSYMS:
        return None
    parts = []
    if state & 0x4:
        parts.append("Ctrl")
    if state & (0x8 | 0x20000):  # Alt is Mod1 on Linux and 0x20000 on Windows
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


def action_for(keys: dict[str, str], spec: str | None) -> str | None:
    if not spec:
        return None
    for action, current in keys.items():
        if current and current == spec:
            return action
    return None
