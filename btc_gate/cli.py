"""CLI entrypoint for GATE Protocol v1.2."""

from __future__ import annotations

import argparse
import asyncio
import datetime
import json
import sys
from pathlib import Path

from btc_gate.config import DEFAULT_ROOT, load_calendar, load_config, save_calendar
from btc_gate.gate import evaluate_gate
from btc_gate.sources import collect_all
from btc_gate.store import record_check
from btc_gate.tui import run_tui


def cmd_check(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    cfg = load_config(root)
    cal = load_calendar(root)
    snapshot = collect_all(etf_override_path=args.etf_json)
    result = evaluate_gate(snapshot, cal, cfg)
    if not args.no_save:
        record_check(result, root)

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        a = result["anchors"]
        fmt = lambda x: f"${x['price']:,.1f}" if x else "N/A"
        print(f"GATE Protocol v{result['protocol_version']} | {result['evaluated_utc']} | {result['source']}")
        print(f"Live: ${result['live_price']:,.1f} | Closed 1D ({result['last_closed_1d']['date']}): ${result['last_closed_1d']['close']:,.1f}")
        print(f"G: {result['layer_g']['status']} ({result['layer_g']['tier']}) - {result['layer_g']['reason']}")
        print(f"A: {result['layer_a']['band_status']} | Res: {fmt(a['resistance'])} | Sup: {fmt(a['support'])} | Inv: {fmt(a['invalidation'])}")
        print(f"T: {result['layer_t']['state']} ({result['layer_t']['note']})")
        print(f"E: {result['layer_e']['state']} | Gaps: {', '.join(result['layer_e']['data_gaps']) or 'None'}")
        print(f"VERDICT: {result['verdict']} — {result['reason']}")
    return 0


def cmd_shock(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    cal = load_calendar(root)
    if args.on:
        cal["manual_shock"] = {
            "active": True,
            "headline": args.on,
            "triggered_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        save_calendar(cal, root)
        print(f"Gatekeeper shock ARMED: {args.on} (4h cooldown active)")
    elif args.off:
        cal["manual_shock"] = {"active": False, "headline": "", "triggered_utc": None}
        save_calendar(cal, root)
        print("Gatekeeper shock CLEARED.")
    else:
        print(json.dumps(cal.get("manual_shock", {}), indent=2))
    return 0


def cmd_journal(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    jpath = root / "journal.md"
    if not jpath.exists():
        print("No journal.md yet. Run `gate check` first.")
        return 1
    print(jpath.read_text(encoding="utf-8"))
    return 0


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(prog="gate", description="GATE Protocol v1.2 CLI & Live TUI HUD")
    parser.add_argument("--root", default=str(DEFAULT_ROOT), help="Project root directory")
    sub = parser.add_subparsers(dest="command", required=True)

    p_check = sub.add_parser("check", help="Run a single closed-bar G->A->T->E check")
    p_check.add_argument("--json", action="store_true", help="Output JSON verdict")
    p_check.add_argument("--no-save", action="store_true", help="Do not write journal/pack files")
    p_check.add_argument("--etf-json", default=None, help="Optional JSON file with netflow_20d_usd_m")
    p_check.set_defaults(func=cmd_check)

    p_tui = sub.add_parser("tui", help="Launch live 5-panel Rich TUI HUD")
    p_tui.add_argument("--dry-run", action="store_true", help="Stream briefly, print static report, exit")
    p_tui.add_argument("--duration", type=int, default=15, help="Dry-run duration in seconds")
    p_tui.set_defaults(func=lambda a: asyncio.run(run_tui(Path(a.root).resolve(), dry_run=a.dry_run, duration=a.duration)) or 0)

    p_shock = sub.add_parser("shock", help="Arm/clear Layer G manual 4h shock cooldown")
    p_shock.add_argument("--on", default=None, help="Arm shock mode with headline")
    p_shock.add_argument("--off", action="store_true", help="Clear shock mode")
    p_shock.set_defaults(func=cmd_shock)

    p_j = sub.add_parser("journal", help="Print journal.md")
    p_j.set_defaults(func=cmd_journal)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
