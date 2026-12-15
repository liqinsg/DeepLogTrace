# DeepLogTrace 数据口径与字段规格（SCHEMA）

> 状态：v0.3（2026-12-14）。品种命名与分组节（§3）定稿；P&L/账户/ACTIVE 口径节（§5）已经 D2 正式确认；F3 规则层与周报产物口径写入 §6.1；仅"权益回撤百分比"待资金曲线接入后替换近似口径。
> English summary: FX-trade × MC alignment data model. §3 symbol normalization and buckets are final; §5 P&L units (SGD; 1 unit ≈ 1 SGD), account groups (live_101 / live_small_001, the latter a real-money small account, not a demo), and ACTIVE-floating exclusion from totals are confirmed. F3 rule-layer and weekly-report conventions are recorded in §6.1. Only equity-curve drawdown percentage remains provisional pending a balance series.

---

## 1. 产物清单（Artifacts）

| 产物 | 路径 | 由哪个脚本生成 |
|---|---|---|
| 交易明细 | `data/processed/ai_training_cnn/all_trades.parquet` / `.csv` | `scripts/analyze_trades.py` |
| 账户/品种/时段汇总 | `data/processed/ai_training_cnn/performance_summary.csv`、`instrument_analysis.csv`、`session_analysis.csv` | 同上 |
| 数据集校验报告 | `data/processed/validation_report.json` | `scripts/validate_dataset.py` |
| MC 信号汇总 | `mc_analysis_report.csv`（3,798 条，30 品种） | `scripts/analyze_mc_history.py` |
| 对齐明细（全量） | `data/processed/mc/mc_trade_full_report.csv`（845 行） | `scripts/mc_trade_full_analysis.py` |
| 对齐明细（简版） | `data/processed/mc/mc_trade_alignment_result.csv` | `scripts/mc_trade_alignment.py` |
| 对齐汇总表 | `data/processed/mc/summary_*.csv`、`summary_counterfactual.json` | 同上两脚本（共用 `mc_alignment_core.py`） |
| 品种映射表 | `config/instrument_map.csv`（30 品种）；币种组派生 `config/instrument_groups.csv` | `scripts/build_instrument_map.py`；`scripts/build_config_reference_data.py` |
| Shadow 遥测日志解析 | `data/processed/shadow/shadow_events.parquet/.csv`（9,532 行）、`reconciliation.csv`、`parse_report.csv` | `scripts/parse_shadow_logs.py`（F1-4/F1-9；遥测记录，非成交台账，不产 P&L） |
| F3 规则层产物 | `data/processed/rules/r1_direction_filter.csv`、`r3_drawdown_breaker.csv`、`r3_trigger_log.csv` 及配套摘要/可行性/降级文档 | `scripts/build_rules_direction_filter.py`、`build_rules_drawdown_breaker.py`（F3-3/F3-5） |
| 周报产物 | `reports/weekly/2026-W49.md` + `2026-W49_appendix.csv` | `scripts/build_weekly_report.py`（F3-2） |
| Profile 对比产物 | `data/processed/profiles/profile_summary.csv`、`profile_curves.csv`、`profile_topn.csv`、`comparison_summary.md` | `scripts/build_profile_comparison.py`（#3；双层 profile × 账户组，禁止跨组相加） |
| 稳定性/漂移产物 | `data/processed/drift/rolling_metrics.csv`、`window_distribution.csv`、`drift_flags.csv`、`drift_summary.md` | `scripts/build_drift_monitor.py`（#4；描述性，样本量门槛联动，不作稳定/漂移结论） |
| 对齐审计笔记 | `data/processed/mc/AUDIT.md`、`audit_sample.csv`、`audit_sl_nonloss.csv` | `scripts/audit_alignment.py`（F2-6；分层表改用 D2 闭合口径，ACTIVE 浮动单列；附 SL 出场但 P&L≥0 异常抽样与缺价记录标注） |
| 输入快照与指纹 | `data/raw/snapshots/<UTC>/manifest.json`、`data/raw/snapshots/latest.json`（各文件 SHA-256 + `aggregate_hash`） | `scripts/snapshot_inputs.py`（管线 ⓪ 步；外部源实时追加时用于复现与判定同源/异源） |
| 事件日历占位 | `config/event_calendar.csv`（schema + `placeholder_no_source` 示例行，非真实事件）+ `event_calendar.README.md` | F3-0；待外部经济日历 feed 接入 |

---

## 2. 交易明细表 `all_trades.parquet`（v2：845 行 × 27 列，2026-10-22 → 2026-12-10）

| 字段 | 类型 | 说明 / 口径备注（D2 2026-12-14 正式确认） |
|---|---|---|
| `trade_id` | int | **组内/日内序号，非全局唯一键**；与 `account` 组合仍有 8,300 行重复（F1-5 WARN）。禁止单独作主键。 |
| `instrument` | str | 下划线风格，如 `EUR_USD`；对齐 MC 前按 §3 归一化。 |
| `direction` | str | `short` 788 行（93.3%）/ `long` 57 行（6.7%）。方向上以做空为主。 |
| `units` | int | OANDA 仓位规模（用户口径：**1 unit ≈ 1 SGD**）；101 组主力 10,000（含 2,500/5,000 等变体），001 组为 1/2/4/1,000 小额混合。两组规模差异大，P&L 不跨组相加。 |
| `entry_price` / `exit_price` | float | 开/平仓价；`exit_price` 对 ACTIVE 行为快照参考价。 |
| `sl_price` / `tp_price` | float | 564 行缺失（全部来自 live_101 组，F1-5 WARN）；缺失原因待后续排查。 |
| `pips` | float | 记录的价格变动点数；正负号与方向有关，不直接等于金额。闭合样本 TP 中位约 30.1 pips、SL 约 31.9 pips。 |
| `realized_pl` | float | **账户记账货币 SGD 金额**（非点数、非标准手数；D2-Q1 确认）。含 ACTIVE 浮动；正式汇总以 `closed_pl` 为准。 |
| `closed_pl` | float | **正式口径列**：仅 TP/SL 闭合行计入，ACTIVE 行为 0；全量合计 4,649.44 SGD。 |
| `floating_pl` | float | **单列参考列**：仅 ACTIVE 行计入（合计 65.75 SGD），不并入闭合合计与胜率分母。 |
| `exit_reason` | str | `TP` 471 / `SL` 240 / `ACTIVE` 134；枚举外值由校验器判 FAIL。 |
| `open_time` / `close_time` | datetime(UTC) | 开/平仓时间；ACTIVE 行 `close_time` 为快照时间，非真实平仓。 |
| `account` | str | 8 个账户号；101 前缀 = live_101（733 行）；001 前缀 = live_small_001（112 行，**真金白银小额仓，非模拟/shadow 仓**；D2-Q3 确认）。 |
| `account_group` | str | `live_101` / `live_small_001` / `ungrouped`；校验器对 ungrouped 行告警（F1-2）。 |
| `is_active` | bool | `exit_reason == "ACTIVE"`；True 行走浮动口径。 |
| `profile` | str | `profile1`…`profile4`；与账户尾号 001–004 对应。 |
| `source_file` / `date` | str / date | 来源日 CSV 与交易日期。 |
| `hour_open` / `day_of_week` / `session` | int / str / str | 派生时间字段；`session` ∈ Asia / Europe / NY-Overnight。 |
| `hold_hours` | float | 持仓时长；**中位 10.37 小时**，<24h 占 73.6%，<4h 占 25.3%；>12h 桶 4,112 笔为过夜长尾。 |
| `is_profit` / `is_loss` | bool | 由 `realized_pl` 符号派生（描述性）；`pl == 0` 两者皆 False。闭合胜率以 `closed_pl`/`exit_reason` 重新统计。 |

---

## 3. 品种命名归一化与分组（F1-8 / F2-3，已定稿）

### 3.1 归一化规则

交易侧 `EUR_USD`、MC 侧 `EURUSD=X` 与裸写法 `EURUSD` 统一归一为 `EURUSD`：

1. 转大写；2. 去掉 `=X` 后缀；3. 删除 `_` `/` `=` `-` 空格等分隔符。

实现：`scripts/mc_alignment_core.py::normalize_pair()`；映射明细见 `config/instrument_map.csv`。

### 3.2 分组规则（`currency_group`，供 F3-3 R1-L1 相关性分桶）

| 规则 | 分组 `currency_group` |
|---|---|
| 报价币 = JPY | `jpy` |
| 基准币 = EUR | `eur` |
| 基准币 = GBP | `gbp` |
| 报价币 = CHF | `chf` |
| 其余（USD 主对、AUD/NZD/CAD 商品货币交叉） | `commodity` |

### 3.3 覆盖范围

- 交易集 13 个品种全部在 MC 30 品种集合内（trade-only = 0）；当前对齐匹配率 100%（`summary_match_status.csv`）。
- 全集 30 品种分组计数：`jpy` 7、`eur` 6、`gbp` 5、`chf` 4、`commodity` 8。
- 交易侧 13 品种归属：

| 交易品种 | 归一化 | 分组 |
|---|---|---|
| AUD_JPY | AUDJPY | jpy |
| AUD_USD | AUDUSD | commodity |
| AUD_CHF | AUDCHF | chf |
| EUR_AUD | EURAUD | eur |
| EUR_CHF | EURCHF | eur |
| EUR_JPY | EURJPY | jpy |
| EUR_USD | EURUSD | eur |
| GBP_AUD | GBPAUD | gbp |
| GBP_CHF | GBPCHF | gbp |
| GBP_JPY | GBPJPY | jpy |
| GBP_USD | GBPUSD | gbp |
| USD_CHF | USDCHF | chf |
| USD_JPY | USDJPY | jpy |

> English: symbol names from both sources map to a six-letter key; the five buckets above drive the F3-3 correlation exposure rule. All 13 traded instruments are covered by the 30 MC symbols.

---

## 4. MC 信号表 `mc_analysis_report.csv`（3,798 行 × 20 列）

时间粒度：**日频**（D 时间框架，约 90 天历史回看，预测窗口 5 日）；`timestamp` 为快照时间。

| 字段 | 说明 |
|---|---|
| `timestamp` / `date` | 快照时间（UTC）/ 日期 |
| `pair` | `EURUSD=X` 风格品种名 |
| `price` | 快照现价 |
| `verdict` | `UP` / `DOWN` / `NO_EDGE` / `RANGE` / `NEUTRAL`（计数：DOWN 1,975 / UP 992 / NO_EDGE 785 / RANGE 42 / NEUTRAL 4） |
| `argmax` | 方向概率最高项（`UP` / `DOWN` …），对齐时与交易方向比较 |
| `edge_value` | 边际强度分（对齐置信优先取此列，缺失退回 `confidence`）；高置信阈值 τ = 0.55 |
| `confidence` | 模型置信（兜底列） |
| `p_up` / `p_down` / `p_range` | 三方向概率 |
| `above_threshold` | 是否 ≥ τ=0.55（高置信集 1,661 条 → `mc_analysis_highconf.csv`） |
| `fib_zone` / `fib_label` / `fib_action` | 斐波那契档位与动作提示 |
| `regime` / `percentile_rank` / `prob_band` / `prob_above` / `prob_below` | 市场状态与概率分位辅助列 |

**关键口径**：MC 为日频背景方向信号；交易为小时级短线（中位持仓 10.37h）。信号仅用于当日方向/边际过滤，不承担日内择时（R1-L2 高频相关性为 F3 之后的增强项，见计划 F3-0）。

---

## 5. P&L 与账户口径（D2 正式确认，2026-12-14，用户答复）

| # | 问题 | 正式结论 | 落地字段 / 用途 |
|---|---|---|---|
| D2-1 | `realized_pl` 单位 | **账户记账货币 SGD 金额**；OANDA 1 unit ≈ 1 SGD；不是点数、也不是标准手数。`pips` 列不得与 P&L 混用 | `realized_pl`、`closed_pl`、`floating_pl` |
| D2-2 | 101 账户 `units=10,000` | 仓位规模 10,000 SGD 等值（主力值；另有 2,500/5,000 等手数变体） | `units`；live_101 组汇总 |
| D2-3 | 001 账户 `units=4` 等 | **真金白银小额仓（live_small_001），不是模拟/shadow 仓**；units 1/2/4/1,000 混合，单笔风险极小；与 101 组规模差约三个数量级，P&L 禁止跨组直接相加比较 | `account_group=live_small_001`；分组汇总单独成行 |
| D2-4 | ACTIVE 浮动 P&L 是否计入合计与胜率分母 | **离线分析平台不计入**：正式口径以 TP/SL 闭合交易为准；ACTIVE 浮动单列 `floating_pl`，仅作描述展示；风控规则回测（F3-3/F3-4/F3-5）只使用闭合样本 | `closed_pl`（正式）、`floating_pl`（单列参考）；`is_active` 标记 |

**勾稽关系**：`closed_pl.sum() (4,649.44) + floating_pl.sum() (65.75) ≈ realized_pl.sum() (4,715.19)`，校验器差额 >1 SGD 判 FAIL。

**保留事项（不阻塞当前口径）**：
- 各账户起始权益/净值曲线缺失，回撤百分比暂以"占闭合毛利比例"近似输出（`dd_pct_of_gross_profit`）；接入真实权益曲线后替换为权益回撤百分比（F1-3 后续项）。
- 101 组 564 行 SL/TP 价缺失、47 笔 SL 出场 P&L≥0，列入 WARN 待人工复核。

---

## 6. 对齐明细表新增列（`mc_trade_full_report.csv`）

| 字段 | 说明 |
|---|---|
| `mc_found` | 是否命中同品种前置信号（当前 845 / 845 = True） |
| `match_status` | `MATCHED` / `NO_PRIOR_SIGNAL`（无前置信号）/ `NO_PAIR`（品种无信号覆盖） |
| `mc_verdict` / `mc_direction` | 信号结论 / `argmax` 方向 |
| `mc_confidence` | 对齐置信分（`edge_value` 优先，`confidence` 兜底） |
| `confidence_band` | `HIGH` ≥0.55 / `MEDIUM` ≥0.45 / `LOW` ≥0.30 / `VERY_LOW` / `NO_DATA` |
| `direction_match` | 交易方向与 `mc_direction` 同向（long↔UP，short↔DOWN） |
| `high_confidence` | `mc_confidence ≥ 0.55` |
| `has_edge` | `verdict != NO_EDGE` |
| `signal_age_hours` | 信号快照时间 → 开仓时间的小时数（中位 8.28h） |
| `mc_fib_zone` / `mc_fib_action` | 信号斐波那契字段透传 |
| `currency_group` | §3.2 分组（由 `config/instrument_map.csv` 挂接） |
| `account_group` / `is_active` / `closed_pl` / `floating_pl` | 交易表 v2 字段透传（§2、§5）；反事实 JSON 同时输出 `total_pl`（描述性含浮动）与 `closed_total_pl`（风控主口径） |

匹配规则：同品种归一化键相等，且信号 `timestamp ≤ open_time`，取时间最新一条；严格模式下无前置信号返回 `NO_PRIOR_SIGNAL`，不用更早快照兜底。

### 6.1 规则层与周报产物口径（F3，2026-12-14）

| 产物 | 主口径字段 | 规则约定 |
|---|---|---|
| `data/processed/rules/r1_direction_filter.csv`（R1-L1 方向/置信过滤） | `closed_pl`（SGD）；闭合样本 `is_active==False` 且 `exit_reason ∈ {TP,SL}`（711 笔） | 维度：`direction_match`、`confidence_band`、`mc_verdict`、`currency_group`、`high_confidence`、组合条件；每行含 n、胜率、closed_pl、毛盈亏、PF、均笔 P&L；资格档：n≥1,000 可结论 / 300–999 有限参考 / <300 不结论；附剔除对照行 |
| `data/processed/rules/r3_drawdown_breaker.csv` + `r3_trigger_log.csv`（R3 熔断） | `closed_pl`；序列按 `close_time` 升序、`(account_group, profile)` 子序列，不交错拼接 | 倍数（0.5 减半 / 0 冻结）只缩放历史 P&L 贡献，不引入成交价；ΔP&L/PF 为机械反事实值，不得解读为实盘预期收益；无余额序列时不输出权益净值百分比 |
| `reports/weekly/*.md`（周报） | `closed_pl` 本周合计；`floating_pl` 不归属交易周、仅全期单列 | 按 `account_group` 分列、禁止跨组相加；资格档同上；品种/时段小样本行标注"不结论" |
| `config/event_calendar.csv`（R2 前置） | — | 当前仅 schema 与 `placeholder_no_source` 示例行；R2 规则手册 `data/processed/rules/r2_event_downgrade.md` 休眠，待 `status=active` 日历行驱动；禁止推测填充事件日期 |
| `data/processed/rules/r1_l2_feasibility.md`（R1-L2 高频版） | — | 暂缓：缺 OANDA v20 token、M30/H1 K 线管道与 `.env`；本期不产出高频回测数字 |

---

## 7. 版本记录

| 版本 | 日期 | 内容 |
|---|---|---|
| v0.1 | 2026-12-14 | 首版：§1–§4、§6 落地；§3 品种归一化与分组定稿；§5 待 D2 回填 |
| v0.2 | 2026-12-14 | D2 正式口径写入 §5（SGD 金额、1 unit≈1 SGD、live_small_001 真金小额仓、ACTIVE 浮动不计入合计）；§2 升级为 v2 明细表（新增 `account_group/is_active/closed_pl/floating_pl`）；§6 补充闭合口径列；回撤权益百分比列为待资金曲线接入的后续项 |
| v0.3 | 2026-12-14 | F1-4/F1-9 shadow 遥测产物、F3 规则层产物、周报产物与事件日历占位写入 §1 清单；新增 §6.1 规则层口径（闭合样本 7,609 笔、`closed_pl` 主列、资格三档、熔断缩放仅反事实、R1-L2/R2 暂缓与降级约定）；无新增交易表字段，§2 字段定义不变 |
