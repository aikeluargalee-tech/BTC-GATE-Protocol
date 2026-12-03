"""Closed-bar technical indicators, OBSERVED anchors, and sweep/rejection detectors."""

from __future__ import annotations

from typing import Any


def ema(values: list[float], period: int) -> float:
    """Compute exponential moving average on closed values."""
    if len(values) < period:
        raise ValueError(f"Need at least {period} closed bars for EMA{period}")
    k = 2.0 / (period + 1)
    val = sum(values[:period]) / period
    for v in values[period:]:
        val = v * k + val * (1 - k)
    return val


def sma(values: list[float], period: int) -> float:
    """Compute simple moving average on closed values."""
    if len(values) < period:
        raise ValueError(f"Need at least {period} closed bars for SMA{period}")
    return sum(values[-period:]) / period


def atr(candles: list[dict[str, Any]], period: int = 14) -> float:
    """Compute Wilder ATR14 on closed bars."""
    if len(candles) < period + 1:
        raise ValueError(f"Need at least {period + 1} closed bars for ATR{period}")
    trs: list[float] = []
    for i in range(1, len(candles)):
        h = candles[i]["high"]
        l = candles[i]["low"]
        pc = candles[i - 1]["close"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    val = sum(trs[:period]) / period
    for tr in trs[period:]:
        val = (val * (period - 1) + tr) / period
    return val


def find_pivots(candles: list[dict[str, Any]], left_right: int = 3) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Identify OBSERVED closed-bar fractal swing highs and lows."""
    highs: list[dict[str, Any]] = []
    lows: list[dict[str, Any]] = []
    n = len(candles)
    for i in range(left_right, n - left_right):
        h = candles[i]["high"]
        l = candles[i]["low"]
        if all(h >= candles[i - j]["high"] and h > candles[i + j]["high"] for j in range(1, left_right + 1)):
            highs.append({"date": candles[i]["date"], "price": h, "tag": "OBSERVED"})
        if all(l <= candles[i - j]["low"] and l < candles[i + j]["low"] for j in range(1, left_right + 1)):
            lows.append({"date": candles[i]["date"], "price": l, "tag": "OBSERVED"})
    return highs, lows


def select_anchors(
    closed_1d: list[dict[str, Any]],
    ref_price: float,
    lookback: int = 120,
    left_right: int = 3,
) -> dict[str, Any]:
    """Select at most 3 OBSERVED Anchor levels: resistance, support, and invalidation."""
    window = closed_1d[-lookback:]
    highs, lows = find_pivots(window, left_right=left_right)

    # Upside resistance: most recent OBSERVED swing high above ref_price (or highest recent if above all)
    above_highs = [p for p in highs if p["price"] > ref_price]
    resistance = above_highs[-1] if above_highs else (highs[-1] if highs else None)

    # Invalidation: lowest OBSERVED swing low in the recent structure window (last 45 bars, else full window)
    recent_lows = [p for p in lows if p["date"] >= window[-min(45, len(window))]["date"]] or lows
    invalidation = min(recent_lows, key=lambda p: p["price"]) if recent_lows else None

    # Downside support: most recent OBSERVED swing low below ref_price and strictly above invalidation
    below_lows = [
        p for p in lows
        if p["price"] < ref_price and (invalidation is None or p["price"] > invalidation["price"])
    ]
    support = below_lows[-1] if below_lows else invalidation

    return {
        "resistance": resistance,
        "support": support,
        "invalidation": invalidation,
        "swing_highs": highs[-6:],
        "swing_lows": lows[-6:],
    }


def detect_sweep_and_reclaim(
    closed_4h: list[dict[str, Any]],
    level: float,
    side: str = "SUPPORT",
    max_bars: int = 3,
) -> dict[str, Any]:
    """Check if recent closed 4H bars swept beyond `level` and closed back inside within `max_bars`."""
    recent = closed_4h[-(max_bars + 2):]
    if len(recent) < 2:
        return {"confirmed": False, "reason": "Insufficient closed 4H bars"}

    last_bar = recent[-1]
    if side == "SUPPORT":
        swept = any(b["low"] < level for b in recent[-max_bars:])
        reclaimed = last_bar["close"] > level
        if swept and reclaimed:
            sweep_low = min(b["low"] for b in recent[-max_bars:])
            return {"confirmed": True, "sweep_extreme": sweep_low, "reclaim_bar": last_bar["ts_utc"]}
    else:
        swept = any(b["high"] > level for b in recent[-max_bars:])
        reclaimed = last_bar["close"] < level
        if swept and reclaimed:
            sweep_high = max(b["high"] for b in recent[-max_bars:])
            return {"confirmed": True, "sweep_extreme": sweep_high, "reclaim_bar": last_bar["ts_utc"]}

    return {"confirmed": False, "reason": f"No closed 4H sweep-and-reclaim at {level}"}


def detect_rejection(closed_4h: list[dict[str, Any]], level: float, max_bars: int = 3) -> dict[str, Any]:
    """Check for closed-bar rejection at upside resistance (wick test + close below level)."""
    recent = closed_4h[-max_bars:]
    if not recent:
        return {"confirmed": False, "reason": "No closed 4H bars"}
    last_bar = recent[-1]
    tested = any(b["high"] >= level * 0.995 for b in recent)
    rejected = last_bar["close"] < level
    if tested and rejected:
        return {
            "confirmed": True,
            "rejection_high": max(b["high"] for b in recent),
            "close_bar": last_bar["ts_utc"],
        }
    return {"confirmed": False, "reason": f"No closed 4H rejection at {level}"}
