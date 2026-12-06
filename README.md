# SimpleFile

A small Windows app for opening files and renaming them while you look at a preview. Pick a folder, click any file, see what is inside it, type a better name, press Enter.

**v0.6.0 prototype.** Built as a single `SimpleFile.exe` (no Python needed on the PC). The structure follows [NeoClip Desktop](https://github.com/TE99SJM/Neoclip-exe): a `desktop/v0.1.0` branch with a Windows build workflow.

## What it does

**Two views.** List view shows a folder with a preview pane. **Slide view** (button in the toolbar, or `Ctrl+M`) shows one item at a time on a large stage with Previous/Next buttons, a "3 of 12" counter, and a filmstrip of thumbnails you can click. By default it shows only photos, videos, and documents; untick the box to include everything. Left/Right arrows, Page Up/Page Down, or Alt+Left/Right move between items, and the rename box below works the same in both views.

- Browse a folder (or pick files); folders first, with type, size, and modified date.
- Preview the selected item:
  - photos, scaled to fit
  - videos (mp4, mov, avi, mkv, wmv, webm, m4v, mpg, flv, 3gp): poster frame with length and size, a Play/Pause button, and a slider to scrub. Playback is silent; **Open** plays it with sound in your default player (also the fallback for a video SimpleFile cannot decode)
  - PDFs, page by page, with the PDF title if it has one
  - Word (.docx, .odt), PowerPoint (.pptx, .odp), and Excel (.xlsx, .ods) files as text, with slides and sheets paged. Page layout, images, and formatting are not shown
  - any readable text file, including files with no extension
  - folders (item count); everything else shows details and a no-preview note
- Rename with a live check. The box starts with the current name and selects the part before the extension. A line shows `old name -> new name` in green when allowed, or the reason in red when not.
- Blocks the things Windows would reject or that could lose data: empty names, `< > : " / \ | ? *`, names like `CON` or `NUL`, trailing dots or spaces, names over 255 characters, paths over 259 characters, and any name that already exists. Case-only changes (`photo.jpg` to `Photo.JPG`) are allowed. Changing the extension is allowed with a warning.
- Never overwrites, moves, or deletes files. **Undo rename** reverses renames from this session, newest first.
- **Next file after rename** (on by default) jumps to the next file and keeps the cursor in the name box, so you can work down a folder quickly.
- **Open** opens the file in its normal program; **Show in Explorer** highlights it in Explorer.

Shortcuts: `Space` play/pause a video, `F2` focus the name box, `Enter` rename, `F5` refresh, `Backspace` or `Alt+Up` parent folder, `Ctrl+O` open folder, `Ctrl+Z` (in the list) undo rename.

You can also pass a folder or file path to the program, for example `SimpleFile.exe "C:\Users\you\Downloads"`.

## Windows build

1. Open [Actions](https://github.com/TE99SJM/SimpleFile/actions/workflows/build-windows.yml).
2. Open the latest successful run of **Build SimpleFile for Windows** on `desktop/v0.6.0` (or run it with **Run workflow**).
3. Download the **SimpleFile-Windows** artifact and unzip it.
4. Run **SimpleFile.exe**.

Each build runs the tests, builds the exe, then runs the finished exe in a self-test mode that previews and renames temporary files through the real window code. If that fails, no artifact is published.

Windows 10/11. The exe is not code-signed, so Windows SmartScreen may say "Windows protected your PC" the first time: choose **More info**, then **Run anyway**.

Settings (last folder, window size, preferences) are saved in `%LOCALAPPDATA%\SimpleFile\settings.json`. Delete that file to reset them.

## Run from source (PowerShell)

```powershell
git clone -b desktop/v0.6.0 https://github.com/TE99SJM/SimpleFile.git
cd SimpleFile
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-desktop.txt pytest
python desktop\launcher.py
python -m pytest
```

On Linux the same works with `python3`; use `xvfb-run -a python3 -m pytest` on a machine with no screen.

## Limitations

- **Not yet clicked through on a real Windows PC.** The Windows self-test and the Linux-hosted window tests passed, but a person has not run the exe on Windows yet. Please report anything odd.
- One item at a time; no batch or pattern renaming yet.
- Video preview has no sound, and some formats (for example some HEVC/H.265 files) may not decode; use Open for those. Audio files show details only.
- Office files show text only, not the page as it looks in Word, Excel, or PowerPoint. Old binary formats (.doc, .xls, .ppt) show details only.
- The slide view's design is my interpretation of "simple slide UI". No repository named neophoto was found in this GitHub account, so its look was not copied.
- The exe is large (roughly 150 MB) because it bundles PDF and video decoding.
- Undo covers the current session only, and refuses if the old name is now used by something else.
- No installer, auto-update, or code signing.

## Source and licensing

Distributed under the **GNU Affero General Public License v3.0**, because the PDF preview uses [PyMuPDF](https://pymupdf.readthedocs.io/) (AGPL-3.0). See `LICENSE`. Image previews use Pillow (HPND); video decoding uses OpenCV (Apache-2.0) with its bundled FFmpeg (LGPL).

Change record: `docs/cider/` holds the requirement brief, spec, tickets, review, and command catalog.
