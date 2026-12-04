import sqlite3

import customtkinter as ctk

from ...store import RateStore
from .. import theme as ui


class RatesPage:
    def __init__(self, parent, app):
        self.db, self.app = RateStore(), app
        self.selected_id = None
        self.types = []
        self.cur = self.db.setting("currency")
        self.build(parent)
        self.load_types()
        self.refresh()

    def build(self, parent):
        ui.header(parent, "Vehicle types & rates",
                  "Price per hour by band, e.g. hours 4-6 at 50/h · end hour 99 means 'and every hour after'")
        form, right = ui.split(parent)
        ui.section(form, "Rate band")
        self.c_type = ui.combo(form, "Vehicle type", [], command=lambda _: self.update_quote())
        self.e_start = ui.entry(form, "From hour", "e.g. 4")
        self.e_end = ui.entry(form, "To hour", "e.g. 6   (99 = no limit)")
        self.e_price = ui.entry(form, f"Price per hour ({self.cur})", "e.g. 50")
        ui.buttons(form, [("Add", lambda: self.do("add"), ui.GREEN), ("Save", lambda: self.do("edit"), ui.BLUE),
                          ("Delete", lambda: self.do("delete"), ui.RED)])
        ui.button(form, "Clear form", self.clear, ui.GRAY)
        self.msg = ui.status(form)

        bar = ctk.CTkFrame(right, fg_color=ui.SOFT[ui.BLUE], corner_radius=10)
        bar.pack(fill="x", padx=16, pady=(16, 0))
        ctk.CTkLabel(bar, text="Vehicle types", font=(ui.FONT, 14, "bold"), text_color=ui.BLUE).pack(
            side="left", padx=(14, 8), pady=10)
        self.e_newtype = ctk.CTkEntry(bar, height=36, font=(ui.FONT, 14), placeholder_text="New type, e.g. Van",
                                      border_color=ui.LINE, fg_color=ui.CARD)
        self.e_newtype.pack(side="left", fill="x", expand=True, pady=10)
        ui.button(bar, "Add type", self.add_type, ui.BLUE, width=110, side="left", padx=8)
        ui.button(bar, "Delete selected type", self.remove_type, ui.GRAY, width=170, side="left", padx=(0, 10))

        quote = ctk.CTkFrame(right, fg_color=ui.SOFT[ui.GREEN], corner_radius=10)
        quote.pack(fill="x", padx=16, pady=(10, 0))
        ctk.CTkLabel(quote, text="Fee check", font=(ui.FONT, 14, "bold"), text_color=ui.GREEN).pack(
            side="left", padx=(14, 8), pady=10)
        self.e_hours = ctk.CTkEntry(quote, width=80, height=34, font=(ui.FONT, 14), placeholder_text="hours",
                                    border_color=ui.LINE, fg_color=ui.CARD)
        self.e_hours.insert(0, "5")
        self.e_hours.pack(side="left")
        self.quote_lbl = ctk.CTkLabel(quote, text="", font=(ui.FONT, 14, "bold"), text_color=ui.DARK)
        self.quote_lbl.pack(side="left", padx=12)

        self.search = ui.search(right, "Filter by vehicle type...")
        self.tree = ui.table(right, ["ID", "Vehicle type", "From hour", "To hour", "Per hour"], [50, 200, 90, 90, 100])
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        self.search.bind("<KeyRelease>", self.refresh)
        self.e_hours.bind("<KeyRelease>", lambda _: self.update_quote())

    def load_types(self):
        self.types = self.db.vehicle_types()
        names = [t[1] for t in self.types]
        self.c_type.configure(values=names)
        self.c_type.set(names[0] if names else "")

    def type_id_of(self, name):
        return next(t[0] for t in self.types if t[1] == name)

    def update_quote(self):
        try:
            hours = float(self.e_hours.get())
            hrs, _, fee = self.db.quote(self.type_id_of(self.c_type.get()), int(hours * 60))
            self.quote_lbl.configure(text=f"{self.c_type.get()} parked {hours:g} h → charged {hrs} h = {fee:,.0f} {self.cur}")
        except (ValueError, StopIteration):
            self.quote_lbl.configure(text="enter hours")

    def form_values(self):
        try:
            values = (self.type_id_of(self.c_type.get()), int(self.e_start.get()), int(self.e_end.get()),
                      float(self.e_price.get()))
        except (ValueError, StopIteration):
            raise ValueError("Hours must be whole numbers and the price a number") from None
        _, start, end, price = values
        if start < 0 or end < start:
            raise ValueError("From hour must be 0 or more and not after To hour")
        if price < 0:
            raise ValueError("Price cannot be negative")
        return values

    def refresh(self, _=None):
        rows = self.db.select(self.search.get())
        ui.fill(self.tree, [(r[0], r[1], max(r[2], 1), "no limit" if r[3] >= 99 else r[3],
                             "Free" if r[4] == 0 else f"{r[4]:g}") for r in rows])
        self.update_quote()

    def on_select(self, _):
        row = ui.selected_row(self.tree)
        if row:
            self.selected_id = row[0]
            self.c_type.set(row[1])
            ui.set_text(self.e_start, row[2])
            ui.set_text(self.e_end, 99 if row[3] == "no limit" else row[3])
            ui.set_text(self.e_price, 0 if row[4] == "Free" else row[4])
            self.update_quote()

    def clear(self):
        self.selected_id = None
        for e in (self.e_start, self.e_end, self.e_price):
            e.delete(0, "end")
        self.tree.selection_remove(self.tree.selection())

    def do(self, action):
        sid = self.app.staff_id
        try:
            if action == "add":
                self.db.insert(*self.form_values(), staff_id=sid)
                ui.message(self.msg, "Rate band added")
            elif not self.selected_id:
                raise ValueError("Select a row in the table first")
            elif action == "edit":
                self.db.update(self.selected_id, *self.form_values(), staff_id=sid)
                ui.message(self.msg, "Changes saved")
            elif ui.confirm("Delete this rate band?"):
                self.db.delete(self.selected_id, sid)
                ui.message(self.msg, "Rate band deleted")
                self.clear()
            self.refresh()
        except ValueError as err:
            ui.message(self.msg, str(err), ok=False)

    def add_type(self):
        name = " ".join(self.e_newtype.get().split())
        try:
            if not name:
                raise ValueError("Enter a vehicle type name")
            self.db.insert_type(name, self.app.staff_id)
            ui.message(self.msg, f"Added type '{name}' - now add its rate bands and a lot")
            self.e_newtype.delete(0, "end")
            self.load_types()
        except ValueError as err:
            ui.message(self.msg, str(err), ok=False)
        except sqlite3.IntegrityError:
            ui.message(self.msg, "That vehicle type already exists", ok=False)

    def remove_type(self):
        name = self.c_type.get()
        if not name or not ui.confirm(f"Delete vehicle type '{name}'?"):
            return
        try:
            self.db.delete_type(self.type_id_of(name), self.app.staff_id)
            ui.message(self.msg, "Vehicle type deleted")
            self.load_types()
        except sqlite3.IntegrityError:
            ui.message(self.msg, "Cannot delete: lots, rates or tickets still use this type", ok=False)
