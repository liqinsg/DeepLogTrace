# 📄 DeepLogTrace Technical Roadmap & System Design

> **DeepLogTrace — Intelligent Log Analysis & Root Cause Tracing**
>
> Version: 0.2.2 | Date: 2026-11-27 | Status: Revised Draft (supersedes 0.2.0), Revised by Dola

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

**DeepLogTrace** is a **local-first, AI-powered platform for intelligent log analysis and root cause tracing**. Unlike simple keyword search tools, it automates the complete analytical lifecycle — from raw log ingestion to structured parsing, semantic understanding, anomaly detection, event correlation, and root cause identification — while keeping all data on your local device.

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

| Module File                    | Primary Responsibility                                                                        | Input                      | Output                            | Depends On              |
| ------------------------------ | --------------------------------------------------------------------------------------------- | -------------------------- | --------------------------------- | ----------------------- |
| `src/ingestion.py`           | Load files, detect formats, parse, normalize, redact, templatize                              | Raw log files              | Structured log entries            | —                      |
| `src/features.py`            | Window aggregation, template-ID sequences, normalization                                      | Structured entries         | Feature matrix + time index       | ingestion               |
| `src/anomaly.py`             | Anomaly backends (baseline / LSTM / autoencoder), inference                                   | Feature sequences          | Anomaly scores + flagged samples  | features                |
| `src/embedding.py`           | Template embedding pipeline; writes through the `VectorStore` interface                     | Unique templates           | Embeddings + vector index         | ingestion, vector_store |
| `interfaces/vector_store.py` | `VectorStore` interface: add / search / delete / count (Chroma only for now)                | Vectors + metadata         | Search hits                       | —                      |
| `src/search.py`              | Semantic search, similarity ranking                                                           | Query text or vector       | Ranked results + relevance scores | embedding               |
| `src/correlation.py`         | Group anomalies and events into ordered event groups (window backend; topology backend later) | Anomalies + search context | Event groups with evidence IDs    | anomaly, search         |
| `src/llm_analyzer.py`        | Evidence assembly, grounded summarization, RCA generation                                     | Event groups + evidence    | Analysis report with citations    | correlation             |
| `src/backends/`              | LLM / platform backends (MLX, Transformers, OpenAI-compatible)                                | Prompts                    | Completions                       | —                      |
| `src/utils.py`               | Config loading, startup safety guards, small helpers                                          | —                         | —                                | —                      |
| `eval/harness.py`            | Backend comparison: precision / recall / F1, alerts per day                                   | Labeled windows            | Metrics report                    | features, anomaly       |
| `app/api.py`                 | RESTful API service — unified interface to all modules                                       | HTTP requests              | JSON responses                    | all src modules         |
| `app/dashboard.py`           | Streamlit visualization — read-only UI layer                                                 | API data                   | Charts, tables, interactive views | api (HTTP client)       |

---

## 6. Phased Development Roadmap

### ⚪ Phase 0 — Evaluation Foundation

- [ ] Sample datasets: LogHub (HDFS, BGL) + 2–3 real syslog samples
- [ ] Evaluation harness (`eval/harness.py`): precision / recall / F1 per anomaly backend
- [ ] False-positive budget defined (max alerts per day per source)
- [ ] Harness runs on pre-parsed LogHub data (no dependency on the Phase 1 parser)
- [ ] Fill in success criteria (Section 1)

> **Deliverable:** A repeatable way to say whether a change made detection better or worse.

### 🟢 Phase 1 — Data Foundation

- [X] Project structure, directories, and configuration
- [X] FastAPI service skeleton (loopback-bound)
- [ ] Multi-format log parser (`ingestion.py`)
- [ ] Timestamp normalization (no-year / no-timezone syslog, clock skew)
- [ ] Template extraction: Drain3 evaluated against regex baseline
- [ ] Optional redaction step
- [ ] Startup safety guards in `utils.py` (Section 9)
- [ ] Unit tests incl. malformed and adversarial input
- [ ] Parse-only CLI: file → structured entries → templates (printed), for inspecting real logs early

> **Deliverable:** Reliably load log files and produce clean structured output.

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

- **0.2.1** — Added `src/correlation.py` and a dedicated Event Correlation stage (groups only, no causal claims until Phase 5); minimal `VectorStore` interface; deferred Phase 5 (topology, CMDB, incident matching, feedback as eval labels); security rows and config switches for topology egress, feedback poisoning and causality claims; explicit non-goals (graph DBs, Kafka, distributed processing, knowledge graphs); fixed Phase 0 ordering (harness no longer depends on the Phase 1 parser; the end-to-end thin slice moved to the end of Phase 2); template-embedding savings marked as a hypothesis to measure.
- **0.2.0** — Added Phase 0 (evaluation), `features.py`, `backends/`, `eval/harness.py`; baseline-first anomaly strategy; Drain3 evaluation; template-level embeddings; grounded and injection-hardened LLM stage; Security Defaults and Configuration Switches sections; non-goals and success criteria; Polars-only; OpenAI-compatible LLM backend; simplified architecture diagram.
- **0.1.0** — Initial draft.

---

**Document Maintenance:** This roadmap serves as the architectural reference. Please update this document before making significant changes to module interfaces, technology choices, or security defaults.
