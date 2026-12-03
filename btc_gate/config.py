"""Configuration and Gatekeeper calendar loaders."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import yaml

DEFAULT_ROOT = Path(__file__).resolve().parent.parent


def load_dotenv(root: Path | None = None) -> None:
    """Load key=value pairs from .env into os.environ if not already set."""
    env_path = (root or DEFAULT_ROOT) / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

DEFAULT_CONFIG: dict[str, Any] = {
    "pair": "BTC-USDT",
    "venue": "OKX",
    "fee_per_side_pct": 0.10,
    "slippage_roundtrip_pct": 0.10,
    "min_target_multiple": 1.5,
    "anchors": {
        "lookback_1d_bars": 120,
        "pivot_left_right": 3,
        "touch_tolerance_pct": 0.50,
        "sweep_timeframe": "4h",
        "sweep_max_bars": 3,
    },
    "sizing": {
        "default_risk_pct": 0.75,
        "max_usdt_allocation_pct": 30.0,
        "min_tradeable_multiplier": 0.25,
    },
    "gatekeeper": {
        "tier1_window_hours": 48,
        "tier2_window_hours": 24,
        "shock_cooldown_hours": 4,
    },
}


def load_config(root: Path | None = None) -> dict[str, Any]:
    """Load config.yaml merged over safe defaults."""
    base = root or DEFAULT_ROOT
    load_dotenv(base)
    cfg_path = base / "config.yaml"
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if cfg_path.exists():
        loaded = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        for k, v in loaded.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    return cfg


def load_calendar(root: Path | None = None) -> dict[str, Any]:
    """Load calendar.json containing scheduled Tier-1/Tier-2 events and shock state."""
    base = root or DEFAULT_ROOT
    cal_path = base / "calendar.json"
    if cal_path.exists():
        return json.loads(cal_path.read_text(encoding="utf-8"))
    return {"manual_shock": {"active": False, "headline": "", "triggered_utc": None}, "events": []}


def save_calendar(calendar: dict[str, Any], root: Path | None = None) -> None:
    """Persist calendar.json updates (e.g. manual shock toggle)."""
    base = root or DEFAULT_ROOT
    cal_path = base / "calendar.json"
    cal_path.write_text(json.dumps(calendar, indent=2) + "\n", encoding="utf-8")
