# 📄 DeepLogTrace Technical Roadmap & System Design

> **FX trades × Monte Carlo signal-alignment review workbench (main line) ｜ Generic log root-cause platform (frozen Phase 5 candidate)**
>
> Version: 0.3.0 | Date: 2026-12-14 | Status: F0-1 main-line alignment (previous draft: 0.2.2, 2026-11-27)
>
> Revision note (2026-12-14, F0-1): added **Phase 0 — FX × MC review workbench (current main line)** at the top of Section 6; the generic-logging platform (ingestion / embedding / anomaly / search / LLM) is marked **frozen as a Phase 5 candidate**; Phases 1–5 below are retained as the deferred blueprint, with frozen items annotated.

---

## Table of Contents

- [1. Project Overview](#1-project-overview)
- [2. Core Design Principles](#2-core-design-principles)
- [3. System Architecture](#3-system-architecture)
- [4. Data Processing Pipeline](#4-data-processing-pipeline)
- [5. Module Responsibilities](#5-module-responsibilities)
- [6. Phased Development Roadmap](#6-phased-development-roadmap)
- [7. Platform Compatibility Strategy](#7-platform-compatibility-strategy)
- [8. Technology Stack](#8-technology-stack)
- [9. Security Defaults](#9-security-defaults)
- [10. Configuration Switches](#10-configuration-switches)
- [Changelog](#changelog)

---

## 1. Project Overview

> 🟣 **Current main line (Decision D1, 2026-12-14):** the active product is the **FX trades × Monte Carlo signal-alignment review workbench** — local-first, read-only analysis of live trading records against daily MC signals. The generic log root-cause platform described below is a **frozen Phase 5 candidate**; its architecture and phase framework are retained for reference, not used as the current development backlog.

**DeepLogTrace**'s long-term vision (frozen to Phase 5) is a **local-first, AI-powered platform for intelligent log analysis and root cause tracing**. Unlike simple keyword search tools, it automates the complete analytical lifecycle — from raw log ingestion to structured parsing, semantic understanding, anomaly detection, event correlation, and root cause identification — while keeping all data on your local device. The active FX × MC main line covers trade parsing, instrument normalization, full signal alignment, verified summaries, sampled audits, and rule comparisons, with all artifacts stored locally and reproducible by script.

**Core Philosophy:** Data never leaves your control. Models run locally. Insights are actionable and traceable to evidence. Architecture is extensible.

**Non-goals (v0.x):** real-time streaming, multi-tenant use, cloud-hosted inference, graph databases, Kafka, distributed processing, knowledge graphs. Revisit these only after real log data exposes a concrete limit. The system is batch-oriented.

**Success criteria (to be filled in during Phase 0):** target log volume per run, maximum end-to-end latency, F1 floor versus the baseline backend, false-positive budget per source per day.

---

## 2. Core Design Principles

| Principle                                     | Description                                                                                                                           |
| --------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| **Analysis First, Visualization Later** | Build analytical depth first; dashboards are output layers, not drivers                                                               |
| **Modular & Loosely Coupled**           | Every component works independently — test, replace, or upgrade without breaking the pipeline                                        |
| **Privacy & Local-First**               | Logs remain on your device. Embeddings and models run locally. No external data transmission                                          |
| **Secure by Default**                   | Loopback-only binding, offline model loading, redaction available, LLM has no tool access. Widening exposure requires explicit opt-in |
| **Switch-Gated Evolution**              | Heavy or risky capabilities (deep models, LLM, non-loopback binding) sit behind config switches, off or restricted by default         |
| **Measure Before Trusting**             | No model becomes a default until it beats the baseline in the evaluation harness                                                      |
| **Cross-Platform, Tiered Performance**  | Full acceleration on Apple Silicon; lightweight CPU mode on Linux/ARM — same codebase                                                |
| **Model-Agnostic Design**               | No vendor lock-in. Swap between lightweight detection models and deep reasoning LLMs as needed                                        |

---

## 3. System Architecture

```
Data Sources ──▶ Ingestion & Parsing ──▶ Structured Data
(app, syslog,    - format auto-detect    - templates
 JSON, custom)   - redaction (optional)  - metadata index
                 - timestamp normalize   - time series
                 - template extraction        │
                                              ▼
                                     Feature Engineering
                                     - window aggregation
                                     - template-ID sequences
                                     - normalization
                                         │            │
                          ┌──────────────┘            └───────────────┐
                          ▼                                           ▼
                  Anomaly Detection                         Semantic Search
                  - baseline (default)                      - embed unique templates
                  - LSTM / autoencoder (opt-in)             - local vector index
                  - dynamic thresholds                      - similarity ranking
                          │                                           │
                          └──────────────┐            ┌───────────────┘
                                         ▼            ▼
                                     Event Correlation
                                     - window grouping (default)
                                     - topology / rules (Phase 5)
                                                 │
                                                 ▼
                                       LLM Analysis (opt-in)
                                       - evidence-cited root cause
                                       - correlation explanation
                                       - remediation advice
                                                 │
                                                 ▼
                                    Visualization (read-only)
                                    - dashboard, reports
```

**Data Flow:** Raw Logs → Parsing → Structuring → Feature Engineering → (Anomaly Detection ∥ Semantic Search) → Event Correlation → LLM Root Cause Analysis → Visualization

Anomaly detection and semantic search both consume features/structured data and run independently; the correlation stage joins their outputs into event groups, and the LLM stage explains those groups. Each stage produces independently verifiable output before passing to the next.

---

## 4. Data Processing Pipeline

### Stage 1 — Log Ingestion & Parsing

- **Goal:** Convert unstructured log text into structured, queryable records
- Identify timestamps, severity levels, source components, and message bodies
- Normalize timestamps, including syslog entries with no year or timezone (configurable defaults) and cross-source clock skew
- Extract log message templates (Drain3 evaluated against a regex baseline) to reduce cardinality explosion
- Optional redaction of IPs, MACs, usernames, and tokens before anything is stored
- **Output:** Normalized structured entries with consistent schema

### Stage 2 — Feature Engineering

- **Goal:** Transform structured logs into numerical representations suitable for modeling
- Time-window aggregation, template-ID sequence construction, categorical encoding
- Handle missing values, normalization, and temporal context building
- **Output:** Feature matrix + time-series index

### Stage 3 — Anomaly Detection

- **Goal:** Flag time periods and log sequences that deviate from learned normal patterns
- **Baseline backend (default):** template-frequency z-scores, new-template detection, rate spikes. Cheap, explainable, no training data cold-start problem
- **Deep backends (opt-in):** LSTM over template-ID sequences (DeepLog-style), autoencoder reconstruction error
- Dynamic thresholding with sliding windows to minimize false positives
- A deep backend is enabled by default only after it beats the baseline in the Phase 0 harness
- **Output:** Anomaly scores, affected time windows, flagged log samples

### Stage 4 — Semantic Search & Embedding

- **Goal:** Understand log semantics beyond keyword matching; correlate related events across time and components
- Embed **deduplicated templates** (with parameters kept alongside), not every raw line
- Build local vector index for fast semantic retrieval
- Enable natural-language querying across historical logs
- **Output:** Vector store + ranked similarity search results

### Stage 5 — Event Correlation

- **Goal:** Group related anomalies and log events before any LLM sees them, so the LLM explains correlations rather than computing them (cheaper, reproducible, less hallucination-prone)
- Default backend: time-window grouping with lead/lag ordering across sources and components
- Output is **event groups**, labeled "co-occurring". Causal claims ("A caused B") are disabled until a topology or rules backend exists (Phase 5)
- **Output:** Ordered event groups with evidence IDs, confidence, and the grouping rule applied

### Stage 6 — Root Cause Analysis (LLM, opt-in)

- **Goal:** Answer — What happened? When? Why? What should I check first?
- Assemble relevant context from anomalies + search results, each item carrying an evidence ID
- **Grounding rule:** every claim in the report must cite evidence IDs (log line / template). Reports with ungrounded claims are rejected
- **Injection hardening:** log content is delimited as data; the LLM has no tool or write access
- Consumes event groups from Stage 5; the LLM explains correlations, it does not compute them
- **Output:** Structured analysis report — summary, timeline, probable cause, recommendations, evidence list

### Stage 7 — Visualization

- **Goal:** Present insights clearly for human review and sharing
- Timeline overview, anomaly distribution, search interface, detailed log viewer
- Read-only API consumer — no business logic; purely presentation layer
- **Output:** Interactive dashboard + exportable reports

---

## 5. Module Responsibilities

> ⚠️ `src/` rows for the generic-logging platform are **⛔ Frozen / not enabled (Phase 5 candidate)** — currently empty files; the main line is served by the `scripts/` analysis chain (see README “Scripts”). `app/` rows belong to the F4 read-only dashboard/API scope.

| Module File                    | Primary Responsibility                                                                        | Input                      | Output                            | Depends On              |
| ------------------------------ | --------------------------------------------------------------------------------------------- | -------------------------- | --------------------------------- | ----------------------- |
| `src/ingestion.py` ⛔ FROZEN | Load files, detect formats, parse, normalize, redact, templatize — **frozen / not enabled (Phase 5 candidate)** | Raw log files              | Structured log entries            | —                      |
| `src/features.py` ⛔ FROZEN   | Window aggregation, template-ID sequences, normalization — **frozen / not enabled**          | Structured entries         | Feature matrix + time index       | ingestion               |
| `src/anomaly.py` ⛔ FROZEN   | Anomaly backends (baseline / LSTM / autoencoder), inference — **frozen / not enabled**         | Feature sequences          | Anomaly scores + flagged samples  | features                |
| `src/embedding.py` ⛔ FROZEN  | Template embedding pipeline; writes through the `VectorStore` interface — **frozen / not enabled** | Unique templates           | Embeddings + vector index         | ingestion, vector_store |
| `interfaces/vector_store.py` ⛔ FROZEN | `VectorStore` interface: add / search / delete / count (Chroma only for now) — **frozen / not enabled** | Vectors + metadata         | Search hits                       | —                      |
| `src/search.py` ⛔ FROZEN    | Semantic search, similarity ranking — **frozen / not enabled**                                | Query text or vector       | Ranked results + relevance scores | embedding               |
| `src/correlation.py` ⛔ FROZEN | Group anomalies and events into ordered event groups (window backend; topology backend later) — **frozen / not enabled** | Anomalies + search context | Event groups with evidence IDs    | anomaly, search         |
| `src/llm_analyzer.py` ⛔ FROZEN | Evidence assembly, grounded summarization, RCA generation — **frozen / not enabled**         | Event groups + evidence    | Analysis report with citations    | correlation             |
| `src/backends/` ⛔ FROZEN     | LLM / platform backends (MLX, Transformers, OpenAI-compatible) — **frozen / not enabled**     | Prompts                    | Completions                       | —                      |
| `src/utils.py`               | Config loading, startup safety guards, small helpers                                          | —                         | —                                | —                      |
| `eval/harness.py` ⛔ FROZEN   | Backend comparison: precision / recall / F1, alerts per day — **frozen / not enabled**       | Labeled windows            | Metrics report                    | features, anomaly       |
| `app/api.py`                 | RESTful API service — F4 read-only endpoint skeleton                                          | HTTP requests              | JSON responses                    | generic src modules (unused while frozen) |
| `app/dashboard.py`           | Streamlit visualization — read-only UI layer; currently consumes `win_sizing` artifacts        | API data / `data/processed/` | Charts, tables, interactive views | api (HTTP client)       |

---

## 6. Phased Development Roadmap

### 🟣 Phase 0A — FX × MC Review Workbench (Current Main Line, status 2026-12-14)

> **Main-line decision (D1, 2026-12-14):** the active line is the **FX trades × Monte Carlo signal-alignment review workbench** — local-first, read-only analysis, no order execution. The generic-logging platform (ingestion / embedding / anomaly / search / LLM; `src/` modules) is **frozen as a Phase 5 candidate**; the “Phase 0 Evaluation Foundation” and Phases 1–5 below are its deferred blueprint.

**Completed (as of 2026-12-14; reproducible from repo-root scripts):**

- **Trade parsing and closed-pl cleansing:** `data/processed/ai_training_cnn/all_trades.parquet` v2, **9,051 trades × 27 columns** (2026-10-22 → 2026-12-03); TP 5,109 / SL 2,500 / ACTIVE 1,442; closed sample 7,609 trades.
- **Dataset validation:** `scripts/validate_dataset.py` — **0 FAIL / 6 WARN**; report `data/processed/validation_report.json`.
- **Instrument mapping:** `config/instrument_map.csv` — **30 symbols in five currency buckets** (jpy 7 / eur 6 / gbp 5 / chf 4 / commodity 8); all 13 traded instruments covered; alignment MATCHED 100%.
- **MC × live-trade full alignment:** **9,051 / 9,051 MATCHED**; detail `data/processed/mc/mc_trade_full_report.csv` (9,051 rows × 41 columns); **12 summary outputs** (11 `summary_*.csv` + `summary_counterfactual.json`); recomputation check `verify_alignment_summaries.py` passes every value (tolerance 0.02); sampled audit `audit_alignment.py` **20/20 = 100%**; alignment-engine unit tests **6/6** (`tests/test_mc_alignment_core.py`).
- **Closed-pl convention (D2, confirmed 2026-12-14; see `docs/SCHEMA.md` §5):** closed `closed_pl` totals **51,865.54 SGD**; floating `floating_pl` on 1,442 ACTIVE trades **+1,912.58 SGD**, listed separately and excluded from totals and the win-rate denominator; closed win rate **67.76% = 5,156 / 7,609**; `live_101` (8,482 trades, main units=10,000) and `live_small_001` (569 trades, real-money small account, units 1 / 2 / 4 / 1,000 mixed; not a simulated account) — P&L across the two groups must not be summed.
- **Supporting outputs:** `data/processed/win_sizing/` (TP-hit-probability × position-sizing slices, counterfactual simulation) and the offline read-only dashboard `reports/win_sizing_dashboard.html`.

**In progress (F3, current phase):**

- F3-1 one-shot pipeline `scripts/run_pipeline.sh` (raw data → all artifacts reproducible); F3-2 weekly report generator `scripts/build_weekly_report.py`.
- F3-3 rule R1 currency-group correlation (L1 daily version delivered this phase); F3-4 rule R2 high-impact-event de-risking; F3-5 rule R3 drawdown breaker; F3-6 in-sample / out-of-sample split.
- All rules produce “before vs after” comparisons only; read-only, no trade execution.

**Frozen (not started this phase; deferred to Phase 5):**

- Generic-logging ingestion / embedding / anomaly / search / LLM root-cause platform; `src/ingestion.py`, `src/embedding.py`, `src/anomaly.py`, `src/search.py`, `src/llm_analyzer.py` are empty files, not enabled; revisit only after the main line exposes a concrete logging-analysis need.

### ⚪ Phase 0 — Evaluation Foundation *(generic-logging blueprint; frozen)*

- [ ] Sample datasets: LogHub (HDFS, BGL) + 2–3 real syslog samples
- [ ] Evaluation harness (`eval/harness.py`): precision / recall / F1 per anomaly backend
- [ ] False-positive budget defined (max alerts per day per source)
- [ ] Harness runs on pre-parsed LogHub data (no dependency on the Phase 1 parser)
- [ ] Fill in success criteria (Section 1)

> **Deliverable:** A repeatable way to say whether a change made detection better or worse.

### 🟢 Phase 1 — Data Foundation *(generic-logging blueprint; frozen to Phase 5)*

> ⚠️ This checklist belongs to the frozen generic-logging platform (line B). The current main line loads data through the `scripts/` chain (`analyze_trades.py`, `parse_logs_v2.py`, `build_instrument_map.py`); none of the `src/` items below are current backlog.

- [X] Project structure, directories, and configuration
- [X] FastAPI service skeleton (loopback-bound)
- [ ] ⛔ Multi-format log parser (`ingestion.py`) — **frozen (Phase 5 candidate); main-line parsing follows the `scripts/` chain**
- [ ] ⛔ Timestamp normalization (no-year / no-timezone syslog, clock skew) — frozen
- [ ] ⛔ Template extraction: Drain3 evaluated against regex baseline — frozen
- [ ] ⛔ Optional redaction step — frozen
- [ ] Startup safety guards in `utils.py` (Section 9) — helper only; not a platform dependency
- [ ] ⛔ Unit tests incl. malformed and adversarial input — frozen (active coverage: `tests/test_mc_alignment_core.py`, 6/6)
- [ ] ⛔ Parse-only CLI: file → structured entries → templates (printed) — frozen

> **Deliverable (deferred):** reliably load log files and produce clean structured output.

### 🟡 Phase 2 — Core Analytics

- [ ] Feature engineering (`features.py`)
- [ ] Baseline anomaly backend
- [ ] `VectorStore` interface (`interfaces/vector_store.py`): add / search / delete / count; Chroma is the only implementation
- [ ] Template embedding pipeline (`embedding.py`) + semantic search API (`search.py`)
- [ ] Measure storage/RAM of template embeddings vs raw-line embeddings (expected large saving; hypothesis until measured)
- [ ] Deep anomaly backend (LSTM) behind `anomaly.backend` switch
- [ ] Backend comparison in the Phase 0 harness before any default change
- [ ] End-to-end thin slice CLI: parse → template → features → baseline anomaly → text report, scored by the harness
- [ ] Performance optimization for batch processing

> **Deliverable:** Semantic search across historical logs + automated detection of anomalous time windows, with measured quality.

### 🟠 Phase 3 — Intelligent Analysis

- [ ] Evidence-ID context assembly
- [ ] Grounded report format; reject ungrounded output
- [ ] Prompt-injection hardening
- [ ] `src/correlation.py`: window-based event grouping with lead/lag ordering; emits groups, not causal claims
- [ ] Reports say "co-occurring", never "caused by", while `emit_causal_claims: false`
- [ ] LLM backends: MLX, Transformers, OpenAI-compatible local endpoint (Ollama / llama.cpp)

> **Deliverable:** From "something is wrong" → "here is what happened and why, with evidence".

### 🔵 Phase 4 — Visualization & Polish

- [ ] Dashboard: overview, search, anomaly detail views
- [ ] Interactive timeline and filters
- [ ] Report export functionality

> **Deliverable:** Complete usable interface for daily review and incident analysis.

### ⚫ Phase 5 — Incident Intelligence (deferred)

Do not start until Phases 0–2 have run on real logs and exposed concrete limits.

- [ ] Topology source (e.g. LibreNMS LLDP/CDP neighbors first): read-only, cached local snapshot
- [ ] Correlation `topology` backend: causal ordering from dependency paths and hand-written rules
- [ ] CMDB integration
- [ ] Historical incident matching
- [ ] Analyst feedback used as evaluation-harness labels only; no automatic retraining

> **Deliverable:** Correlation upgraded from statistical to causal where topology is known.

---

## 7. Platform Compatibility Strategy

DeepLogTrace uses a **tiered capability model** — one codebase, automatic adaptation:

| Environment                             | Capability Level  | MLX Acceleration                  | LLM Mode                                                         |
| --------------------------------------- | ----------------- | --------------------------------- | ---------------------------------------------------------------- |
| **macOS + Apple Silicon**         | ✅ Full           | Enabled — Metal GPU acceleration | Local full models                                                |
| **Linux ARM64 (OCI/ARM servers)** | ⚡ Lightweight    | Disabled — CPU-only mode         | Lightweight models only (size/context limits defined in Phase 3) |
| **Linux x86_64**                  | ⚙️ Standard CPU | Disabled — CPU-only mode         | Full pipeline; LLM inference CPU-bound                           |

**Implementation Pattern:** Platform- and backend-specific logic is isolated behind `src/backends/`. Core business logic remains identical across all environments. An OpenAI-compatible local endpoint gives a single client path to Ollama / llama.cpp on any platform.

---

## 8. Technology Stack

| Layer             | Technology                                            | Purpose                               | Notes                                                                      |
| ----------------- | ----------------------------------------------------- | ------------------------------------- | -------------------------------------------------------------------------- |
| Data Processing   | Polars                                                | Tabular data operations               | Single dataframe library; convert to Pandas only at library edges          |
| Parsing Engine    | Drain3 + regex pre-normalization                      | Unstructured → structured conversion | Rule-based foundation; LLM-assisted parsing optional                       |
| Embeddings        | Sentence-Transformers                                 | Text semantic encoding                | Offline, pre-staged, checksum-pinned models                                |
| Vector Database   | ChromaDB behind `VectorStore` interface             | Local vector storage                  | One implementation for now; add FAISS/Qdrant only when a real need appears |
| Correlation       | Window grouping (Polars)                              | Event grouping                        | No graph database until real data demands it                               |
| Anomaly Detection | Baseline stats (default); PyTorch LSTM / Autoencoder  | Temporal pattern learning             | Pure PyTorch — no CUDA dependency; safe model loading                     |
| LLM Inference     | MLX / Transformers / OpenAI-compatible local endpoint | Local reasoning & summarization       | Backend chosen by config                                                   |
| API Layer         | FastAPI + Pydantic                                    | REST interface & validation           | Loopback by default                                                        |
| Frontend/UI       | Streamlit                                             | Interactive visualization             | Loopback by default; decoupled from backend logic                          |
| Configuration     | Pydantic Settings + YAML                              | Environment management                | Startup guards reject unsafe combinations                                  |

---

## 9. Security Defaults

| Risk                        | Default behavior                                                                                                                                                          |
| --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Network exposure            | API and UI bind to `127.0.0.1`. Non-loopback requires `allow_non_loopback: true` **and** auth enabled, otherwise startup fails                                  |
| Unintended external traffic | `offline_models: true` (`HF_HUB_OFFLINE=1`); models pre-staged and verified by SHA-256                                                                                |
| Sensitive data in logs      | Optional redaction in ingestion; embeddings and vector store treated as sensitive. Document file permissions and disk encryption                                          |
| Prompt injection via logs   | Logs delimited as data in prompts; `tools_enabled: false`; LLM output is text only                                                                                      |
| Unsafe model files          | `safe_model_loading: true` — `weights_only` / safetensors; never load untrusted checkpoints                                                                          |
| Ungrounded LLM output       | `require_citations: true` — reports without evidence IDs are rejected                                                                                                  |
| Overstated causality        | `emit_causal_claims: false` until a topology backend exists; reports say "co-occurring"                                                                                 |
| Topology / CMDB egress      | `topology.enabled: false`. Opt-in only: read-only token, endpoint must be listed in `allowed_endpoints`, topology cached as a local snapshot. Startup fails otherwise |
| Feedback poisoning          | Analyst feedback is evaluation labels only; no automatic retraining or threshold changes derived from it                                                                  |
| Topology data sensitivity   | Treated like logs: file permissions, redaction, disk encryption                                                                                                           |

Startup guard (in `src/utils.py`):

```python
if cfg.security.bind_host != "127.0.0.1" and not (
    cfg.security.allow_non_loopback and cfg.api.auth.enabled
):
    raise SystemExit("Refusing to bind non-loopback without auth enabled")
```

---

## 10. Configuration Switches

```yaml
security:
  bind_host: 127.0.0.1          # DANGER if 0.0.0.0
  allow_non_loopback: false
  offline_models: true
  safe_model_loading: true
  redaction:
    enabled: false              # enable before ingesting logs with user data
    patterns: [ipv4, ipv6, mac, email, token]

api:
  auth:
    enabled: false              # required when allow_non_loopback: true

ingestion:
  template_miner: regex         # regex | drain3
  default_timezone: Asia/Singapore
  assume_year: null             # null = infer from file mtime

anomaly:
  backend: baseline             # baseline | lstm | autoencoder
  window_seconds: 300
  zscore_threshold: 3.0

embedding:
  unit: template                # template | line
  model_path: ./models/embedder
  sha256: null                  # required when offline_models: true

vector_store:
  backend: chroma               # interface: add / search / delete / count

correlation:
  backend: window               # window | topology (topology off until Phase 5)
  window_seconds: 120
  emit_causal_claims: false     # groups only; keep false until topology exists

topology:
  enabled: false
  source: librenms
  allowed_endpoints: []         # must list the endpoint explicitly; read-only token
  snapshot_path: ./data/topology.json

feedback:
  use_for_retraining: false     # feedback = evaluation labels only

llm:
  enabled: false
  backend: auto                 # auto | mlx | transformers | openai_compat
  endpoint: http://127.0.0.1:11434/v1
  require_citations: true
  tools_enabled: false
  max_evidence_items: 50
```

---

## Changelog

- **0.3.0** (2026-12-14, F0-1) — Added Phase 0A (FX trades × Monte Carlo signal-alignment review workbench, current main line): completed artifacts (9,051-trade closed-pl dataset, 30-symbol five-bucket map, full alignment 9,051/9,051 MATCHED, 12 summary outputs, recomputation check, 20/20 audit, 6/6 tests), in-progress F3 rule backtest / pipeline / weekly report scope, and frozen generic-logging platform scope; annotated `src/` ingestion/features/anomaly/embedding/search/correlation/llm/backends/harness rows as frozen / not enabled; Phase 1 log-parsing items marked Phase 5 candidates; D2 closed-pl convention summarized (51,865.54 SGD closed; +1,912.58 SGD ACTIVE floating excluded; 67.76% = 5,156/7,609; live_101 vs live_small_001 P&L not additive).
- **0.2.1** — Added `src/correlation.py` and a dedicated Event Correlation stage (groups only, no causal claims until Phase 5); minimal `VectorStore` interface; deferred Phase 5 (topology, CMDB, incident matching, feedback as eval labels); security rows and config switches for topology egress, feedback poisoning and causality claims; explicit non-goals (graph DBs, Kafka, distributed processing, knowledge graphs); fixed Phase 0 ordering (harness no longer depends on the Phase 1 parser; the end-to-end thin slice moved to the end of Phase 2); template-embedding savings marked as a hypothesis to measure.
- **0.2.0** — Added Phase 0 (evaluation), `features.py`, `backends/`, `eval/harness.py`; baseline-first anomaly strategy; Drain3 evaluation; template-level embeddings; grounded and injection-hardened LLM stage; Security Defaults and Configuration Switches sections; non-goals and success criteria; Polars-only; OpenAI-compatible LLM backend; simplified architecture diagram.
- **0.1.0** — Initial draft.

---

**Document Maintenance:** This roadmap serves as the architectural reference. Please update this document before making significant changes to module interfaces, technology choices, or security defaults.
