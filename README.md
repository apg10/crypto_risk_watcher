# Crypto Risk Watcher (Binance Futures)

A lightweight market surveillance prototype that monitors **futures risk signals** (volatility spikes, funding extremes, mark–index divergence, and open interest changes) using public Binance Futures endpoints.  
It produces **timestamped alerts** in the console and generates **daily Markdown reports** in `/reports/` to support incident-style investigations and risk reporting.

> **Disclaimer:** This project is for educational and research purposes. It is **not** financial advice and is **not** production-grade trading infrastructure.

---

## What it does

For each configured symbol (e.g., `BTCUSDT`, `ETHUSDT`), the watcher:
- Pulls recent **klines** (candles) to estimate short-window price movement and volatility.
- Reads **premium index** data to capture:
  - `fundingRate` (latest funding)
  - `markPrice` vs `indexPrice` (basis / divergence)
- Reads **open interest** to detect rapid changes that may signal leverage build-up or unwind.
- Applies simple, configurable **threshold rules** and prints alerts when triggered.
- Appends a compact **daily report** in `reports/YYYY-MM-DD.md`.

---

## Signals monitored

- **PRICE_MOVE**: absolute % move over the last `WINDOW` intervals  
- **VOL_Z**: volatility z-score vs a rolling baseline (proxy for “regime change”)  
- **FUNDING**: extreme funding rate values (proxy for crowded positioning)  
- **MARK_INDEX**: mark–index divergence in basis points (bps)  
- **OI_CHANGE**: open interest % change vs the previous polling cycle

These signals are intended to support:
- early detection of unusual conditions (high volatility, liquidation cascades)
- structured risk notes / escalation
- risk tooling prototyping (alert thresholds, reporting formats)

---

## Repository structure

```text
crypto_risk_watcher/
  watcher.py
  requirements.txt
  sample.env
  reports/
    sample_report.md          # optional: commit one example report for demo
  docs/
    ALERT_RULES.md            # optional: explain thresholds + rationale
    INCIDENT_TEMPLATE.md      # optional: investigation template
Requirements
Python 3.12+ recommended (works on 3.13 if you have wheels available)

Windows / macOS / Linux

Internet connection (uses public Binance Futures endpoints)

Quickstart
1) Create and activate a virtual environment
Windows (PowerShell / CMD):

bash
Copy code
python -m venv venv
venv\Scripts\activate
macOS / Linux:

bash
Copy code
python3 -m venv venv
source venv/bin/activate
2) Install dependencies
bash
Copy code
pip install --upgrade pip
pip install -r requirements.txt
3) Configure environment
Copy the sample config:

Windows:

bash
Copy code
copy sample.env .env
macOS / Linux:

bash
Copy code
cp sample.env .env
Edit .env if you want different symbols or thresholds.

4) Run the watcher
bash
Copy code
python watcher.py
Stop anytime with CTRL+C.

Configuration (.env)
Example sample.env:

env
# Core symbols (high liquidity)
SYMBOLS=BTCUSDT,ETHUSDT

# Candle interval and analysis window
KLINE_INTERVAL=1m
WINDOW=60

# Polling cadence (seconds)
POLL_SEC=60

# Alert thresholds (balanced / low-noise)
MOVE_PCT_ALERT=1.2
VOL_Z_ALERT=2.5
FUNDING_ALERT=0.0008
MARK_INDEX_BPS_ALERT=25
OI_PCT_ALERT=3.0

Notes:

WINDOW=60 with KLINE_INTERVAL=1m means “last 60 minutes”.

Lower thresholds = more alerts. Tune to your tolerance.

Output
Console
You’ll see status lines per symbol and alert lines when thresholds trigger:

[OK] BTCUSDT

[ALERT] ETHUSDT: PRICE_MOVE +1.35%/60m, FUNDING +0.00110

Reports
Daily Markdown files are created in:

text
Copy code
reports/YYYY-MM-DD.md
They include timestamped snapshots and triggered alerts to support risk reporting.

Example report snippet
markdown
Copy code
## 2026-01-10 02:15:00 UTC
- **BTCUSDT** price=97234.10 move=+1.28% volZ=+2.71 funding=+0.00105 mark-index=+31.2bps
  - 🚨 Alerts: PRICE_MOVE +1.28%/601m, VOL_Z +2.71, FUNDING +0.00105, MARK_INDEX +31.2 bps
Limitations
This is a prototype, not a production monitoring system.

Volatility z-score is a simplified proxy (not a full market microstructure model).

Binance public endpoints have rate limits; avoid polling too aggressively.

Open interest comparisons are per polling step (not a full historical OI model).

Roadmap (optional)
Add Telegram/Discord alert notifications

Persist snapshots to SQLite/Postgres for historical analysis

Add a basic backtest module for signal evaluation

Implement per-symbol threshold profiles

License
MIT 