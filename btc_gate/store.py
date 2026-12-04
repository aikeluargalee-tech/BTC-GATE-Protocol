"""Persistence layer: SQLite store, journal.md, journal.csv, pack.md, pack.json."""

from __future__ import annotations

import csv
import datetime
import json
import sqlite3
from pathlib import Path
from typing import Any


def _ensure_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS daily_checks (
            date_utc TEXT PRIMARY KEY,
            evaluated_utc TEXT NOT NULL,
            source TEXT NOT NULL,
            closed_1d_date TEXT NOT NULL,
            closed_1d_close REAL NOT NULL,
            live_price REAL NOT NULL,
            res_anchor REAL,
            sup_anchor REAL,
            inv_anchor REAL,
            band_status TEXT NOT NULL,
            layer_g TEXT NOT NULL,
            layer_t TEXT NOT NULL,
            layer_e TEXT NOT NULL,
            verdict TEXT NOT NULL,
            reason TEXT NOT NULL,
            plan_summary TEXT NOT NULL,
            outcome_2w TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def record_check(result: dict[str, Any], root: Path) -> None:
    """Upsert today's UTC verdict into SQLite and regenerate journal.md / journal.csv / pack files."""
    date_utc = result["evaluated_utc"][:10]
    review_date = (datetime.date.fromisoformat(date_utc) + datetime.timedelta(days=14)).isoformat()

    anchors = result["anchors"]
    res_p = anchors["resistance"]["price"] if anchors["resistance"] else None
    sup_p = anchors["support"]["price"] if anchors["support"] else None
    inv_p = anchors["invalidation"]["price"] if anchors["invalidation"] else None

    plan = result.get("plan")
    if plan:
        plan_summary = f"{plan.get('archetype', '')}: {plan.get('entry_zone', '')}"
    else:
        alerts = "/".join(
            f"${p:,.1f}" for p in (res_p, sup_p, inv_p) if p is not None
        )
        plan_summary = f"Alerts: {alerts}" if alerts else "None"

    conn = _ensure_db(root / "data" / "gate.db")
    try:
        cur_num_row = conn.execute(
            "SELECT value FROM meta WHERE key = 'report_number'"
        ).fetchone()
        report_num = (int(cur_num_row[0]) + 1) if cur_num_row else 1
        conn.execute(
            "INSERT INTO meta (key, value) VALUES ('report_number', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (str(report_num),),
        )
        result["report_number"] = report_num

        existing = conn.execute(
            "SELECT outcome_2w FROM daily_checks WHERE date_utc = ?", (date_utc,)
        ).fetchone()
        outcome = existing[0] if existing else f"TBD (review {review_date})"

        conn.execute(
            """
            INSERT INTO daily_checks (
                date_utc, evaluated_utc, source, closed_1d_date, closed_1d_close,
                live_price, res_anchor, sup_anchor, inv_anchor, band_status,
                layer_g, layer_t, layer_e, verdict, reason, plan_summary, outcome_2w
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(date_utc) DO UPDATE SET
                evaluated_utc=excluded.evaluated_utc,
                source=excluded.source,
                closed_1d_date=excluded.closed_1d_date,
                closed_1d_close=excluded.closed_1d_close,
                live_price=excluded.live_price,
                res_anchor=excluded.res_anchor,
                sup_anchor=excluded.sup_anchor,
                inv_anchor=excluded.inv_anchor,
                band_status=excluded.band_status,
                layer_g=excluded.layer_g,
                layer_t=excluded.layer_t,
                layer_e=excluded.layer_e,
                verdict=excluded.verdict,
                reason=excluded.reason,
                plan_summary=excluded.plan_summary
            """,
            (
                date_utc,
                result["evaluated_utc"],
                result["source"],
                result["last_closed_1d"]["date"],
                result["last_closed_1d"]["close"],
                result["live_price"],
                res_p,
                sup_p,
                inv_p,
                result["layer_a"]["band_status"],
                result["layer_g"]["status"],
                result["layer_t"]["state"],
                result["layer_e"]["state"],
                result["verdict"],
                result["reason"],
                plan_summary,
                outcome,
            ),
        )
        conn.commit()
        rows = conn.execute(
            """
            SELECT date_utc, closed_1d_date, closed_1d_close, live_price,
                   res_anchor, sup_anchor, inv_anchor, band_status,
                   layer_g, layer_t, layer_e, verdict, reason, plan_summary, outcome_2w
            FROM daily_checks
            ORDER BY date_utc DESC
            """
        ).fetchall()
    finally:
        conn.close()

    _write_journal_csv(rows, root / "journal.csv")
    _write_journal_md(rows, root / "journal.md")
    _write_pack_files(result, root)


def _write_journal_csv(rows: list[tuple[Any, ...]], path: Path) -> None:
    headers = [
        "date_utc", "closed_1d_date", "closed_1d_close", "live_price",
        "res_anchor", "sup_anchor", "inv_anchor", "band_status",
        "layer_g", "layer_t", "layer_e", "verdict", "reason", "plan_summary", "outcome_2w",
    ]
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(rows)


def _write_journal_md(rows: list[tuple[Any, ...]], path: Path) -> None:
    lines = [
        "# GATE Protocol v1.2 — Daily Decision Journal",
        "",
        "- **Pair:** `BTC/USDT` (spot only, no leverage)",
        "- **Bar Basis:** Closed `1D` UTC candles (`00:00 UTC`)",
        "- **Format:** `date · band · G/T/E · decision · plan · outcome (2w)`",
        "",
        "| Date (UTC) | Closed 1D | Live | Anchors (Res / Sup / Inv) | Band | G / T / E | Verdict | Plan / Alerts | 2-Week Outcome |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for r in rows:
        (d_utc, c_date, c_close, live, res_a, sup_a, inv_a, band, g, t, e, verdict, _reason, plan_sum, outcome) = r
        anc = f"${res_a:,.1f} / ${sup_a:,.1f} / ${inv_a:,.1f}" if all(x is not None for x in (res_a, sup_a, inv_a)) else "N/A"
        lines.append(
            f"| {d_utc} | `{c_date}` `${c_close:,.1f}` | `${live:,.1f}` | {anc} | {band} | `{g}/{t}/{e}` | **{verdict}** | {plan_sum} | {outcome} |"
        )
    lines.extend([
        "",
        "## Quarterly Review Checklist (Section 5)",
        "- `WAIT` days that avoided losses:",
        "- Sweep-and-reclaim hit rate:",
        "- **Net-BTC Alpha** (`(Ending BTC - Hold BTC) / Hold BTC`, net of fees):",
        "- **Countertrend Buy BTC-P&L** (kill-switch if negative over 2 quarters):",
        "",
    ])
    path.write_text("\n".join(lines), encoding="utf-8")


def _write_pack_files(result: dict[str, Any], root: Path) -> None:
    (root / "pack.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    a = result["anchors"]
    res_s = f"${a['resistance']['price']:,.1f} ({a['resistance']['date']}, OBSERVED)" if a["resistance"] else "N/A"
    sup_s = f"${a['support']['price']:,.1f} ({a['support']['date']}, OBSERVED)" if a["support"] else "BELOW_ALL_OBSERVED_LOWS"
    inv_s = f"${a['invalidation']['price']:,.1f} ({a['invalidation']['date']}, OBSERVED)" if a["invalidation"] else "N/A"
    gaps = ", ".join(result["layer_e"]["data_gaps"]) or "None"
    pt_state = "TRIGGERED" if result["layer_a"].get("protective_trim_triggered") else "NOT_TRIGGERED"
    tol_pct = result["layer_a"].get("touch_tolerance_pct", 0.50)
    atr_q = result["layer_a"].get("atr_quarter", 0.0)
    sh_str = " -> ".join(f"${p['price']:,.0f}" for p in a.get("swing_highs", [])[-4:]) or "N/A"

    report_num = result.get("report_number") or 1
    dt_utc = datetime.datetime.fromisoformat(result["evaluated_utc"].replace("Z", "+00:00"))
    dt_sgt = dt_utc + datetime.timedelta(hours=8)
    completeness = "PARTIAL" if result["layer_e"]["data_gaps"] else "COMPLETE"

    def _fmt_pp(v: Any) -> str:
        try:
            return f"{float(v):+.2f}pp"
        except Exception:
            return "N/A"

    def _fmt_pct(v: Any) -> str:
        try:
            return f"{float(v):+.2f}%"
        except Exception:
            return "N/A"

    def _fmt_usd_m(v: Any) -> str:
        try:
            return f"{float(v):+,.1f}M USD"
        except Exception:
            return "N/A"

    dxy = result["layer_e"].get("dxy", {})
    dfii10 = result["layer_e"].get("dfii10", {})
    etf = result["layer_e"].get("etf_flows", {})

    dxy_line = f"- **DXY:** `{dxy.get('status', 'DATA_GAP')}`"
    if dxy.get("status") == "OK":
        dxy_line = (
            f"- **DXY:** `{dxy.get('value')}` ({_fmt_pct(dxy.get('chg_5d_pct'))} 5d, {_fmt_pct(dxy.get('chg_20d_pct'))} 20d) | "
            f"Dir: `{dxy.get('direction')}` | Source: `{dxy.get('source', 'Yahoo DX-Y.NYB')}` | Date: `{dxy.get('date')}`"
        )
    else:
        dxy_line += f" | {dxy.get('error', 'unavailable')}"

    ry_line = f"- **10Y Real Yield:** `{dfii10.get('status', 'DATA_GAP')}`"
    if dfii10.get("status") == "OK":
        ry_line = (
            f"- **10Y Real Yield:** `{dfii10.get('value')}%` ({_fmt_pp(dfii10.get('chg_5d_pp'))} 5d, {_fmt_pp(dfii10.get('chg_20d_pp'))} 20d) | "
            f"Dir: `{dfii10.get('direction')}` | Source: `{dfii10.get('source')}` | Date: `{dfii10.get('date')}`"
        )
    else:
        ry_line += f" | {dfii10.get('error', 'unavailable')}"

    etf_line = f"- **ETF 20D:** `{etf.get('status', 'DATA_GAP')}`"
    if etf.get("status") == "OK":
        etf_line = (
            f"- **ETF 20D:** `{_fmt_usd_m(etf.get('netflow_20d_usd_m'))}` | Dir: `{etf.get('direction')}` | "
            f"Source: `{etf.get('source')}` | Window: `{etf.get('window_20d_start','?')}`..`{etf.get('window_20d_end','?')}` "
            f"({etf.get('trading_days_20d','?')} trading days)"
        )
        if etf.get("excludes"):
            etf_line += f" | Excludes: `{','.join(str(x) for x in etf['excludes'])}`"
    else:
        etf_line += f" | {etf.get('error', 'unavailable')}"

    md = [
        f"# PACK {report_num} · built {dt_utc:%Y-%m-%d %H:%M:%S} UTC / {dt_sgt:%Y-%m-%d %H:%M:%S} SGT · gate v{result['protocol_version']} · {completeness}",
        "",
        "## GATE Protocol v1.2 — Daily Status Pack",
        f"- **Evaluated (UTC):** `{result['evaluated_utc']}`",
        f"- **Instrument:** `{result['source']} BTC-USDT SPOT` | **Live Price:** `${result['live_price']:,.1f}`",
        f"- **Latest Closed 1D:** `{result['last_closed_1d']['date']}` Close `${result['last_closed_1d']['close']:,.1f}` | **ATR14:** `${result['atr14']:,.1f}` (0.25x = `${atr_q:,.1f}`)",
        "",
        f"## Verdict: **{result['verdict']}**",
        f"> {result['reason']}",
        "",
        "## Layers (`G → A → T → E`)",
        f"- **G (Gatekeeper):** `{result['layer_g']['status']}` ({result['layer_g']['tier']}) — {result['layer_g']['reason']}",
        f"- **A (Anchors):** `{result['layer_a']['band_status']}` | Protective Trim: `{pt_state}` | Tol: `±{tol_pct:.2f}%` | Res: {res_s} | Sup: {sup_s} | Inv: {inv_s}",
        f"- **T (Trend):** `{result['layer_t']['state']}` (`{sh_str}`) — `EMA21` `${result['layer_t']['ema21']:,.1f}` ({result['layer_t']['pct_vs_ema21']:+.2f}%) | `SMA200` `${result['layer_t']['sma200']:,.1f}` ({result['layer_t']['pct_vs_sma200']:+.2f}%)",
        f"- **E (Economy):** `{result['layer_e']['state']}` | Data Gaps: `{gaps}`",
        dxy_line,
        ry_line,
        etf_line,
        "",
    ]
    if result.get("plan"):
        md.append("## Execution Plan")
        for k, v in result["plan"].items():
            md.append(f"- **{k}:** {v}")
        md.append("")
    pack_text = "\n".join(md)
    (root / "pack.md").write_text(pack_text, encoding="utf-8")
    spec_path = root / "SPEC_v1.2.md"
    if spec_path.exists():
        spec_text = spec_path.read_text(encoding="utf-8").rstrip()
        (root / "pack-full.md").write_text(f"{spec_text}\n\n---\n\n{pack_text}", encoding="utf-8")
