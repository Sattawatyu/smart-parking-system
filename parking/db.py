"""SQLite connection, schema, migrations, settings and the audit log.

Every store class in ``parking.store`` inherits from :class:`Database`, so they all share
``connect()``, the fee calculator and the settings helpers.
"""
import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from .security import hash_password

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("PARKING_DATA_DIR", ROOT / "data"))
DB_PATH = os.environ.get("PARKING_DB", str(DATA_DIR / "parking.db"))
TIME_FMT = "%Y-%m-%d %H:%M:%S"
SCHEMA_VERSION = 2

DEFAULT_SETTINGS = {
    "site_name": "Smart Parking",
    "site_address": "123 Example Road, Bangkok",
    "tax_id": "",
    "receipt_footer": "Thank you - drive safely!",
    "currency": "THB",
    "promptpay_id": "",        # mobile no. or tax ID; enables the PromptPay QR at check-out
    "lost_ticket_fine": "500",
    "round_up_minutes": "30",   # leftover minutes above this count as a full hour
    "overstay_hours": "24",     # dashboard warns about cars parked longer than this
    "backup_keep_days": "14",
    "language": "en",          # en | th  (interface language, switch from the sidebar)
    "ai_provider": "auto",     # auto | gemini | openai | claude  (keys come from environment variables)
    "ai_model": "",            # blank = provider default
    "ai_base_url": "",         # OpenAI-compatible endpoint, e.g. http://localhost:11434/v1 for Ollama
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS vehicle_types (
    type_id   INTEGER PRIMARY KEY,
    type_name TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS staff (
    staff_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    staff_name    TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('Cashier', 'Manager')),
    password_hash TEXT NOT NULL,
    must_change   INTEGER NOT NULL DEFAULT 1 CHECK (must_change IN (0, 1)),
    is_active     INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    work_status   TEXT NOT NULL DEFAULT 'Offline'
);
CREATE TABLE IF NOT EXISTS rates (
    rate_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    type_id        INTEGER NOT NULL REFERENCES vehicle_types(type_id),
    start_hour     INTEGER NOT NULL CHECK (start_hour >= 0),
    end_hour       INTEGER NOT NULL,
    price_per_hour REAL NOT NULL CHECK (price_per_hour >= 0),
    CHECK (end_hour >= start_hour)
);
CREATE TABLE IF NOT EXISTS parking_lots (
    lot_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    lot_name  TEXT NOT NULL UNIQUE,
    type_id   INTEGER NOT NULL REFERENCES vehicle_types(type_id),
    capacity  INTEGER NOT NULL CHECK (capacity >= 0),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))
);
CREATE TABLE IF NOT EXISTS tickets (
    ticket_id        TEXT PRIMARY KEY,
    license_plate    TEXT NOT NULL,
    type_id          INTEGER NOT NULL REFERENCES vehicle_types(type_id),
    lot_id           INTEGER REFERENCES parking_lots(lot_id),
    time_in          TEXT NOT NULL,
    status           TEXT NOT NULL DEFAULT 'parked' CHECK (status IN ('parked', 'paid')),
    checkin_staff_id INTEGER REFERENCES staff(staff_id)
);
CREATE TABLE IF NOT EXISTS payments (
    payment_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id   TEXT NOT NULL UNIQUE REFERENCES tickets(ticket_id),
    staff_id    INTEGER NOT NULL REFERENCES staff(staff_id),
    paid_at     TEXT NOT NULL,
    total_hours INTEGER NOT NULL,
    parking_fee REAL NOT NULL DEFAULT 0 CHECK (parking_fee >= 0),
    fine        REAL NOT NULL DEFAULT 0 CHECK (fine >= 0),
    amount      REAL NOT NULL CHECK (amount >= 0),
    method      TEXT NOT NULL DEFAULT 'Cash' CHECK (method IN ('Cash', 'QR', 'Card'))
);
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log (
    log_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    at       TEXT NOT NULL,
    staff_id INTEGER REFERENCES staff(staff_id) ON DELETE SET NULL,
    action   TEXT NOT NULL,
    detail   TEXT NOT NULL DEFAULT ''
);
-- a plate can only be parked once at a time
CREATE UNIQUE INDEX IF NOT EXISTS ux_tickets_plate_parked ON tickets(license_plate) WHERE status = 'parked';
CREATE INDEX IF NOT EXISTS ix_tickets_time_in ON tickets(time_in);
CREATE INDEX IF NOT EXISTS ix_payments_paid_at ON payments(paid_at);
CREATE INDEX IF NOT EXISTS ix_audit_at ON audit_log(at);

-- Lot rules live in the database, so they hold even for writes that bypass the app.
CREATE TRIGGER IF NOT EXISTS trg_ticket_lot_insert BEFORE INSERT ON tickets
WHEN NEW.status = 'parked'
BEGIN
    SELECT RAISE(ABORT, 'LOT_CLOSED')
    WHERE (SELECT is_active FROM parking_lots WHERE lot_id = NEW.lot_id) = 0;
    SELECT RAISE(ABORT, 'LOT_TYPE')
    WHERE (SELECT type_id FROM parking_lots WHERE lot_id = NEW.lot_id) <> NEW.type_id;
    SELECT RAISE(ABORT, 'LOT_FULL')
    WHERE (SELECT COUNT(*) FROM tickets WHERE lot_id = NEW.lot_id AND status = 'parked')
          >= (SELECT capacity FROM parking_lots WHERE lot_id = NEW.lot_id);
END;
CREATE TRIGGER IF NOT EXISTS trg_ticket_lot_back BEFORE UPDATE OF status ON tickets
WHEN NEW.status = 'parked' AND OLD.status <> 'parked'
BEGIN
    SELECT RAISE(ABORT, 'LOT_FULL')
    WHERE (SELECT COUNT(*) FROM tickets WHERE lot_id = NEW.lot_id AND status = 'parked')
          >= (SELECT capacity FROM parking_lots WHERE lot_id = NEW.lot_id);
END;
CREATE TRIGGER IF NOT EXISTS trg_lot_capacity BEFORE UPDATE OF capacity ON parking_lots
BEGIN
    SELECT RAISE(ABORT, 'CAPACITY_BELOW_PARKED')
    WHERE NEW.capacity < (SELECT COUNT(*) FROM tickets WHERE lot_id = NEW.lot_id AND status = 'parked');
END;
CREATE TRIGGER IF NOT EXISTS trg_lot_type BEFORE UPDATE OF type_id ON parking_lots
WHEN NEW.type_id <> OLD.type_id
BEGIN
    SELECT RAISE(ABORT, 'LOT_HAS_CARS')
    WHERE EXISTS (SELECT 1 FROM tickets WHERE lot_id = NEW.lot_id AND status = 'parked');
END;
"""


def now_str():
    return datetime.now().strftime(TIME_FMT)


class Database:
    """Base class: one short-lived connection per operation (safe for a single-file SQLite DB)."""

    def connect(self):
        conn = sqlite3.connect(DB_PATH, timeout=10)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    # ---------- settings ----------
    def settings(self):
        conn = self.connect()
        rows = dict(conn.execute("SELECT key, value FROM settings").fetchall())
        conn.close()
        return {**DEFAULT_SETTINGS, **rows}

    def setting(self, key, cast=str):
        value = self.settings().get(key, DEFAULT_SETTINGS.get(key, ""))
        try:
            return cast(value)
        except (TypeError, ValueError):
            return cast(DEFAULT_SETTINGS[key])

    def save_settings(self, values, staff_id=None, log=True):
        conn = self.connect()
        with conn:
            conn.executemany("INSERT INTO settings (key, value) VALUES (?, ?) "
                             "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                             [(k, str(v)) for k, v in values.items()])
            if log:
                self.log(conn, staff_id, "settings.update", ", ".join(f"{k}={v}" for k, v in values.items()))
        conn.close()

    # ---------- audit log ----------
    @staticmethod
    def log(conn, staff_id, action, detail=""):
        """Write one audit row inside the caller's transaction."""
        conn.execute("INSERT INTO audit_log (at, staff_id, action, detail) VALUES (?, ?, ?, ?)",
                     (now_str(), staff_id, action, detail))

    # ---------- shared lookups ----------
    def vehicle_types(self):
        conn = self.connect()
        rows = conn.execute("SELECT type_id, type_name FROM vehicle_types ORDER BY type_id").fetchall()
        conn.close()
        return rows

    def calc_fee(self, type_id, time_in, now=None):
        """Return (charged_hours, parked_minutes, fee).

        Leftover minutes above ``round_up_minutes`` count as one more hour, then every hour
        is priced by the tier in ``rates`` that covers it (hour 1, 2, 3, ...).
        """
        now = now or datetime.now()
        minutes = max(int((now - datetime.strptime(time_in, TIME_FMT)).total_seconds() // 60), 0)
        round_up = self.setting("round_up_minutes", int)
        hours = minutes // 60 + (1 if minutes % 60 > round_up else 0)
        conn = self.connect()
        rates = conn.execute("SELECT start_hour, end_hour, price_per_hour FROM rates WHERE type_id = ?",
                             (type_id,)).fetchall()
        conn.close()
        fee = 0.0
        for start, end, price in rates:
            first = max(start, 1)
            if hours >= first:
                fee += (min(hours, end) - first + 1) * price
        return hours, minutes, fee

    # ---------- schema ----------
    def init_db(self):
        Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
        conn = self.connect()
        self._migrate_legacy(conn)
        conn.executescript(SCHEMA)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        if conn.execute("SELECT COUNT(*) FROM vehicle_types").fetchone()[0] == 0:
            self._seed(conn)
        conn.commit()
        conn.close()

    @staticmethod
    def _columns(conn, table):
        return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}

    def _migrate_legacy(self, conn):
        """Upgrade a v1 database (the original class-project schema) in place."""
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if "staff" in tables and "username" not in self._columns(conn, "staff"):
            conn.execute("ALTER TABLE staff ADD COLUMN username TEXT")
            conn.execute("ALTER TABLE staff ADD COLUMN password_hash TEXT")
            conn.execute("ALTER TABLE staff ADD COLUMN must_change INTEGER NOT NULL DEFAULT 1")
            conn.execute("ALTER TABLE staff ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")
            for staff_id, in conn.execute("SELECT staff_id FROM staff").fetchall():
                user = f"user{staff_id}"
                conn.execute("UPDATE staff SET username = ?, password_hash = ? WHERE staff_id = ?",
                             (user, hash_password(user), staff_id))
            conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_staff_username ON staff(username COLLATE NOCASE)")
        if "payments" in tables and "method" not in self._columns(conn, "payments"):
            conn.execute("ALTER TABLE payments ADD COLUMN parking_fee REAL NOT NULL DEFAULT 0")
            conn.execute("ALTER TABLE payments ADD COLUMN fine REAL NOT NULL DEFAULT 0")
            conn.execute("ALTER TABLE payments ADD COLUMN method TEXT NOT NULL DEFAULT 'Cash'")
            conn.execute("UPDATE payments SET parking_fee = amount")
        conn.commit()

    @staticmethod
    def _seed(conn):
        conn.executemany("INSERT INTO vehicle_types VALUES (?, ?)", [(1, "Car"), (2, "Motorcycle")])
        conn.executemany("INSERT INTO rates (type_id, start_hour, end_hour, price_per_hour) VALUES (?, ?, ?, ?)",
                         [(1, 0, 3, 0), (1, 4, 6, 50), (1, 7, 99, 100),
                          (2, 0, 3, 0), (2, 4, 6, 20), (2, 7, 99, 50)])
        conn.executemany("INSERT INTO staff (username, staff_name, role, password_hash) VALUES (?, ?, ?, ?)",
                         [("admin", "Administrator", "Manager", hash_password("admin")),
                          ("cashier", "Front Desk", "Cashier", hash_password("cashier"))])
        conn.executemany("INSERT INTO parking_lots (lot_name, type_id, capacity) VALUES (?, ?, ?)",
                         [("Lot A", 1, 20), ("Lot B", 1, 12), ("Lot M", 2, 15)])


def backup_db(keep=None, label=None):
    """Copy the database to data/backups. Daily backups are pruned to the newest ``keep`` files."""
    if not os.path.exists(DB_PATH):
        return None
    folder = Path(DB_PATH).parent / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    name = f"parking_{label}.db" if label else f"parking_{datetime.now():%Y%m%d}.db"
    target = folder / name
    if label or not target.exists():
        src = sqlite3.connect(DB_PATH)
        dst = sqlite3.connect(target)
        with dst:
            src.backup(dst)   # consistent copy even while the app has the file open
        src.close()
        dst.close()
    keep = keep or Database().setting("backup_keep_days", int)
    daily = sorted(p for p in folder.glob("parking_*.db") if p.stem[8:].isdigit() and len(p.stem) == 16)
    for old in daily[:-keep]:
        old.unlink()
    return str(target)


def restore_db(path):
    """Replace the live database with a backup file (a safety copy of the current DB is made first)."""
    backup_db(label=f"before_restore_{datetime.now():%Y%m%d_%H%M%S}")
    shutil.copy2(path, DB_PATH)
