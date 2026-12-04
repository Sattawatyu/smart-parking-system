import customtkinter as ctk

from ...store import DashboardStore
from .. import theme as ui
from ..dialogs import LotDetailWindow

MAX_CELLS = 60      # very large lots draw at most this many cells (the numbers stay exact)
REFRESH_MS = 2000


class DashboardPage:
    def __init__(self, parent, app):
        self.db, self.app, self.parent = DashboardStore(), app, parent
        self.boxes, self.lots = {}, {}
        self.build(parent)
        self.refresh()

    def build(self, parent):
        ui.header(parent, "Overview", "Live occupancy, refreshed every 2 seconds · click a lot to see the cars inside")
        self.cards = ctk.CTkFrame(parent, fg_color="transparent")
        self.cards.pack(fill="x", padx=20, pady=(8, 0))
        self.alert_box = ctk.CTkFrame(parent, fg_color="transparent", height=1)
        self.alert_box.pack(fill="x", padx=28)
        self.alert = ctk.CTkLabel(self.alert_box, text="", font=(ui.FONT, 14, "bold"), corner_radius=10, anchor="w",
                                  text_color=ui.ORANGE, fg_color=ui.SOFT[ui.ORANGE], height=36)
        self.grid = ctk.CTkScrollableFrame(parent, fg_color=ui.CARD, corner_radius=14, border_width=1,
                                           border_color=ui.LINE)
        self.grid.pack(fill="both", expand=True, padx=28, pady=(16, 20))
        legend = ctk.CTkFrame(self.grid, fg_color="transparent")
        legend.pack(fill="x", padx=6, pady=(6, 0))
        ctk.CTkLabel(legend, text="Parking lots", font=(ui.FONT, 16, "bold"), text_color=ui.DARK).pack(
            side="left", padx=(0, 12))
        for text, color in (("Free", ui.GREEN), ("Occupied", ui.RED), ("Closed", ui.GRAY)):
            ui.chip(legend, text, color)

    def stat_card(self, key, title, color):
        c = ctk.CTkFrame(self.cards, fg_color=ui.CARD, corner_radius=14, border_width=1, border_color=ui.LINE)
        c.pack(side="left", fill="both", expand=True, padx=8)
        ctk.CTkLabel(c, text=title, font=(ui.FONT, 14), text_color=ui.GRAY).pack(anchor="w", padx=18, pady=(14, 0))
        big = ctk.CTkLabel(c, text="", font=(ui.FONT, 32, "bold"), text_color=color)
        big.pack(anchor="w", padx=18)
        bar = ctk.CTkProgressBar(c, height=8, progress_color=color, fg_color=ui.SOFT[color])
        bar.pack(fill="x", padx=18, pady=(2, 6))
        small = ctk.CTkLabel(c, text="", font=(ui.FONT, 13), text_color=ui.GRAY)
        small.pack(anchor="w", padx=18, pady=(0, 12))
        self.boxes[key] = (big, bar, small)

    def lot_card(self, lot_id):
        card = ctk.CTkFrame(self.grid, fg_color="#F8FAFC", corner_radius=12, border_width=1, border_color=ui.LINE)
        card.pack(fill="x", padx=6, pady=8)
        head = ctk.CTkFrame(card, fg_color="transparent")
        head.pack(fill="x", padx=14, pady=(10, 0))
        title = ctk.CTkLabel(head, text="", font=(ui.FONT, 18, "bold"), text_color=ui.DARK)
        title.pack(side="left")
        ctk.CTkButton(head, text="View cars", width=100, height=30, font=(ui.FONT, 13, "bold"), fg_color=ui.BLUE,
                      command=lambda: LotDetailWindow(self.app, lot_id, lambda: self.refresh(False))).pack(
            side="right", padx=(10, 0))
        count = ctk.CTkLabel(head, text="", font=(ui.FONT, 16, "bold"))
        count.pack(side="right")
        bar = ctk.CTkProgressBar(card, height=10)
        bar.pack(fill="x", padx=14, pady=(6, 4))
        cells = ctk.CTkFrame(card, fg_color="transparent")
        cells.pack(fill="x", padx=10, pady=(0, 10))
        self.lots[lot_id] = {"title": title, "count": count, "bar": bar, "cells": cells, "n": -1, "dots": []}

    def refresh(self, loop=True):
        try:
            if not self.parent.winfo_exists():
                return
        except Exception:
            return
        cur = self.db.setting("currency")
        for name, cap, used in self.db.lot_summary():
            if name not in self.boxes:
                self.stat_card(name, f"Free · {name}", ui.GREEN)
            big, bar, small = self.boxes[name]
            free = max(cap - used, 0)
            big.configure(text=str(free), text_color=ui.GREEN if free else ui.RED)
            bar.set(used / cap if cap else 0)
            small.configure(text=f"{used} / {cap} occupied  ({used * 100 // max(cap, 1)}%)")

        cars_in, income = self.db.today_stats()
        if "today" not in self.boxes:
            self.stat_card("today", "Entries today", ui.BLUE)
            self.stat_card("income", "Revenue today", ui.ORANGE)
        self.boxes["today"][0].configure(text=f"{cars_in}")
        self.boxes["income"][0].configure(text=ui.money(income, cur))
        for key, note in (("today", "vehicles checked in"), ("income", "all payment methods")):
            self.boxes[key][1].set(1)
            self.boxes[key][2].configure(text=note)

        over = self.db.overstays()
        if over:
            hours = self.db.setting("overstay_hours", float)
            plates = ", ".join(f"{p} ({lot})" for _, p, lot, _ in over[:6]) + (" …" if len(over) > 6 else "")
            self.alert.configure(text=f"   ⚠  {len(over)} car(s) parked over {hours:g} h:  {plates}")
            self.alert.pack(fill="x", pady=(14, 0))
        else:
            self.alert.pack_forget()

        for lot_id, name, type_name, cap, active, used in self.db.lot_map():
            if lot_id not in self.lots:
                self.lot_card(lot_id)
            box = self.lots[lot_id]
            color = ui.GRAY if not active else (ui.RED if used >= cap else ui.GREEN)
            box["title"].configure(text=f"{name}  ·  {type_name}" + ("  (closed)" if not active else ""))
            box["count"].configure(text=f"{max(cap - used, 0)} free  ·  {used} / {cap}", text_color=color)
            box["bar"].configure(progress_color=ui.RED if used >= cap else ui.ORANGE if used >= cap * 0.8 else ui.GREEN,
                                 fg_color=ui.SOFT[ui.GREEN])
            box["bar"].set(min(used / cap, 1) if cap else 1)
            n = min(cap, MAX_CELLS)
            if box["n"] != n:
                for w in box["cells"].winfo_children():
                    w.destroy()
                box["dots"] = []
                for i in range(n):
                    dot = ctk.CTkFrame(box["cells"], width=30, height=40, corner_radius=6)
                    dot.grid(row=i // 20, column=i % 20, padx=3, pady=3)
                    box["dots"].append(dot)
                box["n"] = n
            filled = round(min(used, cap) * n / cap) if cap else 0
            for i, dot in enumerate(box["dots"]):
                dot.configure(fg_color=ui.SOFT[ui.GRAY] if not active else ui.RED if i < filled else ui.SOFT[ui.GREEN])
        if loop:
            self.parent.after(REFRESH_MS, self.refresh)
