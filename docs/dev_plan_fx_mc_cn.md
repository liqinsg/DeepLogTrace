# DeepLogTrace — FX × MC 复盘工作台开发计划（中文版）

> **状态：执行中 v1.7（2026-12-14）— D2 已关闭；F0-1~F0-4、F1-1/F1-2/F1-4/F1-5/F1-6/F1-7/F1-8/F1-9、F2-1~F2-6、F3-0/F3-1/F3-2/F3-3/F3-5/F3-6、F4-1~F4-5 完成；F1-3（权益百分比待资金曲线）、F3-4（R2 待外部事件日历源）局部阻塞**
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
| D2 | `data/processed/ai_training_cnn/all_trades.parquet` | **9,051 笔 × 27 列 v2**；2026-10-22 → 2026-12-03 | `scripts/analyze_trades.py` | ✅ 闭合口径已清洗（F1-2） |
| D3 | `data/processed/ai_training_cnn/all_trades.csv` | 同上 CSV 版 | 同上 | ✅ |
| D4 | `data/processed/ai_training_cnn/logs_all.parquet` | 9,577 条；**仅覆盖 2026-11-16 → 11-27** | `scripts/parse_logs_v2.py` | 🟡 覆盖有缺口（老 fx_bot 日志排查见 F1-4） |
| D5 | `data/processed/ai_training_cnn/logs_all.csv` | 2.9 MB | 同上 | 🟡 |
| D6 | `data/processed/mc/mc_analysis_report.csv` | **3,770 条信号 × 20 列，30 品种**；2026-09-13 → 12-04（F1-7 由根目录归位） | `scripts/analyze_mc_history.py` | ✅ 可用 |
| D7 | `data/processed/mc/mc_analysis_highconf.csv` | 1,653 条高置信信号（≥ τ=0.55） | 同上派生 | ✅ |
| D8 | `mc_results/` → `../fx_monte_carlo/mc_results/` | 159 个 `mc_D_all_pairs_*.json` + `audit/` 审计报告（md/json） | 外部仓库每日产出 | ✅ 符号链接消费（gitignore 排除） |
| D9 | `data/processed/mc/mc_trade_alignment_result.legacy_debug6rows.csv` | 6 笔调试样本归档；9,051 行正式件为 `mc_trade_full_report.csv` | `scripts/mc_trade_alignment.py` | ✅ 已归档（F1-7） |
| D10 | `data/raw/gemini_ai/logs/` | shadow JSONL / JSON 快照 / 纯文本日志（41 个源文件入对账表） | `scripts/parse_shadow_logs.py` | ✅ F1-4/F1-9 接入对账 |
| D11 | `data/processed/shadow/` | `shadow_events.parquet/.csv` 9,532 行；`reconciliation.csv`（41 文件逐行对账）；`parse_report.csv` 三类汇总；`README.md` 口径说明 | `scripts/parse_shadow_logs.py` | ✅ F1-4/F1-9 |
| D12 | `data/processed/rules/` | R1-L1 方向/置信过滤 102 行表 + R3 熔断 12 行表 + 触发日志 549 条 + R1-L2 可行性/R2 降级书面文档 | `build_rules_direction_filter.py` / `build_rules_drawdown_breaker.py` | ✅ F3-3/F3-5/F3-0/F3-4 |
| D13 | `reports/weekly/2026-W48.md` + `_appendix.csv` | 最新完整交易周（UTC 11-23 → 11-29）闭合 n=394、胜率 54.57%、closed_pl 508.96 SGD（有限参考档） | `scripts/build_weekly_report.py` | ✅ F3-2 |

### 2.2 关键指标基线（`all_trades.parquet`，9,051 笔）

**总体**

| 指标 | 值 | 备注 |
|---|---|---|
| 交易笔数 | 9,051 | TP 5,109 · SL 2,500 · **ACTIVE 1,442（未平仓，P&L 为浮动值）** |
| 方向分布 | short 8,632 / long 419 | 高度偏空，待解释策略逻辑 |
| 品种数 | 13 | 与 MC 信号覆盖的 30 个品种不对齐，待核对 |
| 合计 realized_pl（含浮动描述性） | +53,778.11 SGD | **主口径为闭合 `closed_pl` +51,865.54；ACTIVE 浮动 `floating_pl` +1,912.58 单列，不计入合计与胜率（D2 已确认）** |
| 正式胜率（闭合 TP/SL 口径） | 67.76%（5,156 / 7,609；分 profile 67.69/67.76/67.50/68.10） | `win_rate_closed_pct` 仅统计 7,609 笔闭合交易；1,442 笔 ACTIVE 不进胜负分母（F1-2 落地） |
| 含 ACTIVE 的描述性胜率（旧口径，仅供回溯） | 66.7% | wins 6,033 / losses 3,018：旧 `is_profit/is_loss` 按 pl 正负把 ACTIVE 浮动计入；不再用于正式结论 |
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
| Q1 | ~~`analyze_trades.py:96` 连败序列计算错误，`max_loss_streak` 恒为 0~~ **✅ 已修（F1-1，2026-12-14）**：四个 profile 连败 28/34/38/30，独立复算一致 | 风控指标失真（已消除） | F1 ✅ |
| Q2 | ~~两套账户口径混表：`101-…`（8,482 笔，主力 units=10,000 SGD）与 `001-…`（569 笔，units 1/2/4/1,000 小额真仓）~~ **🟡 缓解（F1-2，2026-12-14）**：`account_group` 分组落地，`account_group_summary.csv` 分列展示，书面声明两组 P&L 禁止直接相加；残余：units 手数变体分布待账单复核 | 汇总 P&L 不可跨组相加对比（已写入口径） | F1 🟡 |
| Q3 | `max_drawdown` 仅金额、无百分比口径；未区分已平仓回撤与含浮动回撤 | 回撤无法跨账户比较 | F1/F3 |
| Q4 | `parse_report.csv` 中大量老 `fx_bot_*.log` `parsed_lines=0`；`logs_all` 时间线断裂（仅 12 天） | 日志侧时间覆盖不足 | F1 |
| Q5 | 脚本使用相对路径、依赖当前工作目录；无统一入口 | 无法一键复现 | F3 |
| Q6 | ~~对齐逻辑在 `mc_trade_alignment.py` 与 `mc_trade_full_analysis.py` 两处重复实现~~ **✅ 已修（F2-2，2026-12-14）**：统一为 `mc_alignment_core.py`，两脚本 9,051 行逐列零差异，附 6 个单测 | 口径漂移风险（已消除） | F2 ✅ |
| Q7 | ~~`mc_trade_full_analysis.py` 双 `__main__` 块、依赖缺失文件，当前执行必失败~~ **✅ 已修（F2-1，2026-12-14）**：直接读取 `all_trades.parquet`，根目录运行 exit 0，明细 9,051 行 + 汇总齐备 | 全量对齐报告缺失（已消除） | F2 ✅ |
| Q8 | 重依赖未使用且未拆分，环境安装重、复现慢 | 工程效率 | F1 |
| Q9 | 最新脚本未提交 git；无依赖锁定；产物与源码混放仓库根目录 | 版本不可追溯 | F1 |
| Q10 | ~~1,442 笔 ACTIVE 交易的浮动 P&L 混入合计与胜率上下文~~ **✅ 已修（F1-2，2026-12-14）**：正式口径以 TP/SL 闭合 `closed_pl`（51,865.54 SGD）为准；`floating_pl`（1,912.58 SGD）单列，不计入合计与胜率分母；回测仅用闭合样本 | 指标口径已明确并落地（闭合/浮动分列） | F1 ✅ |
| Q11 | ~~交易品种 13 个 vs MC 信号 30 个品种，名称归一化规则未定（`EUR_USD` ↔ `EURUSD=X`）~~ **✅ 已修（F1-8/F2-3，2026-12-14）**：`config/instrument_map.csv` 覆盖 30 品种并标注五组；实际匹配率 100%（9,051/9,051 MATCHED） | 对齐匹配率受限（已消除） | F2 ✅ |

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
| F0-1 | 确认主线定位（D1），更新 roadmap 增补 Phase 0 章节；README"下一步"段落对齐实际进展 | `README.md` v0.3.0、`docs/tech_roadmap_cn.md` v0.1.1、最新英文 roadmap 对等同步 | 文档不再指向空 `src/ingestion.py` 作为下一步；真实脚本/产物清单与 D2 口径四条成文 | [x] |
| F0-2 | 编写数据契约草案 `SCHEMA.md`：逐字段定义类型、单位、币种、时区、账户分组 | `docs/SCHEMA.md`（v0.3；规范路径定稿于 `docs/`，不再使用旧 `data/processed/` 路径） | 覆盖 v2 明细全部字段；两套账户分组规则成文 | [x] |
| F0-3 | 口径确认（D2）：`realized_pl` 币种与手数定义；`units=4` 与 `units=10000` 含义；ACTIVE 持仓处理规则 | `docs/SCHEMA.md` §5 正式口径表 | 四项均有书面结论（SGD 金额 / 10,000 SGD 规模 / 真金小额仓 / 浮动不计入合计） | [x] |
| F0-4 | 登记决策点 D1–D4 的结论（§7 表格填写） | 本文档 §7 | 四条决策均有结论与日期（D2 已于 2026-12-14 关闭） | [x] |

**DoD**：`SCHEMA.md` v0.2 成文；已确认决策在 §7 回填；D2 四项结论正式写入 SCHEMA §5。剩余 F0 项：F0-1 路线图/README 对齐；F0-2 路径归并随 F1-7。

---

### Phase F1 — 数据底座止血（1–2 天）

**目标**：现有数据产物干净、可校验、可复现，堵住已知 bug。

| 任务 | 关联问题 | 动作 | 产出 | 验收标准 | 状态 |
|---|---|---|---|---|---|
| F1-1 | Q1 | 重写连败/连胜序列统计：按时间排序后逐笔累计正负段，修正 `max_loss_streak` | 修正后的 `analyze_trades.py` | 连败 28/34/38/30；独立复算一致；最长连败 profile3 38 笔（日元系 SL，10/30→11/02，合计 -2,236.99） | [x] |
| F1-2 | Q2/Q10 | 交易表增加账户分组字段 `account_group`（`live_101` / `live_small_001`，后者为真金小额仓）；汇总默认区分两组，跨组合计带口径说明；ACTIVE 单列 `is_active`、`closed_pl`、`floating_pl`，浮动不计入合计与胜率分母 | `all_trades.parquet` v2 + `performance_summary.csv` v2 + `account_group_summary.csv` | 校验器识别 ungrouped 行并核对 `closed_pl+floating_pl≈realized_pl`；汇总列名区分 `*_closed` 与浮动列；实测闭合 51,865.54 + 浮动 1,912.58 | [x] |
| F1-3 | Q3 | 回撤输出双口径：金额（SGD）与百分比；区分平仓口径/含浮动口径 | `performance_summary.csv` v2（`max_drawdown_closed` / `max_drawdown_incl_floating` / `dd_pct_of_gross_profit`） | 同一 profile 闭合金额与含浮动金额并列；百分比当前为"占闭合毛利比例"近似口径，权益百分比待资金曲线接入后替换 | [!] |
| F1-4 | Q4/D4 | 补齐解析覆盖：① 排查老 `fx_bot_*.log` 解析为 0 的原因（实证：目录错指 + 管道格式正则未命中为主因，5 个空文件为次因）；② **接入 `data/raw/gemini_ai/logs/` 全部 shadow JSONL 与纯文本日志（D4 已确认：全部接入）** | `scripts/parse_shadow_logs.py`；`data/processed/shadow/shadow_events.parquet/.csv`、`reconciliation.csv`、`parse_report.csv`、`README.md` | JSONL 26 文件 3,346 行 100% 对账；快照 4/4；文本 10 文件 655,584 物理行命中 6,182，未达 90% 阈值的大运行日志按原因分桶如实登记（不硬凑） | [x] |
| F1-5 | — | 新增 `scripts/validate_dataset.py`：校验必填列、P&L 数值合法、时间范围与枚举值；`(account, trade_id)` 重复与 SL/TP 价缺失按 WARN 告警；FAIL 以非零码退出 | 校验脚本 + `data/processed/validation_report.json` | 当前数据 0 FAIL / 6 WARN、exit 0；注入脏数据后 3 项 FAIL、exit 1，临时文件已清理 | [x] |
| F1-6 | Q8 | 依赖拆分：核心实测 import 集（numpy/pandas/pyarrow）保留 `requirements.txt`；未使用重型依赖（torch/sentence-transformers/sklearn/mlx/chromadb/fastapi/streamlit 等）移入 `requirements-extras.txt` 并注明模块映射；`requirements-lock.txt` 为 venv 全量快照 | `requirements.txt`、`requirements-extras.txt`、`requirements-lock.txt` | 核心集实测 import 通过；验证链六步 + 单测在拆分后全绿 | [x] |
| F1-7 | Q9 | 根目录散落 MC CSV 归位 `data/processed/mc/`（旧 6 行调试件归档保留）；`.gitignore` 定稿（`data/`、`venv/`、`*.parquet`、`*.csv`、`mc_results/`、`.env` 等）；路径引用同步修正；`pip freeze` 锁定；显式路径提交清理 commit（不含数据产物） | 规范目录结构 + 清理提交 `d88a159` / `1508235`；本轮集成提交补齐其余脚本/文档 | 数据产物按 ignore 规则排除；代码与小文档入库；新人可按 README 用核心依赖重建 | [x] |
| F1-8 | — | 为 F2 准备品种名归一化规则草案（`EUR_USD` / `EURUSD=X` / `EURUSD` 映射表），并为每个品种标注 `currency_group`（jpy/eur/gbp/commodity/chf），供 F3-3 分组使用 | `config/instrument_map.csv`（30 行）+ `docs/SCHEMA.md` §3 品种节；生成脚本 `build_instrument_map.py` | 13 交易品种 + MC 30 品种全覆盖；每品种有组归属（jpy 7 / eur 6 / gbp 5 / chf 4 / commodity 8） | [x] |
| F1-9 | D4 | shadow 日志产物对账：按文件类型（JSONL 交易状态 / JSON 快照 / 纯文本 log）分组统计解析行数；未解析文件单列原因，禁止静默丢弃；产物落 `data/processed/shadow/` | `data/processed/shadow/reconciliation.csv`（41 文件逐行对账）+ `parse_report.csv`（三类汇总）+ `README.md` | 每类有源文件数与产出记录数对账；0 字节文件、坏行、未命中正则行均带原因列；无静默丢弃 | [x] |

**DoD**：`validate_dataset.py` 全绿；四个 profile 汇总表口径与 SCHEMA.md 一致；git 工作区干净且依赖可复现。

---

### Phase F2 — MC × 实盘全量对齐（2–3 天，G1）

**目标**：9,051 笔交易逐笔匹配其开仓前最近 MC 信号，产出可对比的有效性报告。

| 任务 | 关联问题 | 动作 | 产出 | 验收标准 | 状态 |
|---|---|---|---|---|---|
| F2-1 | Q7 | 修复 `mc_trade_full_analysis.py`：删除重复的第二个 `__main__` 块；输入改为直接读取 `all_trades.parquet`（不再依赖根目录 `trades.csv`）；保留 8 大报告模块结构 | 可运行的全量分析脚本 + `data/processed/mc/` 明细与 6 张汇总表 + 反事实/回撤 JSON | `python scripts/mc_trade_full_analysis.py` 根目录直接成功（exit 0）；9,051 笔全部 MATCHED | [x] |
| F2-2 | Q6 | 抽出共享对齐引擎 `scripts/mc_alignment_core.py`：品种归一化、时间匹配（开仓时刻之前最近一条信号）、置信度分层；两个上层脚本共用该模块 | 共享模块 + `tests/test_mc_alignment_core.py`（6 用例全过） | 两脚本 9,051 行逐列比对零差异 | [x] |
| F2-3 | Q11 | 实现品种名归一化映射表（F1-8 草案落地）；无匹配信号的交易归入 `NO_DATA` 单独统计，不混入有效样本 | `config/instrument_map.csv` + 对齐明细含 `currency_group`；`summary_match_status.csv`、`summary_pair_coverage.csv` | 匹配率 100%（9,051/9,051 MATCHED）；NO_PAIR/NO_PRIOR 计数为 0，原因：13 品种全部在 MC 30 集合内且前置信号充足 | [x] |
| F2-4 | — | 匹配结果增加信号年龄字段 `signal_age_hours`（信号时间 → 开仓时间）；供后续有效性衰减分析 | 明细表新列 + `summary_signal_age.csv` | 总体中位 8.28h（Q25 3.99 / Q75 14.29 / 最大 71.53），分档年龄并列 | [x] |
| F2-5 | — | 全量运行并产出 8 张汇总：① 置信度分层 × 胜率/PF/总P&L；② 顺信号 vs 逆信号；③ Fib 区表现；④ 品种 × 信号质量；⑤ 持仓时长分桶；⑥ 出场原因（TP/SL/ACTIVE）；⑦ 最长连胜/连败；⑧ 高置信（≥0.55）过滤反事实 P&L | `mc_trade_full_report.csv` + 12 张 `summary_*.csv` + `summary_counterfactual.json` + `verify_alignment_summaries.py` | 明细 9,051 行；复算校验 7 项全过（exit 0）；反事实子集 3,479 笔 / +28,927.70 与全量并列 | [x] |
| F2-6 | — | 对齐结果质量审计：抽查 20 笔人工复核匹配方向与时间；统计 HIGH/MED/LOW 各档样本量是否足以支撑结论（样本量不足的档位标注"不结论"） | `audit_alignment.py` + `audit_sample.csv` + `AUDIT.md`（口径说明另见 `data/processed/mc/README.md`） | 抽样 20/20 规则一致（100% ≥ 95%）；HIGH/MED 可结论，LOW 有限参考，F618（21 笔）不结论 | [x] |

**DoD（G1）**：明细覆盖全部 9,051 笔；8 张汇总表生成成功；共享模块有单元测试；报告头部含口径说明（含 ACTIVE 处理规则）。

---

### Phase F3 — 流水线自动化 + 风控规则回测（2–3 天，G2/G3）

**目标**：一条命令重建全部产物；三条风控规则有历史对比数字。

| 任务 | 关联问题 | 动作 | 产出 | 验收标准 | 状态 |
|---|---|---|---|---|---|
| F3-0 | P1/P2 | **规则数据源准备**：① `config/event_calendar.csv` 仅落字段 schema + `placeholder_no_source` 示例行（无外部源，不编造事件日期）；② `config/instrument_groups.csv` 由 `instrument_map.csv` 派生五组（笔数合计 9,051）；③ R1-L2 可行性书面结论 `data/processed/rules/r1_l2_feasibility.md`（缺 OANDA v20 token、M30/H1 K 线管道、`.env`，本期不出回测数字） | `config/event_calendar.csv` + `event_calendar.README.md`、`config/instrument_groups.csv`、`r1_l2_feasibility.md` | 品种组映射覆盖 13 交易品种；L2 可行性与前置条件成文；日历缺源降级方案成文 | [x] |
| F3-1 | Q5 | `scripts/run_pipeline.sh`：`set -euo pipefail`、脚本相对根定位、`venv/bin/python`；串起交易解析 → 校验 → 品种映射 → 全量对齐 → 复算校验 → 审计 → shadow 对账（存在性守卫）→ 三个规则脚本；失败非零退出；`--start/--end` 为预留参数（当前解析脚本不接受日期过滤，注释如实说明） | 一键入口脚本（`chmod 755`）；实跑 exit 0 | 全链复现：六步验证链全绿、shadow 对账执行、规则三步产出；单测 6/6 | [x] |
| F3-2 | — | 周报生成器 `scripts/build_weekly_report.py`：自动取最新完整交易周；闭合 P&L（浮动单列）、品种 Top/Bot、时段、置信档、反事实高置信子集对比，输出 Markdown + CSV 附表；不编造净值曲线 | `reports/weekly/2026-W48.md` + `2026-W48_appendix.csv` | 样例周报生成 exit 0；本周 n=394、胜率 54.57%、closed_pl=508.96 SGD（有限参考档）；数字由明细复算自检通过 | [x] |
| F3-3 | P1 | **R1-L1 本期交付＝闭合样本 MC 日频方向/置信过滤规则对比**（在原滚动相关性口径基础上，以现有闭合明细可复算部分先行交付）：维度＝同向/逆向、HIGH/MEDIUM/LOW 档、`mc_verdict`、币种组、高置信（≥0.55）开关、组合条件；每组 n、胜率、闭合 P&L、PF、资格档（n≥1000 可结论 / 300–999 有限参考 / <300 不结论），附剔除对照行。滚动组内相关性（20 日窗口、≥0.75 减半/≥0.85 冻结）随 R1-L2 前置数据齐备后再补；R1-L2 高频版仅可行性文档 | `data/processed/rules/r1_direction_filter.csv`（102 行）+ `r1_direction_filter_summary.md` + `r1_l2_feasibility.md` | 闭合 n=7,609、closed_pl=51,865.54 SGD（复算差值 +0.0000）；live_101 n=7,333/PF 1.6196 可结论；live_small_001 n=276 不结论；L2 无回测数字 | [x] |
| F3-4 | P2 | **R2 高影响事件期降级：降级为书面规则 + 字段预留**。无外部经济日历 feed、无 `.env`/token，本期不模拟事件日 P&L、不编造滑点；手册含预锁/恢复倍率表（0.0/0.5/1.0）与预留字段，未来由 `status=active` 日历行驱动 | `data/processed/rules/r2_event_downgrade.md`；`config/event_calendar.csv` schema 占位 | 规则手册与字段预留成文；明确休眠状态；待日历数据源接入后再产出对比表 | [!] |
| F3-5 | — | R3 回撤熔断评估器（闭合 P&L 序列层面反事实缩放，无外部行情）：R3-a 连亏 N 笔减半（N=3/5）、R3-b 回撤超毛盈利 5%/10% 减半、R3-c 币种组连亏 3 笔冻结；按 `(account_group, profile)` 子序列模拟，不交错拼接；倍数只缩放历史 P&L | `data/processed/rules/r3_drawdown_breaker.csv`（12 行）+ `r3_trigger_log.csv`（549 条）+ `r3_drawdown_breaker_summary.md` | 基线 live_101 最大回撤 3,811.49 SGD、最长连亏 110；变体触发次数/回撤压缩成文；摘要声明 ΔP&L 为机械压缩值、非收益预期；无权益净值曲线（F1-3 阻塞保留） | [x] |
| F3-6 | — | 样本内外切分：样本内 2026-10-22 → 11-30 调参，样本外 12-01 → 至今验证；规则参数不得使用样本外信息拟合 | `reports/rules/validation_split.md` + `data/processed/rules/validation_split.csv`（228 行）+ `scripts/build_validation_split.py`（接入 `run_pipeline.sh` ⑧f） | 每份规则对比表分别给出样本内/样本外两行数字；过拟合规则被标注 | [x] |

**DoD（G2/G3）**：`run_pipeline.sh` 全流程通过；R1-L1、R2、R3 三份规则对比表齐全（R1-L2 仅可行性结论）；样本外验证结论成文（采纳 / 不采纳 / 继续观察三选一）。

---

### Phase F4 — 最小可视化与服务化（3–5 天，G4）

**目标**：把已有数据变成可直接查看的看板和只读接口，不引入 LLM/向量库。

| 任务 | 动作 | 产出 | 验收标准 | 状态 |
|---|---|---|---|---|
| F4-1 | Streamlit 看板骨架 `app/dashboard.py`：四个页签——概览（净值/回撤曲线）、品种盈亏、时段表现、MC 置信度分层 | 可启动的 dashboard | `./start.sh` 选项 1 能打开页面且四页签有数据 | [x] |
| F4-2 | 数据读取层：直接读 `data/processed/` parquet/csv，不经过 API 也可运行；列名以 SCHEMA.md 为准 | `app/data_loader.py` | 看板在 F1 清洗版数据上正常渲染 | [x] |
| F4-3 | API 真实化：替换 `app/api.py` 四个 placeholder，实现 `/api/trades/summary`、`/api/trades/by-instrument`、`/api/mc/signals`、`/api/alignment/report` 只读端点 | 可用 API | `/docs` 可见接口；返回 JSON 与汇总表数字一致 | [x] |
| F4-4 | 风控规则结果页（**依赖 F3-3 ~ F3-5 产物；未就绪时该页签隐藏或显示占位说明**）：三条规则对比表 + 触发记录查看 | 看板页签 5 | 只读展示 F3 产物，无下单操作入口；F3 未完成时不阻塞前四个核心页签 | [x] |
| F4-5 | 看板数据层与 API 冒烟测试：`tests/test_api.py` 用 TestClient 覆盖核心端点；`tests/test_dataloader.py` 覆盖 `app/data_loader.py` 读取路径（与 G5 的核心逻辑单测分工：G5 管解析/统计/对齐，F4-5 管展示层） | 测试通过 | `pytest` 全绿；展示层测试不依赖规则回测产物 | [x] |

> **F4 完成记录（2026-12-14）**：
> - F4-1：`app/dashboard.py` 六页签（① 概览 / ② 品种盈亏 / ③ 时段表现 / ④ MC 置信度分层 / ⑤ 规则结果 / ⑥ 赢面×仓位）；Streamlit AppTest 无头复验 **exception count = 0**；概览指标＝闭合 711 / 胜率 66.81% / closed_pl 4,649.44 / floating 65.75 / 总行数 845。概览曲线按 `close_time` 聚合取末值修复重复标签 reindex 错误。
> - F4-2：`app/data_loader.py` 只读数据层；复算与管线自检一致（845/711/475/4,649.44）；缺文件返回空 DF + stderr 告警，不抛异常。
> - F4-3：`app/api.py` 四只读端点（`/health`、`/api/trades/summary`、`/api/trades/by-instrument`、`/api/mc/signals`、`/api/alignment/report`）自测通过；`/api/trades/summary` 缺数据时 503 兜底。
> - F4-4：规则页签只读加载 6 张 F3 产物表（R1-L1 102 行 / R1-L2 43 行 / R1-L1×R1-L2 42 行 / R3 12 行 / 仓位 8 行 / 样本内外切分 228 行），无任何下单入口。
> - F4-5：`tests/test_dataloader.py` 7/7、`tests/test_api.py` 5/5 通过（Python `assert` 直跑，兼容 pytest 发现）。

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

| 字段 | 类型 | 约定（D2 后正式口径，见 `docs/SCHEMA.md` §5） |
|---|---|---|
| `trade_id` | int | 账户内唯一；跨账户可能重复，组合主键为 `(account, trade_id)` |
| `instrument` | str | 下划线格式 `EUR_USD`；对齐 MC 时归一化为 `EURUSD=X` 风格（F1-8/F2-2） |
| `direction` | str | 统一小写 `long` / `short` |
| `units` | int | OANDA 手数，1 unit ≈ 1 SGD；`live_101` 主力 10,000 SGD（另有 2,500/5,000 变体）；`live_small_001` 混合 1/2/4/1,000；**禁止跨组汇总手数与 P&L** |
| `realized_pl` | float | SGD 记账金额（TP/SL 行 = `closed_pl`；ACTIVE 行 = `floating_pl`）；正式汇总以 `closed_pl` 为主，浮动单列、不计入合计与胜率；两组分别统计 |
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
| D2 | `realized_pl` 币种/手数口径；ACTIVE 浮动 P&L 是否计入总 P&L | 分组统计；默认总表区分"已平仓"与"含浮动"两行 | ✅ **已确认（2026-12-14，用户答复，口径写入 `docs/SCHEMA.md` §5）**：① `realized_pl` 为 SGD 金额，OANDA 1 unit ≈ 1 SGD；② 101 组 units=10,000 即 10,000 SGD 仓位规模；③ 001 组 units=4 为**真金小额仓**（非模拟/shadow），两组规模差约三个数量级，P&L 不跨组相加；④ ACTIVE 浮动 P&L **不计入**离线平台总 P&L 与胜率分母，单列 `floating_pl`，风控回测只用 TP/SL 闭合样本 | 2026-12-14 | 用户 |
| D3 | F2 完成后顺序：先规则回测（F3）还是先看板（F4） | 先 F3 后 F4 | ✅ **穿插推进：F3-1 流水线入口先行，规则回测与看板穿插进行** | 2026-12-14 | 用户 |
| D4 | 老 shadow 日志（`data/raw/gemini_ai/logs/`）是否纳入解析管线 | 先接入 JSONL 状态文件，纯文本日志暂缓 | ✅ **全部接入：JSONL 状态文件 + 纯文本日志均纳入解析（F1-4 / F1-9）** | 2026-12-14 | 用户 |

### D2 正式口径（2026-12-14 用户确认，替换原临时假设 A1–A4；定义见 `docs/SCHEMA.md` §5）

| 编号 | 正式结论 | 落地位置 |
|---|---|---|
| D2-1 | `realized_pl` = SGD 金额；OANDA 1 unit ≈ 1 SGD；不与 `pips` 混用 | `all_trades.parquet`、全部汇总表 |
| D2-2 | 101 组 `units=10000` = 10,000 SGD 仓位规模（含 2,500/5,000 等手数变体） | `units` 列；`account_group_summary.csv` |
| D2-3 | 001 组为 **live_small_001 真金小额仓**（units 1/2/4/1,000 混合），非模拟仓；与 101 组 P&L 禁止直接相加 | `account_group` 字段；分组汇总分列展示 |
| D2-4 | ACTIVE 浮动不计入总 P&L 与胜率分母：`closed_pl`（TP/SL 闭合，合计 51,865.54 SGD）为正式口径；`floating_pl`（1,912.58 SGD）单列描述；回测仅用闭合样本 | `closed_pl` / `floating_pl` / `is_active`；校验器勾稽差 >1 SGD 判 FAIL |

> D2 已关闭：**F0-3、F1-2 解除阻塞并完成**。后续仅余口径增强项：权益回撤百分比需资金曲线（F1-3 后续）；564 行 SL/TP 价缺失待排查。

---

## 8. 任务总清单（进度勾选区）

### F0 定位与口径决策
- [x] F0-1 主线定位确认与文档更新（README v0.3.0 按 FX×MC 主线重写；`tech_roadmap_cn.md` 增 Phase 0 现状节；最新英文 roadmap 对等同步；`src/ingestion.py` 不再列为下一步）
- [x] F0-2 `SCHEMA.md` 数据契约（定稿于 `docs/SCHEMA.md` v0.3；字段定义 + 账户分组规则成文；规范路径随 F1-7 统一为 `docs/`）
- [x] F0-3 P&L / 手数 / ACTIVE 口径确认（D2 四项结论写入 SCHEMA §5）
- [x] F0-4 §7 决策表填写完毕（D1–D4 均有结论与日期）

### F1 数据底座止血
- [x] F1-1 修复连败统计 bug（Q1）— 连败 28/34/38/30，独立复算一致；最长连败 profile3 38 笔（日元系 SL 集中，10/30→11/02，合计 -2,236.99）
- [x] F1-2 账户分组与 ACTIVE 口径清洗（Q2/Q10；闭合 51,865.54 + 浮动 1,912.58 SGD；校验器勾稽）
- [!] F1-3 回撤双口径输出（Q3；闭合金额 + 含浮动金额 + 占毛利百分比已交付；权益百分比待资金曲线）
- [x] F1-4 老日志排查 + shadow 日志全量接入（Q4/D4；`parse_shadow_logs.py`；9,532 行事件；41 文件对账；老 fx_bot 0 行根因＝目录错指 + 管道正则未命中，5 空文件为次因）
- [x] F1-5 `validate_dataset.py` 质量校验（当前 0 FAIL / 6 WARN；脏数据注入验证 3 FAIL / exit 1）
- [x] F1-6 依赖拆分（Q8；核心 `numpy/pandas/pyarrow` 入 `requirements.txt`，重型依赖入 `requirements-extras.txt`；`requirements-lock.txt` 120 行快照）
- [x] F1-7 产物归位 + git 整理 + 依赖锁定（Q9；根目录 MC CSV 归位 `data/processed/mc/`；`.gitignore` 定稿；清理提交 `d88a159`/`1508235`；本轮集成提交补齐代码与文档）
- [x] F1-8 品种名归一化草案（Q11 预备；`config/instrument_map.csv` 30 行 + SCHEMA §3）
- [x] F1-9 shadow 产物对账摘要（D4；`reconciliation.csv` 41 文件逐行对账；JSONL 3,346 行 100%、快照 4/4、文本未命中行按原因分桶，无静默丢弃）

### F2 MC × 实盘全量对齐
- [x] F2-1 修复 `mc_trade_full_analysis.py`（Q7；exit 0，9,051 笔全部 MATCHED）
- [x] F2-2 抽出共享对齐引擎 `mc_alignment_core.py`（Q6；6/6 单测通过，双脚本逐列零差异）
- [x] F2-3 品种归一化映射落地 + 覆盖统计（Q11；MATCHED 100%，NO_PAIR/NO_PRIOR 均 0）
- [x] F2-4 信号年龄字段（中位 8.28h；`summary_signal_age.csv`）
- [x] F2-5 全量运行 + 8 组汇总（G1；复算校验 7 项全过，exit 0）
- [x] F2-6 匹配质量抽查审计（20/20=100%；LOW 有限参考、F618 不结论）

### F3 流水线自动化 + 规则回测（D3：F3-1 先行，与 F4 穿插）
- [x] F3-0 规则数据源准备：`config/instrument_groups.csv` 五组派生表；`event_calendar.csv` schema 占位 + README 降级方案；R1-L2 可行性书面结论（P1/P2；缺 token/K 线/.env，不出高频数字）
- [x] F3-1 `run_pipeline.sh` 一键管线（含 shadow 对账存在性守卫，G2；实跑 exit 0；单测 6/6）
- [x] F3-2 周报生成器（`build_weekly_report.py`；`reports/weekly/2026-W48.md` + 附表；本周 n=394、胜率 54.57%、closed_pl=508.96 SGD 有限参考档）
- [x] F3-3 R1-L1 闭合样本方向/置信过滤规则对比（P1；`r1_direction_filter.csv` 102 行 + 摘要；闭合 n=7,609、closed_pl=51,865.54；三档资格标注；L2 仅可行性文档）
- [!] F3-4 R2 事件期降级（P2；降级为书面规则手册 + 字段预留；阻塞＝无外部事件日历 feed，待数据源接入后补事件日对比表）
- [x] F3-5 R3 回撤熔断规则评估（`r3_drawdown_breaker.csv` 12 行 + `r3_trigger_log.csv` 549 条 + 摘要；仅 P&L 序列缩放模拟，无权益净值曲线）
- [x] F3-6 样本内外切分验证（G3；`build_validation_split.py`；样本内 n=569 / 样本外 n=142，7 张规则表各样本内/外两行，过拟合标注 1 条，结论「继续观察」；接入管线 ⑧f）

### F4 最小可视化与服务化（D3：与 F3 穿插；核心页签不依赖规则产物）
- [x] F4-1 Streamlit 六个页签骨架（G4；核心四页签 + 规则结果 + 赢面×仓位；AppTest 无头复验 0 异常）
- [x] F4-2 看板数据读取层（`app/data_loader.py`；复算 845/711/475/4,649.44 与管线自检一致）
- [x] F4-3 API 四个只读真实端点（`/health`、`/api/trades/summary`、`/api/trades/by-instrument`、`/api/mc/signals`、`/api/alignment/report`；自测通过）
- [x] F4-4 规则结果展示页（只读加载 6 张 F3 产物表，无下单入口）
- [x] F4-5 展示层冒烟测试：数据层 7/7 + API 5/5（与 G5 分工）

### F5 远期候选（冻结，不勾选启动）
- [ ] embedding / anomaly / search / llm_analyzer（待启动前提满足后重估）

**总体进度：** F0 `4/4` · F1 `8/9`（F1-3 [!]：权益百分比待资金余额序列；金额口径已交付）· F2 `6/6` · F3 `6/7`（F3-4 [!] 待事件日历外部源）· F4 `5/5` · F5 冻结

---

## 9. 变更记录

| 版本 | 日期 | 变更内容 | 作者 |
|---|---|---|---|
| v1.0 | 2026-12-14 | 初版：基于仓库实际产物盘点（§2）形成 F0–F5 计划、问题清单 Q1–Q11、决策点 D1–D4 | — |
| v1.1 | 2026-12-14 | 决策回填：D1=FX×MC 主线；D3=F3-1 先行、F3/F4 穿插；D4=shadow 日志全部接入；D2 待用户确认并登记临时假设 A1–A4；新增 F1-9 shadow 对账任务；F1-2 标记阻塞 | — |
| v1.2 | 2026-12-14 | 与英文版同步修订：① F4 前置条件改为 F2（核心页签）+ F3（规则页签），新增执行顺序段；② 新增 F3-0 数据源任务（事件日历 + 品种分组 + R1-L2 可行性评估）；③ F3-3 改写为 R1-L1 日频版（本期交付）+ R1-L2 高频版（前置未满足不启动）；④ F3-4 明确依赖 F3-0 日历；⑤ G5 与 F4-5 测试分工写明；⑥ F4-4 标注对 F3-3~F3-5 的依赖；⑦ 修正 `compare_live_backtest.py` 备注；⑧ A2 假设标注"约数、未验证"；⑨ F1-8 增加品种组归属字段 | — |
| v1.3 | 2026-12-14 | 执行进展回填：F1-5 校验器（0 FAIL / 6 WARN，脏数据 3 FAIL）；F2-1 修复全量分析脚本；F2-2 共享引擎 `mc_alignment_core.py` + 6 单测；F1-8 品种映射 `config/instrument_map.csv`（30 品种五组）+ `docs/SCHEMA.md` §3；F2-3 覆盖统计（MATCHED 100%）；F2-4 `signal_age_hours`（中位 8.28h）；F2-5 八组汇总 + 复算校验 7/7；F2-6 抽样审计 20/20；新增产物 `data/processed/mc/README.md` 口径说明。D2 仍阻塞 F0-3/F1-2 | — |
| v1.4 | 2026-12-14 | **D2 关闭**：四项口径正式写入 `docs/SCHEMA.md` §5（SGD 金额、1 unit≈1 SGD、001 组为真金小额仓、ACTIVE 浮动不计入合计）；F0-3/F0-4、F1-2 完成：`analyze_trades.py` v2 输出 `account_group/is_active/closed_pl/floating_pl`，新增 `account_group_summary.csv`；校验器改为分组识别 + 闭合/浮动勾稽（差 >1 SGD 判 FAIL）；F1-3 局部交付（闭合/含浮动回撤金额 + 占毛利百分比；权益百分比待资金曲线）；反事实 JSON 增 `closed_total_pl` 风控主口径列；Q2 缓解、Q10 关闭；临时假设 A1–A4 作废替换 | — |
| v1.5 | 2026-12-14 | **F0/F1 收尾 + F3 规则层首轮交付**：① F0-1 完成——`README.md` v0.3.0 按 FX×MC 主线重写（六步验证链命令、真实脚本/产物清单、D2 口径四条、`src/ingestion.py` 不再列为下一步），`tech_roadmap_cn.md` 增 Phase 0 现状节并冻结通用日志模块，最新英文 roadmap 对等同步；F0-2 随规范路径定稿关闭（`docs/SCHEMA.md` v0.3）。② F1-4/F1-9 完成——`scripts/parse_shadow_logs.py` 接入 `data/raw/gemini_ai/logs/` 41 个源文件，`data/processed/shadow/` 产出 9,532 行事件明细 + 逐文件对账；老 fx_bot 0 行根因实证为目录错指 + 管道格式正则未命中（5 个空文件为次因）；大纯文本日志物理行解析率低，按原因分桶如实登记不硬凑。③ F1-6 完成——核心 `numpy/pandas/pyarrow` 入 `requirements.txt`，重型依赖入 `requirements-extras.txt`，`requirements-lock.txt` 全量快照。④ F1-7 完成——根目录 MC CSV 归位 `data/processed/mc/`，`.gitignore` 定稿，清理提交 `d88a159`/`1508235`。⑤ F3-1 完成——`scripts/run_pipeline.sh` 一键管线实跑 exit 0（shadow 与规则脚本存在性守卫）。⑥ F3-3 完成——`data/processed/rules/r1_direction_filter.csv`（102 行，同向/逆向 × 置信档 × 币种组 × 高置信开关，三档资格标注；闭合 n=7,609、closed_pl=51,865.54 SGD 复算差值 +0.0000）；R1-L2 仅出可行性文档（缺 OANDA token/K 线管道/.env）。⑦ F3-5 完成——`r3_drawdown_breaker.csv`（12 行）+ `r3_trigger_log.csv`（549 条）；仅 P&L 序列反事实缩放，不输出权益曲线。⑧ F3-2 完成——`build_weekly_report.py` + `reports/weekly/2026-W48.*`（本周 n=394、胜率 54.57%、closed_pl=508.96 SGD 有限参考档）。⑨ F3-0 完成——`config/instrument_groups.csv` 五组派生表、`event_calendar.csv` schema 占位与降级 README；F3-4 降级为 `r2_event_downgrade.md` 书面规则 + 字段预留（[!] 待外部事件日历源，不编造事件数字）。⑩ 验证链六步全绿、`verify_alignment_summaries.py` ALL CHECKS PASSED、单测 6/6；遗留阻塞：F1-3 权益百分比待余额序列、F3-4 待事件日历 feed、F3-6 样本外切分未做、F4 未启动 | — |
| v1.6 | 2026-12-14 | **F3-6 完成**：新增 `scripts/build_validation_split.py`——按 `close_time` 切样本内（≤2026-11-30、n=569）/样本外（12-01 起、n=142），直接复用 R1-L1 / R1-L2（M30/H1）/ 组合 / R3 / 仓位管理各规则脚本定义（口径单一来源），落实无泄漏约束（ATR 四分位边界、币种赢面档位仅用样本内拟合后原样应用到样本外；先验阈值不随窗口变化）。产出 `reports/rules/validation_split.md`（7 张规则表各样本内/外两行 + 过拟合标注 1 条：R3-a N=5 样本内 +212.59 / 样本外 -4.18，结论「继续观察」）+ `data/processed/rules/validation_split.csv`（228 行）；接入 `run_pipeline.sh` ⑧f，整条管线跑通 exit 0。**资格三档正式化**：抽 `scripts/rules_common.py` 为单一来源（n≥1000 可结论 / 300–999 有限参考 / <300 不结论），各规则脚本改引用。**F4 启动**：`app/data_loader.py` 数据读取层、`app/dashboard.py` 四核心页签 + 规则结果页签、`app/api.py` 四个只读真实端点、`tests/test_api.py` + `tests/test_dataloader.py` 展示层冒烟测试。遗留阻塞不变：F1-3 权益百分比待余额序列、F3-4 待事件日历 feed | — |
| v1.7 | 2026-12-14 | **F4 全部完成（5/5）**：① F4-1 `app/dashboard.py` 六页签（概览/品种盈亏/时段表现/MC 置信度分层/规则结果/赢面×仓位）；修复概览累计曲线 `close_time` 重复标签 reindex 错误（改为按 `close_time` 分组取末值使索引唯一）；Streamlit AppTest 无头复验 **0 异常**，概览指标＝闭合 711 / 胜率 66.81% / closed_pl 4,649.44 / floating 65.75 / 总行数 845。② F4-2 `app/data_loader.py` 只读数据层（lru_cache；缺文件返回空 DF + stderr 告警不抛异常）。③ F4-3 `app/api.py` 四只读端点真实化（`/api/trades/summary` 缺数据 503 兜底）。④ F4-4 规则结果页签只读加载 6 张 F3 产物表（102/43/42/12/8/228 行），无下单入口。⑤ F4-5 `tests/test_dataloader.py` 7/7 + `tests/test_api.py` 5/5 通过。整链复验：`run_pipeline.sh` 全步骤 ⑧a~⑧f exit 0；三份单测 6/6 + 7/7 + 5/5 全绿。**本次阻塞项状态核对**：F3-4 维持 `[!]`（R2 事件降级无外部经济日历 feed，不编造事件日数字，待数据源接入）；F1-3 维持 `[!]`（权益回撤百分比待资金余额序列） | — |

---

> **下一步执行约定**：按 F0 → F1 → F2 顺序推进；每个任务完成后在 §8 勾选并在 §9 追加变更记录；遇到决策阻塞先填 §7 再继续编码。
