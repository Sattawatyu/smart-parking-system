import sqlite3

import customtkinter as ctk

from ... import printing
from ...store import LotFullError, TicketStore, normalize_plate
from .. import theme as ui


class CheckinPage:
    def __init__(self, parent, app):
        self.db, self.app = TicketStore(), app
        self.selected_id = None
        self.types = self.db.vehicle_types()
        self.names = [t[1] for t in self.types]
        self.build(parent)
        self.refresh()

    def build(self, parent):
        ui.header(parent, "Check-in", "Type the plate and press Enter · the system picks the lot with the most free space")
        form, right = ui.split(parent)

        ui.section(form, "New entry")
        ui.label(form, "License plate")
        self.e_plate = ctk.CTkEntry(form, height=56, font=(ui.FONT, 24, "bold"), justify="center",
                                    placeholder_text="AB 1234", border_color=ui.BLUE, border_width=2, corner_radius=10)
        self.e_plate.pack(fill="x", padx=18)
        ui.label(form, "Vehicle type")
        self.c_type = ui.segmented(form, self.names, self.update_preview, height=40)
        self.c_type.pack(fill="x", padx=18)

        slot = ctk.CTkFrame(form, fg_color=ui.SOFT[ui.BLUE], corner_radius=12)
        slot.pack(fill="x", padx=18, pady=(14, 4))
        ctk.CTkLabel(slot, text="Park in", font=(ui.FONT, 13), text_color=ui.GRAY).pack(pady=(8, 0))
        self.preview = ctk.CTkLabel(slot, text="-", font=(ui.FONT, 34, "bold"), text_color=ui.BLUE)
        self.preview.pack()
        self.preview_free = ctk.CTkLabel(slot, text="", font=(ui.FONT, 13), text_color=ui.GRAY)
        self.preview_free.pack(pady=(0, 8))
        ui.button(form, "Check in + print ticket", self.check_in, ui.GREEN, height=46)
        self.reprint = ctk.CTkCheckBox(form, text="Open the ticket for printing", font=(ui.FONT, 13), fg_color=ui.BLUE)
        self.reprint.select()
        self.reprint.pack(anchor="w", padx=20, pady=(4, 0))

        ui.section(form, "Selected ticket")
        ui.buttons(form, [("Fix plate", self.edit_plate, ui.BLUE), ("Void", self.void, ui.RED)])
        self.msg = ui.status(form)

        bar = ctk.CTkFrame(right, fg_color="transparent")
        bar.pack(fill="x", padx=2, pady=(2, 0))
        self.search = ui.search(bar, "Search plate or ticket no. (partial is fine)")
        self.search.pack_configure(side="left", expand=True, padx=(16, 8))
        self.only_parked = ctk.CTkCheckBox(bar, text="Parked only", font=(ui.FONT, 14), fg_color=ui.BLUE,
                                           command=self.refresh)
        self.only_parked.select()
        self.only_parked.pack(side="left", padx=(0, 16), pady=(16, 4))
        self.found = ctk.CTkLabel(right, text="", font=(ui.FONT, 15, "bold"), corner_radius=8, padx=12)
        self.found.pack(anchor="w", padx=16, pady=(6, 0))
        self.tree = ui.table(right, ["Ticket", "Plate", "Lot", "Type", "Time in", "Status"], [100, 100, 80, 110, 140, 80])

        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        self.search.bind("<KeyRelease>", self.refresh)
        self.e_plate.bind("<Return>", lambda _: self.check_in())
        self.e_plate.focus()

    def type_id(self):
        return self.types[self.names.index(self.c_type.get())][0]

    def update_preview(self, _=None):
        if not self.types:
            return
        lot = self.db.find_free_lot(self.type_id())
        self.preview.configure(text=lot[1] if lot else "FULL", text_color=ui.BLUE if lot else ui.RED)
        self.preview_free.configure(text=f"{lot[2]} of {lot[3]} spaces free · park anywhere in the lot" if lot
                                    else "Every lot for this vehicle type is full")

    def refresh(self, _=None):
        rows = self.db.select(self.search.get(), bool(self.only_parked.get()))
        ui.fill(self.tree, [r[:4] + (r[4][:16],) + r[5:] for r in rows],
                lambda r: "green" if r[5] == "Parked" else "gray")
        parked = [r for r in rows if r[5] == "Parked"]
        if self.search.get().strip() and len(parked) == 1:
            r = parked[0]
            self.found.configure(text=f"{r[1]}  is in {r[2]}  since {r[4][:16]}", text_color=ui.GREEN,
                                 fg_color=ui.SOFT[ui.GREEN])
        else:
            self.found.configure(text=f"{len(rows)} result(s)", text_color=ui.GRAY, fg_color="transparent")
        self.update_preview()

    def check_in(self):
        plate = normalize_plate(self.e_plate.get())
        try:
            if not plate:
                raise ValueError("Enter a license plate")
            ticket_id, lot_name, time_in = self.db.insert(plate, self.type_id(), self.app.staff_id)
            ui.message(self.msg, f"Ticket {ticket_id} · {plate} → {lot_name}")
            if self.reprint.get():
                printing.entry_ticket(ticket_id, plate, self.c_type.get(), lot_name, time_in)
            self.e_plate.delete(0, "end")
            self.refresh()
        except LotFullError as err:
            ui.message(self.msg, str(err), ok=False)
        except ValueError as err:
            ui.message(self.msg, str(err), ok=False)
        except sqlite3.IntegrityError as err:
            if "LOT_" in str(err):   # another counter filled the lot a moment ago
                ui.message(self.msg, "That lot just filled up - press Check in again", ok=False)
                self.refresh()
            else:
                ui.message(self.msg, f"{plate} is already parked", ok=False)

    def on_select(self, _):
        row = ui.selected_row(self.tree)
        if row:
            self.selected_id = row[0]
            ui.set_text(self.e_plate, row[1])

    def edit_plate(self):
        try:
            if not self.selected_id:
                raise ValueError("Select a ticket in the table first")
            plate = normalize_plate(self.e_plate.get())
            if not plate:
                raise ValueError("Enter the corrected plate")
            self.db.update_plate(self.selected_id, plate, self.app.staff_id)
            ui.message(self.msg, "Plate updated")
            self.refresh()
        except ValueError as err:
            ui.message(self.msg, str(err), ok=False)
        except sqlite3.IntegrityError:
            ui.message(self.msg, "That plate is already parked", ok=False)

    def void(self):
        try:
            if not self.selected_id:
                raise ValueError("Select a ticket in the table first")
            if ui.confirm(f"Void ticket {self.selected_id}? This is recorded in the activity log."):
                self.db.void(self.selected_id, self.app.staff_id)
                self.selected_id = None
                self.e_plate.delete(0, "end")
                ui.message(self.msg, "Ticket voided")
                self.refresh()
        except ValueError as err:
            ui.message(self.msg, str(err), ok=False)
        except sqlite3.IntegrityError:
            ui.message(self.msg, "Paid tickets cannot be voided", ok=False)
