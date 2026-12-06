# Tickets (Divide)

| ID | Title | Depends on | Acceptance | Status |
|----|-------|-----------|-----------|--------|
| T1 | Rename core: validation, safe rename, undo, folder listing (`app/core.py`) + tests | none | A1 | done |
| T2 | Preview module: image, PDF, text, folder, info (`app/preview.py`) + tests | none | A1 | done |
| T3 | Tk UI wiring list, preview, rename box, undo, flow (`app/app.py`) | T1, T2 | A2 | done |
| T4 | Selftest mode, PyInstaller build, GitHub Actions, release | T1-T3 | A3 | done |
| T5 | README, command catalog, review record | T1-T4 | A4 | done |

## v0.2.0 slide view

| ID | Title | Depends on | Acceptance | Status |
|----|-------|-----------|-----------|--------|
| T6 | Video module (`app/video.py`): poster, frame at time, sequential read + tests | none | B1 | done |
| T7 | Office document text extraction and paged doc preview (`app/documents.py`, `app/preview.py`) + tests | none | B1 | done |
| T8 | Thumbnail generation for photo, video, PDF, documents (`app/preview.py`) + tests | T6, T7 | B1 | done |
| T9 | Slide view UI: toggle, navigation, filmstrip with background thumbnails, video controls, doc pager (`app/ui.py`) | T6-T8 | B2 | done |
| T10 | Extend self-test, workflow trigger for `desktop/**`, README, catalog, review | T9 | B3 | done |

## v0.3.0 NeoPhoto look
| ID | Ticket | Status |
|---|---|---|
| T11 | Import NeoPhoto source into TE99SJM/Neophoto (no .env, state or photos) | done |
| T12 | Add app/theme.py dark palette and apply it to the whole window | done |
| T13 | Slide view header, card, action tiles, Up/Down keys | done |
| T14 | Windows build and self-test of v0.3.0 | done |

## v0.4.0 simplified NeoPhoto UI
| ID | Ticket | Status |
|---|---|---|
| T15 | Simple view as default: header, folder picker, helper text, hide list chrome | done |
| T16 | Rename window and Settings window | done |
| T17 | Thumbnail strip optional (off by default) | done |
| T18 | Tests (80) and self-test updated; Windows build | done |

## v0.5.0 customizable keys
| ID | Ticket | Status |
|---|---|---|
| T19 | app/keys.py: defaults, key names, conflict and reserved-key rules | done |
| T20 | Single key dispatcher in the window; tiles show the current keys | done |
| T21 | Settings window: click-to-record rows and Restore default keys | done |
| T22 | Tests (89) and self-test; Windows build | done |

## v0.5.1 empty folder fix
| ID | Ticket | Status |
|---|---|---|
| T23 | Empty-state card with explanation and buttons | done |
| T24 | Auto-select first item after opening a folder in the simple view | done |
| T25 | Stop a queued selection event from hiding the message | done |
| T26 | Tests (91), self-test, Windows build | done (built in the v0.6.0 branch) |

## v0.6.0 assignable arrows
| ID | Ticket | Status |
|---|---|---|
| T27 | core: move_path, unique_destination, cross-folder undo | done |
| T28 | keys: delete, organize, move actions, arrow list, NeoPhoto preset | done |
| T29 | Dynamic action tiles and send-to folder picker | done |
| T30 | Settings tabs with arrow dropdowns and key table | done |
| T31 | Tests (101), self-test checks B7, Windows build | done |

## v0.6.1 arrow keys fix
| ID | Ticket | Status |
|---|---|---|
| T32 | Read Alt per platform so NumLock is not Alt | done |
| T33 | Unit test (102) and self-test check B8; Windows build | done |

## v0.6.2 locked extension
| ID | Ticket | Status |
|---|---|---|
| T34 | core: refuse extension changes | done |
| T35 | Rename box and window edit the name only, extension shown fixed | done |
| T36 | Tests (105), self-test checks, Windows build | open |
