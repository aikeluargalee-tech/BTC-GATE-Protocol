# PACK 13 · built 2026-12-07 08:08:04 UTC / 2026-12-07 16:08:04 SGT · gate v1.2 · COMPLETE

## GATE Protocol v1.2 — Daily Status Pack
- **Evaluated (UTC):** `2026-12-07T08:08:04Z`
- **Instrument:** `OKX BTC-USDT SPOT` | **Live Price:** `$48,135.8`
- **Latest Closed 1D:** `2026-12-06` Close `$46,428.5` | **ATR14:** `$3,955.4` (0.25x = `$988.9`)

## Verdict: **PROTECTIVE_TRIM**
> Closed 1D bar (2026-12-06) closed at $46,428.5 below invalidation $55,134.0 (exempt from Layer G)

## Layers (`G → A → T → E`)
- **G (Gatekeeper):** `CLEAR` (NONE) — No qualifying Tier-1/Tier-2 event in window
- **A (Anchors):** `INVALIDATION_BROKEN (< 55,134.0)` | Protective Trim: `TRIGGERED` | Tol: `±0.50%` | Res: $61,500.0 (2026-12-01, OBSERVED) | Sup: BELOW_ALL_OBSERVED_LOWS | Inv: $55,134.0 (2026-11-21, OBSERVED)
- **T (Trend):** `BEAR` (`$81,200 -> $64,600 -> $62,234 -> $61,500`) — `EMA21` `$57,882.3` (-19.79%) | `SMA200` `$70,763.2` (-34.39%)
- **E (Economy):** `ALL_HOSTILE` | Data Gaps: `None`
- **DXY:** `104.929` (+0.52% 5d, +2.57% 20d) | Dir: `RISING` | Source: `Yahoo Finance (DX-Y.NYB)` | Date: `2026-12-07`
- **10Y Real Yield:** `2.95%` (+0.22pp 5d, +0.30pp 20d) | Dir: `RISING` | Source: `FRED API (DFII10)` | Date: `2026-12-03`
- **ETF 20D:** `-6,044.9M USD` | Dir: `OUTFLOWS` | Source: `BTC-AI-Navigator metrics.json (cmc)` | Window: `2026-11-06`..`2026-12-04` (20 trading days) | Excludes: `MSBT`

## Execution Plan
- **archetype:** Protective Trim
- **action:** REDUCE_BTC_TACTICAL
- **entry_zone:** Spot market / tight limit near $48,135.8
- **invalidation:** Reclaim above $55,134.0 on 1D UTC close
- **size_note:** Per pre-written protective trim rules (exempt from Layer G blackout)
