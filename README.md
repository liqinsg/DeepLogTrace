# 📄 DeepLogTrace — 完整使用说明 (README.md)

---

# DeepLogTrace

> **Intelligent Log Analysis & Root Cause Tracing**
> Version: 0.2.1 | Local-first · Privacy-first · AI-powered

DeepLogTrace 是一个本地运行的日志智能分析平台。从原始日志到结构化解析、异常检测、语义检索、根因分析，全程数据不出本地，保护敏感信息安全。

---

## 📋 目录

- [项目概述](#-项目概述)
- [环境要求](#-环境要求)
- [快速开始](#-快速开始)
- [数据传输流程](#-数据传输流程-服务器--macbook)
- [目录结构](#-目录结构)
- [支持的文件格式](#-支持的文件格式)
- [常见问题](#-常见问题)

---

## 🎯 项目概述

- ✅ **本地优先**：所有数据和模型在本地运行，不上传云端
- ✅ **多格式解析**：`.log` / `.jsonl` / `.csv` 自动识别解析
- ✅ **Apple Silicon 优化**：MPS + MLX 硬件加速
- ✅ **模块化设计**：解析、检索、分析、可视化独立可用
- ✅ **服务器减负**：服务器仅打包输出，分析在本地 MacBook 完成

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

```bash
# 克隆/进入项目目录
cd ~/projects/DeepLogTrace

# 创建并激活虚拟环境
python3 -m venv venv
source venv/bin/activate

# 安装依赖
pip install -r requirements.txt
```

### 2️⃣ 启动服务

```bash
source venv/bin/activate
./start.sh
```

选择启动模式：

- `1` — 仅启动前端面板 (Streamlit) → [http://127.0.0.1:8501](http://127.0.0.1:8501)
- `2` — 仅启动后端 API (FastAPI) → [http://127.0.0.1:8123](http://127.0.0.1:8123)
- `3` — 同时启动两者（推荐）
- `0` — 退出

---

## 📦 数据传输流程（服务器 → MacBook）

### 🔄 整体流程

```
服务器(输出日志)         网络传输          MacBook(分析+可视化)
     │                        │                      │
     │  1. 打包               │                      │
     │  📦 pack_and_clean.sh  │                      │
     │───────────────────────▶│  2. scp 拉取         │
     │                        │────────────────────▶│  3. 解压+解析
     │                        │                      │  4. 分析+可视化
     │  ✅ 原始文件已清理      │                      │
```

### 🖥️ 第一步：服务器端 — 打包并释放空间

**在服务器上创建 `pack_and_clean.sh`：**

```bash
#!/bin/bash
# pack_and_clean.sh — 归档日志，传输后自动清理服务器空间
set -e

DATE_SUFFIX=$(date +%Y%m%d)
OUTPUT_FILE="deeplogtrace_archive_${DATE_SUFFIX}.tar.gz"

echo "📦 扫描文件..."
[ -d "logs" ] && echo "  ✅ logs/ 目录存在" && HAS_LOGS=1 || HAS_LOGS=0
[ -d "daily_results" ] && echo "  ✅ daily_results/ 目录存在" && HAS_RES=1 || HAS_RES=0

if [ $HAS_LOGS -eq 0 ] && [ $HAS_RES -eq 0 ]; then
    echo "❌ 未找到数据目录，退出"
    exit 1
fi

echo "📦 正在打包: $OUTPUT_FILE"
if [ $HAS_LOGS -eq 1 ] && [ $HAS_RES -eq 1 ]; then
    tar -czf "$OUTPUT_FILE" logs/ daily_results/
elif [ $HAS_LOGS -eq 1 ]; then
    tar -czf "$OUTPUT_FILE" logs/
else
    tar -czf "$OUTPUT_FILE" daily_results/
fi

SIZE=$(du -h "$OUTPUT_FILE" | cut -f1)
echo "✅ 打包完成: $OUTPUT_FILE ($SIZE)"

read -p "⚠️  删除服务器上的原始文件？(y/N): " CONFIRM
if [ "$CONFIRM" = "y" ] || [ "$CONFIRM" = "Y" ]; then
    [ $HAS_LOGS -eq 1 ] && rm -rf logs/ && echo "  ✅ logs/ 已删除"
    [ $HAS_RES -eq 1 ] && rm -rf daily_results/ && echo "  ✅ daily_results/ 已删除"
    echo "✅ 服务器空间已释放"
else
    echo "ℹ️  保留原始文件"
fi

echo ""
echo "📤 传输命令（在 MacBook 终端执行）："
echo "  scp ubuntu@你的服务器IP:~/projects/ai_training_cnn/$OUTPUT_FILE ~/projects/DeepLogTrace/data/raw/"
echo ""
```

**运行：**

```bash
chmod +x pack_and_clean.sh
./pack_and_clean.sh
```

### 💻 第二步：MacBook 端 — 拉取并解压

**在 MacBook 终端执行（替换服务器IP）：**

```bash
# 进入数据目录
cd ~/projects/DeepLogTrace/data/raw

# 拉取（修改 IP 和 路径）
scp ubuntu@192.168.x.x:~/projects/ai_training_cnn/deeplogtrace_archive_*.tar.gz ./

# 解压
tar -xzf deeplogtrace_archive_*.tar.gz

# 查看结果
ls -lh logs/ daily_results/
```

---

## 📁 目录结构

```
DeepLogTrace/
├── README.md               ← 本文件
├── start.sh                ← 一键启动脚本
├── requirements.txt        ← Python 依赖
├── src/                    # 核心模块
│   ├── ingestion.py        # ← 日志解析器
│   ├── features.py         # 特征工程
│   ├── anomaly.py          # 异常检测
│   ├── search.py           # 语义检索
│   └── utils.py            # 工具函数/硬件检测
├── app/                    # API + 前端
│   ├── api.py              # FastAPI 后端
│   └── dashboard.py        # Streamlit 面板
├── data/
│   ├── raw/                # ← 放从服务器拉下来的压缩包+解压内容
│   │   ├── logs/           # fx_bot*.log / *.jsonl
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

### Q: scp 提示 Permission denied？

A: 检查：1）服务器IP/用户名正确；2）服务器上文件路径正确；3）能正常 SSH 登录服务器

### Q: 服务器空间还是不够？

A: 修改 `pack_and_clean.sh`，确认删除了 `logs/` 和 `daily_results/`。压缩包用完后也可以删除，只保留 `data/raw/logs/` 和 `data/raw/daily_results/`

### Q: 数据会上传到云端吗？

A: **不会。** 所有解析、嵌入、分析都在本地 MacBook 完成，`offline_models: true` 确保模型只从本地加载，不联网下载。

### Q: 解压后文件名乱码？

A: 使用英文文件名，避免特殊字符。服务器端打包前不要在文件名中使用中文。

---

## 📌 下一步

- [ ] 编写 `src/ingestion.py` — 多格式日志解析器
- [ ] API 接入解析模块 — `/upload` `/logs/list` `/logs/parse`
- [ ] Dashboard 新增上传页面 — 选择文件 → 解析 → 预览结果

---

> **DeepLogTrace — Data stays local, insights stay yours.**
> Doc Version: 0.2.1 | 2026-11-28

---
