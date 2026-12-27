"""GATE Protocol v1.2 decision engine: strict G -> A -> T -> E evaluation."""

from __future__ import annotations

import datetime
from typing import Any

from btc_gate.compute import (
    atr,
    detect_rejection,
    detect_sweep_and_reclaim,
    ema,
    select_anchors,
    sma,
)


def _parse_utc(ts: str) -> datetime.datetime:
    return datetime.datetime.fromisoformat(ts.replace("Z", "+00:00"))


def evaluate_gatekeeper(
    now_utc: datetime.datetime,
    last_closed_1d_date: str,
    calendar: dict[str, Any],
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """Layer G: evaluate Tier-1 (48h), Tier-2 (24h), and manual 4h shock cooldown."""
    gk_cfg = cfg["gatekeeper"]
    t1_h = float(gk_cfg["tier1_window_hours"])
    t2_h = float(gk_cfg["tier2_window_hours"])
    shock_h = float(gk_cfg["shock_cooldown_hours"])

    # Manual shock / panic rule
    shock = calendar.get("manual_shock", {})
    if shock.get("active"):
        trig = shock.get("triggered_utc")
        hours_since = None
        if trig:
            hours_since = (now_utc - _parse_utc(trig)).total_seconds() / 3600.0
        return {
            "status": "BLOCKED",
            "tier": "SHOCK",
            "reason": f"Manual shock active ({shock.get('headline', 'unspecified')}); {shock_h:.0f}h cooldown + 1D close required",
            "hours_since_shock": round(hours_since, 2) if hours_since is not None else None,
            "size_multiplier": 0.0,
        }

    active_events: list[dict[str, Any]] = []
    for ev in calendar.get("events", []):
        ev_dt = _parse_utc(ev["timestamp_utc"])
        tier = int(ev.get("tier", 1))
        window_h = t1_h if tier == 1 else t2_h
        delta_h = (ev_dt - now_utc).total_seconds() / 3600.0
        ev_date = ev_dt.strftime("%Y-%m-%d")

        # Pre-event window OR post-event before that event's UTC day has closed
        in_pre_window = 0 <= delta_h <= window_h
        in_post_window = delta_h < 0 and abs(delta_h) <= window_h and last_closed_1d_date < ev_date
        if in_pre_window or in_post_window:
            active_events.append({
                "name": ev["name"],
                "tier": tier,
                "timestamp_utc": ev["timestamp_utc"],
                "hours_to_event": round(delta_h, 1),
            })

    if active_events:
        top = sorted(active_events, key=lambda x: (x["tier"], abs(x["hours_to_event"])))[0]
        return {
            "status": "EVENT_WINDOW",
            "tier": f"TIER_{top['tier']}",
            "reason": f"{top['name']} (Tier {top['tier']}, {top['hours_to_event']:+.1f}h) — stand down until post-event 1D UTC close",
            "active_events": active_events,
            "size_multiplier": 0.5 if top["tier"] == 2 else 0.0,
        }

    events = calendar.get("events", [])
    if not events or all(_parse_utc(ev["timestamp_utc"]) < now_utc for ev in events):
        return {
            "status": "EVENT_COVERAGE_INCOMPLETE",
            "tier": "GAP",
            "reason": "calendar.json has no upcoming scheduled events; update calendar.json before trading",
            "active_events": [],
            "size_multiplier": 0.0,
        }

    return {
        "status": "CLEAR",
        "tier": "NONE",
        "reason": "No qualifying Tier-1/Tier-2 event in window",
        "active_events": [],
        "size_multiplier": 1.0,
    }


def classify_trend(
    closed_1d: list[dict[str, Any]],
    ema21_val: float,
    sma200_val: float,
    anchors: dict[str, Any],
) -> dict[str, Any]:
    """Layer T: classify BEAR / BULL / RANGE strictly from closed 1D UTC bars."""
    last_close = closed_1d[-1]["close"]
    pct_ema21 = round((last_close / ema21_val - 1) * 100, 2)
    pct_sma200 = round((last_close / sma200_val - 1) * 100, 2)

    highs = [p["price"] for p in anchors.get("swing_highs", [])[-3:]]
    descending_highs = len(highs) >= 2 and highs[-1] < highs[-2]
    rising_highs = len(highs) >= 2 and highs[-1] > highs[-2]

    if last_close < ema21_val and last_close < sma200_val:
        state = "BEAR"
        note = "Price below 1D EMA21 & SMA200" + (" with descending swings" if descending_highs else "")
    elif last_close > ema21_val and last_close > sma200_val:
        state = "BULL"
        note = "Price above 1D EMA21 & SMA200" + (" with rising swings" if rising_highs else "")
    else:
        state = "RANGE"
        if last_close < sma200_val and descending_highs:
            note = "Mixed EMA21/SMA200 alignment: bearish macro structure (below SMA200, descending highs) with short-term EMA21 reclaim"
        elif last_close > sma200_val and rising_highs:
            note = "Mixed EMA21/SMA200 alignment: bullish macro structure (above SMA200, rising highs) with short-term EMA21 pullback"
        else:
            note = "Mixed EMA21/SMA200 alignment (fade edges only, reduced size)"

    return {
        "state": state,
        "note": note,
        "ema21": round(ema21_val, 2),
        "sma200": round(sma200_val, 2),
        "pct_vs_ema21": pct_ema21,
        "pct_vs_sma200": pct_sma200,
    }


def classify_economy(macro: dict[str, Any]) -> dict[str, Any]:
    """Layer E: classify ALL_HOSTILE / ALL_FRIENDLY / MIXED and declare any DATA_GAP."""
    dxy = macro["dxy"]
    dfii10 = macro["dfii10"]
    etf = macro["etf_flows"]

    gaps: list[str] = []
    if dxy.get("status") != "OK":
        gaps.append("dxy")
    if dfii10.get("status") != "OK":
        gaps.append("dfii10")
    if etf.get("status") != "OK":
        gaps.append("etf_20d_netflows")

    dxy_dir = dxy.get("direction", "DATA_GAP")
    real_dir = dfii10.get("direction", "DATA_GAP")
    etf_dir = etf.get("direction", "DATA_GAP")

    hostile_votes = sum([
        dxy_dir == "RISING",
        real_dir == "RISING",
        etf_dir == "OUTFLOWS",
    ])
    friendly_votes = sum([
        dxy_dir == "FALLING",
        real_dir == "FALLING",
        etf_dir == "INFLOWS",
    ])

    if not gaps and hostile_votes == 3:
        state = "ALL_HOSTILE"
    elif not gaps and friendly_votes == 3:
        state = "ALL_FRIENDLY"
    elif hostile_votes >= 2 and friendly_votes == 0:
        state = "HOSTILE_PARTIAL"
    else:
        state = "MIXED"

    return {
        "state": state,
        "data_gaps": gaps,
        "dxy": dxy,
        "dfii10": dfii10,
        "etf_flows": etf,
    }


def evaluate_gate(snapshot: dict[str, Any], calendar: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """Run full GATE v1.2 G -> A -> T -> E evaluation on a collected snapshot."""
    now_utc = _parse_utc(snapshot["btc_1d"]["fetched_utc"])
    closed_1d = snapshot["btc_1d"]["closed_bars"]
    closed_4h = snapshot["btc_4h"]["closed_bars"]
    live_price = float(snapshot["btc_1d"]["live_price"])
    last_1d = closed_1d[-1]
    closes_1d = [b["close"] for b in closed_1d]

    # Precompute closed-bar indicators & OBSERVED anchors (never from forming candle)
    ema21_val = ema(closes_1d, 21)
    sma200_val = sma(closes_1d, 200)
    atr14_val = atr(closed_1d, 14)

    a_cfg = cfg["anchors"]
    anchors = select_anchors(
        closed_1d,
        ref_price=last_1d["close"],
        lookback=int(a_cfg["lookback_1d_bars"]),
        left_right=int(a_cfg["pivot_left_right"]),
    )

    layer_g = evaluate_gatekeeper(now_utc, last_1d["date"], calendar, cfg)
    layer_t = classify_trend(closed_1d, ema21_val, sma200_val, anchors)
    layer_e = classify_economy(snapshot)

    res_lvl = anchors["resistance"]["price"] if anchors["resistance"] else None
    sup_lvl = anchors["support"]["price"] if anchors["support"] else None
    inv_lvl = anchors["invalidation"]["price"] if anchors["invalidation"] else None

    tol_pct = float(a_cfg["touch_tolerance_pct"]) / 100.0
    sweep_max = int(a_cfg["sweep_max_bars"])
    round_trip_cost_pct = 2.0 * float(cfg["fee_per_side_pct"]) + float(cfg["slippage_roundtrip_pct"])
    min_target_pct = round_trip_cost_pct * float(cfg["min_target_multiple"])

    # v1.2 Protective Trim Exemption: closed 1D break below Invalidation bypasses Layer G entry block
    if inv_lvl is not None and last_1d["close"] < inv_lvl:
        verdict = "PROTECTIVE_TRIM"
        band_status = f"INVALIDATION_BROKEN (< {inv_lvl:,.1f})"
        reason = f"Closed 1D bar ({last_1d['date']}) closed at ${last_1d['close']:,.1f} below invalidation ${inv_lvl:,.1f} (exempt from Layer G)"
        plan = {
            "archetype": "Protective Trim",
            "action": "REDUCE_BTC_TACTICAL",
            "entry_zone": f"Spot market / tight limit near ${live_price:,.1f}",
            "invalidation": f"Reclaim above ${inv_lvl:,.1f} on 1D UTC close",
            "size_note": "Per pre-written protective trim rules (exempt from Layer G blackout)",
        }
        return _bundle(snapshot, last_1d, live_price, atr14_val, anchors, layer_g, band_status, layer_t, layer_e, verdict, reason, plan, round_trip_cost_pct, min_target_pct)

    # Strict Layer G block for new entries
    if layer_g["status"] != "CLEAR":
        band_status = _describe_band(live_price, res_lvl, sup_lvl, inv_lvl, tol_pct)
        return _bundle(
            snapshot, last_1d, live_price, atr14_val, anchors, layer_g, band_status, layer_t, layer_e,
            verdict="WAIT",
            reason=f"Gatekeeper ({layer_g['tier']}): {layer_g['reason']}",
            plan=None,
            round_trip_cost_pct=round_trip_cost_pct,
            min_target_pct=min_target_pct,
        )

    # Layer A: Band interaction
    band_status = _describe_band(live_price, res_lvl, sup_lvl, inv_lvl, tol_pct)
    near_res = res_lvl is not None and abs(live_price - res_lvl) / res_lvl <= tol_pct
    near_sup = sup_lvl is not None and abs(live_price - sup_lvl) / sup_lvl <= tol_pct

    if not near_res and not near_sup:
        if inv_lvl is not None and live_price < inv_lvl:
            return _bundle(
                snapshot, last_1d, live_price, atr14_val, anchors, layer_g, band_status, layer_t, layer_e,
                verdict="WATCH",
                reason=f"Live price ${live_price:,.1f} below invalidation ${inv_lvl:,.1f}; awaiting 1D UTC close for Protective Trim",
                plan=None,
                round_trip_cost_pct=round_trip_cost_pct,
                min_target_pct=min_target_pct,
            )
        if sup_lvl is not None and live_price < sup_lvl:
            return _bundle(
                snapshot, last_1d, live_price, atr14_val, anchors, layer_g, band_status, layer_t, layer_e,
                verdict="WATCH",
                reason=f"Live price ${live_price:,.1f} below support ${sup_lvl:,.1f}; awaiting closed 4H reclaim or 1D close",
                plan=None,
                round_trip_cost_pct=round_trip_cost_pct,
                min_target_pct=min_target_pct,
            )
        if res_lvl is not None and live_price > res_lvl:
            return _bundle(
                snapshot, last_1d, live_price, atr14_val, anchors, layer_g, band_status, layer_t, layer_e,
                verdict="WATCH",
                reason=f"Live price ${live_price:,.1f} above resistance ${res_lvl:,.1f}; awaiting closed-bar confirmation",
                plan=None,
                round_trip_cost_pct=round_trip_cost_pct,
                min_target_pct=min_target_pct,
            )
        return _bundle(
            snapshot, last_1d, live_price, atr14_val, anchors, layer_g, band_status, layer_t, layer_e,
            verdict="WAIT",
            reason="Mid-range between OBSERVED Anchors; alerts set",
            plan=None,
            round_trip_cost_pct=round_trip_cost_pct,
            min_target_pct=min_target_pct,
        )

    # Price is touching an Anchor -> check closed 4H confirmation
    if near_sup and sup_lvl is not None:
        sweep = detect_sweep_and_reclaim(closed_4h, sup_lvl, side="SUPPORT", max_bars=sweep_max)
        if not sweep["confirmed"]:
            return _bundle(
                snapshot, last_1d, live_price, atr14_val, anchors, layer_g, band_status, layer_t, layer_e,
                verdict="WATCH",
                reason=f"Touching support ${sup_lvl:,.1f}; awaiting closed 4H sweep-and-reclaim",
                plan=None,
                round_trip_cost_pct=round_trip_cost_pct,
                min_target_pct=min_target_pct,
            )
        # Layer T & E sizing for LONG
        size_mult = 1.0
        archetype = "Rotation Buy (USDT -> BTC)"
        if layer_t["state"] == "BEAR":
            archetype = "Countertrend Buy (Bear Trend)"
            size_mult *= 0.5
        elif layer_t["state"] == "RANGE":
            size_mult *= 0.5
        if layer_e["state"] in ("ALL_HOSTILE", "HOSTILE_PARTIAL"):
            size_mult *= 0.5
        if size_mult < float(cfg["sizing"]["min_tradeable_multiplier"]):
            return _bundle(
                snapshot, last_1d, live_price, atr14_val, anchors, layer_g, band_status, layer_t, layer_e,
                verdict="WAIT",
                reason="Size multiplier below min_tradeable_multiplier under Bear + All Hostile",
                plan=None,
                round_trip_cost_pct=round_trip_cost_pct,
                min_target_pct=min_target_pct,
            )
        target_pct = ((res_lvl / live_price) - 1) * 100 if res_lvl else 0.0
        if res_lvl and target_pct < min_target_pct:
            return _bundle(
                snapshot, last_1d, live_price, atr14_val, anchors, layer_g, band_status, layer_t, layer_e,
                verdict="WAIT",
                reason=f"Target move {target_pct:.2f}% < fee bar {min_target_pct:.2f}%",
                plan=None,
                round_trip_cost_pct=round_trip_cost_pct,
                min_target_pct=min_target_pct,
            )
        risk_pct = round(float(cfg["sizing"]["default_risk_pct"]) * size_mult, 2)
        plan = {
            "archetype": archetype,
            "action": "STAGED_LIMIT_BUY",
            "entry_zone": f"${sup_lvl * 0.995:,.1f} – ${sup_lvl * 1.002:,.1f}",
            "invalidation": f"${min(sweep['sweep_extreme'], inv_lvl or sweep['sweep_extreme']) - 0.25 * atr14_val:,.1f} (1D close below)",
            "target_zone": f"${res_lvl:,.1f}" if res_lvl else "Next OBSERVED resistance",
            "risk_pct_portfolio": risk_pct,
            "max_usdt_cap_pct": round(float(cfg["sizing"]["max_usdt_allocation_pct"]) * size_mult, 1),
            "staged_rule": "Initial 0.5x tranche; second 0.5x only after 3+ closed 1D bars hold above support" if layer_e["state"] == "ALL_HOSTILE" else "Staged limit ladder",
        }
        return _bundle(
            snapshot, last_1d, live_price, atr14_val, anchors, layer_g, band_status, layer_t, layer_e,
            verdict="EXECUTABLE_WITH_RULES",
            reason=f"{archetype} armed via 4H sweep-and-reclaim at ${sup_lvl:,.1f}",
            plan=plan,
            round_trip_cost_pct=round_trip_cost_pct,
            min_target_pct=min_target_pct,
        )

    # Near resistance -> Rotation Sell check
    if near_res and res_lvl is not None:
        if layer_t["state"] == "BULL":
            return _bundle(
                snapshot, last_1d, live_price, atr14_val, anchors, layer_g, band_status, layer_t, layer_e,
                verdict="WATCH",
                reason=f"At resistance ${res_lvl:,.1f} in BULL trend (guard against premature top-calling)",
                plan=None,
                round_trip_cost_pct=round_trip_cost_pct,
                min_target_pct=min_target_pct,
            )
        rej = detect_rejection(closed_4h, res_lvl, max_bars=sweep_max)
        if not rej["confirmed"]:
            return _bundle(
                snapshot, last_1d, live_price, atr14_val, anchors, layer_g, band_status, layer_t, layer_e,
                verdict="WATCH",
                reason=f"Touching resistance ${res_lvl:,.1f}; awaiting closed 4H rejection",
                plan=None,
                round_trip_cost_pct=round_trip_cost_pct,
                min_target_pct=min_target_pct,
            )
        size_mult = 0.5 if (layer_t["state"] == "RANGE" or layer_e["state"] == "ALL_FRIENDLY") else 1.0
        risk_pct = round(float(cfg["sizing"]["default_risk_pct"]) * size_mult, 2)
        plan = {
            "archetype": "Rotation Sell (BTC -> USDT)",
            "action": "STAGED_LIMIT_SELL",
            "entry_zone": f"${res_lvl * 0.998:,.1f} – ${res_lvl * 1.005:,.1f}",
            "buyback_target": f"${sup_lvl:,.1f}" if sup_lvl else "Lower OBSERVED support",
            "upside_reentry_invalidation": f"2 consecutive 1D closes above ${res_lvl + 0.5 * atr14_val:,.1f} -> re-enter tactical BTC",
            "risk_pct_portfolio": risk_pct,
        }
        return _bundle(
            snapshot, last_1d, live_price, atr14_val, anchors, layer_g, band_status, layer_t, layer_e,
            verdict="EXECUTABLE_WITH_RULES",
            reason=f"Rotation Sell armed via closed 4H rejection at ${res_lvl:,.1f}",
            plan=plan,
            round_trip_cost_pct=round_trip_cost_pct,
            min_target_pct=min_target_pct,
        )

    return _bundle(
        snapshot, last_1d, live_price, atr14_val, anchors, layer_g, band_status, layer_t, layer_e,
        verdict="WAIT",
        reason="Default WAIT",
        plan=None,
        round_trip_cost_pct=round_trip_cost_pct,
        min_target_pct=min_target_pct,
    )


def _describe_band(
    live_price: float,
    res_lvl: float | None,
    sup_lvl: float | None,
    inv_lvl: float | None,
    tol_pct: float,
) -> str:
    if res_lvl and abs(live_price - res_lvl) / res_lvl <= tol_pct:
        return f"TOUCHING_RESISTANCE (${res_lvl:,.1f})"
    if sup_lvl and abs(live_price - sup_lvl) / sup_lvl <= tol_pct:
        return f"TOUCHING_SUPPORT (${sup_lvl:,.1f})"
    if inv_lvl and live_price < inv_lvl:
        return f"INTRADAY_INVALIDATION_BREACH — DAILY_CONFIRMATION_PENDING (${inv_lvl:,.1f})"
    if sup_lvl and live_price < sup_lvl:
        return f"BELOW_SUPPORT_LIVE (${sup_lvl:,.1f})"
    if res_lvl and live_price > res_lvl:
        return f"ABOVE_RESISTANCE_LIVE (${res_lvl:,.1f})"
    return "MID_RANGE"


def _bundle(
    snapshot: dict[str, Any],
    last_1d: dict[str, Any],
    live_price: float,
    atr14_val: float,
    anchors: dict[str, Any],
    layer_g: dict[str, Any],
    band_status: str,
    layer_t: dict[str, Any],
    layer_e: dict[str, Any],
    verdict: str,
    reason: str,
    plan: dict[str, Any] | None,
    round_trip_cost_pct: float,
    min_target_pct: float,
) -> dict[str, Any]:
    return {
        "protocol_version": "1.2",
        "evaluated_utc": snapshot["btc_1d"]["fetched_utc"],
        "source": snapshot["btc_1d"]["source"],
        "live_price": live_price,
        "last_closed_1d": last_1d,
        "atr14": round(atr14_val, 2),
        "anchors": anchors,
        "layer_g": layer_g,
        "layer_a": {
            "band_status": band_status,
            "protective_trim_triggered": verdict == "PROTECTIVE_TRIM",
            "touch_tolerance_pct": 0.50,
            "atr_quarter": round(0.25 * atr14_val, 2),
        },
        "layer_t": layer_t,
        "layer_e": layer_e,
        "verdict": verdict,
        "reason": reason,
        "plan": plan,
        "economics": {
            "round_trip_cost_pct": round(round_trip_cost_pct, 2),
            "min_target_pct": round(min_target_pct, 2),
        },
    }
