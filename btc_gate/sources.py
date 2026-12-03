"""Read-only market and macro data fetchers (closed UTC bars only)."""

from __future__ import annotations

import datetime
import json
import os
import urllib.request
from typing import Any

UA = {"User-Agent": "Mozilla/5.0 (compatible; BTC-GATE-Protocol/1.2)"}


def _fetch_json(url: str, timeout: int = 12) -> Any:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _fetch_text(url: str, timeout: int = 12) -> str:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8")


def _okx_bar(timeframe: str) -> str:
    return {"1d": "1Dutc", "4h": "4H", "1h": "1H"}[timeframe]


def _binance_bar(timeframe: str) -> str:
    return {"1d": "1d", "4h": "4h", "1h": "1h"}[timeframe]


def _kraken_minutes(timeframe: str) -> int:
    return {"1d": 1440, "4h": 240, "1h": 60}[timeframe]


def fetch_candles(timeframe: str = "1d", limit: int = 250) -> dict[str, Any]:
    """Fetch BTC/USDT candles and live price, strictly separating closed vs forming UTC bars."""
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    errors: list[str] = []

    # 1. OKX (primary — explicit UTC daily bar + confirm flag)
    try:
        bar = _okx_bar(timeframe)
        data = _fetch_json(f"https://www.okx.com/api/v5/market/candles?instId=BTC-USDT&bar={bar}&limit={min(limit, 300)}")
        rows = data.get("data", [])
        candles = []
        for row in reversed(rows):
            open_ms = int(row[0])
            dt_open = datetime.datetime.fromtimestamp(open_ms / 1000, tz=datetime.timezone.utc)
            confirm = (row[8] == "1") if len(row) > 8 else False
            candles.append({
                "ts_utc": dt_open.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "date": dt_open.strftime("%Y-%m-%d"),
                "open_ms": open_ms,
                "closed": confirm,
                "open": float(row[1]),
                "high": float(row[2]),
                "low": float(row[3]),
                "close": float(row[4]),
                "volume": float(row[5]),
            })
        t = _fetch_json("https://www.okx.com/api/v5/market/ticker?instId=BTC-USDT")
        live_price = float(t["data"][0]["last"])
        return {
            "source": "OKX",
            "timeframe": timeframe,
            "fetched_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "live_price": live_price,
            "closed_bars": [c for c in candles if c["closed"]],
            "forming_bars": [c for c in candles if not c["closed"]],
        }
    except Exception as exc:
        errors.append(f"OKX: {exc}")

    # 2. Binance fallback
    try:
        bar = _binance_bar(timeframe)
        data = _fetch_json(f"https://api.binance.com/api/v3/klines?symbol=BTCUSDT&interval={bar}&limit={limit}")
        candles = []
        for row in data:
            open_ms = int(row[0])
            close_ms = int(row[6])
            dt_open = datetime.datetime.fromtimestamp(open_ms / 1000, tz=datetime.timezone.utc)
            dt_close = datetime.datetime.fromtimestamp(close_ms / 1000, tz=datetime.timezone.utc)
            candles.append({
                "ts_utc": dt_open.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "date": dt_open.strftime("%Y-%m-%d"),
                "open_ms": open_ms,
                "closed": now_utc > dt_close,
                "open": float(row[1]),
                "high": float(row[2]),
                "low": float(row[3]),
                "close": float(row[4]),
                "volume": float(row[5]),
            })
        t = _fetch_json("https://api.binance.com/api/v3/ticker/price?symbol=BTCUSDT")
        return {
            "source": "Binance",
            "timeframe": timeframe,
            "fetched_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "live_price": float(t["price"]),
            "closed_bars": [c for c in candles if c["closed"]],
            "forming_bars": [c for c in candles if not c["closed"]],
        }
    except Exception as exc:
        errors.append(f"Binance: {exc}")

    # 3. Kraken fallback
    try:
        mins = _kraken_minutes(timeframe)
        data = _fetch_json(f"https://api.kraken.com/0/public/OHLC?pair=XBTUSDT&interval={mins}")
        pair_key = [k for k in data["result"] if k != "last"][0]
        rows = data["result"][pair_key]
        candles = []
        bar_sec = mins * 60
        for row in rows:
            open_s = int(row[0])
            dt_open = datetime.datetime.fromtimestamp(open_s, tz=datetime.timezone.utc)
            dt_close = datetime.datetime.fromtimestamp(open_s + bar_sec, tz=datetime.timezone.utc)
            candles.append({
                "ts_utc": dt_open.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "date": dt_open.strftime("%Y-%m-%d"),
                "open_ms": open_s * 1000,
                "closed": now_utc >= dt_close,
                "open": float(row[1]),
                "high": float(row[2]),
                "low": float(row[3]),
                "close": float(row[4]),
                "volume": float(row[6]),
            })
        t = _fetch_json("https://api.kraken.com/0/public/Ticker?pair=XBTUSDT")
        return {
            "source": "Kraken",
            "timeframe": timeframe,
            "fetched_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "live_price": float(t["result"][pair_key]["c"][0]),
            "closed_bars": [c for c in candles if c["closed"]],
            "forming_bars": [c for c in candles if not c["closed"]],
        }
    except Exception as exc:
        errors.append(f"Kraken: {exc}")

    raise RuntimeError("All candle sources failed: " + " | ".join(errors))


def fetch_dxy() -> dict[str, Any]:
    """Fetch DXY daily closes from Yahoo Finance; returns DATA_GAP on failure."""
    try:
        dxy = _fetch_json("https://query1.finance.yahoo.com/v8/finance/chart/DX-Y.NYB?range=2mo&interval=1d")
        res = dxy["chart"]["result"][0]
        ts = res["timestamp"]
        cl = res["indicators"]["quote"][0]["close"]
        pairs = []
        for t, c in zip(ts, cl):
            if c is not None:
                dt = datetime.datetime.fromtimestamp(t, tz=datetime.timezone.utc).strftime("%Y-%m-%d")
                pairs.append((dt, round(float(c), 3)))
        if len(pairs) < 6:
            return {"status": "DATA_GAP", "error": "Insufficient DXY observations"}
        latest_date, latest_val = pairs[-1]
        chg_5d = round((latest_val / pairs[-6][1] - 1) * 100, 2)
        chg_20d = round((latest_val / pairs[-21][1] - 1) * 100, 2) if len(pairs) >= 21 else None
        direction = "RISING" if chg_5d > 0.15 else ("FALLING" if chg_5d < -0.15 else "FLAT")
        return {
            "status": "OK",
            "date": latest_date,
            "value": latest_val,
            "chg_5d_pct": chg_5d,
            "chg_20d_pct": chg_20d,
            "direction": direction,
        }
    except Exception as exc:
        return {"status": "DATA_GAP", "error": str(exc)}


def fetch_dfii10() -> dict[str, Any]:
    """Fetch US 10Y real yield (FRED DFII10) via API key or CSV; returns DATA_GAP on failure."""
    api_key = os.environ.get("FRED_API_KEY", "").strip()
    api_err = None
    if api_key:
        url = (
            "https://api.stlouisfed.org/fred/series/observations"
            f"?series_id=DFII10&api_key={api_key}&file_type=json&sort_order=desc&limit=45"
        )
        for attempt in range(2):
            try:
                data = _fetch_json(url, timeout=18)
                obs = [
                    (o["date"], float(o["value"]))
                    for o in reversed(data.get("observations", []))
                    if o.get("value") not in (None, ".")
                ]
                if len(obs) >= 6:
                    latest_date, latest_val = obs[-1]
                    chg_5d = round(latest_val - obs[-6][1], 3)
                    chg_20d = round(latest_val - obs[-21][1], 3) if len(obs) >= 21 else None
                    direction = "RISING" if chg_5d > 0.02 else ("FALLING" if chg_5d < -0.02 else "FLAT")
                    return {
                        "status": "OK",
                        "source": "FRED API",
                        "date": latest_date,
                        "value": latest_val,
                        "chg_5d_pp": chg_5d,
                        "chg_20d_pp": chg_20d,
                        "direction": direction,
                    }
            except Exception as exc:
                api_err = str(exc)

    try:
        csv_text = _fetch_text("https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFII10", timeout=15)
        lines = [
            ln.strip()
            for ln in csv_text.splitlines()
            if ln.strip() and not ln.startswith("DATE") and not ln.startswith("observation_date")
        ]
        obs = []
        for ln in lines[-45:]:
            parts = ln.split(",")
            if len(parts) == 2 and parts[1] != ".":
                obs.append((parts[0], float(parts[1])))
        if len(obs) < 6:
            return {"status": "DATA_GAP", "error": "Insufficient DFII10 observations"}
        latest_date, latest_val = obs[-1]
        chg_5d = round(latest_val - obs[-6][1], 3)
        chg_20d = round(latest_val - obs[-21][1], 3) if len(obs) >= 21 else None
        direction = "RISING" if chg_5d > 0.02 else ("FALLING" if chg_5d < -0.02 else "FLAT")
        return {
            "status": "OK",
            "source": "FRED CSV",
            "date": latest_date,
            "value": latest_val,
            "chg_5d_pp": chg_5d,
            "chg_20d_pp": chg_20d,
            "direction": direction,
        }
    except Exception as exc:
        err = f"API: {api_err} | CSV: {exc}" if api_err else str(exc)
        return {"status": "DATA_GAP", "error": err}


def fetch_etf_flows(etf_override_path: str | None = None) -> dict[str, Any]:
    """Load 20D BTC spot ETF netflows if provided, otherwise explicitly declare DATA_GAP."""
    path = etf_override_path or os.environ.get("GATE_ETF_JSON", "").strip()
    if path and os.path.exists(path):
        try:
            data = json.loads(open(path, "r", encoding="utf-8").read())
            val = data.get("netflow_20d_usd_m")
            if val is not None:
                direction = "OUTFLOWS" if val < 0 else ("INFLOWS" if val > 0 else "NEUTRAL")
                return {
                    "status": "OK",
                    "as_of": data.get("as_of"),
                    "netflow_20d_usd_m": float(val),
                    "direction": direction,
                    "source": data.get("source", "local"),
                }
        except Exception as exc:
            return {"status": "DATA_GAP", "error": str(exc)}

    return {
        "status": "DATA_GAP",
        "error": "No automated 20D BTC spot ETF netflow feed configured (never zero-filled)",
    }


def collect_all(etf_override_path: str | None = None) -> dict[str, Any]:
    """Collect closed 1D/4H BTC candles and macro inputs in one snapshot."""
    bars_1d = fetch_candles("1d", limit=250)
    bars_4h = fetch_candles("4h", limit=60)
    return {
        "btc_1d": bars_1d,
        "btc_4h": bars_4h,
        "dxy": fetch_dxy(),
        "dfii10": fetch_dfii10(),
        "etf_flows": fetch_etf_flows(etf_override_path),
    }
