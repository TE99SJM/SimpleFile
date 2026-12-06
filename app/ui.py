"""Tkinter window for SimpleFile: file list, preview pane, and rename box."""

from __future__ import annotations

import base64
import os
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .core import (
    RenameError,
    RenameHistory,
    check_rename,
    format_time,
    human_size,
    list_folder,
    rename_path,
)
from .preview import Preview, build_preview, file_details
from .settings import Settings

GOOD, BAD, WARN, MUTED = "#0a7a2f", "#b00020", "#b35c00", "#555555"


def open_with_default_app(path: str) -> None:
    if os.name == "nt":
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def show_in_file_manager(path: str) -> None:
    if os.name == "nt":
        subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"')
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", path])
    else:
        subprocess.Popen(["xdg-open", os.path.dirname(path)])


class SimpleFileApp:
    def __init__(self, root: tk.Tk, start: str | None = None, settings: Settings | None = None,
                 quiet: bool = False) -> None:
        self.root = root
        self.settings = settings or Settings()
        self.quiet = quiet  # when True, errors are shown in the status line only (used by tests)
        self.history = RenameHistory()
        self.folder = ""
        self.selected: str | None = None
        self.preview: Preview | None = None
        self.pdf_page = 0
        self._photo: tk.PhotoImage | None = None
        self._preview_job: str | None = None

        self.show_hidden = tk.BooleanVar(value=bool(self.settings.get("show_hidden", False)))
        self.next_after = tk.BooleanVar(value=bool(self.settings.get("next_after_rename", True)))
        self.new_name = tk.StringVar()
        self.path_var = tk.StringVar()

        root.title("SimpleFile")
        root.geometry(self.settings.get("geometry", "1100x700"))
        root.minsize(800, 520)
        self._build()
        root.protocol("WM_DELETE_WINDOW", self.close)

        folder, select = self._resolve_start(start)
        self.load_folder(folder, select=select)

    # ------------------------------------------------------------------ layout
    def _build(self) -> None:
        root = self.root
        bar = ttk.Frame(root, padding=(8, 8, 8, 4))
        bar.pack(fill="x")
        ttk.Button(bar, text="Open Folder...", command=self.choose_folder).pack(side="left")
        ttk.Button(bar, text="Open Files...", command=self.choose_files).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="Up", width=5, command=self.go_up).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="Refresh", command=self.refresh).pack(side="left", padx=(6, 0))
        self.path_entry = ttk.Entry(bar, textvariable=self.path_var)
        self.path_entry.pack(side="left", fill="x", expand=True, padx=8)
        self.path_entry.bind("<Return>", lambda e: self.load_folder(self.path_var.get().strip().strip('"')))
        ttk.Checkbutton(bar, text="Show hidden", variable=self.show_hidden, command=self.refresh).pack(side="left")

        bottom = ttk.Frame(root, padding=(8, 4, 8, 8))
        bottom.pack(side="bottom", fill="x")
        self._build_rename_bar(bottom)

        panes = ttk.PanedWindow(root, orient="horizontal")
        panes.pack(fill="both", expand=True, padx=8, pady=4)

        left = ttk.Frame(panes)
        cols = ("type", "size", "modified")
        self.tree = ttk.Treeview(left, columns=cols, selectmode="browse")
        self.tree.heading("#0", text="Name")
        self.tree.heading("type", text="Type")
        self.tree.heading("size", text="Size")
        self.tree.heading("modified", text="Modified")
        self.tree.column("#0", width=260, minwidth=140)
        self.tree.column("type", width=80, minwidth=60)
        self.tree.column("size", width=80, minwidth=60, anchor="e")
        self.tree.column("modified", width=125, minwidth=100)
        sb = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<Double-1>", self._on_double_click)
        self.tree.bind("<Return>", lambda e: self.activate_selected())
        self.tree.bind("<BackSpace>", lambda e: self.go_up())
        panes.add(left, weight=2)

        right = ttk.Frame(panes, padding=(8, 0, 0, 0))
        panes.add(right, weight=3)
        self.info_label = ttk.Label(right, text="Select a file to see a preview.", wraplength=520, justify="left")
        self.info_label.pack(fill="x", pady=(0, 4))
        self.pager = ttk.Frame(right)
        self.prev_btn = ttk.Button(self.pager, text="< Previous page", command=lambda: self.change_page(-1))
        self.prev_btn.pack(side="left")
        self.page_label = ttk.Label(self.pager, text="")
        self.page_label.pack(side="left", padx=8)
        self.next_btn = ttk.Button(self.pager, text="Next page >", command=lambda: self.change_page(1))
        self.next_btn.pack(side="left")
        self.stage = ttk.Frame(right, relief="sunken", borderwidth=1)
        self.stage.pack(fill="both", expand=True)
        self.stage.pack_propagate(False)
        self.image_label = tk.Label(self.stage, background="#e9e9e9")
        self.text_frame = ttk.Frame(self.stage)
        self.text_widget = tk.Text(self.text_frame, wrap="none", font=("Consolas", 10), state="disabled",
                                   borderwidth=0)
        tsb = ttk.Scrollbar(self.text_frame, orient="vertical", command=self.text_widget.yview)
        self.text_widget.configure(yscrollcommand=tsb.set)
        tsb.pack(side="right", fill="y")
        self.text_widget.pack(side="left", fill="both", expand=True)
        self.note_label = tk.Label(self.stage, justify="center", foreground=MUTED, wraplength=460)
        self.stage.bind("<Configure>", self._on_stage_resize)

        for seq in ("<F2>", "<Control-l>"):
            root.bind(seq, lambda e: self.focus_rename())
        root.bind("<F5>", lambda e: self.refresh())
        root.bind("<Control-o>", lambda e: self.choose_folder())
        root.bind("<Alt-Up>", lambda e: self.go_up())
        self.tree.bind("<Control-z>", lambda e: self.do_undo())

    def _build_rename_bar(self, parent: ttk.Frame) -> None:
        row = ttk.Frame(parent)
        row.pack(fill="x")
        ttk.Label(row, text="New name:").pack(side="left")
        self.name_entry = ttk.Entry(row, textvariable=self.new_name, font=("Segoe UI", 11))
        self.name_entry.pack(side="left", fill="x", expand=True, padx=8)
        self.name_entry.bind("<Return>", lambda e: self.do_rename())
        self.new_name.trace_add("write", lambda *a: self.update_message())
        self.rename_btn = ttk.Button(row, text="Rename", command=self.do_rename, state="disabled")
        self.rename_btn.pack(side="left")
        self.undo_btn = ttk.Button(row, text="Undo rename", command=self.do_undo, state="disabled")
        self.undo_btn.pack(side="left", padx=(6, 0))
        self.open_btn = ttk.Button(row, text="Open", command=self.open_selected, state="disabled")
        self.open_btn.pack(side="left", padx=(12, 0))
        self.show_btn = ttk.Button(row, text="Show in Explorer" if os.name == "nt" else "Show in folder",
                                   command=self.show_selected, state="disabled")
        self.show_btn.pack(side="left", padx=(6, 0))

        row2 = ttk.Frame(parent)
        row2.pack(fill="x", pady=(6, 0))
        ttk.Checkbutton(row2, text="Next file after rename", variable=self.next_after,
                        command=self._save_prefs).pack(side="right")
        self.message = tk.Label(row2, anchor="w", justify="left", foreground=MUTED, text="")
        self.message.pack(side="left", fill="x", expand=True)

    # ----------------------------------------------------------------- folders
    def _resolve_start(self, start: str | None) -> tuple[str, str | None]:
        candidates = [start, self.settings.get("last_folder"), os.path.expanduser("~")]
        for c in candidates:
            if not c:
                continue
            c = os.path.abspath(c)
            if os.path.isdir(c):
                return c, None
            if os.path.isfile(c):
                return os.path.dirname(c), c
        return os.path.expanduser("~"), None

    def choose_folder(self) -> None:
        picked = filedialog.askdirectory(parent=self.root, initialdir=self.folder or None,
                                         title="Choose a folder", mustexist=True)
        if picked:
            self.load_folder(os.path.normpath(picked))

    def choose_files(self) -> None:
        picked = filedialog.askopenfilenames(parent=self.root, initialdir=self.folder or None,
                                             title="Choose files")
        if picked:
            first = os.path.normpath(picked[0])
            self.load_folder(os.path.dirname(first), select=first)

    def go_up(self) -> None:
        if self.folder:
            parent = os.path.dirname(self.folder)
            if parent and parent != self.folder:
                self.load_folder(parent, select=self.folder)

    def refresh(self) -> None:
        self._save_prefs()
        self.load_folder(self.folder, select=self.selected)

    def load_folder(self, folder: str, select: str | None = None) -> bool:
        folder = os.path.abspath(folder)
        try:
            entries = list_folder(folder, self.show_hidden.get())
        except OSError as exc:
            self.report_error(f"Cannot open that folder: {exc.strerror or exc}")
            return False
        self.folder = folder
        self.path_var.set(folder)
        self.root.title(f"SimpleFile - {folder}")
        self.settings.set("last_folder", folder)
        self.tree.delete(*self.tree.get_children())
        for e in entries:
            self.tree.insert("", "end", iid=e.path, text=e.name,
                             values=(e.kind, "" if e.is_dir else human_size(e.size), format_time(e.modified)))
        self.selected = None
        self._clear_preview("Select a file to see a preview.")
        self.new_name.set("")
        self._update_buttons()
        if select and self.tree.exists(select):
            self.select_path(select)
        elif not entries:
            self.set_message("This folder is empty.", MUTED)
        else:
            self.set_message(f"{len(entries)} item(s). Click a file to preview it.", MUTED)
        return True

    # --------------------------------------------------------------- selection
    def select_path(self, path: str) -> None:
        if self.tree.exists(path):
            self.tree.selection_set(path)
            self.tree.focus(path)
            self.tree.see(path)
            self._on_select()

    def _on_select(self, _event=None) -> None:
        sel = self.tree.selection()
        chosen = sel[0] if sel else None
        if chosen is not None and chosen == self.selected:
            return  # the same item was already handled (select_path fires this directly, then Tk queues it again)
        self.selected = chosen
        self.pdf_page = 0
        self._update_buttons()
        if not self.selected:
            self._clear_preview("Select a file to see a preview.")
            self.new_name.set("")
            return
        name = os.path.basename(self.selected)
        self.new_name.set(name)
        stem_len = len(name) if os.path.isdir(self.selected) else len(os.path.splitext(name)[0]) or len(name)
        self.name_entry.selection_range(0, stem_len)
        self.name_entry.icursor(stem_len)
        self.info_label.configure(text=f"{name}\n{file_details(self.selected)}")
        if self._preview_job:
            self.root.after_cancel(self._preview_job)
        self._preview_job = self.root.after(80, self.refresh_preview)

    def _on_double_click(self, _event=None) -> None:
        self.activate_selected()

    def activate_selected(self) -> None:
        if not self.selected:
            return
        if os.path.isdir(self.selected):
            self.load_folder(self.selected)
        else:
            self.open_selected()

    def open_selected(self) -> None:
        if self.selected:
            try:
                open_with_default_app(self.selected)
            except OSError as exc:
                self.report_error(f"Could not open the file: {exc.strerror or exc}")

    def show_selected(self) -> None:
        if self.selected:
            try:
                show_in_file_manager(self.selected)
            except OSError as exc:
                self.report_error(f"Could not show the file: {exc.strerror or exc}")

    # ----------------------------------------------------------------- preview
    def _on_stage_resize(self, _event=None) -> None:
        if self.preview and self.preview.kind in ("image", "pdf"):
            if self._preview_job:
                self.root.after_cancel(self._preview_job)
            self._preview_job = self.root.after(200, self.refresh_preview)

    def refresh_preview(self) -> None:
        """Build and display the preview for the selected item right now."""
        self._preview_job = None
        if not self.selected:
            return
        self.root.update_idletasks()
        w = max(self.stage.winfo_width() - 8, 200)
        h = max(self.stage.winfo_height() - 8, 200)
        self.preview = build_preview(self.selected, w, h, self.pdf_page)
        self._show_preview(self.preview)

    def _hide_stage_children(self) -> None:
        for widget in (self.image_label, self.text_frame, self.note_label):
            widget.place_forget()
        self.pager.pack_forget()

    def _clear_preview(self, note: str) -> None:
        self.preview = None
        self._hide_stage_children()
        self.info_label.configure(text=note)
        self.note_label.configure(text="")

    def _show_preview(self, pv: Preview) -> None:
        self._hide_stage_children()
        base = os.path.basename(self.selected or "")
        self.info_label.configure(text=f"{base}\n{pv.info}")
        if pv.kind in ("image", "pdf"):
            self._photo = tk.PhotoImage(data=base64.b64encode(pv.png))
            self.image_label.configure(image=self._photo)
            self.image_label.place(relx=0.5, rely=0.5, anchor="center")
            if pv.kind == "pdf" and pv.pages > 1:
                self.pager.pack(fill="x", pady=(0, 4), before=self.stage)
                self.page_label.configure(text=f"Page {pv.page + 1} of {pv.pages}")
                self.prev_btn.state(["!disabled"] if pv.page > 0 else ["disabled"])
                self.next_btn.state(["!disabled"] if pv.page < pv.pages - 1 else ["disabled"])
        elif pv.kind == "text":
            self.text_widget.configure(state="normal")
            self.text_widget.delete("1.0", "end")
            self.text_widget.insert("1.0", pv.text)
            self.text_widget.configure(state="disabled")
            self.text_frame.place(relx=0, rely=0, relwidth=1, relheight=1)
        else:
            self.note_label.configure(text=pv.text, foreground=BAD if pv.kind == "error" else MUTED)
            self.note_label.place(relx=0.5, rely=0.5, anchor="center")

    def change_page(self, delta: int) -> None:
        if self.preview and self.preview.kind == "pdf":
            self.pdf_page = max(0, min(self.preview.pages - 1, self.pdf_page + delta))
            self.refresh_preview()

    # ------------------------------------------------------------------ rename
    def focus_rename(self) -> None:
        if self.selected:
            self.name_entry.focus_set()
            name = self.new_name.get()
            stem = len(name) if self.selected and os.path.isdir(self.selected) else len(os.path.splitext(name)[0]) or len(name)
            self.name_entry.selection_range(0, stem)

    def update_message(self) -> None:
        if not self.selected:
            self.rename_btn.state(["disabled"])
            return
        old = os.path.basename(self.selected)
        new = self.new_name.get()
        check = check_rename(self.selected, new)
        if check.ok:
            text = f'{old}   ->   {new}'
            color = GOOD
            if check.warning:
                text += f"\nWarning: {check.warning}"
                color = WARN
            self.rename_btn.state(["!disabled"])
        else:
            text = check.message
            color = MUTED if check.unchanged else BAD
            self.rename_btn.state(["disabled"])
        self.set_message(text, color)

    def set_message(self, text: str, color: str = MUTED) -> None:
        self.message.configure(text=text, foreground=color)

    def report_error(self, text: str) -> None:
        self.set_message(text, BAD)
        if not self.quiet:
            messagebox.showerror("SimpleFile", text, parent=self.root)

    def _next_path_after(self, path: str) -> str | None:
        items = list(self.tree.get_children())
        if path in items:
            i = items.index(path)
            for cand in items[i + 1:]:
                if not os.path.isdir(cand):
                    return cand
        return None

    def do_rename(self) -> bool:
        if not self.selected:
            return False
        old_path = self.selected
        nxt = self._next_path_after(old_path) if self.next_after.get() else None
        try:
            new_path = rename_path(old_path, self.new_name.get())
        except RenameError as exc:
            self.report_error(str(exc))
            return False
        self.history.record(old_path, new_path)
        self.load_folder(self.folder)
        target = nxt if (nxt and self.tree.exists(nxt)) else new_path
        self.select_path(target)
        if target == new_path:
            self.set_message(f'Renamed to "{os.path.basename(new_path)}".', GOOD)
        else:
            self.set_message(f'Renamed to "{os.path.basename(new_path)}". Now showing the next file.', GOOD)
            self.focus_rename()
        self._update_buttons()
        return True

    def do_undo(self) -> bool:
        try:
            now_path, before_path = self.history.undo()
        except RenameError as exc:
            self.report_error(str(exc))
            self._update_buttons()
            return False
        self.load_folder(self.folder)
        self.select_path(before_path)
        self.set_message(f'Undone. Restored "{os.path.basename(before_path)}".', GOOD)
        self._update_buttons()
        return True

    def _update_buttons(self) -> None:
        has = "!disabled" if self.selected else "disabled"
        self.open_btn.state([has])
        self.show_btn.state([has])
        self.undo_btn.state(["!disabled" if len(self.history) else "disabled"])
        if not self.selected:
            self.rename_btn.state(["disabled"])

    # ------------------------------------------------------------------ closing
    def _save_prefs(self) -> None:
        self.settings.set("show_hidden", bool(self.show_hidden.get()))
        self.settings.set("next_after_rename", bool(self.next_after.get()))

    def close(self) -> None:
        self._save_prefs()
        try:
            self.settings.set("geometry", self.root.geometry())
        except tk.TclError:
            pass
        self.settings.save()
        self.root.destroy()


def run(start: str | None = None) -> None:
    root = tk.Tk()
    try:
        ttk.Style(root).theme_use("vista" if os.name == "nt" else "clam")
    except tk.TclError:
        pass
    SimpleFileApp(root, start)
    root.mainloop()
