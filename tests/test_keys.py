from app import keys


def test_event_to_spec_basic_keys():
    assert keys.event_to_spec("Left", 0) == "Left"
    assert keys.event_to_spec("space", 0) == "space"
    assert keys.event_to_spec("z", 0x4) == "Ctrl+z"
    assert keys.event_to_spec("Z", 0x5) == "Ctrl+Shift+z"  # Ctrl+Shift+Z
    assert keys.event_to_spec("a", 0) == "a"
    assert keys.event_to_spec("A", 0x1) == "Shift+a"
    assert keys.event_to_spec("F3", 0x20000, windows=True) == "Alt+F3"  # Windows Alt flag
    assert keys.event_to_spec("F3", 0x8, windows=False) == "Alt+F3"  # Linux Alt flag
    assert keys.event_to_spec("Shift_L", 0x1) is None  # lone modifier


def test_labels_are_friendly():
    assert keys.spec_label("space") == "Space"
    assert keys.spec_label("Ctrl+z") == "Ctrl+Z"
    assert keys.spec_label("Left") == "Left"
    assert keys.spec_label("") == "Not set"


def test_assign_moves_a_key_and_reports_the_previous_owner():
    current = dict(keys.DEFAULTS)
    ok, message = keys.assign(current, "next", "d")
    assert ok and current["next"] == "d" and "Next file is now D" in message
    ok, message = keys.assign(current, "previous", "d")  # D was used by Next
    assert ok and current["previous"] == "d" and current["next"] == "" and "Next file" in message
    assert keys.action_for(current, "d") == "previous" and keys.action_for(current, "Right") is None


def test_assign_rejects_reserved_keys():
    current = dict(keys.DEFAULTS)
    ok, message = keys.assign(current, "next", "Escape")
    assert not ok and current == keys.DEFAULTS and "Esc" in message
    assert not keys.assign(current, "nonsense", "x")[0]


def test_load_keys_ignores_bad_saved_values():
    loaded = keys.load_keys({"next": "d", "bogus": "x", "undo": 5})
    assert loaded["next"] == "d" and "bogus" not in loaded and loaded["undo"] == keys.DEFAULTS["undo"]
    assert keys.load_keys(None) == keys.DEFAULTS


def test_neophoto_preset_moves_the_arrows():
    current = dict(keys.DEFAULTS)
    keys.apply_preset(current, "neophoto")
    assert keys.action_for(current, "Left") == "delete" and keys.action_for(current, "Up") == "organize"
    assert keys.action_for(current, "Down") == "rename" and keys.action_for(current, "Right") == "move"
    assert current["previous"] == "" and current["next"] == "" and current["open"] == ""
    assert current["play"] == "space" and current["undo"] == "Ctrl+z"  # other keys are untouched


def test_clear_key_and_new_actions_default_to_no_key():
    current = dict(keys.DEFAULTS)
    assert current["delete"] == "" and current["organize"] == "" and current["move"] == ""
    keys.clear_key(current, "Left")
    assert current["previous"] == "" and keys.action_for(current, "Left") is None


def test_numlock_on_windows_is_not_alt():
    # Windows reports NumLock as 0x8. With NumLock on (the usual case) the arrows must still be plain arrows.
    for state in (0x0, 0x8, 0x8 | 0x2, 0x8 | 0x80):
        assert keys.event_to_spec("Left", state, windows=True) == "Left"
    assert keys.event_to_spec("Left", 0x20000 | 0x8, windows=True) == "Alt+Left"
    assert keys.event_to_spec("Left", 0x4, windows=True) == "Ctrl+Left"
