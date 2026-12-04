import csv
from datetime import datetime, timedelta
from tkinter import filedialog

import customtkinter as ctk

from ...store import ReportStore
from .. import theme as ui


class ReportsPage:
    RANGES = {"Today": 0, "Last 7 days": 6, "Last 30 days": 29, "All time": None}

    def __init__(self, parent, app):
        self.db, self.app = ReportStore(), app
        self.stats = {}
        self.cur = self.db.setting("currency")
        self.build(parent)
        self.refresh()

    def build(self, parent):
        ui.header(parent, "Revenue reports", "By day, vehicle type and cashier (shift close-out) · export to Excel")
        top = ctk.CTkFrame(parent, fg_color="transparent")
        top.pack(fill="x", padx=28, pady=(6, 0))
        self.pick = ui.Dropdown(top, list(self.RANGES), lambda _: self.refresh())
        self.pick.set("Last 7 days")
        self.pick.configure(width=200)
        self.pick.pack(side="left")
        self.pick.pack_propagate(False)
        ui.button(top, "Export CSV", self.export, ui.GREEN, width=160, side="right")

        cards = ctk.CTkFrame(parent, fg_color="transparent")
        cards.pack(fill="x", padx=20, pady=(14, 0))
        for key, title, color in (("cars", "Paid exits", ui.BLUE), ("income", "Revenue", ui.GREEN),
                                  ("avg", "Average per car", ui.ORANGE), ("fines", "Lost-ticket fees", ui.RED),
                                  ("hours", "Average stay", ui.GRAY)):
            c = ui.card(cards, side="left", fill="x", expand=True, padx=8)
            ctk.CTkLabel(c, text=title, font=(ui.FONT, 14), text_color=ui.GRAY).pack(anchor="w", padx=18, pady=(14, 0))
            self.stats[key] = ctk.CTkLabel(c, text="", font=(ui.FONT, 26, "bold"), text_color=color)
            self.stats[key].pack(anchor="w", padx=18, pady=(0, 14))

        body = ctk.CTkFrame(parent, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=20, pady=(14, 20))
        left = ui.card(body, side="left", fill="both", expand=True, padx=8)
        ui.section(left, "By day")
        self.by_day = ui.table(left, ["Date", "Cars", "Revenue", "Avg hours"], [110, 70, 100, 90])
        mid = ctk.CTkFrame(body, fg_color="transparent")
        mid.pack(side="left", fill="both", expand=True)
        t = ui.card(mid, fill="both", expand=True, padx=8, pady=(0, 8))
        ui.section(t, "By vehicle type")
        self.by_type = ui.table(t, ["Type", "Cars", "Revenue"], [140, 70, 100], height=4)
        s = ui.card(mid, fill="both", expand=True, padx=8)
        ui.section(s, "By cashier")
        self.by_staff = ui.table(s, ["Cashier", "Cars", "Cash", "QR", "Card", "Total"], [120, 50, 75, 75, 75, 85], height=4)

    def since(self):
        days = self.RANGES[self.pick.get()]
        return "0000" if days is None else (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")

    def refresh(self):
        since = self.since()
        days = self.db.by_day(since)
        cars = sum(r[1] for r in days)
        income = sum(r[2] for r in days)
        fines = sum(r[4] for r in days)
        hours = sum(r[3] * r[1] for r in days) / cars if cars else 0
        self.stats["cars"].configure(text=f"{cars}")
        self.stats["income"].configure(text=ui.money(income, self.cur))
        self.stats["avg"].configure(text=ui.money(income / cars if cars else 0, self.cur))
        self.stats["fines"].configure(text=ui.money(fines, self.cur))
        self.stats["hours"].configure(text=f"{hours:.1f} h")
        ui.fill(self.by_day, [(d, n, f"{s:,.0f}", f"{h:.1f}") for d, n, s, h, _ in days])
        ui.fill(self.by_type, [(t, n, f"{s:,.0f}") for t, n, s in self.db.by_type(since)])
        ui.fill(self.by_staff, [(name, n) + tuple(f"{v:,.0f}" for v in vals)
                                for name, n, *vals in self.db.by_staff(since)])

    def export(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV (Excel)", "*.csv")],
                                            initialfile=f"parking_revenue_{datetime.now():%Y%m%d}.csv")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:   # BOM so Excel detects UTF-8
            writer = csv.writer(f)
            writer.writerow(["Payment ID", "Ticket", "Plate", "Vehicle type", "Time in", "Paid at", "Charged hours",
                             "Parking fee", "Lost-ticket fee", "Total", "Method", "Cashier"])
            writer.writerows(self.db.payment_rows(self.since()))
        ui.info(f"Saved\n{path}")
