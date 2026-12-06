# Requirement brief (Clarify)

- **Problem:** The owner needs a Windows program, delivered as a `.exe`, to open files and rename them while looking at a preview of the file. The repository (`TE99SJM/SimpleFile`, renamed from SimplePDF) was empty (inspected 2026-12-05). The owner redirected the first idea (a PDF editor) to this file renamer.
- **User / outcome:** One person on a Windows PC browses a folder, clicks any file, sees what is inside it, types a better name, and renames it, safely and quickly.
- **Current behavior:** Nothing exists.
- **Desired behavior:** Double-click `SimpleFile.exe`; no Python install needed.
- **Constraints and invariants:**
  - Windows `.exe`, built from Python (Tkinter UI, Pillow for images, PyMuPDF for PDFs).
  - Works offline; never overwrites an existing file; never changes anything except the name of the file the user chose.
  - Rename logic and preview logic live in UI-free modules so they can be tested without a display.
  - Built on a Windows machine (GitHub Actions), because it cannot be built from Linux.
- **Edge cases:** Windows-invalid characters and reserved names (`CON`, `NUL`, ...), trailing dots/spaces, name collisions (case-insensitive), case-only renames, file in use by another program, very long paths, unreadable or huge files, binary files, password-protected PDFs.
- **Non-goals:** batch/pattern renaming, editing file contents, moving or deleting files, network drives tuning, macOS/Linux packaging.
- **Open decisions:** none that change the architecture; assumptions are in the spec.
