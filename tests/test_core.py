import json
import sqlite3
from datetime import datetime, timedelta

import pytest

from parking import db, promptpay
from parking.db import TIME_FMT, Database
from parking.security import hash_password, verify_password
from parking.store import (
    AuditStore,
    DashboardStore,
    LotFullError,
    LotStore,
    PaymentStore,
    RateStore,
    ReportStore,
    StaffStore,
    TicketStore,
    normalize_plate,
)

CAR, BIKE = 1, 2


def ago(minutes):
    return (datetime.now() - timedelta(minutes=minutes)).strftime(TIME_FMT)


# ---------------------------------------------------------------- fees
@pytest.mark.parametrize("minutes, hours, fee", [
    (20, 0, 0), (3 * 60 + 30, 3, 0), (3 * 60 + 31, 4, 50), (6 * 60, 6, 150), (7 * 60, 7, 250), (10 * 60, 10, 550),
])
def test_car_fee_bands(minutes, hours, fee):
    h, m, f = Database().calc_fee(CAR, ago(minutes))
    assert (h, f) == (hours, fee)


def test_round_up_setting_changes_fee():
    d = Database()
    d.save_settings({"round_up_minutes": "0"})
    assert d.calc_fee(CAR, ago(3 * 60 + 1))[0] == 4


# ---------------------------------------------------------------- check-in / lots
def test_checkin_picks_emptiest_lot_and_numbers_tickets():
    t = TicketStore()
    tid1, lot1, _ = t.insert("AB 1", CAR, 1)
    tid2, lot2, _ = t.insert("AB 2", CAR, 1)
    assert tid1.endswith("-001") and tid2.endswith("-002")
    assert lot1 == "Lot A"           # Lot A (20) has more room than Lot B (12)
    assert lot2 == "Lot A"


def test_ticket_number_not_reused_after_void():
    t = TicketStore()
    a, _, _ = t.insert("X1", CAR, 1)
    b, _, _ = t.insert("X2", CAR, 1)
    t.void(a, 1)
    c, _, _ = t.insert("X3", CAR, 1)
    assert c not in (a, b)


def test_same_plate_cannot_park_twice():
    t = TicketStore()
    t.insert("DUP 1", CAR, 1)
    with pytest.raises(sqlite3.IntegrityError):
        t.insert("DUP 1", CAR, 1)


def test_lots_fill_then_reject():
    t = TicketStore()
    for i in range(15):
        t.insert(f"M{i}", BIKE, 1)
    assert t.find_free_lot(BIKE) is None
    with pytest.raises(LotFullError):
        t.insert("M99", BIKE, 1)


def test_trigger_blocks_raw_insert_into_full_or_closed_lot():
    lots = LotStore()
    lot_m = next(r for r in lots.select() if r[1] == "Lot M")[0]
    lots.set_active(lot_m, 0)
    conn = Database().connect()
    with pytest.raises(sqlite3.IntegrityError, match="LOT_CLOSED"):
        with conn:
            conn.execute("INSERT INTO tickets VALUES ('R-1','RAW',2,?,?,'parked',1)", (lot_m, ago(0)))
    conn.close()


def test_capacity_cannot_drop_below_parked():
    t, lots = TicketStore(), LotStore()
    for i in range(3):
        t.insert(f"C{i}", BIKE, 1)
    lot_m = next(r for r in lots.select() if r[1] == "Lot M")
    with pytest.raises(sqlite3.IntegrityError, match="CAPACITY_BELOW_PARKED"):
        lots.update(lot_m[0], "Lot M", BIKE, 2, 1)


# ---------------------------------------------------------------- check-out
def test_charge_frees_space_and_records_fine():
    t, p = TicketStore(), PaymentStore()
    tid, _, _ = t.insert("PAY 1", CAR, 1)
    pid = p.charge(tid, 1, 0, 0.0, fine=500.0, method="Cash")
    assert t.select("PAY 1", parked_only=True) == []
    row = p.receipt_data(pid)
    assert row[8] == 500 and row[9] == 500 and row[10] == "Cash"
    assert any(r[2] == "payment.lost_ticket" for r in AuditStore().select())


def test_cannot_charge_twice():
    t, p = TicketStore(), PaymentStore()
    tid, _, _ = t.insert("PAY 2", CAR, 1)
    p.charge(tid, 1, 1, 0.0)
    with pytest.raises((sqlite3.IntegrityError, ValueError)):
        p.charge(tid, 1, 1, 0.0)


def test_void_payment_puts_car_back():
    t, p = TicketStore(), PaymentStore()
    tid, _, _ = t.insert("PAY 3", CAR, 1)
    pid = p.charge(tid, 1, 1, 0.0, method="QR")
    p.void(pid, tid, 1)
    assert t.select("PAY 3")[0][5] == "Parked"


def test_negative_amounts_rejected():
    t, p = TicketStore(), PaymentStore()
    tid, _, _ = t.insert("NEG", CAR, 1)
    with pytest.raises(ValueError):
        p.charge(tid, 1, 1, -5.0)
    pid = p.charge(tid, 1, 1, 10.0)
    with pytest.raises(ValueError):
        p.update_amount(pid, -1, 1)


# ---------------------------------------------------------------- rates
def test_rate_overlap_rejected():
    with pytest.raises(ValueError, match="overlap"):
        RateStore().insert(CAR, 5, 8, 70)


def test_quote_matches_calc_fee():
    assert RateStore().quote(CAR, 5 * 60)[2] == 100


# ---------------------------------------------------------------- staff & security
def test_password_hash_roundtrip():
    h = hash_password("s3cret!")
    assert verify_password("s3cret!", h) and not verify_password("nope", h)
    assert hash_password("s3cret!") != h   # salted


def test_login_and_forced_change():
    s = StaffStore()
    row = s.authenticate("admin", "admin")
    assert row and row[2] == "Manager" and row[3] == 1
    assert s.authenticate("admin", "wrong") is None
    s.set_password(row[0], "better-pass", must_change=False)
    assert s.authenticate("ADMIN", "better-pass")[3] == 0   # usernames are case-insensitive
    with pytest.raises(ValueError):
        s.set_password(row[0], "short")


def test_inactive_staff_cannot_log_in():
    s = StaffStore()
    cashier = next(r for r in s.select() if r[1] == "cashier")
    s.update(cashier[0], "cashier", "Front Desk", "Cashier", 0)
    assert s.authenticate("cashier", "cashier") is None


def test_failed_logins_are_audited():
    StaffStore().authenticate("ghost", "x")
    assert AuditStore().select("login.failed")


# ---------------------------------------------------------------- dashboard & reports
def test_overstay_and_reports():
    t, p = TicketStore(), PaymentStore()
    tid, _, _ = t.insert("OLD 1", CAR, 1)
    conn = Database().connect()
    with conn:
        conn.execute("UPDATE tickets SET time_in = ? WHERE ticket_id = ?", (ago(30 * 60), tid))
    conn.close()
    assert [r[1] for r in DashboardStore().overstays()] == ["OLD 1"]
    h, _, fee = p.calc_fee(CAR, ago(30 * 60))
    p.charge(tid, 1, h, fee, method="Card")
    today = datetime.now().strftime("%Y-%m-%d")
    assert ReportStore().by_day(today)[0][2] == fee
    assert ReportStore().by_staff(today)[0][4] == fee   # card column


# ---------------------------------------------------------------- misc
def test_plate_normalisation():
    assert normalize_plate("  ab   1234 ") == "AB 1234"


def test_promptpay_payload_structure_and_crc():
    data = promptpay.payload("0812345678", 4.22)
    assert data.startswith("000201010212") and "0066812345678" in data and "54044.22" in data
    assert data[-4:] == promptpay.crc16(data[:-4])


def test_promptpay_rejects_bad_id():
    with pytest.raises(ValueError):
        promptpay.payload("12345")


def test_backup_creates_file():
    path = db.backup_db(keep=3)
    assert path and path.endswith(".db")


# ---------------------------------------------------------------- AI assistant (no network: fake client)
class _Block:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class _FakeClient:
    """Replays scripted responses and records what the assistant sent."""

    def __init__(self, responses):
        self.responses, self.calls = list(responses), []
        self.beta = self
        self.messages = self

    def create(self, **kw):
        self.calls.append(kw)
        return self.responses.pop(0)


def _resp(stop, *blocks):
    return _Block(stop_reason=stop, content=list(blocks))


def test_assistant_tool_loop_and_history():
    from parking.assistant import Assistant
    TicketStore().insert("ZZ 9999", CAR, 1)
    fake = _FakeClient([
        _resp("tool_use", _Block(type="tool_use", id="t1", name="find_vehicle", input={"query": "zz9999"})),
        _resp("end_turn", _Block(type="text", text="ZZ 9999 is in Lot A.")),
    ])
    bot = Assistant("Tester", "Cashier", client=fake)
    assert bot.ask("where is zz9999") == "ZZ 9999 is in Lot A."
    tool_result = fake.calls[1]["messages"][2]["content"][0]
    assert tool_result["is_error"] is False and "ZZ 9999" in tool_result["content"]
    # cashiers never see manager tools
    assert "get_revenue" not in {t["name"] for t in fake.calls[0]["tools"]}
    assert len(bot.messages) == 4


def test_assistant_blocks_manager_tool_for_cashier():
    from parking.assistant import run_tool
    out, is_error = run_tool("get_revenue", {"days": 7}, "Cashier")
    assert is_error and "not available" in out
    out, is_error = run_tool("get_revenue", {"days": 7}, "Manager")
    assert not is_error and '"total"' in out


def test_assistant_failed_turn_is_rolled_back():
    from parking.assistant import Assistant

    class Boom(_FakeClient):
        def create(self, **kw):
            raise ConnectionError("offline")

    bot = Assistant("Tester", "Manager", client=Boom([]))
    with pytest.raises(ConnectionError):
        bot.ask("hello")
    assert bot.messages == []


def test_gemini_backend_function_calling(monkeypatch):
    from parking import assistant
    TicketStore().insert("GM 4242", CAR, 1)
    sent = []
    replies = [
        {"candidates": [{"content": {"role": "model", "parts": [
            {"functionCall": {"name": "find_vehicle", "args": {"query": "gm4242"}}, "thoughtSignature": "sig"}]},
            "finishReason": "STOP"}]},
        {"candidates": [{"content": {"role": "model", "parts": [{"text": "GM 4242 is in Lot A."}]},
                         "finishReason": "STOP"}]},
    ]

    def fake_post(url, body, headers, **_):
        sent.append(json.loads(json.dumps(body)))
        return replies.pop(0)

    monkeypatch.setattr(assistant, "_post_json", fake_post)
    bot = assistant.Assistant("Tester", "Cashier", backend=assistant.GeminiBackend(key="test"))
    assert bot.ask("where is gm4242") == "GM 4242 is in Lot A."
    names = [d["name"] for d in sent[0]["tools"][0]["functionDeclarations"]]
    assert "get_revenue" not in names and "find_vehicle" in names
    assert sent[1]["contents"][1]["parts"][0]["thoughtSignature"] == "sig"      # signature sent back unchanged
    result = sent[1]["contents"][2]["parts"][0]["functionResponse"]
    assert result["name"] == "find_vehicle" and result["response"]["matches"][0]["plate"] == "GM 4242"
    assert bot.transcript == [("me", "where is gm4242"), ("bot", "GM 4242 is in Lot A.")]


def test_gemini_without_key_explains_setup():
    from parking import assistant
    bot = assistant.Assistant("Tester", "Cashier", backend=assistant.GeminiBackend(key=""))
    bot.backend.key = None
    with pytest.raises(assistant.AssistantError, match="GEMINI_API_KEY"):
        bot.ask("hi")
    assert bot.messages == []


def test_openai_compatible_backend(monkeypatch):
    from parking import assistant
    replies = [
        {"choices": [{"finish_reason": "tool_calls", "message": {"role": "assistant", "content": None, "tool_calls": [
            {"id": "c1", "type": "function", "function": {"name": "get_occupancy", "arguments": "{}"}}]}}]},
        {"choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": "Lot A has 20 free."}}]},
    ]
    sent = []
    monkeypatch.setattr(assistant, "_post_json", lambda url, body, headers, **_: (sent.append(body), replies.pop(0))[1])
    backend = assistant.OpenAICompatBackend(base_url="http://localhost:11434/v1")
    bot = assistant.Assistant("Tester", "Manager", backend=backend)
    assert bot.ask("free spaces?") == "Lot A has 20 free."
    tool_msg = sent[1]["messages"][-1]
    assert tool_msg["role"] == "tool" and tool_msg["tool_call_id"] == "c1" and "Lot A" in tool_msg["content"]


def test_i18n_exact_pattern_and_raw():
    from parking import i18n
    try:
        i18n.set_lang("th")
        assert i18n.t("Check-out") == "รถออก / ชำระเงิน"
        assert i18n.t("  ◎   Overview") == "  ◎   ภาพรวม"                       # sidebar button with icon
        assert i18n.t("12 car(s) parked") == "จอดอยู่ 12 คัน"
        assert i18n.t("Lot A") == "Lot A"                                       # data stays as is
        assert i18n.t(i18n.Raw("Change the rate")) == "Change the rate"          # chat text is never translated
        i18n.set_lang("en")
        assert i18n.t("Check-out") == "Check-out"
    finally:
        i18n.set_lang("en")


def test_language_switch_is_not_audited():
    d = Database()
    before = len(AuditStore().select("", limit=500))
    d.save_settings({"language": "th"}, None, log=False)
    assert d.setting("language") == "th" and len(AuditStore().select("", limit=500)) == before


def test_saved_api_key_roundtrip_and_used_by_backend(monkeypatch):
    from pathlib import Path

    from parking import assistant, secrets_store
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    secrets_store.save_key("gemini", "  test-key-1234567890  ")
    assert secrets_store.load_key("gemini") == "test-key-1234567890"
    raw = Path(db.DB_PATH).with_name("secrets.json").read_text(encoding="utf-8")
    assert "test-key-1234567890" not in raw or not raw.count("dpapi")          # encrypted on Windows
    assert assistant.GeminiBackend().key == "test-key-1234567890"            # saved key is picked up
    assert isinstance(assistant.make_backend("auto"), assistant.GeminiBackend)
    assert "test-key" not in str(Database().settings())                      # never in the database
    secrets_store.delete_key("gemini")
    assert secrets_store.load_key("gemini") is None
    assert secrets_store.mask("abcd1234567890wxyz") == "abcd…wxyz"
