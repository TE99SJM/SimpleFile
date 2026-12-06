# SimpleFile specification (Inscribe)

### Summary
A small Windows desktop app that lists a folder's contents, previews the selected item, and renames it with live validation.

### Required behavior
1. **Browse.** Open a folder or pick files with a dialog, or pass a path on the command line. The list shows name, type, size, and modified date; folders first. Double-click a folder to enter it; Up goes to the parent. Hidden items are off by default with a toggle.
2. **Open.** Double-click a file (or Open button) opens it in its default Windows program. "Show in Explorer" selects it in Explorer.
3. **Preview.** Selecting an item shows:
   - Images: the picture, scaled to fit.
   - PDFs: page 1 rendered, with previous/next page controls and page count/title.
   - Text-like files (any file that is readable text): the first part of the text.
   - Folders: item count. Everything else: details (type, size, dates) and a note that no preview exists.
   Preview failure never blocks renaming.
4. **Rename.** A "New name" box is pre-filled with the current name, with the name part (not the extension) selected. As the user types, a line shows `old name -> new name` and whether it is allowed. The Rename button and Enter apply it.
5. **Safety checks** (rename is blocked with a plain message): empty name; characters `< > : " / \ | ? *` or control characters; reserved device names; trailing space or dot; name over 255 characters; resulting path over 259 characters; target already exists (other than the same file, so case-only renames are allowed). Changing the extension is allowed but shows a warning.
6. **Undo.** Undo reverts the most recent renames in this session, newest first, and refuses if it would overwrite something.
7. **Flow.** After a rename the list refreshes and the renamed item stays selected, or moves to the next file when "Next file after rename" is on (default on).
8. **Errors.** A file in use, missing, or protected produces a readable message; nothing else changes.
9. **Packaging.** Following the NeoClip Desktop pattern, a `desktop/v0.1.0` branch has a GitHub Actions workflow (`build-windows.yml`) on a Windows runner that runs the tests, builds a single-file `SimpleFile.exe` with PyInstaller, runs that exe in `--selftest` mode (creates temp files, previews them, renames through the real UI code, checks results), and uploads the exe as a build artifact. A failing self-test publishes nothing.

10. **Slide view (v0.2.0).** A Slides/List toggle. In Slides mode the file list is hidden and the window shows one item at a time on a large stage with Previous/Next buttons, a "3 of 12" counter, and a filmstrip of thumbnails below. Left/Right arrows (when the name box is not focused), Page Up/Page Down, and Alt+Left/Alt+Right move between items; clicking a thumbnail jumps to it. By default only photos, videos, and documents are shown (a checkbox shows everything). The rename box, undo, and all safety rules work unchanged, and "Next file after rename" advances the slide.
11. **Video preview.** Common video files (mp4, mov, avi, mkv, wmv, webm, m4v, mpg/mpeg, flv, 3gp) show a poster frame with duration, size, and frame rate. Play/Pause plays the video silently in the window and a slider scrubs to any point. Open plays it with sound in the default player. A video that cannot be decoded shows details and the Open button still works.
12. **Document preview.** PDFs show real pages with page controls. Word (.docx, .odt), PowerPoint (.pptx, .odp), and Excel (.xlsx, .ods) files show their text: slides and sheets are paged, and spreadsheets show the first rows as a table. Damaged or oversized files show a plain message.
13. **Thumbnails** are generated in the background so the window stays responsive: photo thumbnails, PDF first pages, a video frame, and a labeled tile for other documents.

### Constraints and invariants
- No overwrite, ever. No delete. No network.
- Audio is not played inside the window; use Open for sound.
- Windows naming rules are enforced on every OS so behavior is identical in tests and in the exe.

### Non-goals
See requirement brief.

### Acceptance checks (v0.2.0 additions)
- B1 Tests cover video poster/frame/scrub, Office text extraction (docx, pptx, xlsx, ods/odt/odp), and corrupt or oversized files.
- B2 On a virtual display: Slides mode shows a photo, a video (playing at least several frames, then scrubbed), a PDF, and a docx/pptx/xlsx; arrow keys change the item; thumbnails appear; a rename works from slide view and advances. Screenshots inspected.
- B3 The Windows workflow run passes including the exe self-test extended for slides, video, and documents.

### Acceptance checks (v0.1.0)
- A1 `python -m pytest` passes (name validation, rename, collisions, case-only rename, undo, folder listing, each preview type).
- A2 On a virtual display, the real app renames a real image, PDF, and text file through the UI using the preview; the files on disk afterward have the new names; screenshots show the preview pane.
- A3 The workflow run on Windows succeeds, including the exe `--selftest`, and the artifact contains `SimpleFile.exe` (a Windows PE executable).
- A4 README launch/build steps are accurate.

### Decisions and assumptions
- Name: SimpleFile (the repository was renamed from SimplePDF; the earlier PDF-editor idea was dropped by the owner).
- "neophoto" does not exist in the owner's GitHub account. Assumed to mean the NeoClip family; the structure follows `Neoclip-exe` (desktop branch, Windows workflow, launcher, README sections, AGPL, `%LOCALAPPDATA%` settings). One deliberate difference: a single-file exe instead of a zipped folder, because the owner asked for a `.exe`.
- Single-file rename only; "Next file after rename" covers the fast-workflow need.
- The exe is unsigned; Windows SmartScreen may warn on first launch. This is stated in the README.
- Licensed AGPL-3.0 because PyMuPDF is AGPL-3.0, as with NeoClip Desktop (owner may change this later).
- I cannot run a Windows GUI in my environment. The exe is verified by the Windows runner's selftest, not by a human clicking it.

### Open questions
None blocking.

14. **NeoPhoto look (v0.3.0).** The whole window uses NeoPhoto's dark palette (app/theme.py). Slide view shows a green-dot counter ("3 of 12") with the current file name, the preview in a bordered card, and four action tiles: Previous (Left), Rename (Down, focuses the name box), Open (Up, opens in the default app), Next (Right). Behavior and safety rules are unchanged; nothing is moved or deleted.

15. **Simple view is the default (v0.4.0).** On start the app opens in the simple view (settings key `view`, default `slide`). It hides the path bar, file list, info line, rename bar and thumbnail strip. Rename (Down arrow or the Rename tile) opens a small window with the name preselected (without the extension); Enter or Save new name renames, Escape or Cancel closes, and problems are shown in the window with the same checks as before. Settings holds the file-type filter, thumbnail strip, next-file-after-rename and hidden-files options. Check B4: the self-test renames through that window and undoes it.

16. **Customizable keys (v0.5.0).** Settings lists seven actions with their keys (defaults: Left, Right, Down, Up, Space, Ctrl+Z, Ctrl+M). Click a key, press the new one; Esc cancels; Restore default keys resets all. A key already used by another action is taken from it and the window says so. Keys SimpleFile needs itself (Esc, Enter, Tab, Backspace, F2, F5, Page Up/Down, Alt+Left/Right/Up, Ctrl+O, Ctrl+L) are refused. Plain keys do nothing while typing in a text box. The map is saved in settings.json under `keys`. Check B5: the self-test remaps Next to D, uses it, and restores the defaults.

17. **Empty simple view explains itself (v0.5.1).** When the simple view has nothing to show, the card says why (only folders; other files hidden by the filter; empty folder) and offers buttons: Show all file types, up to 12 subfolders, Up a folder, Choose another folder. The header has an Up a folder button. After opening any folder in the simple view the first item is selected automatically. Check B6: the self-test opens a folder with only a subfolder and checks the message.

18. **Assignable arrows (v0.6.0).** Settings has two tabs. General: working folder, send-to folder, the four checkboxes, and a note about Delete. Keys: one dropdown per arrow (Left, Up, Down, Right) chosen from Previous, Next, Rename, Open, Delete, Organize, Send to chosen folder, or Nothing; a NeoPhoto layout button (Left delete, Up organize, Down rename, Right send); Restore default keys; and the click-to-record table, now ten actions. Delete, Organize and Send never erase: they move the file into `Delete/` or `Organize/` inside the working folder, or into the chosen send-to folder (remembered per working folder). A name clash becomes `name (2)`; a folder cannot be moved into itself. Undo moves the file back, including across folders. The action tiles under the preview show the current assignments in order. Page Up/Down and Alt+Left/Right always browse, so navigation is never lost. Defaults are unchanged (Left/Right browse, Down renames, Up opens). Check B7: the self-test applies the NeoPhoto layout, deletes, organizes and sends a file with the arrow keys, and undoes each move.

19. **Keys work with NumLock on (v0.6.1).** Alt is read as 0x20000 on Windows and 0x8 elsewhere; NumLock, CapsLock and ScrollLock never change a key. Check B8: the self-test presses an arrow with the NumLock flag set (0x8 on Windows).

20. **File extension is locked (v0.6.2).** The rename box edits only the name; the extension (for example .jpg) is shown beside it and always added back. Typing the same extension is not doubled. The core also refuses any rename that changes a file's extension (including its letter case), so no path around the box can change it. Folders and files with no extension can take any name. Replaces the earlier warning on extension change. Check B9: the self-test tries to rename to a new extension and is refused.
