"""Invariant and integrity tests for GATE Protocol v1.2."""

from __future__ import annotations

import datetime
import json
import tempfile
import unittest
from pathlib import Path

from btc_gate.config import DEFAULT_CONFIG
from btc_gate.gate import evaluate_gate
from btc_gate.store import _write_pack_files


def _make_closed_1d(n: int = 220, base_price: float = 60000.0) -> list[dict]:
    """Generate deterministic closed 1D UTC bars with clear 7-bar pivots."""
    start = datetime.date(2026, 4, 1)
    bars = []
    for i in range(n):
        d = (start + datetime.timedelta(days=i)).isoformat()
        close = base_price
        high = close + 500.0
        low = close - 500.0
        # Inject clear 7-bar pivots in the last 30 bars
        if i == n - 20:  # major invalidation low
            low = 55000.0
            close = 56000.0
        elif i == n - 12:  # resistance swing high
            high = 63000.0
            close = 62000.0
        elif i == n - 6:   # support swing low
            low = 57500.0
            close = 58500.0
        bars.append({
            "ts_utc": f"{d}T00:00:00Z",
            "date": d,
            "open_ms": i,
            "closed": True,
            "open": close,
            "high": high,
            "low": low,
            "close": close,
            "volume": 1000.0,
        })
    return bars


def _make_closed_4h(n: int = 12, close: float = 59500.0) -> list[dict]:
    return [
        {
            "ts_utc": f"2026-11-06T{(i % 6) * 4:02d}:00:00Z",
            "date": "2026-11-06",
            "open_ms": i,
            "closed": True,
            "open": close,
            "high": close + 200.0,
            "low": close - 200.0,
            "close": close,
            "volume": 100.0,
        }
        for i in range(n)
    ]


class GateInvariantTests(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = DEFAULT_CONFIG
        self.cal_clear = {
            "manual_shock": {"active": False},
            "events": [{"name": "Future FOMC", "tier": 1, "timestamp_utc": "2027-01-27T19:00:00Z"}],
        }

    def test_mid_range_defaults_to_wait(self) -> None:
        bars_1d = _make_closed_1d()
        snap = {
            "btc_1d": {"source": "TEST", "fetched_utc": "2026-11-07T01:00:00Z", "live_price": 60000.0, "closed_bars": bars_1d},
            "btc_4h": {"closed_bars": _make_closed_4h()},
            "dxy": {"status": "OK", "direction": "RISING", "value": 104.5, "chg_5d_pct": 0.5},
            "dfii10": {"status": "OK", "direction": "RISING", "value": 2.8, "chg_5d_pp": 0.05},
            "etf_flows": {"status": "OK", "direction": "OUTFLOWS", "netflow_20d_usd_m": -5000.0},
        }
        res = evaluate_gate(snap, self.cal_clear, self.cfg)
        self.assertEqual(res["verdict"], "WAIT")
        self.assertEqual(res["anchors"]["resistance"]["tag"], "OBSERVED")
        self.assertEqual(res["anchors"]["support"]["tag"], "OBSERVED")
        self.assertEqual(res["anchors"]["invalidation"]["tag"], "OBSERVED")

    def test_tier1_event_blocks_new_entries(self) -> None:
        bars_1d = _make_closed_1d()
        cal = {
            "manual_shock": {"active": False},
            "events": [{"name": "FOMC", "tier": 1, "timestamp_utc": "2026-11-08T19:00:00Z"}],
        }
        snap = {
            "btc_1d": {"source": "TEST", "fetched_utc": "2026-11-07T01:00:00Z", "live_price": 57500.0, "closed_bars": bars_1d},
            "btc_4h": {"closed_bars": _make_closed_4h()},
            "dxy": {"status": "DATA_GAP"},
            "dfii10": {"status": "DATA_GAP"},
            "etf_flows": {"status": "DATA_GAP"},
        }
        res = evaluate_gate(snap, cal, self.cfg)
        self.assertEqual(res["verdict"], "WAIT")
        self.assertEqual(res["layer_g"]["status"], "EVENT_WINDOW")

    def test_protective_trim_exempt_from_gatekeeper(self) -> None:
        bars_1d = _make_closed_1d()
        bars_1d[-1]["close"] = 54500.0  # closed 1D break below 55000 invalidation
        cal = {
            "manual_shock": {"active": False},
            "events": [{"name": "FOMC", "tier": 1, "timestamp_utc": "2026-11-08T19:00:00Z"}],
        }
        snap = {
            "btc_1d": {"source": "TEST", "fetched_utc": "2026-11-07T01:00:00Z", "live_price": 54500.0, "closed_bars": bars_1d},
            "btc_4h": {"closed_bars": _make_closed_4h()},
            "dxy": {"status": "DATA_GAP"},
            "dfii10": {"status": "DATA_GAP"},
            "etf_flows": {"status": "DATA_GAP"},
        }
        res = evaluate_gate(snap, cal, self.cfg)
        self.assertEqual(res["verdict"], "PROTECTIVE_TRIM")

    def test_data_gap_never_becomes_all_friendly(self) -> None:
        bars_1d = _make_closed_1d()
        snap = {
            "btc_1d": {"source": "TEST", "fetched_utc": "2026-11-07T01:00:00Z", "live_price": 60000.0, "closed_bars": bars_1d},
            "btc_4h": {"closed_bars": _make_closed_4h()},
            "dxy": {"status": "OK", "direction": "FALLING", "value": 100.0, "chg_5d_pct": -0.5},
            "dfii10": {"status": "OK", "direction": "FALLING", "value": 2.0, "chg_5d_pp": -0.05},
            "etf_flows": {"status": "DATA_GAP"},
        }
        res = evaluate_gate(snap, self.cal_clear, self.cfg)
        self.assertIn("etf_20d_netflows", res["layer_e"]["data_gaps"])
        self.assertNotEqual(res["layer_e"]["state"], "ALL_FRIENDLY")

    def test_live_below_invalidation_not_labeled_mid_range(self) -> None:
        bars_1d = _make_closed_1d()
        snap = {
            "btc_1d": {"source": "TEST", "fetched_utc": "2026-11-07T01:00:00Z", "live_price": 51866.8, "closed_bars": bars_1d},
            "btc_4h": {"closed_bars": _make_closed_4h()},
            "dxy": {"status": "OK", "direction": "RISING", "value": 104.9, "chg_5d_pct": 1.0},
            "dfii10": {"status": "OK", "direction": "RISING", "value": 2.88, "chg_5d_pp": 0.09},
            "etf_flows": {"status": "DATA_GAP"},
        }
        res = evaluate_gate(snap, self.cal_clear, self.cfg)
        self.assertEqual(res["verdict"], "WATCH")
        self.assertTrue(res["layer_a"]["band_status"].startswith("INTRADAY_INVALIDATION_BREACH"))
        self.assertFalse(res["layer_a"]["protective_trim_triggered"])
        self.assertEqual(res["layer_e"]["state"], "HOSTILE_PARTIAL")

    def test_live_above_resistance_not_labeled_mid_range(self) -> None:
        bars_1d = _make_closed_1d()
        snap = {
            "btc_1d": {"source": "TEST", "fetched_utc": "2026-11-07T01:00:00Z", "live_price": 65000.0, "closed_bars": bars_1d},
            "btc_4h": {"closed_bars": _make_closed_4h()},
            "dxy": {"status": "DATA_GAP"},
            "dfii10": {"status": "DATA_GAP"},
            "etf_flows": {"status": "DATA_GAP"},
        }
        res = evaluate_gate(snap, self.cal_clear, self.cfg)
        self.assertEqual(res["verdict"], "WATCH")
        self.assertTrue(res["layer_a"]["band_status"].startswith("ABOVE_RESISTANCE_LIVE"))

    def test_empty_calendar_reports_event_coverage_incomplete(self) -> None:
        bars_1d = _make_closed_1d()
        snap = {
            "btc_1d": {"source": "TEST", "fetched_utc": "2026-11-07T01:00:00Z", "live_price": 57500.0, "closed_bars": bars_1d},
            "btc_4h": {"closed_bars": _make_closed_4h()},
            "dxy": {"status": "DATA_GAP"},
            "dfii10": {"status": "DATA_GAP"},
            "etf_flows": {"status": "DATA_GAP"},
        }
        res = evaluate_gate(snap, {"manual_shock": {"active": False}, "events": []}, self.cfg)
        self.assertEqual(res["verdict"], "WAIT")
        self.assertEqual(res["layer_g"]["status"], "EVENT_COVERAGE_INCOMPLETE")

    def test_pure_data_feed_exports(self) -> None:
        bars_1d = _make_closed_1d()
        snap = {
            "btc_1d": {"source": "TEST", "fetched_utc": "2026-11-07T01:00:00Z", "live_price": 60000.0, "closed_bars": bars_1d},
            "btc_4h": {"closed_bars": _make_closed_4h()},
            "dxy": {"status": "OK", "direction": "RISING", "date": "2026-11-06", "value": 104.5, "chg_5d_pct": 0.5, "chg_20d_pct": 1.2},
            "dfii10": {"status": "OK", "source": "FRED API", "direction": "RISING", "date": "2026-11-05", "value": 2.8, "chg_5d_pp": 0.05, "chg_20d_pp": 0.1},
            "etf_flows": {"status": "DATA_GAP", "error": "missing"},
        }
        res = evaluate_gate(snap, self.cal_clear, self.cfg)
        res["report_number"] = 1
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write_pack_files(res, root)
            mj = json.loads((root / "metrics.json").read_text(encoding="utf-8"))
            dm = (root / "data.md").read_text(encoding="utf-8")

        self.assertEqual(mj["schema_version"], "1.0")
        self.assertEqual(mj["source"], "BTC-GATE-Protocol")
        for key in ("market", "structure", "macro", "calendar", "economics"):
            self.assertIn(key, mj)
        for forbidden in ("verdict", "plan", "reason", "layer_g", "layer_a", "layer_t", "layer_e"):
            self.assertNotIn(forbidden, mj)
        self.assertNotIn("direction", mj["macro"]["dxy"])
        self.assertNotIn("direction", mj["macro"]["dfii10"])
        self.assertNotIn("direction", mj["macro"]["etf_flows"])

        self.assertTrue(dm.startswith("# DATA PACK 1 ·"))
        for banned in ("## Verdict", "## Execution Plan", "SPEC_v1.2", "GATE Protocol v1.2"):
            self.assertNotIn(banned, dm)


if __name__ == "__main__":
    unittest.main()
