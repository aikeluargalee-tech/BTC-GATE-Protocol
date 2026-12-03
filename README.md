# BTC-GATE-Protocol (v1.2)

A read-only **G → A → T → E** decision filter, CLI, Live TUI HUD, and GitHub Pages dashboard for `BTC/USDT` spot swing trading.

> **Through the Gate, at an Anchor, with Trend permission, sized per the Economy — act. Otherwise, wait.**

## Features
- **Strict closed-UTC-bar evaluation** (never computes triggers from forming candles).
- **OBSERVED-only 7-bar `1D` fractal pivots** (no `ESTIMATED` liquidation heatmaps).
- **GATE v1.2 upgrades:** Protective Trim exemption on closed `1D` invalidation breaks, Tier-1 (`48h`) vs. Tier-2 (`24h`) Gatekeeper windows, pre-written upside re-entry on Rotation Sells, staged `0.5x + 0.5x` Countertrend Buys, and explicit `DATA_GAP` declarations.
- **Zero execution / read-only:** Runs locally, on a headless VPS, or via GitHub Actions.

## Quick Start (Local or VPS)
```bash
pip install -e .
gate check          # Run closed-bar G->A->T->E check and update journal
gate tui            # Launch 5-panel Retro IBM/Bloomberg Live TUI HUD
gate shock --on "Headline"   # Arm 4h Layer G panic/shock cooldown
gate shock --off             # Clear shock cooldown
```

## Google Sheets Integration
Once pushed to GitHub, pull `journal.csv` directly into Google Sheets with:
```excel
=IMPORTDATA("https://raw.githubusercontent.com/<user>/BTC-GATE-Protocol/main/journal.csv")
```
