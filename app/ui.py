"""Tkinter window for SimpleFile: file list, preview pane, and rename box."""

from __future__ import annotations

import base64
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import keys as keymap
from . import theme
from .core import (
    RenameError,
    RenameHistory,
    check_rename,
    format_time,
    human_size,
    list_folder,
    move_path,
    rename_path,
)
from .preview import Preview, build_preview, file_details, make_thumbnail, media_kind
from .settings import Settings
from .video import VideoClip, VideoError, format_duration, frame_to_ppm

GOOD, BAD, WARN, MUTED = theme.GREEN, theme.RED, theme.ORANGE, theme.MUTED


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

# symbol, short name, symbol colour, tile colour for each action tile
TILE_STYLE = {
    "previous": ("<", "Previous", theme.BLUE, theme.TILE_BLUE),
    "next": (">", "Next", theme.GREEN, theme.TILE_GREEN),
    "rename": ("\u270e", "Rename", theme.BLUE, theme.TILE_BLUE),
    "open": ("[]", "Open", theme.SOFT, "#27324a"),
    "delete": ("X", "Delete", theme.RED, theme.TILE_RED),
    "organize": ("+", "Organize", theme.ORANGE, theme.TILE_ORANGE),
    "move": (">", "Send to folder", theme.GREEN, theme.TILE_GREEN),
}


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
        # slide view / video / thumbnails
        self.video: VideoClip | None = None
        self.playing = False
        self._play_job: str | None = None
        self._play_started = 0.0
        self._play_start_pos = 0
        self._scrub_lock = False
        self._thumbs: dict[str, tk.PhotoImage] = {}
        self._thumb_labels: dict[str, tk.Label] = {}
        self._thumb_gen = 0
        self._jobs: queue.Queue = queue.Queue()
        self._results: queue.Queue = queue.Queue()
        self._worker: threading.Thread | None = None
        self._poll_job: str | None = None
        self._strip_items: list[str] = []

        self.slide_mode = tk.BooleanVar(value=False)
        self.media_only = tk.BooleanVar(value=bool(self.settings.get("media_only", True)))
        self.keys = keymap.load_keys(self.settings.get("keys"))
        self._tile_keys: dict[str, tk.Label] = {}
        self._recording: str | None = None
        self.show_strip = tk.BooleanVar(value=bool(self.settings.get("show_strip", False)))
        self.folder_name = tk.StringVar(value="Choose a folder")
        self.dest_name = tk.StringVar(value="Not chosen")
        self._tile_sig: tuple = ()
        self._arrow_boxes: dict[str, ttk.Combobox] = {}
        self._action_names: dict[str, str] = {}
        self._dialog: tk.Toplevel | None = None
        self._dialog_msg: tk.Label | None = None
        self.show_hidden = tk.BooleanVar(value=bool(self.settings.get("show_hidden", False)))
        self.next_after = tk.BooleanVar(value=bool(self.settings.get("next_after_rename", True)))
        self.new_name = tk.StringVar()  # the full new name (what is checked and saved)
        self.new_stem = tk.StringVar()  # what the user types: the name without its extension
        self.new_stem.trace_add("write", lambda *a: self._stem_changed())
        self.path_var = tk.StringVar()

        root.title("SimpleFile")
        theme.apply_theme(root)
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
        self.bar = bar
        self._brand(bar).pack(side="left", padx=(0, 12))
        self._build_simple_header()
        ttk.Button(bar, text="Open Folder...", command=self.choose_folder).pack(side="left")
        ttk.Button(bar, text="Open Files...", command=self.choose_files).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="Up", width=5, command=self.go_up).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="Refresh", command=self.refresh).pack(side="left", padx=(6, 0))
        self.view_btn = ttk.Button(bar, text="Slide view", command=self.toggle_slide_mode)
        self.view_btn.pack(side="left", padx=(6, 0))
        self.path_entry = ttk.Entry(bar, textvariable=self.path_var)
        self.path_entry.pack(side="left", fill="x", expand=True, padx=8)
        self.path_entry.bind("<Return>", lambda e: self.load_folder(self.path_var.get().strip().strip('"')))
        ttk.Checkbutton(bar, text="Show hidden", variable=self.show_hidden, command=self.refresh).pack(side="left")

        bottom = ttk.Frame(root, padding=(8, 4, 8, 8))
        bottom.pack(side="bottom", fill="x")
        self.bottom = bottom
        self._build_rename_bar(bottom)

        panes = ttk.PanedWindow(root, orient="horizontal")
        panes.pack(fill="both", expand=True, padx=8, pady=4)
        self.panes = panes

        left = ttk.Frame(panes)
        self.left = left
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
        self.nav = ttk.Frame(right)  # slide-view header (shown only in slide view)
        tk.Label(self.nav, text="\u25cf", foreground=theme.GREEN, background=theme.BG,
                 font=("Segoe UI", 9)).pack(side="left")
        self.counter = tk.Label(self.nav, text="", anchor="w", foreground=theme.SOFT, background=theme.BG,
                                font=("Segoe UI", 10))
        self.counter.pack(side="left", padx=(6, 12))
        self.file_label = tk.Label(self.nav, text="", anchor="e", foreground=theme.MUTED, background=theme.BG,
                                   font=("Segoe UI", 9))
        self.file_label.pack(side="right", fill="x", expand=True, padx=(0, 12))
        self.helper = tk.Label(right, text="Use the arrow keys or the buttons", foreground=theme.MUTED,
                               background=theme.BG, font=("Segoe UI", 9))
        # NeoPhoto-style action tiles (shown only in slide view)
        self.actions = tk.Frame(right, background=theme.BG)
        self.info_label = ttk.Label(right, text="Select a file to see a preview.", wraplength=520, justify="left")
        self.info_label.pack(fill="x", pady=(0, 4))
        self.pager = ttk.Frame(right)
        self.prev_btn = ttk.Button(self.pager, text="< Previous page", command=lambda: self.change_page(-1))
        self.prev_btn.pack(side="left")
        self.page_label = ttk.Label(self.pager, text="")
        self.page_label.pack(side="left", padx=8)
        self.next_btn = ttk.Button(self.pager, text="Next page >", command=lambda: self.change_page(1))
        self.next_btn.pack(side="left")
        self._rebuild_tiles()
        self.stage = tk.Frame(right, background=theme.CARD, highlightthickness=1,
                              highlightbackground=theme.CARD_BORDER, highlightcolor=theme.CARD_BORDER)
        self.stage.pack(fill="both", expand=True)
        self.stage.pack_propagate(False)
        self.stage.configure(takefocus=True)
        # video controls (below the stage, shown for videos)
        self.vbar = ttk.Frame(right)
        self.play_btn = ttk.Button(self.vbar, text="Play", width=7, command=self.toggle_play)
        self.play_btn.pack(side="left")
        self.scrub = ttk.Scale(self.vbar, from_=0, to=1000, orient="horizontal", command=self._on_scrub)
        self.scrub.pack(side="left", fill="x", expand=True, padx=8)
        self.time_label = ttk.Label(self.vbar, text="0:00 / 0:00", width=14, anchor="e")
        self.time_label.pack(side="left")
        # thumbnail filmstrip (below the stage, shown in slide view)
        self.strip_frame = ttk.Frame(right)
        self.strip_canvas = tk.Canvas(self.strip_frame, height=124, highlightthickness=0, background=theme.BG)
        self.strip_scroll = ttk.Scrollbar(self.strip_frame, orient="horizontal", command=self.strip_canvas.xview)
        self.strip_canvas.configure(xscrollcommand=self.strip_scroll.set)
        self.strip_canvas.pack(fill="x")
        self.strip_scroll.pack(fill="x")
        self.strip_inner = tk.Frame(self.strip_canvas, background=theme.BG)
        self.strip_canvas.create_window((0, 0), window=self.strip_inner, anchor="nw")
        self.strip_inner.bind("<Configure>",
                              lambda e: self.strip_canvas.configure(scrollregion=self.strip_canvas.bbox("all")))
        self._blank = tk.PhotoImage(width=96, height=96)
        self._blank.put(theme.PANEL, to=(0, 0, 96, 96))
        self.image_label = tk.Label(self.stage, background=theme.CARD)
        self.text_frame = ttk.Frame(self.stage)
        self.text_widget = tk.Text(self.text_frame, wrap="none", font=("Consolas", 10), state="disabled",
                                   borderwidth=0, background=theme.FIELD, foreground=theme.TEXT,
                                   insertbackground=theme.TEXT, selectbackground="#27324a")
        tsb = ttk.Scrollbar(self.text_frame, orient="vertical", command=self.text_widget.yview)
        self.text_widget.configure(yscrollcommand=tsb.set)
        tsb.pack(side="right", fill="y")
        self.text_widget.pack(side="left", fill="both", expand=True)
        self.note_label = tk.Label(self.stage, justify="center", foreground=MUTED, background=theme.CARD,
                                   wraplength=460)
        self.empty_frame = tk.Frame(self.stage, background=theme.CARD)
        self.empty_title = tk.Label(self.empty_frame, text="", background=theme.CARD, foreground=theme.TEXT,
                                    font=("Segoe UI", 14, "bold"), wraplength=620, justify="center")
        self.empty_title.pack(pady=(0, 6))
        self.empty_detail = tk.Label(self.empty_frame, text="", background=theme.CARD, foreground=theme.MUTED,
                                     font=("Segoe UI", 10), wraplength=620, justify="center")
        self.empty_detail.pack(pady=(0, 14))
        self.empty_buttons = tk.Frame(self.empty_frame, background=theme.CARD)
        self.empty_buttons.pack()
        self.stage.bind("<Configure>", self._on_stage_resize)

        for seq in ("<F2>", "<Control-l>"):
            root.bind(seq, lambda e: self.focus_rename())
        root.bind("<F5>", lambda e: self.refresh())
        root.bind("<Control-o>", lambda e: self.choose_folder())
        root.bind("<Alt-Up>", lambda e: self.go_up())
        self.tree.bind("<Control-z>", lambda e: self.do_undo())
        for seq, d in (("<Prior>", -1), ("<Next>", 1), ("<Alt-Left>", -1), ("<Alt-Right>", 1)):
            root.bind(seq, lambda e, d=d: self.step(d) if self.slide_mode.get() else None)
        root.bind("<Key>", self._on_key)

    def _brand(self, parent) -> tk.Frame:
        brand = tk.Frame(parent, background=theme.BG)
        tk.Label(brand, text="S\u25c8", background=theme.ACCENT, foreground="white",
                 font=("Segoe UI", 12, "bold"), width=3).pack(side="left")
        tk.Label(brand, text="SimpleFile", background=theme.BG, foreground=theme.TEXT,
                 font=("Segoe UI", 13, "bold")).pack(side="left", padx=(8, 0))
        return brand

    def _build_simple_header(self) -> None:
        """NeoPhoto-style header: brand, Undo / List view / Settings, then one folder picker."""
        self.simple_top = ttk.Frame(self.root, padding=(12, 10, 12, 4))
        self._brand(self.simple_top).pack(side="left")
        ttk.Button(self.simple_top, text="Settings", command=self.open_settings).pack(side="right")
        ttk.Button(self.simple_top, text="List view", command=lambda: self.set_slide_mode(False)).pack(
            side="right", padx=(0, 8))
        ttk.Button(self.simple_top, text="Up a folder", command=self.go_up).pack(side="right", padx=(0, 8))
        self.undo_top = ttk.Button(self.simple_top, text="Undo", command=self.do_undo, state="disabled")
        self.undo_top.pack(side="right", padx=(0, 8))

        self.folder_strip = tk.Frame(self.root, background=theme.PANEL, highlightthickness=1,
                                     highlightbackground=theme.BORDER)
        self._picker(self.folder_strip, "\u25a3", theme.BLUE, "#202e53", "WORKING FOLDER",
                     self.folder_name, self.choose_folder)
        tk.Frame(self.folder_strip, background=theme.BORDER, width=1).pack(side="left", fill="y", pady=6)
        self._picker(self.folder_strip, "\u2713", theme.GREEN, theme.TILE_GREEN, "SEND-TO FOLDER",
                     self.dest_name, self.choose_destination)

    def _picker(self, parent, symbol: str, fg: str, tile: str, caption: str, var: tk.StringVar, command) -> None:
        box = tk.Frame(parent, background=theme.PANEL, cursor="hand2")
        box.pack(side="left", fill="x", expand=True)
        mark = tk.Label(box, text=symbol, foreground=fg, background=tile, width=3, font=("Segoe UI", 14))
        mark.pack(side="left", padx=10, pady=8)
        text = tk.Frame(box, background=theme.PANEL)
        text.pack(side="left", fill="x", expand=True)
        tk.Label(text, text=caption, foreground=theme.MUTED, background=theme.PANEL,
                 font=("Segoe UI", 8, "bold"), anchor="w").pack(anchor="w")
        tk.Label(text, textvariable=var, foreground=theme.TEXT, background=theme.PANEL,
                 font=("Segoe UI", 10, "bold"), anchor="w").pack(anchor="w")
        tk.Label(box, text="\u2304", foreground=theme.MUTED, background=theme.PANEL,
                 font=("Segoe UI", 12)).pack(side="right", padx=12)
        for w in (box, mark, text, *text.winfo_children(), *box.winfo_children()):
            w.bind("<Button-1>", lambda e: command())

    def _build_rename_bar(self, parent: ttk.Frame) -> None:
        row = ttk.Frame(parent)
        row.pack(fill="x")
        ttk.Label(row, text="New name:").pack(side="left")
        self.name_entry = ttk.Entry(row, textvariable=self.new_stem, font=("Segoe UI", 11))
        self.name_entry.pack(side="left", fill="x", expand=True, padx=(8, 0))
        self.ext_label = ttk.Label(row, text="", font=("Segoe UI", 11, "bold"))
        self.ext_label.pack(side="left", padx=(2, 8))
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
        self.message = tk.Label(row2, anchor="w", justify="left", foreground=MUTED, background=theme.BG, text="")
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
        self.folder_name.set(os.path.basename(folder.rstrip("\\/")) or folder)
        self._refresh_destination()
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
        self.rebuild_strip()
        if select and self.tree.exists(select):
            self.select_path(select)
        elif not entries:
            self.set_message("This folder is empty.", MUTED)
        else:
            self.set_message(f"{len(entries)} item(s). Click a file to preview it.", MUTED)
        if self.slide_mode.get():
            if not self.selected:
                items = self._slide_items()
                if items:
                    self.select_path(items[0])
            self._update_nav()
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
        self._stop_video()
        self._update_buttons()
        self._update_nav()
        if not self.selected:
            self._clear_preview("Select a file to see a preview.")
            self.new_stem.set("")
            self.new_name.set("")
            self._update_nav()  # a cleared preview must not hide the empty-folder message
            return
        name = os.path.basename(self.selected)
        self.ext_label.configure(text=self._ext())
        self.new_stem.set(self._stem_of(name))
        self.new_name.set(name)
        self.name_entry.selection_range(0, "end")
        self.name_entry.icursor("end")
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
        if self.preview and self.preview.kind in ("image", "pdf", "video") and not self.playing:
            if self._preview_job:
                self.root.after_cancel(self._preview_job)
            self._preview_job = self.root.after(200, self.refresh_preview)

    def refresh_preview(self) -> None:
        """Build and display the preview for the selected item right now."""
        self._preview_job = None
        if not self.selected or self.playing:
            return  # never interrupt a playing video; selecting another item stops it first
        self.root.update_idletasks()
        w = max(self.stage.winfo_width() - 8, 200)
        h = max(self.stage.winfo_height() - 8, 200)
        self.preview = build_preview(self.selected, w, h, self.pdf_page)
        self._show_preview(self.preview)

    def _hide_stage_children(self) -> None:
        for widget in (self.image_label, self.text_frame, self.note_label, self.empty_frame):
            widget.place_forget()
        self.pager.pack_forget()
        self.vbar.pack_forget()

    def _clear_preview(self, note: str) -> None:
        self.preview = None
        self._stop_video()
        self._hide_stage_children()
        self.info_label.configure(text=note)
        self.note_label.configure(text="")

    def _show_preview(self, pv: Preview) -> None:
        self._stop_video()
        self._hide_stage_children()
        base = os.path.basename(self.selected or "")
        self.info_label.configure(text=f"{base}\n{pv.info}")
        if self.slide_mode.get():
            self._update_nav()
        if pv.kind in ("image", "pdf", "video"):
            self._photo = tk.PhotoImage(data=base64.b64encode(pv.png))
            self.image_label.configure(image=self._photo)
            self.image_label.place(relx=0.5, rely=0.5, anchor="center")
        if pv.kind in ("pdf", "doc") and pv.pages > 1:
            self.pager.pack(fill="x", pady=(0, 4), before=self.stage)
            noun = "Page" if pv.kind == "pdf" or "Word" in pv.info else ("Sheet" if "Excel" in pv.info or "spreadsheet" in pv.info else "Slide")
            self.page_label.configure(text=f"{noun} {pv.page + 1} of {pv.pages}")
            self.prev_btn.state(["!disabled"] if pv.page > 0 else ["disabled"])
            self.next_btn.state(["!disabled"] if pv.page < pv.pages - 1 else ["disabled"])
        if pv.kind == "video":
            self._open_video()
        elif pv.kind in ("text", "doc"):
            self.text_widget.configure(state="normal")
            self.text_widget.delete("1.0", "end")
            self.text_widget.insert("1.0", pv.text)
            self.text_widget.configure(state="disabled")
            self.text_frame.place(relx=0, rely=0, relwidth=1, relheight=1)
        elif pv.kind not in ("image", "pdf"):
            self.note_label.configure(text=pv.text, foreground=BAD if pv.kind == "error" else MUTED)
            self.note_label.place(relx=0.5, rely=0.5, anchor="center")

    def change_page(self, delta: int) -> None:
        if self.preview and self.preview.kind in ("pdf", "doc"):
            self.pdf_page = max(0, min(self.preview.pages - 1, self.pdf_page + delta))
            self.refresh_preview()

    # -------------------------------------------------------------------- video
    def _stage_box(self) -> tuple[int, int]:
        self.root.update_idletasks()
        return max(self.stage.winfo_width() - 8, 200), max(self.stage.winfo_height() - 8, 200)

    def _open_video(self) -> None:
        """Open the selected video for playback and show its controls (silent preview)."""
        try:
            self.video = VideoClip(self.selected)  # type: ignore[arg-type]
        except (VideoError, ImportError):
            self.video = None
            return
        self.play_btn.configure(text="Play")
        self._set_scrub(0.0)
        self._update_time_label()
        self.vbar.pack(side="bottom", fill="x", pady=(6, 0), before=self.stage)

    def _stop_video(self) -> None:
        if self._play_job:
            self.root.after_cancel(self._play_job)
            self._play_job = None
        self.playing = False
        if self.video:
            self.video.close()
            self.video = None
        try:
            self.play_btn.configure(text="Play")
        except tk.TclError:
            pass

    def toggle_play(self) -> None:
        if not self.video:
            return
        if self.playing:
            self._pause()
            return
        if self.video.frames and self.video.pos >= self.video.frames - 1:
            self.video.seek(0)
        if self._preview_job:
            self.root.after_cancel(self._preview_job)
            self._preview_job = None
        self.playing = True
        self.play_btn.configure(text="Pause")
        self._play_started = time.perf_counter()
        self._play_start_pos = self.video.pos
        self._tick()

    def _pause(self) -> None:
        self.playing = False
        if self._play_job:
            self.root.after_cancel(self._play_job)
            self._play_job = None
        self.play_btn.configure(text="Play")

    def _tick(self) -> None:
        self._play_job = None
        if not self.playing or not self.video:
            return
        video = self.video
        # If decoding is slower than real time, drop frames so the picture keeps up with the clock.
        wanted = self._play_start_pos + int((time.perf_counter() - self._play_started) * video.fps)
        for _ in range(min(max(wanted - video.pos - 1, 0), 8)):
            video.skip_frame()
        started = time.perf_counter()
        frame = video.read_frame()
        if frame is None:  # reached the end
            self._pause()
            video.seek(0)
            self._set_scrub(0.0)
            self._update_time_label()
            return
        self._draw_frame(frame)
        self._set_scrub(video.pos / video.frames if video.frames else 0.0)
        self._update_time_label()
        delay = max(1, int(1000 / video.fps - (time.perf_counter() - started) * 1000))
        self._play_job = self.root.after(delay, self._tick)

    def _draw_frame(self, frame) -> None:
        w, h = self._stage_box()
        self._photo = tk.PhotoImage(data=frame_to_ppm(frame, w, h))
        self.image_label.configure(image=self._photo)

    def _set_scrub(self, fraction: float) -> None:
        self._scrub_lock = True
        try:
            self.scrub.set(max(0.0, min(1.0, fraction)) * 1000)
        finally:
            self._scrub_lock = False

    def _on_scrub(self, value: str) -> None:
        if self._scrub_lock or not self.video:
            return
        self.video.seek_fraction(float(value) / 1000)
        frame = self.video.read_frame()
        if frame is not None:
            self._draw_frame(frame)
            self.video.seek(self.video.pos - 1)
        if self.playing:  # restart the clock from the new position
            self._play_started = time.perf_counter()
            self._play_start_pos = self.video.pos
        self._update_time_label()

    def _update_time_label(self) -> None:
        if self.video:
            self.time_label.configure(
                text=f"{format_duration(self.video.position_seconds)} / {format_duration(self.video.duration)}")

    # ----------------------------------------------------------------- slide view
    def _focus_class(self) -> str:
        try:
            widget = self.root.focus_get()
            return widget.winfo_class() if widget else ""
        except (KeyError, tk.TclError):
            return ""

    def toggle_slide_mode(self) -> None:
        self.set_slide_mode(not self.slide_mode.get())

    def set_slide_mode(self, on: bool) -> None:
        if on == self.slide_mode.get():
            return
        self.slide_mode.set(on)
        self.settings.set("slide_mode", on)
        if on:
            self.panes.forget(self.left)
            self.bar.pack_forget()
            self.bottom.pack_forget()
            self.info_label.pack_forget()
            self.simple_top.pack(fill="x", before=self.panes)
            self.folder_strip.pack(fill="x", padx=12, pady=(2, 6), before=self.panes)
            self.nav.pack(fill="x", pady=(0, 6), before=self._main_anchor())
            if self.show_strip.get():
                self._pack_strip()
            self.actions.pack(side="bottom", fill="x", pady=(8, 0), before=self.stage)
            self.helper.pack(side="bottom", pady=(8, 0), before=self.stage)
            self.view_btn.configure(text="List view")
            self.rebuild_strip()
            self.stage.focus_set()
            if not self.selected:
                items = self._slide_items()
                if items:
                    self.select_path(items[0])
        else:
            self._close_dialog()
            self.nav.pack_forget()
            self.strip_frame.pack_forget()
            self.actions.pack_forget()
            self.helper.pack_forget()
            self.simple_top.pack_forget()
            self.folder_strip.pack_forget()
            self.bar.pack(fill="x", before=self.panes)
            self.bottom.pack(side="bottom", fill="x", before=self.panes)
            self.info_label.pack(fill="x", pady=(0, 4), before=self._main_anchor())
            self.panes.insert(0, self.left, weight=2)
            self.view_btn.configure(text="Slide view")
            if self.selected and self.tree.exists(self.selected):
                self.tree.see(self.selected)
        self._update_nav()
        if self.selected:
            self._on_stage_resize()

    # ------------------------------------------------------------ keyboard shortcuts
    def _on_key(self, event) -> str | None:
        """One place that turns key presses into actions, using the user's key map."""
        if self._recording or self._dialog_open():
            return None
        spec = keymap.event_to_spec(event.keysym, event.state)
        action = keymap.action_for(self.keys, spec)
        if action is None:
            return None
        plain = "Ctrl+" not in spec and "Alt+" not in spec
        if plain and self._focus_class() in ("TEntry", "Entry", "Text"):
            return None  # typing in a text box
        slide = self.slide_mode.get()
        if action == "play":
            if self.video:
                self.toggle_play()
        elif action == "list":
            self.toggle_slide_mode()
        elif not slide:
            return None
        elif action == "previous":
            self.step(-1)
        elif action == "next":
            self.step(1)
        elif action == "rename":
            self.open_rename_dialog()
        elif action == "open":
            if self.selected:
                self.open_selected()
        elif action == "undo":
            self.do_undo()
        elif action in ("delete", "organize", "move"):
            self.send_selected(action)
        return "break"

    def set_key(self, action: str, spec: str) -> tuple[bool, str]:
        ok, message = keymap.assign(self.keys, action, spec)
        if ok:
            self._keys_changed()
        return ok, message

    def reset_keys(self) -> None:
        self.keys = dict(keymap.DEFAULTS)
        self._keys_changed()

    def _keys_changed(self) -> None:
        self.settings.set("keys", dict(self.keys))
        self._rebuild_tiles()
        for action, button in getattr(self, "_key_buttons", {}).items():
            try:
                button.configure(text=keymap.spec_label(self.keys.get(action, "")))
            except tk.TclError:
                pass
        for arrow, box in self._arrow_boxes.items():
            try:
                action = keymap.action_for(self.keys, arrow)
                box.set(keymap.ACTIONS[action][0] if action in keymap.TILE_ACTIONS else "Nothing")
            except tk.TclError:
                pass

    def apply_preset(self, name: str) -> None:
        keymap.apply_preset(self.keys, name)
        self._keys_changed()

    def set_arrow(self, arrow: str, action: str | None) -> tuple[bool, str]:
        """Make `arrow` (Left/Up/Down/Right) do `action`, or nothing when action is None."""
        if action is None:
            keymap.clear_key(self.keys, arrow)
            self._keys_changed()
            return True, f"{arrow} now does nothing."
        ok, message = self.set_key(action, arrow)
        return ok, message

    def _start_recording(self, action: str) -> None:
        self._recording = action
        button = self._key_buttons[action]
        button.configure(text="Press a key...")
        self._key_note.configure(text="Press the new key. Esc cancels.", foreground=theme.BLUE)
        self._dialog.focus_force()

    def _record_key(self, event) -> str | None:
        action = self._recording
        if not action:
            return None
        if event.keysym == "Escape":
            self._recording = None
            self._keys_changed()
            self._key_note.configure(text="Cancelled.", foreground=theme.MUTED)
            return "break"
        spec = keymap.event_to_spec(event.keysym, event.state)
        if spec is None:
            return "break"  # a lone Shift/Ctrl/Alt press; wait for the real key
        self._recording = None
        ok, message = self.set_key(action, spec)
        self._keys_changed()
        self._key_note.configure(text=message, foreground=GOOD if ok else BAD)
        return "break"

    def _refresh_empty_state(self, items: list[str]) -> None:
        """Explain an empty simple view instead of showing a blank card, and offer ways forward."""
        if items:
            self.empty_frame.place_forget()
            return
        children = list(self.tree.get_children())
        folders = [c for c in children if os.path.isdir(c)]
        others = [c for c in children if not os.path.isdir(c)]
        for child in self.empty_buttons.winfo_children():
            child.destroy()
        name = self.folder_name.get()
        if folders and not others:
            title = f"No files in {name}, only folders"
            detail = "Pick a folder below to open it."
        elif others and self.media_only.get():
            title = f"No photos, videos or documents in {name}"
            detail = f"{len(others)} other file(s) are hidden by the file-type filter."
        elif children:
            title = f"Nothing to show in {name}"
            detail = "Pick a folder below to open it."
        else:
            title = f"{name} is empty"
            detail = "There are no files here. Try another folder."
        if folders and (others or not self.media_only.get()):
            detail += f"  There are also {len(folders)} folder(s) here."
        self.empty_title.configure(text=title)
        self.empty_detail.configure(text=detail)
        buttons = []
        if others and self.media_only.get():
            buttons.append(("Show all file types", self._show_all_types))
        for folder in folders[:12]:
            buttons.append((os.path.basename(folder), lambda f=folder: self.load_folder(f)))
        buttons.append(("Up a folder", self.go_up))
        buttons.append(("Choose another folder...", self.choose_folder))
        for i, (text, command) in enumerate(buttons):
            ttk.Button(self.empty_buttons, text=text, command=command).grid(
                row=i // 3, column=i % 3, padx=4, pady=4, sticky="ew")
        if len(folders) > 12:
            tk.Label(self.empty_buttons, text=f"{len(folders) - 12} more folder(s): use Choose another folder.",
                     background=theme.CARD, foreground=theme.MUTED, font=("Segoe UI", 9)).grid(
                row=(len(buttons) // 3) + 1, column=0, columnspan=3, pady=(6, 0))
        self.empty_frame.place(relx=0.5, rely=0.5, anchor="center")

    def _show_all_types(self) -> None:
        self.media_only.set(False)
        self._on_filter_change()
        items = self._slide_items()
        if items and not self.selected:
            self.select_path(items[0])
        self._update_nav()

    def _main_anchor(self):
        """Widget that the header/info rows are packed in front of (the pager when it is showing)."""
        return self.pager if self.pager.winfo_manager() else self.stage

    def _pack_strip(self) -> None:
        self.strip_frame.pack(side="bottom", fill="x", pady=(6, 0), before=self.stage)

    def _on_strip_toggle(self) -> None:
        self.settings.set("show_strip", bool(self.show_strip.get()))
        if not self.slide_mode.get():
            return
        if self.show_strip.get():
            self.strip_frame.pack_forget()
            self.actions.pack_forget()
            self.helper.pack_forget()
            self._pack_strip()
            self.actions.pack(side="bottom", fill="x", pady=(8, 0), before=self.stage)
            self.helper.pack(side="bottom", pady=(8, 0), before=self.stage)
            self.rebuild_strip()
        else:
            self.strip_frame.pack_forget()
        self._on_stage_resize()

    def _slide_items(self) -> list[str]:
        paths = [p for p in self.tree.get_children() if not os.path.isdir(p)]
        if self.media_only.get():
            paths = [p for p in paths if p == self.selected or media_kind(p) in ("image", "video", "document")]
        return paths

    def _on_filter_change(self) -> None:
        self.settings.set("media_only", bool(self.media_only.get()))
        self.rebuild_strip()
        self._update_nav()

    def step(self, delta: int) -> None:
        items = self._slide_items()
        if not items:
            return
        i = items.index(self.selected) if self.selected in items else (-1 if delta > 0 else len(items))
        j = max(0, min(len(items) - 1, i + delta))
        if items[j] != self.selected:
            self.select_path(items[j])

    def _action_command(self, action: str):
        return {
            "previous": lambda: self.step(-1),
            "next": lambda: self.step(1),
            "rename": self.open_rename_dialog,
            "open": lambda: self.selected and self.open_selected(),
            "delete": lambda: self.send_selected("delete"),
            "organize": lambda: self.send_selected("organize"),
            "move": lambda: self.send_selected("move"),
        }[action]

    def _tile_order(self) -> list[str]:
        """Tiles for the actions that have a key: arrows first (Left, Up, Down, Right), then the rest."""
        ordered = []
        for arrow, _ in keymap.ARROWS:
            action = keymap.action_for(self.keys, arrow)
            if action in keymap.TILE_ACTIONS:
                ordered.append(action)
        for action in keymap.TILE_ACTIONS:
            if action not in ordered and self.keys.get(action):
                ordered.append(action)
        return ordered

    def _tile_label(self, action: str) -> str:
        name = TILE_STYLE[action][1]
        if action == "move" and self.destination:
            short = os.path.basename(self.destination.rstrip("\\/")) or self.destination
            name = "Send to " + (short if len(short) <= 16 else short[:15] + "...")
        return name

    def _rebuild_tiles(self) -> None:
        order = self._tile_order()
        sig = tuple((a, self.keys.get(a, ""), self._tile_label(a)) for a in order)
        if sig == self._tile_sig:
            return
        self._tile_sig = sig
        for child in self.actions.winfo_children():
            child.destroy()
        self._tile_keys = {}
        for action in order:
            self._action_tile(action)
        if not order:
            tk.Label(self.actions, text="No keys are set. Open Settings > Keys to choose what the arrows do.",
                     foreground=theme.MUTED, background=theme.BG, font=("Segoe UI", 9)).pack(pady=8)

    def _action_tile(self, action: str) -> None:
        symbol, _name, fg, tile = TILE_STYLE[action]
        command = self._action_command(action)
        box = tk.Frame(self.actions, background=theme.BUTTON, highlightthickness=1,
                       highlightbackground=theme.BUTTON_BORDER, cursor="hand2")
        box.pack(side="left", expand=True, fill="x", padx=4)
        sym = tk.Label(box, text=symbol, foreground=fg, background=tile, width=3, font=("Segoe UI", 14, "bold"))
        sym.pack(side="left", padx=8, pady=7)
        text = tk.Frame(box, background=theme.BUTTON)
        text.pack(side="left", pady=7, padx=(0, 10))
        tk.Label(text, text=self._tile_label(action), foreground=theme.TEXT, background=theme.BUTTON,
                 font=("Segoe UI", 10, "bold"), anchor="w").pack(anchor="w")
        hint = tk.Label(text, text=keymap.spec_label(self.keys.get(action, "")), foreground=theme.MUTED,
                        background=theme.BUTTON, font=("Segoe UI", 9), anchor="w")
        hint.pack(anchor="w")
        self._tile_keys[action] = hint
        widgets = [box, sym, text, *text.winfo_children()]

        def enter(_e, w=widgets):
            for x in w:
                if x is not sym:
                    x.configure(background=theme.BUTTON_HOVER)

        def leave(_e, w=widgets):
            for x in w:
                if x is not sym:
                    x.configure(background=theme.BUTTON)

        for w in widgets:
            w.bind("<Button-1>", lambda e, c=command: c())
            w.bind("<Enter>", enter)
            w.bind("<Leave>", leave)

    # ------------------------------------------------- delete / organize / send-to
    @property
    def destination(self) -> str | None:
        per_folder = self.settings.get("destinations", {})
        if isinstance(per_folder, dict) and per_folder.get(self.folder):
            return per_folder[self.folder]
        return self.settings.get("destination") or None

    def set_destination(self, path: str) -> None:
        per_folder = self.settings.get("destinations", {})
        if not isinstance(per_folder, dict):
            per_folder = {}
        per_folder[self.folder] = path
        self.settings.set("destinations", per_folder)
        self.settings.set("destination", path)
        self._refresh_destination()

    def _refresh_destination(self) -> None:
        dest = self.destination
        self.dest_name.set((os.path.basename(dest.rstrip("\\/")) or dest) if dest else "Not chosen")
        self._rebuild_tiles()

    def choose_destination(self) -> bool:
        picked = filedialog.askdirectory(parent=self.root, initialdir=self.destination or self.folder or None,
                                         title="Choose the folder to send files to", mustexist=False)
        if not picked:
            return False
        self.set_destination(os.path.normpath(picked))
        self.set_message(f'Files will be sent to "{self.dest_name.get()}".', GOOD)
        return True

    def _neighbor(self, path: str) -> str | None:
        """The item to show after `path` goes away: the next one, or the one before it at the end."""
        if self.slide_mode.get():
            items = self._slide_items()
        else:
            items = [p for p in self.tree.get_children() if not os.path.isdir(p)]
        if path not in items:
            return None
        i = items.index(path)
        if i + 1 < len(items):
            return items[i + 1]
        return items[i - 1] if i > 0 else None

    def send_selected(self, kind: str) -> bool:
        """Move the selected file: 'delete' -> Delete folder, 'organize' -> Organize folder, 'move' -> send-to folder.

        Nothing is ever erased. A name clash gets ' (2)'. The move can be undone."""
        path = self.selected
        if not path or os.path.isdir(path):
            self.set_message("Pick a file first.", MUTED)
            return False
        if kind == "delete":
            dest, done = os.path.join(self.folder, "Delete"), "Moved to the Delete folder"
        elif kind == "organize":
            dest, done = os.path.join(self.folder, "Organize"), "Moved to the Organize folder"
        else:
            dest = self.destination
            if not dest:
                if self.quiet or not self.choose_destination():
                    self.report_error("Choose a send-to folder first (Settings, or the Send-to folder bar).")
                    return False
                dest = self.destination
            done = f'Sent to "{os.path.basename(dest.rstrip(chr(92) + "/")) or dest}"'
        nxt = self._neighbor(path)
        try:
            new_path = move_path(path, dest)
        except RenameError as exc:
            self.report_error(str(exc))
            return False
        self.history.record(path, new_path)
        if path in self._thumbs:
            self._thumbs.pop(path)
        self.load_folder(self.folder)
        if nxt and self.tree.exists(nxt):
            self.select_path(nxt)
        self.set_message(f'{done}: "{os.path.basename(new_path)}". Undo puts it back.', GOOD)
        self._update_buttons()
        return True

    def _update_nav(self) -> None:
        if not self.slide_mode.get():
            return
        items = self._slide_items()
        if self.selected in items:
            self.counter.configure(text=f"{items.index(self.selected) + 1} of {len(items)}")
        else:
            self.counter.configure(text=f"{len(items)} item(s)")
        self._refresh_empty_state(items)
        if not self.selected:
            self.file_label.configure(text="")
        elif self.preview and self.preview.info:
            self.file_label.configure(text=f"{os.path.basename(self.selected)}   |   "
                                           f"{self.preview.info.replace(chr(10), '  ')}")
        else:
            self.file_label.configure(text=os.path.basename(self.selected))
        self._highlight_strip()

    # ----------------------------------------------------------------- filmstrip
    MAX_STRIP_ITEMS = 500

    def rebuild_strip(self) -> None:
        if not self.slide_mode.get() or not self.show_strip.get():
            return
        self._thumb_gen += 1
        for child in self.strip_inner.winfo_children():
            child.destroy()
        self._thumb_labels = {}
        self._strip_items = self._slide_items()[: self.MAX_STRIP_ITEMS]
        while not self._jobs.empty():
            try:
                self._jobs.get_nowait()
            except queue.Empty:
                break
        for col, path in enumerate(self._strip_items):
            name = os.path.basename(path)
            short = name if len(name) <= 14 else name[:6] + "..." + name[-6:]
            lbl = tk.Label(self.strip_inner, image=self._thumbs.get(path, self._blank), text=short, compound="top",
                           font=("Segoe UI", 8), foreground=theme.SOFT, background=theme.BG, borderwidth=0, highlightthickness=3,
                           highlightbackground=theme.BG, cursor="hand2")
            lbl.grid(row=0, column=col, padx=2, pady=2)
            lbl.bind("<Button-1>", lambda e, p=path: self.select_path(p))
            self._thumb_labels[path] = lbl
        start = self._strip_items.index(self.selected) if self.selected in self._strip_items else 0
        order = sorted(range(len(self._strip_items)), key=lambda i: abs(i - start))
        for i in order:
            path = self._strip_items[i]
            if path not in self._thumbs:
                self._jobs.put((self._thumb_gen, path))
        if self._worker is None:
            self._worker = threading.Thread(target=self._thumb_worker, daemon=True)
            self._worker.start()
            self._poll_job = self.root.after(60, self._poll_thumbs)
        self._highlight_strip()

    def _thumb_worker(self) -> None:
        while True:
            gen, path = self._jobs.get()
            if gen != self._thumb_gen:
                continue
            try:
                png = make_thumbnail(path)
            except Exception:
                continue
            self._results.put((gen, path, png))

    def _poll_thumbs(self) -> None:
        try:
            while True:
                _gen, path, png = self._results.get_nowait()
                photo = tk.PhotoImage(data=base64.b64encode(png))
                self._thumbs[path] = photo
                lbl = self._thumb_labels.get(path)
                if lbl is not None and lbl.winfo_exists():
                    lbl.configure(image=photo)
        except queue.Empty:
            pass
        except tk.TclError:
            return
        try:
            self._poll_job = self.root.after(80, self._poll_thumbs)
        except tk.TclError:
            pass

    def _highlight_strip(self) -> None:
        for path, lbl in self._thumb_labels.items():
            try:
                lbl.configure(highlightbackground=theme.ACCENT if path == self.selected else theme.BG)
            except tk.TclError:
                continue
        lbl = self._thumb_labels.get(self.selected or "")
        if lbl is not None:
            self.root.update_idletasks()
            total = max(self.strip_inner.winfo_width(), 1)
            view = self.strip_canvas.winfo_width()
            x = lbl.winfo_x() + lbl.winfo_width() / 2
            self.strip_canvas.xview_moveto(max(0.0, min(1.0, (x - view / 2) / total)))

    # ------------------------------------------------------------------ rename
    def focus_rename(self) -> None:
        if self.slide_mode.get():
            self.open_rename_dialog()
            return
        if self.selected:
            self.name_entry.focus_set()
            self.name_entry.selection_range(0, "end")

    def _ext(self) -> str:
        """The extension of the selected file (such as '.jpg'). It is fixed and cannot be renamed. Folders have none."""
        if not self.selected or os.path.isdir(self.selected):
            return ""
        return os.path.splitext(os.path.basename(self.selected))[1]

    def _stem_of(self, name: str) -> str:
        ext = self._ext()
        return name[: -len(ext)] if ext and name.endswith(ext) else name

    def _stem_changed(self) -> None:
        """Build the full name from what was typed plus the fixed extension."""
        ext = self._ext()
        stem = self.new_stem.get()
        if ext and stem.lower().endswith(ext.lower()):
            stem = stem[: -len(ext)]  # they typed the extension too; do not double it
        self.new_name.set(stem + ext if self.selected and stem.strip() else "")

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
            self.rename_btn.state(["!disabled"])
        else:
            text = check.message
            color = MUTED if check.unchanged else BAD
            self.rename_btn.state(["disabled"])
        self.set_message(text, color)

    def set_message(self, text: str, color: str = MUTED) -> None:
        self.message.configure(text=text, foreground=color)
        if color == MUTED:
            self.helper.configure(text="Use the arrow keys or the buttons", foreground=theme.MUTED)
        else:
            self.helper.configure(text=text.split("\n")[0], foreground=color)
        if self._dialog_msg is not None and self._dialog_open():
            self._dialog_msg.configure(text=text, foreground=color)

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
        if old_path in self._thumbs:
            self._thumbs[new_path] = self._thumbs.pop(old_path)
        self.load_folder(self.folder)
        target = nxt if (nxt and self.tree.exists(nxt)) else new_path
        self.select_path(target)
        if target == new_path:
            self.set_message(f'Renamed to "{os.path.basename(new_path)}".', GOOD)
        else:
            self.set_message(f'Renamed to "{os.path.basename(new_path)}". Now showing the next file.', GOOD)
            if not self.slide_mode.get():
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
        if now_path in self._thumbs:
            self._thumbs[before_path] = self._thumbs.pop(now_path)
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
        self.undo_top.state(["!disabled" if len(self.history) else "disabled"])
        if not self.selected:
            self.rename_btn.state(["disabled"])

    # ------------------------------------------------------------------ closing
    def _save_prefs(self) -> None:
        self.settings.set("show_hidden", bool(self.show_hidden.get()))
        self.settings.set("next_after_rename", bool(self.next_after.get()))
        self.settings.set("media_only", bool(self.media_only.get()))
        self.settings.set("view", "slide" if self.slide_mode.get() else "list")
        self.settings.set("show_strip", bool(self.show_strip.get()))
        self.settings.set("keys", dict(self.keys))

    # ------------------------------------------------------------------ dialogs
    def _dialog_open(self) -> bool:
        try:
            return self._dialog is not None and bool(self._dialog.winfo_exists())
        except tk.TclError:
            return False

    def _close_dialog(self) -> None:
        self._recording = None
        if self._dialog_open():
            try:
                self._dialog.grab_release()
            except tk.TclError:
                pass
            self._dialog.destroy()
        self._dialog = None
        self._dialog_msg = None
        self._arrow_boxes = {}
        self._key_buttons = {}

    def _new_dialog(self, title: str, eyebrow: str, width: int = 460, top: int = 120) -> tk.Frame:
        self._close_dialog()
        dlg = tk.Toplevel(self.root)
        dlg.title(title)
        dlg.configure(background=theme.PANEL)
        dlg.transient(self.root)
        dlg.resizable(False, False)
        self._dialog = dlg
        body = tk.Frame(dlg, background=theme.PANEL, padx=22, pady=18)
        body.pack(fill="both", expand=True)
        tk.Label(body, text=eyebrow, foreground=theme.MUTED, background=theme.PANEL,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        tk.Label(body, text=title, foreground=theme.TEXT, background=theme.PANEL,
                 font=("Segoe UI", 16, "bold")).pack(anchor="w", pady=(2, 12))
        self.root.update_idletasks()
        x = self.root.winfo_rootx() + max((self.root.winfo_width() - width) // 2, 0)
        y = self.root.winfo_rooty() + top
        dlg.geometry(f"+{x}+{y}")
        dlg.bind("<Escape>", lambda e: self._close_dialog())
        return body

    def open_rename_dialog(self) -> None:
        """Small NeoPhoto-style rename window: type the new name, press Enter."""
        if not self.selected:
            return
        if self._dialog_open():
            self._dialog.lift()
            return
        body = self._new_dialog("Rename file", "RENAME")
        field = tk.Frame(body, background=theme.PANEL)
        field.pack(fill="x")
        ext = self._ext()
        if ext:
            tk.Label(field, text=ext, foreground=theme.SOFT, background=theme.PANEL,
                     font=("Segoe UI", 12, "bold")).pack(side="right", padx=(4, 0))
        entry = ttk.Entry(field, textvariable=self.new_stem, font=("Segoe UI", 12), width=40)
        entry.pack(side="left", fill="x", expand=True)
        self._dialog_msg = tk.Label(body, anchor="w", justify="left", wraplength=420, foreground=MUTED,
                                    background=theme.PANEL, text="", font=("Segoe UI", 9))
        self._dialog_msg.pack(fill="x", pady=(8, 0))
        row = tk.Frame(body, background=theme.PANEL)
        row.pack(fill="x", pady=(16, 0))
        ttk.Button(row, text="Save new name", command=self.submit_rename_dialog).pack(side="right")
        ttk.Button(row, text="Cancel", command=self._close_dialog).pack(side="right", padx=(0, 8))
        entry.bind("<Return>", lambda e: self.submit_rename_dialog())
        self.update_message()
        entry.focus_set()
        entry.selection_range(0, "end")
        entry.icursor("end")
        try:
            self._dialog.grab_set()
        except tk.TclError:
            pass

    def submit_rename_dialog(self) -> bool:
        if self.do_rename():
            self._close_dialog()
            if self.slide_mode.get():
                self.stage.focus_set()
            return True
        return False

    def open_settings(self) -> None:
        if self._dialog_open():
            self._dialog.lift()
            return
        body = self._new_dialog("Settings", "PREFERENCES", width=720, top=10)
        tabs = ttk.Notebook(body)
        tabs.pack(fill="both", expand=True)
        general = tk.Frame(tabs, background=theme.PANEL, padx=16, pady=12)
        keys_tab = tk.Frame(tabs, background=theme.PANEL, padx=16, pady=12)
        tabs.add(general, text="General")
        tabs.add(keys_tab, text="Keys")
        self._build_general_tab(general)
        self._build_keys_tab(keys_tab)
        row = tk.Frame(body, background=theme.PANEL)
        row.pack(fill="x", pady=(14, 0))
        ttk.Button(row, text="Done", command=self._close_dialog).pack(side="right")
        self._dialog.bind("<Key>", self._record_key)

    def _build_general_tab(self, tab: tk.Frame) -> None:
        line = tk.Frame(tab, background=theme.PANEL)
        line.pack(fill="x")
        ttk.Button(line, text="Choose working folder...", command=lambda: (self._close_dialog(),
                                                                          self.choose_folder())).pack(side="left")
        ttk.Button(line, text="Choose send-to folder...", command=self.choose_destination).pack(side="left", padx=8)
        for text, var, cmd in (
            ("Only show photos, videos and documents", self.media_only, self._on_filter_change),
            ("Show a thumbnail strip", self.show_strip, self._on_strip_toggle),
            ("Go to the next file after renaming", self.next_after, self._save_prefs),
            ("Show hidden files", self.show_hidden, self.refresh),
        ):
            ttk.Checkbutton(tab, text=text, variable=var, command=cmd, style="Dialog.TCheckbutton").pack(
                anchor="w", pady=(10, 0))
        tk.Label(tab, justify="left", wraplength=640, foreground=theme.MUTED, background=theme.PANEL,
                 font=("Segoe UI", 9),
                 text="Delete never erases anything. It moves the file into a folder named Delete inside the "
                      "working folder, and Organize does the same with a folder named Organize. Send to chosen "
                      "folder moves it to the send-to folder. If a name is already taken the file becomes "
                      "'name (2)'. Undo puts the last file back. Empty the Delete folder yourself when you are sure."
                 ).pack(anchor="w", pady=(18, 0))

    def _build_keys_tab(self, tab: tk.Frame) -> None:
        tk.Label(tab, text="What each arrow does", foreground=theme.TEXT, background=theme.PANEL,
                 font=("Segoe UI", 11, "bold")).pack(anchor="w")
        names = {keymap.ACTIONS[a][0]: a for a in keymap.TILE_ACTIONS}
        self._arrow_boxes = {}
        for arrow, caption in keymap.ARROWS:
            line = tk.Frame(tab, background=theme.PANEL)
            line.pack(fill="x", pady=3)
            tk.Label(line, text=caption, width=12, anchor="w", foreground=theme.SOFT, background=theme.PANEL,
                     font=("Segoe UI", 10)).pack(side="left")
            box = ttk.Combobox(line, state="readonly", values=["Nothing", *names], width=34)
            box.pack(side="left")
            current = keymap.action_for(self.keys, arrow)
            box.set(keymap.ACTIONS[current][0] if current in keymap.TILE_ACTIONS else "Nothing")
            box.bind("<<ComboboxSelected>>",
                     lambda e, a=arrow, b=box: self._arrow_picked(a, names.get(b.get())))
            self._arrow_boxes[arrow] = box
        presets = tk.Frame(tab, background=theme.PANEL)
        presets.pack(fill="x", pady=(8, 0))
        ttk.Button(presets, text="NeoPhoto layout", command=lambda: self._preset_clicked("neophoto")).pack(side="left")
        ttk.Button(presets, text="Restore default keys", command=self._defaults_clicked).pack(side="left", padx=8)
        tk.Label(tab, text="NeoPhoto layout: Left deletes, Up organizes, Down renames, Right sends to the chosen "
                           "folder. Page Up / Page Down always go to the previous / next file.",
                 justify="left", wraplength=640, foreground=theme.MUTED, background=theme.PANEL,
                 font=("Segoe UI", 9)).pack(anchor="w", pady=(6, 0))
        tk.Label(tab, text="All shortcuts (click one, then press the key you want)", foreground=theme.TEXT,
                 background=theme.PANEL, font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(14, 4))
        grid = tk.Frame(tab, background=theme.PANEL)
        grid.pack(fill="x")
        self._key_buttons = {}
        for i, (action, (label, _default)) in enumerate(keymap.ACTIONS.items()):
            col, row = divmod(i, 5)
            tk.Label(grid, text=label, anchor="w", foreground=theme.SOFT, background=theme.PANEL,
                     font=("Segoe UI", 9)).grid(row=row, column=col * 2, sticky="w", pady=2, padx=(0 if not col else 18, 8))
            button = ttk.Button(grid, text=keymap.spec_label(self.keys.get(action, "")), width=11,
                                command=lambda a=action: self._start_recording(a))
            button.grid(row=row, column=col * 2 + 1, sticky="e", pady=2)
            self._key_buttons[action] = button
        self._key_note = tk.Label(tab, text="", anchor="w", justify="left", wraplength=640,
                                  foreground=theme.MUTED, background=theme.PANEL, font=("Segoe UI", 9))
        self._key_note.pack(fill="x", pady=(8, 0))

    def _arrow_picked(self, arrow: str, action: str | None) -> None:
        ok, message = self.set_arrow(arrow, action)
        self._key_note.configure(text=message, foreground=GOOD if ok else BAD)

    def _preset_clicked(self, name: str) -> None:
        self.apply_preset(name)
        self._key_note.configure(text="NeoPhoto layout applied.", foreground=GOOD)

    def _defaults_clicked(self) -> None:
        self.reset_keys()
        self._key_note.configure(text="Default keys restored.", foreground=GOOD)

    def close(self) -> None:
        self._stop_video()
        self._close_dialog()
        for job in (self._poll_job, self._preview_job):
            if job:
                try:
                    self.root.after_cancel(job)
                except tk.TclError:
                    pass
        self._save_prefs()
        try:
            self.settings.set("geometry", self.root.geometry())
        except tk.TclError:
            pass
        self.settings.save()
        self.root.destroy()


def run(start: str | None = None) -> None:
    root = tk.Tk()
    app = SimpleFileApp(root, start)
    if app.settings.get("view", "slide") == "slide":
        app.set_slide_mode(True)
    root.mainloop()
