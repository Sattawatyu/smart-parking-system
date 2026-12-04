"""Data access: one class per table / feature. All SQL in the app lives in this file."""
from datetime import datetime, timedelta

from .db import TIME_FMT, Database, now_str
from .security import hash_password, verify_password


class LotFullError(ValueError):
    pass


def like(keyword):
    return f"%{keyword.strip()}%"


def normalize_plate(text):
    return " ".join(text.split()).upper()


# ---------------------------------------------------------------- lots
class LotStore(Database):
    def insert(self, name, type_id, capacity, active, staff_id=None):
        conn = self.connect()
        with conn:
            conn.execute("INSERT INTO parking_lots (lot_name, type_id, capacity, is_active) VALUES (?, ?, ?, ?)",
                         (name, type_id, capacity, active))
            self.log(conn, staff_id, "lot.add", f"{name} capacity={capacity}")
        conn.close()

    def update(self, lot_id, name, type_id, capacity, active, staff_id=None):
        conn = self.connect()
        with conn:
            conn.execute("UPDATE parking_lots SET lot_name = ?, type_id = ?, capacity = ?, is_active = ? WHERE lot_id = ?",
                         (name, type_id, capacity, active, lot_id))
            self.log(conn, staff_id, "lot.edit", f"#{lot_id} {name} capacity={capacity} active={active}")
        conn.close()

    def set_active(self, lot_id, active, staff_id=None):
        conn = self.connect()
        with conn:
            conn.execute("UPDATE parking_lots SET is_active = ? WHERE lot_id = ?", (active, lot_id))
            self.log(conn, staff_id, "lot.open" if active else "lot.close", f"#{lot_id}")
        conn.close()

    def delete(self, lot_id, staff_id=None):
        conn = self.connect()
        with conn:
            conn.execute("DELETE FROM parking_lots WHERE lot_id = ?", (lot_id,))
            self.log(conn, staff_id, "lot.delete", f"#{lot_id}")
        conn.close()

    def select(self, keyword=""):
        """(lot_id, name, type, capacity, parked, free, state)"""
        conn = self.connect()
        rows = conn.execute("""
            SELECT l.lot_id, l.lot_name, v.type_name, l.capacity,
                   COUNT(t.ticket_id) AS parked,
                   l.capacity - COUNT(t.ticket_id) AS free,
                   CASE WHEN l.is_active = 0 THEN 'Closed'
                        WHEN COUNT(t.ticket_id) >= l.capacity THEN 'Full'
                        ELSE 'Open' END
            FROM parking_lots l
            JOIN vehicle_types v ON l.type_id = v.type_id
            LEFT JOIN tickets t ON t.lot_id = l.lot_id AND t.status = 'parked'
            WHERE l.lot_name LIKE ? OR v.type_name LIKE ?
            GROUP BY l.lot_id
            ORDER BY l.lot_name""", (like(keyword), like(keyword))).fetchall()
        conn.close()
        return rows

    def get(self, lot_id):
        """(lot_id, name, type, capacity, is_active, parked) or None"""
        conn = self.connect()
        row = conn.execute("""
            SELECT l.lot_id, l.lot_name, v.type_name, l.capacity, l.is_active, COUNT(t.ticket_id)
            FROM parking_lots l
            JOIN vehicle_types v ON l.type_id = v.type_id
            LEFT JOIN tickets t ON t.lot_id = l.lot_id AND t.status = 'parked'
            WHERE l.lot_id = ? GROUP BY l.lot_id""", (lot_id,)).fetchone()
        conn.close()
        return row

    def cars(self, lot_id):
        conn = self.connect()
        rows = conn.execute("""
            SELECT ticket_id, license_plate, time_in, type_id FROM tickets
            WHERE lot_id = ? AND status = 'parked' ORDER BY time_in""", (lot_id,)).fetchall()
        conn.close()
        return rows


# ---------------------------------------------------------------- rates & vehicle types
class RateStore(Database):
    def insert(self, type_id, start, end, price, staff_id=None):
        self._check_overlap(type_id, start, end)
        conn = self.connect()
        with conn:
            conn.execute("INSERT INTO rates (type_id, start_hour, end_hour, price_per_hour) VALUES (?, ?, ?, ?)",
                         (type_id, start, end, price))
            self.log(conn, staff_id, "rate.add", f"type={type_id} hours {start}-{end} @ {price}")
        conn.close()

    def update(self, rate_id, type_id, start, end, price, staff_id=None):
        self._check_overlap(type_id, start, end, rate_id)
        conn = self.connect()
        with conn:
            conn.execute("UPDATE rates SET type_id = ?, start_hour = ?, end_hour = ?, price_per_hour = ? WHERE rate_id = ?",
                         (type_id, start, end, price, rate_id))
            self.log(conn, staff_id, "rate.edit", f"#{rate_id} type={type_id} hours {start}-{end} @ {price}")
        conn.close()

    def delete(self, rate_id, staff_id=None):
        conn = self.connect()
        with conn:
            conn.execute("DELETE FROM rates WHERE rate_id = ?", (rate_id,))
            self.log(conn, staff_id, "rate.delete", f"#{rate_id}")
        conn.close()

    def select(self, keyword=""):
        conn = self.connect()
        rows = conn.execute("""
            SELECT r.rate_id, v.type_name, r.start_hour, r.end_hour, r.price_per_hour
            FROM rates r JOIN vehicle_types v ON r.type_id = v.type_id
            WHERE v.type_name LIKE ?
            ORDER BY r.type_id, r.start_hour""", (like(keyword),)).fetchall()
        conn.close()
        return rows

    def overlaps(self, type_id, start, end, rate_id=None):
        conn = self.connect()
        row = conn.execute("""
            SELECT start_hour, end_hour FROM rates
            WHERE type_id = ? AND rate_id IS NOT ? AND start_hour <= ? AND end_hour >= ?""",
            (type_id, rate_id, end, start)).fetchone()
        conn.close()
        return row

    def _check_overlap(self, type_id, start, end, rate_id=None):
        hit = self.overlaps(type_id, start, end, rate_id)
        if hit:
            raise ValueError(f"Hours overlap the existing band {hit[0]}-{hit[1]}")

    def insert_type(self, name, staff_id=None):
        conn = self.connect()
        with conn:
            conn.execute("INSERT INTO vehicle_types (type_name) VALUES (?)", (name,))
            self.log(conn, staff_id, "type.add", name)
        conn.close()

    def delete_type(self, type_id, staff_id=None):
        conn = self.connect()
        with conn:
            conn.execute("DELETE FROM vehicle_types WHERE type_id = ?", (type_id,))
            self.log(conn, staff_id, "type.delete", f"#{type_id}")
        conn.close()

    def quote(self, type_id, minutes):
        """Fee for a stay of ``minutes`` (used by the rate preview)."""
        time_in = (datetime.now() - timedelta(minutes=minutes)).strftime(TIME_FMT)
        return self.calc_fee(type_id, time_in)


# ---------------------------------------------------------------- tickets (check-in)
class TicketStore(Database):
    def insert(self, plate, type_id, staff_id):
        """Create a ticket in the emptiest open lot. Returns (ticket_id, lot_name, time_in)."""
        lot = self.find_free_lot(type_id)
        if lot is None:
            raise LotFullError("All lots for this vehicle type are full")
        conn = self.connect()
        with conn:
            prefix = datetime.now().strftime("%y%m%d")
            # MAX, not COUNT: deleting a ticket must never make the next number collide
            last = conn.execute("SELECT MAX(CAST(substr(ticket_id, 8) AS INTEGER)) FROM tickets WHERE ticket_id LIKE ?",
                                (prefix + "-%",)).fetchone()[0]
            ticket_id = f"{prefix}-{(last or 0) + 1:03d}"
            time_in = now_str()
            conn.execute("INSERT INTO tickets (ticket_id, license_plate, type_id, lot_id, time_in, status, checkin_staff_id) "
                         "VALUES (?, ?, ?, ?, ?, 'parked', ?)", (ticket_id, plate, type_id, lot[0], time_in, staff_id))
        conn.close()
        return ticket_id, lot[1], time_in

    def update_plate(self, ticket_id, plate, staff_id=None):
        conn = self.connect()
        with conn:
            old = conn.execute("SELECT license_plate FROM tickets WHERE ticket_id = ?", (ticket_id,)).fetchone()
            conn.execute("UPDATE tickets SET license_plate = ? WHERE ticket_id = ?", (plate, ticket_id))
            self.log(conn, staff_id, "ticket.edit_plate", f"{ticket_id}: {old[0] if old else '?'} -> {plate}")
        conn.close()

    def void(self, ticket_id, staff_id=None):
        """Delete a ticket entered by mistake. Paid tickets are protected by the payments FK."""
        conn = self.connect()
        with conn:
            row = conn.execute("SELECT license_plate FROM tickets WHERE ticket_id = ?", (ticket_id,)).fetchone()
            conn.execute("DELETE FROM tickets WHERE ticket_id = ?", (ticket_id,))
            self.log(conn, staff_id, "ticket.void", f"{ticket_id} {row[0] if row else ''}")
        conn.close()

    def select(self, keyword="", parked_only=True):
        """(ticket_id, plate, lot, type, time_in, state)"""
        sql = """
            SELECT t.ticket_id, t.license_plate, COALESCE(l.lot_name, '-'), v.type_name, t.time_in,
                   CASE t.status WHEN 'parked' THEN 'Parked' ELSE 'Exited' END
            FROM tickets t
            JOIN vehicle_types v ON t.type_id = v.type_id
            LEFT JOIN parking_lots l ON t.lot_id = l.lot_id
            WHERE (t.license_plate LIKE ? OR t.ticket_id LIKE ?)"""
        if parked_only:
            sql += " AND t.status = 'parked'"
        conn = self.connect()
        rows = conn.execute(sql + " ORDER BY t.time_in DESC LIMIT 500", (like(keyword), like(keyword))).fetchall()
        conn.close()
        return rows

    def find_free_lot(self, type_id):
        """(lot_id, name, free, capacity) of the open lot with most space, or None."""
        conn = self.connect()
        row = conn.execute("""
            SELECT l.lot_id, l.lot_name, l.capacity - COUNT(t.ticket_id) AS free, l.capacity
            FROM parking_lots l
            LEFT JOIN tickets t ON t.lot_id = l.lot_id AND t.status = 'parked'
            WHERE l.type_id = ? AND l.is_active = 1
            GROUP BY l.lot_id
            HAVING free > 0
            ORDER BY free DESC, l.lot_name LIMIT 1""", (type_id,)).fetchone()
        conn.close()
        return row


# ---------------------------------------------------------------- payments (check-out)
class PaymentStore(Database):
    METHODS = ("Cash", "QR", "Card")

    def charge(self, ticket_id, staff_id, hours, parking_fee, fine=0.0, method="Cash"):
        """Take payment and release the space in one transaction. Returns payment_id."""
        if method not in self.METHODS:
            raise ValueError("Unknown payment method")
        if parking_fee < 0 or fine < 0:
            raise ValueError("Amounts cannot be negative")
        conn = self.connect()
        with conn:
            cur = conn.execute("""INSERT INTO payments
                                  (ticket_id, staff_id, paid_at, total_hours, parking_fee, fine, amount, method)
                                  VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                               (ticket_id, staff_id, now_str(), hours, parking_fee, fine, parking_fee + fine, method))
            changed = conn.execute("UPDATE tickets SET status = 'paid' WHERE ticket_id = ? AND status = 'parked'",
                                   (ticket_id,)).rowcount
            if changed != 1:
                raise ValueError("This ticket is not parked any more")
            if fine:
                self.log(conn, staff_id, "payment.lost_ticket", f"{ticket_id} fine={fine:g}")
        payment_id = cur.lastrowid
        conn.close()
        return payment_id

    def update_amount(self, payment_id, amount, staff_id=None):
        if amount < 0:
            raise ValueError("Amount cannot be negative")
        conn = self.connect()
        with conn:
            old = conn.execute("SELECT amount, fine FROM payments WHERE payment_id = ?", (payment_id,)).fetchone()
            if old is None:
                raise ValueError("Payment not found")
            conn.execute("UPDATE payments SET amount = ?, parking_fee = MAX(? - fine, 0) WHERE payment_id = ?",
                         (amount, amount, payment_id))
            self.log(conn, staff_id, "payment.edit_amount", f"#{payment_id}: {old[0]:g} -> {amount:g}")
        conn.close()

    def void(self, payment_id, ticket_id, staff_id=None):
        """Cancel a payment: the car is back to 'parked' (the trigger checks the lot still has room)."""
        conn = self.connect()
        with conn:
            conn.execute("DELETE FROM payments WHERE payment_id = ?", (payment_id,))
            conn.execute("UPDATE tickets SET status = 'parked' WHERE ticket_id = ?", (ticket_id,))
            self.log(conn, staff_id, "payment.void", f"#{payment_id} ticket {ticket_id}")
        conn.close()

    def parked(self):
        """(ticket_id, plate, lot, type, time_in, type_id)"""
        conn = self.connect()
        rows = conn.execute("""
            SELECT t.ticket_id, t.license_plate, COALESCE(l.lot_name, '-'), v.type_name, t.time_in, t.type_id
            FROM tickets t
            JOIN vehicle_types v ON t.type_id = v.type_id
            LEFT JOIN parking_lots l ON t.lot_id = l.lot_id
            WHERE t.status = 'parked' ORDER BY t.time_in""").fetchall()
        conn.close()
        return rows

    def select(self, keyword=""):
        """(payment_id, ticket_id, plate, paid_at, hours, amount, method, staff)"""
        conn = self.connect()
        rows = conn.execute("""
            SELECT p.payment_id, p.ticket_id, t.license_plate, p.paid_at, p.total_hours, p.amount, p.method, s.staff_name
            FROM payments p
            JOIN tickets t ON p.ticket_id = t.ticket_id
            JOIN staff s ON p.staff_id = s.staff_id
            WHERE t.license_plate LIKE ? OR p.ticket_id LIKE ?
            ORDER BY p.paid_at DESC LIMIT 300""", (like(keyword), like(keyword))).fetchall()
        conn.close()
        return rows

    def receipt_data(self, payment_id):
        conn = self.connect()
        row = conn.execute("""
            SELECT p.ticket_id, t.license_plate, v.type_name, COALESCE(l.lot_name, '-'), t.time_in, p.paid_at,
                   p.total_hours, p.parking_fee, p.fine, p.amount, p.method, s.staff_name, p.payment_id
            FROM payments p
            JOIN tickets t ON p.ticket_id = t.ticket_id
            JOIN vehicle_types v ON t.type_id = v.type_id
            LEFT JOIN parking_lots l ON t.lot_id = l.lot_id
            JOIN staff s ON p.staff_id = s.staff_id
            WHERE p.payment_id = ?""", (payment_id,)).fetchone()
        conn.close()
        return row


# ---------------------------------------------------------------- staff & login
class StaffStore(Database):
    def authenticate(self, username, password):
        """(staff_id, name, role, must_change) if the login is valid, else None."""
        conn = self.connect()
        row = conn.execute("""SELECT staff_id, staff_name, role, must_change, password_hash FROM staff
                              WHERE username = ? AND is_active = 1""", (username.strip(),)).fetchone()
        ok = bool(row) and verify_password(password, row[4])
        with conn:
            self.log(conn, row[0] if row else None, "login.ok" if ok else "login.failed", username.strip())
        conn.close()
        return row[:4] if ok else None

    def insert(self, username, name, role, password, staff_id=None):
        conn = self.connect()
        with conn:
            conn.execute("INSERT INTO staff (username, staff_name, role, password_hash, must_change) VALUES (?, ?, ?, ?, 1)",
                         (username, name, role, hash_password(password)))
            self.log(conn, staff_id, "staff.add", f"{username} ({role})")
        conn.close()

    def update(self, target_id, username, name, role, active, staff_id=None):
        conn = self.connect()
        with conn:
            conn.execute("UPDATE staff SET username = ?, staff_name = ?, role = ?, is_active = ? WHERE staff_id = ?",
                         (username, name, role, active, target_id))
            self.log(conn, staff_id, "staff.edit", f"#{target_id} {username} {role} active={active}")
        conn.close()

    def set_password(self, target_id, password, must_change=False, staff_id=None):
        if len(password) < 6:
            raise ValueError("Password must be at least 6 characters")
        conn = self.connect()
        with conn:
            conn.execute("UPDATE staff SET password_hash = ?, must_change = ? WHERE staff_id = ?",
                         (hash_password(password), int(must_change), target_id))
            self.log(conn, staff_id, "staff.reset_password" if must_change else "staff.change_password", f"#{target_id}")
        conn.close()

    def set_status(self, staff_id, status):
        conn = self.connect()
        with conn:
            conn.execute("UPDATE staff SET work_status = ? WHERE staff_id = ?", (status, staff_id))
        conn.close()

    def set_all_offline(self):
        conn = self.connect()
        with conn:
            conn.execute("UPDATE staff SET work_status = 'Offline' WHERE work_status <> 'Offline'")
        conn.close()

    def delete(self, target_id, staff_id=None):
        conn = self.connect()
        with conn:
            conn.execute("DELETE FROM staff WHERE staff_id = ?", (target_id,))
            self.log(conn, staff_id, "staff.delete", f"#{target_id}")
        conn.close()

    def select(self, keyword=""):
        """(staff_id, username, name, role, active, status)"""
        conn = self.connect()
        rows = conn.execute("""
            SELECT staff_id, username, staff_name, role, CASE is_active WHEN 1 THEN 'Yes' ELSE 'No' END, work_status
            FROM staff WHERE staff_name LIKE ? OR username LIKE ? ORDER BY staff_id""",
            (like(keyword), like(keyword))).fetchall()
        conn.close()
        return rows


# ---------------------------------------------------------------- dashboard
class DashboardStore(Database):
    def lot_summary(self):
        """(type, capacity, parked) per vehicle type, open lots only"""
        conn = self.connect()
        rows = conn.execute("""
            SELECT v.type_name,
                   (SELECT COALESCE(SUM(capacity), 0) FROM parking_lots l WHERE l.type_id = v.type_id AND l.is_active = 1),
                   (SELECT COUNT(*) FROM tickets t JOIN parking_lots l ON t.lot_id = l.lot_id
                     WHERE l.type_id = v.type_id AND l.is_active = 1 AND t.status = 'parked')
            FROM vehicle_types v ORDER BY v.type_id""").fetchall()
        conn.close()
        return rows

    def today_stats(self):
        today = datetime.now().strftime("%Y-%m-%d") + "%"
        conn = self.connect()
        cars_in = conn.execute("SELECT COUNT(*) FROM tickets WHERE time_in LIKE ?", (today,)).fetchone()[0]
        income = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM payments WHERE paid_at LIKE ?", (today,)).fetchone()[0]
        conn.close()
        return cars_in, income

    def lot_map(self):
        conn = self.connect()
        rows = conn.execute("""
            SELECT l.lot_id, l.lot_name, v.type_name, l.capacity, l.is_active, COUNT(t.ticket_id)
            FROM parking_lots l
            JOIN vehicle_types v ON l.type_id = v.type_id
            LEFT JOIN tickets t ON t.lot_id = l.lot_id AND t.status = 'parked'
            GROUP BY l.lot_id ORDER BY l.lot_name""").fetchall()
        conn.close()
        return rows

    def overstays(self):
        """Cars parked longer than the ``overstay_hours`` setting: (ticket, plate, lot, time_in)."""
        limit = (datetime.now() - timedelta(hours=self.setting("overstay_hours", float))).strftime(TIME_FMT)
        conn = self.connect()
        rows = conn.execute("""
            SELECT t.ticket_id, t.license_plate, COALESCE(l.lot_name, '-'), t.time_in
            FROM tickets t LEFT JOIN parking_lots l ON t.lot_id = l.lot_id
            WHERE t.status = 'parked' AND t.time_in < ? ORDER BY t.time_in""", (limit,)).fetchall()
        conn.close()
        return rows


# ---------------------------------------------------------------- reports
class ReportStore(Database):
    def by_day(self, since):
        conn = self.connect()
        rows = conn.execute("""
            SELECT substr(paid_at, 1, 10) AS day, COUNT(*), SUM(amount), AVG(total_hours), SUM(fine)
            FROM payments WHERE paid_at >= ?
            GROUP BY day ORDER BY day DESC""", (since,)).fetchall()
        conn.close()
        return rows

    def by_type(self, since):
        conn = self.connect()
        rows = conn.execute("""
            SELECT v.type_name, COUNT(*), SUM(p.amount)
            FROM payments p
            JOIN tickets t ON p.ticket_id = t.ticket_id
            JOIN vehicle_types v ON t.type_id = v.type_id
            WHERE p.paid_at >= ?
            GROUP BY v.type_id ORDER BY SUM(p.amount) DESC""", (since,)).fetchall()
        conn.close()
        return rows

    def by_staff(self, since):
        """Shift totals per cashier and method: (staff, count, cash, qr, card, total)"""
        conn = self.connect()
        rows = conn.execute("""
            SELECT s.staff_name, COUNT(*),
                   SUM(CASE p.method WHEN 'Cash' THEN p.amount ELSE 0 END),
                   SUM(CASE p.method WHEN 'QR' THEN p.amount ELSE 0 END),
                   SUM(CASE p.method WHEN 'Card' THEN p.amount ELSE 0 END),
                   SUM(p.amount)
            FROM payments p JOIN staff s ON p.staff_id = s.staff_id
            WHERE p.paid_at >= ?
            GROUP BY s.staff_id ORDER BY SUM(p.amount) DESC""", (since,)).fetchall()
        conn.close()
        return rows

    def payment_rows(self, since):
        conn = self.connect()
        rows = conn.execute("""
            SELECT p.payment_id, p.ticket_id, t.license_plate, v.type_name, t.time_in, p.paid_at,
                   p.total_hours, p.parking_fee, p.fine, p.amount, p.method, s.staff_name
            FROM payments p
            JOIN tickets t ON p.ticket_id = t.ticket_id
            JOIN vehicle_types v ON t.type_id = v.type_id
            JOIN staff s ON p.staff_id = s.staff_id
            WHERE p.paid_at >= ? ORDER BY p.paid_at""", (since,)).fetchall()
        conn.close()
        return rows


# ---------------------------------------------------------------- audit log
class AuditStore(Database):
    def select(self, keyword="", limit=500):
        conn = self.connect()
        rows = conn.execute("""
            SELECT a.at, COALESCE(s.username, '-'), a.action, a.detail
            FROM audit_log a LEFT JOIN staff s ON a.staff_id = s.staff_id
            WHERE a.action LIKE ? OR a.detail LIKE ? OR s.username LIKE ?
            ORDER BY a.log_id DESC LIMIT ?""", (like(keyword), like(keyword), like(keyword), limit)).fetchall()
        conn.close()
        return rows
