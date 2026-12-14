# DeepLogTrace — FX × MC Review Workbench Development Plan

> **Status:** Draft v1.2 — not started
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
| D2  | `data/processed/ai_training_cnn/all_trades.parquet`                        | **9,051 trades × 23 columns**; 2026-10-22 → 2026-12-03                  | `scripts/analyze_trades.py`             | ✅ Available; definitions need cleaning               |
| D3  | `data/processed/ai_training_cnn/all_trades.csv`                            | CSV copy of D2, 2.3 MB                                                          | Same as D2                                | ✅ Available                                          |
| D4  | `data/processed/ai_training_cnn/logs_all.parquet`                          | 9,577 rows; **only covers 2026-11-16 → 2026-11-27**                      | `scripts/parse_logs_v2.py`              | 🟡 Coverage gap                                       |
| D5  | `data/processed/ai_training_cnn/logs_all.csv`                              | 2.9 MB                                                                          | Same as D4                                | 🟡 Available                                          |
| D6  | `mc_analysis_report.csv`                                                   | **3,770 signals × 20 columns, 30 instruments**; 2026-09-13 → 2026-12-04 | `scripts/analyze_mc_history.py`         | ✅ Available                                          |
| D7  | `mc_analysis_highconf.csv`                                                 | 1,653 high-confidence signals (≥ τ=0.55)                                      | Derived from D6                           | ✅ Available                                          |
| D8  | `mc_results/` → `../fx_monte_carlo/mc_results/`                         | 159 `mc_D_all_pairs_*.json` files plus audit reports (md/json)                | Daily output from external repository     | ✅ Consumed through symlink                           |
| D9  | `mc_trade_alignment_result.csv`                                            | **Only 6 sample trades** (debug output, not full coverage)                | `scripts/mc_trade_alignment.py`         | 🟡 Partial                                            |
| D10 | `data/raw/gemini_ai/logs/`                                                 | 94 logs / 66 CSV / 60 JSONL / 36 JSON (shadow series)                           | Extend `scripts/parse_logs_v2.py` rules | 🟡 **All included in this plan (D4 confirmed)** |

### 2.2 Baseline Metrics (`all_trades.parquet`, 9,051 rows)

**Overall**

| Metric                                                 |                                      Value | Notes                                                                                                                                        |
| ------------------------------------------------------ | -----------------------------------------: | -------------------------------------------------------------------------------------------------------------------------------------------- |
| Trades                                                 |                                      9,051 | TP 5,109 · SL 2,500 · **ACTIVE 1,442 (open trades; P&L is floating)**                                                                |
| Direction                                              |                     short 8,632 / long 419 | Strong short skew; strategy logic needs explanation                                                                                          |
| Instruments                                            |                                         13 | Does not match the 30 instruments in MC signals; investigate                                                                                 |
| Total `realized_pl`                                  |                                 +53,778.11 | **Includes ACTIVE floating P&L; currency/unit definition unconfirmed (D2)**                                                            |
| Current script win rate (ACTIVE floating P&L included) |                                      66.7% | 6,033 wins / 3,018 losses; `is_profit`/`is_loss` use P&L sign, so ACTIVE trades are included; F1-2 will correct the reporting convention |
| Closed-trade win rate, TP/(TP+SL)                      |                                      67.1% | 5,109 / 7,609; excludes 1,442 ACTIVE trades; proposed formal post-F1 convention                                                              |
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
| `analyze_trades.py`         |   335 | Daily-results CSV → `all_trades.parquet` + summary tables | 🟡 Loss-streak bug (Q1); drawdown only reported as amount (Q3)                                                       |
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
| Q1  | Loss-streak calculation in `analyze_trades.py:96` is incorrect; `max_loss_streak` is always zero                                                                     | Risk statistics are unreliable                | F1    |
| Q2  | Two account conventions are mixed: `101-…` (8,482 trades, units=10,000) and `001-…` (569 trades, units=4, mini-unit convention); `realized_pl` magnitudes differ | P&L cannot be safely combined or compared     | F0/F1 |
| Q3  | `max_drawdown` has amount only, no percentage; closed-trade and floating-P&L drawdown are not separated                                                                | Drawdown cannot be compared across accounts   | F1    |
| Q4  | Many older `fx_bot_*.log` files have `parsed_lines=0` in `parse_report.csv`; `logs_all` timeline has gaps (only 12 days)                                         | Insufficient log timeline coverage            | F1    |
| Q5  | Scripts use relative paths and depend on the current working directory; no unified entry point                                                                           | Pipeline is not reproducible with one command | F3    |
| Q6  | Alignment logic is duplicated in `mc_trade_alignment.py` and `mc_trade_full_analysis.py`                                                                             | Risk of drifting definitions                  | F2    |
| Q7  | `mc_trade_full_analysis.py` has duplicate `__main__` blocks and depends on a missing file; current execution fails                                                   | Full alignment report is missing; blocks G1   | F2    |
| Q8  | Unused heavy dependencies are not separated                                                                                                                              | Slow, cumbersome environment setup            | F1    |
| Q9  | Latest scripts are uncommitted; no dependency lock; artifacts and source files are mixed at repository root                                                              | Poor traceability                             | F1    |
| Q10 | Floating P&L for 1,442 ACTIVE trades is mixed into total and win-rate context                                                                                            | Metrics need explicit conventions             | F1    |
| Q11 | 13 trade instruments vs 30 MC instruments; symbol normalization is undefined (`EUR_USD` ↔ `EURUSD=X`)                                                               | Alignment match rate may be limited           | F2    |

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
| F0-1 | Confirm primary track (D1); update the roadmap with a Phase 0 addition and align the README “Next steps” section with actual progress | Updated `docs/tech_roadmap_cn.md`, `README.md` | Docs no longer point to empty `src/ingestion.py` as the next step                      | [ ]    |
| F0-2 | Draft `data/processed/SCHEMA.md`, defining each field’s type, unit, currency, timezone, and account group                            | `data/processed/SCHEMA.md`                       | Covers all 23 columns of `all_trades.parquet`; documents both account-group rules      | [ ]    |
| F0-3 | Resolve D2: currency and unit definitions for `realized_pl`; meanings of `units=4` and `units=10000`; treatment of ACTIVE trades  | Decision section in `SCHEMA.md`                  | Every ambiguous field has a written definition or is explicitly marked “awaiting data” | [ ]    |
| F0-4 | Record the status of decisions D1–D4 in §7                                                                                            | This document, §7                                 | All four decisions have a recorded status; resolved decisions include a date             | [ ]    |

**Definition of done:** `SCHEMA.md` is drafted; confirmed decisions are recorded in §7; D2’s blocker and temporary assumptions are documented. Tasks that do not depend on D2 may proceed.

### Phase F1 — Stabilize the Data Foundation (1–2 days)

**Goal:** Make current data clean, checkable, reproducible, and correct the known bugs.

| Task | Issue  | Action                                                                                                                                                                                                                 | Output                                                                           | Acceptance criteria                                                                                                                                                 | Status |
| ---- | ------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------ |
| F1-1 | Q1     | Rewrite win/loss streak statistics: sort by time and accumulate consecutive positive/negative trades; fix `max_loss_streak`                                                                                          | Corrected `analyze_trades.py`                                                  | New output reports a nonzero loss streak; manually verify a five-loss sequence                                                                                      | [ ]    |
| F1-2 | Q2/Q10 | Add `account_group` (`live_101` / `shadow_001`); summarize groups separately by default; label any combined totals; mark ACTIVE rows and floating P&L separately                                                 | `all_trades.parquet` v2 + v2 summaries                                         | Quality checks detect ungrouped rows; summary headers state whether ACTIVE is included                                                                              | [!]    |
| F1-3 | Q3     | Report drawdown in both amount (account currency) and percentage (normalized to starting equity); separate closed-only and floating-inclusive conventions                                                              | `performance_summary.csv` v2                                                   | Both conventions appear side by side and are interpretable for the same profile                                                                                     | [ ]    |
| F1-4 | Q4/D4  | Investigate zero-line legacy `fx_bot_*.log` files (unmatched format, empty file, or path error). Add parsing for **all** `data/raw/gemini_ai/logs/` shadow JSONL and plain-text logs, then rerun parsing     | Updated `logs_all.parquet`, `parse_report.csv`, shadow-specific detail table | Parse rate >90% for known nonempty logs; timeline extends to September or unparseable cases are documented; shadow JSONL state-row counts reconcile to source files | [ ]    |
| F1-5 | —     | Add `scripts/validate_dataset.py`: check required columns, non-null fields, unique trade IDs, time range, account groups, and valid numeric P&L; exit nonzero on failure                                             | Validator + run log                                                              | Cleaned data passes; an intentionally corrupted row is detected                                                                                                     | [ ]    |
| F1-6 | Q8     | Split dependencies: keep core packages (pandas/numpy/pyarrow/pyyaml/tqdm) in `requirements.txt`; move unused ML/vector packages to `requirements-extras.txt` with purpose notes                                    | Two dependency files                                                             | Core environment supports all F1–F3 scripts                                                                                                                        | [ ]    |
| F1-7 | Q9     | Move scattered root CSV artifacts into standard `data/processed/` subdirectories; track the two untracked scripts; define `mc_results` symlink and `.gitignore` policy; generate a lock file with `pip freeze` | Standardized layout + initial cleanup commit                                     | Clean `git status` (artifacts excluded according to policy); a new user can reproduce the environment using the README                                            | [ ]    |
| F1-8 | Q11    | Draft instrument-name normalization map (`EUR_USD` / `EURUSD=X` / `EURUSD`) and assign each instrument a `currency_group` (jpy/eur/gbp/commodity/chf) for F3-3 bucketing                                       | Instrument section in `SCHEMA.md`                                              | Covers all 13 trade instruments and all 30 MC instrument names; every instrument has a group assignment                                                             | [ ]    |
| F1-9 | D4     | Reconcile shadow-log outputs by file type (JSONL trade state / JSON snapshots / plain-text logs); list every unparsed file and reason; write outputs under `data/processed/shadow/`                                  | `data/processed/shadow/*.csv` + reconciliation summary                         | Source-file counts and output-record counts reconcile by type; every unparsed file appears in the summary with a reason                                             | [ ]    |

**Definition of done:** `validate_dataset.py` passes; all four profile summaries follow `SCHEMA.md`; the Git working tree is clean and dependencies are reproducible.

### Phase F2 — Full MC × Live-Trade Alignment (2–3 days, G1)

**Goal:** Match each trade to the latest instrument-specific MC signal before its opening time and produce an effectiveness report.

| Task | Issue | Action                                                                                                                                                                                                                                                                                                                                               | Output                                                             | Acceptance criteria                                                                                                              | Status |
| ---- | ----- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------- | ------ |
| F2-1 | Q7    | Repair `mc_trade_full_analysis.py`: remove duplicate second `__main__`; read `all_trades.parquet` directly instead of missing root `trades.csv`; retain eight report modules                                                                                                                                                                 | Runnable full-analysis script                                      | `python scripts/mc_trade_full_analysis.py` succeeds from the repository root                                                   | [ ]    |
| F2-2 | Q6    | Extract shared `scripts/mc_alignment_core.py` for symbol normalization, latest-prior-signal time matching, and confidence tiers; use it from both top-level scripts                                                                                                                                                                                | Shared module + unit tests                                         | Both scripts return identical matches for the same trade                                                                         | [ ]    |
| F2-3 | Q11   | Implement the instrument normalization map from F1-8; classify unmatched trades as `NO_DATA` and report separately                                                                                                                                                                                                                                 | Map + alignment detail                                             | Match rate is reported; `NO_DATA` counts and reasons are explicit                                                              | [ ]    |
| F2-4 | —    | Add `signal_age_hours` (signal time to trade open)                                                                                                                                                                                                                                                                                                 | New detail column                                                  | Summary includes median and quantiles of signal age                                                                              | [ ]    |
| F2-5 | —    | Run full dataset and produce eight summaries: (1) confidence tier × win rate/PF/total P&L; (2) with-signal vs against-signal; (3) Fibonacci-level performance; (4) instrument × signal quality; (5) holding-time buckets; (6) exit reason (TP/SL/ACTIVE); (7) longest win/loss streak; (8) counterfactual P&L filtered at high confidence (≥0.55) | `data/processed/mc/mc_trade_full_report.csv` + `summary_*.csv` | Detail has 9,051 rows; all eight summaries can be recomputed from detail; counterfactual and full results are shown side by side | [ ]    |
| F2-6 | —    | Audit alignment quality: manually review 20 matches; report whether HIGH/MED/LOW sample counts support conclusions (mark insufficient tiers “inconclusive”)                                                                                                                                                                                        | Audit note in report header                                        | At least 95% agreement in the sample; small tiers are clearly labeled                                                            | [ ]    |

**Definition of done (G1):** Detail covers all 9,051 trades; eight summaries generate; shared module has unit tests; report header documents conventions, including ACTIVE treatment.

### Phase F3 — Pipeline Automation and Risk-Rule Backtests (2–3 days, G2/G3)

**Goal:** Rebuild in-scope artifacts with one command and produce historical comparisons for three risk rules.

| Task | Issue | Action                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              | Output                                                                                             | Acceptance criteria                                                                                                                                   | Status |
| ---- | ----- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- | ------ |
| F3-0 | P1/P2 | **Rule data-source prep**: ① Build `config/event_calendar.csv` (date, event, sensitive instruments, pre-lock minutes, resume minutes); label in-sample high-impact dates manually first; ② Fix R1 data conventions: R1-L1 uses existing daily data (`mc_history_long.csv`: `results.current_price / p_up / p_down / ann_vol`, plus daily per-group trade aggregates); ③ Assess prerequisites for L2 (M30/H1 high-frequency correlation): OANDA v20 token and candle-storage plan; do not start L2 until feasible                     | `config/event_calendar.csv`, `config/instrument_groups.csv`, data-source note in `SCHEMA.md` | Every in-sample high-impact date is listed; group map covers the 13 trade instruments; L2 feasibility conclusion recorded (start / defer with reason) | [ ]    |
| F3-1 | Q5    | Add `scripts/run_pipeline.sh` to run trade parsing, log parsing, MC history summary, dataset validation, signal alignment, reconciliation of shadow outputs, and summary/report generation. Resolve Python script paths via `Path(__file__).resolve().parents[1]` and shell paths relative to the shell script; accept `--start` / `--end` dates                                                                                                                                                                                            | One-command entry point                                                                            | From a clean environment, rebuild all in-scope F1/F2 artifacts from raw inputs; a second run gives reproducible numeric outputs                       | [ ]    |
| F3-2 | —    | Add `scripts/build_weekly_report.py` for equity/drawdown, instrument and session contribution, signal effectiveness, and counterfactual filtering; output Markdown plus CSV attachments                                                                                                                                                                                                                                                                                                                                                           | `reports/weekly/YYYY-Www.md`                                                                     | Generate a sample report for November; figures agree with F2 detail                                                                                   | [ ]    |
| F3-3 | P1    | **R1 currency-group exposure cap, two tiers**: **R1-L1 daily-frequency version (deliver this phase)** — JPY/EUR/GBP/commodity/CHF buckets; rolling within-group correlation on daily returns and signal-probability spread (20-day window); ≥0.75 halves exposure, ≥0.85 blocks new entries; compare P&L/PF/max drawdown before vs after. **R1-L2 high-frequency version (enhancement; do not start until prerequisites pass)** — M30/H1 rolling correlation; depends on the candle pipeline and OANDA token assessed in F3-0 | `reports/rules/r1_correlation.csv` + summary (mark L1/L2 status)                                 | L1: triggers, blocked trades, and P&L impact are recorded and recomputable from daily data; L2: feasibility note only, no backtest numbers            | [ ]    |
| F3-4 | P2    | **R2 high-impact event-period downgrade evaluator (depends on F3-0 calendar)**: simulate position multipliers around pre-lock/resume windows from `event_calendar.csv` (e.g., half size around CPI/FOMC); compare event-day vs ordinary-day P&L, win rate, and slippage loss                                                                                                                                                                                                                                                                | `reports/rules/r2_event_downgrade.csv`                                                           | Covers every labeled in-sample high-impact date; event-day vs ordinary-day table complete; dates without calendar entries must not be imputed         | [ ]    |
| F3-5 | —    | R3 drawdown breaker evaluator: simulate half-size after a >4% drawdown over three consecutive days, and freeze a group after a daily loss >1.5%                                                                                                                                                                                                                                                                                                                                                                                                     | `reports/rules/r3_drawdown_breaker.csv`                                                          | Include trigger times, simulated equity curve, and benchmark curve; no external price feed required                                                   | [ ]    |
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

| Field                          | Type           | Draft convention (pending D2 where noted)                                                                                               |
| ------------------------------ | -------------- | --------------------------------------------------------------------------------------------------------------------------------------- |
| `trade_id`                   | int            | Unique within account; may repeat across accounts. Composite key: `(account, trade_id)`                                               |
| `instrument`                 | str            | Underscore format such as `EUR_USD`; normalize to MC symbol format such as `EURUSD=X` for alignment (F1-8/F2-2)                     |
| `direction`                  | str            | Lowercase `long` / `short`                                                                                                          |
| `units`                      | int            | Interpret by `account_group`: `live_101` = contract units; `shadow_001` = mini units. **Do not sum units across groups.**   |
| `realized_pl`                | float          | Account-book currency; report shadow and live groups separately. ACTIVE rows contain floating values; label the aggregation convention. |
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
| D2 | Currency/unit convention for `realized_pl`; whether ACTIVE floating P&L is included in totals | Report groups separately; show closed-only and floating-inclusive totals separately | ⏳ **Awaiting user input (blocks final decisions for F0-3 / F1-2); temporary development assumptions below are not formal conventions** | —         | —             |
| D3 | After F2, do risk backtests (F3) before dashboard (F4), or vice versa?                          | F3 first                                                                            | ✅ **Interleave: start with F3-1 pipeline entry point; progress F3 and F4 in parallel**                                                 | 2026-12-14 | User           |
| D4 | Include older shadow logs (`data/raw/gemini_ai/logs/`) in the parsing pipeline?               | Start with JSONL state files; defer plain-text logs                                 | ✅ **Include all: JSONL state files and plain-text logs (F1-4 / F1-9)**                                                                 | 2026-12-14 | User           |

### D2 Temporary Assumptions

These assumptions are unconfirmed and only allow development code to run. Replace them with formal conventions after F0-3.

| ID | Temporary assumption                                                                                                                                                                                                                                             | Impact                              | How to confirm                                |
| -- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------- | --------------------------------------------- |
| A1 | Treat `realized_pl` as an account-book currency amount (likely USD); do not mix it with pips                                                                                                                                                                   | Summary and counterfactual P&L      | Check broker account statement currency       |
| A2 | `units=10000` in 101-series accounts represents contract units (**approximate and unverified**: roughly 0.1 standard lot under OANDA conventions; development placeholder only, must not appear in a formal convention); aggregate only within its group | F1-2 cleaning and position analysis | Check broker contract specifications          |
| A3 | `units=4` in 001-series shadow accounts represents simulated mini units for shadow signal tracking; exclude from live capital P&L comparisons                                                                                                                  | `account_group` assignment        | Check shadow configuration                    |
| A4 | Store ACTIVE floating P&L separately in `floating_pl`; report both closed-only and floating-inclusive totals, never as one unlabeled P&L number                                                                                                                | Headers of all summaries            | Confirm with user and record in `SCHEMA.md` |

> Blocked tasks should be marked `[!]` in §8 with the decision dependency. Current blocker: **F1-2 depends on D2**. F0-3 may document unresolved fields as “awaiting data”; independent F0/F1 work may continue.

---

## 8. Master Task Checklist

### F0 — Positioning and Data Conventions

- [ ] F0-1 Confirm primary track and update roadmap/README
- [ ] F0-2 Draft `data/processed/SCHEMA.md`
- [ ] F0-3 Confirm P&L, units, and ACTIVE conventions (D2)
- [ ] F0-4 Record D1–D4 status

### F1 — Stabilize the Data Foundation

- [ ] F1-1 Fix loss-streak statistics (Q1)

- [!] F1-2 Add account groups and clarify ACTIVE reporting (Q2/Q10; blocked on D2)

- [ ] F1-3 Add both drawdown conventions (Q3)
- [ ] F1-4 Extend legacy and all shadow log parsing (Q4/D4)
- [ ] F1-5 Add `validate_dataset.py`
- [ ] F1-6 Split core and optional dependencies (Q8)
- [ ] F1-7 Organize artifacts, Git tracking/ignore rules, and lock dependencies (Q9)
- [ ] F1-8 Draft instrument normalization map (Q11 preparation)
- [ ] F1-9 Reconcile shadow parsing outputs (D4)

### F2 — Full MC × Live-Trade Alignment

- [ ] F2-1 Repair `mc_trade_full_analysis.py` (Q7)
- [ ] F2-2 Extract shared `mc_alignment_core.py` and add tests (Q6)
- [ ] F2-3 Implement instrument map and `NO_DATA` classification (Q11)
- [ ] F2-4 Add signal age
- [ ] F2-5 Run full analysis and produce eight summaries (G1)
- [ ] F2-6 Audit match quality

### F3 — Pipeline and Risk-Rule Backtests

- [ ] F3-0 Rule data-source prep: event calendar CSV, instrument group map, R1-L2 feasibility assessment (P1/P2)
- [ ] F3-1 Add `run_pipeline.sh` with validation and shadow reconciliation (G2)
- [ ] F3-2 Add weekly report generator
- [ ] F3-3 Evaluate R1-L1 daily-frequency correlation rule; L2 high-frequency version yields feasibility conclusion only (P1)
- [ ] F3-4 Evaluate R2 event-period downgrade rule (depends on F3-0 calendar, P2)
- [ ] F3-5 Evaluate R3 drawdown breaker
- [ ] F3-6 Validate on an out-of-sample period (G3)

### F4 — Dashboard and Service Layer

- [ ] F4-1 Build four core dashboard tabs (G4)
- [ ] F4-2 Add dashboard data loader
- [ ] F4-3 Implement four read-only API endpoints
- [ ] F4-4 Add rules-results tab (depends on F3-3 through F3-5 outputs)
- [ ] F4-5 Add API and dashboard-data smoke tests (separate scope from G5)

### F5 — Future Candidates (Frozen; Do Not Start)

- [ ] embedding / anomaly / search / llm_analyzer (reassess when prerequisites are met)

**Overall progress:** F0 `0/4` · F1 `0/9` (F1-2 blocked on D2) · F2 `0/6` · F3 `0/7` · F4 `0/5` · F5 frozen

---

## 9. Change Log

| Version          | Date       | Changes                                                                                                                                                                                                                                                                                                                                                                                                                                                       | Author |
| ---------------- | ---------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------ |
| v1.0             | 2026-12-14 | Initial inventory of repository artifacts (§2); defined F0–F5 plan, Q1–Q11 issues, and D1–D4 decisions                                                                                                                                                                                                                                                                                                                                                    | —     |
| v1.1             | 2026-12-14 | Recorded D1 (FX × MC primary), D3 (pipeline first, F3/F4 interleaved), and D4 (include all shadow logs); left D2 pending with temporary assumptions A1–A4; added F1-9 reconciliation; marked F1-2 blocked                                                                                                                                                                                                                                                   | —     |
| English revision | 2026-12-14 | Produced English counterpart; clarified F3/F4 dependencies, four core dashboard tabs plus conditional fifth rules tab, D1–D4 registration, pipeline validation/reconciliation scope, and separate G5 vs UI/API smoke-test coverage                                                                                                                                                                                                                           | —     |
| v1.2             | 2026-12-14 | Synced with the Chinese plan: added F3-0 data-source task (event calendar + instrument group map + R1-L2 feasibility); split R1 into L1 daily-frequency (deliver) and L2 high-frequency (prerequisite-gated enhancement); F3-4 now depends on the F3-0 calendar; G5/F4-5 test scope split explicit; F4-4 dependency on F3-3~F3-5 marked; corrected `compare_live_backtest.py` note; marked assumption A2 approximate/unverified; F1-8 adds group assignment | —     |

---

> **Execution convention:** Proceed through F0 → F1 → F2. After F2, start F3-1 and interleave independent F3/F4 work as specified above. Check off each task when complete and add a change-log entry for plan changes. When a decision blocks a task, record the dependency in §7 and continue independent work.
