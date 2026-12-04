"""AI assistant: Claude answers questions about the car park by calling read-only tools.

The model never writes to the database - every tool below only SELECTs. Cashiers get the
operational tools; managers also get revenue and the activity log.

Credentials: run `ant auth login` once (or set ANTHROPIC_API_KEY). Nothing is stored in the app.
"""
import json
from datetime import datetime, timedelta

from .db import Database
from .store import AuditStore, DashboardStore, LotStore, RateStore, ReportStore, like

MODEL = "claude-opus-5-5"
MAX_STEPS = 8   # tool rounds per question

SYSTEM = """You are the assistant inside a parking-lot management app used at the front desk and by managers.
Answer questions about the car park using the tools; never guess numbers - look them up.
Be short and practical: staff read your reply between customers. Use plain sentences or a small list,
amounts with the currency given by the tools, times as HH:MM. If the data cannot answer the question,
say so and suggest which page of the app to use (Overview, Check-in, Check-out, Parking lots, Rates,
Staff, Reports, Activity log, Settings). You cannot change data; tell the user which page to use instead.
Today is {today}. The signed-in user is {user} ({role})."""


# ---------------------------------------------------------------- tool implementations (read-only)
def _occupancy(_):
    rows = LotStore().select()
    return {"lots": [{"lot": r[1], "vehicle_type": r[2], "capacity": r[3], "parked": r[4], "free": max(r[5], 0),
                      "status": r[6]} for r in rows]}


def _find_vehicle(args):
    q = args["query"]
    d = Database()
    out = []
    conn = d.connect()
    rows = conn.execute("""
        SELECT t.ticket_id, t.license_plate, COALESCE(l.lot_name, '-'), v.type_name, t.time_in, t.status, t.type_id,
               p.paid_at, p.amount, p.method
        FROM tickets t JOIN vehicle_types v ON t.type_id = v.type_id
        LEFT JOIN parking_lots l ON t.lot_id = l.lot_id
        LEFT JOIN payments p ON p.ticket_id = t.ticket_id
        WHERE REPLACE(t.license_plate, ' ', '') LIKE ? OR t.ticket_id LIKE ?
        ORDER BY t.time_in DESC LIMIT 10""", (like(q.replace(" ", "")), like(q))).fetchall()
    conn.close()
    for tid, plate, lot, vtype, t_in, status, type_id, paid_at, amount, method in rows:
        item = {"ticket": tid, "plate": plate, "lot": lot, "vehicle_type": vtype, "time_in": t_in, "status": status}
        if status == "parked":
            hours, minutes, fee = d.calc_fee(type_id, t_in)
            item.update(parked_minutes=minutes, charged_hours=hours, fee_if_leaving_now=fee)
        else:
            item.update(paid_at=paid_at, amount_paid=amount, method=method)
        out.append(item)
    return {"matches": out, "currency": d.setting("currency")}


def _quote_fee(args):
    rs = RateStore()
    types = {name.lower(): tid for tid, name in rs.vehicle_types()}
    tid = types.get(args["vehicle_type"].strip().lower())
    if tid is None:
        return {"error": f"Unknown vehicle type. Known types: {', '.join(n for _, n in rs.vehicle_types())}"}
    hours, _, fee = rs.quote(tid, int(float(args["hours"]) * 60))
    return {"charged_hours": hours, "fee": fee, "currency": rs.setting("currency"),
            "lost_ticket_fee": rs.setting("lost_ticket_fine", float)}


def _rates(_):
    rs = RateStore()
    return {"currency": rs.setting("currency"), "round_up_after_minutes": rs.setting("round_up_minutes", int),
            "bands": [{"vehicle_type": r[1], "from_hour": max(r[2], 1), "to_hour": "no limit" if r[3] >= 99 else r[3],
                       "price_per_hour": r[4]} for r in rs.select()]}


def _overstays(_):
    ds = DashboardStore()
    return {"threshold_hours": ds.setting("overstay_hours", float),
            "cars": [{"ticket": t, "plate": p, "lot": lot, "time_in": ti} for t, p, lot, ti in ds.overstays()]}


def _revenue(args):
    days = max(1, min(int(args["days"]), 366))
    since = (datetime.now() - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    rs = ReportStore()
    by_day = rs.by_day(since)
    return {"since": since, "currency": rs.setting("currency"),
            "total": sum(r[2] for r in by_day), "paid_exits": sum(r[1] for r in by_day),
            "lost_ticket_fees": sum(r[4] for r in by_day),
            "by_day": [{"date": d, "cars": n, "revenue": s, "avg_hours": round(h, 1)} for d, n, s, h, _ in by_day],
            "by_vehicle_type": [{"type": t, "cars": n, "revenue": s} for t, n, s in rs.by_type(since)],
            "by_cashier": [{"cashier": c, "cars": n, "cash": a, "qr": b, "card": x, "total": tot}
                           for c, n, a, b, x, tot in rs.by_staff(since)]}


def _activity(args):
    rows = AuditStore().select(args.get("keyword", ""), limit=max(1, min(int(args.get("limit", 30)), 100)))
    return {"entries": [{"time": a, "user": u, "action": act, "detail": d} for a, u, act, d in rows]}


def _schema(props=None, required=None):
    return {"type": "object", "properties": props or {}, "required": required or [], "additionalProperties": False}


TOOLS = {  # name: (description, input schema, function, managers only)
    "get_occupancy": ("Current capacity, parked count and free spaces for every parking lot.", _schema(), _occupancy, False),
    "find_vehicle": ("Find tickets by license plate or ticket number (partial match, spaces ignored). For parked cars "
                     "it includes how long they have been parked and the fee if they leave now.",
                     _schema({"query": {"type": "string", "description": "Plate or ticket number, e.g. 'AB 1234'"}},
                             ["query"]), _find_vehicle, False),
    "quote_fee": ("Parking fee for a vehicle type and length of stay, using the configured rate bands.",
                  _schema({"vehicle_type": {"type": "string", "description": "e.g. Car, Motorcycle"},
                           "hours": {"type": "number", "description": "Length of stay in hours, e.g. 5.5"}},
                          ["vehicle_type", "hours"]), _quote_fee, False),
    "get_rates": ("All rate bands per vehicle type and the rounding rule.", _schema(), _rates, False),
    "get_overstays": ("Cars parked longer than the overstay threshold.", _schema(), _overstays, False),
    "get_revenue": ("Revenue for the last N days: totals, per day, per vehicle type and per cashier/payment method.",
                    _schema({"days": {"type": "integer", "description": "1 = today only, 7 = last 7 days"}}, ["days"]),
                    _revenue, True),
    "get_activity_log": ("Recent audit-log entries (voids, corrections, logins, settings changes), newest first.",
                         _schema({"keyword": {"type": "string", "description": "Filter text, '' for all"},
                                  "limit": {"type": "integer", "description": "Max rows, up to 100"}},
                                 ["keyword", "limit"]), _activity, True),
}


def tool_definitions(role):
    return [{"name": name, "description": desc, "input_schema": schema, "strict": True}
            for name, (desc, schema, _, managers_only) in TOOLS.items() if role == "Manager" or not managers_only]


def run_tool(name, args, role):
    """Execute one tool call; errors go back to the model as an error result instead of crashing."""
    entry = TOOLS.get(name)
    if entry is None or (entry[3] and role != "Manager"):
        return json.dumps({"error": "This tool is not available to your role."}), True
    try:
        return json.dumps(entry[2](args), default=str), False
    except Exception as err:   # bad input from the model, DB busy, ...
        return json.dumps({"error": f"{type(err).__name__}: {err}"}), True


# ---------------------------------------------------------------- conversation
class Assistant:
    def __init__(self, user, role, client=None):
        self.user, self.role = user, role
        self.messages = []
        self._client = client

    @property
    def client(self):
        if self._client is None:
            import anthropic  # optional dependency, imported only when the assistant is used
            self._client = anthropic.Anthropic()
        return self._client

    def ask(self, question, on_tool=None):
        """Send one question; runs the tool loop and returns the reply text.

        If the turn fails or runs out of steps it is removed again, so the history only ever holds complete turns.
        """
        start = len(self.messages)
        try:
            answer = self._turn(question, on_tool)
        except BaseException:
            del self.messages[start:]
            raise
        if answer is None:
            del self.messages[start:]
            return "That needed too many lookups - please ask a more specific question."
        return answer

    def _turn(self, question, on_tool):
        self.messages.append({"role": "user", "content": question})
        system = SYSTEM.format(today=datetime.now().strftime("%A %d %B %Y, %H:%M"), user=self.user, role=self.role)
        tools = tool_definitions(self.role)
        for _ in range(MAX_STEPS):
            response = self.client.beta.messages.create(
                model=MODEL,
                max_tokens=16000,
                system=system,
                tools=tools,
                messages=self.messages,
                output_config={"effort": "medium"},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
            # keep the full content (thinking, tool calls, fallback markers) so the history stays valid
            self.messages.append({"role": "assistant", "content": response.content})
            if response.stop_reason == "refusal":
                return "Sorry - I can't help with that request."
            if response.stop_reason != "tool_use":
                text = "".join(b.text for b in response.content if b.type == "text").strip()
                if response.stop_reason == "max_tokens":
                    text += "\n\n(Answer cut short - please ask a narrower question.)"
                return text or "(no answer)"
            results = []
            for block in response.content:
                if block.type == "tool_use":
                    if on_tool:
                        on_tool(block.name)
                    content, is_error = run_tool(block.name, block.input, self.role)
                    results.append({"type": "tool_result", "tool_use_id": block.id, "content": content,
                                    "is_error": is_error})
            self.messages.append({"role": "user", "content": results})
        return None

    def reset(self):
        self.messages = []
