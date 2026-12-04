import importlib.util
import threading

import customtkinter as ctk

from ...assistant import Assistant
from .. import theme as ui

SUGGESTIONS = {
    "Cashier": ["How many spaces are free?", "Where is the car AB 1234?", "Fee for a car parked 5.5 hours?",
                "Any cars over the overstay limit?"],
    "Manager": ["How much did we make this week, by cashier?", "Which lot is fullest right now?",
                "Any voids or amount corrections today?", "Car vs motorcycle revenue, 30 days"],
}
SETUP = ("The assistant uses Claude by Anthropic.\n\n"
         "1.  pip install anthropic\n"
         "2.  Sign in once:  ant auth login\n"
         "     (or set the ANTHROPIC_API_KEY environment variable)\n"
         "3.  Restart the app.\n\n"
         "It only reads data - it cannot change tickets, payments or settings.")

LABELS = {"get_occupancy": "occupancy", "find_vehicle": "tickets", "quote_fee": "rates", "get_rates": "rates",
          "get_overstays": "overstays", "get_revenue": "revenue", "get_activity_log": "activity log"}


class AssistantPage:
    """Chat with Claude about the car park. Answers come from live data via read-only tools."""

    def __init__(self, parent, app):
        self.app, self.parent = app, parent
        if not hasattr(app, "assistant") or app.assistant.user != app.staff_name:
            app.assistant = Assistant(app.staff_name, app.role)   # one conversation per sign-in
        self.bot = app.assistant
        self.busy = False
        self.build(parent)

    def build(self, parent):
        head = ui.header(parent, "AI assistant", "Ask in plain words · answers are looked up live · read-only")
        ctk.CTkButton(head, text="New chat", width=100, height=32, fg_color=ui.GRAY, hover_color=ui.DARK,
                      font=(ui.FONT, 13, "bold"), command=self.new_chat).place(relx=1, rely=0.5, anchor="e")
        box = ui.card(parent, fill="both", expand=True, padx=28, pady=(8, 8))
        self.chat = ctk.CTkScrollableFrame(box, fg_color=ui.CARD)
        self.chat.pack(fill="both", expand=True, padx=8, pady=8)

        chips = ctk.CTkFrame(parent, fg_color="transparent")
        chips.pack(fill="x", padx=28)
        for q in SUGGESTIONS.get(self.app.role, SUGGESTIONS["Cashier"]):
            ctk.CTkButton(chips, text=q, height=30, corner_radius=15, fg_color=ui.SOFT[ui.BLUE], text_color=ui.BLUE,
                          hover_color="#E0E7FF", font=(ui.FONT, 13), command=lambda q=q: self.send(q)).pack(
                side="left", padx=(0, 8), pady=4)
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=28, pady=(6, 20))
        self.entry = ctk.CTkEntry(row, height=48, font=(ui.FONT, 15), corner_radius=24, border_color=ui.BLUE,
                                  border_width=2, placeholder_text="Ask about cars, fees, free spaces, revenue...")
        self.entry.pack(side="left", fill="x", expand=True)
        self.send_btn = ctk.CTkButton(row, text="Send  ➤", width=110, height=48, corner_radius=24, fg_color=ui.BLUE,
                                      hover_color=ui.DARK, font=(ui.FONT, 15, "bold"), command=self.send)
        self.send_btn.pack(side="left", padx=(10, 0))
        self.entry.bind("<Return>", lambda _: self.send())

        if importlib.util.find_spec("anthropic") is None:   # cheap check; the SDK is imported on first question
            self.bubble(SETUP, "bot", error=True)
            self.entry.configure(state="disabled")
            self.send_btn.configure(state="disabled")
            return
        self.replay()
        self.entry.focus()

    # ------------------------------------------------------------------ chat bubbles
    def bubble(self, text, who, error=False):
        mine = who == "me"
        wrap = ctk.CTkFrame(self.chat, fg_color="transparent")
        wrap.pack(fill="x", pady=5)
        color = ui.BLUE if mine else (ui.SOFT[ui.RED] if error else "#F1F5F9")
        lbl = ctk.CTkLabel(wrap, text=text, font=(ui.FONT, 14), justify="left", wraplength=640, corner_radius=14,
                           fg_color=color, text_color="white" if mine else (ui.RED if error else ui.DARK),
                           padx=14, pady=10, anchor="w")
        lbl.pack(side="right" if mine else "left", padx=8)
        self.chat.after(50, lambda: self.chat._parent_canvas.yview_moveto(1.0))
        return lbl

    def replay(self):
        """Show the earlier turns of this sign-in's conversation after switching pages."""
        shown = False
        for m in self.bot.messages:
            if m["role"] == "user" and isinstance(m["content"], str):
                self.bubble(m["content"], "me")
                shown = True
            elif m["role"] == "assistant":
                text = "".join(getattr(b, "text", "") for b in m["content"] if getattr(b, "type", "") == "text").strip()
                if text:
                    self.bubble(text, "bot")
        if not shown:
            self.bubble(f"Hi {self.app.staff_name}! Ask me about free spaces, a plate, fees"
                        + (", revenue or the activity log." if self.app.role == "Manager" else " or overstays."), "bot")

    # ------------------------------------------------------------------ sending
    def send(self, text=None):
        q = (text or self.entry.get()).strip()
        if not q or self.busy:
            return
        self.entry.delete(0, "end")
        self.bubble(q, "me")
        self.thinking = self.bubble("…", "bot")
        self.busy = True
        self.send_btn.configure(state="disabled", text="…")
        threading.Thread(target=self.work, args=(q,), daemon=True).start()

    def work(self, q):
        def on_tool(name):
            self.later(lambda: self.thinking.configure(text=f"Checking {LABELS.get(name, name)}…"))
        try:
            answer, error = self.bot.ask(q, on_tool), False
        except Exception as err:
            answer, error = self.explain(err), True
        self.later(lambda: self.done(answer, error))

    def later(self, fn):
        try:
            self.parent.after(0, fn)
        except Exception:
            pass   # page was closed while waiting

    def done(self, answer, error):
        if not self.thinking.winfo_exists():
            return
        self.thinking.master.destroy()
        self.bubble(answer, "bot", error=error)
        self.busy = False
        self.send_btn.configure(state="normal", text="Send  ➤")
        self.entry.focus()

    @staticmethod
    def explain(err):
        import anthropic
        if isinstance(err, anthropic.AuthenticationError) or "credential" in str(err).lower() \
                or "api_key" in str(err).lower():
            return "Not signed in to Claude.\n\n" + SETUP
        if isinstance(err, anthropic.RateLimitError):
            return "Too many requests right now - wait a moment and try again."
        if isinstance(err, anthropic.APIConnectionError):
            return "No connection to the AI service. Check the internet connection."
        if isinstance(err, anthropic.APIStatusError):
            return f"The AI service returned an error ({err.status_code}). Try again shortly."
        return f"Something went wrong: {err}"

    def new_chat(self):
        if self.busy:
            return
        self.bot.reset()
        for w in self.chat.winfo_children():
            w.destroy()
        self.replay()
