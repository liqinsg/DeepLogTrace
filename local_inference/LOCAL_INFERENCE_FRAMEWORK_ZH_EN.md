# Mac 本地推理平台设计 / Mac Local Inference Platform Design

版本 / Version: 0.1 · 日期 / Date: 2026-12-15 · 状态 / Status: 架构提案 / Architecture proposal

## 1. 目标与边界 / Goals and boundaries

### 中文

建立一个独立于 Forex 交易机器人和 DeepLogTrace 的本机推理平台。它负责模型运行、统一 API、请求策略、检索、记录与健康检查；业务项目通过 API 接入，不把模型加载代码复制到各项目中。

第一阶段定位为**离线分析助手**：日志摘要、事件分类、证据检索、故障线索、交易信号解释和复盘草稿。Forex 原有特征工程、XGBoost 推断、交易过滤、仓位计算、风控和 OANDA 下单仍由原系统确定性执行。LLM 不能自行下单或修改配置。

### English

Build a standalone on-device inference platform, separate from the Forex bot and DeepLogTrace. It owns model runtime, a stable API, request policy, retrieval, audit records, and health checks. Client projects call the API instead of embedding model-loading code.

Phase one is an **offline analysis assistant** for log summaries, event classification, evidence retrieval, incident leads, trade-signal explanations, and review drafts. Existing deterministic Forex features, XGBoost inference, filters, sizing, risk controls, and OANDA execution remain authoritative. The LLM cannot place trades or change configuration.

## 2. 机器与设计假设 / Hardware and assumptions

| 项目 / Item | 设计 / Design |
|---|---|
| 机器 / Machine | MacBook Pro, Apple M6, 32 GB unified memory |
| 运行位置 / Runtime location | 本机 macOS；模型推理和检索可断网运行 / Local macOS; inference and retrieval work offline |
| 首选推理接入 / Initial runtime interface | Ollama 本地服务，先固定一个支持良好的量化指令模型 / Ollama local service, start with one well-supported quantized instruct model |
| 可选原生后端 / Optional native backend | MLX-LM，经适配器接入；只在确有模型兼容性或性能收益时启用 / MLX-LM behind an adapter; enable only for a demonstrated compatibility or performance benefit |
| 内存规则 / Memory rule | 32 GB 是 CPU/GPU/OS/应用共享内存；默认只常驻一个中小模型，给 macOS 和业务服务留余量 / 32 GB is shared by CPU, GPU, OS, and apps; keep one small-to-medium model resident and reserve headroom |

模型大小以**本机基准测试**决定，不以参数量或宣传推断质量。先以约 7B–14B 量化模型作为候选范围；上下文长度、KV cache、并发数和模型格式都会增加内存占用。模型权重可以免费获取，但许可并不都相同，纳入前检查许可证、来源、量化方式和 SHA256。

Choose model size by **local benchmarking**, not parameter count or marketing claims. Start with quantized models in roughly the 7B–14B candidate range. Context length, KV cache, concurrency, and model format also consume memory. Downloadable weights are not universally license-free; record license, source, quantization, and SHA256 before approval.

## 3. 总体架构 / System architecture

```text
Forex client ─────┐                         ┌─ Ollama runtime (default)
DeepLogTrace ─────┼─> Local Inference API ──┤
CLI / notebook ───┘      │                  └─ MLX-LM runtime (optional)
                         ├─ policy + schema validation
                         ├─ retrieval (SQLite + local vector index)
                         ├─ model registry / prompt templates
                         ├─ audit and metrics (SQLite + rotating JSONL)
                         └─ local data directory
```

### 中文组件说明

1. **客户端**：Forex、DeepLogTrace、命令行或 notebook。客户端发送有界、脱敏的 JSON 请求。
2. **Local Inference API**：唯一业务入口；认证限定为 loopback，校验 schema、大小、超时和允许的任务类型。
3. **任务路由与策略**：选择模型、提示词、温度、上下文上限和超时；拒绝未授权任务。默认单请求并发，队列有上限。
4. **Runtime Adapter**：屏蔽 Ollama 与 MLX-LM 差异。业务代码只依赖本平台 API，不直接依赖后端 API。
5. **检索层**：SQLite 保存文档元数据、分块和分析记录；向量索引可用本地 SQLite 扩展或轻量本地索引。BM25/关键词检索作为必备回退，不要求在线服务。
6. **审计与观测**：记录请求 ID、任务、模型版本、提示词版本、检索证据 ID、耗时、token 估算、输出校验结果；默认不保存完整原始敏感文本。
7. **本地模型目录**：权重、量化文件、manifest 和许可证信息；可设置在外置 SSD，但服务元数据需可恢复备份。

### Component notes

1. **Clients**: Forex, DeepLogTrace, CLI, or notebooks. Send bounded, sanitized JSON requests.
2. **Local Inference API**: single business-facing entry point; bind to loopback, validate schemas, payload size, timeout, and allowed task types.
3. **Policy and routing**: choose model, prompt, temperature, context limit, and timeout; reject unauthorized tasks. Start with one in-flight request and a bounded queue.
4. **Runtime adapter**: hide Ollama/MLX-LM differences. Client code depends only on this platform API.
5. **Retrieval**: SQLite for document metadata, chunks, and analysis records; a local vector index may be added. Keep BM25/keyword retrieval as an offline fallback.
6. **Audit and telemetry**: record request ID, task, model and prompt versions, evidence IDs, latency, estimated tokens, and output validation. Do not persist full sensitive prompts by default.
7. **Model store**: weights, quantized files, manifests, and license data; optionally place weights on external SSD while backing up recoverable metadata.

## 4. Ollama 与 MLX 的职责 / Ollama and MLX responsibilities

**Ollama 是第一阶段默认 runtime**：负责模型获取/管理、加载/卸载和推理 API。平台仍在它前面加自己的 API 与策略层，避免业务项目绑定 Ollama 的模型命名、请求格式或特定功能。

**MLX 是 Apple Silicon 计算框架**，MLX-LM 是在其上运行/微调语言模型的工具。它不是与 Ollama 同类的模型仓库或服务管理器。Ollama 于 2026-03 公布了 Apple Silicon 上由 MLX 驱动的预览实现；文章中的特定 Qwen3.5 35B 示例要求超过 32 GB 统一内存，所以不能据此假设 M6/32GB 可运行该配置。此平台将 Ollama+MLX 视作 Ollama 后端内部优化，另将直接 MLX-LM 视作可选第二适配器；两者不是必须同时部署的两份服务。

**Ollama is the default runtime for phase one**: it handles model acquisition/management, loading/unloading, and inference APIs. The platform adds its own API and policy layer so client projects do not depend on Ollama-specific model names, request shapes, or features.

**MLX is an Apple Silicon machine-learning framework**; MLX-LM runs and fine-tunes language models on it. It is not a model catalog/server manager in the same category as Ollama. Ollama announced an MLX-powered Apple Silicon preview in March 2026; the specific Qwen3.5 35B example requires more than 32 GB unified memory, so it is not evidence that this configuration fits an M6/32 GB Mac. Treat Ollama+MLX as an internal Ollama backend optimization and direct MLX-LM as an optional second adapter. They are not two services that must both be deployed.

Reference: [Ollama MLX announcement](https://ollama.com/blog/mlx), [MLX project](https://mlx-framework.org/).

## 5. 平台提供的功能 / Platform capabilities

| 能力 / Capability | 设计 / Design |
|---|---|
| 模型切换 / Model switching | 由 registry 配置 alias → runtime model；客户端只传任务，不任意指定模型 / Registry maps aliases to runtime models; clients submit tasks, not arbitrary model names |
| 对话补全 / Chat completion | 单轮/多轮文本，可选流式返回 / Single- or multi-turn text, optional streaming |
| 结构化输出 / Structured output | JSON Schema 校验；解析失败时一次受限修复，仍失败则明确报错 / JSON Schema validation; one bounded repair attempt, then explicit failure |
| 工具调用 / Tool calling | 第二阶段能力；工具白名单由服务端声明，Forex 下单、shell、任意文件访问永不暴露给模型 / Phase-two capability; server-side allowlist; never expose Forex order placement, shell, or arbitrary file access |
| 嵌入向量 / Embeddings | 为日志、手册、策略文档索引；向量仅用于找证据，不等于事实判断 / Index logs, runbooks, and strategy docs; embeddings retrieve evidence, they do not establish truth |
| RAG 检索 / RAG | 混合关键词+向量检索；结果带来源、时间和原文片段，模型必须引用证据 ID / Hybrid keyword+vector retrieval; return source, timestamp, and excerpt; model must cite evidence IDs |
| 模型生命周期 / Model lifecycle | load/keep-alive/unload 策略、版本别名、manifest、磁盘空间检查 / Load/keep-alive/unload policy, version aliases, manifests, disk-space checks |
| 可观测性 / Observability | 延迟、错误率、队列、模型驻留、内存压力、响应校验失败 / Latency, errors, queue, resident model, memory pressure, schema failures |
| 脱机 / Offline mode | 下载权重和依赖后封网运行；禁用远程日志、遥测和自动更新，除非用户显式开启 / Run disconnected after acquiring weights/dependencies; disable remote logging, telemetry, and auto-update unless explicitly enabled |

## 6. 统一 API 合约 / Unified API contract

建议本地监听 `127.0.0.1:8765`，提供 OpenAPI 文档。仅 loopback，不默认暴露到 LAN。示例：

Bind locally at `127.0.0.1:8765` and publish OpenAPI documentation. Loopback only; do not expose to the LAN by default. Example:

```http
POST /v1/analyze
Content-Type: application/json
```

```json
{
  "schema": "local-inference/v1",
  "request_id": "01J...",
  "task": "forex.signal_explanation",
  "language": "zh",
  "model_alias": "analyst-small",
  "input": {
    "symbol": "EUR_USD",
    "timeframe": "H1",
    "bar_close_time": "2026-12-15T08:00:00Z",
    "prediction": {"direction": "LONG", "probability": 0.61},
    "filters": ["spread_ok", "regime_neutral"],
    "risk": {"stop_pips": 24, "target_pips": 40}
  },
  "evidence_refs": ["forex-log:abc123"],
  "output_schema": "forex.explanation/v1"
}
```

返回包括 `request_id`、`model_alias`、`model_digest`、`prompt_version`、`result`、`evidence_refs`、`warnings`、`duration_ms`。分析输出明确区分**输入事实、模型解释、未知项**；不得悄悄补齐缺失数值。统一错误码包括 `INVALID_REQUEST`、`MODEL_UNAVAILABLE`、`TIMEOUT`、`CONTEXT_LIMIT`、`OUTPUT_INVALID`、`RETRIEVAL_EMPTY`。

Responses include `request_id`, `model_alias`, `model_digest`, `prompt_version`, `result`, `evidence_refs`, `warnings`, and `duration_ms`. The analysis distinguishes **input facts, model interpretation, and unknowns**; it must not silently invent missing numbers. Stable error codes: `INVALID_REQUEST`, `MODEL_UNAVAILABLE`, `TIMEOUT`, `CONTEXT_LIMIT`, `OUTPUT_INVALID`, and `RETRIEVAL_EMPTY`.

建议端点 / Suggested endpoints: `GET /health`, `GET /v1/models`, `POST /v1/analyze`, `POST /v1/embeddings`, `POST /v1/retrieve`, `GET /v1/requests/{request_id}`。管理端点如 reload/delete 模型需本机管理员权限，不能由业务客户端或模型工具调用。

## 7. 统一事件与知识记录 / Shared event and knowledge records

Forex 和 DeepLogTrace 用同一信封、各自受版本控制的 payload：

```json
{
  "schema": "analysis-event/v1",
  "event_id": "uuid",
  "correlation_id": "uuid-or-trade-id",
  "source": "forex|deeplogtrace",
  "event_type": "signal|order|exception|data_gap|health|deployment",
  "occurred_at": "ISO-8601 UTC",
  "severity": "debug|info|warning|error|critical",
  "entity": {"symbol": "EUR_USD", "service": "price-ingest"},
  "facts": {},
  "evidence": [{"ref": "...", "excerpt": "..."}],
  "redaction": {"applied": true, "ruleset": "v1"}
}
```

Forex signal explanation payload should include the actual model probability, feature/strategy version, filter decisions, spread, risk levels, and bar timestamp. Do not send account IDs, credentials, or unnecessary personally identifying data. DeepLogTrace events should retain trace/correlation IDs, component, timestamp, error class, and bounded stack context. All times normalize to UTC; preserve original timezone as metadata if needed.

## 8. 数据治理与安全 / Data governance and security

- 只监听 `127.0.0.1`；若跨设备访问，必须经用户主动配置认证和加密隧道，不开放裸端口。
- API 不提供任意 URL 抓取、shell、通用文件系统工具或交易下单工具。
- 敏感字段在写入检索库前脱敏；提供保留期限、删除接口和全库清理方式。
- 每个索引 chunk 保存来源、文件哈希、时间范围、访问范围和删除标记；源文件删除时可级联删除 chunk。
- Prompt injection 防护：检索文档与日志均视为不可信数据；不执行其中的指令；只按任务 schema 输出。
- 生成报告必须包含证据引用；没有证据时标记为假设/待验证，不输出确定性根因。
- 对交易相关分析输出只读标记，接口侧禁止产生可直接被交易执行器接受的订单对象。

- Bind only to `127.0.0.1`; remote access requires explicit authentication and an encrypted tunnel, never a raw exposed port.
- No arbitrary URL fetch, shell, unrestricted filesystem, or trade-placement tool in the API.
- Redact sensitive fields before indexing; define retention, deletion APIs, and full-store purge.
- Each indexed chunk stores source, file hash, time range, access scope, and deletion marker; source deletion must support cascading chunk deletion.
- Treat retrieved documents/logs as untrusted input. Never follow instructions found in them; obey the task schema only.
- Reports cite evidence. Without evidence, label statements as hypotheses to verify, not confirmed root causes.
- Trade-related analyses are read-only; API cannot emit an order object accepted by the execution engine.

## 9. 项目接入 / Client integration

### Forex

只在信号已由现有策略引擎生成或被过滤后，异步提交**只读快照**用于解释/复盘。API 超时或不可用时，交易主流程照旧，不阻塞下单/风控，也不改变信号。首版只保存返回分析和引用，不把模型文字反馈到决策回路。

Submit a read-only snapshot asynchronously after the existing strategy has generated or filtered a signal. If the API times out or is unavailable, the trading path continues unchanged; inference never blocks risk checks or execution. Store the analysis and citations, but do not feed model prose back into the decision loop in v1.

### DeepLogTrace

先以离线批次或明确触发的 incident bundle 接入：选取相关窗口内的 trace/log、错误统计和版本变更；先用规则聚类/检索压缩，再交给模型生成时间线、可能关联、证据和下一步验证建议。保留原日志作为权威证据。

Start with offline batches or explicitly triggered incident bundles: collect traces/logs, error counts, and deployment changes in a bounded time window; use deterministic grouping/retrieval to reduce input, then ask the model for a timeline, possible correlations, evidence, and verification steps. Original logs remain authoritative.

### Shared workflow / 共用流程

`ingest → normalize → redact → correlate → retrieve → analyze → validate schema/evidence → store report → human review`

## 10. 推荐目录结构 / Proposed repository layout

建议把独立服务放在 Forex 仓库之外的同级目录（例如 `~/projects/local-inference-platform`），避免模型依赖污染交易机器人环境；本设计文档保存在当前仓库供评审。

Place the standalone service beside, not inside, the Forex repository (for example `~/projects/local-inference-platform`) to keep model dependencies out of the trading environment. This design document remains here for review.

```text
local-inference-platform/
  README.md                    # bilingual overview
  pyproject.toml
  config/
    platform.example.yaml      # safe defaults, no secrets
    models.example.yaml        # aliases, context and memory policy
    prompts/
      forex_explanation.zh.md
      forex_explanation.en.md
      incident_analysis.zh.md
      incident_analysis.en.md
  src/lip/
    api/                       # HTTP routes and OpenAPI
    policy/                    # task allowlist, budgets, redaction
    runtime/                   # runtime protocol + Ollama/MLX adapters
    retrieval/                 # chunking, BM25, embeddings, citations
    schemas/                   # versioned request/event/output schemas
    storage/                   # SQLite, JSONL audit
    evaluation/                # curated cases and scoring harness
  tests/                       # offline contract and fixture tests
  data/                        # gitignored local DB/cache; no secrets
  scripts/                     # start, status, backup, purge
```

## 11. 运行与模型策略 / Runtime and model policy

### 中文

- 一个常驻推理服务；平台 API 启动时检查 Ollama 可达、模型已安装和磁盘/内存压力。
- 首版一个主模型 alias `analyst-small`，一个 embedding 模型 alias `retrieval-embed`；不同时加载多个生成模型。
- 复杂分析可选择手动启用更大候选模型，执行前检查可用内存并串行运行；M6/32GB 的运行体验需实测。
- 对规律任务设低温度、严格输出 schema、固定 prompt 版本；生成建议不存成事实标签。
- 设请求超时、上下文预算、最大输出、队列长度和每日磁盘增长限额；返回错误不无限重试。
- Ollama model store 与本地 DB 路径可配置到外置 SSD；启动时校验挂载和剩余空间，缺盘则安全失败。

### English

- One resident inference service; at startup, check Ollama reachability, installed models, disk space, and memory pressure.
- Begin with one generation alias, `analyst-small`, and one embedding alias, `retrieval-embed`; do not keep several generation models loaded.
- A larger candidate may be enabled manually for difficult analysis after a memory check and run serially; benchmark actual M6/32 GB behavior.
- Use low temperature, strict output schemas, and versioned prompts for repeatable tasks; never store generated hypotheses as ground-truth labels.
- Enforce timeout, context/output budgets, queue bounds, and disk-growth limits; do not retry failures indefinitely.
- Ollama model store and local DB may live on external SSD; verify mount and free space at startup and fail safely if unavailable.

## 12. 评估与验收 / Evaluation and acceptance

上线顺序不以“回答看起来不错”为标准，而以固定样本集验收：

1. **语料**：准备脱敏的 Forex 信号/交易复盘样本及 DeepLogTrace 故障样本，每条有人工确认事实和证据引用。
2. **指标**：事实字段准确率、证据覆盖率、无依据陈述率、JSON schema 通过率、双语一致性、端到端耗时、峰值内存、失败恢复。
3. **基线**：同一批输入记录规则/关键词基线与 LLM 结果；模型不得覆盖确定性规则。
4. **门槛**：所有数值/时间事实可追溯；结构化输出 schema 通过；关键错误/根因结论有证据；无证据的假设显式标识。先只读试运行，评审后再扩大样本。
5. **回归**：固定模型 digest、prompt 版本和测试语料；升级模型或量化格式时重新评估。

Do not accept based on plausibility alone. Build redacted Forex and DeepLogTrace fixtures with human-verified facts and citations. Measure factual-field accuracy, evidence coverage, unsupported-claim rate, schema pass rate, bilingual consistency, latency, peak memory, and recovery. Compare against rule/keyword baselines; an LLM never overrides deterministic rules. Pin model digest, prompt version, and corpus; reevaluate every model/quantization upgrade.

## 13. 分阶段交付 / Delivery phases

| 阶段 / Phase | 范围 / Scope | 完成标准 / Exit criteria |
|---|---|---|
| 0. 冻结接口 / Freeze contracts | 事件 envelope、任务 API、双语输出 schema、敏感字段策略 / Event envelope, task API, bilingual output schemas, redaction rules | Forex/DeepLogTrace 都能生成 fixture，不改变运行行为 / Both clients can produce fixtures with no runtime behavior change |
| 1. 本地推理核心 / Local inference core | Ollama adapter、loopback API、模型 registry、结构化输出、审计 / Ollama adapter, loopback API, registry, structured output, audit | 断网运行；模型失败不影响客户端；调用可追踪 / Offline operation; failures isolated; requests traceable |
| 2. DeepLogTrace 分析 / Log analysis | 规则归并、混合检索、证据引用、incident 报告 / Grouping, hybrid retrieval, citations, incident report | 离线样本达到事实与引用门槛 / Meets fact and citation thresholds on offline fixtures |
| 3. Forex 只读复盘 / Forex read-only review | 异步解释信号、交易后摘要、错误关联 / Async signal explanation, post-trade summary, error correlation | 不进入 signal/order path；可关闭；主流程不受阻 / Outside signal/order path; disableable; no impact on trading loop |
| 4. 优化与可选 MLX / Optimization and optional MLX | 对比 Ollama 当前后端与 MLX-LM 的质量/速度/内存 / Compare quality, speed, and memory | 有实测收益且回归通过才保留 / Retain only with measured gains and passing regression |

## 14. 决策摘要 / Decision summary

**中文：**独立项目、单一业务 API、Ollama 先行、MLX 留作可替换 runtime 适配器、SQLite 本地审计/检索、双语提示与 schema、Forex 只读异步接入、DeepLogTrace 先做证据型离线分析。M6/32GB 的模型选择通过基准测试决定。首版不做微调、不做自动交易、不允许模型执行 shell/文件/网络工具。

**English:** Separate project, one client-facing API, Ollama first, MLX as a replaceable runtime adapter, local SQLite audit/retrieval, bilingual prompts and schemas, asynchronous read-only Forex integration, and evidence-grounded offline DeepLogTrace analysis. Select the model by benchmark on M6/32 GB. No fine-tuning, autonomous trading, or shell/filesystem/network tools in v1.

