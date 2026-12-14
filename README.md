
---

# 📄 DeepLogTrace — 使用说明 (README.md)

---

# DeepLogTrace

> **FX Trades × Monte Carlo Signal-Alignment Review Workbench（本地优先 / local-first）**
>
> 主线：外汇实盘交易 × Monte Carlo 信号对齐复盘工作台 ｜ 远期候选：通用日志根因分析平台（冻结至 Phase 5）
>
> Doc Version: 0.3.0 | 2026-12-14 | F0-1 定位对齐修订

---

## 📋 目录

- [项目概述](#-项目概述)
- [环境要求](#-环境要求)
- [快速开始](#-快速开始)
- [分析流水线复现（FX × MC 主线）](#-分析流水线复现fx--mc-主线)
- [数据收集链路（服务器 → MacBook，辅助链路）](#-数据收集链路服务器--macbook辅助链路)
- [脚本说明](#-脚本说明)
- [目录结构](#-目录结构)
- [口径声明（D2 正式口径）](#-口径声明d2-正式口径)
- [数据文件格式](#-数据文件格式)
- [常见问题](#-常见问题)
- [下一步](#-下一步)

---

## 🎯 项目概述

本仓库有两条线，当前以 **A 线（FX × MC 复盘）为主线**，B 线冻结为远期候选：

- ✅ **主线 A：FX × MC 复盘工作台（当前执行中）** — 本地运行的实盘交易记录 × Monte Carlo（MC）日频信号对齐分析：交易解析、品种归一化映射、信号全量对齐、汇总复算、抽样审计、赢面与仓位分层分析。全部产物落在 `data/processed/`，分析脚本集中在 `scripts/`，**只读分析，不接自动下单**。
- ⛔ **远期 B：通用日志智能分析与根因平台（冻结至 Phase 5）** — ingestion / embedding / anomaly / search / LLM 根因分析；`src/` 下对应模块目前为空文件，**本期不开发、不作为下一步**，待主线验证出真实日志分析需求后于 Phase 5 重估。

主线现状要点（数字口径见 [口径声明](#-口径声明d2-正式口径)）：

- **9,051 笔实盘交易**（`all_trades.parquet` v2，27 列，2026-10-22 → 2026-12-03）× **3,770 条 MC 日频信号**（30 个品种）完成全量对齐，MATCHED 100%。
- 闭合主口径：7,609 笔 TP/SL 闭合交易，闭合胜率 **67.76%**，`closed_pl` 合计 **51,865.54 SGD**。
- 可复现链路：6 个主线脚本 + 1 个单测文件（见下文“分析流水线复现”）。

设计原则：

- ✅ **本地优先**：数据与计算均在本地 MacBook 完成，不上传云端
- ✅ **分析先行（Analysis First）**：先把交易/信号数据价值挖透，看板是只读输出层
- ✅ **口径先行、可复算**：汇总表由明细复算校验，抽样审计把关匹配质量
- ✅ **只读、无下单功能**：规则与看板只产出对比与建议，不写交易指令
- ✅ **脚本与数据分离**：分析脚本统一在 `scripts/`，产物统一在 `data/processed/`

---

## 💻 环境要求

### MacBook（分析端，主线运行环境）

- macOS（Apple Silicon 优先）；Python 3.10+
- 本地虚拟环境 `venv/`；依赖见 `requirements.txt`（主线脚本核心依赖：pandas / numpy / pyarrow）
- MC 长历史只读消费兄弟仓库 `../fx_monte_carlo/mc_history_long.csv`，不修改该仓库

### Linux 服务器（数据源端，辅助日志收集）

- Ubuntu 22.04+ / ARM64；仅需 `tar`、`bash`、`rsync`，无 Python 依赖

---

## 🚀 快速开始

### 1️⃣ 首次安装（MacBook）

```bash
cd ~/projects/DeepLogTrace

# 创建并激活虚拟环境
python3 -m venv venv
source venv/bin/activate

# 安装依赖
pip install -r requirements.txt
```

### 2️⃣ 启动服务（可选，看板/API 骨架）

```bash
source venv/bin/activate
./start.sh
```

选择启动模式：

- `1` — Streamlit 面板 → [http://127.0.0.1:8501](http://127.0.0.1:8501)（当前 `app/dashboard.py` 消费 `data/processed/win_sizing/` 产物；F4 将扩展为四个只读页签）
- `2` — FastAPI 后端 → [http://127.0.0.1:8123](http://127.0.0.1:8123)（`app/api.py` 骨架，F4-3 落实只读端点）
- `3` — 同时启动两者（推荐）
- `0` — 退出

### Docker

Docker Compose 将 API 与 Streamlit 作为独立服务运行：

```bash
docker compose up --build
```

- Dashboard: [http://localhost:8501](http://localhost:8501) ｜ API docs: [http://localhost:8123/docs](http://localhost:8123/docs)
- 停止：`docker compose down`（数据与模型缓存保留）；可用 `STREAMLIT_PORT` / `API_PORT` 改端口
- 容器为 CPU 推理；Apple Silicon 的 MLX/MPS 加速请直接在本机运行 `./start.sh`
- 主线分析流水线（下文六步命令）不依赖 Docker / 看板服务，直接在仓库根用 `venv` 运行即可

---

## 🔁 分析流水线复现（FX × MC 主线）

> **统一在仓库根目录执行**。主线对齐脚本通过 `Path(__file__).resolve().parents[1]` 定位仓库根；部分 legacy 脚本（`analyze_trades.py`、`parse_logs*.py` 等）使用相对路径，依赖当前工作目录，因此全部命令请在 `/Users/liqin/projects/DeepLogTrace` 下运行。

六步验证链（read-only 复现现有产物口径；脚本重复运行会刷新 `data/processed/` 对应输出）：

```bash
# ① 交易解析：64 个日交易 CSV → all_trades.parquet + 账户/品种/时段汇总
./venv/bin/python scripts/analyze_trades.py

# ② 数据集校验：结构与 D2 口径检查（0 FAIL 通过；WARN 不阻断，退出码 0）
./venv/bin/python scripts/validate_dataset.py

# ③ 品种映射：生成 config/instrument_map.csv（30 品种 × 5 个币种组）
./venv/bin/python scripts/build_instrument_map.py

# ④ MC × 实盘全量对齐：9,051 笔明细 + 12 张汇总产物
./venv/bin/python scripts/mc_trade_full_analysis.py

# ⑤ 汇总复算校验：由明细复算各汇总表并逐值比对（容差 0.02，全过退出码 0）
./venv/bin/python scripts/verify_alignment_summaries.py

# ⑥ 抽样审计：分层抽 20 笔核验品种 / 时间 / 方向三规则（一致率 ≥95% 退出码 0；当前 20/20）
./venv/bin/python scripts/audit_alignment.py
```

单元测试（对齐引擎核心函数，当前 **6/6 通过**）：

```bash
./venv/bin/python tests/test_mc_alignment_core.py
```

可选辅助分析：

```bash
# 简版对齐调试报告（与全量版逐列同口径）
./venv/bin/python scripts/mc_trade_alignment.py

# 赢面 × 仓位分层分析 → data/processed/win_sizing/，再渲染离线 HTML 看板
./venv/bin/python scripts/analyze_win_sizing.py
./venv/bin/python scripts/build_dashboard.py      # → reports/win_sizing_dashboard.html
```

---

## 📦 数据收集链路（服务器 → MacBook，辅助链路）

> 该链路服务于机器人运行日志的收集备份，属于辅助运维；主线交易台账（`data/raw/ai_training_cnn/daily_results/`）已在本地就绪。

```
服务器(输出日志)          网络传输           MacBook(分析端)
     │                        │                   │
     │ 1. 打包                │                   │
     │ scripts/server/pack_and_clean.sh <目录>   │
     │──────────────────────▶│ 2. scp 拉取      │
     │                        │──────────────────▶│ 3. scripts/client/pull_logs.sh <IP> <路径>
     │ 4. 可选清理原文件      │                   │ 4. 解压 → scripts/parse_logs_v2.py 解析
```

- 服务器端：`scripts/server/pack_and_clean.sh` — 扫描目录 → 打包 → 可选清理原文件
- MacBook 端：`scripts/client/pull_logs.sh` — scp 下载 → 自动解压 → 清理压缩包
- 备份：`scripts/backup_logs.sh` — 服务器日志 rsync 备份到外接硬盘

---

## 🛠️ 脚本说明

### 主线分析脚本（`scripts/`，FX × MC）

| 脚本 | 一句话用途 |
| --- | --- |
| `analyze_trades.py` | 汇总 4 个 profile 的日交易 CSV，生成 `all_trades.parquet` 与账户/品种/时段汇总表 |
| `validate_dataset.py` | 交易明细结构与 D2 口径校验（FAIL/WARN 分级；当前 0 FAIL / 6 WARN） |
| `build_instrument_map.py` | 生成 `config/instrument_map.csv`：交易品种 ↔ MC 品种归一化映射 + 五组分组 |
| `mc_alignment_core.py` | 共享对齐引擎：品种归一化、前置信号匹配、置信分档、方向映射；两个对齐脚本共用 |
| `mc_trade_full_analysis.py` | MC 信号 × 全部 9,051 笔交易全量对齐，产出明细 + 12 张汇总产物 |
| `mc_trade_alignment.py` | 简版对齐调试脚本，与全量版逐列同口径（共用 `mc_alignment_core.py`） |
| `verify_alignment_summaries.py` | 由对齐明细复算各汇总表并逐值比对（容差 0.02） |
| `audit_alignment.py` | 分层抽 20 笔核验品种/时间/方向三规则，落 `audit_sample.csv` 与 `AUDIT.md`（当前 20/20） |
| `analyze_mc_history.py` | 汇总 MC 日频 JSON 信号 → `mc_analysis_report.csv`（3,770 条 × 20 列，30 品种）与高置信集 `mc_analysis_highconf.csv`（1,653 条） |
| `analyze_win_sizing.py` | 赢面（TP 命中概率）× 仓位管理分层切面与反事实模拟 → `data/processed/win_sizing/` |
| `build_dashboard.py` | 读取 win_sizing 产物，渲染离线单文件 HTML 看板 `reports/win_sizing_dashboard.html` |
| `analyze_fcv2.py` | FCv2 策略日志阶段统计（临时分析视图） |
| `compare_live_backtest.py` | FCv2 实盘 vs 回测日志对比（临时分析视图） |
| `parse_logs.py` / `parse_logs_v2.py` | 机器人运行日志（fx_bot / fcv2 等规则）解析 → `logs_all.parquet` / `logs_all.csv` |

### 辅助运维脚本

| 脚本 | 用途 |
| --- | --- |
| `scripts/server/pack_and_clean.sh` | 服务器端：扫描日志目录 → 打包 → 可选清理原文件 |
| `scripts/client/pull_logs.sh` | MacBook 端：scp 拉取 → 自动解压 → 清理压缩包 |
| `scripts/backup_logs.sh` | 服务器日志 rsync 备份到外接硬盘 |

---

## 📁 目录结构（真实现状，2026-12-14）

```
DeepLogTrace/
├── README.md                      ← 本文件
├── start.sh                       ← 一键启动（Streamlit / FastAPI 骨架）
├── requirements.txt               ← Python 依赖
├── mc_analysis_report.csv         ← MC 信号汇总 3,770 条 × 20 列（30 品种）
├── mc_analysis_highconf.csv       ← 高置信（≥0.55）信号 1,653 条
│
├── scripts/                       ← 主线分析脚本（见上表；仓库根调用）
│   ├── analyze_trades.py / validate_dataset.py / build_instrument_map.py
│   ├── mc_alignment_core.py / mc_trade_full_analysis.py / mc_trade_alignment.py
│   ├── verify_alignment_summaries.py / audit_alignment.py
│   ├── analyze_mc_history.py / analyze_win_sizing.py / build_dashboard.py
│   ├── analyze_fcv2.py / compare_live_backtest.py
│   ├── parse_logs.py / parse_logs_v2.py
│   ├── backup_logs.sh
│   ├── server/pack_and_clean.sh   ← 服务器打包（辅助日志收集）
│   └── client/pull_logs.sh         ← MacBook 拉取解压（辅助日志收集）
│
├── data/
│   ├── raw/
│   │   ├── ai_training_cnn/daily_results/daily_results_profile{1..4}/
│   │   │   └── *.csv               ← 64 个日交易 CSV（原始台账，只读）
│   │   ├── ai_training_cnn/logs/   ← 120 个机器人运行日志文件
│   │   └── gemini_ai/              ← MC 日信号 JSON + 日志（D4 接入范围）
│   ├── processed/
│   │   ├── ai_training_cnn/
│   │   │   ├── all_trades.parquet  ← 9,051 笔 × 27 列（v2，闭合口径为主）
│   │   │   ├── all_trades.csv      ← 同口径 CSV 版
│   │   │   ├── performance_summary.csv      ← 分 profile 汇总
│   │   │   ├── account_group_summary.csv    ← live_101 / live_small_001 分组汇总
│   │   │   ├── instrument_analysis.csv      ← 品种盈亏汇总
│   │   │   ├── session_analysis.csv         ← 时段表现汇总
│   │   │   ├── logs_all.parquet / logs_all.csv   ← 解析后机器人日志
│   │   │   ├── fcv2_analysis.txt / parse_report.csv
│   │   └── mc/
│   │   │   ├── mc_trade_full_report.csv     ← 对齐明细 9,051 行 × 41 列
│   │   │   ├── mc_trade_alignment_result.csv ← 简版同口径明细
│   │   │   ├── summary_*.csv（11 张）+ summary_counterfactual.json（1 张）← 12 张汇总产物
│   │   │   ├── audit_sample.csv / AUDIT.md  ← 20 笔抽样审计记录
│   │   │   └── README.md                    ← 对齐产物口径说明（引用数字前必读）
│   │   ├── win_sizing/             ← 赢面 × 仓位 18 个切面产物（CSV / JSON）
│   │   └── validation_report.json  ← 数据集校验报告（0 FAIL / 6 WARN）
│   ├── logs/                       ← 占位目录（辅助日志链路）
│   └── vector_db/                  ← 占位目录（冻结项，本期不写入）
│
├── config/
│   ├── instrument_map.csv          ← 30 品种归一化映射；五组：jpy 7 / eur 6 / gbp 5 / chf 4 / commodity 8
│   └── settings.py                 ← 平台层配置（冻结 ML 项为主；主线脚本直接读 CSV/Parquet）
│
├── tests/
│   ├── test_mc_alignment_core.py   ← 对齐引擎单测（6/6 通过）
│   ├── test_ingestion.py / test_embedding.py  ← 空占位（冻结项，未启用）
│
├── app/
│   ├── api.py                      ← FastAPI 骨架（F4-3 落实只读端点，无下单操作）
│   └── dashboard.py                ← 当前 win_sizing 视图；F4 扩展为四页签只读看板
│
├── src/                            ← ⛔ 冻结候选、未启用：ingestion/embedding/anomaly/search/llm_analyzer 均为空文件；
│                                   ← 仅 utils.py 保留设备检测工具；本期不作为下一步开发对象
├── models/                         ← 模型占位（冻结项）
├── reports/
│   └── win_sizing_dashboard.html   ← 离线只读看板；F3 周报落 reports/weekly/、规则报告落 reports/rules/
├── docs/                           ← SCHEMA.md、技术路线、开发计划（计划文档由编排者统一维护）
└── venv/                           ← 本地虚拟环境（不入库）
```

---

## 🧮 口径声明（D2 正式口径，2026-12-14 确认）

引用任何 P&L 数字前必须遵守以下口径（完整定义见 `docs/SCHEMA.md` §5 与 `data/processed/mc/README.md` §3）：

1. **金额单位（D2-1）**：`realized_pl` / `closed_pl` / `floating_pl` 均为**账户记账货币 SGD 金额**；OANDA 口径下 **1 unit ≈ 1 SGD**；`pips`（点数）列不得与金额混用。
2. **主力仓规模（D2-2）**：`live_101` 组主力 `units=10,000` 即约 **10,000 SGD 仓位规模**（另有 2,500 / 5,000 等变体）。
3. **小额实盘组（D2-3）**：`live_small_001`（569 笔，units 1 / 2 / 4 / 1,000 混合）为**真金白银小额实盘账户，非模拟仓**；与 `live_101`（8,482 笔）量级相差约三个数量级，**两组 P&L 禁止跨组相加或直接比较**，分组数字只在 `account_group_summary.csv` 内分列展示。
4. **ACTIVE 浮动处理（D2-4）**：风控主口径 = **闭合样本（TP/SL）**：7,609 笔闭合交易，`closed_pl` 合计 **51,865.54 SGD**，闭合胜率 **67.76% = 5,156 / 7,609**；1,442 笔 ACTIVE 的浮动值记入 `floating_pl`（合计 **+1,912.58 SGD**），**单列展示，不计入合计 P&L、不进胜率分母**；描述性含浮动合计 53,778.11 SGD 仅供参考；F3 规则回测只使用 TP/SL 闭合样本。

勾稽关系：`closed_pl.sum() (51,865.54) + floating_pl.sum() (1,912.58) ≈ realized_pl.sum() (53,778.11)`，差额 >1 SGD 校验器判 FAIL。

---

## 📝 数据文件格式

| 格式 | 命名示例 | 内容说明 |
| --- | --- | --- |
| `.csv`（交易台账） | `2026-12-03_trade_log.csv` | 每日交易记录，由 `analyze_trades.py` 合并为 `all_trades.parquet` |
| `.csv`（信号汇总） | `mc_analysis_report.csv` | MC 日频信号快照（pair / verdict / edge_value / confidence …） |
| `.log` | `fx_bot_20261127.log` | 机器人纯文本运行日志，由 `parse_logs*.py` 解析 |
| `.jsonl` / `.json` | `exit_audit_*.jsonl`、`mc_D_all_pairs_*.json` | 状态审计行与 MC 日信号 JSON 快照 |

---

## ❓ 常见问题

### Q: 端口 8501 / 8123 连接不上？

A: 确认虚拟环境已激活 `source venv/bin/activate`，再运行 `./start.sh` 选择对应模式；主线六步分析命令不依赖这两个端口。

### Q: 提示 Permission denied / command not found？

A: 辅助脚本首次使用前加执行权限：`chmod +x scripts/server/pack_and_clean.sh scripts/client/pull_logs.sh scripts/backup_logs.sh`；主线 Python 脚本直接用 `./venv/bin/python scripts/....py` 调用即可。

### Q: 为什么必须在仓库根目录运行脚本？

A: `analyze_trades.py`、`parse_logs*.py` 等 legacy 脚本使用相对路径（如 `data/raw/...`），离开仓库根会找不到输入；核心对齐脚本虽自带仓库根定位，统一在根目录执行可避免口径漂移。

### Q: 数据会上传到云端吗？

A: 不会。解析、对齐、汇总与审计全部在本地完成；`../fx_monte_carlo/` 仅只读消费其产出的 MC 信号文件。

### Q: 为什么没有继续开发 `src/ingestion.py`（多格式日志解析器）？

A: 该模块属于 B 线通用日志平台，已按决策点 D1 **冻结为 Phase 5 候选**；`src/` 下 `ingestion.py` / `embedding.py` / `anomaly.py` / `search.py` / `llm_analyzer.py` 目前均为空文件。当前主线的日志解析由 `scripts/parse_logs_v2.py` 等脚本承担，交易台账解析由 `scripts/analyze_trades.py` 承担。

### Q: `live_small_001` 的盈亏为什么不能和 `live_101` 加总？

A: 两组仓位规模相差约三个数量级（D2-3），小额组单笔风险极小；跨组加总会扭曲 P&L 量级与胜率解读。分组口径见 `data/processed/ai_training_cnn/account_group_summary.csv`。

---

## 📌 下一步

**当前阶段 — F3：流水线自动化 + 规则回测（推进中，只读分析）**

- F3-1 `scripts/run_pipeline.sh`：从原始数据到报告产物的一键复现入口（对应 G2）
- F3-2 周报生成器 `scripts/build_weekly_report.py`：净值/回撤、品种贡献、时段贡献、信号有效性、反事实对比
- F3-3 R1 货币组相关性规则（L1 日频版本期交付）；F3-4 R2 高影响事件期降级评估；F3-5 R3 回撤熔断评估；F3-6 样本内外切分验证
- 所有规则产物只做“启用前 vs 启用后”对比，**不接下单执行**

**后续阶段 — F4：最小只读看板与服务化（与 F3 穿插推进）**

- F4-1 Streamlit 四个核心页签（概览/净值回撤、品种盈亏、时段表现、MC 置信分层）；F4-2 数据读取层；F4-3 `app/api.py` 四个只读端点；F4-4 规则结果页签（依赖 F3 产物，未就绪时占位）；F4-5 展示层冒烟测试
- 页面与 API 均为只读，**无任何下单/写操作入口**

**不在本期路线（冻结）**

- ⛔ `src/` 通用日志模块（ingestion / embedding / anomaly / search / LLM 根因分析）冻结为 Phase 5 远期候选，待主线产出真实日志分析需求后重估；当前不得作为待办列入本期计划。

---

> **DeepLogTrace — Local-first FX × MC review; data stays local, conclusions traceable to artifacts.**
> Doc Version: 0.3.0 | 2026-12-14
> F0-1 定位对齐修订：主线＝外汇实盘 × Monte Carlo 信号对齐复盘工作台；通用日志根因平台冻结为 Phase 5 候选；目录结构、脚本清单与验证链按真实产物更新。

---
