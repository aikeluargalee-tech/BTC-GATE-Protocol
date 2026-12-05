# PACK 7 · built 2026-12-05 00:32:17 UTC / 2026-12-05 08:32:17 SGT · gate v1.2 · COMPLETE

## GATE Protocol v1.2 — Daily Status Pack
- **Evaluated (UTC):** `2026-12-05T00:32:17Z`
- **Instrument:** `OKX BTC-USDT SPOT` | **Live Price:** `$45,196.5`
- **Latest Closed 1D:** `2026-12-04` Close `$45,492.2` | **ATR14:** `$3,830.7` (0.25x = `$957.7`)

## Verdict: **PROTECTIVE_TRIM**
> Closed 1D bar (2026-12-04) closed at $45,492.2 below invalidation $55,134.0 (exempt from Layer G)

## Layers (`G → A → T → E`)
- **G (Gatekeeper):** `CLEAR` (NONE) — No qualifying Tier-1/Tier-2 event in window
- **A (Anchors):** `INVALIDATION_BROKEN (< 55,134.0)` | Protective Trim: `TRIGGERED` | Tol: `±0.50%` | Res: $61,500.0 (2026-12-01, OBSERVED) | Sup: BELOW_ALL_OBSERVED_LOWS | Inv: $55,134.0 (2026-11-21, OBSERVED)
- **T (Trend):** `BEAR` (`$81,200 -> $64,600 -> $62,234 -> $61,500`) — `EMA21` `$60,622.5` (-24.96%) | `SMA200` `$71,087.6` (-36.01%)
- **E (Economy):** `ALL_HOSTILE` | Data Gaps: `None`
- **DXY:** `104.945` (+0.90% 5d, +3.34% 20d) | Dir: `RISING` | Source: `Yahoo Finance (DX-Y.NYB)` | Date: `2026-12-04`
- **10Y Real Yield:** `2.95%` (+0.22pp 5d, +0.30pp 20d) | Dir: `RISING` | Source: `FRED API (DFII10)` | Date: `2026-12-03`
- **ETF 20D:** `-5,936.4M USD` | Dir: `OUTFLOWS` | Source: `BTC-AI-Navigator metrics.json (cmc)` | Window: `2026-11-05`..`2026-12-03` (20 trading days) | Excludes: `MSBT`

## Execution Plan
- **archetype:** Protective Trim
- **action:** REDUCE_BTC_TACTICAL
- **entry_zone:** Spot market / tight limit near $45,196.5
- **invalidation:** Reclaim above $55,134.0 on 1D UTC close
- **size_note:** Per pre-written protective trim rules (exempt from Layer G blackout)
