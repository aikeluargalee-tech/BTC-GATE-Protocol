"""Automated runner for GitHub Actions (updates pack.md, pack.json, journal, and SQLite)."""

from __future__ import annotations

from pathlib import Path

from btc_gate.config import load_calendar, load_config
from btc_gate.gate import evaluate_gate
from btc_gate.sources import collect_all
from btc_gate.store import record_check


def main() -> int:
    root = Path(__file__).resolve().parent
    cfg = load_config(root)
    cal = load_calendar(root)
    snapshot = collect_all()
    result = evaluate_gate(snapshot, cal, cfg)
    record_check(result, root)
    print(f"GATE v{result['protocol_version']} | {result['evaluated_utc']} | VERDICT={result['verdict']} | {result['reason']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
