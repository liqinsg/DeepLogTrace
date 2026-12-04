
---

# 📄 DeepLogTrace — 完整使用说明 (README.md)

---

# DeepLogTrace

> **Intelligent Log Analysis & Root Cause Tracing**
> Version: 0.2.1 | Local-first · Privacy-first · AI-powered

DeepLogTrace 是一个本地运行的日志智能分析平台。从原始日志到结构化解析、异常检测、语义检索、根因分析，全程数据不出本地，保护敏感信息安全。服务器仅负责输出日志，分析在 MacBook 本地完成。

---

## 📋 目录

- [项目概述](#-%E9%A1%B9%E7%9B%AE%E6%A6%82%E8%BF%B0)
- [环境要求](#-%E7%8E%AF%E5%A2%83%E8%A6%81%E6%B1%82)
- [快速开始](#-%E5%BF%AB%E9%80%9F%E5%BC%80%E5%A7%8B)
- [数据传输流程](#-%E6%95%B0%E6%8D%AE%E4%BC%A0%E8%BE%93%E6%B5%81%E7%A8%8B-%E6%9C%8D%E5%8A%A1%E5%99%A8--macbook)
- [脚本说明](#-%E8%84%9A%E6%9C%AC%E8%AF%B4%E6%98%8E)
- [目录结构](#-%E7%9B%AE%E5%BD%95%E7%BB%93%E6%9E%84)
- [支持的文件格式](#-%E6%94%AF%E6%8C%81%E7%9A%84%E6%96%87%E4%BB%B6%E6%A0%BC%E5%BC%8F)
- [常见问题](#-%E5%B8%B8%E8%A7%81%E9%97%AE%E9%A2%98)

---

## 🎯 项目概述

- ✅ **本地优先**：所有数据和模型在本地运行，不上传云端
- ✅ **多格式解析**：`.log` / `.jsonl` / `.csv` 自动识别解析
- ✅ **Apple Silicon 优化**：MPS + MLX 硬件加速
- ✅ **模块化设计**：解析、检索、分析、可视化独立可用
- ✅ **服务器减负**：服务器仅打包输出，分析在本地 MacBook 完成
- ✅ **脚本与主程序分离**：运维脚本独立存放，不干扰核心代码

---

## 💻 环境要求

### MacBook (分析端)

- macOS 15+ / Apple Silicon (M6)
- Python 3.12+
- 内存：32GB+

### Linux 服务器 (数据源端)

- Ubuntu 22.04+ / ARM64
- 仅需：`tar`, `bash` — 无需 Python 环境

---

## 🚀 快速开始

### 1️⃣ 首次安装（MacBook）

```
# 克隆/进入项目目录
cd ~/projects/DeepLogTrace

# 创建并激活虚拟环境
python3 -m venv venv
source venv/bin/activate

# 安装依赖
pip install -r requirements.txt
```

### 2️⃣ 启动服务

```
source venv/bin/activate
./start.sh
```

选择启动模式：

- `1` — 仅启动前端面板 (Streamlit) → [http://127.0.0.1:8501](http://127.0.0.1:8501)
- `2` — 仅启动后端 API (FastAPI) → [http://127.0.0.1:8123](http://127.0.0.1:8123)
- `3` — 同时启动两者（推荐）
- `0` — 退出

### Docker

Docker Compose runs the API and Streamlit as separate services:

```bash
docker compose up --build
```

- Dashboard: [http://localhost:8501](http://localhost:8501)
- API docs: [http://localhost:8123/docs](http://localhost:8123/docs)
- Stop: `docker compose down` (persistent data and model cache are retained)
- To change the host ports, set `STREAMLIT_PORT` and/or `API_PORT`.
- Stop services started with `./start.sh` before using the default ports, or run alongside them with `STREAMLIT_PORT=18501 API_PORT=18123 docker compose up --build`.

The containers use CPU inference. Docker Desktop on macOS cannot pass Apple Metal/MPS or MLX through to Linux containers; run `./start.sh` directly on Apple Silicon to use MLX. The current `app/dashboard.py` is an empty scaffold, so the Streamlit service will show a blank page until the dashboard UI is implemented.

---

## 📦 数据传输流程（服务器 → MacBook）

### 🔄 整体流程

```
服务器(输出日志)         网络传输          MacBook(分析+可视化)
     │                        │                      │
     │  1. 打包               │                      │
     │  🖥️ scripts/server/pack_and_clean.sh <目录>   │
     │───────────────────────▶│  2. scp 拉取         │
     │                        │────────────────────▶│  3. 💻 scripts/client/pull_logs.sh <IP> <路径>
     │                        │                      │  4. 解压+解析
     │  ✅ 可选清理原文件      │                      │  5. 分析+可视化
```

---

### 🖥️ 第一步：服务器端 — 打包脚本

**文件位置：** `scripts/server/pack_and_clean.sh`

**服务器上运行：**

```
chmod +x scripts/server/pack_and_clean.sh
./scripts/server/pack_and_clean.sh ~/projects/ai_training_cnn
```

---

### 💻 第二步：MacBook 端 — 拉取脚本

**文件位置：** `scripts/client/pull_logs.sh`

**MacBook 上运行：**

```
chmod +x scripts/client/pull_logs.sh
./scripts/client/pull_logs.sh ubuntu@192.168.50.100 /home/ubuntu/projects/DeepLogTrace/deeplogtrace_archive_20261128.tar.gz
```

---

## 🛠️ 脚本说明

### 怎么区分在哪台机器运行？

| 脚本                        | 存放位置            | 在哪台机器运行？ | 终端提示符判断    | 功能                               |
| --------------------------- | ------------------- | ---------------- | ----------------- | ---------------------------------- |
| **pack_and_clean.sh** | `scripts/server/` | 🔴 服务器        | `ubuntu@arm:~$` | 扫描目录 → 打包 → 可选清理原文件 |
| **pull_logs.sh**      | `scripts/client/` | 🟢 MacBook       | `liqin@xxx:~$`  | scp 下载 → 自动解压 → 清理压缩包 |

> 💡 **判断口诀：看提示符！**
>
> - 看到 `ubuntu@` 开头 → 你在**服务器**上 → 用 `scripts/server/` 下的脚本
> - 看到你的用户名/MBP → 你在**本地MacBook**上 → 用 `scripts/client/` 下的脚本

---

## 📁 目录结构

```
DeepLogTrace/
├── README.md               ← 本文件
├── start.sh                ← 一键启动脚本
├── requirements.txt        ← Python 依赖
├── src/                    # 核心模块（主程序代码）
│   ├── ingestion.py        # ← 日志解析器
│   ├── features.py         # 特征工程
│   ├── anomaly.py          # 异常检测
│   ├── search.py           # 语义检索
│   ├── utils.py            # 工具函数/硬件检测
│   └── ...
├── app/                    # API + 前端
│   ├── api.py              # FastAPI 后端 :8123
│   └── dashboard.py        # Streamlit 面板 :8501
├── scripts/                # 🛠️ 运维脚本（独立存放，不干扰主程序）
│   ├── server/
│   │   └── pack_and_clean.sh    # 服务器端：打包+清理
│   └── client/
│       └── pull_logs.sh         # 客户端：拉取+解压
├── data/
│   ├── raw/                # ← 从服务器拉取的文件解压至此
│   │   ├── logs/           # fx_bot*.log / exit_audit*.jsonl / wide_range*.jsonl
│   │   └── daily_results/  # profile1-4/*.csv
│   ├── parsed/             # 解析输出（自动生成）
│   └── vector_db/          # 向量索引（自动生成）
├── config/                 # 配置文件
├── docs/                   # 技术文档
└── tests/                  # 单元测试
```

---

## 📝 支持的文件格式

| 格式       | 命名示例                      | 内容说明                           |
| ---------- | ----------------------------- | ---------------------------------- |
| `.log`   | `fx_bot_20261125.log`       | 纯文本日志，自动识别时间/级别/内容 |
| `.jsonl` | `exit_audit_20261125.jsonl` | 每行一个 JSON 对象，直接载入       |
| `.csv`   | `2026-11-25_trade_log.csv`  | 交易结果表，自动按日期合并         |

---

## ❓ 常见问题

### Q: 端口 8501 / 8123 连接不上？

A: 确认虚拟环境已激活 `source venv/bin/activate`，再运行 `./start.sh` 选择对应选项。关闭终端会停止服务，新开终端需要重新启动。

### Q: 提示 Permission denied / command not found？

A: 脚本首次使用前添加执行权限：

```
chmod +x scripts/server/pack_and_clean.sh
chmod +x scripts/client/pull_logs.sh
```

### Q: scp 提示 No such file or directory？

A: 复制**服务器脚本输出的完整路径**，不要只写文件名。例如：`/home/ubuntu/projects/DeepLogTrace/deeplogtrace_archive_20261128.tar.gz`

### Q: 服务器空间还是不够？

A: 运行 `pack_and_clean.sh` 时回答 `y` 删除原文件。MacBook 上解压后，压缩包会自动清理。

### Q: 数据会上传到云端吗？

A: **不会。** 所有解析、嵌入、分析都在本地 MacBook 完成，`offline_models: true` 确保模型只从本地加载，不联网下载。

### Q: 搞反了脚本位置会怎样？

A: 在服务器上跑 `pull_logs.sh` 会连不上；在 MacBook 上跑 `pack_and_clean.sh` 找不到目录。**看提示符再操作** — `ubuntu@` = 服务器，本地用户名 = MacBook。

---

## 📌 下一步

- 编写 `src/ingestion.py` — 多格式日志解析器
- API 接入解析模块 — `/upload` `/logs/list` `/logs/parse`
- Dashboard 新增上传页面 — 选择文件 → 解析 → 预览结果

---

> **DeepLogTrace — Data stays local, insights stay yours.**
> Doc Version: 0.2.1 | 2026-11-28

---
