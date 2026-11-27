
# 📄 DeepLogTrace 技术路线 & 系统设计 — Tech Roadmap

> **DeepLogTrace — Intelligent Log Analysis & Root Cause Tracing**
>
> Version: 0.1.0 | Date: 2026-11-27 | Status: Initial Draft

---

## 目录 / Table of Contents

- [一、项目定位 / Project Overview](#一项目定位--project-overview)
- [二、核心设计理念 / Core Design Principles](#二核心设计理念--core-design-principles)
- [三、技术架构总览 / System Architecture](#三技术架构总览--system-architecture)
- [四、数据处理流水线 / Data Pipeline](#四数据处理流水线--data-pipeline)
- [五、模块职责说明 / Module Responsibilities](#五模块职责说明--module-responsibilities)
- [六、分阶段开发路线 / Phased Development Roadmap](#六分阶段开发路线--phased-development-roadmap)
- [七、平台兼容性策略 / Platform Strategy](#七平台兼容性策略--platform-strategy)
- [八、关键技术选型 / Tech Stack](#八关键技术选型--tech-stack)

---

## 一、项目定位 / Project Overview

### 🇨🇳 中文

**DeepLogTrace** 是一个**本地优先、AI驱动的日志智能分析与根因追溯平台**。目标不是简单的日志检索，而是从海量异构日志中自动完成解析→结构化→向量化→异常检测→语义关联→根因定位的全链路智能化分析，最终以可视化方式呈现结果。核心原则：**数据不出本地、隐私优先、模型可替换、架构可扩展**。

### 🇬🇧 English

**DeepLogTrace** is a **local-first, AI-powered platform for intelligent log analysis and root cause tracing**. Rather than simple keyword search, it automates the full pipeline — parsing → structuring → embedding → anomaly detection → semantic correlation → root cause identification — all while keeping your data on-device. Core principles: **data stays local, privacy-first, swappable models, and extensible architecture**.

---

## 二、核心设计理念 / Core Design Principles

| 🇨🇳 中文                                                                  | 🇬🇧 English                                                                                                      |
| -------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------- |
| **分析优先，可视化后置** — 先把数据价值挖透，看板只是结果输出       | **Analysis First, Visualization Later** — insights first, dashboard second                                 |
| **模块化松耦合** — 每个环节可独立测试、替换、升级                   | **Modular & Loosely Coupled** — each component independently testable, swappable, upgradable               |
| **本地优先，隐私保护** — 原始日志不离设备，向量与模型本地运行       | **Local-First & Privacy-Preserving** — logs never leave your device; embeddings & models run locally       |
| **平台兼容，性能分层** — Apple Silicon 充分加速，Linux/ARM 轻量可用 | **Cross-Platform, Tiered Performance** — full acceleration on Apple Silicon; lightweight mode on Linux/ARM |
| **模型中立，灵活切换** — 不绑定特定模型，支持从轻量检测到深度推理   | **Model-Agnostic** — pluggable models; choose from lightweight detection to deep reasoning                 |

---

## 三、技术架构总览 / System Architecture

```

┌──────────────────────────────────────────────────────────────────────────────┐
│                          DeepLogTrace 系统架构                                 │
│                   DeepLogTrace System Architecture                            │
├──────────────────────────────────────────────────────────────────────────────┤
│                                                                                │
│  ┌─────────────┐     ┌──────────────────────────┐     ┌──────────────────┐   │
│  │   数据源     │     │      接入与解析层        │     │   结构化数据层   │   │
│  │ Data Sources│────▶│   Ingestion & Parsing    │────▶│ Structured Data  │   │
│  │ - App logs  │     │ - Format detection       │     │ - Templates     │   │
│  │ - Syslog    │     │ - Regex / Parser rules   │     │ - Metadata index │   │
│  │ - JSON logs │     │ - Template extraction     │     │ - Time series    │   │
│  │ - Custom    │     │ - Timestamp normaliz.    │     │                  │   │
│  └─────────────┘     └──────────────────────────┘     └────────┬──────────┘   │
│                                                                 │             │
│  ┌─────────────┐     ┌──────────────────────────┐     ┌───────▼─────────┐   │
│  │  可视化输出 │     │      LLM 分析层          │     │  向量与检索层   │   │
│  │ Visual-     │◀────│   LLM Analysis Layer    │◀────│ Semantic Search │   │
│  │ ization     │     │ - Root cause summary     │     │ - Embeddings    │   │
│  │ - Dashboard │     │ - Correlation expl.      │     │ - Vector index   │   │
│  │ - Reports   │     │ - Fix suggestions        │     │ - Similarity    │   │
│  └─────────────┘     └──────────────────────────┘     └───────┬─────────┘   │
│                                                                 │             │
│                       ┌──────────────────────────┐     ┌───────▼─────────┐   │
│                       │    异常检测层             │     │  特征工程层     │   │
│                       │  Anomaly Detection       │◀────│ Feature Eng.    │   │
│                       │ - Autoencoder / LSTM     │     │ - Sequences     │   │
│                       │ - Threshold learning     │     │ - Encoding      │   │
│                       │ - Pattern deviation      │     │ - Normalization │   │
│                       └──────────────────────────┘     └──────────────────┘   │
│                                                                                │
└──────────────────────────────────────────────────────────────────────────────┘

```

### 🇨🇳 中文说明

数据流是单向递进的：原始日志 → 解析结构化 → 特征工程 → 异常检测 → 语义检索 → LLM根因分析 → 可视化输出。**前一阶段的输出是后一阶段的输入，每层可独立验证效果**。

### 🇬🇧 English

Data flows forward: Raw Logs → Parsing → Structuring → Feature Engineering → Anomaly Detection → Semantic Search → LLM Root Cause Analysis → Visualization. **Each stage produces verifiable output independently before passing to the next.**

---

## 四、数据处理流水线 / Data Pipeline

### 阶段1：日志接入与解析 / Log Ingestion & Parsing

| 🇨🇳 中文                                        | 🇬🇧 English                                                          |
| ------------------------------------------------ | --------------------------------------------------------------------- |
| **目标**：将非结构化原始日志转为结构化数据 | **Goal:** Convert unstructured raw logs into structured records |
| 识别时间戳、日志级别、模块名、消息体             | Detect timestamp, log level, source/component, message body           |
| 自动提取日志模板，减少维度爆炸                   | Auto-extract log message templates to reduce cardinality              |
| 输出：标准化 DataFrame / 结构化列表              | Output: Normalized DataFrame / list of structured entries             |

### 阶段2：特征工程 / Feature Engineering

| 🇨🇳 中文                            | 🇬🇧 English                                                      |
| ------------------------------------ | ----------------------------------------------------------------- |
| **目标**：为模型准备数值化输入 | **Goal:** Prepare numerical representations for modeling    |
| 时间窗口聚合、序列编码、类别向量化   | Time-window aggregation, sequence encoding, categorical embedding |
| 清洗缺失值、归一化、构建时序上下文   | Handle missing values, normalization, build temporal context      |
| 输出：特征矩阵 + 时间序列索引        | Output: Feature matrix + time-series index                        |

### 阶段3：异常检测 / Anomaly Detection

| 🇨🇳 中文                                  | 🇬🇧 English                                                          |
| ------------------------------------------ | --------------------------------------------------------------------- |
| **目标**：标记偏离正常模式的事件序列 | **Goal:** Flag sequences deviating from learned normal patterns |
| 无监督/半监督：Autoencoder、LSTM 重构误差  | Unsupervised/Semi-supervised: Autoencoder, LSTM reconstruction error  |
| 动态阈值 + 滑动窗口，降低误报              | Dynamic thresholding + sliding windows to reduce false positives      |
| 输出：异常分数、异常时段、异常日志样本     | Output: Anomaly scores, affected time windows, flagged log samples    |

### 阶段4：语义检索 / Semantic Search & Embedding

| 🇨🇳 中文                                    | 🇬🇧 English                                                          |
| -------------------------------------------- | --------------------------------------------------------------------- |
| **目标**：理解日志语义，关联相似上下文 | **Goal:** Understand log semantics and correlate related events |
| 将日志消息转为稠密向量表示                   | Convert log messages into dense vector embeddings                     |
| 支持自然语言查询，跨日志关联检索             | Enable natural-language queries and cross-log semantic correlation    |
| 输出：向量库 + 相似度检索结果                | Output: Vector store + ranked search results                          |

### 阶段5：根因分析 / Root Cause Analysis (LLM)

| 🇨🇳 中文                                            | 🇬🇧 English                                                        |
| ---------------------------------------------------- | ------------------------------------------------------------------- |
| **目标**：解释"发生了什么、为什么、可能怎么修" | **Goal:** Explain what happened, why, and suggest remediation |
| 上下文组装 + 本地/轻量 LLM 推理                      | Assemble relevant context + run local/lightweight LLM inference     |
| 输出：摘要、时间线、原因推测、修复建议               | Output: Summary, timeline, probable cause, suggested fixes          |

### 阶段6：可视化呈现 / Visualization

| 🇨🇳 中文                                      | 🇬🇧 English                                                     |
| ---------------------------------------------- | ---------------------------------------------------------------- |
| **目标**：直观呈现分析结论，辅助人工决策 | **Goal:** Present findings clearly to support human review |
| 时间线概览、异常分布图、检索界面               | Timeline overview, anomaly distribution, search interface        |
| 纯前端消费 API，不参与业务逻辑                 | Read-only consumer of API data — no business logic here         |

---

## 五、模块职责说明 / Module Responsibilities

| 模块文件 Module         | 主要职责 Responsibility                                                      | 输入 Input                                      | 输出 Output                            | 依赖 Depends On |
| ----------------------- | ---------------------------------------------------------------------------- | ----------------------------------------------- | -------------------------------------- | --------------- |
| `src/ingestion.py`    | 日志读取、格式识别、解析结构化Load, detect format, parse & structure         | 原始日志文件Raw log files                       | 结构化日志列表Structured log entries   | —              |
| `src/embedding.py`    | 文本向量化、向量库管理Text embedding, vector store management                | 结构化日志消息Structured log messages           | 向量 + 索引Embeddings + index          | ingestion       |
| `src/anomaly.py`      | 异常检测模型训练/推理Anomaly detection model & inference                     | 特征序列Feature sequences                       | 异常分数 + 标记Anomaly scores + flags  | ingestion       |
| `src/search.py`       | 语义检索、相似度匹配Semantic search, similarity lookup                       | 查询文本/向量Query text or vector               | 匹配结果 + 分数Ranked results + scores | embedding       |
| `src/llm_analyzer.py` | 根因摘要、上下文生成、修复建议Root cause summary, context generation, advice | 异常记录 + 检索上下文Anomalies + search results | 分析报告Analysis report                | anomaly, search |
| `src/utils.py`        | 设备检测、通用工具、平台适配Device detection, helpers, platform utils        | —                                              | —                                     | —              |
| `app/api.py`          | RESTful API 服务层RESTful API service layer                                  | HTTP 请求HTTP requests                          | JSON 响应JSON responses                | all src modules |
| `app/dashboard.py`    | Streamlit 可视化界面Streamlit UI                                             | API 数据Data from API                           | 图表/看板Charts & dashboard            | api (via HTTP)  |

---

## 六、分阶段开发路线 / Phased Development Roadmap

### 🟢 Phase 1 — 数据接入层 / Data Foundation

- [X] 项目骨架与目录结构 / Project scaffold & structure
- [X] API 框架搭建 / API service skeleton
- [ ] `ingestion.py` — 多格式日志解析 / Multi-format log parser
- [ ] 时间戳识别与标准化 / Timestamp detection & normalization
- [ ] 日志模板提取 / Log message template extraction
- [ ] 单元测试：日志读取 / Unit tests: log loading

> **目标：能把日志文件读进来，输出干净的结构化数据。**
> **Goal: reliably load log files and produce clean structured output.**

### 🟡 Phase 2 — 基础分析能力 / Core Analytics

- [ ] `embedding.py` — 文本向量化 / Text embedding pipeline
- [ ] `search.py` — 语义检索接口 / Semantic search API
- [ ] `anomaly.py` — 基础异常检测模型 / Basic anomaly detection models
- [ ] 批量处理性能优化 / Batch processing optimization

> **目标：能向量化检索 + 标记异常时段。**
> **Goal: semantic search capability + identify anomalous time windows.**

### 🟠 Phase 3 — 深度推理 / Intelligent Analysis

- [ ] `llm_analyzer.py` — 上下文组装与摘要生成 / Context assembly & summarization
- [ ] 根因提示工程 / Root cause prompt engineering
- [ ] 时间线重建与关联分析 / Timeline reconstruction & correlation

> **目标：从"发现异常"升级为"解释异常"。**
> **Goal: evolve from "detecting" to "explaining" anomalies.**

### 🔵 Phase 4 — 可视化与体验 / Visualization & Polish

- [ ] Streamlit 看板：概览、检索、异常明细 / Dashboard: overview, search, anomaly details
- [ ] 交互式时间线与筛选 / Interactive timeline & filters
- [ ] 报告导出 / Report export

> **目标：分析结论直观可查，降低使用门槛。**
> **Goal: make insights accessible and easy to review.**

---

## 七、平台兼容性策略 / Platform Strategy

### 🇨🇳 中文

本项目采用**分层兼容策略**，同一套代码在不同环境自动适配：

- **Apple Silicon (MacBook Pro)** — 完整能力：MLX 加速、本地 LLM、Metal GPU 向量化
- **Linux ARM64 (OCI / 树莓派)** — 轻量模式：自动跳过 MLX，使用 PyTorch CPU 版本，纯CPU推理轻量模型
- **Linux x86_64** — 标准CPU模式：完整分析流水线，仅本地大模型推理速度受限

关键设计：**所有平台差异集中在 `src/utils.py` 的设备检测，业务逻辑完全复用同一套代码。**

### 🇬🇧 English

This project uses a **tiered compatibility strategy** — the same codebase adapts automatically:

- **Apple Silicon (MacBook Pro)** — Full capability: MLX acceleration, local LLM via Metal GPU
- **Linux ARM64 (OCI / Raspberry Pi)** — Lightweight mode: MLX disabled; uses PyTorch CPU; smaller models only
- **Linux x86_64** — Standard CPU mode: full analysis pipeline; only large LLM inference is slower

**Key design:** All platform differences are isolated in `src/utils.py` — the core business logic remains identical across all platforms.

---

## 八、关键技术选型 / Tech Stack

| 层级 Layer | 技术选择 Tech                                  | 用途 Purpose   | 说明 Notes                       |
| ---------- | ---------------------------------------------- | -------------- | -------------------------------- |
| 数据处理   | Polars / Pandas                                | 结构化数据处理 | Polars 更高效，Pandas 兼容好     |
| 解析引擎   | 正则 + 模板提取                                | 日志结构化     | 规则优先，后续可扩展LLM辅助解析  |
| 向量化     | Sentence-Transformers                          | 文本语义嵌入   | 轻量高效，CPU/GPU 通用           |
| 向量检索   | ChromaDB                                       | 本地向量存储   | 零依赖部署，适合单机场景         |
| 异常检测   | PyTorch (Autoencoder/LSTM)                     | 时序模式识别   | 纯PyTorch实现，跨平台兼容        |
| LLM推理    | MLX (macOS) / HuggingFace Transformers (Linux) | 本地根因分析   | 平台自动切换，模型统一接口       |
| API层      | FastAPI + Pydantic                             | 服务接口       | 自动文档、类型安全、异步支持     |
| 可视化     | Streamlit                                      | 交互看板       | 快速迭代，纯消费层不耦合业务逻辑 |
| 配置管理   | Pydantic Settings / YAML                       | 环境与参数管理 | 开发/生产/本地环境无缝切换       |

---
