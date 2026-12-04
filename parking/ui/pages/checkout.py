import sqlite3

import customtkinter as ctk

from ... import printing
from ...store import PaymentStore
from .. import theme as ui
from ..dialogs import PromptPayDialog


class CheckoutPage:
    def __init__(self, parent, app):
        self.db, self.app = PaymentStore(), app
        self.rows = {}
        self.ticket = self.row = self.payment = None
        self.hours = self.minutes = self.fee = 0
        self.cur = self.db.setting("currency")
        self.build(parent)
        self.refresh()

    # ------------------------------------------------------------------ layout
    def build(self, parent):
        ui.header(parent, "Check-out", "Scan the ticket QR (or type its number) and press Enter · or click a car in the list")
        body = ctk.CTkFrame(parent, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=20, pady=(8, 20))
        bill = ctk.CTkScrollableFrame(body, fg_color=ui.CARD, corner_radius=14, border_width=1, border_color=ui.LINE,
                                      width=330)
        bill.pack(side="right", fill="y", padx=8)
        lists = ctk.CTkFrame(body, fg_color="transparent")
        lists.pack(side="left", fill="both", expand=True)

        top = ui.card(lists, fill="both", expand=True, padx=8, pady=(0, 8))
        head = ctk.CTkFrame(top, fg_color="transparent")
        head.pack(fill="x")
        ui.section(head, "Parked now").pack_configure(side="left")
        self.scan = ctk.CTkEntry(head, width=300, height=38, font=(ui.FONT, 15, "bold"), corner_radius=19,
                                 placeholder_text="▣  Scan / type ticket or plate", border_color=ui.BLUE,
                                 border_width=2, fg_color="#F8FAFC")
        self.scan.pack(side="right", padx=16, pady=(14, 0))
        self.parked = ui.table(top, ["Ticket", "Plate", "Lot", "Type", "Time in"], [100, 100, 70, 110, 150])

        bottom = ui.card(lists, fill="both", expand=True, padx=8)
        head = ctk.CTkFrame(bottom, fg_color="transparent")
        head.pack(fill="x")
        ui.section(head, "Payment history").pack_configure(side="left")
        self.search = ctk.CTkEntry(head, width=260, height=36, font=(ui.FONT, 14), placeholder_text="⌕  Plate or ticket...",
                                   corner_radius=18, border_color=ui.LINE, fg_color="#F8FAFC")
        self.search.pack(side="right", padx=16, pady=(14, 0))
        self.history = ui.table(bottom, ["#", "Ticket", "Plate", "Paid at", "Hrs", "Amount", "Method", "Cashier"],
                                [50, 95, 110, 100, 45, 75, 70, 110])

        ui.section(bill, "Bill")
        self.plate_lbl = ctk.CTkLabel(bill, text="", font=(ui.FONT, 24, "bold"), text_color=ui.GRAY)
        self.plate_lbl.pack(anchor="w", padx=18, pady=(4, 6))
        self.detail = ctk.CTkLabel(bill, text="", font=(ui.FONT, 14), text_color=ui.TEXT, justify="left")
        self.detail.pack(anchor="w", padx=18)
        self.lost = ctk.CTkCheckBox(bill, text=f"Lost ticket (+{self.db.setting('lost_ticket_fine', float):,.0f} {self.cur})",
                                    font=(ui.FONT, 14), fg_color=ui.RED, command=self.update_total)
        self.lost.pack(anchor="w", padx=18, pady=(10, 0))
        fee_box = ctk.CTkFrame(bill, fg_color=ui.SOFT[ui.GREEN], corner_radius=12)
        fee_box.pack(fill="x", padx=18, pady=12)
        ctk.CTkLabel(fee_box, text="Amount due", font=(ui.FONT, 13), text_color=ui.GRAY).pack(pady=(10, 0))
        self.fee_lbl = ctk.CTkLabel(fee_box, text="0", font=(ui.FONT, 38, "bold"), text_color=ui.GREEN)
        self.fee_lbl.pack(pady=(0, 10))
        ui.label(bill, "Payment method")
        self.method = ui.segmented(bill, list(PaymentStore.METHODS), lambda _: self.update_total())
        self.method.pack(fill="x", padx=18)
        cash_row = ctk.CTkFrame(bill, fg_color="transparent")
        cash_row.pack(fill="x", padx=18, pady=(10, 6))
        self.e_cash = ctk.CTkEntry(cash_row, width=150, height=38, font=(ui.FONT, 15), placeholder_text="Cash received",
                                   border_color=ui.LINE, fg_color="#F8FAFC")
        self.e_cash.pack(side="left")
        self.change_lbl = ctk.CTkLabel(cash_row, text="", font=(ui.FONT, 15, "bold"), text_color=ui.BLUE)
        self.change_lbl.pack(side="right")
        ui.button(bill, "Take payment + receipt", self.pay, ui.GREEN, height=46)

        ui.section(bill, "Selected payment")
        ui.button(bill, "Reprint receipt", self.reprint, ui.GRAY)
        if self.app.role == "Manager":
            self.e_amount = ui.entry(bill, "Correct amount")
            ui.buttons(bill, [("Fix amount", self.edit_amount, ui.BLUE), ("Void payment", self.void_payment, ui.RED)])
        self.msg = ui.status(bill)

        self.parked.bind("<<TreeviewSelect>>", self.on_parked)
        self.history.bind("<<TreeviewSelect>>", self.on_history)
        self.e_cash.bind("<KeyRelease>", self.show_change)
        self.e_cash.bind("<Return>", lambda _: self.pay())
        self.search.bind("<KeyRelease>", lambda _: self.refresh_history())
        self.scan.bind("<Return>", self.on_scan)
        self.scan.focus()

    # ------------------------------------------------------------------ data
    def refresh(self):
        rows = self.db.parked()
        self.rows = {r[0]: r for r in rows}
        ui.fill(self.parked, [r[:4] + (r[4][:16],) for r in rows])
        self.refresh_history()
        self.ticket = None
        self.plate_lbl.configure(text=f"{len(rows)} car(s) parked", text_color=ui.GRAY)
        self.detail.configure(text="Scan a ticket or pick a car to see the fee")
        self.lost.deselect()
        self.fee_lbl.configure(text=f"0 {self.cur}")
        self.e_cash.delete(0, "end")
        self.change_lbl.configure(text="")

    def refresh_history(self):
        ui.fill(self.history, [r[:3] + (r[3][5:16], r[4], f"{r[5]:,.0f}") + r[6:] for r in self.db.select(self.search.get())])

    def on_scan(self, _=None):
        code = " ".join(self.scan.get().split()).upper()
        self.scan.delete(0, "end")
        match = self.rows.get(code) or next((r for r in self.rows.values() if r[1] == code), None)
        if not match:
            return ui.message(self.msg, f"No parked car with ticket/plate '{code}'", ok=False)
        for iid in self.parked.get_children():
            if self.parked.item(iid, "values")[0] == match[0]:
                self.parked.selection_set(iid)
                self.parked.see(iid)
                break

    def total(self):
        fine = self.db.setting("lost_ticket_fine", float) if self.lost.get() else 0.0
        return self.fee, fine, self.fee + fine

    def update_total(self):
        if not self.ticket:
            return
        fee, fine, total = self.total()
        self.fee_lbl.configure(text=f"{total:,.0f} {self.cur}", text_color=ui.RED if fine else ui.GREEN)
        state = "normal" if self.method.get() == "Cash" else "disabled"
        if self.e_cash.cget("state") != state:
            self.e_cash.delete(0, "end")
            self.e_cash.configure(state=state)
        self.show_change()

    def cash(self):
        text = self.e_cash.get().replace(",", "").strip()
        return float(text) if text else None

    def show_change(self, _=None):
        try:
            c = self.cash()
            if c is None or not self.ticket or self.method.get() != "Cash":
                return self.change_lbl.configure(text="")
            total = self.total()[2]
            ok = c >= total
            self.change_lbl.configure(text=f"Change {c - total:,.0f}" if ok else "Not enough",
                                      text_color=ui.BLUE if ok else ui.RED)
        except ValueError:
            self.change_lbl.configure(text="Numbers only", text_color=ui.RED)

    def on_parked(self, _):
        row = ui.selected_row(self.parked)
        if not row:
            return
        row = self.rows[row[0]]
        self.hours, self.minutes, self.fee = self.db.calc_fee(row[5], row[4])
        self.ticket, self.row = row[0], row
        self.plate_lbl.configure(text=row[1], text_color=ui.DARK)
        self.detail.configure(text=f"Ticket {row[0]}  ·  {row[2]}\n{row[3]}\nIn  {row[4]}\n"
                                   f"Parked {self.minutes // 60} h {self.minutes % 60} min  (charged {self.hours} h)")
        self.update_total()

    # ------------------------------------------------------------------ actions
    def pay(self):
        if not self.ticket:
            return ui.message(self.msg, "Pick a car first", ok=False)
        try:
            given = self.cash() if self.method.get() == "Cash" else None
        except ValueError:
            return ui.message(self.msg, "Cash received must be a number", ok=False)
        hours, _, fee = self.db.calc_fee(self.row[5], self.row[4])   # time may have passed since the car was picked
        if fee != self.fee:
            self.on_parked(None)
            return ui.message(self.msg, f"Fee changed to {fee:,.0f} (another hour started). Check and confirm again.",
                              ok=False)
        _, fine, total = self.total()
        if given is not None and given < total:
            return ui.message(self.msg, "Cash received is less than the amount due", ok=False)
        method = self.method.get()
        if method == "QR":
            target = self.db.setting("promptpay_id")
            if target:
                return PromptPayDialog(self.app, target, total, lambda: self.finish(method, fine, given))
        self.finish(method, fine, given)

    def finish(self, method, fine, given):
        try:
            payment_id = self.db.charge(self.ticket, self.app.staff_id, self.hours, self.fee, fine, method)
        except (ValueError, sqlite3.IntegrityError) as err:
            self.refresh()
            return ui.message(self.msg, ui.nice_sqlite_error(err), ok=False)
        printing.receipt(self.db.receipt_data(payment_id), given)
        plate, total = self.row[1], self.fee + fine
        self.refresh()
        ui.message(self.msg, f"Received {total:,.0f} {self.cur} ({method}) from {plate}")
        self.scan.focus()

    def on_history(self, _):
        row = ui.selected_row(self.history)
        if row:
            self.payment = row
            if self.app.role == "Manager":
                ui.set_text(self.e_amount, row[5].replace(",", ""))

    def reprint(self):
        if not self.payment:
            return ui.message(self.msg, "Select a payment in the history first", ok=False)
        printing.receipt(self.db.receipt_data(int(self.payment[0])))

    def edit_amount(self):
        try:
            if not self.payment:
                raise ValueError("Select a payment in the history first")
            try:
                amount = float(self.e_amount.get().replace(",", ""))
            except ValueError:
                raise ValueError("Amount must be a number") from None
            self.db.update_amount(int(self.payment[0]), amount, self.app.staff_id)
            ui.message(self.msg, "Amount corrected (logged)")
            self.refresh()
        except ValueError as err:
            ui.message(self.msg, str(err), ok=False)

    def void_payment(self):
        if not self.payment:
            return ui.message(self.msg, "Select a payment in the history first", ok=False)
        if not ui.confirm(f"Void the payment for ticket {self.payment[1]}? The car goes back to 'parked'."):
            return
        try:
            self.db.void(int(self.payment[0]), self.payment[1], self.app.staff_id)
            self.payment = None
            self.refresh()
            ui.message(self.msg, "Payment voided - the car is parked again")
        except sqlite3.IntegrityError as err:
            ui.message(self.msg, "Cannot void: the lot is full now" if "LOT_FULL" in str(err)
                       else "Cannot void: this plate already has a newer parked ticket", ok=False)
