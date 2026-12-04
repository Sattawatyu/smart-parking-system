"""Fill a database with 30 days of realistic demo traffic (for screenshots / trying the app).

    python scripts/seed_demo.py              # uses data/demo.db
    python scripts/seed_demo.py --live       # writes into data/parking.db (only for an empty install!)
"""
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from parking import db  # noqa: E402
from parking.db import TIME_FMT, Database  # noqa: E402
from parking.security import hash_password  # noqa: E402

PROVINCES = ["BKK", "CNX", "PKT", "KKN", "NMA", "SKA"]


def plate(rng):
    return f"{rng.choice('ABCDEFGHJKLMNPRSTUVWXYZ')}{rng.choice('ABCDEFGHJKLMNPRSTUVWXYZ')} {rng.randint(1000, 9999)}" \
           f" {rng.choice(PROVINCES)}"


def main():
    if "--live" not in sys.argv:
        db.DB_PATH = str(Path(db.DB_PATH).with_name("demo.db"))
        Path(db.DB_PATH).unlink(missing_ok=True)
    d = Database()
    d.init_db()
    rng = random.Random(430)
    conn = d.connect()
    with conn:
        conn.execute("UPDATE staff SET must_change = 0")
        conn.executemany("INSERT OR IGNORE INTO staff (username, staff_name, role, password_hash, must_change) "
                         "VALUES (?, ?, ?, ?, 0)",
                         [("nok", "Nok S.", "Cashier", hash_password("demo1234")),
                          ("ploy", "Ploy W.", "Cashier", hash_password("demo1234"))])
        conn.execute("INSERT OR IGNORE INTO parking_lots (lot_name, type_id, capacity) VALUES ('Lot C (VIP)', 1, 8)")
        conn.executemany("INSERT OR REPLACE INTO settings VALUES (?, ?)",
                         [("site_name", "Riverside Parking"), ("site_address", "88 Charoen Krung Rd, Bangkok 10500"),
                          ("promptpay_id", "0812345678")])
        staff = [r[0] for r in conn.execute("SELECT staff_id FROM staff")]
        lots = conn.execute("SELECT lot_id, type_id, capacity FROM parking_lots").fetchall()
        now = datetime.now()
        seq = {}
        for day in range(30, -1, -1):
            base = (now - timedelta(days=day)).replace(hour=6, minute=0, second=0)
            for _ in range(rng.randint(35, 70) if day else 0):
                lot_id, type_id, _cap = rng.choice(lots)
                t_in = base + timedelta(minutes=rng.randint(0, 15 * 60))
                stay = int(rng.choice([rng.randint(20, 200), rng.randint(200, 420), rng.randint(420, 720)]))
                t_out = t_in + timedelta(minutes=stay)
                if t_out > now:
                    continue
                prefix = t_in.strftime("%y%m%d")
                seq[prefix] = seq.get(prefix, 0) + 1
                tid = f"{prefix}-{seq[prefix]:03d}"
                conn.execute("INSERT INTO tickets VALUES (?, ?, ?, ?, ?, 'paid', ?)",
                             (tid, plate(rng), type_id, lot_id, t_in.strftime(TIME_FMT), rng.choice(staff)))
                hours, _, fee = d.calc_fee(type_id, t_in.strftime(TIME_FMT), now=t_out)
                fine = 500.0 if rng.random() < 0.015 else 0.0
                conn.execute("INSERT INTO payments (ticket_id, staff_id, paid_at, total_hours, parking_fee, fine, amount, "
                             "method) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                             (tid, rng.choice(staff), t_out.strftime(TIME_FMT), hours, fee, fine, fee + fine,
                              rng.choices(["Cash", "QR", "Card"], [5, 4, 1])[0]))
        # cars parked right now (a couple of them overnight -> overstay warning)
        for lot_id, type_id, cap in lots:
            for i in range(int(cap * rng.uniform(0.45, 0.95))):
                minutes = rng.randint(5, 300) if i > 1 or lot_id != 1 else rng.randint(26 * 60, 30 * 60)
                t_in = now - timedelta(minutes=minutes)
                prefix = t_in.strftime("%y%m%d")
                seq[prefix] = seq.get(prefix, 0) + 1
                conn.execute("INSERT INTO tickets VALUES (?, ?, ?, ?, ?, 'parked', ?)",
                             (f"{prefix}-{seq[prefix]:03d}", plate(rng), type_id, lot_id, t_in.strftime(TIME_FMT),
                              rng.choice(staff)))
        # a day of audit events so the Activity log has something to show
        ids = {u: i for u, i in conn.execute("SELECT username, staff_id FROM staff")}
        paid = [r[0] for r in conn.execute("SELECT ticket_id FROM payments ORDER BY paid_at DESC LIMIT 40")]
        events = [(540, "nok", "login.ok", "nok"), (535, "ploy", "login.ok", "ploy"),
                  (470, "nok", "ticket.edit_plate", f"{paid[30]}: KK 1234 -> KK 1243"),
                  (420, "cashier", "login.failed", "cashier"), (418, "cashier", "login.failed", "cashier"),
                  (360, "ploy", "payment.lost_ticket", f"{paid[22]}: fine 500"),
                  (300, "admin", "login.ok", "admin"),
                  (290, "admin", "payment.edit_amount", f"{paid[15]}: 150 -> 100 (customer had validation)"),
                  (240, "admin", "rate.edit", "Car 7-99 h: 90 -> 100/h"),
                  (180, "admin", "payment.void", f"{paid[8]}: wrong car charged"),
                  (120, "admin", "settings.update", "overstay_hours, receipt_footer"),
                  (60, "admin", "staff.reset_password", "cashier")]
        conn.executemany("INSERT INTO audit_log (at, staff_id, action, detail) VALUES (?, ?, ?, ?)",
                         [((now - timedelta(minutes=m)).strftime(TIME_FMT), ids[u], act, det)
                          for m, u, act, det in events])
    conn.close()
    print("Demo data written to", db.DB_PATH)


if __name__ == "__main__":
    main()
