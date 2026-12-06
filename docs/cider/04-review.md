# Review (Review)

Reviewed against `02-spec.md`, 2026-12-05. Outcome: **Accepted with follow-ups**.

## Evidence actually obtained

| Check | Result | How it was observed |
|-------|--------|---------------------|
| A1 tests | Pass: 57 passed | `python -m pytest -q` on Linux (with xvfb for UI tests) and again on the Windows runner (workflow run 47606644788) |
| Lint | Pass | `python -m ruff check .` |
| A2 real window, real files | Pass | Window driven on a virtual display; an image, a PDF (2 pages, page 2 viewed), and a text file were previewed and renamed; files on disk showed the new names; screenshots were inspected for layout |
| A3 Windows build | Pass | Workflow run 47606644788: tests, PyInstaller build, and `SimpleFile.exe --selftest` all succeeded (13 PASS lines, `RESULT: OK`); artifact `SimpleFile-Windows` downloaded and confirmed to be a Windows PE file (MZ/PE header, about 110 MB) |
| A4 README steps | Partly checked | Source-run commands exercised on Linux; PowerShell commands and the SmartScreen note were not run on Windows |

## Findings fixed during the work
- **Medium, `app/ui.py` `_on_select`:** Tk queued a second selection event after a rename, which overwrote the "Renamed to ..." message and reset the PDF page. Fixed by ignoring a repeat of the already-handled selection; covered by `test_success_message_survives_queued_select_event`.
- **Low, `tests/test_core.py`:** a test treated `con.txt.bak2` as valid; Windows reserves `CON` with any extension, so the code was right and the test was changed.

## Open follow-ups
- **Not clicked through by a person on Windows.** The Windows self-test uses the real UI code with a hidden window, so mouse behavior, DPI scaling, and fonts on a real desktop are unverified.
- **Exe size is about 110 MB** (PyMuPDF is large). Could be trimmed later by excluding unused PyMuPDF parts.
- **Unsigned exe:** SmartScreen warns on first run.
- **Unverified on Windows:** `Open`, `Show in Explorer`, and the Open Folder/Open Files dialogs call Windows APIs that cannot be exercised on Linux.
- Batch renaming and Office/video previews are non-goals for v0.1.0.

## v0.2.0 review (slide view, video, documents)

Evidence actually run:
- Local: `xvfb-run -a python3 -m pytest -q` gave 77 passed; `ruff check .` passed; `desktop/launcher.py --selftest` gave 22 PASS, RESULT: OK.
- Windows CI run 47607872495 on desktop/v0.2.0: tests, PyInstaller build and exe `--selftest` all passed.
- Screenshots of photo, docx, xlsx, pptx, pdf and video (playing and scrubbed) were checked by eye on Linux.

Bugs found and fixed during the build: a pending preview refresh restarted a playing video; the poll loop errored after the window closed.

Not verified: a real click-through on a Windows PC; audio (video is silent in the preview); Office files are text-only; HEVC video may not decode; the exe is unsigned (SmartScreen warning).

## v0.3.0 review (NeoPhoto look)

Evidence actually run:
- Local: 77 pytest passed, ruff clean, `--selftest` RESULT: OK.
- Windows CI run 47609276086 on desktop/v0.3.0: tests, PyInstaller build and exe `--selftest` passed.
- Screenshots on Linux compared against NeoPhoto's styles.css palette.

Not verified: a real Windows click-through; symbols in the action tiles use plain characters because the Linux test font lacks several symbols, so their look on Windows is unchecked. NeoPhoto's swipe, move and delete actions were not copied.

## v0.4.0 review (simplified NeoPhoto UI)

Evidence actually run:
- Local: 80 pytest passed, ruff clean, `--selftest` RESULT: OK (includes renaming through the new rename window and undoing it).
- Windows CI run 47663932234 on desktop/v0.4.0: tests, PyInstaller build and exe `--selftest` passed.
- Screenshots on Linux of the simple view, rename window and settings window.

Not verified: a real Windows click-through (dialog placement, keyboard focus, fonts and symbols on Windows). Symbols on the tiles are plain characters.

## v0.5.0 review (customizable keys)

Evidence actually run:
- Local: 89 pytest passed, ruff clean, `--selftest` RESULT: OK (26 checks, including remapping Next to D and restoring defaults).
- Windows CI run 47670736658 on desktop/v0.5.0: tests, PyInstaller build and exe `--selftest` passed.
- Screenshot of the Settings window after remapping a key.

Not verified: a real Windows click-through. The Alt-key flag differs between Windows and Linux; the code handles both and a unit test covers both values, but Alt combinations were not tried on real Windows.

## v0.6.0 review (assignable arrows)

Evidence actually run:
- Local: 101 pytest passed, ruff clean, `--selftest` RESULT: OK (includes delete, organize and send with the arrow keys, each undone).
- Windows CI run 47673164825 on desktop/v0.6.0: tests, PyInstaller build and exe `--selftest` passed.
- Screenshots on Linux of the tiles after the NeoPhoto layout and of both Settings tabs.

Not verified: a real Windows click-through (folder pickers, dropdown look, moves across network drives such as Z:). The v0.5.1 empty-folder fix shipped in this build; its CI result was not separately checked.
Decision: Delete moves to a Delete folder (NeoPhoto behavior) instead of the Recycle Bin; the user can ask for the Recycle Bin instead.

## v0.6.1 review (arrow keys with NumLock)

Evidence actually run:
- Local: 102 pytest passed, ruff clean, `--selftest` RESULT: OK (34 checks, including an arrow press with the NumLock flag).
- Windows CI run 47679304845 on desktop/v0.6.1: tests, PyInstaller build and exe `--selftest` passed, so the NumLock check also ran on Windows.

Not verified: a real keyboard on a real Windows PC. The cause is inferred from Tk's modifier flags (0x8 is NumLock on Windows), not reproduced by the user's machine.

## v0.6.2 review (locked extension)

Evidence actually run:
- Local: 105 pytest passed, ruff clean, `--selftest` RESULT: OK (includes an extension change being refused and a typed name keeping its extension).
- Windows CI run 47681129244 on desktop/v0.6.2: tests, PyInstaller build and exe `--selftest` passed.
- Screenshot of the rename window with the extension shown beside the box.

Not verified: a real Windows click-through. A name with a different extension typed into the box (for example "a.png" on a .jpg) becomes "a.png.jpg"; the window shows the final name before saving.
