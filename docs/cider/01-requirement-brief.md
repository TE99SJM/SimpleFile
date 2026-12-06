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

## Addendum 2026-12-05 (v0.2.0): slide view
- **Request:** "use neophoto's simple slide ui ... with video, documents, and photo".
- **Finding:** no repository named neophoto exists in the owner's GitHub account, in GitHub search for that owner, or in past conversations (searched 2026-12-05). The existing NeoClip family has no slide-style viewer to copy.
- **Interpretation (assumption):** a simple slide-style viewer: one large item at a time, arrow-key/button navigation, a thumbnail filmstrip, and previews for photos, videos, and documents, with the same rename box underneath. If the owner supplies the real neophoto UI (link or screenshots), match it in a follow-up.
- **Constraints added:** video preview uses OpenCV (bundled FFmpeg); documents use only the Python standard library plus PyMuPDF; the exe grows noticeably. Video preview is silent (see spec).
- **Non-goals added:** audio playback, video editing, rendering Office pages as images (text is extracted instead), cloud galleries.

## Addendum 2026-12-05 (v0.3.0): NeoPhoto look
The user located NeoPhoto (a self-hosted swipe photo organizer on their server, now imported at https://github.com/TE99SJM/Neophoto) and asked for SimpleFile to use its UI. NeoPhoto is a web app (HTML/CSS/JS), so SimpleFile copies its look rather than its code: dark navy palette, a card around the preview, a green-dot counter with the file name, and four tinted action tiles with key hints. NeoPhoto's swipe actions that move or delete files were deliberately not copied; SimpleFile only renames.

## Addendum 2026-12-06 (v0.4.0): completely simplified NeoPhoto UI
The user asked for the completely simplified NeoPhoto UI, not just its colors. The default view is now NeoPhoto's single-screen layout: header (brand, Undo, List view, Settings), one working-folder picker, a counter with the file name, the preview card, and four action tiles. Renaming happens in a small window. The old list view, path bar, rename bar and thumbnail strip are still available (List view button, Settings).

## Addendum 2026-12-06 (v0.5.0): customizable keys
The user asked to customize the keys in Settings, as NeoPhoto does. Keys for previous, next, rename, open, play/pause, undo and list/simple view can be changed in Settings; the choice is saved and shown on the action tiles.

## Addendum 2026-12-06 (v0.5.1): empty folder showed nothing
The user opened Z:\Documents in the simple view and saw a blank card and "0 item(s)". Cause (most likely, since the folder contents were not seen): the simple view lists only photos, videos and documents, not subfolders, so a folder that holds only subfolders or other file types looks empty. Fix: say why it is empty and offer the way forward.

## Addendum 2026-12-06 (v0.6.0): assign what the arrows do
User: "I want to designate what the arrows do, like delete, rename, and such." Each arrow key can be given a job from a list (previous, next, rename, open, delete, organize, send to chosen folder, nothing), as NeoPhoto does. Delete means moving into a Delete folder (never erasing); Undo must bring the file back.

## Addendum 2026-12-06 (v0.6.1): arrow keys not connected to the buttons
User: "now the arrow keys arent connected to the buttons." Found cause: on Windows Tk reports NumLock as modifier 0x8, which the key reader took for Alt, so every arrow press read as "Alt+Left" and matched nothing.

## Addendum 2026-12-06 (v0.6.2): file extension locked
User: "make it standard that I cannot rename the file extension."
