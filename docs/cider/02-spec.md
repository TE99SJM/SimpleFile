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

### Constraints and invariants
- No overwrite, ever. No delete. No network.
- Windows naming rules are enforced on every OS so behavior is identical in tests and in the exe.

### Non-goals
See requirement brief.

### Acceptance checks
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
