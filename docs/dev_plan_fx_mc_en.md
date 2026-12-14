# DeepLogTrace — FX × MC Review Workbench Development Plan

> **Status: In progress v1.5 (2026-12-14) — D2 closed; F0-1~F0-4, F1-1/F1-2/F1-4/F1-5/F1-6/F1-7/F1-8/F1-9, F2-1~F2-6, and F3-0/F3-1/F3-2/F3-3/F3-5 complete; F1-3 (equity % pending balance series) and F3-4 (R2 pending external event-calendar feed) partially blocked; F3-6 and F4 pending**
> **Created:** 2026-12-14 · **Data snapshot baseline:** 2026-12-14 (based on repository artifacts)
> **Primary track:** FX live trades × Monte Carlo signal alignment and analysis workbench
> **Related documents:** `docs/tech_roadmap_cn.md` (long-term architecture; this plan adds an execution layer for Phase 0), `README.md`

---

## 0. How to Use This Plan

- **Task IDs:** `F<phase>-<number>` (for example, `F2-3`). Check off tasks as they are completed.
- **Status markers:** `[ ]` not started · `[~]` in progress · `[x]` complete · `[!]` blocked (record the reason under the relevant decision in §7).
- **Progress updates:** After each phase, update the baseline figures in §2 and the task list in §8. Record plan changes in §9.
- **Guiding principle:** First make the full real-data workflow reproducible; then add automation and visualization. Every artifact must be reproducible from source inputs by scripts.

---

## 1. Background and Goals

### 1.1 Primary Track (Decision D1)

The repository currently contains two tracks:

| Track                                                                                    | Current state                                                                                                     | Recommendation                                       |
| ---------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------- |
| **A. FX × MC review:** live trade records × Monte Carlo signal validity analysis | Real data (9,051 trades and 3,770 MC signals) and runnable scripts exist, but are scattered and partly unfinished | **Primary track; covered by this plan**        |
| B. General log root-cause platform (embedding / anomaly detection / search / LLM)        | `src/` modules are empty; there is no end-to-end data workflow                                                  | **Freeze as a future candidate**, see Phase F5 |

> **Confirmed (D1, 2026-12-14):** Adopt FX × MC review as the primary track. Freeze the general log-platform capabilities under F5; revisit them if a concrete need arises.

### 1.2 Measurable Goals for This Plan

| ID | Goal                                       | Acceptance criteria                                                                                                                                                         |
| -- | ------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| G1 | Complete MC-signal-to-live-trade alignment | Cover all 9,051 rows in `all_trades.parquet`; produce detail output and eight summary tables                                                                              |
| G2 | Reproducible analysis pipeline             | `scripts/run_pipeline.sh [--start DATE --end DATE]` rebuilds the in-scope artifacts from raw inputs                                                                       |
| G3 | Historical comparisons for risk rules      | Each of three rules—currency-group correlation, event-period downgrade, and drawdown breaker—reports before/after P&L, win rate, profit factor (PF), and maximum drawdown |
| G4 | Minimal dashboard                          | Streamlit displays equity/drawdown, instrument P&L, session performance, and MC confidence tiers; a fifth rules-results tab is added when F3 outputs are available          |
| G5 | Core-logic test protection                 | Unit tests cover trade parsing/statistics and signal alignment; `pytest` passes                                                                                           |

### 1.3 Out of Scope

- No automatic order placement or live risk enforcement; rule modules are read-only and provide analysis only.
- No vector retrieval, anomaly detection, or local LLM root-cause analysis during this plan (frozen F5 items).
- No rewrite of the external `../fx_monte_carlo` repository (the MC engine); this repository consumes its artifacts only.
- No mobile app or multi-user account system.

---

## 2. Current Baseline (Starting Snapshot)

> Figures below are reported from repository artifacts and were reviewed on 2026-12-14. Update them as development progresses.

### 2.1 Data Inventory

| #   | Path                                                                         | Size / scope                                                                    | Producer                                  | Status                                                |
| --- | ---------------------------------------------------------------------------- | ------------------------------------------------------------------------------- | ----------------------------------------- | ----------------------------------------------------- |
| D1  | `data/raw/ai_training_cnn/daily_results/daily_results_profile{1..4}/*.csv` | 64 daily trade CSVs; 15 raw columns                                             | External strategy output                  | ✅ Available                                          |
| D2  | `data/processed/ai_training_cnn/all_trades.parquet`                        | **9,051 trades × 27 columns (v2)**; 2026-10-22 → 2026-12-03              | `scripts/analyze_trades.py`             | ✅ Closed convention cleaned (F1-2)                  |
| D3  | `data/processed/ai_training_cnn/all_trades.csv`                            | CSV copy of D2                                                                   | Same as D2                                | ✅ Available                                          |
| D4  | `data/processed/ai_training_cnn/logs_all.parquet`                          | 9,577 rows; **only covers 2026-11-16 → 2026-11-27**                      | `scripts/parse_logs_v2.py`              | 🟡 Coverage gap (legacy fx_bot investigation in F1-4)  |
| D5  | `data/processed/ai_training_cnn/logs_all.csv`                              | 2.9 MB                                                                          | Same as D4                                | 🟡 Available                                          |
| D6  | `data/processed/mc/mc_analysis_report.csv`                                  | **3,770 signals × 20 columns, 30 instruments**; 2026-09-13 → 2026-12-04 (relocated from root by F1-7) | `scripts/analyze_mc_history.py` | ✅ Available                                          |
| D7  | `data/processed/mc/mc_analysis_highconf.csv`                               | 1,653 high-confidence signals (≥ τ=0.55)                                      | Derived from D6                           | ✅ Available                                          |
| D8  | `mc_results/` → `../fx_monte_carlo/mc_results/`                         | 159 `mc_D_all_pairs_*.json` files plus audit reports (md/json)                | Daily output from external repository     | ✅ Consumed through symlink (gitignored)             |
| D9  | `data/processed/mc/mc_trade_alignment_result.legacy_debug6rows.csv`        | 6-row debug sample archived; the 9,051-row official detail is `mc_trade_full_report.csv` | `scripts/mc_trade_alignment.py` | ✅ Archived (F1-7)                                    |
| D10 | `data/raw/gemini_ai/logs/`                                                 | Shadow JSONL / JSON snapshots / plain-text logs (41 source files reconciled)  | `scripts/parse_shadow_logs.py`          | ✅ Ingested and reconciled (F1-4/F1-9)                |
| D11 | `data/processed/shadow/`                                                   | `shadow_events.parquet/.csv` 9,532 rows; `reconciliation.csv` (41 files); `parse_report.csv`; `README.md` | `scripts/parse_shadow_logs.py`       | ✅ F1-4/F1-9                                          |
| D12 | `data/processed/rules/`                                                    | R1-L1 direction/confidence filter (102 rows); R3 breaker (12 rows) + 549 trigger records; R1-L2 feasibility and R2 downgrade memos | `build_rules_direction_filter.py` / `build_rules_drawdown_breaker.py` | ✅ F3-3/F3-5/F3-0/F3-4                                |
| D13 | `reports/weekly/2026-W48.md` + `_appendix.csv`                             | Latest complete trading week (UTC 11-23 → 11-29): closed n=394, win rate 54.57%, closed_pl 508.96 SGD (limited-reference tier) | `scripts/build_weekly_report.py`     | ✅ F3-2                                                |

### 2.2 Baseline Metrics (`all_trades.parquet`, 9,051 rows)

**Overall**

| Metric                                                 |                                      Value | Notes                                                                                                                                        |
| ------------------------------------------------------ | -----------------------------------------: | -------------------------------------------------------------------------------------------------------------------------------------------- |
| Trades                                                 |                                      9,051 | TP 5,109 · SL 2,500 · **ACTIVE 1,442 (open trades; P&L is floating)**                                                                |
| Direction                                              |                     short 8,632 / long 419 | Strong short skew; strategy logic needs explanation                                                                                          |
| Instruments                                            |                                         13 | Does not match the 30 instruments in MC signals; investigate                                                                                 |
| Total `realized_pl` (descriptive incl. floating)      |                                 +53,778.11 SGD | **Primary closed `closed_pl` +51,865.54; ACTIVE `floating_pl` +1,912.58 listed separately, excluded from totals and win rate (D2 confirmed)** |
| Formal win rate (closed TP/SL convention)             |                                      67.76% (5,156/7,609) | `win_rate_closed_pct` uses 7,609 closed trades only; profile rates 67.69/67.76/67.50/68.10; ACTIVE trades excluded from the denominator (F1-2 implemented) |
| Descriptive legacy win rate (incl. ACTIVE floating)   |                                      66.7% | 6,033 wins / 3,018 losses; old `is_profit`/`is_loss` counted ACTIVE floating signs; kept for traceability only, not for conclusions        |
| Holding time                                           | median 10.37 h, mean 23.53 h, max 245.36 h | Long-held trades should be analyzed separately                                                                                               |

**By profile (`performance_summary.csv`, source convention)**

| Profile  | Trades | Win rate % | Total P&L | Avg win | Avg loss |   PF | Avg loss / avg win | Max drawdown (amount) | Avg hold (h) |
| -------- | -----: | ---------: | --------: | ------: | -------: | ---: | -----------------: | --------------------: | -----------: |
| profile1 |  1,924 |      66.68 | 11,346.72 |   25.47 |    33.28 | 1.53 |               0.77 |               -640.68 |        23.45 |
| profile2 |  2,378 |      66.61 | 13,593.93 |   25.01 |    32.78 | 1.52 |               0.76 |               -599.53 |        23.76 |
| profile3 |  2,430 |      66.38 | 14,377.03 |   25.49 |    32.72 | 1.54 |               0.78 |               -599.53 |        23.36 |
| profile4 |  2,319 |      66.97 | 14,460.43 |   25.44 |    32.71 | 1.58 |               0.78 |               -589.74 |        23.53 |

> Pattern: **high win rate but low win/loss ratio (average loss exceeds average win); results rely on win rate and trade count.** `max_loss_streak` is always 0, believed to be a statistics bug (Q1).

**Instrument P&L (`instrument_analysis.csv`, top and bottom three)**

| Rank          | Instrument | Trades |   Net P&L | Win rate | Avg pips |
| ------------- | ---------- | -----: | --------: | -------: | -------: |
| Profit Top 1  | AUD_JPY    |    304 | +3,902.98 |    78.3% |    23.92 |
| Profit Top 2  | AUD_USD    |    208 | +3,844.34 |    80.8% |    23.66 |
| Profit Top 3  | EUR_USD    |    202 | +3,289.43 |    79.7% |    18.90 |
| Loss Bottom 1 | USD_JPY    |    214 |   -496.93 |    51.4% |    -2.35 |
| Loss Bottom 2 | GBP_CHF    |     32 |   -347.70 |    43.8% |   -14.11 |
| Loss Bottom 3 | EUR_AUD    |     65 |   -326.87 |    56.9% |   -18.20 |

**Session performance (`session_analysis.csv`)**

| Session      | Trades |   Net P&L | Avg P&L | Win rate |
| ------------ | -----: | --------: | ------: | -------: |
| Asia         |    981 | +5,292.28 |    5.39 |    60.0% |
| Europe       |    429 | +1,133.01 |    2.64 |    66.7% |
| NY/Overnight |    968 | +7,168.64 |    7.41 |    73.2% |

**MC signal baseline (`mc_analysis_report.csv`, 3,770 signals)**

| Verdict | Count | Above threshold (≥0.55) | Count |
| ------- | ----: | ------------------------ | ----: |
| DOWN    | 1,971 | True                     | 1,653 |
| UP      |   991 | False                    | 2,117 |
| NO_EDGE |   764 |                          |       |
| RANGE   |    40 |                          |       |
| NEUTRAL |     4 |                          |       |

### 2.3 Code Inventory

| Script                        | Lines | Input → output                                              | Status / issue                                                                                                       |
| ----------------------------- | ----: | ------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------- |
| `analyze_trades.py`         |   335 | Daily-results CSV → `all_trades.parquet` + summary tables | ✅ Streak bug fixed (Q1, F1-1); 🟡 drawdown amount-only (Q3)                                                       |
| `parse_logs.py`             |   207 | `fx_bot` logs → `logs_all`                              | 🟡 Older logs parse zero lines (Q4)                                                                                  |
| `parse_logs_v2.py`          |   197 | Multiple log formats → `logs_all.parquet`                 | 🟡 Incomplete rules; hard-coded paths (Q5)                                                                           |
| `analyze_fcv2.py`           |   120 | `logs_all` → FCv2 phase report                            | ✅ Usable for temporary analysis                                                                                     |
| `compare_live_backtest.py`  |    96 | `logs_all` → live vs backtest comparison                  | ✅ Usable for temporary analysis; `reports/figures/` is created at runtime via `mkdir` and is not tracked in Git |
| `analyze_mc_history.py`     |   214 | `mc_results/*.json` → `mc_analysis_report.csv`          | ✅ Usable                                                                                                            |
| `mc_trade_alignment.py`     |   235 | MC signals + trade CSV → alignment output                   | 🟡 Only six sample trades; alignment logic duplicates the full-analysis script (Q6)                                  |
| `mc_trade_full_analysis.py` |   301 | Designed for eight report modules                            | ❌ Does not run: depends on missing `trades.csv`; has two duplicate `__main__` blocks (Q7)                       |

**Platform layer**

| Asset                                                                                      | State                                                                                                      |
| ------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------- |
| `src/ingestion.py`, `embedding.py`, `anomaly.py`, `search.py`, `llm_analyzer.py` | Empty files (0 lines)                                                                                      |
| `src/utils.py`                                                                           | 117 lines (device-detection utilities)                                                                     |
| `app/api.py`                                                                             | 118 lines; four business endpoints are placeholders                                                        |
| `app/dashboard.py`                                                                       | Empty file (0 lines)                                                                                       |
| `tests/test_ingestion.py`, `test_embedding.py`                                         | Empty files (0 lines)                                                                                      |
| `docs/architecture.md`, `docs/usage.md`                                                | Empty files (0 lines)                                                                                      |
| `requirements.txt`                                                                       | Includes torch / sentence-transformers / chromadb / mlx, heavy dependencies without corresponding code use |
| Git                                                                                        | `mc_results` and two MC alignment scripts are untracked; no dependency lock file (Q9)                    |

### 2.4 Known Issues

| ID  | Issue                                                                                                                                                                    | Impact                                        | Phase |
| --- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------- | ----- |
| Q1  | ~~Loss-streak calculation in `analyze_trades.py:96` was incorrect; `max_loss_streak` always zero~~ **✅ Fixed (F1-1, 2026-12-14)**: loss streaks now 28/34/38/30; independent recomputation matches | Risk statistics unreliable (resolved) | F1 ✅ |
| Q2  | ~~Two account conventions mixed: `101-…` (8,482 trades, main units=10,000 SGD) and `001-…` (569 trades, units 1/2/4/1,000 small real-money lot)~~ **🟡 Mitigated (F1-2, 2026-12-14):** `account_group` added; `account_group_summary.csv` keeps groups separate; cross-group P&L summation is prohibited in writing. Remaining: verify unit variants against broker statements | P&L must not be combined across groups (documented)       | F1 🟡 |
| Q3  | `max_drawdown` has amount only, no percentage; closed-trade and floating-P&L drawdown are not separated                                                                | Drawdown cannot be compared across accounts   | F1    |
| Q4  | Many older `fx_bot_*.log` files have `parsed_lines=0` in `parse_report.csv`; `logs_all` timeline has gaps (only 12 days)                                         | Insufficient log timeline coverage            | F1    |
| Q5  | Scripts use relative paths and depend on the current working directory; no unified entry point                                                                           | Pipeline is not reproducible with one command | F3    |
| Q6  | ~~Alignment logic duplicated in `mc_trade_alignment.py` and `mc_trade_full_analysis.py`~~ **✅ Fixed (F2-2, 2026-12-14):** shared `mc_alignment_core.py`; both 9,051-row outputs differ on zero columns; six unit tests | Drifting definitions (resolved)              | F2 ✅ |
| Q7  | ~~`mc_trade_full_analysis.py` has duplicate `__main__` blocks and depends on a missing file; execution fails~~ **✅ Fixed (F2-1, 2026-12-14):** reads `all_trades.parquet`; exits 0 from repo root; detail and summaries produced | Full alignment report missing (resolved)     | F2 ✅ |
| Q8  | Unused heavy dependencies are not separated                                                                                                                              | Slow, cumbersome environment setup            | F1    |
| Q9  | Latest scripts are uncommitted; no dependency lock; artifacts and source files are mixed at repository root                                                              | Poor traceability                             | F1    |
| Q10 | ~~Floating P&L for 1,442 ACTIVE trades mixed into totals and win-rate context~~ **✅ Fixed (F1-2, 2026-12-14):** primary metric uses TP/SL closed `closed_pl` (51,865.54 SGD); `floating_pl` (1,912.58 SGD) kept separate, excluded from totals and win-rate denominators; backtests use closed samples only | Conventions explicit and implemented (closed vs. floating split) | F1 ✅ |
| Q11 | ~~13 trade instruments vs 30 MC instruments; symbol normalization undefined (`EUR_USD` ↔ `EURUSD=X`)~~ **✅ Fixed (F1-8/F2-3, 2026-12-14):** `config/instrument_map.csv` covers 30 symbols in five buckets; realized match rate 100% (9,051/9,051 MATCHED) | Alignment match rate limited (resolved)       | F2 ✅ |

---

## 3. Phase Roadmap

| Phase                                                    | Goal                                                                                                          |  Estimate | Prerequisites                                           | Main outputs                                                              |
| -------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------- | --------: | ------------------------------------------------------- | ------------------------------------------------------------------------- |
| **F0** Positioning and data conventions            | Confirm primary track, define data contract, record decisions                                                 |   0.5 day | None                                                    | This plan, `data/processed/SCHEMA.md`, decision records                 |
| **F1** Stabilize the data foundation               | Fix bugs, clean conventions, extend parsing (including all D4 shadow logs), make the environment reproducible | 1–2 days | F0; tasks independent of unresolved D2 may proceed      | Cleaned trades, quality checks, locked dependencies, first cleanup commit |
| **F2** Full MC × live-trade alignment             | Repair alignment engine and generate full report for 9,051 trades                                             | 2–3 days | F1                                                      | `mc_trade_full_report.csv` + eight summary tables                       |
| **F3** Pipeline automation and risk-rule backtests | Data-source prep, one-command pipeline, weekly report, historical comparisons for three risk rules            | 2–3 days | F2; F3-0 data sources first                             | `run_pipeline.sh`, rule backtest reports                                |
| **F4** Minimal dashboard and service layer         | Streamlit dashboard and read-only API                                                                         | 3–5 days | F2 for core views; F3 outputs for the rules-results tab | `app/dashboard.py`, functional API endpoints                            |
| **F5** Future candidates (frozen)                  | Embedding / anomaly detection / search / LLM                                                                  |       TBD | Primary track stable and a real need identified         | —                                                                        |

**Execution order:** F0 → F1 → F2. After F2, F3-1 (pipeline entry point) may begin, and F3/F4 may proceed in parallel. F4 core views and API do not depend on completion of the risk-rule backtests; the rules-results tab (F4-4) depends on F3-3 through F3-5 outputs. F5 remains frozen and independent.

---

## 4. Detailed Phase Tasks

### Phase F0 — Positioning and Data-Convention Decisions (0.5 day)

**Goal:** Resolve direction and data-definition ambiguity before dependent implementation begins.

| Task | Action                                                                                                                                  | Output                                             | Acceptance criteria                                                                      | Status |
| ---- | --------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------- | ---------------------------------------------------------------------------------------- | ------ |
| F0-1 | Confirm primary track (D1); update the roadmap with a Phase 0 addition and align the README “Next steps” section with actual progress | `README.md` v0.3.0, `docs/tech_roadmap_cn.md` v0.1.1, latest English roadmap mirrored | Docs no longer point to empty `src/ingestion.py` as the next step; real script/artifact inventory and the four D2 conventions are documented | [x]    |
| F0-2 | Draft `SCHEMA.md`, defining each field’s type, unit, currency, timezone, and account group (canonical path `docs/SCHEMA.md`; old `data/processed/` path retired under F1-7) | `docs/SCHEMA.md` v0.3 | Covers all 27 columns of `all_trades.parquet` v2; documents both account-group rules      | [x]    |
| F0-3 | Resolve D2: SGD unit definition for `realized_pl`; meanings of `units=10000` and the small 001 units; treatment of ACTIVE trades | §5 conventions in `docs/SCHEMA.md` | Every ambiguous field has a written definition; residual items (balance series, missing SL/TP prices) explicitly noted | [x]    |
| F0-4 | Record the status of decisions D1–D4 in §7                                                                                            | This document, §7                                 | All four decisions have a recorded status; resolved decisions include a date             | [x]    |

**Definition of done:** `SCHEMA.md` v0.2 drafted; confirmed decisions recorded in §7; D2 four conclusions formalized in SCHEMA §5. Remaining F0 items: F0-1 roadmap/README alignment; F0-2 path unification under F1-7.

### Phase F1 — Stabilize the Data Foundation (1–2 days)

**Goal:** Make current data clean, checkable, reproducible, and correct the known bugs.

| Task | Issue  | Action                                                                                                                                                                                                                 | Output                                                                           | Acceptance criteria                                                                                                                                                 | Status |
| ---- | ------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------ |
| F1-1 | Q1     | Rewrite win/loss streak statistics: sort by time and accumulate consecutive positive/negative trades; fix `max_loss_streak` | Corrected `analyze_trades.py` | New output reports nonzero loss streaks (28/34/38/30); independent recomputation matches; longest run audited (profile3, 38 SL losses, JPY cluster) | [x]    |
| F1-2 | Q2/Q10 | Add `account_group` (`live_101` / `live_small_001`, the latter a real-money small account, not a demo); summarize groups separately by default; label any combined totals; split ACTIVE into `is_active` / `closed_pl` / `floating_pl`, floating excluded from totals and win-rate denominator | `all_trades.parquet` v2 + `performance_summary.csv` v2 + `account_group_summary.csv` | Validator flags ungrouped rows and checks `closed_pl + floating_pl ≈ realized_pl`; closed 51,865.54 SGD + floating 1,912.58 SGD recorded | [x]    |
| F1-3 | Q3     | Drawdown in both amount (SGD) and percentage; separate closed-only vs floating-inclusive conventions | `performance_summary.csv` v2 (`max_drawdown_closed`, `max_drawdown_incl_floating`, `dd_pct_of_gross_profit`) | Closed-amount and floating-inclusive columns shown side by side; percentage currently = share of closed gross profit; true equity percentage pending a balance series | [!]    |
| F1-4 | Q4/D4  | Investigate zero-line legacy `fx_bot_*.log` files (evidence: wrong source directory plus unmatched pipe-format regex as primary causes; five zero-byte files as secondary). Add parsing for **all** `data/raw/gemini_ai/logs/` shadow JSONL and plain-text logs     | `scripts/parse_shadow_logs.py`; `data/processed/shadow/shadow_events.parquet/.csv`, `reconciliation.csv`, `parse_report.csv`, `README.md` | JSONL 26 files / 3,346 rows reconciled 100%; snapshots 4/4; 10 plain-text files: 6,182 of 655,584 physical lines matched; large runner logs below the 90% line threshold are bucketed by reason and reported honestly, not forced | [x]    |
| F1-5 | —     | Add `scripts/validate_dataset.py`: required columns, numeric P&L, time range, and enums; duplicate `(account, trade_id)` and missing SL/TP prices are WARN; FAIL exits nonzero                                             | Validator + `data/processed/validation_report.json`                                                              | Current data: 0 FAIL / 6 WARN, exit 0; injected dirty rows: 3 FAIL, exit 1; temp file cleaned                                                                                                     | [x]    |
| F1-6 | Q8     | Split dependencies: empirically imported core packages (numpy/pandas/pyarrow) stay in `requirements.txt`; unused heavy packages (torch, sentence-transformers, sklearn, mlx, chromadb, fastapi, streamlit, etc.) move to `requirements-extras.txt` with module mapping; `requirements-lock.txt` records the full venv snapshot | Three dependency files | Core imports verified; validation chain and 6/6 unit tests stay green after split | [x]    |
| F1-7 | Q9     | Relocate root-level MC CSVs into `data/processed/mc/` (legacy 6-row debug file archived); finalize `.gitignore` (`data/`, `venv/`, `*.parquet`, `*.csv`, `mc_results/`, `.env`); fix path references; `pip freeze` lock; scoped cleanup commits without data artifacts | Standardized layout; commits `d88a159` / `1508235`; integration commit covers remaining code and docs | Data products excluded by ignore rules; code and small documents tracked; environment reproducible from core requirements | [x]    |
| F1-8 | Q11    | Draft instrument-name normalization map (`EUR_USD` / `EURUSD=X` / `EURUSD`) and assign each instrument a `currency_group` (jpy/eur/gbp/commodity/chf) for F3-3 bucketing                                       | `config/instrument_map.csv` (30 rows) + `docs/SCHEMA.md` §3; generator `build_instrument_map.py`                                     | All 13 trade instruments and all 30 MC names covered; every instrument grouped (jpy 7 / eur 6 / gbp 5 / chf 4 / commodity 8)                                                             | [x]    |
| F1-9 | D4     | Reconcile shadow-log outputs by file type (JSONL trade state / JSON snapshots / plain-text logs); list every unparsed file and reason; write outputs under `data/processed/shadow/`                                  | `data/processed/shadow/reconciliation.csv` (41 files) + `parse_report.csv` (three-type summary) + `README.md` | Source-file and record counts reconcile by type; empty files, bad lines, and unmatched lines all carry a reason column; nothing silently dropped | [x]    |

**Definition of done:** `validate_dataset.py` passes; all four profile summaries follow `SCHEMA.md`; the Git working tree is clean and dependencies are reproducible.

### Phase F2 — Full MC × Live-Trade Alignment (2–3 days, G1)

**Goal:** Match each trade to the latest instrument-specific MC signal before its opening time and produce an effectiveness report.

| Task | Issue | Action                                                                                                                                                                                                                                                                                                                                               | Output                                                             | Acceptance criteria                                                                                                              | Status |
| ---- | ----- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------- | ------ |
| F2-1 | Q7    | Repair `mc_trade_full_analysis.py`: remove duplicate second `__main__`; read `all_trades.parquet` directly instead of missing root `trades.csv`; retain eight report modules                                                                                                                                                                 | Runnable full-analysis script + detail CSV, six summary CSVs, counterfactual/drawdown JSON under `data/processed/mc/`          | `python scripts/mc_trade_full_analysis.py` succeeds from repo root (exit 0); all 9,051 trades MATCHED                                                             | [x]    |
| F2-2 | Q6    | Extract shared `scripts/mc_alignment_core.py` for symbol normalization, latest-prior-signal time matching, and confidence tiers; use it from both top-level scripts                                                                                                                                                                                | Shared module + `tests/test_mc_alignment_core.py` (6/6 passing)                                                                     | Row-by-row column comparison of both 9,051-row outputs: zero mismatches                                                                                          | [x]    |
| F2-3 | Q11   | Implement the instrument normalization map from F1-8; classify unmatched trades as `NO_DATA` and report separately                                                                                                                                                                                                                                 | `config/instrument_map.csv`; aligned detail carries `currency_group`; `summary_match_status.csv`, `summary_pair_coverage.csv` | Match rate 100% (9,051/9,051 MATCHED); NO_PAIR / NO_PRIOR both 0: all 13 pairs exist in the MC set and have prior signals                                     | [x]    |
| F2-4 | —    | Add `signal_age_hours` (signal time to trade open)                                                                                                                                                                                                                                                                                                 | Detail column + `summary_signal_age.csv`                                                                          | Median 8.28h (Q25 3.99 / Q75 14.29 / max 71.53); per-band ages reported                                                                                         | [x]    |
| F2-5 | —    | Run full dataset and produce eight summaries: (1) confidence tier × win rate/PF/total P&L; (2) with-signal vs against-signal; (3) Fibonacci-level performance; (4) instrument × signal quality; (5) holding-time buckets; (6) exit reason (TP/SL/ACTIVE); (7) longest win/loss streak; (8) counterfactual P&L filtered at high confidence (≥0.55) | Detail CSV + 12 `summary_*.csv` files + `summary_counterfactual.json` + `verify_alignment_summaries.py`          | Detail 9,051 rows; recompute check 7/7 passed (exit 0); counterfactual subset 3,479 trades / +28,927.70 shown beside full results                              | [x]    |
| F2-6 | —    | Audit alignment quality: manually review 20 matches; report whether HIGH/MED/LOW sample counts support conclusions (mark insufficient tiers “inconclusive”)                                                                                                                                                                                        | `audit_alignment.py` + `audit_sample.csv` + `AUDIT.md`; conventions in `data/processed/mc/README.md`             | Sample 20/20 rule-consistent (100% ≥ 95%); HIGH/MED conclusive, LOW limited reference, F618 (21 trades) inconclusive                                            | [x]    |

**Definition of done (G1):** Detail covers all 9,051 trades; eight summaries generate; shared module has unit tests; report header documents conventions, including ACTIVE treatment.

### Phase F3 — Pipeline Automation and Risk-Rule Backtests (2–3 days, G2/G3)

**Goal:** Rebuild in-scope artifacts with one command and produce historical comparisons for three risk rules.

| Task | Issue | Action                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              | Output                                                                                             | Acceptance criteria                                                                                                                                   | Status |
| ---- | ----- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- | ------ |
| F3-0 | P1/P2 | **Rule data-source prep**: ① `config/event_calendar.csv` ships field schema plus `placeholder_no_source` example rows only (no external feed; no fabricated event dates); ② `config/instrument_groups.csv` derives five buckets from `instrument_map.csv` (trade counts sum to 9,051); ③ R1-L2 feasibility memo `data/processed/rules/r1_l2_feasibility.md` (missing OANDA v20 token, M30/H1 candle pipeline, `.env`; no high-frequency backtest numbers this phase) | `config/event_calendar.csv` + `event_calendar.README.md`, `config/instrument_groups.csv`, `r1_l2_feasibility.md` | Group map covers all 13 trade instruments; L2 prerequisites documented; calendar-missing degradation plan written | [x]    |
| F3-1 | Q5    | `scripts/run_pipeline.sh`: `set -euo pipefail`; repo root resolved from script location; `venv/bin/python`; chains trade parsing → validation → instrument map → full alignment → recompute audit → sample audit → shadow reconciliation (existence guard) → three rule builders; nonzero exit on failure; `--start/--end` reserved (current analyzers do not filter by date; comments state this honestly) | One-command entry point (chmod 755); real run exit 0 | Six-step validation chain green; shadow step executed; rule outputs produced; unit tests 6/6 | [x]    |
| F3-2 | —    | `scripts/build_weekly_report.py`: picks the latest complete trading week; closed P&L (floating listed separately), instrument top/bottom, sessions, confidence bands, counterfactual high-confidence subset; Markdown plus CSV appendix; no fabricated equity curve | `reports/weekly/2026-W48.md` + `2026-W48_appendix.csv` | Sample week generated with exit 0; n=394, win rate 54.57%, closed_pl 508.96 SGD (limited-reference tier); figures self-checked against detail | [x]    |
| F3-3 | P1    | **R1-L1 delivered this phase as a closed-sample MC direction/confidence filter comparison** (recomputable from existing closed detail; rolling within-group correlation remains for after L2 prerequisites). Dimensions: with- vs against-signal; HIGH/MEDIUM/LOW bands; `mc_verdict`; currency group; high-confidence (≥0.55) toggle; combined conditions. Per-group n, win rate, closed P&L, gross win/loss, PF, average P&L, eligibility tier (n≥1000 conclusive; 300–999 limited; <300 inconclusive), plus excluded-sample rows. Rolling 20-day group correlation (≥0.75 half / ≥0.85 block) and R1-L2 high-frequency version deferred | `data/processed/rules/r1_direction_filter.csv` (102 rows) + `r1_direction_filter_summary.md` + `r1_l2_feasibility.md` | Closed n=7,609; closed_pl=51,865.54 SGD (recompute delta +0.0000); live_101 n=7,333 / PF 1.6196 conclusive; live_small_001 n=276 inconclusive; no L2 backtest numbers | [x]    |
| F3-4 | P2    | **R2 high-impact event-period downgrade degraded to a written rule memo plus reserved fields.** No external economic-calendar feed, no `.env`/token: no event-day P&L simulation and no fabricated slippage this phase. Memo carries pre-lock/resume multiplier table (0.0/0.5/1.0) and reserved fields; future rows with `status=active` drive the evaluator | `data/processed/rules/r2_event_downgrade.md`; `config/event_calendar.csv` schema placeholder | Rule memo and field reservation documented; dormant state explicit; comparison table awaits a calendar data source | [!]    |
| F3-5 | —    | R3 drawdown breaker evaluator (closed-P&L-sequence counterfactual sizing; no external feed): R3-a half size after N consecutive losses (N=3/5); R3-b half after drawdown >5%/10% of gross profit; R3-c freeze after three same-currency-group losses; sequences built per `(account_group, profile)` without interleaving; multiplier scales historical P&L only | `data/processed/rules/r3_drawdown_breaker.csv` (12 rows) + `r3_trigger_log.csv` (549 records) + `r3_drawdown_breaker_summary.md` | Baseline live_101 max drawdown 3,811.49 SGD, longest loss streak 110; trigger counts and drawdown compression documented; summary states ΔP&L is mechanical scaling, not an expected return; no equity curve (F1-3 blocker retained) | [x]    |
| F3-6 | —    | Split in-sample and out-of-sample: tune on 2026-10-22 → 2026-11-30; validate on 2026-12-01 → latest available. Do not fit rule parameters using out-of-sample data                                                                                                                                                                                                                                                                                                                                                                                | `reports/rules/validation_split.md`                                                              | Each rule comparison reports separate in-sample/out-of-sample results; flag likely overfit rules                                                      | [ ]    |

**Definition of done (G2/G3):** Pipeline completes end to end; R1-L1, R2, and R3 comparison reports exist (R1-L2 provides a feasibility conclusion only); out-of-sample conclusion is documented as adopt / reject / continue observing.

### Phase F4 — Minimal Dashboard and Service Layer (3–5 days, G4)

**Goal:** Make existing data easy to inspect through a dashboard and read-only API, without LLM or vector-database dependencies.

| Task | Action                                                                                                                                                                                          | Output                                | Acceptance criteria                                                             | Status |
| ---- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------- | ------------------------------------------------------------------------------- | ------ |
| F4-1 | Build Streamlit dashboard in `app/dashboard.py` with four core tabs: Overview (equity/drawdown), Instrument P&L, Session Performance, and MC Confidence Tiers                                 | Runnable dashboard                    | Option 1 in `./start.sh` opens the dashboard and all four core tabs show data | [ ]    |
| F4-2 | Add a data layer that reads parquet/CSV directly from `data/processed/`; use field names from `SCHEMA.md`                                                                                   | `app/data_loader.py`                | Dashboard renders the F1-cleaned data                                           | [ ]    |
| F4-3 | Replace the four placeholder API handlers in `app/api.py` with read-only `/api/trades/summary`, `/api/trades/by-instrument`, `/api/mc/signals`, and `/api/alignment/report` endpoints | Functional API                        | Endpoints appear in `/docs`; JSON values agree with summary tables            | [ ]    |
| F4-4 | Add a fifth dashboard tab for three risk-rule comparisons and trigger records; this tab depends on F3-3 through F3-5 outputs                                                                    | Rules-results tab                     | Read-only display of F3 artifacts; no order-placement controls                  | [ ]    |
| F4-5 | Add smoke tests for dashboard data loading and API endpoints using FastAPI `TestClient`                                                                                                       | `tests/test_api.py` + passing tests | Core endpoints and data-loading path are covered; `pytest` passes             | [ ]    |

**Definition of done (G4):** Four core tabs render complete data; the fifth rules tab renders when F3 outputs are available; API endpoints work; smoke tests pass; no trade-writing or order-placement functionality exists.

### Phase F5 — Future Candidates (Frozen; Do Not Start in This Plan)

| Candidate                                     | Prerequisite to start                                      | Notes                                                 |
| --------------------------------------------- | ---------------------------------------------------------- | ----------------------------------------------------- |
| `src/embedding.py` semantic retrieval       | A real need for natural-language search across logs        | Uses vector database from `requirements-extras.txt` |
| `src/anomaly.py` anomalous-period detection | Log coverage is improved (F1-4) and labeled examples exist | Start with rule thresholds before considering models  |
| `src/llm_analyzer.py` root-cause summaries  | Primary reporting workflow is stable                       | Local MLX model; data remains on device               |
| `src/search.py` search interface            | Embedding implementation is complete                       | —                                                    |

---

## 5. Data Contract (SCHEMA Draft Highlights)

> The full field definitions will be written to `data/processed/SCHEMA.md` (F0-2); this section records the draft conventions.

### 5.1 Core `all_trades` Fields

| Field                          | Type           | Convention (formalized in `docs/SCHEMA.md` §5 after D2)                                                                                |
| ------------------------------ | -------------- | --------------------------------------------------------------------------------------------------------------------------------------- |
| `trade_id`                   | int            | Unique within account; may repeat across accounts. Composite key: `(account, trade_id)`                                               |
| `instrument`                 | str            | Underscore format such as `EUR_USD`; normalize to MC symbol format such as `EURUSD=X` for alignment (F1-8/F2-2)                     |
| `direction`                  | str            | Lowercase `long` / `short`                                                                                                          |
| `units`                      | int            | OANDA units; 1 unit ≈ 1 SGD. `live_101` main lot 10,000 SGD (variants 2,500/5,000 present); `live_small_001` mixed 1/2/4/1,000. **Never sum units or P&L across groups.** |
| `realized_pl`                | float          | SGD book amount (= `closed_pl` for TP/SL; = `floating_pl` for ACTIVE). Primary reporting uses `closed_pl`; floating excluded from totals/win-rate denominator. Groups reported separately. |
| `exit_reason`                | str            | Enum: `TP` / `SL` / `ACTIVE`; update SCHEMA before adding values                                                                  |
| `open_time` / `close_time` | datetime (UTC) | Store in UTC; convert in display layer (SGT = UTC+8)                                                                                    |
| `account` / `profile`      | str            | `account` is broker account; `profile` is strategy configuration; use account when grouping multiple accounts                       |
| `hold_hours`                 | float          | `(close_time - open_time)` in hours; ACTIVE rows may retain age as of the snapshot                                                    |

### 5.2 Derived-Table Conventions

- Win rate: include only `exit_reason ∈ {TP, SL}`; exclude ACTIVE from wins and denominator.
- Win/loss ratio (`avg_win / avg_loss`): use the same convention and calculate separately by `account_group`.
- Drawdown: report closed-equity and floating-inclusive equity curves separately.
- MC signals: one signal snapshot may cover multiple instruments. Match the latest signal for the instrument strictly before trade open, and record signal age.

---

## 6. Engineering Conventions

### 6.1 Target Directory Layout

```text
DeepLogTrace/
├── data/
│   ├── raw/                    # Raw inputs (large files ignored by Git)
│   ├── processed/              # Parsed/cleaned outputs; SCHEMA.md lives here
│   └── mc/                     # Alignment detail and summaries (from F2)
├── reports/
│   ├── weekly/                 # Weekly reports (F3-2)
│   └── rules/                  # Rule backtest comparisons (F3-3 through F3-5)
├── scripts/                    # Executable analysis scripts; shared modules use *_core.py
├── app/                        # dashboard.py / api.py / data_loader.py
├── tests/                      # pytest cases and fixtures/
├── config/                     # settings.py, instrument_groups.csv (map + group), event_calendar.csv (F3-0)
└── docs/                       # Plans and design docs
```

### 6.2 Runtime and Dependencies

- Python virtual environment: `venv/` (already present); core dependencies in `requirements.txt`, optional dependencies in `requirements-extras.txt`.
- Run scripts from the repository root; resolve internal paths relative to the script file, not the shell working directory.
- Name dated artifacts `name_YYYYMMDD.parquet`; also write `name_latest.parquet` for the dashboard.

### 6.3 Git Policy

- Track scripts, docs, and configuration. Ignore large artifacts under `data/raw`, `data/processed`, `mc_results/`, and `venv/` according to `.gitignore` policy.
- One task per commit; use the existing `feat:` / `fix:` / `chore:` / `data:` message style.
- Add ignore rules before F1-7 is completed to avoid accidentally committing large CSV files.

### 6.4 Testing Requirements

- Add unit tests for the F2 shared alignment engine and F1 trade-statistics functions (fixtures under `tests/fixtures/`).
- Prefer implementing executable phase acceptance criteria as pytest assertions.
- G5 covers parsing/statistics and alignment logic; F4-5 separately adds dashboard-data and API smoke coverage.

---

## 7. Decision Register

| ID | Decision                                                                                        | Default recommendation                                                              | Decision/status                                                                                                                               | Date       | Decision maker |
| -- | ----------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- | ---------- | -------------- |
| D1 | Make FX × MC review the primary track; freeze general log-platform capabilities as F5          | Adopt recommendation                                                                | ✅ **Confirmed: FX × MC is primary; general platform frozen through F5**                                                               | 2026-12-14 | User           |
| D2 | Currency/unit convention for `realized_pl`; whether ACTIVE floating P&L is included in totals | Report groups separately; show closed-only and floating-inclusive totals separately | ✅ **Confirmed (2026-12-14, user answers; conventions in `docs/SCHEMA.md` §5):** (1) `realized_pl` is an SGD amount; OANDA 1 unit ≈ 1 SGD; (2) 101-group `units=10,000` = 10,000 SGD position size; (3) 001 group is a **real-money small account (`live_small_001`), not a demo/shadow account**; groups differ ~1,000× in size, P&L must not be summed across groups; (4) ACTIVE floating P&L is **excluded** from offline totals and win-rate denominators, kept in `floating_pl`; risk backtests use TP/SL closed samples only | 2026-12-14 | User |
| D3 | After F2, do risk backtests (F3) before dashboard (F4), or vice versa?                          | F3 first                                                                            | ✅ **Interleave: start with F3-1 pipeline entry point; progress F3 and F4 in parallel**                                                 | 2026-12-14 | User           |
| D4 | Include older shadow logs (`data/raw/gemini_ai/logs/`) in the parsing pipeline?               | Start with JSONL state files; defer plain-text logs                                 | ✅ **Include all: JSONL state files and plain-text logs (F1-4 / F1-9)**                                                                 | 2026-12-14 | User           |

### D2 Formal Conventions (confirmed 2026-12-14; replaces temporary assumptions A1–A4; definitions in `docs/SCHEMA.md` §5)

| ID | Formal conclusion | Implementation |
| -- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------- |
| D2-1 | `realized_pl` = SGD amount; OANDA 1 unit ≈ 1 SGD; never mixed with `pips`                                                                                                                                                                                                  | `all_trades.parquet`; all summary tables                         |
| D2-2 | 101-group `units=10000` = 10,000 SGD position size (2,500/5,000 lot variants present)                                                                                                                                                                                    | `units` column; `account_group_summary.csv`                     |
| D2-3 | 001 group = **`live_small_001` real-money small account** (units 1/2/4/1,000 mix), not a demo; its P&L must not be added to the 101-group total                                                                                                                                 | `account_group`; group summaries kept separately                 |
| D2-4 | ACTIVE floating P&L excluded from totals and win-rate denominator: `closed_pl` (TP/SL; 51,865.54 SGD total) is primary; `floating_pl` (1,912.58 SGD) descriptive only; backtests use closed samples only; validator fails when `closed_pl + floating_pl` deviates from `realized_pl` by >1 SGD | `closed_pl` / `floating_pl` / `is_active`; validator             |

> D2 closed: **F0-3 and F1-2 are unblocked and completed**. Remaining minor items: equity-curve drawdown percentage pending a balance series (F1-3 follow-up); 564 rows with missing SL/TP prices pending review.

---

## 8. Master Task Checklist

### F0 — Positioning and Data Conventions

- [x] F0-1 Confirm primary track and update roadmap/README (README v0.3.0 rewritten for the FX×MC track; `tech_roadmap_cn.md` adds a Phase 0 status section; latest English roadmap mirrored; `src/ingestion.py` no longer listed as next step)
- [x] F0-2 Data contract `SCHEMA.md` (canonical `docs/SCHEMA.md` v0.3; field definitions and account-group rules finalized; path unified under F1-7)
- [x] F0-3 Confirm P&L, units, and ACTIVE conventions (D2; four conclusions recorded in SCHEMA §5)
- [x] F0-4 Record D1–D4 conclusions (all four signed off with dates)

### F1 — Stabilize the Data Foundation

- [x] F1-1 Fix loss-streak statistics (Q1) — loss streaks 28/34/38/30, independent recomputation matches; longest run = profile3, 38 SL losses in JPY pairs (Oct 30 → Nov 2, total -2,236.99)

- [x] F1-2 Add account groups and clarify ACTIVE reporting (Q2/Q10; `closed_pl` 51,865.54 + `floating_pl` 1,912.58 SGD; validator cross-checks split)

- [!] F1-3 Add both drawdown conventions (Q3; closed amount + floating-inclusive amount + share-of-gross-profit delivered; equity % pending balance series)
- [x] F1-4 Extend legacy and all shadow log parsing (Q4/D4; `parse_shadow_logs.py`; 9,532 event rows; 41-file reconciliation; legacy fx_bot zero-line cause = wrong directory plus unmatched pipe regex; five empty files secondary)
- [x] F1-5 Add `validate_dataset.py` (0 FAIL / 6 WARN on current data; dirty injection yields 3 FAIL, exit 1)
- [x] F1-6 Split core and optional dependencies (Q8; core numpy/pandas/pyarrow in `requirements.txt`; heavy deps in `requirements-extras.txt`; `requirements-lock.txt` 120-row snapshot)
- [x] F1-7 Organize artifacts, Git tracking/ignore rules, and lock dependencies (Q9; root MC CSVs relocated to `data/processed/mc/`; `.gitignore` finalized; cleanup commits `d88a159`/`1508235`; integration commit covers remaining code and docs)
- [x] F1-8 Draft instrument normalization map (Q11 prep; `config/instrument_map.csv` 30 rows + SCHEMA §3)
- [x] F1-9 Reconcile shadow parsing outputs (D4; `reconciliation.csv` 41 files row-level; JSONL 3,346 rows 100%, snapshots 4/4, unmatched plain-text lines bucketed by reason; nothing silently dropped)

### F2 — Full MC × Live-Trade Alignment

- [x] F2-1 Repair `mc_trade_full_analysis.py` (Q7; exit 0, 9,051 trades MATCHED)
- [x] F2-2 Extract shared `mc_alignment_core.py` and add tests (Q6; 6/6 tests, zero column diff vs. full report)
- [x] F2-3 Implement instrument map and coverage statistics (Q11; MATCHED 100%, NO_PAIR/NO_PRIOR = 0)
- [x] F2-4 Add signal age (median 8.28h; `summary_signal_age.csv`)
- [x] F2-5 Run full analysis and produce eight summaries (G1; recompute check 7/7, exit 0)
- [x] F2-6 Audit match quality (20/20 = 100%; LOW limited reference, F618 inconclusive)

### F3 — Pipeline and Risk-Rule Backtests

- [x] F3-0 Rule data-source prep: `config/instrument_groups.csv` five-bucket table; `event_calendar.csv` schema placeholder plus degradation README; R1-L2 feasibility memo (P1/P2; no token/candle pipeline/.env, no high-frequency numbers)
- [x] F3-1 Add `run_pipeline.sh` with validation and shadow reconciliation (G2; real run exit 0; unit tests 6/6)
- [x] F3-2 Add weekly report generator (`build_weekly_report.py`; `reports/weekly/2026-W48.md` + appendix; week n=394, win rate 54.57%, closed_pl 508.96 SGD, limited-reference tier)
- [x] F3-3 Evaluate R1-L1 closed-sample direction/confidence filter (P1; `r1_direction_filter.csv` 102 rows + summary; closed n=7,609, closed_pl=51,865.54; three eligibility tiers; L2 feasibility memo only)
- [!] F3-4 Evaluate R2 event-period downgrade rule (P2; degraded to written memo plus reserved fields; blocker = external event-calendar feed; comparison table deferred to data-source availability)
- [x] F3-5 Evaluate R3 drawdown breaker (`r3_drawdown_breaker.csv` 12 rows + `r3_trigger_log.csv` 549 records + summary; closed-P&L sequence sizing simulation only; no equity curve)
- [ ] F3-6 Validate on an out-of-sample period (G3; next iteration)

### F4 — Dashboard and Service Layer

- [ ] F4-1 Build four core dashboard tabs (G4)
- [ ] F4-2 Add dashboard data loader
- [ ] F4-3 Implement four read-only API endpoints
- [ ] F4-4 Add rules-results tab (depends on F3-3 through F3-5 outputs)
- [ ] F4-5 Add API and dashboard-data smoke tests (separate scope from G5)

### F5 — Future Candidates (Frozen; Do Not Start)

- [ ] embedding / anomaly / search / llm_analyzer (reassess when prerequisites are met)

**Overall progress:** F0 `4/4` · F1 `8/9` (F1-3 [!]: equity percentage pending a balance series; amount conventions delivered) · F2 `6/6` · F3 `5/7` (F3-4 [!] pending external event-calendar feed; F3-6 out-of-sample split not done) · F4 `0/5` · F5 frozen

---

## 9. Change Log

| Version          | Date       | Changes                                                                                                                                                                                                                                                                                                                                                                                                                                                       | Author |
| ---------------- | ---------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------ |
| v1.0             | 2026-12-14 | Initial inventory of repository artifacts (§2); defined F0–F5 plan, Q1–Q11 issues, and D1–D4 decisions                                                                                                                                                                                                                                                                                                                                                    | —     |
| v1.1             | 2026-12-14 | Recorded D1 (FX × MC primary), D3 (pipeline first, F3/F4 interleaved), and D4 (include all shadow logs); left D2 pending with temporary assumptions A1–A4; added F1-9 reconciliation; marked F1-2 blocked                                                                                                                                                                                                                                                   | —     |
| English revision | 2026-12-14 | Produced English counterpart; clarified F3/F4 dependencies, four core dashboard tabs plus conditional fifth rules tab, D1–D4 registration, pipeline validation/reconciliation scope, and separate G5 vs UI/API smoke-test coverage                                                                                                                                                                                                                           | —     |
| v1.2             | 2026-12-14 | Synced with the Chinese plan: added F3-0 data-source task (event calendar + instrument group map + R1-L2 feasibility); split R1 into L1 daily-frequency (deliver) and L2 high-frequency (prerequisite-gated enhancement); F3-4 now depends on the F3-0 calendar; G5/F4-5 test scope split explicit; F4-4 dependency on F3-3~F3-5 marked; corrected `compare_live_backtest.py` note; marked assumption A2 approximate/unverified; F1-8 adds group assignment | —     |
| v1.3             | 2026-12-14 | Progress backfill: F1-5 validator (0 FAIL / 6 WARN; dirty injection 3 FAIL); F2-1 repaired full-analysis script; F2-2 shared engine `mc_alignment_core.py` + 6 unit tests; F1-8 map `config/instrument_map.csv` (30 symbols, five buckets) + `docs/SCHEMA.md` §3; F2-3 coverage stats (MATCHED 100%); F2-4 `signal_age_hours` (median 8.28h); F2-5 eight summary groups + recompute check 7/7; F2-6 sample audit 20/20; conventions documented in `data/processed/mc/README.md`. D2 still blocks F0-3/F1-2 | —     |
| v1.4             | 2026-12-14 | **D2 closed:** four conventions recorded in `docs/SCHEMA.md` §5 (SGD amount; 1 unit ≈ 1 SGD; 001 group is a real-money small account; ACTIVE floating excluded from totals); F0-3/F0-4 and F1-2 complete: `analyze_trades.py` v2 emits `account_group/is_active/closed_pl/floating_pl` and `account_group_summary.csv`; validator now classifies groups and reconciles closed + floating vs. realized (FAIL if gap >1 SGD); F1-3 partial (closed/floating drawdown amounts + share-of-gross-profit; equity % pending balance series); counterfactual JSON adds `closed_total_pl` as the risk-backtest primary column; Q2 mitigated, Q10 closed; provisional assumptions A1–A4 retired | —     |
| v1.5             | 2026-12-14 | **F0/F1 wrap-up plus first F3 rule-layer delivery**: ① F0-1 complete — `README.md` v0.3.0 rewritten around the FX×MC track (six-step validation chain commands, real script/artifact inventory, four D2 conventions; `src/ingestion.py` no longer the next step); `tech_roadmap_cn.md` adds the Phase 0 status section and freezes generic-logging modules; latest English roadmap mirrored; F0-2 closed on the canonical `docs/SCHEMA.md` v0.3 path. ② F1-4/F1-9 complete — `scripts/parse_shadow_logs.py` ingests 41 source files under `data/raw/gemini_ai/logs/`; `data/processed/shadow/` holds 9,532 event rows plus file-level reconciliation; legacy fx_bot zero-line cause evidenced as wrong directory plus unmatched pipe-format regex (five zero-byte files secondary); large plain-text runner logs below the 90% line threshold are bucketed by reason honestly rather than forced. ③ F1-6 complete — core numpy/pandas/pyarrow in `requirements.txt`; heavy packages in `requirements-extras.txt`; `requirements-lock.txt` full snapshot. ④ F1-7 complete — root MC CSVs relocated to `data/processed/mc/`; `.gitignore` finalized; cleanup commits `d88a159`/`1508235`. ⑤ F3-1 complete — `scripts/run_pipeline.sh` runs end to end (exit 0; existence guards for shadow and rule scripts). ⑥ F3-3 complete — `r1_direction_filter.csv` (102 rows; aligned/against × bands × currency groups × high-confidence toggle; three eligibility tiers; closed n=7,609, closed_pl=51,865.54 SGD, recompute delta +0.0000); R1-L2 feasibility memo only (no OANDA token/candle pipeline/.env). ⑦ F3-5 complete — `r3_drawdown_breaker.csv` (12 rows) plus `r3_trigger_log.csv` (549 records); closed-P&L sequence sizing simulation only, no equity curve. ⑧ F3-2 complete — `build_weekly_report.py` plus `reports/weekly/2026-W48.*` (week n=394, win rate 54.57%, closed_pl 508.96 SGD, limited-reference tier). ⑨ F3-0 complete — `config/instrument_groups.csv` five-bucket table, `event_calendar.csv` schema placeholder and degradation README; F3-4 degraded to `r2_event_downgrade.md` written rule plus reserved fields ([!] pending external event-calendar feed; no fabricated event numbers). ⑩ Validation chain six steps green; `verify_alignment_summaries.py` ALL CHECKS PASSED; unit tests 6/6. Remaining blockers: F1-3 equity percentage pending a balance series; F3-4 pending a calendar feed; F3-6 in-sample/out-of-sample split not done; F4 not started | —     |

---

> **Execution convention:** Proceed through F0 → F1 → F2. After F2, start F3-1 and interleave independent F3/F4 work as specified above. Check off each task when complete and add a change-log entry for plan changes. When a decision blocks a task, record the dependency in §7 and continue independent work.
