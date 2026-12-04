<p align="center"><img src="docs/images/banner.png" alt="Smart Parking" width="100%"></p>

<p align="center">
  <a href="../../actions/workflows/ci.yml"><img src="../../actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/database-SQLite-003B57?logo=sqlite&logoColor=white" alt="SQLite">
  <img src="https://img.shields.io/badge/AI-Gemini%20(free)%20%C2%B7%20Claude%20%C2%B7%20Ollama-6366F1" alt="AI">
  <img src="https://img.shields.io/badge/UI-English%20%7C%20%E0%B9%84%E0%B8%97%E0%B8%A2-0EA5E9" alt="English | Thai">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="MIT">
</p>

# Smart Parking

A desktop app for running a car park. It handles check-in and check-out, hourly fees, QR tickets and PromptPay payments, live occupancy, shift reports and an audit trail. It also has an **AI assistant**: staff can ask questions in plain words, in English or Thai, and it answers from the live data. The assistant can run on a free API.

It started as a CS430 (Database Systems) group project and was then hardened for real use. Business rules are enforced inside the database by SQLite triggers, so they can't be bypassed from the UI. Passwords are hashed, roles control what each person sees, there are automatic backups, and every sensitive action is logged.

## Features

| | |
|---|---|
| **Check-in** | Type the plate and press Enter. The app picks the lot with the most free space and prints an 80 mm ticket with a QR code. |
| **Check-out** | Scan the ticket QR (or type the plate or ticket number) to see the fee instantly. Pay by Cash (change is calculated), **PromptPay QR** or Card. Lost-ticket fee, receipt printing. |
| **Live overview** | Free spaces per vehicle type, revenue today, a map of every lot (refreshed every 2 s) and a warning for cars parked longer than the overstay limit. |
| **Rates** | Hourly price bands per vehicle type (e.g. 0–3 h free, 4–6 h 50/h, 7 h+ 100/h). A configurable round-up rule and a quick fee checker. |
| **Parking lots** | Capacity, vehicle type and open/closed status. Lots can't go over capacity, can't shrink below the cars inside, and can't be deleted while cars are parked. |
| **Reports** | Revenue by day, by vehicle type and **by cashier, split by payment method** (for shift close-out). CSV export opens straight in Excel. |
| **Staff & security** | PBKDF2 password hashing and a forced password change on first sign-in. Sign-in locks for 30 s after 5 wrong attempts. Manager and Cashier roles. |
| **Activity log** | Every void, amount correction, lost-ticket fee, failed sign-in and settings change is recorded with the user and time. |
| **Backups** | Automatic daily backup on start-up (14 kept), manual backup, and restore from backup. |
| **✦ AI assistant** | *"Where is AB 1234?"*, *"Any cars over 24 h?"*, *"สัปดาห์นี้รายได้เท่าไหร่"* The answers come from the database through read-only tools. Runs on **Gemini (free tier)**, Groq or Ollama (free), or Claude. |
| **English / ไทย** | One click in the sidebar or on the sign-in screen switches the whole interface between English and Thai. |

## Screenshots

| Overview | Check-out |
|---|---|
| ![Overview](docs/images/02_overview.png) | ![Check-out](docs/images/04_checkout.png) |
| **AI assistant** | **Reports** |
| ![AI assistant](docs/images/05_ai_assistant.png) | ![Reports](docs/images/09_reports.png) |

<details>
<summary>More screens</summary>

| | |
|---|---|
| ![Sign-in](docs/images/01_login.png) | ![Check-in](docs/images/03_checkin.png) |
| ![Parking lots](docs/images/06_parking_lots.png) | ![Rates](docs/images/07_rates.png) |
| ![Staff](docs/images/08_staff.png) | ![Activity log](docs/images/10_activity_log.png) |
| ![Settings](docs/images/11_settings.png) | ![Thai check-out](docs/images/13_thai_checkout.png) |

</details>

**ภาษาไทย:** press **🌐 ภาษาไทย** in the sidebar.

![Thai interface](docs/images/12_thai_overview.png)

> The AI screenshot shows an example conversation. Its figures are the real tool results on the demo database.

## Quick start

```bash
git clone https://github.com/Sattawatyu/smart-parking-system.git
cd smart-parking-system
pip install -r requirements.txt
python run.py
```

On first start, the app creates `data/parking.db` with two vehicle types, sample rate bands and three lots.

| Username | Password | Role |
|---|---|---|
| `admin` | `admin` | Manager |
| `cashier` | `cashier` | Cashier |

Both accounts must choose a new password at their first sign-in. Shortcuts **F1–F10** switch between pages.

**Demo data.** To try the app with 30 days of history, 46 parked cars and a filled activity log, run:

```bash
python scripts/seed_demo.py                 # writes data/demo.db (your real database is untouched)
PARKING_DB=data/demo.db python run.py       # PowerShell: $env:PARKING_DB="data/demo.db"; python run.py
```

## AI assistant

The **AI assistant** page answers questions using tool calls. The model never sees the database directly. It can only call these read-only functions:

| Tool | Who | What it returns |
|---|---|---|
| `get_occupancy` | everyone | capacity, parked and free spaces per lot |
| `find_vehicle` | everyone | tickets matching a plate or ticket number, time parked and the fee if the car leaves now |
| `quote_fee` / `get_rates` | everyone | fee for a vehicle type and length of stay, and the rate bands |
| `get_overstays` | everyone | cars parked longer than the overstay limit |
| `get_revenue` | Manager | revenue for the last N days, by day, by type and by cashier |
| `get_activity_log` | Manager | recent audit entries |

None of these tools can write, so the assistant can't change tickets, payments or settings. A Cashier's request never includes the manager tools, and the server-side check refuses them as well. Each sign-in has its own conversation.

### Choose a provider (Settings → AI assistant)

| Provider | Cost | Setup |
|---|---|---|
| **Gemini** (default) | **free tier** | Create a key at [aistudio.google.com/apikey](https://aistudio.google.com/apikey) and set `GEMINI_API_KEY`. No extra package. Default model `gemini-3.5-flash-lite`, usually 2–10 s per answer. |
| **OpenAI-compatible** | free options | **Groq** (free tier): URL `https://api.groq.com/openai/v1` and `AI_API_KEY`. **Ollama** (free, offline, runs on your PC): `ollama pull llama3.1` and URL `http://localhost:11434/v1`. OpenRouter and LM Studio work the same way. |
| **Claude** | paid | `pip install anthropic`, then `ant auth login` (or set `ANTHROPIC_API_KEY`). Default model `claude-opus-5-5`. |

**Entering the key:** paste it in **Settings → AI assistant → API key** and press **Test connection**. Saved keys are encrypted with Windows DPAPI (only the same Windows user on the same PC can read them) and kept in `data/secrets.json`, outside the database and its backups. The audit log records that a key was saved or removed, never the key itself. Environment variables (`GEMINI_API_KEY`, `AI_API_KEY`, `ANTHROPIC_API_KEY`) still work, and a key saved in Settings takes priority.

With **auto**, the app uses Gemini when a Gemini key is available, then Claude, then the OpenAI-compatible URL.

## Using it for real

- **Ticket printer:** tickets and receipts open as 80 mm HTML pages in the browser. Choose the thermal printer and print, or enable silent kiosk printing in the browser for one-click printing. Files are kept in `data/prints/`.
- **QR scanner:** any USB barcode/QR scanner that types like a keyboard works. Click the scan box on Check-out and scan.
- **PromptPay:** set your mobile number or tax ID in **Settings**. Check-out then shows a QR code with the exact amount, in the standard EMVCo format that Thai banking apps read.
- **Receipts:** site name, address, tax ID and footer are set in **Settings**.
- **Backups:** `data/backups/` gets one copy per day. Copy the `data` folder to a USB drive or cloud folder now and then. **Settings → Restore** brings a backup back.
- **Several counters:** keep `data/parking.db` on a shared drive and point each PC at it with the `PARKING_DB` environment variable. SQLite handles a few counters, but for many busy lanes a server database is the next step.
- **Packaging:** `pip install pyinstaller && pyinstaller --noconsole --onefile run.py` builds a single `.exe` for the cashier PCs.

## Project layout

```
parking/
  db.py          schema, triggers, migrations, settings, backups
  store.py       data access: lots, rates, tickets, payments, staff, reports, audit
  security.py    PBKDF2 password hashing
  promptpay.py   PromptPay QR payload (EMVCo + CRC16)
  printing.py    80 mm ticket and receipt pages with QR codes
  assistant.py   AI tool-use loop (Gemini / OpenAI-compatible / Claude) and the read-only tools
  i18n.py        English / Thai interface strings
  secrets_store.py  API keys typed in Settings (DPAPI-encrypted, outside the DB)
  ui/            customtkinter app: theme, dialogs, one module per page
scripts/seed_demo.py   demo database
tests/                 pytest suite (fees, triggers, payments, auth, PromptPay, assistant, i18n)
```

## Development

```bash
pip install -r requirements.txt -r requirements-dev.txt
ruff check .
pytest -q
```

The assistant tests use a fake client, so they need no network or API key. CI runs lint and tests on Ubuntu and Windows.

## Database rules (enforced by triggers)

| Rule | Error |
|---|---|
| A car can only enter an open lot | `LOT_CLOSED` |
| The lot must take that vehicle type | `LOT_TYPE` |
| No entry when the lot is full | `LOT_FULL` |
| Capacity can't go below the cars parked | `CAPACITY_BELOW_PARKED` |
| A lot with cars inside can't be deleted | `LOT_HAS_CARS` |
| A plate can have only one parked ticket (partial unique index) | `UNIQUE` |

## License

[MIT](LICENSE)
