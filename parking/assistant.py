"""AI assistant: an LLM answers questions about the car park by calling read-only tools.

The model never writes to the database - every tool below only SELECTs. Cashiers get the
operational tools; managers also get revenue and the activity log.

Three providers, chosen in Settings (``ai_provider``):

* ``gemini``  - Google Gemini API. Has a free tier: create a key at https://aistudio.google.com/apikey
                and set GEMINI_API_KEY. No extra package needed.
* ``openai``  - any OpenAI-compatible endpoint (``ai_base_url``): Groq (free tier), OpenRouter
                (free models), or Ollama / LM Studio running locally (free, offline). Key in AI_API_KEY.
* ``claude``  - Anthropic Claude (paid). ``pip install anthropic`` then ``ant auth login``
                (or set ANTHROPIC_API_KEY).
* ``auto``    - (default) the first one that is configured, in the order gemini, claude, openai.

API keys: typed into Settings (encrypted in data/secrets.json, see secrets_store) or environment
variables. A key saved in Settings wins. Keys are never stored in the database.
"""
import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta

from . import secrets_store
from .db import Database
from .store import AuditStore, DashboardStore, LotStore, RateStore, ReportStore, like

MAX_STEPS = 8   # tool rounds per question
DEFAULT_MODELS = {"gemini": "gemini-3.5-flash-lite", "claude": "claude-opus-5-5", "openai": "llama-3.3-70b-versatile"}
PROVIDERS = ("auto", "gemini", "openai", "claude")

SYSTEM = """You are the assistant inside a parking-lot management app used at the front desk and by managers.
Answer questions about the car park using the tools; never guess numbers - look them up.
Be short and practical: staff read your reply between customers. Use plain sentences or a small list,
amounts with the currency given by the tools, times as HH:MM. No markdown tables or headings.
Reply in the language the user writes in. If the data cannot answer the question, say so and suggest
which page of the app to use (Overview, Check-in, Check-out, Parking lots, Rates, Staff, Reports,
Activity log, Settings). You cannot change data; tell the user which page to use instead.
Today is {today}. The signed-in user is {user} ({role})."""


class AssistantError(Exception):
    """A problem the user can act on (no key, rate limit, offline...). The message is shown as is."""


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


def allowed_tools(role):
    return [(name, desc, schema) for name, (desc, schema, _, managers_only) in TOOLS.items()
            if role == "Manager" or not managers_only]


def tool_definitions(role):
    """Tool list in Anthropic format (also used by the tests)."""
    return [{"name": n, "description": d, "input_schema": s, "strict": True} for n, d, s in allowed_tools(role)]


def run_tool(name, args, role):
    """Execute one tool call -> (json text, is_error). Errors go back to the model instead of crashing."""
    entry = TOOLS.get(name)
    if entry is None or (entry[3] and role != "Manager"):
        return json.dumps({"error": "This tool is not available to your role."}), True
    try:
        return json.dumps(entry[2](args or {}), default=str), False
    except Exception as err:   # bad input from the model, DB busy, ...
        return json.dumps({"error": f"{type(err).__name__}: {err}"}), True


# ---------------------------------------------------------------- providers
def _post_json(url, body, headers, timeout=90, retries=2):
    """POST JSON with the standard library; retries briefly when the service is busy."""
    data = json.dumps(body).encode()
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as err:
            detail = err.read().decode("utf-8", "replace")[:2000]
            if err.code in (429, 500, 502, 503) and attempt < retries:
                time.sleep(2 * (attempt + 1))
                continue
            try:   # most APIs put a readable sentence in {"error": {"message": ...}}
                detail = json.loads(detail)["error"]["message"]
            except (ValueError, KeyError, TypeError):
                pass
            if err.code in (401, 403) or "API key not valid" in detail or "API_KEY_INVALID" in detail:
                raise AssistantError("The AI service rejected the API key. Check the key in Settings → AI assistant.") from None
            if err.code == 429:
                raise AssistantError("Free-tier limit reached for now - wait a minute and try again.") from None
            if err.code in (500, 502, 503):
                raise AssistantError("The AI service is busy right now - try again in a moment.") from None
            raise AssistantError(f"The AI service returned an error ({err.code}): {str(detail)[:200]}") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as err:
            raise AssistantError(f"Cannot reach the AI service ({getattr(err, 'reason', err)}). "
                                 "Check the internet connection (or that Ollama is running).") from None


class GeminiBackend:
    """Google Gemini REST API (generateContent with function calling). Free tier available."""
    name = "Gemini"
    URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    def __init__(self, model=None, key=None):
        self.model = model or DEFAULT_MODELS["gemini"]
        self.key = (key or secrets_store.load_key("gemini") or os.environ.get("GEMINI_API_KEY")
                    or os.environ.get("GOOGLE_API_KEY"))
        self.messages = []

    @staticmethod
    def _params(schema):
        clean = {k: v for k, v in schema.items() if k != "additionalProperties"}
        return clean if clean.get("properties") else None

    def step(self, system, role):
        if not self.key:
            raise AssistantError("No Gemini API key. Create a free key at aistudio.google.com/apikey and paste it "
                                 "in Settings → AI assistant (or set GEMINI_API_KEY).")
        decls = []
        for name, desc, schema in allowed_tools(role):
            d = {"name": name, "description": desc}
            if self._params(schema):
                d["parameters"] = self._params(schema)
            decls.append(d)
        body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": self.messages,
                "tools": [{"functionDeclarations": decls}]}
        data = _post_json(self.URL.format(model=self.model), body, {"x-goog-api-key": self.key})
        cands = data.get("candidates") or []
        if not cands or "content" not in cands[0]:
            reason = (data.get("promptFeedback") or {}).get("blockReason") or (cands[0].get("finishReason") if cands else "")
            return "Sorry - I can't answer that one" + (f" ({reason})." if reason else "."), []
        content = cands[0]["content"]
        content.setdefault("role", "model")
        self.messages.append(content)          # keep parts as-is (thought signatures must go back unchanged)
        parts = content.get("parts", [])
        calls = [(p["functionCall"].get("id"), p["functionCall"]["name"], p["functionCall"].get("args") or {})
                 for p in parts if "functionCall" in p]
        text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
        if cands[0].get("finishReason") == "MAX_TOKENS":
            text += "\n\n(Answer cut short - please ask a narrower question.)"
        return text, calls

    def add_user(self, text):
        self.messages.append({"role": "user", "parts": [{"text": text}]})

    def add_results(self, results):
        parts = []
        for call_id, name, content, _ in results:
            resp = {"name": name, "response": json.loads(content)}
            if call_id:
                resp["id"] = call_id
            parts.append({"functionResponse": resp})
        self.messages.append({"role": "user", "parts": parts})


class OpenAICompatBackend:
    """Any /chat/completions endpoint with tool calling: Groq, OpenRouter, Ollama, LM Studio..."""
    name = "OpenAI-compatible"

    def __init__(self, model=None, base_url=None, key=None):
        self.base = (base_url or os.environ.get("AI_BASE_URL") or "https://api.groq.com/openai/v1").rstrip("/")
        local = "localhost" in self.base or "127.0.0.1" in self.base
        self.model = model or ("llama3.1" if local else DEFAULT_MODELS["openai"])
        self.key = (key or secrets_store.load_key("openai") or os.environ.get("AI_API_KEY")
                    or os.environ.get("GROQ_API_KEY") or ("ollama" if local else ""))
        self.messages = []

    def step(self, system, role):
        if not self.key:
            raise AssistantError("No API key for the OpenAI-compatible endpoint. Paste one in Settings → AI assistant "
                                 "(e.g. a free Groq key from console.groq.com) or set AI_API_KEY.")
        tools = [{"type": "function", "function": {"name": n, "description": d, "parameters": s}}
                 for n, d, s in allowed_tools(role)]
        body = {"model": self.model, "messages": [{"role": "system", "content": system}] + self.messages,
                "tools": tools}
        data = _post_json(f"{self.base}/chat/completions", body, {"Authorization": f"Bearer {self.key}"})
        choice = data["choices"][0]
        msg = choice["message"]
        self.messages.append({k: v for k, v in msg.items() if k in ("role", "content", "tool_calls") and v is not None})
        calls = []
        for c in msg.get("tool_calls") or []:
            try:
                args = json.loads(c["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {"__invalid__": c["function"].get("arguments")}
            calls.append((c["id"], c["function"]["name"], args))
        text = (msg.get("content") or "").strip()
        if choice.get("finish_reason") == "length":
            text += "\n\n(Answer cut short - please ask a narrower question.)"
        return text, calls

    def add_user(self, text):
        self.messages.append({"role": "user", "content": text})

    def add_results(self, results):
        for call_id, _name, content, _ in results:
            self.messages.append({"role": "tool", "tool_call_id": call_id, "content": content})


class ClaudeBackend:
    """Anthropic Claude via the official SDK (paid)."""
    name = "Claude"

    def __init__(self, model=None, client=None):
        self.model = model or DEFAULT_MODELS["claude"]
        self._client = client
        self.messages = []

    @property
    def client(self):
        if self._client is None:
            try:
                import anthropic
            except ImportError:
                raise AssistantError("Claude needs the SDK: pip install anthropic, then restart the app.") from None
            saved = secrets_store.load_key("claude")
            self._client = anthropic.Anthropic(api_key=saved) if saved else anthropic.Anthropic()
        return self._client

    def step(self, system, role):
        try:
            response = self.client.beta.messages.create(
                model=self.model,
                max_tokens=16000,
                system=system,
                tools=tool_definitions(role),
                messages=self.messages,
                output_config={"effort": "medium"},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except Exception as err:
            raise self._explain(err) from err
        # keep the full content (thinking, tool calls, fallback markers) so the history stays valid
        self.messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason == "refusal":
            return "Sorry - I can't help with that request.", []
        calls = [(b.id, b.name, b.input) for b in response.content if b.type == "tool_use"]
        text = "".join(b.text for b in response.content if b.type == "text").strip()
        if response.stop_reason == "max_tokens":
            text += "\n\n(Answer cut short - please ask a narrower question.)"
        return text, calls if response.stop_reason == "tool_use" else []

    @staticmethod
    def _explain(err):
        try:
            import anthropic
        except ImportError:
            return err
        if isinstance(err, anthropic.AuthenticationError) or "credential" in str(err).lower():
            return AssistantError("Claude rejected the credentials. Paste an API key in Settings → AI assistant, "
                                  "or run `ant auth login`.")
        if isinstance(err, anthropic.RateLimitError):
            return AssistantError("Too many requests right now - wait a moment and try again.")
        if isinstance(err, anthropic.APIConnectionError):
            return AssistantError("No connection to the AI service. Check the internet connection.")
        if isinstance(err, anthropic.APIStatusError):
            return AssistantError(f"The AI service returned an error ({err.status_code}). Try again shortly.")
        return err

    def add_user(self, text):
        self.messages.append({"role": "user", "content": text})

    def add_results(self, results):
        self.messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": call_id, "content": content, "is_error": is_error}
            for call_id, _name, content, is_error in results]})


def make_backend(provider=None, model=None, base_url=None):
    """Build the backend named in Settings; 'auto' picks the first provider that is configured."""
    settings = Database().settings()
    provider = (provider or settings.get("ai_provider") or "auto").lower()
    model = model or settings.get("ai_model") or None
    base_url = base_url or settings.get("ai_base_url") or None
    if provider == "auto":
        if secrets_store.load_key("gemini") or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"):
            provider = "gemini"
        elif secrets_store.load_key("claude") or os.environ.get("ANTHROPIC_API_KEY"):
            provider = "claude"
        elif (base_url or secrets_store.load_key("openai") or os.environ.get("AI_BASE_URL")
              or os.environ.get("AI_API_KEY") or os.environ.get("GROQ_API_KEY")):
            provider = "openai"
        else:
            provider = "gemini"   # free; its error message explains how to get a key
    if provider == "claude":
        return ClaudeBackend(model)
    if provider == "openai":
        return OpenAICompatBackend(model, base_url)
    return GeminiBackend(model)


def test_connection(provider, model=None, base_url=None, key=None):
    """One short request with the given settings. Returns (ok, message); never raises."""
    if provider == "auto":
        provider = None
    try:
        backend = make_backend(provider, model, base_url)
        if key:
            if isinstance(backend, ClaudeBackend):
                import anthropic
                backend._client = anthropic.Anthropic(api_key=key)
            else:
                backend.key = key
        backend.add_user("Reply with the single word OK.")
        text, _ = backend.step("You are a connection test. Do not call tools.", "Cashier")
        return True, f"{backend.name} · {backend.model}: {text[:60] or 'OK'}"
    except AssistantError as err:
        return False, str(err)
    except ImportError:
        return False, "Claude needs the SDK: pip install anthropic"
    except Exception as err:
        return False, f"{type(err).__name__}: {err}"


# ---------------------------------------------------------------- conversation
class Assistant:
    def __init__(self, user, role, backend=None, client=None):
        self.user, self.role = user, role
        self.backend = backend or (ClaudeBackend(client=client) if client is not None else make_backend())
        self.transcript = []   # (who, text) for redrawing the chat

    @property
    def messages(self):
        return self.backend.messages

    @property
    def provider(self):
        return f"{self.backend.name} · {self.backend.model}"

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
        self.transcript += [("me", question), ("bot", answer)]
        return answer

    def _turn(self, question, on_tool):
        self.backend.add_user(question)
        system = SYSTEM.format(today=datetime.now().strftime("%A %d %B %Y, %H:%M"), user=self.user, role=self.role)
        for _ in range(MAX_STEPS):
            text, calls = self.backend.step(system, self.role)
            if not calls:
                return text or "(no answer)"
            results = []
            for call_id, name, args in calls:
                if on_tool:
                    on_tool(name)
                content, is_error = run_tool(name, args, self.role)
                results.append((call_id, name, content, is_error))
            self.backend.add_results(results)
        return None

    def reset(self):
        self.backend.messages.clear()
        self.transcript = []
