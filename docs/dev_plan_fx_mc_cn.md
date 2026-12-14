# DeepLogTrace — FX × MC 复盘工作台开发计划（中文版）

> **状态：待启动（Draft v1.0）**
> 创建日期：2026-12-14 · 数据快照基线日期：2026-12-14（读取仓库实际产物）
> 主线：外汇交易实盘 × Monte Carlo 信号对齐分析工作台
> 关联文档：`docs/tech_roadmap_cn.md`（远景架构，本计划为其 Phase 0 增补执行层）、`README.md`

---

## 0. 使用说明

- **任务编号**：`F阶段-序号`（如 `F2-3`），开发时逐条勾选，状态写在复选框中。
- **状态标记**：`[ ]` 未开始 · `[~]` 进行中 · `[x]` 已完成 · `[!]` 阻塞（在 §7 决策点登记原因）。
- **更新规则**：每完成一个阶段，更新 §2 基线快照数字与 §8 任务清单；计划变更记入 §9 变更记录。
- **原则**：先跑通全量真实数据，再谈自动化与可视化；每个产物必须可由脚本从原始数据复现。

---

## 1. 背景与目标

### 1.1 主线定位（决策点 D1）

仓库当前存在两条线：

| 线 | 现状 | 处置建议 |
|---|---|---|
| **A. FX × MC 复盘**：实盘交易记录 × Monte Carlo 信号有效性分析 | 有真实数据（9,051 笔交易、3,770 条 MC 信号）和可运行脚本，但零散、半成品 | **主线**，本计划覆盖 |
| B. 通用日志根因平台（embedding / anomaly / search / LLM） | `src/` 模块全空，无数据闭环 | **冻结为远期候选**，见 §4 Phase 5 |

> **已确认（D1，2026-12-14）**：采纳 FX × MC 复盘为主线；通用日志平台能力冻结至 F5，出现真实需求再启动。

### 1.2 本期可衡量目标

| 编号 | 目标 | 验收口径 |
|---|---|---|
| G1 | MC 信号 × 实盘交易全量对齐跑通 | 覆盖 `all_trades.parquet` 全部 9,051 笔；输出明细 + 8 张汇总表 |
| G2 | 分析流水线一键复现 | `scripts/run_pipeline.sh [--start --end]` 从原始数据到报告全部产物可重建 |
| G3 | 风控规则具备历史回测对比 | 相关性分组 / 事件降级 / 回撤熔断三条规则各自输出"启用前 vs 启用后"P&L、胜率、PF、最大回撤 |
| G4 | 最小可视化看板 | Streamlit 四个核心页签：净值回撤曲线、品种盈亏、时段表现、置信度分层；**第五"规则结果"页签在 F3 产物就绪后追加** |
| G5 | 核心逻辑有测试保护 | 交易解析/统计与信号对齐核心函数有单元测试（G5 范围）；看板数据层与 API 端点由 F4-5 另行覆盖冒烟测试 |

### 1.3 非目标（本期不做）

- 不做自动下单 / 实盘风控执行；规则模块只读、只出建议。
- 不启动向量检索、异常检测、本地 LLM 根因分析（Phase 5 冻结项）。
- 不重写外部仓库 `../fx_monte_carlo`（MC 引擎）；本仓库只消费其产物。
- 不做移动端、不做多用户账号体系。

---

## 2. 现状基线（开发起点快照）

> 以下数字均来自仓库实际产物文件，复核日期 2026-12-14。后续开发以此为对照基线。

### 2.1 数据资产清单

| # | 路径 | 规模 / 口径 | 生产脚本 | 状态 |
|---|---|---|---|---|
| D1 | `data/raw/ai_training_cnn/daily_results/daily_results_profile{1..4}/*.csv` | 64 个日交易 CSV；原始字段 15 列 | （外部策略产出） | ✅ 可用 |
| D2 | `data/processed/ai_training_cnn/all_trades.parquet` | **9,051 笔 × 23 列**；2026-10-22 → 2026-12-03 | `scripts/analyze_trades.py` | ✅ 可用，口径待清洗 |
| D3 | `data/processed/ai_training_cnn/all_trades.csv` | 同上 CSV 版，2.3 MB | 同上 | ✅ |
| D4 | `data/processed/ai_training_cnn/logs_all.parquet` | 9,577 条；**仅覆盖 2026-11-16 → 11-27** | `scripts/parse_logs_v2.py` | 🟡 覆盖有缺口 |
| D5 | `data/processed/ai_training_cnn/logs_all.csv` | 2.9 MB | 同上 | 🟡 |
| D6 | `mc_analysis_report.csv` | **3,770 条信号 × 20 列，30 品种**；2026-09-13 → 12-04 | `scripts/analyze_mc_history.py` | ✅ 可用 |
| D7 | `mc_analysis_highconf.csv` | 1,653 条高置信信号（≥ τ=0.55） | 同上派生 | ✅ |
| D8 | `mc_results/` → `../fx_monte_carlo/mc_results/` | 159 个 `mc_D_all_pairs_*.json` + `audit/` 审计报告（md/json） | 外部仓库每日产出 | ✅ 符号链接消费 |
| D9 | `mc_trade_alignment_result.csv` | **仅 6 笔样本**（调试输出，非全量） | `scripts/mc_trade_alignment.py` | 🟡 半成品 |
| D10 | `data/raw/gemini_ai/logs/` | 94 log / 66 csv / 60 jsonl / 36 json（shadow 系列） | 待 `scripts/parse_logs_v2.py` 扩展规则 | 🟡 **本期全部接入（D4 已确认）** |

### 2.2 关键指标基线（`all_trades.parquet`，9,051 笔）

**总体**

| 指标 | 值 | 备注 |
|---|---|---|
| 交易笔数 | 9,051 | TP 5,109 · SL 2,500 · **ACTIVE 1,442（未平仓，P&L 为浮动值）** |
| 方向分布 | short 8,632 / long 419 | 高度偏空，待解释策略逻辑 |
| 品种数 | 13 | 与 MC 信号覆盖的 30 个品种不对齐，待核对 |
| 合计 realized_pl | +53,778.11 | **含 ACTIVE 浮动盈亏；币种口径待确认（D2）** |
| 当前脚本胜率（含 ACTIVE 浮动正负） | 66.7% | wins 6,033 / losses 3,018：`is_profit/is_loss` 按 pl 正负判定，1,442 笔 ACTIVE 被计入，口径待 F1-2 修正 |
| 已平仓胜率 TP/(TP+SL) | 67.1% | 5,109 / 7,609；ACTIVE 1,442 笔不计胜负，建议作为 F1 后正式口径 |
| 持仓时长 | 中位 10.37h，均值 23.53h，最长 245.36h | 长尾持仓需单列分析 |

**分 profile（`performance_summary.csv` 原始口径）**

| profile | 笔数 | 胜率% | 总 P&L | 平均盈利 | 平均亏损 | 盈利因子 PF | 均亏损/均盈利 | 最大回撤(金额) | 平均持仓h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| profile1 | 1,924 | 66.68 | 11,346.72 | 25.47 | 33.28 | 1.53 | 0.77 | -640.68 | 23.45 |
| profile2 | 2,378 | 66.61 | 13,593.93 | 25.01 | 32.78 | 1.52 | 0.76 | -599.53 | 23.76 |
| profile3 | 2,430 | 66.38 | 14,377.03 | 25.49 | 32.72 | 1.54 | 0.78 | -599.53 | 23.36 |
| profile4 | 2,319 | 66.97 | 14,460.43 | 25.44 | 32.71 | 1.58 | 0.78 | -589.74 | 23.53 |

> 特征：**高胜率、低盈亏比（均亏 > 均盈）、靠胜率与笔数取胜**；`max_loss_streak` 字段输出恒为 0，判定为统计 bug（见 Q1）。

**品种盈亏（`instrument_analysis.csv`，节选前后三名）**

| 方向 | 品种 | 笔数 | 净 P&L | 胜率 | 平均点数 |
|---|---|---:|---:|---:|---:|
| 盈 Top1 | AUD_JPY | 304 | +3,902.98 | 78.3% | 23.92 |
| 盈 Top2 | AUD_USD | 208 | +3,844.34 | 80.8% | 23.66 |
| 盈 Top3 | EUR_USD | 202 | +3,289.43 | 79.7% | 18.90 |
| 亏 Bot1 | USD_JPY | 214 | -496.93 | 51.4% | -2.35 |
| 亏 Bot2 | GBP_CHF | 32 | -347.70 | 43.8% | -14.11 |
| 亏 Bot3 | EUR_AUD | 65 | -326.87 | 56.9% | -18.20 |

**时段表现（`session_analysis.csv`）**

| 时段 | 笔数 | 净 P&L | 平均 P&L | 胜率 |
|---|---:|---:|---:|---:|
| Asia | 981 | +5,292.28 | 5.39 | 60.0% |
| Europe | 429 | +1,133.01 | 2.64 | 66.7% |
| NY/Overnight | 968 | +7,168.64 | 7.41 | 73.2% |

**MC 信号基线（`mc_analysis_report.csv`，3,770 条）**

| verdict | 条数 | | above_threshold(≥0.55) | 条数 |
|---|---:|---|---|---:|
| DOWN | 1,971 | | True | 1,653 |
| UP | 991 | | False | 2,117 |
| NO_EDGE | 764 | | | |
| RANGE | 40 | | | |
| NEUTRAL | 4 | | | |

### 2.3 代码资产清单（`scripts/` 约 1,996 行；`src/` 基本为空）

| 脚本 | 行数 | 输入 → 输出 | 状态 / 问题 |
|---|---:|---|---|
| `analyze_trades.py` | 335 | daily_results CSV → all_trades.parquet + 汇总表 | 🟡 连败统计 bug（Q1）；回撤仅金额口径（Q3） |
| `parse_logs.py` | 207 | fx_bot 日志 → logs_all | 🟡 老日志解析率 0（Q4） |
| `parse_logs_v2.py` | 197 | 多规则日志 → logs_all.parquet | 🟡 规则覆盖不全；路径硬编码（Q5） |
| `analyze_fcv2.py` | 120 | logs_all → FCv2 阶段报告 | ✅ 可用（临时分析） |
| `compare_live_backtest.py` | 96 | logs_all → 实盘 vs 回测对比 | ✅ 可用（临时分析）；`reports/figures/` 由脚本运行时 `mkdir` 自建，未纳入仓库版本管理 |
| `analyze_mc_history.py` | 214 | mc_results/*.json → mc_analysis_report.csv | ✅ 可用 |
| `mc_trade_alignment.py` | 235 | MC 信号 + 交易 CSV → 对齐结果 | 🟡 仅 6 笔样本；与全量脚本逻辑重复（Q6） |
| `mc_trade_full_analysis.py` | 301 | 设计 8 大报告模块 | ❌ 跑不通：依赖不存在的 `trades.csv`；存在两个重复 `__main__` 块（Q7） |

**平台层现状**

| 资产 | 状态 |
|---|---|
| `src/ingestion.py` `embedding.py` `anomaly.py` `search.py` `llm_analyzer.py` | 0 行（空文件） |
| `src/utils.py` | 117 行（设备检测工具） |
| `app/api.py` | 118 行，4 个业务端点均为 placeholder |
| `app/dashboard.py` | 0 行 |
| `tests/test_ingestion.py` `test_embedding.py` | 0 行 |
| `docs/architecture.md` `docs/usage.md` | 0 行 |
| `requirements.txt` | 含 torch / sentence-transformers / chromadb / mlx 等无代码消费的重依赖（Q8） |
| Git | `mc_results`、两个 MC 对齐脚本未跟踪；无 lock 文件（Q9） |

### 2.4 已知问题清单

| 编号 | 问题 | 影响 | 归属阶段 |
|---|---|---|---|
| Q1 | `analyze_trades.py:96` 连败序列计算错误，`max_loss_streak` 恒为 0 | 风控指标失真 | F1 |
| Q2 | 两套账户口径混表：`101-…`（8,482 笔，units=10,000）与 `001-…`（569 笔，units=4 等迷你口径）；`realized_pl` 量级差异大 | 汇总 P&L 不可直接相加对比 | F0/F1 |
| Q3 | `max_drawdown` 仅金额、无百分比口径；未区分已平仓回撤与含浮动回撤 | 回撤无法跨账户比较 | F1/F3 |
| Q4 | `parse_report.csv` 中大量老 `fx_bot_*.log` `parsed_lines=0`；`logs_all` 时间线断裂（仅 12 天） | 日志侧时间覆盖不足 | F1 |
| Q5 | 脚本使用相对路径、依赖当前工作目录；无统一入口 | 无法一键复现 | F3 |
| Q6 | 对齐逻辑在 `mc_trade_alignment.py` 与 `mc_trade_full_analysis.py` 两处重复实现 | 口径漂移风险 | F2 |
| Q7 | `mc_trade_full_analysis.py` 双 `__main__` 块、依赖缺失文件，当前执行必失败 | 全量对齐报告缺失（G1 阻塞项） | F2 |
| Q8 | 重依赖未使用且未拆分，环境安装重、复现慢 | 工程效率 | F1 |
| Q9 | 最新脚本未提交 git；无依赖锁定；产物与源码混放仓库根目录 | 版本不可追溯 | F1 |
| Q10 | 1,442 笔 ACTIVE 交易的浮动 P&L 混入合计与胜率上下文 | 指标口径需明确标注 | F1 |
| Q11 | 交易品种 13 个 vs MC 信号 30 个品种，名称归一化规则未定（`EUR_USD` ↔ `EURUSD=X`） | 对齐匹配率受限 | F2 |

---

## 3. 总体阶段路线

| 阶段 | 目标 | 建议周期 | 前置 | 主要产物 |
|---|---|---|---|---|
| **F0** 定位与口径决策 | 锁定主线、定义数据契约、确认决策点 | 0.5 天 | 无 | `docs/dev_plan_fx_mc_cn.md`、`data/processed/SCHEMA.md`、决策记录 |
| **F1** 数据底座止血 | 修 bug、清洗口径、补齐解析（含 D4 shadow 日志全量接入）、固化工程；**不依赖 D2 的子任务先行** | 1–2 天 | F0；D2 阻塞项除外 | 清洗版 all_trades、质量校验脚本、锁定依赖、首个 commit |
| **F2** MC × 实盘全量对齐 | 修好对齐引擎，跑出 9,051 笔全量报告 | 2–3 天 | F1 | `mc_trade_full_report.csv` + 8 张汇总表 |
| **F3** 流水线自动化 + 规则回测 | 数据源准备 → 一键管线、周报生成、三条风控规则历史对比（**D3：F3-1 先行，与 F4 穿插推进**） | 2–3 天 | F2；F3-0 数据源先行 | `run_pipeline.sh`、规则回测报告 |
| **F4** 最小可视化与服务化 | Streamlit 看板 + 只读 API 端点（**D3：与 F3 穿插；核心视图只依赖 F2，规则页签依赖 F3 产物**） | 3–5 天 | **F2（核心页签）；F3 产物（规则结果页签 F4-4）** | `app/dashboard.py`、API 真实端点 |
| **F5** 远期候选（冻结） | embedding / anomaly / search / LLM | 待定 | 主线稳定且出现真实需求 | — |

**执行顺序**：F0 → F1 → F2；F2 完成后先启动 F3-1 流水线入口，F3 与 F4 可并行穿插。F4 核心页签与 API 不依赖规则回测完成；规则结果页签（F4-4）依赖 F3-3 ~ F3-5 产物。F5 独立冻结。每个阶段完成标准见各节 DoD。

---

## 4. 阶段详细任务

### Phase F0 — 定位与数据口径决策（0.5 天）

**目标**：动工前消除方向与口径歧义。

| 任务 | 动作 | 产出 | 验收标准 | 状态 |
|---|---|---|---|---|
| F0-1 | 确认主线定位（D1），更新 roadmap 增补 Phase 0 章节；README"下一步"段落对齐实际进展 | 更新的 `docs/tech_roadmap_cn.md`、`README.md` | 文档不再指向空 `src/ingestion.py` 作为下一步 | [ ] |
| F0-2 | 编写数据契约草案 `data/processed/SCHEMA.md`：逐字段定义类型、单位、币种、时区、账户分组 | `data/processed/SCHEMA.md` | 覆盖 all_trades.parquet 全部 23 列；两套账户分组规则成文 | [ ] |
| F0-3 | 口径确认（D2）：`realized_pl` 币种与手数定义；`units=4` 与 `units=10000` 含义；ACTIVE 持仓处理规则 | SCHEMA.md 决策记录段 | 每个模糊字段有书面定义或"待补数据"标记 | [ ] |
| F0-4 | 登记决策点 D1–D3 的结论（§7 表格填写） | 本文档 §7 | 三条决策均有结论与日期 | [ ] |

**DoD**：SCHEMA.md 成文；已确认决策在 §7 回填结论；D2 标注阻塞原因与临时假设清单（不阻塞无依赖任务先行）。

---

### Phase F1 — 数据底座止血（1–2 天）

**目标**：现有数据产物干净、可校验、可复现，堵住已知 bug。

| 任务 | 关联问题 | 动作 | 产出 | 验收标准 | 状态 |
|---|---|---|---|---|---|
| F1-1 | Q1 | 重写连败/连胜序列统计：按时间排序后逐笔累计正负段，修正 `max_loss_streak` | 修正后的 `analyze_trades.py` | 新脚本连败数 > 0；人工抽查连续 5 笔亏损样本吻合 | [ ] |
| F1-2 | Q2/Q10 | 交易表增加账户分组字段 `account_group`（live_101 / shadow_001）；汇总统计默认区分两组，跨组合计必须带口径说明；ACTIVE 单列 `is_active` 与浮动 P&L 标记 | `all_trades.parquet` v2 + 汇总表 v2 | 质量校验脚本能识别未分组行；汇总表头注明是否含 ACTIVE | [ ] |
| F1-3 | Q3 | 回撤输出双口径：金额（账户币）与百分比（按起始权益归一）；区分平仓口径/含浮动口径 | `performance_summary.csv` v2 | 同一 profile 两口径并列可解释 | [ ] |
| F1-4 | Q4/D4 | 补齐解析覆盖：① 排查老 `fx_bot_*.log` 解析为 0 的原因（格式未命中规则 / 文件为空 / 路径错误）；② **接入 `data/raw/gemini_ai/logs/` 全部 shadow JSONL 与纯文本日志（D4 已确认：全部接入）**；补规则后重跑解析 | 新版 `logs_all.parquet`；`parse_report.csv` 更新；shadow 专用明细表 | 已知非空日志文件解析率 > 90%；时间范围向 9 月延伸（或书面说明无法解析原因）；shadow JSONL 状态行数与源文件计数对得上 | [ ] |
| F1-5 | — | 新增 `scripts/validate_dataset.py`：校验必填列非空、trade_id 唯一、时间范围、账户分组齐全、P&L 数值合法；失败以非零码退出 | 校验脚本 + 运行日志 | 对清洗后数据运行全绿；故意制造一行脏数据能被检出 | [ ] |
| F1-6 | Q8 | 依赖拆分：核心（pandas/numpy/pyarrow/pyyaml/tqdm）保留 `requirements.txt`；未使用的 ML/向量依赖移入 `requirements-extras.txt` 并注明用途 | 两个依赖文件 | 新环境按核心文件可完成 F1–F3 全部脚本运行 | [ ] |
| F1-7 | Q9 | 整理仓库根目录散落 CSV 产物到 `data/processed/` 规范子目录；将两个未跟踪脚本纳入 git；`mc_results` 符号链接与 `.gitignore` 策略明确；`pip freeze` 生成锁定文件 | 规范目录结构 + 首次整理 commit | `git status` 干净（产物按 ignore 规则排除）；新人可按 README 重建环境 | [ ] |
| F1-8 | — | 为 F2 准备品种名归一化规则草案（`EUR_USD` / `EURUSD=X` / `EURUSD` 映射表），并为每个品种标注 `currency_group`（jpy/eur/gbp/commodity/chf），供 F3-3 分组使用 | SCHEMA.md 品种节 | 覆盖现有 13 交易品种 + MC 30 品种名称集合；每个品种有组归属 | [ ] |
| F1-9 | D4 | shadow 日志产物对账：按文件类型（JSONL 交易状态 / JSON 快照 / 纯文本 log）分组统计解析行数；未解析文件单列原因，禁止静默丢弃；产物落 `data/processed/shadow/` | `data/processed/shadow/*.csv` + 对账摘要 | 每类有源文件数与产出记录数对账；未解析文件全部出现在摘要及原因列 | [ ] |

**DoD**：`validate_dataset.py` 全绿；四个 profile 汇总表口径与 SCHEMA.md 一致；git 工作区干净且依赖可复现。

---

### Phase F2 — MC × 实盘全量对齐（2–3 天，G1）

**目标**：9,051 笔交易逐笔匹配其开仓前最近 MC 信号，产出可对比的有效性报告。

| 任务 | 关联问题 | 动作 | 产出 | 验收标准 | 状态 |
|---|---|---|---|---|---|
| F2-1 | Q7 | 修复 `mc_trade_full_analysis.py`：删除重复的第二个 `__main__` 块；输入改为直接读取 `all_trades.parquet`（不再依赖根目录 `trades.csv`）；保留 8 大报告模块结构 | 可运行的全量分析脚本 | `python scripts/mc_trade_full_analysis.py` 在仓库根目录直接成功执行 | [ ] |
| F2-2 | Q6 | 抽出共享对齐引擎 `scripts/mc_alignment_core.py`：品种归一化、时间匹配（开仓时刻之前最近一条信号）、置信度分层；两个上层脚本共用该模块 | 共享模块 + 单测 | 两脚本输出同一笔交易的匹配结果完全一致 | [ ] |
| F2-3 | Q11 | 实现品种名归一化映射表（F1-8 草案落地）；无匹配信号的交易归入 `NO_DATA` 单独统计，不混入有效样本 | 映射表 + 对齐明细 | 匹配率可输出；NO_DATA 行有明确计数与原因分布 | [ ] |
| F2-4 | — | 匹配结果增加信号年龄字段 `signal_age_hours`（信号时间 → 开仓时间）；供后续有效性衰减分析 | 明细表新列 | 年龄分布有汇总统计（中位/分位） | [ ] |
| F2-5 | — | 全量运行并产出 8 张汇总：① 置信度分层 × 胜率/PF/总P&L；② 顺信号 vs 逆信号；③ Fib 区表现；④ 品种 × 信号质量；⑤ 持仓时长分桶；⑥ 出场原因（TP/SL/ACTIVE）；⑦ 最长连胜/连败；⑧ 高置信（≥0.55）过滤反事实 P&L | `data/processed/mc/mc_trade_full_report.csv` + `data/processed/mc/summary_*.csv` | 明细行数 = 9,051；8 张汇总均可由明细复算；反事实结果与全量结果并列展示 | [ ] |
| F2-6 | — | 对齐结果质量审计：抽查 20 笔人工复核匹配方向与时间；统计 HIGH/MED/LOW 各档样本量是否足以支撑结论（样本量不足的档位标注"不结论"） | 审计笔记写入报告头部注释 | 抽查一致率 ≥ 95%；小样本档位有明确标注 | [ ] |

**DoD（G1）**：明细覆盖全部 9,051 笔；8 张汇总表生成成功；共享模块有单元测试；报告头部含口径说明（含 ACTIVE 处理规则）。

---

### Phase F3 — 流水线自动化 + 风控规则回测（2–3 天，G2/G3）

**目标**：一条命令重建全部产物；三条风控规则有历史对比数字。

| 任务 | 关联问题 | 动作 | 产出 | 验收标准 | 状态 |
|---|---|---|---|---|---|
| F3-0 | P1/P2 | **规则数据源准备**：① 构建 `config/event_calendar.csv`（日期、事件名、敏感品种、预锁分钟、恢复分钟），样本内日期先人工标注；② 固化 R1 数据口径：R1-L1 使用现有日频数据（`mc_history_long.csv` 的 `results.current_price / p_up / p_down / ann_vol` + 交易按日按组聚合）；③ 评估 L2（M30/H1 高频相关性）所需 OANDA v20 token 与 K 线存储方案，未就绪前 L2 不启动 | `config/event_calendar.csv`、`config/instrument_groups.csv`、数据源说明段（写入 SCHEMA.md） | 样本内高影响日期全部入表；品种组映射覆盖 13 交易品种；L2 可行性结论成文（启动 / 暂缓及理由） | [ ] |
| F3-1 | Q5 | 新增 `scripts/run_pipeline.sh`：交易解析 → 日志解析（含 shadow 对账）→ MC 历史汇总 → 数据集校验 → 信号对齐 → 汇总报告；Python 脚本路径用 `Path(__file__).resolve().parents[1]` 定位，shell 路径相对脚本位置解析；支持 `--start/--end` 日期参数 | 一键入口脚本 | 干净环境下从原始数据一键生成 F1/F2 全部产物；二次运行结果可复现（数值一致） | [ ] |
| F3-2 | — | 周报生成器 `scripts/build_weekly_report.py`：净值/回撤、品种贡献、时段贡献、信号有效性、反事实过滤对比，输出 Markdown + CSV 附表 | `reports/weekly/YYYY-Www.md` | 对 11 月数据跑出一份样例周报；数字与 F2 明细一致 | [ ] |
| F3-3 | P1 | **规则 R1 货币组相关性上限（分两档）**：**R1-L1 日频版（本期交付）**——按 jpy/eur/gbp/commodity/chf 组，基于日频收益与信号概率差计算滚动组内相关（窗口 20 日），阈值 ≥0.75 降仓一半、≥0.85 禁止新开；输出启用前后 P&L/PF/最大回撤对比。**R1-L2 高频版（增强项，前置未满足不启动）**——M30/H1 滚动相关，依赖 F3-0 评估通过的 K 线管道与 OANDA token | `reports/rules/r1_correlation.csv` + 摘要（含 L1/L2 状态标注） | L1：触发次数、拦截笔数、金额影响有记录且可由日频数据复算；L2：仅输出可行性说明，不产生回测数字 | [ ] |
| F3-4 | P2 | **规则 R2 高影响事件期降级评估器（依赖 F3-0 日历）**：按 `event_calendar.csv` 的预锁/恢复窗口模拟仓位倍率（如 CPI/FOMC 前后降半仓），对比事件日与普通日 P&L、胜率、滑点损失 | `reports/rules/r2_event_downgrade.csv` | 覆盖样本内全部已标注高影响日期；事件日 vs 普通日对比表完整；无日历日期不得用推测填充 | [ ] |
| F3-5 | — | 规则 R3 回撤熔断评估器：连续 3 日回撤 >4% 减半仓、单组日亏 >1.5% 冻结的模拟评估 | `reports/rules/r3_drawdown_breaker.csv` | 输出触发时点、模拟权益曲线、对比基准曲线；不依赖外部行情源 | [ ] |
| F3-6 | — | 样本内外切分：样本内 2026-10-22 → 11-30 调参，样本外 12-01 → 至今验证；规则参数不得使用样本外信息拟合 | `reports/rules/validation_split.md` | 每份规则对比表分别给出样本内/样本外两行数字；过拟合规则被标注 | [ ] |

**DoD（G2/G3）**：`run_pipeline.sh` 全流程通过；R1-L1、R2、R3 三份规则对比表齐全（R1-L2 仅可行性结论）；样本外验证结论成文（采纳 / 不采纳 / 继续观察三选一）。

---

### Phase F4 — 最小可视化与服务化（3–5 天，G4）

**目标**：把已有数据变成可直接查看的看板和只读接口，不引入 LLM/向量库。

| 任务 | 动作 | 产出 | 验收标准 | 状态 |
|---|---|---|---|---|
| F4-1 | Streamlit 看板骨架 `app/dashboard.py`：四个页签——概览（净值/回撤曲线）、品种盈亏、时段表现、MC 置信度分层 | 可启动的 dashboard | `./start.sh` 选项 1 能打开页面且四页签有数据 | [ ] |
| F4-2 | 数据读取层：直接读 `data/processed/` parquet/csv，不经过 API 也可运行；列名以 SCHEMA.md 为准 | `app/data_loader.py` | 看板在 F1 清洗版数据上正常渲染 | [ ] |
| F4-3 | API 真实化：替换 `app/api.py` 四个 placeholder，实现 `/api/trades/summary`、`/api/trades/by-instrument`、`/api/mc/signals`、`/api/alignment/report` 只读端点 | 可用 API | `/docs` 可见接口；返回 JSON 与汇总表数字一致 | [ ] |
| F4-4 | 风控规则结果页（**依赖 F3-3 ~ F3-5 产物；未就绪时该页签隐藏或显示占位说明**）：三条规则对比表 + 触发记录查看 | 看板页签 5 | 只读展示 F3 产物，无下单操作入口；F3 未完成时不阻塞前四个核心页签 | [ ] |
| F4-5 | 看板数据层与 API 冒烟测试：`tests/test_api.py` 用 TestClient 覆盖核心端点；`tests/test_dataloader.py` 覆盖 `app/data_loader.py` 读取路径（与 G5 的核心逻辑单测分工：G5 管解析/统计/对齐，F4-5 管展示层） | 测试通过 | `pytest` 全绿；展示层测试不依赖规则回测产物 | [ ] |

**DoD（G4）**：四个核心页签数据完整、API 端点可用、展示层冒烟测试通过；规则页签在 F3 产物就绪后可渲染；页面无任何写入交易/下单功能。

---

### Phase F5 — 远期候选（冻结，本期不启动）

| 候选项 | 启动前提 | 备注 |
|---|---|---|
| `src/embedding.py` 语义检索 | 出现跨日志自然语言检索的真实需求 | 依赖 `requirements-extras.txt` 的向量库 |
| `src/anomaly.py` 异常时段检测 | 日志覆盖补齐（F1-4）且有标注样本 | 先用规则阈值，再考虑模型 |
| `src/llm_analyzer.py` 根因摘要 | 主线报告流程稳定 | 本地 MLX 模型，隐私不出机 |
| `src/search.py` 检索接口 | embedding 完成后 | — |

---

## 5. 数据契约（SCHEMA 草案要点）

> 完整定义写入 `data/processed/SCHEMA.md`（F0-2 产出），本节为草案基线。

### 5.1 `all_trades` 核心字段约定

| 字段 | 类型 | 约定（草案，待 D2 确认） |
|---|---|---|
| `trade_id` | int | 账户内唯一；跨账户可能重复，组合主键为 `(account, trade_id)` |
| `instrument` | str | 下划线格式 `EUR_USD`；对齐 MC 时归一化为 `EURUSD=X` 风格（F1-8/F2-2） |
| `direction` | str | 统一小写 `long` / `short` |
| `units` | int | 按 `account_group` 解释：live_101 = 合约数；shadow_001 = 迷你手；**禁止跨组直接汇总手数** |
| `realized_pl` | float | 以账户记账货币为准；shadow 与 live 分组统计；ACTIVE 行为浮动值，汇总须标注口径 |
| `exit_reason` | str | 枚举：`TP` / `SL` / `ACTIVE`；新增枚举值需先更新 SCHEMA |
| `open_time` / `close_time` | datetime(UTC) | 统一 UTC 存储，展示层再转时区（SGT = UTC+8） |
| `account` / `profile` | str | account 为券商账号；profile 为策略配置编号；一组多号时以 account 为准 |
| `hold_hours` | float | `(close_time - open_time)` 小时；ACTIVE 行可保留至今时长快照 |

### 5.2 派生表口径

- 胜率：仅统计 `exit_reason ∈ {TP, SL}`；ACTIVE 不计入胜负分母。
- 盈亏比（avg_win / avg_loss）：同口径，且按 account_group 分别计算。
- 回撤：区分**已平仓权益曲线**与**含浮动权益曲线**，两口径并列输出。
- MC 信号：一条信号快照覆盖多品种；对齐以"开仓时刻之前、该品种最新一条快照"为准，记录信号年龄。

---

## 6. 工程规范

### 6.1 目录规范（目标态）

```
DeepLogTrace/
├── data/
│   ├── raw/                    # 原始输入（git 忽略大文件）
│   ├── processed/              # 解析/清洗产物；SCHEMA.md 置于此目录
│   └── mc/                     # 对齐明细与汇总（F2 起）
├── reports/
│   ├── weekly/                 # 周报（F3-2）
│   └── rules/                  # 规则回测对比（F3-3 ~ F3-5）
├── scripts/                    # 可执行分析脚本；共享模块命名 *_core.py
├── app/                        # dashboard.py / api.py / data_loader.py
├── tests/                      # pytest 用例 + fixtures/
├── config/                     # settings.py、品种映射与分组表 instrument_groups.csv、事件日历 event_calendar.csv（F3-0）
└── docs/                       # 计划与设计文档
```

### 6.2 运行与依赖

- Python 虚拟环境：`venv/`（已存在）；核心依赖 `requirements.txt`，扩展依赖 `requirements-extras.txt`。
- 脚本一律从仓库根目录运行；内部路径基于脚本文件位置解析，不依赖 shell cwd。
- 产物文件名带日期戳：`name_YYYYMMDD.parquet`；最新副本另存 `name_latest.parquet` 供看板读取。

### 6.3 Git 策略

- 脚本、文档、配置入库；`data/raw`、`data/processed` 大数据产物、`mc_results/`、`venv/` 按 `.gitignore` 排除。
- 提交粒度：一个任务一次提交；信息格式沿用现有风格（`feat:` / `fix:` / `chore:` / `data:`）。
- F1-7 完成前先补齐 ignore 规则，避免大 CSV 入库。

### 6.4 测试要求

- **G5 范围（核心逻辑单测）**：F2 共享对齐引擎、F1 交易统计函数必须有单元测试（样例数据放 `tests/fixtures/`）。
- **F4-5 范围（展示层冒烟）**：`app/data_loader.py` 读取路径与 API 核心端点用 TestClient 覆盖；不重复测试核心业务逻辑。
- 每个阶段 DoD 中的可执行验收项优先写成 pytest 断言。

---

## 7. 决策点登记

| 编号 | 决策内容 | 默认建议 | 结论（填写区） | 决策日期 | 决策人 |
|---|---|---|---|---|---|
| D1 | 主线定为 FX × MC 复盘工作台；通用日志平台能力冻结为 F5 | 采纳建议 | ✅ **采纳：FX × MC 为主线，通用平台冻结至 F5** | 2026-12-14 | 用户 |
| D2 | `realized_pl` 币种/手数口径；ACTIVE 浮动 P&L 是否计入总 P&L | 分组统计；默认总表区分"已平仓"与"含浮动"两行 | ⏳ **待用户提供（阻塞 F0-3 / F1-2）；开发期临时假设见下表，不作为正式口径** | — | — |
| D3 | F2 完成后顺序：先规则回测（F3）还是先看板（F4） | 先 F3 后 F4 | ✅ **穿插推进：F3-1 流水线入口先行，规则回测与看板穿插进行** | 2026-12-14 | 用户 |
| D4 | 老 shadow 日志（`data/raw/gemini_ai/logs/`）是否纳入解析管线 | 先接入 JSONL 状态文件，纯文本日志暂缓 | ✅ **全部接入：JSONL 状态文件 + 纯文本日志均纳入解析（F1-4 / F1-9）** | 2026-12-14 | 用户 |

### D2 临时假设（未经确认，仅保证开发期代码可运行；F0-3 确认后必须替换为正式口径）

| 编号 | 临时假设 | 影响范围 | 确认方式 |
|---|---|---|---|
| A1 | `realized_pl` 按账户记账货币金额处理（疑似 USD），不与点数 `pips` 混用 | 汇总表、反事实 P&L | 对照券商账户账单币种 |
| A2 | 101 系列账户 `units=10000` 为合约单位（**约数、未验证**：OANDA 口径下大致对应 0.1 标准手量级，仅作开发期占位，不得写入口径结论），按组内汇总，不与 001 组相加 | F1-2 清洗、仓位分析 | 券商合约规格表 |
| A3 | 001 系列 shadow 账户 `units=4` 为模拟迷你单位，仅用于信号影子跟踪，不参与资金 P&L 对比 | 账户分组 `account_group` | 策略 shadow 配置说明 |
| A4 | ACTIVE 行：浮动 P&L 单独列 `floating_pl`；汇总同时输出"已平仓合计"与"含浮动合计"两行，不合并为单一总 P&L | 全部汇总表表头 | 用户确认后写入 SCHEMA.md |

> 阻塞任务在 §8 对应条目标记 `[!]`，并在此登记依赖的决策编号。当前阻塞：**F0-3、F1-2（依赖 D2）**；其余任务可先行。

---

## 8. 任务总清单（进度勾选区）

### F0 定位与口径决策
- [ ] F0-1 主线定位确认与文档更新
- [ ] F0-2 `data/processed/SCHEMA.md` 初稿
- [ ] F0-3 P&L / 手数 / ACTIVE 口径确认
- [ ] F0-4 §7 决策表填写完毕

### F1 数据底座止血
- [ ] F1-1 修复连败统计 bug（Q1）
- [!] F1-2 账户分组与 ACTIVE 口径清洗（Q2/Q10，阻塞于 D2）
- [ ] F1-3 回撤双口径输出（Q3）
- [ ] F1-4 老日志 + shadow 日志全量接入（Q4/D4）
- [ ] F1-5 `validate_dataset.py` 质量校验（F1-5）
- [ ] F1-6 依赖拆分（Q8）
- [ ] F1-7 产物归位 + git 整理 + 依赖锁定（Q9）
- [ ] F1-8 品种名归一化草案（Q11 预备）
- [ ] F1-9 shadow 产物对账摘要（D4）

### F2 MC × 实盘全量对齐
- [ ] F2-1 修复 `mc_trade_full_analysis.py`（Q7）
- [ ] F2-2 抽出共享对齐引擎 `mc_alignment_core.py`（Q6）
- [ ] F2-3 品种归一化映射落地 + NO_DATA 归类（Q11）
- [ ] F2-4 信号年龄字段
- [ ] F2-5 全量运行 + 8 张汇总表（G1）
- [ ] F2-6 匹配质量抽查审计

### F3 流水线自动化 + 规则回测（D3：F3-1 先行，与 F4 穿插）
- [ ] F3-0 规则数据源准备：事件日历 CSV、品种分组表、R1-L2 可行性评估（P1/P2）
- [ ] F3-1 `run_pipeline.sh` 一键管线（含 shadow 对账，G2）
- [ ] F3-2 周报生成器
- [ ] F3-3 R1-L1 日频相关性规则评估；L2 高频版仅出可行性结论（P1）
- [ ] F3-4 R2 事件期降级规则评估（依赖 F3-0 日历，P2）
- [ ] F3-5 R3 回撤熔断规则评估
- [ ] F3-6 样本内外切分验证（G3）

### F4 最小可视化与服务化（D3：与 F3 穿插；核心页签不依赖规则产物）
- [ ] F4-1 Streamlit 四个核心页签骨架（G4）
- [ ] F4-2 看板数据读取层
- [ ] F4-3 API 四个只读真实端点
- [ ] F4-4 规则结果展示页（依赖 F3-3 ~ F3-5 产物）
- [ ] F4-5 展示层冒烟测试：数据层 + API（与 G5 分工）

### F5 远期候选（冻结，不勾选启动）
- [ ] embedding / anomaly / search / llm_analyzer（待启动前提满足后重估）

**总体进度：** F0 `0/4` · F1 `0/9`（F1-2 阻塞于 D2）· F2 `0/6` · F3 `0/7` · F4 `0/5` · F5 冻结

---

## 9. 变更记录

| 版本 | 日期 | 变更内容 | 作者 |
|---|---|---|---|
| v1.0 | 2026-12-14 | 初版：基于仓库实际产物盘点（§2）形成 F0–F5 计划、问题清单 Q1–Q11、决策点 D1–D4 | — |
| v1.1 | 2026-12-14 | 决策回填：D1=FX×MC 主线；D3=F3-1 先行、F3/F4 穿插；D4=shadow 日志全部接入；D2 待用户确认并登记临时假设 A1–A4；新增 F1-9 shadow 对账任务；F1-2 标记阻塞 | — |
| v1.2 | 2026-12-14 | 与英文版同步修订：① F4 前置条件改为 F2（核心页签）+ F3（规则页签），新增执行顺序段；② 新增 F3-0 数据源任务（事件日历 + 品种分组 + R1-L2 可行性评估）；③ F3-3 改写为 R1-L1 日频版（本期交付）+ R1-L2 高频版（前置未满足不启动）；④ F3-4 明确依赖 F3-0 日历；⑤ G5 与 F4-5 测试分工写明；⑥ F4-4 标注对 F3-3~F3-5 的依赖；⑦ 修正 `compare_live_backtest.py` 备注；⑧ A2 假设标注"约数、未验证"；⑨ F1-8 增加品种组归属字段 | — |

---

> **下一步执行约定**：按 F0 → F1 → F2 顺序推进；每个任务完成后在 §8 勾选并在 §9 追加变更记录；遇到决策阻塞先填 §7 再继续编码。
