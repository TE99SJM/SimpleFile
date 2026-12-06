"""NeoPhoto-style dark theme for SimpleFile (palette taken from NeoPhoto's styles.css)."""

from __future__ import annotations

from tkinter import ttk

BG = "#0c111e"
PANEL = "#131b2b"
CARD = "#151c2c"
CARD_BORDER = "#303f56"
BORDER = "#283247"
FIELD = "#0d1524"
BUTTON = "#1b2435"
BUTTON_HOVER = "#263249"
BUTTON_BORDER = "#303b50"
TEXT = "#eef3ff"
SOFT = "#cbd7ec"
MUTED = "#8794ad"
GREEN = "#47d29b"
RED = "#ff6f7e"
ORANGE = "#f9b65d"
BLUE = "#9fafff"
ACCENT = "#5e78ee"
ACCENT_HOVER = "#728afa"

# tinted tiles behind the action symbols (same values as NeoPhoto's action buttons)
TILE_RED = "#42202f"
TILE_ORANGE = "#47341e"
TILE_BLUE = "#29345b"
TILE_GREEN = "#163c34"

FONT = ("Segoe UI", 10)
FONT_BOLD = ("Segoe UI", 10, "bold")
FONT_SMALL = ("Segoe UI", 8)


def apply_theme(root) -> ttk.Style:
    """Switch the whole window to the dark NeoPhoto look."""
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except Exception:
        pass
    root.configure(background=BG)
    root.option_add("*Font", FONT)
    style.configure(".", background=BG, foreground=TEXT, fieldbackground=FIELD, bordercolor=BUTTON_BORDER,
                    lightcolor=BG, darkcolor=BG, troughcolor=FIELD, focuscolor=BLUE, font=FONT)
    style.configure("TFrame", background=BG)
    style.configure("TLabel", background=BG, foreground=TEXT)
    style.configure("TButton", background=BUTTON, foreground=SOFT, bordercolor=BUTTON_BORDER, padding=(12, 6),
                    relief="flat", font=FONT_BOLD)
    style.map("TButton", background=[("disabled", PANEL), ("active", BUTTON_HOVER)],
              foreground=[("disabled", "#5b6880")])
    style.configure("TCheckbutton", background=BG, foreground=SOFT, indicatorbackground=FIELD,
                    indicatorforeground=GREEN)
    style.map("TCheckbutton", background=[("active", BG)], indicatorbackground=[("selected", ACCENT)])
    style.configure("Dialog.TCheckbutton", background=PANEL, foreground=SOFT, indicatorbackground=FIELD)
    style.map("Dialog.TCheckbutton", background=[("active", PANEL)], indicatorbackground=[("selected", ACCENT)])
    style.configure("TNotebook", background=PANEL, bordercolor=BORDER, tabmargins=(0, 0, 0, 0))
    style.configure("TNotebook.Tab", background=BUTTON, foreground=SOFT, padding=(16, 6), bordercolor=BORDER)
    style.map("TNotebook.Tab", background=[("selected", ACCENT), ("active", BUTTON_HOVER)],
              foreground=[("selected", "white")])
    style.configure("TCombobox", fieldbackground=FIELD, background=BUTTON, foreground=TEXT, arrowcolor=SOFT,
                    bordercolor=BUTTON_BORDER, padding=5)
    style.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", TEXT)],
              selectbackground=[("readonly", FIELD)], selectforeground=[("readonly", TEXT)])
    root.option_add("*TCombobox*Listbox.background", FIELD)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
    style.configure("TEntry", fieldbackground=FIELD, foreground=TEXT, insertcolor=TEXT, bordercolor=BUTTON_BORDER,
                    padding=6)
    style.map("TEntry", bordercolor=[("focus", ACCENT)])
    style.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT, bordercolor=BORDER,
                    rowheight=26)
    style.map("Treeview", background=[("selected", "#27324a")], foreground=[("selected", TEXT)])
    style.configure("Treeview.Heading", background=BUTTON, foreground=SOFT, relief="flat", padding=5)
    style.map("Treeview.Heading", background=[("active", BUTTON_HOVER)])
    for name in ("TScrollbar", "Horizontal.TScrollbar", "Vertical.TScrollbar"):
        style.configure(name, background="#2b3952", troughcolor=PANEL, bordercolor=BG, arrowcolor=SOFT,
                        lightcolor="#2b3952", darkcolor="#2b3952")
        style.map(name, background=[("active", "#3a4a69"), ("pressed", "#3a4a69")])
    style.configure("Horizontal.TScale", background=BG, troughcolor=FIELD, bordercolor=BUTTON_BORDER)
    style.configure("TPanedwindow", background=BG)
    style.configure("Sash", background=BG)
    return style
