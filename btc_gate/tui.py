"""Retro IBM/Bloomberg 5-Panel Rich Live TUI HUD for GATE Protocol v1.2."""

from __future__ import annotations

import asyncio
import datetime
import json
import sys
from pathlib import Path
from typing import Any

import websockets
from rich import box
from rich.console import Console, Group
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from btc_gate.config import load_calendar, load_config
from btc_gate.gate import evaluate_gate
from btc_gate.sources import collect_all, fetch_candles, fetch_dfii10, fetch_dxy


class GateHudState:
    """Thread/asyncio-safe shared state for the 4 synchronized HUD loops."""

    def __init__(self, root: Path, snapshot: dict[str, Any], cfg: dict[str, Any], cal: dict[str, Any]) -> None:
        self.root = root
        self.snapshot = snapshot
        self.cfg = cfg
        self.cal = cal
        self.ws_status = "CONNECTING"
        self.ws_ticks = 0
        self.last_eval: dict[str, Any] = evaluate_gate(snapshot, cal, cfg)


async def _ws_ticker_loop(state: GateHudState, stop_event: asyncio.Event) -> None:
    """Loop 1: Real-time OKX spot ticker stream with Binance fallback."""
    endpoints = [
        ("OKX", "wss://ws.okx.com:8443/ws/v5/public", json.dumps({"op": "subscribe", "args": [{"channel": "tickers", "instId": "BTC-USDT"}]})),
        ("Binance", "wss://stream.binance.com:9443/ws/btcusdt@ticker", None),
    ]
    idx = 0
    while not stop_event.is_set():
        name, url, sub_msg = endpoints[idx % len(endpoints)]
        try:
            async with websockets.connect(url, ping_interval=20, ping_timeout=20, open_timeout=10) as ws:
                if sub_msg:
                    await ws.send(sub_msg)
                state.ws_status = f"{name} WS ONLINE"
                while not stop_event.is_set():
                    raw = await asyncio.wait_for(ws.recv(), timeout=15.0)
                    msg = json.loads(raw)
                    price = None
                    if name == "OKX" and msg.get("data"):
                        price = float(msg["data"][0]["last"])
                    elif name == "Binance" and msg.get("c"):
                        price = float(msg["c"])
                    if price is not None:
                        state.snapshot["btc_1d"]["live_price"] = price
                        state.snapshot["btc_1d"]["fetched_utc"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                        state.ws_ticks += 1
        except Exception:
            state.ws_status = "REST FALLBACK"
            idx += 1
            await asyncio.sleep(2.0)


async def _macro_poll_loop(state: GateHudState, stop_event: asyncio.Event) -> None:
    """Loop 3: Periodic REST poll every 15s for macro & calendar reload."""
    while not stop_event.is_set():
        await asyncio.sleep(15.0)
        if stop_event.is_set():
            break
        try:
            state.cal = load_calendar(state.root)
            state.snapshot["dxy"] = await asyncio.to_thread(fetch_dxy)
            state.snapshot["dfii10"] = await asyncio.to_thread(fetch_dfii10)
        except Exception:
            pass


async def _candle_sync_loop(state: GateHudState, stop_event: asyncio.Event) -> None:
    """Loop 4: Re-sync closed 1D & 4H UTC bars every 60s."""
    while not stop_event.is_set():
        await asyncio.sleep(60.0)
        if stop_event.is_set():
            break
        try:
            state.snapshot["btc_1d"] = await asyncio.to_thread(fetch_candles, "1d", 250)
            state.snapshot["btc_4h"] = await asyncio.to_thread(fetch_candles, "4h", 60)
        except Exception:
            pass


def _render_hud(state: GateHudState) -> Group:
    """Render compact 5-Panel Retro IBM/Bloomberg Telemetry HUD."""
    ev = evaluate_gate(state.snapshot, state.cal, state.cfg)
    state.last_eval = ev
    now_str = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    verdict = ev["verdict"]
    badge_style = {
        "EXECUTABLE_WITH_RULES": "bold black on green",
        "WATCH": "bold black on cyan",
        "WAIT": "bold black on yellow",
        "PROTECTIVE_TRIM": "bold white on red",
    }.get(verdict, "bold white")

    # Top Banner
    banner = Table.grid(expand=True)
    banner.add_column(ratio=2)
    banner.add_column(ratio=2, justify="center")
    banner.add_column(ratio=2, justify="right")
    banner.add_row(
        f"[bold white]GATE PROTOCOL v1.2[/bold white] | {now_str}",
        f"Verdict: [{badge_style}] {verdict} [/{badge_style}]",
        f"Feed: [cyan]{ev['source']}[/cyan] | [green]{state.ws_status}[/green] ({state.ws_ticks})",
    )
    top_panel = Panel(banner, box=box.ROUNDED, border_style="bright_blue")

    # Panel 1 (Left): Closed 1D & Trend
    last_1d = ev["last_closed_1d"]
    t_info = ev["layer_t"]
    p1_tbl = Table(box=box.SIMPLE_HEAVY, expand=True, show_header=False)
    p1_tbl.add_column("K", style="bold cyan")
    p1_tbl.add_column("V", justify="right")
    p1_tbl.add_row("Live Spot", f"[bold white]${ev['live_price']:,.1f}[/bold white]")
    p1_tbl.add_row(f"Closed 1D ({last_1d['date']})", f"${last_1d['close']:,.1f}")
    p1_tbl.add_row("1D EMA21 / Dist", f"${t_info['ema21']:,.1f} ({t_info['pct_vs_ema21']:+.2f}%)")
    p1_tbl.add_row("1D SMA200 / Dist", f"${t_info['sma200']:,.1f} ({t_info['pct_vs_sma200']:+.2f}%)")
    p1_tbl.add_row("1D ATR14", f"${ev['atr14']:,.1f}")
    panel1 = Panel(p1_tbl, title="[bold cyan]1. Closed-Bar Structure & Trend (T)[/bold cyan]", box=box.ROUNDED)

    # Panel 2 (Right): OBSERVED Anchors
    anc = ev["anchors"]
    p2_tbl = Table(box=box.SIMPLE_HEAVY, expand=True, show_header=False)
    p2_tbl.add_column("Level", style="bold magenta")
    p2_tbl.add_column("Price", justify="right")
    p2_tbl.add_column("Dist", justify="right")
    for label, key in [("Resistance (OBSERVED)", "resistance"), ("Support (OBSERVED)", "support"), ("Invalidation (OBSERVED)", "invalidation")]:
        item = anc.get(key)
        if item:
            dist = (item["price"] / ev["live_price"] - 1) * 100
            p2_tbl.add_row(f"{label} [{item['date']}]", f"${item['price']:,.1f}", f"{dist:+.2f}%")
        else:
            p2_tbl.add_row(label, "N/A", "-")
    p2_tbl.add_row("Band Status", ev["layer_a"]["band_status"], "")
    panel2 = Panel(p2_tbl, title="[bold magenta]2. Anchor Bands (Layer A — Closed 1D)[/bold magenta]", box=box.ROUNDED)

    row_12 = Table.grid(expand=True, padding=(0, 1))
    row_12.add_column(ratio=1)
    row_12.add_column(ratio=1)
    row_12.add_row(panel1, panel2)

    # Panel 3: Macro Economy (Layer E)
    e_info = ev["layer_e"]
    p3_tbl = Table(box=box.SIMPLE_HEAVY, expand=True)
    p3_tbl.add_column("Macro Input", style="bold green")
    p3_tbl.add_column("Status")
    p3_tbl.add_column("Reading", justify="right")
    p3_tbl.add_column("Direction", justify="right")

    dxy = e_info["dxy"]
    p3_tbl.add_row(
        "US Dollar Index (DXY)",
        dxy.get("status", "DATA_GAP"),
        f"{dxy['value']}" if dxy.get("status") == "OK" else "DATA_GAP",
        f"{dxy.get('direction', '-')} ({dxy.get('chg_5d_pct', 0):+.2f}% 5d)" if dxy.get("status") == "OK" else "UNAVAILABLE",
    )
    dfii = e_info["dfii10"]
    p3_tbl.add_row(
        "US 10Y Real Yield (DFII10)",
        dfii.get("status", "DATA_GAP"),
        f"{dfii['value']}%" if dfii.get("status") == "OK" else "DATA_GAP",
        f"{dfii.get('direction', '-')} ({dfii.get('chg_5d_pp', 0):+.2f}pp 5d)" if dfii.get("status") == "OK" else "UNAVAILABLE",
    )
    etf = e_info["etf_flows"]
    p3_tbl.add_row(
        "20D BTC Spot ETF Netflows",
        etf.get("status", "DATA_GAP"),
        f"${etf['netflow_20d_usd_m']:+,.1f}M" if etf.get("status") == "OK" else "DATA_GAP",
        etf.get("direction", "DECLARED_GAP"),
    )
    panel3 = Panel(p3_tbl, title=f"[bold green]3. Macro Economy Filter (Layer E: {e_info['state']})[/bold green]", box=box.ROUNDED)

    # Panel 4: Gatekeeper & Plan
    g_info = ev["layer_g"]
    p4_grid = Table.grid(expand=True, padding=(0, 1))
    p4_grid.add_column(ratio=3)
    p4_grid.add_column(ratio=2)
    left_lines = [
        f"[bold]G (Gatekeeper):[/bold] {g_info['status']} ({g_info['tier']}) — {g_info['reason']}",
        f"[bold]A (Anchors):[/bold] {ev['layer_a']['band_status']}",
        f"[bold]T (Trend):[/bold] {t_info['state']} — {t_info['note']}",
        f"[bold]E (Economy):[/bold] {e_info['state']} | Gaps: {', '.join(e_info['data_gaps']) or 'None'}",
    ]
    plan = ev.get("plan")
    if plan:
        right_lines = [f"[bold]{k}:[/bold] {v}" for k, v in plan.items()]
    else:
        right_lines = [
            f"[bold]Round-Trip Fee Bar:[/bold] {ev['economics']['round_trip_cost_pct']:.2f}% (min target {ev['economics']['min_target_pct']:.2f}%)",
            "[bold]Execution:[/bold] None (read-only filter; WAIT is success)",
        ]
    p4_grid.add_row("\n".join(left_lines), "\n".join(right_lines))
    panel4 = Panel(p4_grid, title="[bold yellow]4. G -> A -> T -> E Hierarchy & Risk Geometry[/bold yellow]", box=box.ROUNDED)

    # Panel 5: Executive Bottom Line
    border_c = {"EXECUTABLE_WITH_RULES": "green", "WATCH": "cyan", "WAIT": "yellow", "PROTECTIVE_TRIM": "red"}.get(verdict, "bright_black")
    light_lbl = {
        "EXECUTABLE_WITH_RULES": "[bold black on green] GREEN LIGHT — ACTIONABLE WITH RULES [/bold black on green]",
        "WATCH": "[bold black on cyan] BLUE LIGHT — WATCHING ANCHOR BAND [/bold black on cyan]",
        "WAIT": "[bold black on yellow] YELLOW LIGHT — STAND DOWN / WAIT [/bold black on yellow]",
        "PROTECTIVE_TRIM": "[bold white on red] RED LIGHT — PROTECTIVE TRIM [/bold white on red]",
    }.get(verdict, "[bold white] STANDBY [/bold white]")

    next_move = (
        f"Prepare {plan['archetype']} ({plan.get('entry_zone', '')})"
        if plan
        else f"Stay flat / hold spot. Alerts: Res ${anc['resistance']['price']:,.1f} | Sup ${anc['support']['price']:,.1f} | Inv ${anc['invalidation']['price']:,.1f}"
        if all(anc.get(k) for k in ("resistance", "support", "invalidation"))
        else "Wait for closed 1D UTC structure."
    )
    p5_text = Text.from_markup(
        f"{light_lbl}\n"
        f"[bold]What's Happening :[/bold] BTC at ${ev['live_price']:,.1f} ({ev['layer_a']['band_status']}) in {t_info['state']} trend.\n"
        f"[bold]Why / Risk Check :[/bold] {ev['reason']}\n"
        f"[bold]Your Next Move   :[/bold] {next_move}"
    )
    panel5 = Panel(p5_text, title="[bold white]5. Executive Bottom Line (Quick Glance)[/bold white]", box=box.ROUNDED, border_style=border_c)

    return Group(top_panel, row_12, panel3, panel4, panel5)


async def run_tui(root: Path, dry_run: bool = False, duration: int = 15) -> None:
    """Execute [1/3] -> [2/3] -> [3/3] startup and run the 4 synchronized HUD loops."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    console = Console(width=145 if dry_run else None, force_terminal=dry_run)
    console.print("[1/3] Running Zero-Cold-Start Historical Backfill (closed UTC bars + macro)...")
    cfg = load_config(root)
    cal = load_calendar(root)
    snapshot = await asyncio.to_thread(collect_all)
    state = GateHudState(root, snapshot, cfg, cal)
    console.print(
        f"[2/3] Warmup complete! Loaded {len(snapshot['btc_1d']['closed_bars'])} closed 1D bars "
        f"({snapshot['btc_1d']['source']}). Initial verdict: {state.last_eval['verdict']}"
    )
    console.print("[3/3] Launching Live Terminal HUD..." + (f" (--dry-run {duration}s)" if dry_run else " (Ctrl+C to exit)"))

    stop_event = asyncio.Event()
    tasks = [
        asyncio.create_task(_ws_ticker_loop(state, stop_event)),
        asyncio.create_task(_macro_poll_loop(state, stop_event)),
        asyncio.create_task(_candle_sync_loop(state, stop_event)),
    ]

    try:
        if dry_run:
            await asyncio.sleep(duration)
            console.print(_render_hud(state))
        else:
            with Live(_render_hud(state), console=console, refresh_per_second=2.0, screen=False) as live:
                while True:
                    await asyncio.sleep(0.5)
                    live.update(_render_hud(state))
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    finally:
        stop_event.set()
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
