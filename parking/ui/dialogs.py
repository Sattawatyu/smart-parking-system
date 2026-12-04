"""Pop-up windows: lot detail, change password, PromptPay QR."""
import customtkinter as ctk

from .. import promptpay
from ..store import LotStore, StaffStore
from . import theme as ui


def _window(app, title, w, h):
    win = ctk.CTkToplevel(app)
    win.title(title)
    win.geometry(f"{w}x{h}+{app.winfo_rootx() + 360}+{app.winfo_rooty() + 80}")
    win.resizable(False, False)
    win.configure(fg_color=ui.CARD)
    win.transient(app)
    win.after(100, win.grab_set)
    return win


class LotDetailWindow:
    """Click a lot on the dashboard: see every car parked in it, open/close the lot."""

    def __init__(self, app, lot_id, on_change):
        self.db, self.app, self.on_change = LotStore(), app, on_change
        row = self.db.get(lot_id)
        if row is None:
            return
        self.lot_id, self.name, self.type_name, self.capacity, self.active, self.used = row
        self.cars = self.db.cars(lot_id)
        self.build()

    def build(self):
        cur = self.db.setting("currency")
        self.win = win = _window(self.app, self.name, 600, 600)
        free = max(self.capacity - self.used, 0)
        state, color = (("Closed", ui.GRAY) if not self.active else ("Full", ui.RED) if free == 0
                        else (f"{free} free", ui.GREEN))
        head = ctk.CTkFrame(win, fg_color=ui.SOFT[color], corner_radius=14)
        head.pack(fill="x", padx=18, pady=(18, 8))
        ctk.CTkLabel(head, text=self.name, font=(ui.FONT, 32, "bold"), text_color=color).pack(pady=(10, 0))
        ctk.CTkLabel(head, text=f"{self.type_name}  ·  {self.used} / {self.capacity} parked  ·  {state}",
                     font=(ui.FONT, 15, "bold"), text_color=color).pack(pady=(0, 10))

        bar = ctk.CTkFrame(win, fg_color="transparent")
        bar.pack(side="bottom", fill="x", padx=14, pady=14)
        if self.cars:
            ui.button(bar, "Go to check-out", self.go_checkout, ui.GREEN, width=20, side="left", fill="x", expand=True, padx=4)
        if self.app.role == "Manager":
            ui.button(bar, "Close this lot" if self.active else "Open this lot", self.toggle,
                      ui.RED if self.active else ui.GREEN, width=20, side="left", fill="x", expand=True, padx=4)
        ui.button(bar, "Close", win.destroy, ui.GRAY, width=20, side="left", fill="x", expand=True, padx=4)

        ctk.CTkLabel(win, text="Cars parked here", font=(ui.FONT, 14, "bold"), text_color=ui.DARK).pack(
            anchor="w", padx=22, pady=(6, 0))
        box = ctk.CTkFrame(win, fg_color="transparent")
        box.pack(fill="both", expand=True, padx=4)
        tree = ui.table(box, ["Ticket", "Plate", "Time in", "Fee so far"], [100, 110, 150, 110])
        ui.fill(tree, [(t, p, ti[:16], ui.money(self.db.calc_fee(ty, ti)[2], cur)) for t, p, ti, ty in self.cars])

    def toggle(self):
        # closing a lot only stops new check-ins; parked cars can still leave normally
        self.db.set_active(self.lot_id, 0 if self.active else 1, self.app.staff_id)
        self.on_change()
        self.win.destroy()

    def go_checkout(self):
        self.win.destroy()
        self.app.open_page("Check-out")


class PasswordDialog:
    """Change your own password. ``forced`` = first login with a default/reset password."""

    def __init__(self, app, staff_id, forced=False, on_done=None):
        self.app, self.staff_id, self.forced, self.on_done = app, staff_id, forced, on_done
        self.win = win = _window(app, "Change password", 420, 420)
        if forced:
            win.protocol("WM_DELETE_WINDOW", lambda: None)   # must set a new password first
        ctk.CTkLabel(win, text="Set a new password" if forced else "Change password", font=(ui.FONT, 22, "bold"),
                     text_color=ui.DARK).pack(anchor="w", padx=18, pady=(22, 0))
        ctk.CTkLabel(win, text="Your account still uses a temporary password." if forced else "At least 6 characters.",
                     font=(ui.FONT, 13), text_color=ui.GRAY).pack(anchor="w", padx=18)
        self.e1 = ui.entry(win, "New password", show="•")
        self.e2 = ui.entry(win, "Repeat new password", show="•")
        ui.button(win, "Save password", self.save, ui.BLUE).pack_configure(pady=(18, 4))
        self.msg = ui.status(win, wrap=360)
        self.e2.bind("<Return>", lambda _: self.save())
        win.after(150, self.e1.focus)

    def save(self):
        p1, p2 = self.e1.get(), self.e2.get()
        try:
            if p1 != p2:
                raise ValueError("The two passwords do not match")
            if p1.lower() in {"admin", "cashier", "password", "123456"}:
                raise ValueError("Please choose a less obvious password")
            StaffStore().set_password(self.staff_id, p1, must_change=False, staff_id=self.staff_id)
        except ValueError as err:
            return ui.message(self.msg, str(err), ok=False)
        self.win.destroy()
        if self.on_done:
            self.on_done()


class PromptPayDialog:
    """Shows a PromptPay QR for the exact amount; the cashier confirms once the transfer arrives."""

    def __init__(self, app, target, amount, on_paid):
        self.on_paid = on_paid
        self.win = win = _window(app, "PromptPay", 380, 520)
        ctk.CTkLabel(win, text="Scan to pay", font=(ui.FONT, 22, "bold"), text_color=ui.DARK).pack(pady=(20, 0))
        ctk.CTkLabel(win, text=f"{amount:,.2f} THB", font=(ui.FONT, 30, "bold"), text_color=ui.GREEN).pack()
        try:
            import qrcode
            from PIL import Image  # noqa: F401  (customtkinter images need Pillow)
            img = qrcode.make(promptpay.payload(target, amount), box_size=8, border=2).get_image()
            ctk.CTkLabel(win, text="", image=ctk.CTkImage(img, size=(260, 260))).pack(pady=10)
        except Exception as err:   # missing package or bad PromptPay ID: still allow confirming manually
            ctk.CTkLabel(win, text=f"QR unavailable:\n{err}", font=(ui.FONT, 13), text_color=ui.RED,
                         wraplength=320).pack(pady=40)
        ctk.CTkLabel(win, text=f"PromptPay  {target}", font=(ui.FONT, 13), text_color=ui.GRAY).pack()
        ui.buttons(win, [("Payment received", self.paid, ui.GREEN), ("Cancel", win.destroy, ui.GRAY)])

    def paid(self):
        self.win.destroy()
        self.on_paid()
