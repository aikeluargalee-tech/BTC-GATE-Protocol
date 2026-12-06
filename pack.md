# PACK 11 · built 2026-12-06 01:27:11 UTC / 2026-12-06 09:27:11 SGT · gate v1.2 · COMPLETE

## GATE Protocol v1.2 — Daily Status Pack
- **Evaluated (UTC):** `2026-12-06T01:27:11Z`
- **Instrument:** `OKX BTC-USDT SPOT` | **Live Price:** `$43,529.1`
- **Latest Closed 1D:** `2026-12-05` Close `$43,078.9` | **ATR14:** `$3,923.3` (0.25x = `$980.8`)

## Verdict: **PROTECTIVE_TRIM**
> Closed 1D bar (2026-12-05) closed at $43,078.9 below invalidation $55,134.0 (exempt from Layer G)

## Layers (`G → A → T → E`)
- **G (Gatekeeper):** `CLEAR` (NONE) — No qualifying Tier-1/Tier-2 event in window
- **A (Anchors):** `INVALIDATION_BROKEN (< 55,134.0)` | Protective Trim: `TRIGGERED` | Tol: `±0.50%` | Res: $61,500.0 (2026-12-01, OBSERVED) | Sup: BELOW_ALL_OBSERVED_LOWS | Inv: $55,134.0 (2026-11-21, OBSERVED)
- **T (Trend):** `BEAR` (`$81,200 -> $64,600 -> $62,234 -> $61,500`) — `EMA21` `$59,027.7` (-27.02%) | `SMA200` `$70,918.8` (-39.26%)
- **E (Economy):** `ALL_HOSTILE` | Data Gaps: `None`
- **DXY:** `104.9` (+0.86% 5d, +3.30% 20d) | Dir: `RISING` | Source: `Yahoo Finance (DX-Y.NYB)` | Date: `2026-12-04`
- **10Y Real Yield:** `2.95%` (+0.22pp 5d, +0.30pp 20d) | Dir: `RISING` | Source: `FRED API (DFII10)` | Date: `2026-12-03`
- **ETF 20D:** `-6,044.9M USD` | Dir: `OUTFLOWS` | Source: `BTC-AI-Navigator metrics.json (cmc)` | Window: `2026-11-06`..`2026-12-04` (20 trading days) | Excludes: `MSBT`

## Execution Plan
- **archetype:** Protective Trim
- **action:** REDUCE_BTC_TACTICAL
- **entry_zone:** Spot market / tight limit near $43,529.1
- **invalidation:** Reclaim above $55,134.0 on 1D UTC close
- **size_note:** Per pre-written protective trim rules (exempt from Layer G blackout)
