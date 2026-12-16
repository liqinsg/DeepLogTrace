# DeepLogTrace — 审核 · 设计 · 进阶迭代方案

> **Version:** v1.0 ｜ **Date:** 2026-12-16 ｜ **Status:** 提案（待讨论，未改动任何代码/数据）
>
> **对象仓库:** `/home/ubuntu/projects/DeepLogTrace` @ HEAD `6398030`（2026-12-16）
>
> **关联文档:** `README.md` v0.3.0 ｜ `docs/dev_plan_fx_mc_cn.md` v1.7 ｜ `docs/tech_roadmap_cn.md` v0.1.1 ｜ `docs/SCHEMA.md`
>
> **说明:** 本文件是一次评审与规划提案。所有结论标注证据来源；凡无法在本机复现者（缺 `data/` 与兄弟仓库）一律标注"未本地复核"。

---

## 0. 目的与范围

- **目的**：给出 DeepLogTrace 的 ① 现状审核（Audit）、② 目标设计（Design）、③ 进阶迭代（Iteration）三层方案。
- **范围**：仓库 **A 主线**（FX × MC 复盘工作台，本地优先 / 只读）；**B 线**（通用日志根因平台，`src/` 五模块）仅作冻结边界说明，不展开。
- **方法**：以仓库实际 **commit / 文件 / 可提交产物** 为准；数据类结论引用现有文档口径并标注为"待复核"。
- **不做什么**：本文件只做评审与规划，不写代码、不改数据、不接下单。

---

## 1. 审核 / Audit

### 1.1 方法与证据口径

本机为 Linux checkout，**`data/` 目录不存在**（被 `.gitignore` 排除），未启用 `venv`。因此本轮审核对象限定为可提交资产：`docs/`、`scripts/`、`app/`、`config/`、`tests/`、`reports/`、根目录文档与 git 历史。**数据明细/汇总产物（`data/processed/**`）不在本机，相关数字一律引用文档口径。**

### 1.2 已核实的真实状态（✅）

| 维度 | 现状 | 证据 |
| --- | --- | --- |
| 主线/冻结线分离 | A＝FX × MC 只读复盘；B＝`src/` 五模块空文件，冻结至 Phase 5 | `docs/dev_plan_fx_mc_cn.md` §1.1；`src/*.py` |
| 建设期进度 | F0 `4/4` · F1 `8/9` · F2 `6/6` · F3 `6/7` · F4 `5/5` · F5 冻结 | `dev_plan` §8 |
| 核心逻辑单一来源 | `scripts/mc_alignment_core.py` + `scripts/rules_common.py`；对齐引擎单测 6/6 | `tests/test_mc_alignment_core.py`；`dev_plan` §4 F2-2/F3-6 |
| 只读服务层 | `app/api.py` 只读端点、`app/dashboard.py` 六页签；冒烟 7/7 + 5/5 | `tests/test_api.py`、`tests/test_dataloader.py` |
| 一键管线 | `scripts/run_pipeline.sh`（六步验证链 + ⑧a~⑧f） | `README.md`、`dev_plan` §4 F3-1 |
| 周期性报告雏形 | 周报 `reports/weekly/2026-W48..W50(.md/_appendix.csv)` | `reports/weekly/` |
| 工作区干净 | `git status` 无未提交改动 | HEAD `6398030` |

### 1.3 发现的问题（分级）

#### P0 — 影响结论可信度 / 可复现

| 编号 | 问题 | 证据 | 影响 |
| --- | --- | --- | --- |
| **A-1** | **文档与 HEAD 脱节**：`dev_plan` 停在 v1.7（2026-12-14），而 HEAD 已有 12-15/16 的四个提交，`§9 变更记录` 无记录 | `git log`：`7e3d18c`(12-15 dashboard D2 修正 + 4-Profile 对比 + 稳定性/漂移模块)、`8b22e21`(12-15 审计改用 D2 闭合口径 + 管线输入快照指纹)、`8cbac04`(12-15 start.sh 改通用 Conda 环境)、`6398030`(12-16 pull log script) | 读者无法判断"哪些已上线、哪些仍是计划" |
| **A-2** | **基线数字漂移**：README/`dev_plan` 记「闭合 **711** 笔 / `closed_pl` **4,649.44** SGD」，最新周报记「**712** 笔 / **4,649.46** SGD」 | `README.md` §口径声明 vs `reports/weekly/2026-W50.md` §1 自检行 | 同仓两套基线，引用即错 |
| **A-3** | **口径易误读（行级累加 vs 唯一交易）**：`§9 v1.5` 记 R1-L1「闭合 **n=7,609** / `closed_pl` **51,865.54** SGD」，而同任务 F3-3 行记「n=711 / 4,649.44」 | `dev_plan` §4 F3-3 vs §9 v1.5 | 分组表按"行"累加会重复计数；引用者会把行级合计当成组合 P&L |

#### P1 — 一致性 / 可维护性

| 编号 | 问题 | 证据 |
| --- | --- | --- |
| **A-4** | 关键文档空白：`docs/architecture.md`、`docs/usage.md` **均为 0 行**；且 `tech_roadmap` 描述的是被冻结的 **B 线**架构 —— **A 主线架构无任何文档** | 两文件读为空 |
| **A-5** | 版本号各自为政：README `0.3.0` / dev_plan `v1.7` / roadmap `v0.1.1`；英文 roadmap 有两份（`tech_roadmap_en_v021.md`、`..._v022.md`） | 各文档头部；`docs/` 列表 |
| **A-6** | 遗留/临时脚本混放在 `scripts/` 顶层：`mc_trade_alignment.py`（6 行 legacy）、`parse_logs.py`（旧）、`compare_live_backtest.py`、`analyze_fcv2.py`（README 自注"临时分析视图"） | `README.md` 脚本表 |
| **A-7** | 空测试占位与真实测试混放同一目录：`tests/test_ingestion.py`、`tests/test_embedding.py`（冻结项） | `dev_plan` §2.3；`tests/` 列表 |
| **A-8** | 阻塞项长期挂起：F1-3（权益 % / 净值曲线，缺资金余额序列）、F3-4（R2 事件日历，缺外部源）→ G4"净值回撤"页签实质不完整 | `dev_plan` §8 进度行、`reports/weekly/2026-W50.md` §7 |

#### P2 — 环境 / 工程

| 编号 | 问题 | 证据 |
| --- | --- | --- |
| **A-9** | 数据产物不入库，且**本 checkout 无 `data/`**：管线只能在 MacBook + 兄弟仓库（`ai_training_cnn` / `fx_monte_carlo` / `gemini_ai`）就位时复现，本机无法复现/验证 | `config/data_paths.py`（自动探测）；`ls data` 不存在 |
| **A-10** | 依赖分层已做（core/extras/lock），但 `requirements-extras.txt` 的重依赖（torch / sentence-transformers / chromadb…）当前**无代码消费**，属预防性依赖 | `dev_plan` §2.3 Q8；`requirements-extras.txt` |

### 1.4 审核结论

- **工程完成度高、纪律强**：口径先行、可复算、只读、单一来源，**建设期目标 G1–G5 基本达成**。
- 主要风险**不在功能，而在"文档 — 数据 — HEAD 三者不同步"**：A-1 / A-2 / A-3 会让外部引用者拿到过期或口径错位的数字；A-4 使新人无处了解 A 主线架构。
- **建议**：先做 **I0 收口**（对齐文档与 HEAD、建基线/口径注册表、认领阻塞项），再谈进阶。

---

## 2. 设计 / Design

### 2.1 目标架构（补 `docs/architecture.md` 的 A 线草案）

```
外部数据源(兄弟仓库)              本仓库
┌──────────────────────┐    ┌────────────────────────────────────────────┐
│ ai_training_cnn       │    │ ① 接入/解析层  scripts/(analyze_trades,     │
│  daily_results_profile│──▶ │    parse_logs_v2, parse_shadow_logs)        │
│  logs/                │    │        │  写结构化                         │
│ fx_monte_carlo        │──▶ │        ▼                                    │
│  mc_results/*.json    │    │ ② 核心逻辑层  scripts/*_core.py,            │
│ gemini_ai/logs        │──▶ │    rules_common.py（纯函数, 有单测）        │
└──────────────────────┘    │        │  写产物                           │
   config/data_paths.py 探测│        ▼                                    │
                            │ ③ 产物层  data/processed/**（明细+汇总）     │
                            │        │  渲染                              │
                            │        ▼                                    │
                            │ ④ 报告/服务层  reports/** + app/(只读看板/API)│
                            ├────────────────────────────────────────────┤
                            │ 管控面: run_pipeline.sh(编排)               │
                            │         snapshot_inputs.py(输入指纹)        │
                            │         build_drift_monitor.py(漂移监测)    │
                            └────────────────────────────────────────────┘
   单一事实来源: docs/SCHEMA.md（字段/口径） + config/*.csv（映射/分组）
```

### 2.2 分层与契约

| 层 | 目录 | 职责 | 读/写 | 契约 |
| --- | --- | --- | --- | --- |
| 接入解析 | `scripts/analyze_trades.py`、`parse_*.py` | 原始 → 结构化 | 读外部，写 `data/processed` | 字段定义见 `SCHEMA.md` §5 |
| 核心逻辑 | `scripts/*_core.py`、`rules_common.py` | 归一化 / 对齐 / 资格分档 | 纯函数，必带单测 | 函数签名稳定，禁止 I/O |
| 产物 | `data/processed/**` | 明细 + 汇总 | 只写 | 命名 + 头部口径声明 |
| 报告 | `reports/**` | 周报 / 规则 / 看板 | 只写 | 由脚本复算自检 |
| 服务 | `app/` | 看板 / API | **只读** | 无任何写/下单入口 |

### 2.3 单一事实来源 —— 新增「基线 / 口径注册表」

针对 A-2 / A-3 的根治方案：

- 新增 `config/baseline.json`（机器可读），记录：数据快照指纹（行数 / 时间范围 / 校验和）、关键口径数字、其**生成脚本与 commit**。
- **文档中所有数字改为引用注册表**，不再手抄（README / 周报 / dev_plan 同源）。
- `scripts/snapshot_inputs.py` 与 `scripts/build_drift_monitor.py` 已具雏形 → 扩展为「**文档引用数字 == 实际产物**」的断言，纳入管线 `--check`。

### 2.4 口径声明的强约束

- 每个汇总 CSV 头部/伴随 README 必须明示：**是否可求和、分组维度**。校验器 `verify_alignment_summaries.py` 增加"分组表不得与总表相加"的显式断言。
- "资格三档"（n≥1000 可结论 / 300–999 有限参考 / <300 不结论）已是单一来源（`rules_common.py`），推广到**所有**汇总输出。

### 2.5 自动化与服务化

- `run_pipeline.sh` 增 `--check`（只校验、不改产物）+ 轻量 git hook（`py_compile` + 单测）。
- 周期性：`ai_training_cnn` 侧产出新 `daily_results` 后，DeepLogTrace 侧定时跑管线并自动出周报（对齐现有 `reports/weekly` 节奏）。

### 2.6 文档治理

- **统一项目版本**：单一 `docs/CHANGELOG.md` 为版本权威，README / dev_plan / roadmap 头部引用它。
- **中英对齐**：CN 为权威源，EN 标注"derived from <cn-version>"；合并冗余的 `tech_roadmap_en_v021/en_v022` 为一份。
- **补空文档**：填 `docs/architecture.md`（采用 §2.1/§2.2）；`docs/usage.md` 改为**薄索引**指向 README 快速开始，避免重复维护。

---

## 3. 进阶迭代 / Progressive Iteration

> 命名说明：现有 **F0–F5** 属"建设期"。进阶阶段用 **I0–I4（Iteration）**，不与 F 编号冲突。

### I0 — 收口与一致性（止血）
- **目标**：消除 A-1 / A-2 / A-3 / A-4。
- **任务**：I0-1 回填 `dev_plan §9` 至 HEAD（补 12-14~12-16 四个提交）；I0-2 建 `config/baseline.json` 并把文档数字改为引用；I0-3 遗留脚本归档（移至 `scripts/legacy/` 或标注 deprecated）；I0-4 填 `architecture.md`；I0-5 `usage.md` 改为薄索引。
- **验收**：hook 断言「文档引用数字 == 注册表」通过；`architecture.md` / `usage.md` 非空。

### I1 — 流水线常态化（自动化）
- **目标**：数据 → 报告，零手工。
- **任务**：I1-1 `run_pipeline.sh --check` + 失败可观测（退出码 + 摘要）；I1-2 定时调度自动跑管线 + 当周周报；I1-3 输入快照指纹入库（`snapshot_inputs.py` 产物纳入注册表/`reports/`）；I1-4 数据新鲜度 SLO 检测（扩展 `build_drift_monitor.py`，超期告警）。
- **验收**：连续两周无人干预自动产出周报且自检通过。

### I2 — 深化归因（核心价值）
- **目标**：回应"成交与信号归因"诉求（与用户的离线分析目标同源）。
- **任务**：I2-1 把交易结果归因到 **S/R/G/A/X/M 因子与各 gate**（复用 `ai_training_cnn` 的 `MC-DIAG` 日志）；I2-2 **执行质量**（滑点 / 延迟：实盘 vs 回测）；I2-3 分 profile / 账户横向对比（含新接入的 **-003 live**；扩展 `build_profile_comparison.py`）；I2-4 置信分档 × 时段 × 币种组 × 因子的多维归因，全部带 n 与资格档。
- **验收**：每条归因结论带 n 与资格档，且可由明细复算。

### I3 — 服务化加固（只读）
- **目标**：看板 / API 面向日常使用稳定。
- **任务**：I3-1 只读保证的**静态扫描**（禁止写/下单入口）；I3-2 API 契约测试 + 版本化；I3-3 Docker / 端口 / 数据挂载文档化。
- **验收**：冒烟全绿；静态扫描 0 写入端点。

### I4 — 智能化（解冻门槛，非承诺）
- **前提**：I0–I3 稳定 **且** 出现"跨日志自然语言检索 / 根因"的真实需求（见 `dev_plan` D1 决策）。
- **范围**：`src/` embedding / anomaly / search / llm_analyzer。
- **说明**：仅列门槛，**不排期**，贴合既有冻结决策。

---

## 4. 建议落地顺序

| 阶段 | 前置 | 主要产物 | 主要风险 |
| --- | --- | --- | --- |
| I0 | 无 | 更新 doc + `baseline.json` | 低 |
| I1 ∥ I2 | I0 | 定时管线 + 归因明细 | 依赖兄弟仓库数据可用性 |
| I3 | I1/I2 | 加固的看板/API | 低 |
| I4 | I0–I3 稳定 + 真实需求 | — | 范围蔓延（保持门槛制） |

---

## 5. 风险与缓解

| 风险 | 说明 | 缓解 |
| --- | --- | --- |
| 文档—数据漂移复发 | 手抄数字必然再次过期 | 基线注册表 + `--check` 断言（I0/I1） |
| 分组口径误用 | 行级累加被当成组合 P&L | 产物头部强声明 + 校验器断言（§2.4） |
| 跨仓库耦合加深 | I2 需读 `ai_training_cnn` 的 `MC-DIAG` 日志 | `config/data_paths.py` 已有探测层；加"来源版本"记录 |
| 本机不可复现 | `data/` 不在库，管线依赖 MacBook | 明确"复现环境"文档；必要时把**产物指纹**入库而非产物本身 |
| 范围蔓延 | 过早重启 B 线 | 维持 D1 冻结 + I4 门槛制 |

---

## 6. 待讨论决策点（给 Owner）

- **DB1** 基线注册表放 `config/baseline.json`（跟代码）还是纳入 `data/processed/manifest`（跟数据）？
- **DB2** 遗留脚本处置：**归档**（`scripts/legacy/`）还是**删除**？
- **DB3** I2 因子归因是否引入 `ai_training_cnn` 的 `MC-DIAG` 日志（加深跨仓库依赖）？
- **DB4** 周期性流水线跑在哪：MacBook（数据所在）还是 Linux 服务器？
- **DB5** 本方案是否与 F5 解冻评估合并决策？

---

## 附录 A — 证据清单

- 提交：`6398030`(2026-12-16 `pull log script`)、`8cbac04`(12-15)、`8b22e21`(12-15)、`7e3d18c`(12-15)、`44d991f`…（`git log`）
- 空文档：`docs/architecture.md`、`docs/usage.md`（0 行）
- 基线漂移：`README.md` §口径声明（711 / 4,649.44）vs `reports/weekly/2026-W50.md` §1（712 / 4,649.46）
- 口径错位：`docs/dev_plan_fx_mc_cn.md` §4 F3-3（n=711）vs §9 v1.5（n=7,609）
- 数据不可复现：`config/data_paths.py`；本 checkout 无 `data/`
- 计划来源：`docs/dev_plan_fx_mc_cn.md` v1.7、`docs/tech_roadmap_cn.md` v0.1.1、`README.md` v0.3.0

> **本方案只作提案，待 Owner 讨论后确定 I0 启动范围。**
