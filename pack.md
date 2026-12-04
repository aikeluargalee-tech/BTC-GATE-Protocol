# GATE Protocol v1.2 — Daily Status Pack
- **Evaluated (UTC):** `2026-12-04T00:44:54Z`
- **Instrument:** `OKX BTC-USDT SPOT` | **Live Price:** `$53,144.2`
- **Latest Closed 1D:** `2026-12-03` Close `$52,847.0` | **ATR14:** `$3,194.5` (0.25x = `$798.6`)

## Verdict: **PROTECTIVE_TRIM**
> Closed 1D bar (2026-12-03) closed at $52,847.0 below invalidation $55,134.0 (exempt from Layer G)

## Layers (`G → A → T → E`)
- **G (Gatekeeper):** `EVENT_WINDOW` (TIER_2) — US Non-Farm Payrolls (Nov 2026) (Tier 2, +12.8h) — stand down until post-event 1D UTC close
- **A (Anchors):** `INVALIDATION_BROKEN (< 55,134.0)` | Protective Trim: `TRIGGERED` | Tol: `±0.50%` | Res: $62,234.3 (2026-11-27, OBSERVED) | Sup: N/A | Inv: $55,134.0 (2026-11-21, OBSERVED)
- **T (Trend):** `BEAR` (`$81,970 -> $81,200 -> $64,600 -> $62,234`) — `EMA21` `$62,135.6` (-14.95%) | `SMA200` `$71,245.2` (-25.82%)
- **E (Economy):** `HOSTILE_PARTIAL` | Data Gaps: `etf_20d_netflows`

## Execution Plan
- **archetype:** Protective Trim
- **action:** REDUCE_BTC_TACTICAL
- **entry_zone:** Spot market / tight limit near $53,144.2
- **invalidation:** Reclaim above $55,134.0 on 1D UTC close
- **size_note:** Per pre-written protective trim rules (exempt from Layer G blackout)
