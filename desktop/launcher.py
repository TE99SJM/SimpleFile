"""SimpleFile Desktop launcher: opens the window, or runs a self-test for the Windows build."""
from __future__ import annotations

import os
import sys
import tempfile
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
