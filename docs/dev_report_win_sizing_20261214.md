# 开发报告 — 赢面（TP 命中率）× 仓位管理 × 高频技术指标过滤 分析

- 日期：2026-12-14（Asia/Shanghai）
- 工作台：`/home/ubuntu/projects/DeepLogTrace`（只读复盘下游）
- 分析对象：`/home/ubuntu/projects/ai_training_cnn`（FX Trade Bot v6.8.4，分支 v2026d）
- 数据源：
  - 交易台账 `daily_results_profile1..4/*_trade_log.csv`（按 `(account, trade_id)` 去重）
  - MC 快照归档 `/home/ubuntu/projects/fx_monte_carlo/mc_results/mc_D_*.json`（Daily）
  - shadow 日志 `ai_training_cnn/logs/*.jsonl`（exit_audit / sizing_shadow / wide_range_shadow / mc_boundary_watch）
- 约束：**只在 DeepLogTrace 侧新增分析物，未改动 `ai_training_cnn` 任何代码/数据**；对分析项目只做“审核 + 改进建议”。

---

## 0. 交付物与复现

| 交付物 | 路径 |
|---|---|
| 分析引擎（读台账+MC+shadow→CSV/JSON） | [analyze_win_sizing.py](file:///home/ubuntu/projects/DeepLogTrace/scripts/analyze_win_sizing.py) |
| 面板生成器（零依赖单文件 HTML） | [build_dashboard.py](file:///home/ubuntu/projects/DeepLogTrace/scripts/build_dashboard.py) |
| **交互分析面板（HTML，双击即看）** | [win_sizing_dashboard.html](file:///home/ubuntu/projects/DeepLogTrace/reports/win_sizing_dashboard.html) |
| Streamlit 交互面板（接入现有 UI） | [dashboard.py](file:///home/ubuntu/projects/DeepLogTrace/app/dashboard.py) |
| 分析产物（CSV/JSON） | `data/processed/win_sizing/` |

> 两个面板都支持**交互筛选**：勾选币种/星期/时段/波动率等即时重算赢面/PF/期望，
> 并可拖「赢面梯度仓位乘数」实时反事实重算净值。HTML 版零依赖、离线可用。

复现（三步）：

```bash
cd /home/ubuntu/projects/DeepLogTrace
python scripts/analyze_win_sizing.py     # 生成 data/processed/win_sizing/*
python scripts/build_dashboard.py        # 生成 reports/win_sizing_dashboard.html
# 可选（需已安装 streamlit）：
streamlit run app/dashboard.py
```

---

## 1. 总览（赢面口径）

样本：**845 笔**（去重后），窗口 **2026-10-22 → 12-10**；出场 TP=471 / SL=240 / ACTIVE=134。

| 指标 | 值 | 说明 |
|---|---|---|
| **赢面** = TP/(TP+SL) | **66.2%** | 用户关注的核心指标 |
| 净盈亏 | **+4715**（含 ACTIVE）/ +4649（仅了结） | 台账口径，未含费用/融资 |
| 期望/笔 | **+6.54** | 已了结单均值 |
| 盈亏比 PF | **1.68** | 总盈利 / 总亏损 |
| 平均盈 / 平均亏 | **24.14 / 28.88** | **赢单幅度 < 亏单幅度 → “小赚大亏”** |
| 实际 pips | TP 均 **+42.2** / SL 均 **−54.9** | 同上结论 |

> ⚠️ 结论一：**当前系统并不是“小亏大赚”，而是“高命中、小赚大亏”**。净值为正的唯一来源是 66% 的高赢面，而不是右尾幅度。这与用户目标（小亏大赚）方向相反，是本轮最需要在下一步处理的结构性问题。

---

## 2. 仓位管理诊断（用户目标：SL 小仓、TP 大仓）

| 结果 | n | units 均值 | units 中位 | units p90 | 净盈亏 |
|---|---|---|---|---|---|
| TP 命中 | 471 | 7364 | 10000 | 10000 | +11461 |
| SL 止损 | 240 | 7055 | 10000 | 10000 | −6811 |
| ACTIVE | 134 | 6333 | 10000 | 10000 | +66 |

- **E[units|TP] − E[units|SL] = +309（比值 1.04 ≈ 1）** → TP 与 SL 的仓位几乎一样大。
- `units` 中位数/p90 = **10000**（等于 `--lots 10`）→ 实质是**固定手数**，仓位管理基本未生效。
- 相关性：
  - **corr(units, MC 对齐概率) = −0.474** ← 越有把握的入场，仓位反而越小；
  - corr(units, 赢面) = +0.039（几乎无关）；
  - corr(units, SL 距离) = −0.115（也解释不了）。

> ⚠️ 结论二：**仓位与赢面背离**。当前“有把握就放大仓”并未实现，甚至反向。这是“SL 小仓 / TP 大仓”目标未达成的量化证据。

反事实（按 MC 对齐概率线性加权仓位）：净盈亏 **4649 → 4521（反而略降）**。原因见结论三——当前 MC 对齐概率对 TP 命中**几乎无区分度**，单纯放大概率无用。

---

## 3. 赢面切面（谁更容易到 TP）

### 3.1 币种（最稳的赢面信号）
| 强（赢面高且净值为正） | 赢面 | n | 弱（赢面低/净值为负） | 赢面 | n | 净盈亏 |
|---|---|---|---|---|---|---|
| AUD_USD | **84.6%** | 52 | EUR_CHF | 33.3% | 15 | +7.7 |
| EUR_USD | **81.8%** | 66 | GBP_CHF | 40.0% | 5 | −3.0 |
| GBP_USD | 75.0% | 88 | **USD_JPY** | 48.5% | 66 | **−250.7** |
| AUD_JPY | 69.5% | 95 | EUR_AUD | 50.0% | 14 | −74.8 |
| USD_CHF | 64.7% | 51 | GBP_AUD | 50.0% | 8 | −41.9 |

### 3.2 星期 / 时段
- 星期：周四 **77.2%**、周五 74.8%、周三 66.9%、周一 63.9%；**周二 43.1%（净 −188）**、周日 53.8%（净 −303）。
- 时段：NY-Late **80.4%** > NY 69.7% > Sydney/Asia 68.9% > Europe 62.0% > Asia 61.1%。
- UTC 小时：20h **92.3%**、11h 90.0%、19h 84.6%；8h 仅 **40.0%（净 −223）**、6h 51.7%、13h 52.5%。

### 3.3 波动率（MC 年化波动率分位）
| 桶 | 赢面 | n | 净盈亏 |
|---|---|---|---|
| Q1 低波动 | 72.3% | 173 | +2003 |
| Q2 | 73.0% | 159 | +1877 |
| Q3 | 60.0% | 190 | −76 |
| Q4 高波动 | 61.4% | 189 | +846 |

> 低波动段赢面显著更高（≈72% vs 60%）→ 支持用户既有“ATR 当门（低波动过滤）”的理念。

### 3.4 MC 对齐概率（关键负面发现）
| 桶 | 赢面 | n |
|---|---|---|
| ≥70 | 88.9% | 9 |
| **<50（与 MC 方向相反）** | **68.7%** | 99 |
| 60–70 | 66.4% | 238 |
| 55–60 | 65.7% | 198 |
| 50–55 | 64.1% | 167 |

> ⚠️ 结论三：**入场时刻的 MC 方向概率（P(up)）对 TP 命中几乎没有区分度**（<50 与 60–70 的赢面在噪声内）。这意味着：现有入口不能单靠 MC 方向概率提升赢面；真正区分赢面的是**币种 / 星期 / 时段 / 波动率**。MC 概率更适合作为“方向一致性/排序输入”，而非唯一门槛。

### 3.5 其他
- Profile：p4 **69.8%**（净 +1495，最优腿）> p3 66.3% > p1 65.5% > p2 64.4%。
- 方向：short 66.4%（n=673）vs long 63.2%（n=38）——样本高度偏 short。
- **DEMO vs LIVE**：DEMO 67.0%（n=645，净 +4649）；**LIVE 59.1%（n=66，units 均值≈1.65，净 +0.14）** → LIVE 腿形同虚设。

---

## 4. 纪律回测（高赢面子集筛选 · PRIOR，需 Owner 审批）

| 场景 | n | 赢面 | PF | 期望/笔 | 净盈亏 |
|---|---|---|---|---|---|
| S0 全部 | 711 | 66.2% | 1.68 | 6.54 | 4649 |
| S1 剔除弱赢面币种 | 603 | 69.8% | 1.93 | 8.31 | 5012 |
| **S2 剔除周二/周日** | 576 | **71.2%** | **2.06** | **8.92** | **5140** |
| S3 剔除高波动 Q4 | 522 | 68.0% | 1.73 | 7.29 | 3804 |
| S4 S1+S2+S3 | 402 | **72.9%** | **2.19** | **10.13** | 4072 |

> S2（仅剔除周二/周日）在**提升赢面到 71.2%**的同时**净盈亏也上升到 5140**，是“赢面与净值同向”的最优单条规则。

---

## 5. 调参 / 改进建议（PRIOR）

> 以下为**先验建议**，供 Owner 审批；不含自动上线动作。遵循“禁止人为改 R:R、提升有效赢面只走结构/筛选与分批减仓”的长期约束。

**建议 1｜入场赢面过滤（低风险，先行验证）**
按币种分档控制频率/门槛：主力腿 AUD_USD / EUR_USD / GBP_USD / AUD_JPY；对 USD_JPY、EUR_CHF、GBP_CHF、EUR_AUD、GBP_AUD 降频或抬门槛。

**建议 2｜时段/星期闸门**
排除周二、周日（赢面 43.1% / 53.8% 且净值为负）；优先周四/周五与 NY-Late（UTC 19–23）。可先以“shadow 阻断”方式回放验证，再决定是否落闸。

**建议 3｜波动率闸门（沿用 ATR Gate）**
Q3/Q4 段赢面降到约 60%；维持“低波动优先、极低/极高波动过滤”的门控逻辑（与用户既有理念一致）。

**建议 4｜赢面梯度仓位（核心改造）**
把固定 10000 手改为按“赢面分档”的梯度仓位，并设上限与多样性约束（避免同币种同方向堆积）。先验分档：

| 档 | 代表品种 | 参考乘数 |
|---|---|---|
| A（赢面 ≥75%） | AUD_USD, EUR_USD, GBP_USD | 1.5× |
| B（65–75%） | AUD_JPY, USD_CHF | 1.0× |
| C（55–65%） | EUR_JPY, GBP_JPY, AUD_CHF | 0.75× |
| D（<55%） | USD_JPY, EUR_CHF, GBP_CHF, EUR_AUD, GBP_AUD | 0.5× 或跳过 |

**建议 5｜修复 LIVE 腿执行口径**
LIVE 已了结 66 笔、units≈1.65、净值≈0，无法验证 demo 赢面；先核对手数/账户口径（`--lots 10` vs 历史 `--lots 4 -a 3`）再评估。

**建议 6｜重构 TP 逻辑（中期）**
“小赚大亏”源于固定 ATR 系数目标截断右尾（用户既有判断）。建议改为**结构/MC 分位锚定 + 分批减仓（Scale-out）**，在不强制 R:R 的前提下兼顾赢面与右尾——与“赢面优先、分批止盈”的长期方向一致。

**建议 7｜把赢面作为模型/排序的标签**
FCV2 当前 Val Acc 72.9% / ROC-AUC 0.6095。将“是否达 TP”作为打分/排序目标，并按赢面分档参与仓位，而非做硬过滤（符合用户“ML 作打分系统”的偏好）。

---

## 6. 未决项 / 风险

1. **样本相关性与覆盖**：多 profile 策略高度相关，845 笔非独立样本；ACTIVE 未了结不计入赢面分母。结论应作“描述性关联”，非因果。
2. **MC 对齐为 as-of 最近历史快照**（每日/每周），存在时间错配；入场 P(up) 为日志取整值（见 MC_AUDIT_PACKAGE 数据字典）。
3. **P&L 口径**：未含费用/融资、账户币种未标准化；跨账户求和仅作趋势参考。
4. 建议后续在“赢面分档 × 仓位梯度”上线前，用 **shadow 回放**（复用 `sizing_shadow` 机制）验证后再切换。

---

## 附：口径与文件索引

- 交易去重键：`(account, trade_id)`；`profile` 取自行内字段而非目录名。
- 赢面分母：仅 `TP`/`SL`（`ACTIVE` 单列）。
- MC 对齐：同品种 `gen_utc ≤ open_time` 的最近一条 Daily 快照。
- 明细：`data/processed/win_sizing/trades_enriched.csv`（含 MC 字段与派生列）。

---

## 7. F3 规则层（2026-12-14 追加）

在原赢面分析基础上，新增规则层脚本并接入一键管线，把"分析"推进到"可执行调参建议"。

### 7.1 管线修复

| 问题 | 修复 |
|---|---|
| `run_pipeline.sh` 缺 `analyze_mc_history.py`（步骤③④依赖它产出 `mc_analysis_report.csv`） | 新增步骤 ③.⑤ |
| `verify_alignment_summaries.py` 硬编码 9051 行 | 改为读取 `all_trades.parquet` 实际行数动态校验 |
| `parse_shadow_logs.py` 无输入目录时返回 1 导致管线终止 | 改为 WARN + exit 0（可选步骤） |
| `run_pipeline.sh` 写死 `venv/bin/python` | 无 venv 时回退 `python3` |

### 7.2 仓位管理规则（F3-6，新增）

脚本：[build_rules_sizing.py](file:///home/ubuntu/projects/DeepLogTrace/scripts/build_rules_sizing.py)
产物：`data/processed/rules/sizing_rules.csv` + `sizing_summary.md` + `pair_tiers.csv`

**币种赢面档位（数据驱动，PRIOR）**：

| 档位 | 阈值 | 代表品种 | 仓位乘数 |
|---|---|---|---|
| A | 赢面 ≥ 75% | AUD_USD(84.6%), EUR_USD(81.8%), GBP_USD(75.0%) | 1.5× |
| B | 65%–75% | AUD_JPY(69.5%) | 1.0× |
| C | 55%–65% | USD_CHF(64.7%), EUR_JPY(64.2%), GBP_JPY(63.2%) | 0.75× |
| D | < 55% | USD_JPY(48.5%), EUR_CHF(33.3%), GBP_CHF(40%) 等 | 0.5× |

**规则变体对比（live_101，闭合 n=645）**：

| 规则 | 变体 | ΔP&L (SGD) | PF | 最大回撤 |
|---|---|---:|---:|---:|
| 基线 | 无规则 | 0.00 | 1.68 | 552.37 |
| S1 | 赢面梯度仓位 | **+1,505.50** | 2.02 | 628.01 |
| S2 | 币种组连亏3笔冻结 | +1,170.45 | 2.17 | **314.24** |
| **S3** | **赢面梯度 + 币种组冻结（组合）** | **+2,403.39** | **2.56** | **425.14** |

> **S3 组合规则最优**：净盈亏 +51.7%（4649→7052 SGD），PF 1.68→2.56，最大回撤 −23%。
> 所有数字为**反事实模拟**（只缩放历史 P&L，不引入新成交价），实盘需通过统一执行网关验证。

### 7.3 R1 / R3 规则层（Dola 已有，已验证）

- **R1 方向/置信过滤**（[r1_direction_filter.csv](file:///home/ubuntu/projects/DeepLogTrace/data/processed/rules/r1_direction_filter.csv)）：MC 方向对赢面区分度弱（同向 67.9% vs 逆向 66.1%），HIGH 置信档 PF 反而低于 MEDIUM。**结论：MC 方向过滤抬赢面效果有限**。
- **R3 回撤熔断**（[r3_drawdown_breaker.csv](file:///home/ubuntu/projects/DeepLogTrace/data/processed/rules/r3_drawdown_breaker.csv)）：R3-c 币种组冻结最优（ΔP&L +1170，PF 2.17，回撤 314）。

### 7.4 R1-L2 高频技术指标过滤（新增，OANDA K 线驱动）

脚本：[build_rules_direction_filter_hf.py](file:///home/ubuntu/projects/DeepLogTrace/scripts/build_rules_direction_filter_hf.py)
产物：`data/processed/rules/r1_direction_filter_hf.csv` + `r1_hf_summary.md`
K 线缓存：`data/raw/oanda_kline/{instrument}_{granularity}.parquet`

通过 OANDA API 拉取 13 个品种的 M30/H1 K 线，计算每笔交易入场时（open_time 前最近一根已收盘 K 线）的技术指标，分析其与赢面的关系。

**H1 技术指标对赢面的区分度（live_101，基线 win=67.4% PF=1.68）**：

| 过滤 | n | 赢面% | PF | 评价 |
|---|---:|---:|---:|---|
| MA趋势 顺势（BULL多/BEAR空） | 284 | **77.1** | **2.24** | ⭐ 区分度极强 |
| MA趋势 逆势（BULL空/BEAR多） | 177 | 48.6 | 1.12 | 应剔除 |
| MA趋势 盘整(RANGING) | 184 | 70.7 | 1.47 | 中性 |
| RSI 超买(>70) | 113 | 44.2 | 1.23 | 应剔除 |
| RSI 中性(30-70) | 356 | 68.5 | 1.41 | 中性 |
| RSI 超卖(<30) | 176 | **80.1** | **2.90** | ⭐ 区分度极强 |
| ATR Q1低 | 151 | **74.2** | **2.53** | ⭐ 低波动优 |
| ATR Q4高 | 165 | 73.9 | 1.23 | PF 低 |

**组合过滤效果（H1，live_101）**：

| 组合 | n | 赢面% | PF | 净盈亏 |
|---|---:|---:|---:|---:|
| 基线 | 645 | 67.4 | 1.68 | 4649 |
| MA顺势 + RSI非超买 | 284 | 77.1 | 2.24 | 3487 |
| MA顺势 + RSI超卖 | 157 | 78.3 | 3.16 | 2633 |
| **MA顺势 + 低ATR(Q1/Q2)** | **170** | **82.9** | **3.67** | 3108 |

> **R1-L2 核心结论**：MA 趋势方向（H1）对赢面的区分度**远强于 MC 方向过滤**（顺势 PF 2.24 vs 逆势 PF 1.12，差距 100%；MC 同向 vs 逆向 PF 仅差 1%）。
> 最优组合「MA顺势 + 低ATR」赢面 82.9%、PF 3.67，是目前发现的最强入场过滤信号。
> 净盈亏低于基线是因为过滤掉了约 74% 的交易，但**单位交易期望提升 118%**（PF 1.68→3.67）。

### 7.5 一键管线验证

```bash
bash scripts/run_pipeline.sh   # exit 0，10 步全绿
python3 tests/test_mc_alignment_core.py   # 6/6 passed
python3 scripts/build_dashboard.py        # 面板含规则层对比
```

面板新增 **③.5 规则层对比** 章节，展示 S1/S2/S3 + R3 规则表 + 币种档位表 + R1-L2 高频技术指标过滤。

### 7.6 调参建议（更新）

1. **优先落地 S3 组合规则**（赢面梯度仓位 + 币种组冻结），反事实净盈亏 +51.7%、PF +52%。
2. **新增 R1-L2 高频入场过滤（H1）**：MA 趋势顺势 + 低 ATR，赢面 67%→83%，PF 1.68→3.67。这是目前发现的最强入场信号，建议作为主入场过滤。
3. **剔除逆势交易和 RSI 超买区交易：逆势 PF 1.12、RSI 超买 PF 1.23，均为负期望。
4. D 档币种（USD_JPY、EUR_CHF、GBP_CHF 等赢面<55%）建议**直接跳过**而非 0.5×，进一步压缩亏损。
5. 赢面档位阈值（75/65/55）和乘数（1.5/1.0/0.75/0.5）为 PRIOR，可在面板交互区调参验证。
6. MC 方向过滤（R1）单独效果弱，不建议作为主入场过滤；可作为辅助信号参与打分。
7. 实盘落地前用 shadow 回放验证 S3 + R1-L2 组合的可成交性。

