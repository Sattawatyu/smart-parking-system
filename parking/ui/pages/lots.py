import sqlite3

import customtkinter as ctk

from ...store import LotStore
from .. import theme as ui


class LotsPage:
    def __init__(self, parent, app):
        self.db, self.app = LotStore(), app
        self.selected_id = None
        self.types = self.db.vehicle_types()
        self.type_names = [t[1] for t in self.types]
        self.build(parent)
        self.refresh()

    def build(self, parent):
        ui.header(parent, "Parking lots", "Each lot takes one vehicle type up to its capacity · no fixed spaces")
        form, right = ui.split(parent)
        ui.section(form, "Lot details")
        self.e_name = ui.entry(form, "Lot name", "e.g. Lot C")
        self.c_type = ui.combo(form, "Vehicle type", self.type_names)
        self.e_cap = ui.entry(form, "Capacity (vehicles)", "e.g. 20")
        self.c_active = ui.combo(form, "Status", ["Open", "Closed"])
        ui.buttons(form, [("Add", lambda: self.do("add"), ui.GREEN), ("Save", lambda: self.do("edit"), ui.BLUE),
                          ("Delete", lambda: self.do("delete"), ui.RED)])
        ui.button(form, "Clear form", self.clear, ui.GRAY)
        self.msg = ui.status(form)

        self.search = ui.search(right, "Search lot or vehicle type...")
        chips = ctk.CTkFrame(right, fg_color="transparent")
        chips.pack(fill="x", padx=16, pady=(6, 0))
        self.c_all, self.c_free, self.c_used = (ui.chip(chips, "", c) for c in (ui.BLUE, ui.GREEN, ui.RED))
        self.tree = ui.table(right, ["ID", "Lot", "Type", "Capacity", "Parked", "Free", "Status"],
                             [45, 120, 140, 80, 70, 60, 80])
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        self.search.bind("<KeyRelease>", self.refresh)

    def form_values(self):
        name = " ".join(self.e_name.get().split())
        if not name:
            raise ValueError("Enter a lot name")
        try:
            capacity = int(self.e_cap.get().strip())
        except ValueError:
            raise ValueError("Capacity must be a whole number") from None
        if capacity < 0:
            raise ValueError("Capacity cannot be negative")
        type_id = self.types[self.type_names.index(self.c_type.get())][0]
        return name, type_id, capacity, 1 if self.c_active.get() == "Open" else 0

    def refresh(self, _=None):
        rows = self.db.select(self.search.get())
        ui.fill(self.tree, rows, lambda r: "gray" if r[6] == "Closed" else "red" if r[6] == "Full" else "green")
        active = [r for r in rows if r[6] != "Closed"]
        self.c_all.configure(text=f"Capacity {sum(r[3] for r in active)}")
        self.c_free.configure(text=f"Free {sum(max(r[5], 0) for r in active)}")
        self.c_used.configure(text=f"Parked {sum(r[4] for r in rows)}")

    def on_select(self, _):
        row = ui.selected_row(self.tree)
        if row:
            self.selected_id = row[0]
            ui.set_text(self.e_name, row[1])
            self.c_type.set(row[2])
            ui.set_text(self.e_cap, row[3])
            self.c_active.set("Closed" if row[6] == "Closed" else "Open")

    def clear(self):
        self.selected_id = None
        self.e_name.delete(0, "end")
        self.e_cap.delete(0, "end")
        self.tree.selection_remove(self.tree.selection())

    def do(self, action):
        sid = self.app.staff_id
        try:
            if action == "add":
                self.db.insert(*self.form_values(), staff_id=sid)
                ui.message(self.msg, "Lot added")
            elif not self.selected_id:
                raise ValueError("Select a lot in the table first")
            elif action == "edit":
                self.db.update(self.selected_id, *self.form_values(), staff_id=sid)
                ui.message(self.msg, "Changes saved")
            elif ui.confirm(f"Delete {self.e_name.get()}?"):
                self.db.delete(self.selected_id, sid)
                ui.message(self.msg, "Lot deleted")
                self.clear()
            self.refresh()
        except ValueError as err:
            ui.message(self.msg, str(err), ok=False)
        except sqlite3.IntegrityError as err:
            ui.message(self.msg, ui.nice_sqlite_error(err), ok=False)
