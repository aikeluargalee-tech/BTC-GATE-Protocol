# The GATE Protocol: A Minimal Four-Layer Decision Filter for Spot BTC/USDT Swing Trading

**Version 1.2 · December 2026**  
**Reference Implementation:** [`BTC-GATE-Protocol`](https://github.com/aikeluargalee-tech/BTC-GATE-Protocol)

---

## Abstract

Retail spot cryptocurrency swing trading fails less from poor market forecasting than from behavioral leakage: mid-range fee churn, headline-reactive market orders, premature knife-catching in downtrends, and reliance on simulated or unclosed chart signals. **The GATE Protocol** is a deterministic, reactive decision *filter*—not a prediction engine—designed for spot-only `BTC/USDT` rotation trading. It evaluates market conditions through four strictly ordered layers—**Gatekeeper (`G`) → Anchor (`A`) → Trend (`T`) → Economy (`E`)**—using only closed `00:00 UTC` daily bars, `OBSERVED` fractal pivots, and declared macro inputs. Most days, the protocol's intended output is **`WAIT`**. This paper documents the protocol's philosophy, formal specification (`v1.2`), trade archetypes, ranging-regime mechanics, software architecture, and a live empirical case study from the December 3–12, 2026 selloff.

---

## 1. Motivation: Six Failure Modes

GATE exists to prevent six recurring retail failure modes:

1. **Headline-reactive trading:** Entering mid-print market orders during CPI, NFP, FOMC, or geopolitical shocks when spreads widen and initial reactions frequently fade.
2. **Countertrend knife-catching:** Buying falling knives in confirmed downtrends without closed-bar structural confirmation.
3. **Mid-range churn:** Taking trades in the middle of a range where expected return is eroded by round-trip fees and slippage.
4. **Simulated-liquidity traps:** Treating `ESTIMATED` liquidation heatmaps or single-snapshot order-book walls as real, durable support or resistance.
5. **Analysis-volume theater:** Mistaking 2,000-word indicator-stacked reports for decision quality.
6. **Abandoning discipline under volatility:** Overriding pre-written risk rules precisely when volatility spikes.

---

## 2. Core Philosophy & Trader Profile

GATE is explicitly scoped for one profile:
- **Instrument:** `BTC/USDT`, spot only. Zero futures, zero margin, zero leveraged shorts.
- **Horizon:** Swing trading (days to weeks), preferring maker limit orders.
- **Objective:** **Net-BTC-first accounting**—grow net BTC holdings via bidirectional tactical rotations (`BTC → USDT` at unattractive risk, `USDT → BTC` lower) while managing drawdown and preserving a core cold-storage position.

Three axioms govern every rule:
1. **Location beats opinion.** Edge comes from *where* you act (band edges), not from predicting direction.
2. **The tide overrides the chart.** Multi-week macro conditions (`DXY`, `10Y` real yields, spot ETF flows) set the burden of proof and position size.
3. **Doing nothing is a position.** `WAIT` is a deliberate, high-value output.

---

## 3. Architecture: Strict `G → A → T → E` Hierarchy

The four layers are evaluated top-to-bottom. A lower layer may never override a higher one, with **one explicit risk-management exception**: **`PROTECTIVE_TRIM`** on a closed `1D` UTC break below the invalidation line.

```mermaid
flowchart TD
    Start["Daily Check (Closed 1D UTC Bars)"] --> TrimCheck{"Closed 1D &lt; Invalidation?"}
    TrimCheck -- "Yes (Risk-Off Exempt)" --> PT["PROTECTIVE_TRIM (Reduce Tactical BTC)"]
    TrimCheck -- "No" --> G{"Layer G: Event Window Active?"}
    G -- "Yes (Tier-1 48h / Tier-2 24h / 4h Shock)" --> WaitG["WAIT (Stand Down)"]
    G -- "Clear" --> A{"Layer A: Touching OBSERVED Anchor?"}
    A -- "Mid-Range" --> WaitA["WAIT (Alerts Set)"]
    A -- "Intraday Breach / Touch" --> Conf{"Closed 4H Confirmation?"}
    Conf -- "Pending" --> Watch["WATCH (Await Sweep-Reclaim or Rejection)"]
    Conf -- "Confirmed" --> T{"Layer T: Trend Permission?"}
    T -- "Denied" --> WaitT["WAIT (Trend Opposes)"]
    T -- "Permitted" --> E["Layer E: Economy Sizing &amp; Fee Bar"]
    E --> Exec["EXECUTABLE_WITH_RULES (Staged Limits + Plan)"]
```

### 3.1 Layer G — Gatekeeper (Event Layer)
- **Tier-1 Events (±48h window + post-event `1D` UTC close):** FOMC rate decisions, US CPI, major geopolitical shocks, major regulatory shocks, quarterly Deribit options expiries, exchange insolvencies/hacks. Default: stand down on new entries.
- **Tier-2 Events (±24h window + post-event `1D` UTC close):** US NFP, US PCE, monthly expiries. Stand down on new entries until post-event `1D` close.
- **Calendar Coverage Guard:** If `calendar.json` is empty or has no upcoming events beyond `now_utc`, Layer G reports `EVENT_COVERAGE_INCOMPLETE` and blocks new entries (`WAIT`) rather than falsely reporting `CLEAR`.
- **Shock / Panic Rule:** On an unscheduled shock headline, do nothing for **4 hours**; check `DXY` and `10Y` real yield; act only on the `1D` UTC close.
- **Protective Trim Exemption (v1.2):** Event blackouts govern *new* risk; invalidation rules govern *existing* risk. A closed `1D` break below Invalidation is exempt from Layer G.
- **Invariant:** Gatekeeper may only `BLOCK`, `SHRINK`, or `DELAY` entries—never `CREATE` or `ACCELERATE` a trade.

### 3.2 Layer A — Anchor (Bands Layer)
From closed `1D` UTC bars only (strictly excluding the forming candle), using **7-bar fractal pivots** (`3` bars left, `3` bars right) over the last `120` closed `1D` bars, select **at most 3 `OBSERVED` levels**:
1. **Upside Resistance:** Most recent `OBSERVED` swing high above price.
2. **Downside Support:** Most recent `OBSERVED` swing low below price and above Invalidation.
3. **Invalidation Line:** Major capitulation or trend-defining `OBSERVED` swing low.

**Strict Source Discipline:**
- **Primary:** `OBSERVED` raw closed-bar fractal pivots.
- **Secondary (spec-allowed):** `DERIVED` structural anchors (volume profile `POC/VAL/VAH`, anchored VWAP).
- **Forbidden:** `ESTIMATED` liquidation clusters/heatmaps, single-snapshot order-book walls, or unclosed forming candles.

**Arming & Confirmation:**
- **Band-touch tolerance:** `±0.50%` around an Anchor is the primary `WATCH` trigger (`0.25 × ATR14` is reported for structural reference and invalidation buffers).
- **Intraday breach distinction (`v1.2`):** Live price below Invalidation while `1D` is still forming is labeled `INTRADAY_INVALIDATION_BREACH — DAILY_CONFIRMATION_PENDING` (`WATCH` / `WAIT`), never `MID_RANGE` and never `PROTECTIVE_TRIM` until `00:00 UTC` closes.
- **Sweep-and-reclaim (buys):** Price sweeps below Support and a closed `4H` UTC bar reclaims above it within `≤ 3` closed `4H` bars (`12h`).
- **Closed-bar rejection (sells):** Price tests Resistance (`>= 0.995 × level`) and closes back below it on closed `4H` bars.

### 3.3 Layer T — Trend (Permission Layer)
Evaluated on closed `1D` `EMA21`, `SMA200`, and `OBSERVED` swing structure:
- **`BEAR` (`close < EMA21` and `close < SMA200`):** Natural trade is `Rotation Sell` at Resistance; buys restricted to deep support (`Countertrend Buy`, half size, skip freely).
- **`BULL` (`close > EMA21` and `close > SMA200`):** Natural trade is `Rotation Buy` at Support; guard against premature top-calling.
- **`RANGE` (mixed `EMA21`/`SMA200` alignment):** Fade only range edges at **`0.5×` size**; zero mid-range trades. Diagnostic notes explicitly surface underlying macro structure (e.g., bearish structure below `SMA200` with descending highs during a short-term `EMA21` reclaim).

### 3.4 Layer E — Economy (Macro Filter Layer)
Three objective inputs:
1. `20D` cumulative US spot BTC ETF netflows.
2. US Dollar Index (`DXY`) 5-day / 20-day direction.
3. US `10Y` real yield (`FRED: DFII10`) 5-day / 20-day direction.

States:
- **`ALL_HOSTILE`:** All `3` inputs verified hostile → double confirmation for longs, `0.5×` size.
- **`HOSTILE_PARTIAL` (`v1.2`):** `2+` verified hostile inputs and `0` friendly, with a declared `DATA_GAP` on the remaining input → preserves `0.5×` defensive sizing without claiming `ALL_HOSTILE`.
- **`ALL_FRIENDLY`:** All `3` inputs verified friendly (never reachable when any `DATA_GAP` exists).
- **`MIXED`:** Standard band-edge sizing.

---

## 4. Trade Archetypes & Sizing Economics

| Archetype | Trend | Trigger | Key Rule |
| :--- | :--- | :--- | :--- |
| **Rotation Sell (`BTC → USDT`)** | `BEAR` / `RANGE` | Closed `4H` rejection at Resistance | Pre-write both downside buyback target and upside re-entry invalidation (`2` consecutive `1D` closes above Resistance) |
| **Rotation Buy (`USDT → BTC`)** | `BULL` / `RANGE` | Closed `4H` sweep-and-reclaim at Support | Staged limit ladder; max `~30%` of available USDT |
| **Countertrend Buy** | `BEAR` only | Deep low sweep-and-reclaim | `0.5×` initial tranche; second `0.5×` only after `3+` closed `1D` bars hold above reclaimed Support |
| **Protective Trim** | Any | Closed `1D` `<` Invalidation | Exempt from Layer G; reduce tactical BTC sleeve per pre-written rules |

**Risk & Fee Floor:**
- Default risk: `0.5%–1.0%` (`0.75%` default) of total portfolio per rotation, halved in `RANGE`, `BEAR` countertrend, or `ALL_HOSTILE` / `HOSTILE_PARTIAL` regimes.
- Fee bar: `0.10%/side + 0.10%` slippage = **`0.30%` round trip**. Any targeted move below `1.5×` round-trip cost (`< 0.45%`) is declined as churn.

---

## 5. Implementation & Admission Discipline (`BTC-GATE-Protocol`)

The reference Python implementation ([`btc_gate/`](./btc_gate)) enforces every invariant in code and CI:
- **Data Ingestion ([`sources.py`](./btc_gate/sources.py)):** OKX (`1Dutc`, `4H`) primary with Binance/Kraken fallbacks, Yahoo Finance `DXY`, FRED API `DFII10`, and explicit `DATA_GAP` tagging (never zero-filled).
- **Decision Engine ([`gate.py`](./btc_gate/gate.py)) & Anchors ([`compute.py`](./btc_gate/compute.py)):** Pure closed-bar evaluation.
- **Persistence ([`store.py`](./btc_gate/store.py)):** SQLite (`data/gate.db`) with monotonic `PACK N` counter, `journal.md`, `journal.csv` (Google Sheets `IMPORTDATA`-ready), `pack.md`, `pack-full.md`, and `pack.json`.
- **Live Monitoring ([`tui.py`](./btc_gate/tui.py)):** 5-panel Retro IBM/Bloomberg `rich.live.Live` terminal HUD (`gate tui`) with WebSocket spot stream, 2 Hz redraw, and zero order execution.
- **Invariant Tests ([`test_rules.py`](./tests/test_rules.py)):** Verified on every GitHub Actions run (`00:15 UTC` daily; `13/13` passing).

**Feature Admission Rule:** Future enhancements (such as Spot vs. Perp CVD) are admitted *only* if they have a reliable, unblocked feed, consistent availability, and demonstrable decision improvement—never as a permanent `DATA_GAP`.

---

## 6. Live Empirical Case Study: December 3–12, 2026

Recorded verbatim in [`journal.md`](./journal.md), the protocol's first live deployment coincided with a sharp December 2026 drawdown:

| Date (UTC) | Closed `1D` (`-1d`) | Live Spot | Band State | `G / T / E` | Verdict |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `2026-12-03` | `$58,934.2` | `$52,695.3` | `INTRADAY_INVALIDATION_BREACH` (`$55,134.0`) | `EVENT_WINDOW / BEAR / HOSTILE_PARTIAL` | **`WAIT`** |
| `2026-12-04` | `$52,847.0` | `$51,348.1` | `INVALIDATION_BROKEN (< $55,134.0)` | `EVENT_WINDOW / BEAR / ALL_HOSTILE` | **`PROTECTIVE_TRIM`** |
| `2026-12-05` | `$45,492.2` | `$42,297.9` | `INVALIDATION_BROKEN (< $55,134.0)` | `CLEAR / BEAR / ALL_HOSTILE` | **`PROTECTIVE_TRIM`** |
| `2026-12-06` | `$43,078.9` | `$43,723.1` | `INVALIDATION_BROKEN (< $55,134.0)` | `CLEAR / BEAR / ALL_HOSTILE` | **`PROTECTIVE_TRIM`** |
| `2026-12-09`–`12` | `$46,920`–`$50,435` | `$45,847`–`$48,475` | `MID_RANGE` (`$40,787.1` – `$61,500.0`) | `BEAR / MIXED` | **`WAIT`** |

**Key Observations:**
1. **No mid-candle panic (`2026-12-03`):** Despite a `-10.6%` intraday drop below `$55,134.0`, GATE held **`WAIT`** until the `00:00 UTC` daily close confirmed the breakdown.
2. **Event-exempt protection (`2026-12-04`):** When `2026-12-03` closed at `$52,847.0`, `PROTECTIVE_TRIM` fired around `$51,348.1` even though US NFP was inside the `24h` Tier-2 window—protecting tactical capital ahead of a further drop to `$42,297.9` (`-17.6%` lower) on `2026-12-05`.
3. **Automatic reset to `WAIT` (`2026-12-09`–`12`):** Once a new `OBSERVED` swing low formed at `$40,787.1` and price stabilized around `$46.9k–$48.5k`, the system returned cleanly to **`WAIT`**.

---

## 7. Known Limitations & Quarterly Validation

- **Bull-trend opportunity cost:** Tactical `Rotation Sell`s risk under-exposure if price breaks out without revisiting Support (mitigated by mandatory upside re-entry invalidation).
- **Macro lag at cycle turns:** `Layer E` can remain `ALL_HOSTILE` at capitulation bottoms (mitigated by staged `0.5× + 0.5×` confirmation rather than full avoidance).
- **Quarterly Review (Section 5):** Every 3 months, the journal must score `WAIT` loss-avoidance, sweep-and-reclaim hit rate, **Net-BTC Alpha** (`(Ending BTC − Hold BTC) / Hold BTC`, net of fees), and **Countertrend Buy BTC-P&L** (with a 2-quarter negative kill-switch).

> *Through the Gate, at an Anchor, with Trend permission, sized per the Economy — act. Otherwise, `WAIT`. The journal decides whether the method lives.*
