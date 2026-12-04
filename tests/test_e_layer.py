"""Tests for ETF 20D wiring, DFII10 fallback formatting, and pack E-layer inputs."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from btc_gate.config import DEFAULT_CONFIG
from btc_gate.gate import evaluate_gate
from btc_gate.sources import _parse_navigator_etf, fetch_etf_flows
from btc_gate.store import record_check


def _make_closed_1d(n: int = 220, base_price: float = 60000.0) -> list[dict]:
    import datetime

    start = datetime.date(2026, 4, 1)
    bars = []
    for i in range(n):
        d = (start + datetime.timedelta(days=i)).isoformat()
        close = base_price
        high = close + 500.0
        low = close - 500.0
        if i == n - 20:
            low = 55000.0
            close = 56000.0
        elif i == n - 12:
            high = 63000.0
            close = 62000.0
        elif i == n - 6:
            low = 57500.0
            close = 58500.0
        bars.append(
            {
                "ts_utc": f"{d}T00:00:00Z",
                "date": d,
                "open_ms": i,
                "closed": True,
                "open": close,
                "high": high,
                "low": low,
                "close": close,
                "volume": 1000.0,
            }
        )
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


class ELayerTests(unittest.TestCase):
    def test_navigator_etf_fixture_produces_outflows_and_all_hostile(self) -> None:
        metrics = {
            "flows": {
                "us_spot_etf_netflow_usd": {
                    "20d": -5516000000,
                    "source": "cmc",
                    "window_20d_start": "2026-11-05",
                    "window_20d_end": "2099-12-03",
                    "trading_days_20d": 20,
                    "excludes": ["MSBT"],
                }
            }
        }
        etf = _parse_navigator_etf(metrics)
        self.assertEqual(etf["status"], "OK")
        self.assertEqual(etf["direction"], "OUTFLOWS")
        self.assertAlmostEqual(etf["netflow_20d_usd_m"], -5516.0, places=1)

        snap = {
            "btc_1d": {"source": "TEST", "fetched_utc": "2026-11-07T01:00:00Z", "live_price": 60000.0, "closed_bars": _make_closed_1d()},
            "btc_4h": {"closed_bars": _make_closed_4h()},
            "dxy": {"status": "OK", "direction": "RISING", "value": 104.5, "chg_5d_pct": 0.5, "date": "2026-12-03", "source": "Yahoo DX-Y.NYB"},
            "dfii10": {"status": "OK", "direction": "RISING", "value": 2.95, "chg_5d_pp": 0.22, "chg_20d_pp": 0.30, "date": "2026-12-03", "source": "US Treasury Real Yield Curve (10Y)"},
            "etf_flows": etf,
        }
        res = evaluate_gate(snap, {"manual_shock": {"active": False}, "events": []}, DEFAULT_CONFIG)
        self.assertEqual(res["layer_e"]["state"], "ALL_HOSTILE")

    def test_missing_or_malformed_navigator_gives_data_gap_never_all_friendly(self) -> None:
        bad = _parse_navigator_etf({"flows": {"us_spot_etf_netflow_usd": {"20d": -1}}})
        self.assertEqual(bad["status"], "DATA_GAP")

        snap = {
            "btc_1d": {"source": "TEST", "fetched_utc": "2026-11-07T01:00:00Z", "live_price": 60000.0, "closed_bars": _make_closed_1d()},
            "btc_4h": {"closed_bars": _make_closed_4h()},
            "dxy": {"status": "OK", "direction": "FALLING", "value": 100.0, "chg_5d_pct": -0.5},
            "dfii10": {"status": "OK", "direction": "FALLING", "value": 2.0, "chg_5d_pp": -0.05},
            "etf_flows": bad,
        }
        res = evaluate_gate(snap, {"manual_shock": {"active": False}, "events": []}, DEFAULT_CONFIG)
        self.assertIn("etf_20d_netflows", res["layer_e"]["data_gaps"])
        self.assertNotEqual(res["layer_e"]["state"], "ALL_FRIENDLY")

    def test_local_override_wins_over_navigator(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "etf.json"
            p.write_text(json.dumps({"netflow_20d_usd_m": 123.4, "source": "local-test"}), encoding="utf-8")
            out = fetch_etf_flows(etf_override_path=str(p), navigator_url="http://127.0.0.1:9/bad")
            self.assertEqual(out["status"], "OK")
            self.assertEqual(out["source"], "local-test")
            self.assertEqual(out["direction"], "INFLOWS")

    def test_pack_shows_e_inputs_and_support_label(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "SPEC_v1.2.md").write_text("# spec\n", encoding="utf-8")
            result = {
                "protocol_version": "1.2",
                "report_number": 7,
                "evaluated_utc": "2026-12-04T01:39:19Z",
                "source": "OKX",
                "live_price": 52659.4,
                "last_closed_1d": {"date": "2026-12-03", "close": 52847.0},
                "atr14": 3194.5,
                "anchors": {
                    "resistance": {"price": 62234.3, "date": "2026-11-27", "tag": "OBSERVED"},
                    "support": None,
                    "invalidation": {"price": 55134.0, "date": "2026-11-21", "tag": "OBSERVED"},
                    "swing_highs": [{"price": 62234.3}],
                },
                "layer_g": {"status": "CLEAR", "tier": "NONE", "reason": "No qualifying event"},
                "layer_a": {"band_status": "MID_RANGE", "protective_trim_triggered": False, "touch_tolerance_pct": 0.5, "atr_quarter": 798.6},
                "layer_t": {"state": "BEAR", "ema21": 62135.6, "pct_vs_ema21": -14.95, "sma200": 71245.2, "pct_vs_sma200": -25.82},
                "layer_e": {
                    "state": "ALL_HOSTILE",
                    "data_gaps": [],
                    "dxy": {"status": "OK", "value": 106.1, "chg_5d_pct": 0.4, "chg_20d_pct": 1.1, "direction": "RISING", "source": "Yahoo DX-Y.NYB", "date": "2026-12-03"},
                    "dfii10": {"status": "OK", "value": 2.95, "chg_5d_pp": 0.22, "chg_20d_pp": 0.30, "direction": "RISING", "source": "US Treasury Real Yield Curve (10Y)", "date": "2026-12-03"},
                    "etf_flows": {"status": "OK", "netflow_20d_usd_m": -5516.0, "direction": "OUTFLOWS", "source": "BTC-AI-Navigator metrics.json (cmc)", "window_20d_start": "2026-11-05", "window_20d_end": "2026-12-03", "trading_days_20d": 20, "excludes": ["MSBT"]},
                },
                "verdict": "WAIT",
                "reason": "test",
                "plan": None,
            }
            record_check(result, root)
            pack = (root / "pack.md").read_text(encoding="utf-8")
            self.assertIn("BELOW_ALL_OBSERVED_LOWS", pack)
            self.assertIn("DXY:", pack)
            self.assertIn("10Y Real Yield:", pack)
            self.assertIn("ETF 20D:", pack)
            self.assertIn("BTC-AI-Navigator metrics.json", pack)
            self.assertIn("US Treasury Real Yield Curve (10Y)", pack)

    def test_persistence_contract_db_tracked_and_report_number_continues(self) -> None:
        repo = Path(__file__).resolve().parents[1]
        gitignore = (repo / ".gitignore").read_text(encoding="utf-8")
        build_yml = (repo / ".github" / "workflows" / "build.yml").read_text(encoding="utf-8")
        self.assertNotIn("data/gate.db", gitignore)
        self.assertIn("data/gate.db", build_yml)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "SPEC_v1.2.md").write_text("# spec\n", encoding="utf-8")
            base = {
                "protocol_version": "1.2",
                "evaluated_utc": "2026-12-04T01:39:19Z",
                "source": "OKX",
                "live_price": 52659.4,
                "last_closed_1d": {"date": "2026-12-03", "close": 52847.0},
                "atr14": 3194.5,
                "anchors": {
                    "resistance": {"price": 62234.3, "date": "2026-11-27", "tag": "OBSERVED"},
                    "support": None,
                    "invalidation": {"price": 55134.0, "date": "2026-11-21", "tag": "OBSERVED"},
                    "swing_highs": [{"price": 62234.3}],
                },
                "layer_g": {"status": "CLEAR", "tier": "NONE", "reason": "No qualifying event"},
                "layer_a": {"band_status": "MID_RANGE", "protective_trim_triggered": False, "touch_tolerance_pct": 0.5, "atr_quarter": 798.6},
                "layer_t": {"state": "BEAR", "ema21": 62135.6, "pct_vs_ema21": -14.95, "sma200": 71245.2, "pct_vs_sma200": -25.82},
                "layer_e": {"state": "MIXED", "data_gaps": ["etf_20d_netflows"], "dxy": {"status": "DATA_GAP"}, "dfii10": {"status": "DATA_GAP"}, "etf_flows": {"status": "DATA_GAP"}},
                "verdict": "WAIT",
                "reason": "test",
                "plan": None,
            }
            first = json.loads(json.dumps(base))
            second = json.loads(json.dumps(base))
            second["evaluated_utc"] = "2026-12-05T01:39:19Z"
            second["last_closed_1d"] = {"date": "2026-12-04", "close": 53000.0}
            record_check(first, root)
            record_check(second, root)
            import csv, sqlite3
            rows = list(csv.DictReader((root / "journal.csv").open(encoding="utf-8")))
            self.assertEqual(len(rows), 2)
            conn = sqlite3.connect(root / "data" / "gate.db")
            try:
                rn = int(conn.execute("SELECT value FROM meta WHERE key='report_number'").fetchone()[0])
            finally:
                conn.close()
            self.assertEqual(rn, 2)
            self.assertIn("PACK 2", (root / "pack.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
