"""English / Thai interface.

The code is written in English. When Thai is on, every text shown by a label, button, check box,
entry placeholder, table heading or message box goes through :func:`t`: exact strings come from
``TH``, strings with numbers or names in them are matched by the patterns in ``TH_PATTERNS``.
Data (plates, lot names, payment methods kept in the database) is not translated.
"""
import re

LANGS = {"en": "English", "th": "ภาษาไทย"}
_lang = "en"


def lang():
    return _lang


def set_lang(code):
    global _lang
    _lang = code if code in LANGS else "en"


TH = {
    # menu & frame
    "Overview": "ภาพรวม", "Check-in": "รถเข้า", "Check-out": "รถออก / ชำระเงิน", "AI assistant": "ผู้ช่วย AI",
    "Parking lots": "ลานจอด", "Rates": "อัตราค่าจอด", "Staff": "พนักงาน", "Reports": "รายงาน",
    "Activity log": "บันทึกกิจกรรม", "Settings": "ตั้งค่า",
    "Username": "ชื่อผู้ใช้", "Password": "รหัสผ่าน", "Wrong username or password": "ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง",
    "Entry & exit · live occupancy\nfees · receipts · reports": "รถเข้า-ออก · ที่ว่างแบบสด\nค่าจอด · ใบเสร็จ · รายงาน",
    "Sign in": "เข้าสู่ระบบ", "Start your shift": "เริ่มกะการทำงาน", "Sign in  →": "เข้าสู่ระบบ  →",
    "Sign out": "ออกจากระบบ", "Change password": "เปลี่ยนรหัสผ่าน", "F1-F10 switch pages": "F1-F10 สลับหน้า",
    "Manager": "ผู้จัดการ", "Cashier": "แคชเชียร์", "Online": "ออนไลน์", "Offline": "ออฟไลน์",
    # dialogs
    "Close": "ปิด", "New password": "รหัสผ่านใหม่", "Repeat new password": "ยืนยันรหัสผ่านใหม่", "Closed": "ปิด",
    "Go to check-out": "ไปหน้ารถออก", "Ticket": "ตั๋ว", "Plate": "ทะเบียน", "Time in": "เวลาเข้า",
    "Fee so far": "ค่าจอดถึงตอนนี้", "Full": "เต็ม", "Close this lot": "ปิดลานนี้", "Open this lot": "เปิดลานนี้",
    "Save password": "บันทึกรหัสผ่าน", "The two passwords do not match": "รหัสผ่านทั้งสองช่องไม่ตรงกัน",
    "Please choose a less obvious password": "กรุณาตั้งรหัสผ่านที่เดายากกว่านี้", "Payment received": "ได้รับเงินแล้ว",
    "Cancel": "ยกเลิก", "Cars parked here": "รถที่จอดอยู่ในลานนี้", "Scan to pay": "สแกนเพื่อชำระเงิน",
    "Set a new password": "ตั้งรหัสผ่านใหม่", "Your account still uses a temporary password.":
        "บัญชีนี้ยังใช้รหัสผ่านชั่วคราวอยู่", "At least 6 characters.": "อย่างน้อย 6 ตัวอักษร",
    "Please confirm": "โปรดยืนยัน", "Done": "เรียบร้อย",
    "That lot is full right now.": "ลานนี้เต็มแล้ว", "That lot is closed.": "ลานนี้ปิดอยู่",
    "That lot does not take this vehicle type.": "ลานนี้ไม่รับรถประเภทนี้",
    "Capacity cannot go below the number of cars parked there now.": "ความจุต้องไม่น้อยกว่าจำนวนรถที่จอดอยู่ตอนนี้",
    "The vehicle type cannot change while cars are parked in the lot.": "เปลี่ยนประเภทรถไม่ได้ขณะที่ยังมีรถจอดอยู่",
    "It is still used by other records (history is kept). Deactivate it instead.":
        "ยังมีข้อมูลอื่นอ้างถึงอยู่ (ประวัติต้องเก็บไว้) ให้ปิดการใช้งานแทน",
    "That name or value already exists.": "ชื่อหรือค่านี้มีอยู่แล้ว",
    # activity
    "Every sensitive action is recorded with time and user · orange = worth a look":
        "ทุกการกระทำสำคัญถูกบันทึกพร้อมเวลาและผู้ใช้ · สีส้ม = ควรตรวจสอบ",
    "Filter by user, action or detail (e.g. void, login.failed, 2412)...": "กรองตามผู้ใช้ การกระทำ หรือรายละเอียด...",
    "Detail": "รายละเอียด", "Time": "เวลา", "User": "ผู้ใช้", "Action": "การกระทำ",
    # assistant
    "How many spaces are free?": "ตอนนี้ว่างกี่ที่?", "Where is the car AB 1234?": "รถ AB 1234 จอดอยู่ไหน?",
    "Fee for a car parked 5.5 hours?": "รถยนต์จอด 5.5 ชั่วโมง ค่าจอดเท่าไหร่?",
    "Any cars over the overstay limit?": "มีรถจอดเกินเวลาไหม?",
    "How much did we make this week, by cashier?": "สัปดาห์นี้รายได้เท่าไหร่ แยกตามแคชเชียร์",
    "Which lot is fullest right now?": "ลานไหนเต็มที่สุดตอนนี้?",
    "Any voids or amount corrections today?": "วันนี้มียกเลิกหรือแก้ยอดเงินไหม?",
    "Car vs motorcycle revenue, 30 days": "รายได้รถยนต์ vs มอเตอร์ไซค์ 30 วัน",
    "Ask about cars, fees, free spaces, revenue...": "ถามเรื่องรถ ค่าจอด ที่ว่าง รายได้...",
    "Send  ➤": "ส่ง  ➤", "New chat": "แชตใหม่",
    # check-in
    "Type the plate and press Enter · the system picks the lot with the most free space":
        "พิมพ์ทะเบียนแล้วกด Enter · ระบบเลือกลานที่ว่างมากที่สุดให้",
    "New entry": "รถเข้าใหม่", "License plate": "ทะเบียนรถ", "Vehicle type": "ประเภทรถ",
    "Check in + print ticket": "รับรถเข้า + พิมพ์ตั๋ว", "Search plate or ticket no. (partial is fine)":
        "ค้นหาทะเบียนหรือเลขตั๋ว (พิมพ์บางส่วนได้)", "Open the ticket for printing": "เปิดตั๋วเพื่อพิมพ์",
    "Parked only": "เฉพาะที่จอดอยู่", "Lot": "ลาน", "Type": "ประเภท", "Status": "สถานะ",
    "Plate updated": "แก้ทะเบียนแล้ว", "Fix plate": "แก้ทะเบียน", "Void": "ยกเลิกตั๋ว", "FULL": "เต็ม",
    "Every lot for this vehicle type is full": "ทุกลานของรถประเภทนี้เต็มแล้ว", "Parked": "จอดอยู่",
    "Exited": "ออกแล้ว", "Enter a license plate": "กรุณาใส่ทะเบียนรถ", "Enter the corrected plate": "ใส่ทะเบียนที่ถูกต้อง",
    "That plate is already parked": "ทะเบียนนี้จอดอยู่แล้ว", "Ticket voided": "ยกเลิกตั๋วแล้ว",
    "Paid tickets cannot be voided": "ตั๋วที่ชำระแล้วยกเลิกไม่ได้", "Park in": "จอดที่",
    "That lot just filled up - press Check in again": "ลานเพิ่งเต็ม กดรับรถเข้าอีกครั้ง",
    "Selected ticket": "ตั๋วที่เลือก",
    # check-out
    "Scan the ticket QR (or type its number) and press Enter · or click a car in the list":
        "สแกน QR บนตั๋ว (หรือพิมพ์เลข) แล้วกด Enter · หรือคลิกรถในรายการ",
    "Bill": "บิล", "Payment method": "วิธีชำระเงิน", "Take payment + receipt": "รับเงิน + ออกใบเสร็จ",
    "Reprint receipt": "พิมพ์ใบเสร็จซ้ำ", "▣  Scan / type ticket or plate": "▣  สแกน / พิมพ์เลขตั๋วหรือทะเบียน",
    "⌕  Plate or ticket...": "⌕  ทะเบียนหรือตั๋ว...", "Paid at": "เวลาชำระ", "Hrs": "ชม.", "Amount": "จำนวนเงิน",
    "Method": "วิธี", "Cash received": "รับเงินสด", "Correct amount": "ยอดที่ถูกต้อง",
    "Scan a ticket or pick a car to see the fee": "สแกนตั๋วหรือเลือกรถเพื่อดูค่าจอด", "Pick a car first": "เลือกรถก่อน",
    "Cash received is less than the amount due": "เงินที่รับน้อยกว่ายอดที่ต้องชำระ",
    "Amount corrected (logged)": "แก้ยอดเงินแล้ว (บันทึกไว้)", "Payment voided - the car is parked again":
        "ยกเลิกการชำระแล้ว รถกลับเป็นสถานะจอดอยู่", "Parked now": "จอดอยู่ตอนนี้", "Payment history": "ประวัติการชำระ",
    "Cash received must be a number": "เงินที่รับต้องเป็นตัวเลข", "Amount due": "ยอดที่ต้องชำระ",
    "Fix amount": "แก้ยอดเงิน", "Void payment": "ยกเลิกการชำระ", "Not enough": "เงินไม่พอ", "Numbers only": "ตัวเลขเท่านั้น",
    "Amount must be a number": "ยอดเงินต้องเป็นตัวเลข", "Cannot void: the lot is full now": "ยกเลิกไม่ได้: ลานเต็มแล้ว",
    "Cannot void: this plate already has a newer parked ticket": "ยกเลิกไม่ได้: ทะเบียนนี้มีตั๋วใหม่ที่จอดอยู่แล้ว",
    "Selected payment": "รายการที่เลือก", "Select a payment in the history first": "เลือกรายการในประวัติก่อน",
    # dashboard
    "Live occupancy, refreshed every 2 seconds · click a lot to see the cars inside":
        "ที่ว่างแบบสด อัปเดตทุก 2 วินาที · คลิกลานเพื่อดูรถข้างใน",
    "Free": "ว่าง", "Occupied": "มีรถ", "Entries today": "รถเข้าวันนี้", "Revenue today": "รายได้วันนี้",
    "vehicles checked in": "คันที่เข้ามา", "all payment methods": "รวมทุกวิธีชำระ", "View cars": "ดูรถ",
    # lots
    "Each lot takes one vehicle type up to its capacity · no fixed spaces":
        "แต่ละลานรับรถหนึ่งประเภทตามความจุ · ไม่กำหนดช่องจอด",
    "Lot details": "ข้อมูลลาน", "Lot name": "ชื่อลาน", "e.g. Lot C": "เช่น ลาน C", "Capacity (vehicles)": "ความจุ (คัน)",
    "Clear form": "ล้างฟอร์ม", "Search lot or vehicle type...": "ค้นหาลานหรือประเภทรถ...", "Open": "เปิด",
    "Capacity": "ความจุ", "Enter a lot name": "กรุณาใส่ชื่อลาน", "Capacity cannot be negative": "ความจุติดลบไม่ได้",
    "Add": "เพิ่ม", "Save": "บันทึก", "Delete": "ลบ", "Capacity must be a whole number": "ความจุต้องเป็นจำนวนเต็ม",
    "Lot added": "เพิ่มลานแล้ว", "Changes saved": "บันทึกแล้ว", "Lot deleted": "ลบลานแล้ว",
    # rates
    "Vehicle types & rates": "ประเภทรถและอัตราค่าจอด",
    "Price per hour by band, e.g. hours 4-6 at 50/h · end hour 99 means 'and every hour after'":
        "ราคาต่อชั่วโมงเป็นช่วง เช่น ชม. 4-6 ชม.ละ 50 · ชั่วโมงสิ้นสุด 99 = ทุกชั่วโมงหลังจากนั้น",
    "Rate band": "ช่วงราคา", "From hour": "ตั้งแต่ชั่วโมง", "To hour": "ถึงชั่วโมง", "e.g. 6   (99 = no limit)":
        "เช่น 6   (99 = ไม่จำกัด)", "Add type": "เพิ่มประเภท", "Filter by vehicle type...": "กรองตามประเภทรถ...",
    "New type, e.g. Van": "ประเภทใหม่ เช่น รถตู้", "Per hour": "ต่อชั่วโมง",
    "From hour must be 0 or more and not after To hour": "ชั่วโมงเริ่มต้องไม่ติดลบและไม่เกินชั่วโมงสิ้นสุด",
    "Price cannot be negative": "ราคาติดลบไม่ได้", "Vehicle type deleted": "ลบประเภทรถแล้ว",
    "Hours must be whole numbers and the price a number": "ชั่วโมงต้องเป็นจำนวนเต็ม และราคาต้องเป็นตัวเลข",
    "Rate band added": "เพิ่มช่วงราคาแล้ว", "Enter a vehicle type name": "กรุณาใส่ชื่อประเภทรถ",
    "That vehicle type already exists": "มีประเภทรถนี้อยู่แล้ว",
    "Cannot delete: lots, rates or tickets still use this type": "ลบไม่ได้: ยังมีลาน อัตรา หรือตั๋วใช้ประเภทนี้อยู่",
    "Vehicle types": "ประเภทรถ", "Fee check": "ทดลองคิดค่าจอด", "enter hours": "ใส่จำนวนชั่วโมง", "no limit": "ไม่จำกัด",
    "Rate band deleted": "ลบช่วงราคาแล้ว", "Delete selected type": "ลบประเภทที่เลือก", "Free ": "ฟรี",
    # reports
    "Today": "วันนี้", "Last 7 days": "7 วันล่าสุด", "Last 30 days": "30 วันล่าสุด", "All time": "ทั้งหมด",
    "Revenue reports": "รายงานรายได้", "By day, vehicle type and cashier (shift close-out) · export to Excel":
        "แยกตามวัน ประเภทรถ และแคชเชียร์ (ปิดกะ) · ส่งออกเป็น Excel", "Export CSV": "ส่งออก CSV",
    "By day": "รายวัน", "By vehicle type": "ตามประเภทรถ", "By cashier": "ตามแคชเชียร์", "Paid exits": "รถออกที่ชำระแล้ว",
    "Revenue": "รายได้", "Average per car": "เฉลี่ยต่อคัน", "Lost-ticket fees": "ค่าปรับตั๋วหาย",
    "Average stay": "เวลาจอดเฉลี่ย", "Date": "วันที่", "Cars": "คัน", "Avg hours": "ชม. เฉลี่ย", "Total": "รวม",
    "Cash": "เงินสด", "Card": "บัตร",
    # settings
    "Site name (printed on tickets)": "ชื่อสถานที่ (พิมพ์บนตั๋ว)", "Address": "ที่อยู่", "Tax ID (optional)":
        "เลขประจำตัวผู้เสียภาษี (ถ้ามี)", "Receipt footer": "ข้อความท้ายใบเสร็จ", "Currency label": "หน่วยเงิน",
    "PromptPay ID for QR payments (mobile / tax ID)": "พร้อมเพย์สำหรับรับเงินผ่าน QR (เบอร์มือถือ / เลขผู้เสียภาษี)",
    "Lost-ticket fee": "ค่าปรับตั๋วหาย", "Round up to the next hour after (minutes)": "ปัดขึ้นเป็นชั่วโมงถัดไปเมื่อเกิน (นาที)",
    "Overstay warning after (hours)": "เตือนจอดเกินเวลาเมื่อเกิน (ชั่วโมง)", "Daily backups to keep": "จำนวนไฟล์สำรองรายวันที่เก็บไว้",
    "Site details, pricing rules, payments and backups": "ข้อมูลสถานที่ กติกาค่าจอด การชำระเงิน และการสำรองข้อมูล",
    "Site & pricing": "สถานที่และราคา", "Database": "ฐานข้อมูล", "Back up now": "สำรองข้อมูลตอนนี้",
    "Restore from backup…": "กู้คืนจากไฟล์สำรอง…", "Open data folder": "เปิดโฟลเดอร์ข้อมูล",
    "Settings saved - pages pick them up the next time they open": "บันทึกการตั้งค่าแล้ว มีผลเมื่อเปิดหน้านั้นครั้งถัดไป",
    "Replace ALL current data with this backup?\nA safety copy of today's data is made first.":
        "แทนที่ข้อมูลทั้งหมดด้วยไฟล์สำรองนี้?\nระบบจะสำรองข้อมูลปัจจุบันไว้ก่อน",
    "Backup restored. Please sign in again.": "กู้คืนข้อมูลแล้ว กรุณาเข้าสู่ระบบใหม่", "Save settings": "บันทึกการตั้งค่า",
    "Site name cannot be empty": "ต้องใส่ชื่อสถานที่", "Round-up minutes must be between 0 and 59": "นาทีที่ปัดขึ้นต้องอยู่ระหว่าง 0 ถึง 59",
    "The AI URL must start with http:// or https://": "URL ของ AI ต้องขึ้นต้นด้วย http:// หรือ https://",
    "Keep at least 1 daily backup": "ต้องเก็บไฟล์สำรองอย่างน้อย 1 ไฟล์",
    "That file is not a parking database": "ไฟล์นี้ไม่ใช่ฐานข้อมูลของระบบลานจอด",
    "A daily backup is also made automatically every time the app starts.": "ระบบสำรองข้อมูลรายวันให้อัตโนมัติทุกครั้งที่เปิดโปรแกรม",
    "Provider (auto = Gemini if GEMINI_API_KEY is set, then Claude, then OpenAI-compatible)":
        "ผู้ให้บริการ (auto = Gemini ถ้ามี GEMINI_API_KEY แล้วจึง Claude และ OpenAI-compatible)",
    "API keys are read from environment variables (GEMINI_API_KEY, AI_API_KEY, ANTHROPIC_API_KEY) and are never "
    "stored in the database.": "API key อ่านจาก environment variable (GEMINI_API_KEY, AI_API_KEY, ANTHROPIC_API_KEY) "
                               "และไม่ถูกเก็บในฐานข้อมูล",
    # staff
    "Accounts, roles and password resets · deactivate people who leave to keep their history":
        "บัญชี สิทธิ์ และรีเซ็ตรหัสผ่าน · พนักงานที่ลาออกให้ปิดการใช้งานเพื่อเก็บประวัติ",
    "Account": "บัญชี", "Username (for login)": "ชื่อผู้ใช้ (สำหรับเข้าระบบ)", "e.g. somchai": "เช่น somchai",
    "Display name": "ชื่อที่แสดง", "e.g. Somchai K.": "เช่น สมชาย ก.", "Role": "สิทธิ์", "Active": "ใช้งาน",
    "Reset password": "รีเซ็ตรหัสผ่าน", "Search name or username...": "ค้นหาชื่อหรือชื่อผู้ใช้...", "Yes": "ใช่",
    "No": "ไม่", "Name": "ชื่อ", "Enter both a username and a display name": "กรุณาใส่ทั้งชื่อผู้ใช้และชื่อที่แสดง",
    "Usernames cannot contain spaces": "ชื่อผู้ใช้ห้ามมีช่องว่าง",
    "You cannot edit or delete the account you are signed in with": "แก้ไขหรือลบบัญชีที่กำลังใช้อยู่ไม่ได้",
    "Account deleted": "ลบบัญชีแล้ว",
    # AI key
    "Provider (auto = Gemini if a Gemini key is set, then Claude, then OpenAI-compatible)":
        "ผู้ให้บริการ (auto = ใช้ Gemini ถ้ามี key แล้วจึง Claude และ OpenAI-compatible)",
    "Paste a new key (leave blank to keep the saved one)": "วาง key ใหม่ (เว้นว่าง = ใช้ key เดิมที่บันทึกไว้)",
    "The AI service rejected the API key. Check the key in Settings → AI assistant.":
        "API key ไม่ถูกต้อง ตรวจสอบ key ที่หน้า ตั้งค่า → ผู้ช่วย AI",
    "Free-tier limit reached for now - wait a minute and try again.": "ใช้โควตาฟรีหมดชั่วคราว รอสักครู่แล้วลองใหม่",
    "The AI service is busy right now - try again in a moment.": "บริการ AI ไม่ว่างตอนนี้ ลองใหม่อีกครั้ง",
    "Test connection": "ทดสอบการเชื่อมต่อ", "Remove saved key": "ลบ key ที่บันทึกไว้", "Testing…": "กำลังทดสอบ…",
    "No saved key for this provider": "ยังไม่ได้บันทึก key ของผู้ให้บริการนี้", "Saved key removed": "ลบ key แล้ว",
    "Free keys: Gemini → aistudio.google.com/apikey · Groq → console.groq.com/keys\n"
    "Keys are encrypted for this Windows user and kept outside the database and its backups.":
        "ขอ key ฟรี: Gemini → aistudio.google.com/apikey · Groq → console.groq.com/keys\n"
        "key ถูกเข้ารหัสเฉพาะผู้ใช้ Windows คนนี้ และเก็บแยกจากฐานข้อมูลและไฟล์สำรอง",
    # store / validation messages
    "All lots for this vehicle type are full": "ทุกลานของรถประเภทนี้เต็มแล้ว", "Unknown payment method": "ไม่รู้จักวิธีชำระเงินนี้",
    "Amounts cannot be negative": "ยอดเงินติดลบไม่ได้", "Amount cannot be negative": "ยอดเงินติดลบไม่ได้",
    "Password must be at least 6 characters": "รหัสผ่านต้องมีอย่างน้อย 6 ตัวอักษร",
    "This ticket is not parked any more": "ตั๋วนี้ไม่ได้อยู่ในสถานะจอดแล้ว", "Payment not found": "ไม่พบรายการชำระเงิน",
    "Car": "รถยนต์", "Motorcycle": "รถจักรยานยนต์",
}

# Strings with values inside: (English regex, Thai template using the groups)
TH_PATTERNS = [
    (r"(.+) · Parking Management", r"\1 · ระบบจัดการลานจอดรถ"),
    (r"Too many attempts - wait (\d+) s", r"ลองผิดหลายครั้งเกินไป รออีก \1 วินาที"),
    (r"Too many attempts - locked for (\d+) s", r"ลองผิดหลายครั้งเกินไป ล็อก \1 วินาที"),
    (r"(\d+) free", r"ว่าง \1"),
    (r"(.+)  ·  (\d+) / (\d+) parked  ·  (.+)", r"\1  ·  จอด \2 / \3  ·  \4"),
    (r"QR unavailable:\n(.+)", r"สร้าง QR ไม่ได้:\n\1"),
    (r"Ask in plain words · answers are looked up live · read-only  ·  (.+)",
     r"ถามเป็นภาษาธรรมดาได้เลย · ดึงข้อมูลสดจากระบบ · อ่านอย่างเดียว  ·  \1"),
    (r"Hi (.+)! Ask me about free spaces, a plate, fees, revenue or the activity log\.",
     r"สวัสดี \1! ถามเรื่องที่ว่าง ทะเบียนรถ ค่าจอด รายได้ หรือบันทึกกิจกรรมได้เลย"),
    (r"Hi (.+)! Ask me about free spaces, a plate, fees or overstays\.",
     r"สวัสดี \1! ถามเรื่องที่ว่าง ทะเบียนรถ ค่าจอด หรือรถที่จอดเกินเวลาได้เลย"),
    (r"Checking (.+)…", r"กำลังตรวจสอบ \1…"),
    (r"Ticket (.+) · (.+) → (.+)", r"ตั๋ว \1 · \2 → \3"),
    (r"Void ticket (.+)\? This is recorded in the activity log\.", r"ยกเลิกตั๋ว \1? การยกเลิกจะถูกบันทึกไว้"),
    (r"(\d+) of (\d+) spaces free · park anywhere in the lot", r"ว่าง \1 จาก \2 ที่ · จอดตรงไหนในลานก็ได้"),
    (r"(.+)  is in (.+)  since (.+)", r"\1  จอดอยู่ที่ \2  ตั้งแต่ \3"),
    (r"(\d+) result\(s\)", r"\1 รายการ"),
    (r"(.+) is already parked", r"\1 จอดอยู่แล้ว"),
    (r"Received (.+) \((.+)\) from (.+)", r"รับเงิน \1 (\2) จาก \3 แล้ว"),
    (r"Lost ticket \(\+(.+)\)", r"ตั๋วหาย (+\1)"),
    (r"(\d+) car\(s\) parked", r"จอดอยู่ \1 คัน"),
    (r"No parked car with ticket/plate '(.*)'", r"ไม่พบรถที่จอดอยู่ด้วยตั๋ว/ทะเบียน '\1'"),
    (r"Ticket (.+)  ·  (.+)\n(.+)\nIn  (.+)\nParked (\d+) h (\d+) min  \(charged (\d+) h\)",
     r"ตั๋ว \1  ·  \2\n\3\nเข้า  \4\nจอดมา \5 ชม. \6 นาที  (คิด \7 ชม.)"),
    (r"Fee changed to (.+) \(another hour started\)\. Check and confirm again\.",
     r"ค่าจอดเปลี่ยนเป็น \1 (เริ่มชั่วโมงใหม่แล้ว) ตรวจสอบแล้วกดยืนยันอีกครั้ง"),
    (r"Void the payment for ticket (.+)\? The car goes back to 'parked'\.",
     r"ยกเลิกการชำระของตั๋ว \1? รถจะกลับเป็นสถานะจอดอยู่"),
    (r"Change (.+)", r"เงินทอน \1"),
    (r"Free · (.+)", r"ว่าง · \1"),
    (r"(\d+) / (\d+) occupied  \((\d+)%\)", r"มีรถ \1 / \2  (\3%)"),
    (r"   ⚠  (\d+) car\(s\) parked over (.+) h:  (.+)", r"   ⚠  มีรถ \1 คันจอดเกิน \2 ชม.:  \3"),
    (r"(\d+) free  ·  (\d+) / (\d+)", r"ว่าง \1  ·  \2 / \3"),
    (r"(.+)  ·  (.+)  \(closed\)", r"\1  ·  \2  (ปิด)"),
    (r"Capacity (\d+)", r"ความจุ \1"), (r"Free (\d+)", r"ว่าง \1"), (r"Parked (\d+)", r"จอดอยู่ \1"),
    (r"Price per hour \((.+)\)", r"ราคาต่อชั่วโมง (\1)"),
    (r"Added type '(.+)' - now add its rate bands and a lot", r"เพิ่มประเภท '\1' แล้ว ต่อไปเพิ่มช่วงราคาและลานจอด"),
    (r"(.+) parked (.+) h → charged (.+) h = (.+)", r"\1 จอด \2 ชม. → คิด \3 ชม. = \4"),
    (r"Saved\n(.+)", r"บันทึกแล้ว\n\1"), (r"Saved (.+)", r"บันทึก \1 แล้ว"),
    (r"File:\n(.+)", r"ไฟล์:\n\1"),
    (r"'(.+)' cannot be negative", r"'\1' ติดลบไม่ได้"), (r"'(.+)' must be a number", r"'\1' ต้องเป็นตัวเลข"),
    (r"Model \(blank = default: Gemini (.+)\)", r"โมเดล (เว้นว่าง = ค่าเริ่มต้น: Gemini \1)"),
    (r"OpenAI-compatible URL \((.+)\)", r"URL แบบ OpenAI-compatible (\1)"),
    (r"Temporary password: (.+)  \(must be changed at next login\)", r"รหัสผ่านชั่วคราว: \1  (ต้องเปลี่ยนเมื่อเข้าระบบครั้งถัดไป)"),
    (r"Reset the password of (.+)\?", r"รีเซ็ตรหัสผ่านของ \1?"),
    (r"Added (.+)\. Temporary password: (.+)  \(they must change it at first login\)",
     r"เพิ่ม \1 แล้ว รหัสผ่านชั่วคราว: \2  (ต้องเปลี่ยนเมื่อเข้าระบบครั้งแรก)"),
    (r"Delete (.+)\? \(Accounts with history can only be deactivated\.\)", r"ลบ \1? (บัญชีที่มีประวัติทำได้แค่ปิดการใช้งาน)"),
    (r"Hours overlap the existing band (.+)", r"ช่วงชั่วโมงซ้อนกับช่วงเดิม \1"),
    (r"Something went wrong: (.+)", r"เกิดข้อผิดพลาด: \1"),
    (r"API key · (.+): saved \((.+)\)", r"API key · \1: บันทึกแล้ว (\2)"),
    (r"API key · (.+): not saved", r"API key · \1: ยังไม่ได้บันทึก"),
    (r"Connected · (.+)", r"เชื่อมต่อได้ · \1"),
]
_COMPILED = [(re.compile(p, re.S), r) for p, r in TH_PATTERNS]
_ICON = re.compile(r"^(\s*\S\s{3})(.+)$")   # sidebar buttons look like "  ◎   Overview"


class Raw(str):
    """Text that must be shown exactly as is (chat messages, user input)."""


def t(text):
    """Translate a display string into the current language (unchanged in English or when unknown)."""
    if _lang == "en" or not isinstance(text, str) or isinstance(text, Raw) or not text.strip():
        return text
    if text in TH:
        return TH[text]
    core = text.strip()
    if core != text:                       # keep padding such as "  Last 7 days"
        inner = t(core)
        if inner != core:
            start = text.index(core)
            return text[:start] + inner + text[start + len(core):]
    m = _ICON.match(text)
    if m and m.group(2) in TH:
        return m.group(1) + TH[m.group(2)]
    for rx, repl in _COMPILED:
        if rx.fullmatch(text):
            return rx.sub(repl, text, count=1)
    return text


def install():
    """Route every customtkinter label/button/checkbox/entry text through t(). Call once before building widgets."""
    import customtkinter as ctk

    def wrap(cls, keys):
        if getattr(cls, "_i18n", False):
            return
        init, configure = cls.__init__, cls.configure

        def __init__(self, *args, **kw):
            for k in keys:
                if k in kw:
                    kw[k] = t(kw[k])
            init(self, *args, **kw)

        def configure_(self, require_redraw=False, **kw):
            for k in keys:
                if k in kw:
                    kw[k] = t(kw[k])
            return configure(self, require_redraw=require_redraw, **kw)

        cls.__init__, cls.configure, cls._i18n = __init__, configure_, True

    wrap(ctk.CTkLabel, ("text",))
    wrap(ctk.CTkButton, ("text",))
    wrap(ctk.CTkCheckBox, ("text",))
    wrap(ctk.CTkEntry, ("placeholder_text",))
