import os
import time
import math
import json
from datetime import datetime, timezone

import requests
import pandas as pd
from dotenv import load_dotenv

load_dotenv()

BASE = "https://fapi.binance.com"  # Binance Futures public endpoints
SYMBOLS = [s.strip().upper() for s in os.getenv("SYMBOLS", "BTCUSDT,ETHUSDT").split(",")]
INTERVAL = os.getenv("KLINE_INTERVAL", "1m")
WINDOW = int(os.getenv("WINDOW", "60"))  # minutes for rolling stats
POLL_SEC = int(os.getenv("POLL_SEC", "60"))

# Alert thresholds (tune later)
MOVE_PCT_ALERT = float(os.getenv("MOVE_PCT_ALERT", "1.2"))          # abs % move over last WINDOW minutes
VOL_Z_ALERT = float(os.getenv("VOL_Z_ALERT", "2.5"))                # z-score on rolling volatility
FUNDING_ALERT = float(os.getenv("FUNDING_ALERT", "0.0008"))         # 0.08% (funding rate)
MARK_INDEX_BPS_ALERT = float(os.getenv("MARK_INDEX_BPS_ALERT", "25"))  # basis points divergence
OI_PCT_ALERT = float(os.getenv("OI_PCT_ALERT", "3.0"))              # % change in open interest vs previous poll

session = requests.Session()
session.headers.update({"User-Agent": "risk-watcher/0.1"})


def safe_get(path, params=None, timeout=10):
    r = session.get(BASE + path, params=params, timeout=timeout)
    r.raise_for_status()
    return r.json()


def fetch_klines(symbol: str, interval: str, limit: int):
    # limit <= 1500 typically ok
    data = safe_get("/fapi/v1/klines", params={"symbol": symbol, "interval": interval, "limit": limit})
    # columns: open_time, open, high, low, close, volume, close_time, ...
    df = pd.DataFrame(data, columns=[
        "open_time","open","high","low","close","volume","close_time",
        "quote_asset_volume","num_trades","taker_buy_base","taker_buy_quote","ignore"
    ])
    df["open_time"] = pd.to_datetime(df["open_time"], unit="ms", utc=True)
    df["close"] = df["close"].astype(float)
    return df[["open_time", "close"]]


def fetch_premium_index(symbol: str):
    # includes markPrice, indexPrice, lastFundingRate
    d = safe_get("/fapi/v1/premiumIndex", params={"symbol": symbol})
    return {
        "mark": float(d["markPrice"]),
        "index": float(d["indexPrice"]),
        "funding": float(d["lastFundingRate"]),
    }


def fetch_open_interest(symbol: str):
    d = safe_get("/fapi/v1/openInterest", params={"symbol": symbol})
    return float(d["openInterest"])


def bps(a, b):
    # basis points difference between a and b
    if b == 0:
        return 0.0
    return ((a - b) / b) * 10_000.0


def ensure_reports_dir():
    os.makedirs("reports", exist_ok=True)


def append_report(lines):
    ensure_reports_dir()
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    path = os.path.join("reports", f"{day}.md")
    with open(path, "a", encoding="utf-8") as f:
        for ln in lines:
            f.write(ln + "\n")


def analyze_symbol(symbol: str, prev_oi: float | None):
    # 1) price-based signals
    df = fetch_klines(symbol, INTERVAL, limit=max(WINDOW + 5, 120))
    df["ret"] = df["close"].pct_change()
    df = df.dropna()

    # last window move
    window_df = df.tail(WINDOW)
    move_pct = (window_df["close"].iloc[-1] / window_df["close"].iloc[0] - 1.0) * 100.0

    # rolling vol (std of returns)
    vol = window_df["ret"].std() * math.sqrt(WINDOW)  # not annualized; window-scaled
    # z-score vs longer baseline (use last 4*WINDOW if possible)
    baseline = df.tail(min(len(df), 4 * WINDOW))
    base_vol_series = baseline["ret"].rolling(WINDOW).std().dropna()
    vol_z = 0.0
    if len(base_vol_series) > 10:
        mu = base_vol_series.mean()
        sd = base_vol_series.std() or 1e-9
        vol_z = (window_df["ret"].std() - mu) / sd

    # 2) derivatives signals
    prem = fetch_premium_index(symbol)
    mark = prem["mark"]
    index = prem["index"]
    funding = prem["funding"]
    mark_index_bps = bps(mark, index)

    oi = fetch_open_interest(symbol)
    oi_pct = None
    if prev_oi and prev_oi != 0:
        oi_pct = (oi / prev_oi - 1.0) * 100.0

    # Build alerts
    alerts = []
    if abs(move_pct) >= MOVE_PCT_ALERT:
        alerts.append(f"PRICE_MOVE {move_pct:+.2f}%/{WINDOW}{INTERVAL}")
    if abs(vol_z) >= VOL_Z_ALERT:
        alerts.append(f"VOL_Z {vol_z:+.2f}")
    if abs(funding) >= FUNDING_ALERT:
        alerts.append(f"FUNDING {funding:+.5f}")
    if abs(mark_index_bps) >= MARK_INDEX_BPS_ALERT:
        alerts.append(f"MARK_INDEX {mark_index_bps:+.1f} bps")
    if oi_pct is not None and abs(oi_pct) >= OI_PCT_ALERT:
        alerts.append(f"OI_CHANGE {oi_pct:+.2f}%")

    snapshot = {
        "symbol": symbol,
        "utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "price": float(df["close"].iloc[-1]),
        "move_pct": float(move_pct),
        "vol_z": float(vol_z),
        "funding": float(funding),
        "mark_index_bps": float(mark_index_bps),
        "open_interest": float(oi),
        "oi_change_pct": float(oi_pct) if oi_pct is not None else None,
        "alerts": alerts,
    }
    return snapshot, oi


def main():
    print("Starting crypto risk watcher…")
    print(f"Symbols={SYMBOLS} Interval={INTERVAL} Window={WINDOW} Poll={POLL_SEC}s")
    prev_ois = {s: None for s in SYMBOLS}

    while True:
        lines = []
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        lines.append(f"\n## {now}")

        for s in SYMBOLS:
            try:
                snap, oi = analyze_symbol(s, prev_ois[s])
                prev_ois[s] = oi # type: ignore

                headline = f"- **{s}** price={snap['price']:.2f} move={snap['move_pct']:+.2f}% volZ={snap['vol_z']:+.2f} funding={snap['funding']:+.5f} mark-index={snap['mark_index_bps']:+.1f}bps"
                lines.append(headline)

                if snap["alerts"]:
                    lines.append(f"  - 🚨 Alerts: {', '.join(snap['alerts'])}")
                    print(f"[ALERT] {s}: {', '.join(snap['alerts'])}")
                else:
                    print(f"[OK] {s}")

            except Exception as e:
                err = f"- **{s}** ERROR: {type(e).__name__}: {e}"
                lines.append(err)
                print(err)

        append_report(lines)
        time.sleep(POLL_SEC)


if __name__ == "__main__":
    main()
