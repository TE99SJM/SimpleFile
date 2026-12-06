"""SimpleFile Desktop launcher: opens the window, or runs a self-test for the Windows build."""
from __future__ import annotations

import os
import sys
import tempfile
import time
import traceback

# Make `import app` work when run as `python desktop/launcher.py` and inside PyInstaller.
if not getattr(sys, "frozen", False):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def enable_high_dpi() -> None:
    if os.name != "nt":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def run_selftest(report_path: str) -> int:
    """Exercise the real UI code on temporary files and write a plain-text report. Returns an exit code."""
    import tkinter as tk
    from pathlib import Path

    import pymupdf
    from PIL import Image

    from app.settings import Settings
    from app.ui import SimpleFileApp

    lines: list[str] = []
    failures = 0

    def check(label: str, ok: bool, detail: str = "") -> None:
        nonlocal failures
        failures += 0 if ok else 1
        lines.append(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  ({detail})" if detail else ""))

    try:
        with tempfile.TemporaryDirectory(prefix="simplefile-selftest-") as tmp:
            folder = Path(tmp)
            (folder / "a notes.txt").write_text("hello preview\nsecond line\n", encoding="utf-8")
            Image.new("RGB", (320, 200), (30, 120, 200)).save(folder / "b photo.png")
            doc = pymupdf.open()
            for n in (1, 2):
                doc.new_page().insert_text((72, 100), f"Invoice page {n}", fontsize=24)
            doc.save(folder / "c scan.pdf")
            doc.close()
            (folder / "d data.bin").write_bytes(bytes(range(256)) * 4)
            (folder / "taken.txt").write_text("already here", encoding="utf-8")
            make_video(folder / "e clip.avi")
            make_zip(folder / "f letter.docx", {"word/document.xml":
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
                "<w:p><w:r><w:t>Dear neighbor</w:t></w:r></w:p></w:body></w:document>"})
            make_zip(folder / "g deck.pptx", {f"ppt/slides/slide{n}.xml":
                f'<sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:p><a:r><a:t>Slide text {n}</a:t></a:r></a:p></sld>'
                for n in (1, 2)})

            root = tk.Tk()
            root.withdraw()
            app = SimpleFileApp(root, str(folder), settings=Settings(folder / "settings.json"), quiet=True)
            app.next_after.set(False)

            def show(name: str):
                app.select_path(str(folder / name))
                app.refresh_preview()
                root.update()
                return app.preview

            pv = show("a notes.txt")
            check("text preview", pv.kind == "text" and "hello preview" in pv.text)
            pv = show("b photo.png")
            check("image preview", pv.kind == "image" and pv.png[:8] == b"\x89PNG\r\n\x1a\n", pv.info)
            pv = show("c scan.pdf")
            check("pdf preview page 1", pv.kind == "pdf" and pv.pages == 2 and pv.page == 0, pv.info)
            app.change_page(1)
            check("pdf next page", app.preview.page == 1)
            pv = show("d data.bin")
            check("binary file shows no-preview note", pv.kind == "info")

            pv = show("e clip.avi")
            check("video preview", pv.kind == "video" and app.video is not None, pv.info)
            app.toggle_play()
            end = time.time() + 0.6
            while time.time() < end:
                root.update()
                time.sleep(0.01)
            check("video plays", app.playing and app.video.pos > 1)
            app.toggle_play()
            app.scrub.set(900)
            root.update()
            check("video scrub", app.video.pos >= 20, f"frame {app.video.pos}")
            pv = show("f letter.docx")
            check("word document preview", pv.kind == "doc" and "Dear neighbor" in pv.text)
            pv = show("g deck.pptx")
            check("powerpoint slide pager", pv.kind == "doc" and pv.pages == 2)
            app.change_page(1)
            check("powerpoint next slide", "Slide text 2" in app.text_widget.get("1.0", "end"))

            # Slide view: navigation, filmstrip thumbnails, and renaming from a slide.
            app.set_slide_mode(True)
            app.show_strip.set(True)
            app._on_strip_toggle()
            root.update()
            check("slide view lists photos, videos and documents", len(app._slide_items()) == 7,
                  str(len(app._slide_items())))
            app.select_path(str(folder / "a notes.txt"))
            app.step(1)
            check("slide next", os.path.basename(app.selected) == "b photo.png", os.path.basename(app.selected))
            end = time.time() + 5
            while time.time() < end and len(app._thumbs) < len(app._strip_items):
                root.update()
                time.sleep(0.02)
            check("filmstrip thumbnails generated", len(app._thumbs) == len(app._strip_items),
                  f"{len(app._thumbs)}/{len(app._strip_items)}")
            app.set_slide_mode(False)
            # The simple view's rename window, used the way a person would.
            app.set_slide_mode(True)
            app.select_path(str(folder / "a notes.txt"))
            app.open_rename_dialog()
            app.new_name.set("renamed in window.txt")
            check("rename window renames and closes",
                  app.submit_rename_dialog() and not app._dialog_open()
                  and (folder / "renamed in window.txt").exists())
            app.do_undo()
            check("undo after rename window", (folder / "a notes.txt").exists())
            app.set_slide_mode(False)

            # A folder with only subfolders explains itself and offers them.
            only = folder.parent / "only-folders"
            (only / "Inner").mkdir(parents=True, exist_ok=True)
            app.set_slide_mode(True)
            app.load_folder(str(only))
            root.update()
            check("empty simple view explains itself", app.empty_frame.winfo_manager() == "place"
                  and "only folders" in app.empty_title.cget("text"), app.empty_title.cget("text"))
            app.set_slide_mode(False)
            app.load_folder(str(folder))

            # Custom keys: remap Next to D, use it, then restore.
            app.set_slide_mode(True)
            app.select_path(str(folder / "a notes.txt"))
            class Ev:
                def __init__(self, keysym, state=0):
                    self.keysym, self.state = keysym, state
            app.set_key("next", "d")
            before = app.selected
            app._on_key(Ev("d"))
            check("custom key moves to the next file", app.selected != before)
            app.reset_keys()
            check("default keys restored", app.keys["next"] == "Right")
            numlock = 0x8 if sys.platform.startswith("win") else 0x10  # NumLock is on at most Windows PCs
            app.select_path(str(folder / "a notes.txt"))
            before = app.selected
            app._on_key(Ev("Right", numlock))
            check("arrow keys still work with NumLock on", app.selected != before)

            # Arrow assignment: Delete, Organize and Send-to, each moves a file and Undo brings it back.
            app.apply_preset("neophoto")
            check("neophoto layout assigns the arrows",
                  [app.keys[a] for a in ("delete", "organize", "rename", "move")]
                  == ["Left", "Up", "Down", "Right"])
            target = folder / "b photo.png"
            app.select_path(str(target))
            app._on_key(Ev("Left"))
            check("delete arrow moves the file into a Delete folder",
                  not target.exists() and (folder / "Delete" / "b photo.png").is_file())
            app.do_undo()
            check("undo brings the deleted file back", target.exists())
            app.select_path(str(target))
            app._on_key(Ev("Up"))
            check("organize arrow moves the file into an Organize folder",
                  not target.exists() and (folder / "Organize" / "b photo.png").is_file())
            app.do_undo()
            keep = folder.parent / "chosen-keep"
            app.set_destination(str(keep))
            app.select_path(str(target))
            app._on_key(Ev("Right"))
            check("send arrow moves the file to the chosen folder",
                  not target.exists() and (keep / "b photo.png").is_file())
            app.do_undo()
            check("undo brings the sent file back", target.exists() and not (keep / "b photo.png").exists())
            app.reset_keys()
            app.set_slide_mode(False)

            # Rename each kind of file through the real UI path.
            for old, new in (("a notes.txt", "meeting-notes.txt"), ("b photo.png", "blue-box.png"),
                             ("c scan.pdf", "Invoice 2026.pdf"), ("d data.bin", "payload.bin")):
                show(old)
                app.new_name.set(new)
                root.update()
                ok = app.do_rename()
                check(f"rename {old} -> {new}", ok and (folder / new).is_file() and not (folder / old).exists())

            # Safety: collision, illegal name, case-only rename, undo.
            show("meeting-notes.txt")
            app.new_name.set("taken.txt")
            check("collision is refused", not app.do_rename() and (folder / "meeting-notes.txt").is_file())
            app.new_name.set('bad:name?.txt')
            check("illegal characters are refused", not app.do_rename())
            app.new_name.set("meeting-notes.md")
            check("changing the file extension is refused", not app.do_rename() and (folder / "meeting-notes.txt").is_file())
            app.new_stem.set("From the box")
            check("typed name keeps the extension", app.new_name.get() == "From the box.txt")
            app.new_name.set("Meeting-Notes.txt")
            check("case-only rename works", app.do_rename() and "Meeting-Notes.txt" in os.listdir(folder))
            check("undo restores previous name", app.do_undo() and "meeting-notes.txt" in os.listdir(folder))
            app.close()
    except Exception:
        failures += 1
        lines.append("FAIL  unexpected error:\n" + traceback.format_exc())

    lines.append(f"RESULT: {'OK' if failures == 0 else str(failures) + ' failure(s)'}")
    with open(report_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return 0 if failures == 0 else 1


def make_zip(path, files: dict) -> None:
    import zipfile

    with zipfile.ZipFile(path, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)


def make_video(path) -> None:
    import cv2
    import numpy as np

    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (320, 200))
    for i in range(30):
        frame = np.full((200, 320, 3), (i * 8 % 255, 100, 200), np.uint8)
        writer.write(frame)
    writer.release()


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["--selftest"]:
        report = argv[1] if len(argv) > 1 else os.path.join(tempfile.gettempdir(), "simplefile-selftest.txt")
        return run_selftest(report)
    enable_high_dpi()
    from app.ui import run

    run(argv[0] if argv else None)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        try:
            import tkinter as tk
            from tkinter import messagebox

            root = tk.Tk()
            root.withdraw()
            messagebox.showerror("SimpleFile", f"SimpleFile could not start:\n\n{error}")
            root.destroy()
        except Exception:
            print(f"SimpleFile error: {error}", file=sys.stderr)
        raise
