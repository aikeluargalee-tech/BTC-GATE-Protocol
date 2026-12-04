# THE GATE PROTOCOL — Full Specification (v1.2)
**A minimal four-layer decision method for BTC/USDT spot swing trading**
Version 1.2 · December 2026 · Human-readable and AI-implementable

---

## 0. WHAT GATE IS (read first)

GATE is a decision *filter*, not a prediction engine. It does not forecast price. It answers one recurring question: **"May I act now, and if so, how much?"** Most days its correct output is **WAIT**, and that output is considered a success, not a failure.

Trader profile:
- **Pair / instrument:** `BTC/USDT`, spot only. No futures, no margin, no leveraged shorts.
- **Style:** swing trading, holding period days to weeks. Limit (maker) orders preferred.
- **Direction:** bidirectional rotation — sell tactical BTC into USDT when risk is unattractive, buy it back lower. Goal: **grow net BTC holdings through rotations** while managing drawdown and opportunity cost.
- **Capital:** moderate retail capital (`>US$20,000`), no leverage.

Core philosophy:
1. **Location beats opinion.** Almost all edge comes from *where* you act (band edges), not predicting direction.
2. **The tide overrides the chart.** Multi-week macro conditions (ETF flows, dollar, real yields) set the burden of proof and position size.
3. **Doing nothing is a position.** Mid-range entries are fee-erosive churn; `WAIT` is a high-value, deliberate answer.

---

## 1. THE FOUR LAYERS — CHECKED IN STRICT ORDER (`G → A → T → E`)

The layers are **ordered and hierarchical**. A lower layer may never override a higher one (with one explicit risk-management exception: **Protective Trim** on a closed `1D` break of the invalidation line).

### LAYER G — GATEKEEPER (Event Layer) · checked FIRST
**Question:** "Is there a qualifying scheduled or shock market event in the active window?"

- **Tier-1 Events (±48h window + post-event `1D` UTC close):** FOMC rate decisions, US CPI, major geopolitical shocks (war outbreak/escalation), major crypto regulatory shocks, quarterly Deribit options expiries, exchange black swans (hacks/insolvencies).
  - **Rule:** Default **stand down** on new entries until the event passes and at least one post-event `1D` UTC candle closes.
- **Tier-2 Events (±24h window + post-event `1D` UTC close):** US NFP, US PCE, monthly options expiries.
  - **Rule:** Stand down on new entries within 24h pre-event until post-event `1D` close (or if unavoidable, halve size + widen ladder spacing + require `1D`-close confirmation).
- **Shock / Panic Rule (pre-decided):** On an unscheduled shock headline: do nothing for **4 hours**; check `DXY` and `10Y` real yield; check whether any Anchor level was *closed through* on `1D`; act only on the `1D` UTC close.
- **Protective Trim Exemption (v1.2):** `Protective Trim` (a closed `1D` UTC break below the invalidation line) is **exempt** from Layer G's entry blackout because it is risk-off capital preservation already confirmed on a `1D` close.
- **Invariant:** Gatekeeper may only `BLOCK`, `SHRINK`, or `DELAY` entries. It may never `CREATE`, `TRIGGER`, or `ACCELERATE` a trade.

---

### LAYER A — ANCHOR (Bands Layer) · daily
**Purpose:** define *where* attention is permitted. Price between the levels = `WAIT`.

**Canonical Construction (v1.2):**
From **closed `1D` UTC bars only** (excluding the forming day's candle), using **7-bar fractal pivots** (`3` bars left, `3` bars right) over the last `120` closed `1D` bars, select **at most 3 `OBSERVED` levels**:
1. **Upside trigger / resistance:** most recent significant `OBSERVED` swing high above price (or nearest dense supply anchor).
2. **Downside trigger / support:** most recent significant `OBSERVED` swing low below price (above invalidation).
3. **Invalidation line:** the major capitulation or trend-defining `OBSERVED` swing low whose loss ends the current thesis.

**Allowed vs. Forbidden Sources:**
- `OBSERVED` (raw closed-bar fractal pivots) — **Primary / Preferred.**
- `DERIVED` (volume profile POC/VAL/VAH, anchored VWAP) — **Secondary only.**
- **FORBIDDEN:** `ESTIMATED` liquidation clusters/heatmaps, single-snapshot order-book walls, or any level from a forming (unclosed) candle.

**Band Interaction & Arming Rules:**
- **Band-touch tolerance:** within `±0.5%` (or `0.25 × ATR14`) of an Anchor, or wick/close touching the level → `WATCH`. Inside the envelope beyond tolerance → `WAIT`.
- **Protective Trim (break rule):** If `last_closed_1d.close < invalidation_line` → trigger **`PROTECTIVE_TRIM`** immediately (the one case where acting on a break, not a sweep, is correct).
- **Sweep-and-reclaim (buys at support):** Price sweeps below the downside Anchor, then a **closed `4H` UTC bar** closes back above the Anchor within `≤ 3` closed `4H` bars (`12h`). (`1H` closed bars may be monitored for early `WATCH`, but `4H` close is canonical.)
- **Closed-bar rejection (Rotation Sells at resistance):** Price tests/sweeps the upside Anchor and prints closed-bar rejection (e.g., upper-wick rejection or failed reclaim closing back below the Anchor on closed `4H`/`1D` bars).

---

### LAYER T — TREND (Permission Layer) · daily
Computed strictly from closed `1D` UTC bars (`EMA21`, `SMA200`, and `OBSERVED` swing structure):

- **BEAR TREND:** `close < EMA21` AND `close < SMA200` (with descending swing highs/lows).
  - Natural trade: `Rotation Sell` at upside resistance.
  - Buys permitted **only** at deep support with full sweep-and-reclaim + closed-bar confirmation (`Countertrend Buy`, half size, skip freely).
- **BULL TREND:** `close > EMA21` AND `close > SMA200` (with rising swing highs/lows).
  - Natural trade: `Rotation Buy` at downside support/pullbacks.
  - Sells permitted only into overextended rallies; guard against premature top-calling.
- **NO TREND / RANGE:** Mixed MA alignment (`EMA21` vs `SMA200` split) or flat/overlapping swings.
  - Fade range edges only with tight invalidation and reduced size (`0.5×`). Zero mid-range trades.

---

### LAYER E — ECONOMY (Macro Filter Layer) · weekly
Three objective inputs:
1. **20-day cumulative BTC spot ETF netflows** (outflows = headwind, inflows = tailwind).
2. **US Dollar Index (`DXY`)** 5d & 20d direction (rising = headwind).
3. **US `10Y` real yield (`DFII10`)** 5d & 20d direction (rising = headwind).

States:
- **ALL HOSTILE:** outflows + rising DXY + rising 10Y real yield → double confirmation for longs, `0.5×` size, patience in weeks.
- **ALL FRIENDLY:** inflows + falling DXY + falling 10Y real yield → raise bar for tactical sells; lean into pullback accumulation.
- **MIXED:** trade normally at band edges.
- **Data Gap Rule (v1.2):** Unavailable macro feeds must be explicitly declared `DATA_GAP` (never zero-filled or guessed). A `DATA_GAP` caps conviction and never upgrades a regime to `ALL FRIENDLY`.

---

## 2. THE DECISION RULE & TRADE ARCHETYPES

> **Through the Gate, at an Anchor, with Trend permission, sized per the Economy — act. Otherwise, wait.**

1. **Rotation Sell (`BTC → USDT`):** Bear/Range trend · upside Anchor test + closed-bar rejection · pre-written **downside buyback zone** AND **upside re-entry invalidation** (e.g., 2 consecutive `1D` closes above resistance) before execution.
2. **Rotation Buy (`USDT → BTC`):** Bull/Range trend · downside Anchor sweep-and-reclaim on closed `4H` bar · staged limit ladder.
3. **Countertrend Buy (Bear trend only):** Major low sweep-and-reclaim + `0.5×` initial tranche; a **second `0.5×` tranche** is permitted only after `3+` closed `1D` bars hold above the reclaimed Anchor (v1.2 staged confirmation). Skip freely.
4. **Protective Trim (Any trend):** Closed `1D` break below invalidation line → reduce tactical BTC exposure per pre-written rules (exempt from Layer G entry blackout).

---

## 3. SIZING, FEES & JOURNALING

- **Portfolio risk:** `0.5%–1.0%` of total portfolio per rotation (`0.5×` for countertrend or Tier-2/event windows).
- **Inventory cap:** max `~30%` of available USDT per accumulation.
- **Fee/slippage bar:** `0.10%/side` + slippage ≈ **`0.30%` round trip** (configurable per venue). Reject targeted moves `< 1.5×` round-trip cost (`< 0.45%`).
- **Net-BTC-first accounting:** Evaluate every rotation in **net BTC gained vs. buy-and-hold** first, USDT second.
- **Daily Journal (mandatory):** One line per day (`date · band/mid-range · G/T/E · decision · entry/invalidation · 2-week outcome`), plus **Quarterly Review** tracking:
  - `WAIT` days that avoided losses,
  - Sweep-and-reclaim hit rate,
  - **Net-BTC Alpha** (`(Ending BTC − Hold BTC) / Hold BTC`, net of fees),
  - **Countertrend Buy BTC-P&L** (kill-switch: if net-negative over 2 quarters, disable Countertrend Buys).

---

# PACK 3 · built 2026-12-04 06:37:43 UTC / 2026-12-04 14:37:43 SGT · gate v1.2 · COMPLETE

## GATE Protocol v1.2 — Daily Status Pack
- **Evaluated (UTC):** `2026-12-04T06:37:43Z`
- **Instrument:** `OKX BTC-USDT SPOT` | **Live Price:** `$52,446.0`
- **Latest Closed 1D:** `2026-12-03` Close `$52,847.0` | **ATR14:** `$3,194.5` (0.25x = `$798.6`)

## Verdict: **PROTECTIVE_TRIM**
> Closed 1D bar (2026-12-03) closed at $52,847.0 below invalidation $55,134.0 (exempt from Layer G)

## Layers (`G → A → T → E`)
- **G (Gatekeeper):** `EVENT_WINDOW` (TIER_2) — US Non-Farm Payrolls (Nov 2026) (Tier 2, +6.9h) — stand down until post-event 1D UTC close
- **A (Anchors):** `INVALIDATION_BROKEN (< 55,134.0)` | Protective Trim: `TRIGGERED` | Tol: `±0.50%` | Res: $62,234.3 (2026-11-27, OBSERVED) | Sup: BELOW_ALL_OBSERVED_LOWS | Inv: $55,134.0 (2026-11-21, OBSERVED)
- **T (Trend):** `BEAR` (`$81,970 -> $81,200 -> $64,600 -> $62,234`) — `EMA21` `$62,135.6` (-14.95%) | `SMA200` `$71,245.2` (-25.82%)
- **E (Economy):** `ALL_HOSTILE` | Data Gaps: `None`
- **DXY:** `105.101` (+1.05% 5d, +3.50% 20d) | Dir: `RISING` | Source: `Yahoo Finance (DX-Y.NYB)` | Date: `2026-12-04`
- **10Y Real Yield:** `2.91%` (+0.12pp 5d, +0.29pp 20d) | Dir: `RISING` | Source: `FRED API (DFII10)` | Date: `2026-12-02`
- **ETF 20D:** `-5,516.0M USD` | Dir: `OUTFLOWS` | Source: `BTC-AI-Navigator metrics.json (cmc)` | Window: `2026-11-05`..`2026-12-03` (20 trading days) | Excludes: `MSBT`

## Execution Plan
- **archetype:** Protective Trim
- **action:** REDUCE_BTC_TACTICAL
- **entry_zone:** Spot market / tight limit near $52,446.0
- **invalidation:** Reclaim above $55,134.0 on 1D UTC close
- **size_note:** Per pre-written protective trim rules (exempt from Layer G blackout)
