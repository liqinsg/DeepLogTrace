
# 📄 DeepLogTrace 技术路线 & 系统设计 — Tech Roadmap

> **DeepLogTrace — FX × MC 复盘工作台（主线）｜ 通用日志根因平台（冻结远期候选）**
>
> Version: 0.1.1 | Date: 2026-12-14 | Status: F0-1 主线对齐修订
>
> 修订说明（2026-12-14，F0-1）：§6 顶部新增 **Phase 0 — FX × MC 复盘工作台（当前主线）** 现状节；通用日志 ingestion / embedding / anomaly / search / LLM 平台冻结为 Phase 5 候选；下文 Phase 1–5 框架保留为远期蓝图，冻结项已逐条标注。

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

> 🟣 **2026-12-14 当前主线（D1 已确认）**：本仓库当前主线为 **FX × MC 复盘工作台（外汇实盘交易 × Monte Carlo 信号对齐分析，本地优先、只读）**；下文描述的通用日志根因平台为 **冻结远期候选（Phase 5）**，其架构与阶段框架保留备查，不作为本期开发依据。

### 🇨🇳 中文

**DeepLogTrace** 远期定位为一个**本地优先、AI驱动的日志智能分析与根因追溯平台**（冻结至 Phase 5）。当前执行主线为 FX × MC 交易信号对齐复盘：从实盘交易台账与 MC 日频信号出发，完成解析 → 归一化映射 → 全量对齐 → 汇总复算 → 抽样审计 → 规则对比分析，全部产物本地落盘、可复算。通用日志链路（解析→向量化→异常检测→语义检索→根因定位）待远期重启时再启用。核心原则：**数据不出本地、隐私优先、口径先行、只读可复算**。

### 🇬🇧 English

**DeepLogTrace**'s long-term vision (frozen to Phase 5) is a **local-first, AI-powered platform for intelligent log analysis and root cause tracing**. The **active main line (D1, 2026-12-14)** is the **FX trades × Monte Carlo signal-alignment review workbench** (local-first, read-only); the generic-logging pipeline below remains the deferred blueprint. Core principles: **data stays local, privacy-first, conventions first, reproducible read-only analysis**.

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

> ⚠️ 下表 `src/` 下通用日志模块（ingestion / embedding / anomaly / search / llm_analyzer）为 **⛔ 冻结 / 未启用（Phase 5 候选）**，当前为空文件；主线职责由 `scripts/` 分析脚本承担（见 README“脚本说明”）。`app/` 两行属 F4 只读看板/API 建设范围。

| 模块文件 Module         | 主要职责 Responsibility                                                      | 输入 Input                                      | 输出 Output                            | 依赖 Depends On |
| ----------------------- | ---------------------------------------------------------------------------- | ----------------------------------------------- | -------------------------------------- | --------------- |
| `src/ingestion.py` ⛔冻结 | 日志读取、格式识别、解析结构化 Load, detect format, parse & structure（**冻结/未启用，Phase 5 候选**） | 原始日志文件 Raw log files                       | 结构化日志列表 Structured log entries   | —              |
| `src/embedding.py` ⛔冻结 | 文本向量化、向量库管理 Text embedding, vector store management（**冻结/未启用**） | 结构化日志消息 Structured log messages           | 向量 + 索引 Embeddings + index          | ingestion       |
| `src/anomaly.py` ⛔冻结   | 异常检测模型训练/推理 Anomaly detection model & inference（**冻结/未启用**） | 特征序列 Feature sequences                       | 异常分数 + 标记 Anomaly scores + flags  | ingestion       |
| `src/search.py` ⛔冻结    | 语义检索、相似度匹配 Semantic search, similarity lookup（**冻结/未启用**） | 查询文本/向量 Query text or vector               | 匹配结果 + 分数 Ranked results + scores | embedding       |
| `src/llm_analyzer.py` ⛔冻结 | 根因摘要、上下文生成、修复建议 Root cause summary, context generation, advice（**冻结/未启用**） | 异常记录 + 检索上下文 Anomalies + search results | 分析报告 Analysis report                | anomaly, search |
| `src/utils.py`        | 设备检测、通用工具、平台适配 Device detection, helpers, platform utils        | —                                              | —                                     | —              |
| `app/api.py`          | RESTful API 服务层 F4 只读端点骨架 RESTful API service layer                  | HTTP 请求 HTTP requests                          | JSON 响应 JSON responses                | all src modules（冻结期不依赖） |
| `app/dashboard.py`    | Streamlit 可视化界面 F4 只读看板（当前消费 win_sizing 产物） Streamlit UI     | API 数据 / `data/processed/` Data                 | 图表/看板 Charts & dashboard            | api (via HTTP)  |

---

## 六、分阶段开发路线 / Phased Development Roadmap

### 🟣 Phase 0 — FX × MC 复盘工作台（当前主线，2026-12-14 状态）

> **主线定位（决策点 D1，2026-12-14 确认）**：本仓库当前主线为 **外汇实盘交易（FX trades）× Monte Carlo 信号对齐复盘工作台**，本地优先、只读分析，不接下单执行。通用日志根因平台（ingestion / embedding / anomaly / search / LLM，`src/` 模块）**冻结为 Phase 5 远期候选**；本节之后的 Phase 1–5 框架保留为该远期蓝图，冻结条目已标注。

**已完成项（截至 2026-12-14，产物均可由仓库根脚本复现）：**

- **交易解析与闭合口径清洗**：`data/processed/ai_training_cnn/all_trades.parquet` v2，**9,051 笔 × 27 列**（2026-10-22 → 2026-12-03）；TP 5,109 / SL 2,500 / ACTIVE 1,442；闭合样本 7,609 笔。
- **数据集校验**：`scripts/validate_dataset.py`，当前 **0 FAIL / 6 WARN**，报告 `data/processed/validation_report.json`。
- **品种映射**：`config/instrument_map.csv` **30 个品种、五个币种组**（jpy 7 / eur 6 / gbp 5 / chf 4 / commodity 8）；交易侧 13 品种全部覆盖，对齐匹配率 MATCHED 100%。
- **MC × 实盘全量对齐**：**9,051 笔全部 MATCHED**；明细 `data/processed/mc/mc_trade_full_report.csv`（9,051 行 × 41 列）；**12 张汇总产物**（11 张 `summary_*.csv` + `summary_counterfactual.json`）；复算校验 `verify_alignment_summaries.py` 逐值通过（容差 0.02）；抽样审计 `audit_alignment.py` **20/20 = 100%**；对齐引擎单测 **6/6 通过**（`tests/test_mc_alignment_core.py`）。
- **口径结论（D2，2026-12-14 正式确认，定义见 `docs/SCHEMA.md` §5）**：闭合主口径 `closed_pl` 合计 **51,865.54 SGD**；1,442 笔 ACTIVE 浮动 `floating_pl` **+1,912.58 SGD** 单列，不计入合计与胜率分母；闭合胜率 **67.76% = 5,156 / 7,609**；`live_101`（8,482 笔，主力 units=10,000）与 `live_small_001`（569 笔，真金白银小额实盘，非模拟仓）两组 P&L **禁止跨组相加**。
- **辅助分析产物**：`data/processed/win_sizing/`（赢面 × 仓位分层切面与反事实模拟）、离线只读看板 `reports/win_sizing_dashboard.html`。

**进行中项（F3，本期主线任务）：**

- F3-1 一键管线 `scripts/run_pipeline.sh`（原始数据 → 全部产物可复现）；F3-2 周报生成器 `scripts/build_weekly_report.py`。
- F3-3 规则 R1 货币组相关性（L1 日频版本期交付）；F3-4 规则 R2 高影响事件期降级评估；F3-5 规则 R3 回撤熔断评估；F3-6 样本内外切分验证。
- 全部规则产出“启用前 vs 启用后”对比，只读分析，不接交易执行。

**冻结项（本期不启动，延后至 Phase 5）：**

- 通用日志 ingestion / embedding / anomaly / search / LLM 根因平台延后至 **Phase 5**；`src/ingestion.py`、`src/embedding.py`、`src/anomaly.py`、`src/search.py`、`src/llm_analyzer.py` 为空文件、未启用；重启前提为主线验证出真实日志分析需求。

### 🟢 Phase 1 — 数据接入层 / Data Foundation

> ⚠️ **本阶段 checklist 属通用日志平台（B 线）蓝图，整体冻结为 Phase 5 候选；当前主线的数据接入以 `scripts/` 解析脚本为准（`analyze_trades.py`、`parse_logs_v2.py` 等），不依赖下列 `src/` 待办。**

- [X] 项目骨架与目录结构 / Project scaffold & structure
- [X] API 框架搭建 / API service skeleton
- [ ] ⛔ `ingestion.py` — 多格式日志解析 / Multi-format log parser — **冻结（Phase 5 候选）；当前主线以 `scripts/` 解析脚本为准**
- [ ] ⛔ 时间戳识别与标准化 / Timestamp detection & normalization — 冻结（Phase 5 候选）
- [ ] ⛔ 日志模板提取 / Log message template extraction — 冻结（Phase 5 候选）
- [ ] ⛔ 单元测试：日志读取 / Unit tests: log loading — 冻结（Phase 5 候选；当前有效测试为 `tests/test_mc_alignment_core.py` 6/6）

> **目标（远期）：能把日志文件读进来，输出干净的结构化数据。**
> **Goal (deferred): reliably load log files and produce clean structured output.**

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
