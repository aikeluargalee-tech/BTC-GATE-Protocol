"""Read-only market and macro data fetchers (closed UTC bars only)."""

from __future__ import annotations

import datetime
import json
import os
import time
import urllib.error
import urllib.request
from typing import Any

UA = {"User-Agent": "Mozilla/5.0 (compatible; BTC-GATE-Protocol/1.2)"}
NAVIGATOR_METRICS_URL = "https://aikeluargalee-tech.github.io/BTC-AI-Navigator/metrics.json"
TREASURY_REAL_YIELD_CSV = (
    "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
    "daily-treasury-rates.csv/2026/all?type=daily_treasury_real_yield_curve&"
    "field_tdr_date_value=2026&page&_format=csv"
)


def _fetch_json(url: str, timeout: int = 12) -> Any:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _fetch_json_retry(url: str, timeout: int = 8, retries: int = 1, cache_bust: bool = False) -> Any:
    """Fetch JSON with short timeout, one retry, and optional cache-busting query."""
    last_exc: Exception | None = None
    attempts = retries + 1
    for attempt in range(attempts):
        bust_url = url
        if cache_bust:
            sep = "&" if "?" in url else "?"
            bust_url = f"{url}{sep}_cb={int(time.time() * 1000)}-{attempt}"
        try:
            return _fetch_json(bust_url, timeout=timeout)
        except Exception as exc:  # pragma: no cover - exercised via callers
            last_exc = exc
            if attempt < attempts - 1:
                time.sleep(0.2)
    assert last_exc is not None
    raise last_exc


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
            "source": "Yahoo Finance (DX-Y.NYB)",
            "date": latest_date,
            "value": latest_val,
            "chg_5d_pct": chg_5d,
            "chg_20d_pct": chg_20d,
            "direction": direction,
        }
    except Exception as exc:
        return {"status": "DATA_GAP", "error": str(exc)}


def _dfii10_direction(chg_5d: float) -> str:
    return "RISING" if chg_5d > 0.02 else ("FALLING" if chg_5d < -0.02 else "FLAT")


def _dfii10_result(obs: list[tuple[str, float]], source: str) -> dict[str, Any]:
    if len(obs) < 6:
        return {"status": "DATA_GAP", "error": f"Insufficient DFII10 observations ({source})"}
    latest_date, latest_val = obs[-1]
    chg_5d = round(latest_val - obs[-6][1], 3)
    chg_20d = round(latest_val - obs[-21][1], 3) if len(obs) >= 21 else None
    return {
        "status": "OK",
        "source": source,
        "date": latest_date,
        "value": latest_val,
        "chg_5d_pp": chg_5d,
        "chg_20d_pp": chg_20d,
        "direction": _dfii10_direction(chg_5d),
    }


def _fetch_dfii10_treasury() -> dict[str, Any]:
    """Fallback: US Treasury daily real yield curve CSV (10 YR column)."""
    csv_text = _fetch_text(TREASURY_REAL_YIELD_CSV, timeout=12)
    lines = [ln.strip() for ln in csv_text.splitlines() if ln.strip()]
    if len(lines) < 2:
        return {"status": "DATA_GAP", "error": "Treasury CSV empty"}
    header = [h.strip().strip('"') for h in lines[0].split(",")]
    try:
        date_idx = header.index("Date")
        ten_idx = header.index("10 YR")
    except ValueError as exc:
        return {"status": "DATA_GAP", "error": f"Treasury CSV missing column: {exc}"}

    obs_desc: list[tuple[str, float]] = []
    for ln in lines[1:]:
        parts = [p.strip().strip('"') for p in ln.split(",")]
        if len(parts) <= max(date_idx, ten_idx):
            continue
        raw_date = parts[date_idx]
        raw_val = parts[ten_idx]
        if not raw_date or raw_val in ("", ".", "N/A"):
            continue
        try:
            dt = datetime.datetime.strptime(raw_date, "%m/%d/%Y")
            val = float(raw_val)
        except Exception:
            continue
        obs_desc.append((dt.strftime("%Y-%m-%d"), val))
    obs = list(reversed(obs_desc))
    return _dfii10_result(obs, "US Treasury Real Yield Curve (10Y)")


def fetch_dfii10() -> dict[str, Any]:
    """Fetch US 10Y real yield: quick FRED attempts first, then Treasury CSV fallback."""
    errors: list[str] = []
    api_key = os.environ.get("FRED_API_KEY", "").strip()
    if api_key:
        url = (
            "https://api.stlouisfed.org/fred/series/observations"
            f"?series_id=DFII10&api_key={api_key}&file_type=json&sort_order=desc&limit=45"
        )
        try:
            data = _fetch_json(url, timeout=8)
            obs = [
                (o["date"], float(o["value"]))
                for o in reversed(data.get("observations", []))
                if o.get("value") not in (None, ".")
            ]
            result = _dfii10_result(obs, "FRED API (DFII10)")
            if result.get("status") == "OK":
                return result
            errors.append(f"FRED API: {result.get('error', 'insufficient')}")
        except Exception as exc:
            errors.append(f"FRED API: {exc}")

    try:
        csv_text = _fetch_text("https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFII10", timeout=8)
        lines = [
            ln.strip()
            for ln in csv_text.splitlines()
            if ln.strip() and not ln.startswith("DATE") and not ln.startswith("observation_date")
        ]
        obs = []
        for ln in lines[-45:]:
            parts = ln.split(",")
            if len(parts) == 2 and parts[1] != ".":
                try:
                    obs.append((parts[0], float(parts[1])))
                except Exception:
                    continue
        result = _dfii10_result(obs, "FRED CSV (DFII10)")
        if result.get("status") == "OK":
            return result
        errors.append(f"FRED CSV: {result.get('error', 'insufficient')}")
    except Exception as exc:
        errors.append(f"FRED CSV: {exc}")

    try:
        treasury = _fetch_dfii10_treasury()
        if treasury.get("status") == "OK":
            return treasury
        errors.append(f"Treasury: {treasury.get('error', 'insufficient')}")
    except Exception as exc:
        errors.append(f"Treasury: {exc}")

    return {"status": "DATA_GAP", "error": " | ".join(errors) if errors else "DFII10 unavailable"}


def _etf_direction(netflow_20d_usd_m: float) -> str:
    if netflow_20d_usd_m < 0:
        return "OUTFLOWS"
    if netflow_20d_usd_m > 0:
        return "INFLOWS"
    return "NEUTRAL"


def _parse_etf_override(data: dict[str, Any], source: str = "local") -> dict[str, Any]:
    val = data.get("netflow_20d_usd_m")
    if val is None:
        return {"status": "DATA_GAP", "error": "Override missing netflow_20d_usd_m"}
    try:
        net_m = float(val)
    except Exception:
        return {"status": "DATA_GAP", "error": "Override netflow_20d_usd_m malformed"}
    result: dict[str, Any] = {
        "status": "OK",
        "netflow_20d_usd_m": net_m,
        "direction": _etf_direction(net_m),
        "source": data.get("source", source),
    }
    for k in ("as_of", "window_20d_start", "window_20d_end", "trading_days_20d", "excludes"):
        if data.get(k) is not None:
            result[k] = data[k]
    return result


def _parse_navigator_etf(metrics: Any) -> dict[str, Any]:
    if not isinstance(metrics, dict):
        return {"status": "DATA_GAP", "error": "Navigator metrics malformed (not object)"}
    flows = metrics.get("flows")
    if not isinstance(flows, dict):
        return {"status": "DATA_GAP", "error": "Navigator metrics missing flows"}
    etf = flows.get("us_spot_etf_netflow_usd")
    if not isinstance(etf, dict):
        return {"status": "DATA_GAP", "error": "Navigator metrics missing flows.us_spot_etf_netflow_usd"}

    raw_20d = etf.get("20d")
    start = etf.get("window_20d_start")
    end = etf.get("window_20d_end")
    trading_days = etf.get("trading_days_20d")
    if raw_20d is None:
        return {"status": "DATA_GAP", "error": "Navigator ETF 20d missing"}
    if not isinstance(start, str) or not start.strip():
        return {"status": "DATA_GAP", "error": "Navigator ETF window_20d_start missing"}
    if not isinstance(end, str) or not end.strip():
        return {"status": "DATA_GAP", "error": "Navigator ETF window_20d_end missing"}
    if trading_days is None:
        return {"status": "DATA_GAP", "error": "Navigator ETF trading_days_20d missing"}
    try:
        net_usd = float(raw_20d)
        trading_days_int = int(trading_days)
    except Exception:
        return {"status": "DATA_GAP", "error": "Navigator ETF 20d/trading_days malformed"}
    if trading_days_int <= 0:
        return {"status": "DATA_GAP", "error": "Navigator ETF trading_days_20d invalid"}

    # Provenance freshness: do not infer stale windows; declare gap.
    try:
        end_date = datetime.date.fromisoformat(end[:10])
        age_days = (datetime.datetime.now(datetime.timezone.utc).date() - end_date).days
        if age_days > 10:
            return {
                "status": "DATA_GAP",
                "error": f"Navigator ETF window stale (window_20d_end={end}, age_days={age_days})",
            }
    except Exception:
        return {"status": "DATA_GAP", "error": "Navigator ETF window_20d_end malformed"}

    net_m = round(net_usd / 1_000_000.0, 2)
    result: dict[str, Any] = {
        "status": "OK",
        "netflow_20d_usd_m": net_m,
        "direction": _etf_direction(net_m),
        "source": f"BTC-AI-Navigator metrics.json ({etf.get('source', 'unknown')})",
        "window_20d_start": start,
        "window_20d_end": end,
        "trading_days_20d": trading_days_int,
    }
    if etf.get("excludes") is not None:
        result["excludes"] = etf["excludes"]
    if etf.get("ts") is not None:
        result["as_of_ts"] = etf["ts"]
    return result


def fetch_etf_flows(
    etf_override_path: str | None = None,
    navigator_url: str | None = None,
) -> dict[str, Any]:
    """Load 20D BTC spot ETF netflows: local override -> Navigator metrics.json -> DATA_GAP."""
    path = etf_override_path or os.environ.get("GATE_ETF_JSON", "").strip()
    if path and os.path.exists(path):
        try:
            data = json.loads(open(path, "r", encoding="utf-8").read())
            return _parse_etf_override(data, source=data.get("source", "local"))
        except Exception as exc:
            return {"status": "DATA_GAP", "error": f"Override unreadable/malformed: {exc}"}

    url = navigator_url or os.environ.get("GATE_NAVIGATOR_METRICS_URL", NAVIGATOR_METRICS_URL)
    try:
        metrics = _fetch_json_retry(url, timeout=8, retries=1, cache_bust=True)
        parsed = _parse_navigator_etf(metrics)
        if parsed.get("status") == "OK":
            return parsed
        return {"status": "DATA_GAP", "error": parsed.get("error", "Navigator ETF unavailable")}
    except Exception as exc:
        return {"status": "DATA_GAP", "error": f"Navigator ETF unavailable: {exc}"}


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
