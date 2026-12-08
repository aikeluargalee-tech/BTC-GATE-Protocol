# PACK 14 · built 2026-12-08 10:55:20 UTC / 2026-12-08 18:55:20 SGT · gate v1.2 · COMPLETE

## GATE Protocol v1.2 — Daily Status Pack
- **Evaluated (UTC):** `2026-12-08T10:55:20Z`
- **Instrument:** `OKX BTC-USDT SPOT` | **Live Price:** `$47,492.6`
- **Latest Closed 1D:** `2026-12-07` Close `$47,425.9` | **ATR14:** `$3,879.2` (0.25x = `$969.8`)

## Verdict: **PROTECTIVE_TRIM**
> Closed 1D bar (2026-12-07) closed at $47,425.9 below invalidation $55,134.0 (exempt from Layer G)

## Layers (`G → A → T → E`)
- **G (Gatekeeper):** `EVENT_WINDOW` (TIER_1) — FOMC Rate Decision & SEP (Tier 1, +32.1h) — stand down until post-event 1D UTC close
- **A (Anchors):** `INVALIDATION_BROKEN (< 55,134.0)` | Protective Trim: `TRIGGERED` | Tol: `±0.50%` | Res: $61,500.0 (2026-12-01, OBSERVED) | Sup: BELOW_ALL_OBSERVED_LOWS | Inv: $55,134.0 (2026-11-21, OBSERVED)
- **T (Trend):** `BEAR` (`$81,200 -> $64,600 -> $62,234 -> $61,500`) — `EMA21` `$56,931.7` (-16.70%) | `SMA200` `$70,612.3` (-32.84%)
- **E (Economy):** `HOSTILE_PARTIAL` | Data Gaps: `None`
- **DXY:** `104.783` (+0.06% 5d, +3.08% 20d) | Dir: `FLAT` | Source: `Yahoo Finance (DX-Y.NYB)` | Date: `2026-12-08`
- **10Y Real Yield:** `2.9%` (+0.11pp 5d, +0.26pp 20d) | Dir: `RISING` | Source: `FRED API (DFII10)` | Date: `2026-12-04`
- **ETF 20D:** `-5,378.4M USD` | Dir: `OUTFLOWS` | Source: `BTC-AI-Navigator metrics.json (cmc)` | Window: `2026-11-09`..`2026-12-07` (20 trading days) | Excludes: `MSBT`

## Execution Plan
- **archetype:** Protective Trim
- **action:** REDUCE_BTC_TACTICAL
- **entry_zone:** Spot market / tight limit near $47,492.6
- **invalidation:** Reclaim above $55,134.0 on 1D UTC close
- **size_note:** Per pre-written protective trim rules (exempt from Layer G blackout)
