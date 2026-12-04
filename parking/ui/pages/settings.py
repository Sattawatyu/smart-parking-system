import os
import sqlite3
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from ... import assistant, db, promptpay, secrets_store
from ...db import Database, backup_db, restore_db
from .. import theme as ui

FIELDS = [  # key, label, kind
    ("site_name", "Site name (printed on tickets)", str),
    ("site_address", "Address", str),
    ("tax_id", "Tax ID (optional)", str),
    ("receipt_footer", "Receipt footer", str),
    ("currency", "Currency label", str),
    ("promptpay_id", "PromptPay ID for QR payments (mobile / tax ID)", str),
    ("lost_ticket_fine", "Lost-ticket fee", float),
    ("round_up_minutes", "Round up to the next hour after (minutes)", int),
    ("overstay_hours", "Overstay warning after (hours)", float),
    ("backup_keep_days", "Daily backups to keep", int),
]


class SettingsPage:
    def __init__(self, parent, app):
        self.db, self.app = Database(), app
        self.entries = {}
        self.build(parent)

    def build(self, parent):
        ui.header(parent, "Settings", "Site details, pricing rules, payments and backups")
        body = ctk.CTkFrame(parent, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=20, pady=(8, 20))
        form = ctk.CTkScrollableFrame(body, fg_color=ui.CARD, corner_radius=14, border_width=1, border_color=ui.LINE)
        form.pack(side="left", fill="both", expand=True, padx=8)
        values = self.db.settings()
        ui.section(form, "Site & pricing")
        for key, text, _ in FIELDS:
            e = ui.entry(form, text)
            ui.set_text(e, values[key])
            self.entries[key] = e
        ui.section(form, "AI assistant")
        ui.label(form, "Provider (auto = Gemini if a Gemini key is set, then Claude, then OpenAI-compatible)")
        self.provider = ui.Dropdown(form, list(assistant.PROVIDERS), lambda _: self.show_key_state())
        self.provider.set(values["ai_provider"] if values["ai_provider"] in assistant.PROVIDERS else "auto")
        self.provider.pack(fill="x", padx=18)
        for key, text in (("ai_model", "Model (blank = default: Gemini " + assistant.DEFAULT_MODELS["gemini"] + ")"),
                          ("ai_base_url", "OpenAI-compatible URL (Groq: https://api.groq.com/openai/v1 · "
                                          "Ollama: http://localhost:11434/v1)")):
            e = ui.entry(form, text)
            ui.set_text(e, values[key])
            self.entries[key] = e
        self.key_label = ctk.CTkLabel(form, text="", font=(ui.FONT, 14), text_color=ui.TEXT, anchor="w")
        self.key_label.pack(fill="x", padx=18, pady=(10, 2))
        self.e_key = ctk.CTkEntry(form, height=38, font=(ui.FONT, 14), show="•", border_color=ui.LINE, fg_color="#F8FAFC",
                                  placeholder_text="Paste a new key (leave blank to keep the saved one)")
        self.e_key.pack(fill="x", padx=18)
        ui.buttons(form, [("Test connection", self.test_ai, ui.BLUE), ("Remove saved key", self.remove_key, ui.GRAY)])
        self.ai_msg = ui.status(form, wrap=520)
        ctk.CTkLabel(form, text="Free keys: Gemini → aistudio.google.com/apikey · Groq → console.groq.com/keys\n"
                                "Keys are encrypted for this Windows user and kept outside the database and its backups.",
                     font=(ui.FONT, 12), text_color=ui.GRAY, wraplength=520, justify="left").pack(anchor="w", padx=18,
                                                                                                  pady=(2, 0))
        self.show_key_state()
        ui.button(form, "Save settings", self.save, ui.GREEN).pack_configure(pady=(18, 4))
        self.msg = ui.status(form, wrap=520)

        side = ui.card(body, side="left", fill="y", padx=8)
        side.configure(width=330)
        side.pack_propagate(False)
        ui.section(side, "Database")
        ctk.CTkLabel(side, text=f"File:\n{db.DB_PATH}", font=(ui.FONT, 12), text_color=ui.GRAY, wraplength=290,
                     justify="left").pack(anchor="w", padx=18, pady=(4, 8))
        ui.button(side, "Back up now", self.backup, ui.BLUE)
        ui.button(side, "Restore from backup…", self.restore, ui.ORANGE)
        ui.button(side, "Open data folder", self.open_folder, ui.GRAY)
        ctk.CTkLabel(side, text="A daily backup is also made automatically every time the app starts.",
                     font=(ui.FONT, 12), text_color=ui.GRAY, wraplength=290, justify="left").pack(anchor="w", padx=18,
                                                                                                  pady=(8, 0))
        self.side_msg = ui.status(side, wrap=280)

    def save(self):
        values = {}
        try:
            for key, text, kind in FIELDS:
                raw = self.entries[key].get().strip()
                if kind is not str:
                    try:
                        num = kind(raw)
                    except ValueError:
                        raise ValueError(f"'{text}' must be a number") from None
                    if num < 0:
                        raise ValueError(f"'{text}' cannot be negative")
                    raw = str(num)
                values[key] = raw
            if not values["site_name"]:
                raise ValueError("Site name cannot be empty")
            if int(values["round_up_minutes"]) > 59:
                raise ValueError("Round-up minutes must be between 0 and 59")
            if values["promptpay_id"]:
                promptpay.payload(values["promptpay_id"], 1)   # validates the format
            values["ai_provider"] = self.provider.get()
            for key in ("ai_model", "ai_base_url"):
                values[key] = self.entries[key].get().strip()
            if values["ai_base_url"] and not values["ai_base_url"].startswith(("http://", "https://")):
                raise ValueError("The AI URL must start with http:// or https://")
            if int(values["backup_keep_days"]) < 1:
                raise ValueError("Keep at least 1 daily backup")
        except ValueError as err:
            return ui.message(self.msg, str(err), ok=False)
        self.db.save_settings(values, self.app.staff_id)
        if self.e_key.get().strip():
            self.store_key(self.e_key.get().strip())
        self.app.assistant_stale = True   # the AI page rebuilds its client with the new settings
        ui.message(self.msg, "Settings saved - pages pick them up the next time they open")

    # ------------------------------------------------------------------ AI key
    def key_provider(self):
        """Which provider a typed key belongs to ('auto' means Gemini, the free default)."""
        p = self.provider.get()
        return "gemini" if p == "auto" else p

    def show_key_state(self):
        p = self.key_provider()
        saved = secrets_store.load_key(p)
        name = {"gemini": "Gemini", "openai": "OpenAI-compatible", "claude": "Claude"}[p]
        self.key_label.configure(text=f"API key · {name}: " + (f"saved ({secrets_store.mask(saved)})" if saved
                                                                  else "not saved"))

    def store_key(self, key):
        p = self.key_provider()
        secrets_store.save_key(p, key)
        conn = self.db.connect()
        with conn:
            Database.log(conn, self.app.staff_id, "ai.key_saved", p)   # the key itself is never logged
        conn.close()
        self.e_key.delete(0, "end")
        self.show_key_state()
        self.app.assistant_stale = True

    def remove_key(self):
        p = self.key_provider()
        if not secrets_store.load_key(p):
            return ui.message(self.ai_msg, "No saved key for this provider", ok=False)
        secrets_store.delete_key(p)
        conn = self.db.connect()
        with conn:
            Database.log(conn, self.app.staff_id, "ai.key_removed", p)
        conn.close()
        self.show_key_state()
        self.app.assistant_stale = True
        ui.message(self.ai_msg, "Saved key removed")

    def test_ai(self):
        provider, key = self.provider.get(), self.e_key.get().strip() or None
        model, url = self.entries["ai_model"].get().strip() or None, self.entries["ai_base_url"].get().strip() or None
        ui.message(self.ai_msg, "Testing…")

        def work():
            ok, text = assistant.test_connection(provider, model, url, key)
            try:
                self.ai_msg.after(0, lambda: ui.message(self.ai_msg, ("Connected · " + text) if ok else text, ok=ok))
            except Exception:
                pass   # page closed while testing
        threading.Thread(target=work, daemon=True).start()

    def backup(self):
        path = backup_db(label=f"manual_{datetime.now():%Y%m%d_%H%M%S}")
        ui.message(self.side_msg, f"Saved {Path(path).name}")

    def restore(self):
        folder = Path(db.DB_PATH).parent / "backups"
        path = filedialog.askopenfilename(initialdir=folder, filetypes=[("SQLite database", "*.db")])
        if not path:
            return
        try:
            conn = sqlite3.connect(path)
            ok = conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE name = 'tickets'").fetchone()[0]
            conn.close()
            if not ok:
                raise ValueError
        except (sqlite3.DatabaseError, ValueError):
            return ui.message(self.side_msg, "That file is not a parking database", ok=False)
        if ui.confirm("Replace ALL current data with this backup?\nA safety copy of today's data is made first."):
            restore_db(path)
            Database().init_db()
            ui.info("Backup restored. Please sign in again.")
            self.app.logout()

    def open_folder(self):
        folder = str(Path(db.DB_PATH).parent)
        if sys.platform == "win32":
            os.startfile(folder)
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", folder])
