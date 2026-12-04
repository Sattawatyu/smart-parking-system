"""Main window: sign-in screen, then a sidebar that switches between pages."""
from datetime import datetime

import customtkinter as ctk

from .. import __version__, i18n
from ..db import Database, backup_db
from ..store import StaffStore
from . import theme as ui
from .dialogs import PasswordDialog
from .pages.activity import ActivityPage
from .pages.assistant import AssistantPage
from .pages.checkin import CheckinPage
from .pages.checkout import CheckoutPage
from .pages.dashboard import DashboardPage
from .pages.lots import LotsPage
from .pages.rates import RatesPage
from .pages.reports import ReportsPage
from .pages.settings import SettingsPage
from .pages.staff import StaffPage

ctk.set_appearance_mode("light")

MENU = [  # (name, icon, page class, managers only)
    ("Overview", "◎", DashboardPage, False),
    ("Check-in", "⇥", CheckinPage, False),
    ("Check-out", "⇤", CheckoutPage, False),
    ("AI assistant", "✦", AssistantPage, False),
    ("Parking lots", "▦", LotsPage, True),
    ("Rates", "฿", RatesPage, True),
    ("Staff", "☺", StaffPage, True),
    ("Reports", "▤", ReportsPage, True),
    ("Activity log", "☰", ActivityPage, True),
    ("Settings", "⚙", SettingsPage, True),
]
MAX_ATTEMPTS = 5
LOCK_SECONDS = 30


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.staff = StaffStore()
        self.site = Database().setting("site_name")
        self.current = None
        self.title(i18n.t(f"{self.site} · Parking Management"))
        self.geometry("1360x800")
        self.minsize(1180, 700)
        self.configure(fg_color=ui.BG)
        self.staff_id = self.staff_name = self.role = None
        self.failed, self.locked_until = 0, 0.0
        self.staff.set_all_offline()   # clear 'Online' left over from a crash
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.show_login()

    # ------------------------------------------------------------------ session
    def on_close(self):
        if self.staff_id is not None:
            self.staff.set_status(self.staff_id, "Offline")
        self.destroy()

    def try_login(self, _=None):
        now = datetime.now().timestamp()
        if now < self.locked_until:
            return self.login_msg.configure(text=f"Too many attempts - wait {int(self.locked_until - now)} s")
        row = self.staff.authenticate(self.e_user.get(), self.e_pass.get())
        if not row:
            self.failed += 1
            self.e_pass.delete(0, "end")
            if self.failed >= MAX_ATTEMPTS:
                self.failed, self.locked_until = 0, now + LOCK_SECONDS
                return self.login_msg.configure(text=f"Too many attempts - locked for {LOCK_SECONDS} s")
            return self.login_msg.configure(text="Wrong username or password")
        self.failed = 0
        self.staff_id, self.staff_name, self.role, must_change = row
        self.staff.set_status(self.staff_id, "Online")
        self.show_main()
        if must_change:
            self.after(300, lambda: PasswordDialog(self, self.staff_id, forced=True))

    def logout(self):
        if self.staff_id is not None:
            self.staff.set_status(self.staff_id, "Offline")
        self.staff_id = None
        self.__dict__.pop("assistant", None)   # forget the previous user's chat
        self.show_login()

    def open_page(self, name):
        for n, _icon, page_class, _ in MENU:
            if n == name and n in self.buttons:
                return self._open(n, page_class)

    def _open(self, name, page_class):
        self.current = name
        for n, b in self.buttons.items():
            active = n == name
            b.configure(fg_color=ui.BLUE if active else "transparent", text_color="white" if active else "#CBD5E1")
        self.content.destroy()
        self.content = ctk.CTkFrame(self, fg_color=ui.BG, corner_radius=0)
        self.content.pack(side="left", fill="both", expand=True)
        page_class(self.content, self)

    # ------------------------------------------------------------------ language
    def lang_button(self, parent, dark=False, **pack):
        """Button that switches English <-> Thai and redraws the current screen."""
        other = "en" if i18n.lang() == "th" else "th"
        label = i18n.Raw("🌐  " + i18n.LANGS[other])
        b = ctk.CTkButton(parent, text=label, command=lambda: self.switch_language(other), height=32,
                          corner_radius=16, font=(ui.FONT, 13, "bold"), width=130,
                          fg_color=ui.SIDE_2 if dark else ui.SOFT[ui.BLUE], hover_color=ui.BLUE if dark else "#E0E7FF",
                          text_color="white" if dark else ui.BLUE)
        b.pack(**pack)
        return b

    def switch_language(self, code):
        Database().save_settings({"language": code}, self.staff_id, log=False)
        ui.use_language(code)
        self.title(i18n.t(f"{self.site} · Parking Management"))
        if self.staff_id is None:
            return self.show_login()
        page = self.current
        self.show_main()
        if page:
            self.open_page(page)

    # ------------------------------------------------------------------ screens
    def clear(self):
        for w in self.winfo_children():
            w.destroy()

    def show_login(self):
        self.clear()
        for i in range(1, 13):
            self.unbind(f"<F{i}>")
        box = ctk.CTkFrame(self, fg_color=ui.CARD, corner_radius=22, border_width=1, border_color=ui.LINE)
        box.place(relx=0.5, rely=0.5, anchor="center")

        brand = ctk.CTkFrame(box, fg_color=ui.SIDE, corner_radius=18, width=360, height=440)
        brand.pack(side="left", padx=8, pady=8)
        brand.pack_propagate(False)
        ctk.CTkLabel(brand, text="P", font=(ui.FONT, 40, "bold"), text_color="white", fg_color=ui.BLUE,
                     corner_radius=16, width=76, height=76).pack(anchor="w", padx=36, pady=(56, 22))
        ctk.CTkLabel(brand, text=self.site, font=(ui.FONT, 30, "bold"), text_color="white", justify="left",
                     wraplength=300).pack(anchor="w", padx=36)
        ctk.CTkLabel(brand, text="Entry & exit · live occupancy\nfees · receipts · reports",
                     font=(ui.FONT, 15), text_color=ui.MUTED, justify="left").pack(anchor="w", padx=36, pady=12)
        ctk.CTkLabel(brand, text=f"v{__version__}", font=(ui.FONT, 12), text_color="#475569").pack(
            side="bottom", anchor="w", padx=36, pady=20)

        form = ctk.CTkFrame(box, fg_color="transparent", width=340)
        form.pack(side="left", fill="y", padx=44, pady=8)
        self.lang_button(form, anchor="e", pady=(22, 0))
        ctk.CTkLabel(form, text="Sign in", font=(ui.FONT, 28, "bold"), text_color=ui.DARK).pack(anchor="w", pady=(16, 0))
        ctk.CTkLabel(form, text="Start your shift", font=(ui.FONT, 14), text_color=ui.GRAY).pack(anchor="w", pady=(0, 18))
        kw = dict(width=300, height=46, font=(ui.FONT, 16), corner_radius=10, border_color=ui.LINE, fg_color="#F8FAFC",
                  text_color=ui.DARK)
        self.e_user = ctk.CTkEntry(form, placeholder_text="Username", **kw)
        self.e_user.pack(pady=(0, 10))
        self.e_pass = ctk.CTkEntry(form, placeholder_text="Password", show="•", **kw)
        self.e_pass.pack()
        ctk.CTkButton(form, text="Sign in  →", command=self.try_login, width=300, height=46, fg_color=ui.BLUE,
                      hover_color=ui.DARK, corner_radius=10, font=(ui.FONT, 16, "bold")).pack(pady=(16, 0))
        self.login_msg = ctk.CTkLabel(form, text="", font=(ui.FONT, 13), text_color=ui.RED)
        self.login_msg.pack(pady=(10, 0))
        self.e_user.bind("<Return>", lambda _: self.e_pass.focus())
        self.e_pass.bind("<Return>", self.try_login)
        self.after(100, self.e_user.focus)

    def show_main(self):
        self.clear()
        side = ctk.CTkFrame(self, fg_color=ui.SIDE, corner_radius=0, width=250)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        logo = ctk.CTkFrame(side, fg_color="transparent")
        logo.pack(fill="x", padx=20, pady=(24, 22))
        ctk.CTkLabel(logo, text="P", font=(ui.FONT, 22, "bold"), text_color="white", fg_color=ui.BLUE,
                     corner_radius=10, width=40, height=40).pack(side="left")
        ctk.CTkLabel(logo, text="  " + self.site, font=(ui.FONT, 18, "bold"), text_color="white").pack(side="left")

        self.buttons = {}
        for name, icon, page_class, manager_only in MENU:
            if manager_only and self.role != "Manager":
                continue
            key = len(self.buttons) + 1
            b = ctk.CTkButton(side, text=f"  {icon}   {name}", anchor="w", height=42, corner_radius=10,
                              font=(ui.FONT, 15), fg_color="transparent", hover_color=ui.SIDE_2,
                              command=lambda n=name, p=page_class: self._open(n, p))
            b.pack(fill="x", padx=14, pady=2)
            self.bind(f"<F{key}>", lambda _, n=name, p=page_class: self._open(n, p))
            self.buttons[name] = b

        lang_row = ctk.CTkFrame(side, fg_color="transparent")
        self.lang_button(lang_row, dark=True, side="left")
        ctk.CTkButton(side, text="Sign out", command=self.logout, fg_color=ui.SIDE_2, hover_color=ui.RED, height=40,
                      corner_radius=10, font=(ui.FONT, 14, "bold")).pack(side="bottom", fill="x", padx=14, pady=(6, 20))
        lang_row.pack(side="bottom", fill="x", padx=14, pady=(6, 0))
        user = ctk.CTkFrame(side, fg_color=ui.SIDE_2, corner_radius=12)
        user.pack(side="bottom", fill="x", padx=14, pady=6)
        ctk.CTkLabel(user, text=self.staff_name, font=(ui.FONT, 15, "bold"), text_color="white").pack(
            anchor="w", padx=14, pady=(10, 0))
        ctk.CTkLabel(user, text=self.role, font=(ui.FONT, 12), text_color=ui.MUTED).pack(anchor="w", padx=14)
        ctk.CTkButton(user, text="Change password", height=26, fg_color="transparent", hover_color=ui.SIDE,
                      text_color="#A5B4FC", font=(ui.FONT, 12, "underline"), anchor="w",
                      command=lambda: PasswordDialog(self, self.staff_id)).pack(anchor="w", padx=6, pady=(0, 8))
        self.clock = ctk.CTkLabel(side, text="", font=(ui.FONT, 13), text_color=ui.MUTED)
        self.clock.pack(side="bottom", anchor="w", padx=24)
        ctk.CTkLabel(side, text="F1-F10 switch pages", font=(ui.FONT, 11), text_color="#475569").pack(
            side="bottom", anchor="w", padx=24)
        self.tick()

        self.content = ctk.CTkFrame(self, fg_color=ui.BG, corner_radius=0)
        self.content.pack(side="left", fill="both", expand=True)
        self._open(MENU[0][0], MENU[0][2])

    def tick(self):
        if self.staff_id is None or not self.clock.winfo_exists():
            return
        self.clock.configure(text=datetime.now().strftime("%a %d %b %Y   %H:%M:%S"))
        self.after(1000, self.tick)


def main():
    Database().init_db()
    i18n.install()
    ui.use_language(Database().setting("language"))
    backup_db()
    App().mainloop()
