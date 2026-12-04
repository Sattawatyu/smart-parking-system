"""Entry tickets and receipts as 80 mm HTML pages (any browser can print them to a receipt printer)."""
import html
import io
import webbrowser
from datetime import datetime
from pathlib import Path

from . import db
from .db import TIME_FMT, Database

STYLE = """
@page{size:80mm auto;margin:0}
body{margin:0;background:#E2E8F0;font-family:'Segoe UI',Tahoma,sans-serif;color:#0F172A}
.paper{width:80mm;margin:32px auto;background:#fff;box-shadow:0 12px 30px rgba(15,23,42,.18);border-radius:10px;overflow:hidden}
.head{background:#0B1220;color:#fff;padding:16px 18px;display:flex;align-items:center;gap:12px}
.logo{width:40px;height:40px;border-radius:10px;background:#4F46E5;font:700 24px/40px 'Segoe UI';text-align:center}
.head b{display:block;font-size:17px}.head small{color:#94A3B8;font-size:11px;letter-spacing:2px}
.addr{font-size:10px;color:#94A3B8}
.body{padding:14px 18px 18px}
.row{display:flex;justify-content:space-between;font-size:13px;margin:6px 0}.row span:first-child{color:#64748B}
.row span:last-child{font-weight:600}
.big{margin:14px 0;border-radius:12px;padding:10px;text-align:center}
.big small{display:block;font-size:12px}.big b{font-size:40px;line-height:1.1;letter-spacing:1px}
.slot{background:#EEF2FF;color:#4F46E5}.total{background:#DCFCE7;color:#16A34A}.total b{font-size:34px}
.plate{border:2px solid #0F172A;border-radius:8px;text-align:center;font-size:22px;font-weight:700;padding:4px;margin:10px 0}
.cut{border-top:2px dashed #CBD5E1;margin:14px -18px}
table{width:100%;border-collapse:collapse;font-size:12px}td{padding:4px 0;border-bottom:1px solid #F1F5F9}
td:last-child{text-align:right}
.note{font-size:11px;color:#64748B;margin-top:6px}
.warn{background:#FEE2E2;color:#DC2626;text-align:center;font-weight:700;border-radius:8px;padding:8px;margin-top:12px;font-size:13px}
.thanks{text-align:center;color:#64748B;font-size:12px;margin-top:12px}
.no{text-align:center;font-size:12px;color:#64748B}.no b{display:block;color:#0F172A;font-size:18px;letter-spacing:1px}
.qr{text-align:center;margin-top:8px}.qr svg{width:120px;height:120px}
button{display:block;margin:0 auto 32px;padding:10px 28px;border:0;border-radius:8px;background:#4F46E5;color:#fff;
font:700 15px 'Segoe UI';cursor:pointer}
@media print{body{background:#fff}.paper{margin:0;box-shadow:none;border-radius:0}button{display:none}}"""

e = html.escape


def qr_svg(text):
    """Inline SVG QR code (no image files needed). Returns '' if the qrcode package is missing."""
    try:
        import qrcode
        import qrcode.image.svg
    except ImportError:
        return ""
    buf = io.BytesIO()
    qrcode.make(text, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=1).save(buf)
    svg = buf.getvalue().decode()
    return svg[svg.find("<svg"):]


def _page(filename, title, body, open_browser=True):
    s = Database().settings()
    folder = Path(db.DB_PATH).parent / "prints"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / filename
    addr = e(s["site_address"]) + (f"<br>Tax ID {e(s['tax_id'])}" if s["tax_id"] else "")
    path.write_text(
        f'<!doctype html><html><head><meta charset="UTF-8"><title>{title}</title><style>{STYLE}</style></head><body>'
        f'<div class="paper"><div class="head"><div class="logo">P</div><div><b>{e(s["site_name"])}</b>'
        f'<small>{title}</small><div class="addr">{addr}</div></div></div><div class="body">{body}</div></div>'
        f'<button onclick="window.print()">Print</button></body></html>', encoding="utf-8")
    if open_browser:
        webbrowser.open(path.as_uri())
    return str(path)


def entry_ticket(ticket_id, plate, type_name, lot_name, time_in, open_browser=True):
    database = Database()
    s = database.settings()
    conn = database.connect()
    rates = conn.execute("""SELECT r.start_hour, r.end_hour, r.price_per_hour FROM rates r
                            JOIN vehicle_types v ON r.type_id = v.type_id WHERE v.type_name = ? ORDER BY r.start_hour""",
                         (type_name,)).fetchall()
    conn.close()
    cur = e(s["currency"])
    rate_rows = "".join(f"<tr><td>Hour {max(a, 1)}{'+' if b >= 99 else f'-{b}'}</td>"
                        f"<td>{'Free' if p == 0 else f'{p:g} {cur}/h'}</td></tr>" for a, b, p in rates)
    fine = float(s["lost_ticket_fine"])
    return _page("entry_ticket.html", "ENTRY TICKET", f"""
        <div class="no">Ticket no.<b>{e(ticket_id)}</b></div>
        <div class="plate">{e(plate)}</div>
        <div class="row"><span>Vehicle</span><span>{e(type_name)}</span></div>
        <div class="row"><span>Time in</span><span>{time_in}</span></div>
        <div class="big slot"><small>Park in</small><b>{e(lot_name)}</b><small>any free space in this lot</small></div>
        <div class="qr">{qr_svg(ticket_id)}</div>
        <div class="cut"></div>
        <table>{rate_rows}</table>
        <div class="note">* Leftover time over {s['round_up_minutes']} minutes counts as a full hour.</div>
        <div class="warn">Keep this ticket &middot; lost ticket fee {fine:,.0f} {cur}</div>""", open_browser)


def receipt(payment_row, cash=None, open_browser=True):
    """``payment_row`` comes from PaymentStore.receipt_data()."""
    (ticket_id, plate, type_name, lot_name, time_in, time_out, hours, fee, fine, amount, method, staff,
     payment_id) = payment_row
    cur = e(Database().setting("currency"))
    minutes = int((datetime.strptime(time_out, TIME_FMT) - datetime.strptime(time_in, TIME_FMT)).total_seconds() // 60)
    cash_rows = ""
    if cash is not None and method == "Cash":
        cash_rows = (f'<div class="row"><span>Cash received</span><span>{cash:,.2f} {cur}</span></div>'
                     f'<div class="row"><span>Change</span><span>{cash - amount:,.2f} {cur}</span></div>')
    fine_row = f'<div class="row"><span>Lost ticket fee</span><span>{fine:,.2f} {cur}</span></div>' if fine else ""
    return _page(f"receipt_{payment_id}.html", "RECEIPT", f"""
        <div class="no">Receipt #{payment_id} &middot; ticket<b>{e(ticket_id)}</b></div>
        <div class="plate">{e(plate)}</div>
        <div class="row"><span>Vehicle</span><span>{e(type_name)}</span></div>
        <div class="row"><span>Lot</span><span>{e(lot_name)}</span></div>
        <div class="row"><span>Time in</span><span>{time_in}</span></div>
        <div class="row"><span>Time out</span><span>{time_out}</span></div>
        <div class="cut"></div>
        <div class="row"><span>Duration</span><span>{minutes // 60} h {minutes % 60} min</span></div>
        <div class="row"><span>Charged</span><span>{hours} h</span></div>
        <div class="row"><span>Parking fee</span><span>{fee:,.2f} {cur}</span></div>
        {fine_row}
        <div class="big total"><small>Total paid ({e(method)})</small><b>{amount:,.2f} {cur}</b></div>
        {cash_rows}
        <div class="row"><span>Cashier</span><span>{e(staff)}</span></div>
        <div class="thanks">{e(Database().setting("receipt_footer"))}</div>""", open_browser)
