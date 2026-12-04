"""Colours, fonts and the small widget helpers every page uses (no SQL here)."""
import sys
import time
import tkinter as tk
from tkinter import messagebox, ttk

import customtkinter as ctk

from ..i18n import set_lang, t

BG = "#F1F5F9"
CARD = "#FFFFFF"
LINE = "#E2E8F0"
SIDE = "#0B1220"
SIDE_2 = "#172033"
DARK = "#0F172A"
TEXT = "#334155"
GRAY = "#64748B"
MUTED = "#94A3B8"
BLUE = "#4F46E5"
GREEN = "#16A34A"
RED = "#DC2626"
ORANGE = "#EA580C"
SOFT = {BLUE: "#EEF2FF", GREEN: "#DCFCE7", RED: "#FEE2E2", ORANGE: "#FFEDD5", GRAY: "#F1F5F9"}
FONT = "Segoe UI" if sys.platform == "win32" else "Helvetica"
FONT_TH = "Leelawadee UI" if sys.platform == "win32" else "Tlwg Typist"


def use_language(code):
    """Switch the interface language and pick a font that has Thai glyphs when needed."""
    global FONT
    set_lang(code)
    FONT = FONT_TH if code == "th" else ("Segoe UI" if sys.platform == "win32" else "Helvetica")


def money(value, currency="THB"):
    return f"{value:,.0f} {currency}"


def header(parent, text, sub=""):
    box = ctk.CTkFrame(parent, fg_color="transparent")
    box.pack(fill="x", padx=28, pady=(22, 6))
    ctk.CTkLabel(box, text=text, font=(FONT, 26, "bold"), text_color=DARK).pack(anchor="w")
    if sub:
        ctk.CTkLabel(box, text=sub, font=(FONT, 14), text_color=GRAY).pack(anchor="w")
    return box


def card(parent, **pack):
    f = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=14, border_width=1, border_color=LINE)
    f.pack(**pack)
    return f


def split(parent, form_width=320):
    """Fixed-width form card on the left, flexible table card on the right."""
    body = ctk.CTkFrame(parent, fg_color="transparent")
    body.pack(fill="both", expand=True, padx=20, pady=(8, 20))
    form = card(body, side="left", fill="y", padx=8)
    form.configure(width=form_width)
    form.pack_propagate(False)
    right = card(body, side="left", fill="both", expand=True, padx=8)
    return form, right


def section(parent, text):
    lbl = ctk.CTkLabel(parent, text=text, font=(FONT, 16, "bold"), text_color=DARK)
    lbl.pack(anchor="w", padx=18, pady=(16, 2))
    return lbl


def label(parent, text):
    ctk.CTkLabel(parent, text=text, font=(FONT, 13), text_color=GRAY).pack(anchor="w", padx=18, pady=(8, 2))


def entry(parent, text, placeholder="", show=None):
    label(parent, text)
    e = ctk.CTkEntry(parent, height=38, font=(FONT, 15), placeholder_text=placeholder, corner_radius=8,
                     border_color=LINE, fg_color="#F8FAFC", text_color=DARK, show=show)
    e.pack(fill="x", padx=18)
    return e


class Dropdown(ctk.CTkFrame):
    """Floating-menu select box. Use .get() / .set() / .configure(values=, command=)."""

    def __init__(self, parent, values, command=None, height=38, font_size=15):
        super().__init__(parent, fg_color="#F8FAFC", border_color=LINE, border_width=1, corner_radius=8, height=height)
        self.values, self.command, self.value, self.popup, self.closed_at = list(values), command, "", None, 0
        self.btn = ctk.CTkButton(self, text="", anchor="w", height=height - 4, fg_color="transparent",
                                 hover_color=SOFT[BLUE], text_color=DARK, font=(FONT, font_size), corner_radius=7,
                                 command=self.toggle)
        self.btn.pack(fill="both", expand=True, padx=2, pady=2)
        arrow = ctk.CTkLabel(self, text="▾", font=(FONT, 16, "bold"), text_color=BLUE, fg_color="transparent", width=20)
        arrow.place(relx=1, x=-12, rely=0.5, anchor="e")
        arrow.bind("<Button-1>", lambda _: self.toggle())
        if self.values:
            self.set(self.values[0])

    def get(self):
        return self.value

    def set(self, value):
        self.value = value
        self.btn.configure(text="  " + str(value))

    def configure(self, values=None, command=None, **kwargs):
        if values is not None:
            self.values = list(values)
        if command is not None:
            self.command = command
        if kwargs:
            super().configure(**kwargs)

    def toggle(self):
        if self.popup or time.time() - self.closed_at < 0.25:
            return self.close()
        root = self.winfo_toplevel()
        scale = self._get_widget_scaling()
        self.popup = pop = ctk.CTkToplevel(root, fg_color="#000001")
        pop.overrideredirect(True)
        if sys.platform == "win32":
            pop.attributes("-transparentcolor", "#000001")
        pop.attributes("-topmost", True)
        rows = min(len(self.values), 7)
        w, h = self.winfo_width() / scale, rows * 40 + 14
        pop.geometry(f"{int(w)}x{h}+{self.winfo_rootx()}+{self.winfo_rooty() + self.winfo_height() + 4}")
        box_cls = ctk.CTkScrollableFrame if len(self.values) > 7 else ctk.CTkFrame
        box = box_cls(pop, fg_color=CARD, border_color=LINE, border_width=1, corner_radius=10)
        box.pack(fill="both", expand=True)
        for v in self.values:
            chosen = v == self.value
            ctk.CTkButton(box, text=("✓  " if chosen else "    ") + str(v), anchor="w", height=36, corner_radius=7,
                          font=(FONT, 14, "bold" if chosen else "normal"), text_color=BLUE if chosen else TEXT,
                          fg_color=SOFT[BLUE] if chosen else "transparent", hover_color="#F1F5F9",
                          command=lambda v=v: self.choose(v)).pack(fill="x", padx=6, pady=(4, 0))
        pop.bind("<FocusOut>", lambda _: self.after(120, self.close))
        pop.bind("<Escape>", lambda _: self.close())
        pop.after(50, pop.focus_force)

    def choose(self, value):
        self.set(value)
        self.close()
        if self.command:
            self.command(value)

    def close(self):
        if self.popup:
            self.popup.destroy()
            self.popup = None
            self.closed_at = time.time()


def combo(parent, text, values, command=None):
    label(parent, text)
    c = Dropdown(parent, values, command)
    c.pack(fill="x", padx=18)
    return c


def segmented(parent, values, command=None, height=38):
    s = ctk.CTkSegmentedButton(parent, values=values, height=height, font=(FONT, 14), selected_color=BLUE,
                               selected_hover_color=DARK, unselected_color=MUTED, unselected_hover_color=GRAY,
                               text_color="white", command=command)
    if values:
        s.set(values[0])
    return s


def button(parent, text, command, color=BLUE, width=140, height=40, **pack):
    b = ctk.CTkButton(parent, text=text, command=command, fg_color=color, hover_color=DARK, height=height, width=width,
                      font=(FONT, 15, "bold"), corner_radius=8)
    b.pack(**(pack or dict(fill="x", padx=18, pady=4)))
    return b


def buttons(parent, items):
    """A row of equal-width buttons: items = [(text, command, colour), ...]"""
    row = ctk.CTkFrame(parent, fg_color="transparent")
    row.pack(fill="x", padx=14, pady=(14, 4))
    return [button(row, text, command, color, width=20, side="left", fill="x", expand=True, padx=4)
            for text, command, color in items]


def status(parent, wrap=260):
    lbl = ctk.CTkLabel(parent, text="", font=(FONT, 14), corner_radius=8, wraplength=wrap, justify="left")
    lbl.pack(fill="x", padx=18, pady=10)
    return lbl


def message(lbl, text, ok=True):
    color = GREEN if ok else RED
    lbl.configure(text=("✓  " if ok else "✕  ") + text, text_color=color, fg_color=SOFT[color])


def search(parent, placeholder):
    e = ctk.CTkEntry(parent, height=40, font=(FONT, 15), placeholder_text="⌕  " + placeholder, corner_radius=20,
                     border_color=LINE, fg_color="#F8FAFC", text_color=DARK)
    e.pack(fill="x", padx=16, pady=(16, 4))
    return e


def table(parent, columns, widths, height=None):
    style = ttk.Style()
    style.theme_use("clam")
    style.configure("Treeview", rowheight=34, font=(FONT, 12), background=CARD, fieldbackground=CARD,
                    foreground=TEXT, borderwidth=0)
    style.configure("Treeview.Heading", font=(FONT, 12, "bold"), background="#F8FAFC", foreground=GRAY,
                    relief="flat", padding=8)
    style.map("Treeview", background=[("selected", BLUE)], foreground=[("selected", "white")])
    style.map("Treeview.Heading", background=[("active", LINE)])
    style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])

    frame = tk.Frame(parent, bg=CARD)
    frame.pack(fill="both", expand=True, padx=16, pady=(6, 16))
    tree = ttk.Treeview(frame, columns=columns, show="headings", selectmode="browse", height=height or 10)
    for col, w in zip(columns, widths, strict=False):
        tree.heading(col, text=t(col))
        tree.column(col, width=w, minwidth=40, anchor="center")
    bar = ctk.CTkScrollbar(frame, command=tree.yview)
    tree.configure(yscrollcommand=bar.set)
    tree.pack(side="left", fill="both", expand=True)
    bar.pack(side="right", fill="y")
    tree.tag_configure("odd", background="#F8FAFC")
    tree.tag_configure("green", foreground=GREEN)
    tree.tag_configure("red", foreground=RED)
    tree.tag_configure("orange", foreground=ORANGE)
    tree.tag_configure("gray", foreground=MUTED)
    return tree


def fill(tree, rows, color=None):
    """Replace all rows. ``color(row)`` may return 'green' / 'red' / 'orange' / 'gray'."""
    tree.delete(*tree.get_children())
    for i, row in enumerate(rows):
        tag = color(row) if color else None
        tree.insert("", "end", values=row, tags=(["odd"] if i % 2 else []) + ([tag] if tag else []))


def selected_row(tree):
    sel = tree.selection()
    return tree.item(sel[0], "values") if sel else None


def chip(parent, text, color):
    c = ctk.CTkLabel(parent, text=text, font=(FONT, 13, "bold"), text_color=color, fg_color=SOFT[color],
                     corner_radius=12, height=28, padx=10)
    c.pack(side="left", padx=(0, 6))
    return c


def set_text(e, value):
    e.delete(0, "end")
    e.insert(0, "" if value is None else str(value))


def confirm(text, title="Please confirm"):
    return messagebox.askyesno(t(title), t(text))


def info(text, title="Done"):
    messagebox.showinfo(t(title), t(text))


def nice_sqlite_error(err):
    """Turn trigger / constraint messages into sentences for the status label."""
    s = str(err)
    table = {
        "LOT_FULL": "That lot is full right now.",
        "LOT_CLOSED": "That lot is closed.",
        "LOT_TYPE": "That lot does not take this vehicle type.",
        "CAPACITY_BELOW_PARKED": "Capacity cannot go below the number of cars parked there now.",
        "LOT_HAS_CARS": "The vehicle type cannot change while cars are parked in the lot.",
        "FOREIGN KEY": "It is still used by other records (history is kept). Deactivate it instead.",
        "UNIQUE": "That name or value already exists.",
    }
    for key, text in table.items():
        if key in s.upper():
            return text
    return s
