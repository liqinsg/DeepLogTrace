#!/bin/bash
# ============================================================
# 💻  CLIENT-SIDE ONLY — Run on MacBook
# 可用名称: cnn   → /home/ubuntu/projects/ai_training_cnn
#          gemini → /home/ubuntu/projects/gemini_ai
#          oanda  → /home/ubuntu/projects/forex_oanda_v7
# 用法: ./scripts/client/pull_logs.sh <user@server> <名称>
# 示例: ./scripts/client/pull_logs.sh ubuntu@arm cnn
# ============================================================

set -e

SSH_KEY="$HOME/.ssh/oracle.pem"

# ── 参数检查 ───────────────────────────────────────────────────
if [ $# -ne 2 ]; then
    echo ""
    echo "╔══════════════════════════════════════════════════════════╗"
    echo "║   💻  DEEPLOGTRACE — 远程打包→拉取→覆盖更新              ║"
    echo "╚══════════════════════════════════════════════════════════╝"
    echo ""
    echo "🔑 SSH密钥: $SSH_KEY"
    echo ""
    echo "可用名称（服务器端路径）:"
    echo "  cnn   → /home/ubuntu/projects/ai_training_cnn"
    echo "  gemini → /home/ubuntu/projects/gemini_ai"
    echo "  oanda  → /home/ubuntu/projects/forex_oanda_v7"
    echo ""
    echo "用法: ./scripts/client/pull_logs.sh <user@server> <名称>"
    echo "示例: ./scripts/client/pull_logs.sh ubuntu@arm cnn"
    echo ""
    exit 1
fi

if [ ! -f "$SSH_KEY" ]; then
    echo "❌ SSH私钥不存在: $SSH_KEY"
    exit 1
fi

SERVER_ADDR="$1"
INPUT_NAME="$2"

# ── 名称映射 — 服务器端绝对路径 ────────────────────────────────
case "$INPUT_NAME" in
    cnn)
        SERVER_DATA_DIR="/home/ubuntu/projects/ai_training_cnn"
        ;;
    gemini)
        SERVER_DATA_DIR="/home/ubuntu/projects/gemini_ai"
        ;;
    oanda)
        SERVER_DATA_DIR="/home/ubuntu/projects/forex_oanda_v7"
        ;;
    *)
        echo "❌ 未知名称: $INPUT_NAME"
        echo "可用名称: cnn, gemini, oanda"
        exit 1
        ;;
esac

ARCHIVE_NAME="deeplogtrace_archive.tar.gz"
SERVER_TMP_ARCHIVE="/tmp/${ARCHIVE_NAME}"
LOCAL_DATA_DIR="./data/raw"
TARGET_NAME=$(basename "$SERVER_DATA_DIR")

echo ""
echo "╔══════════════════════════════════════════════════════════╗"
echo "║   💻  DEEPLOGTRACE — 远程打包→拉取→覆盖更新              ║"
echo "╚══════════════════════════════════════════════════════════╝"
echo ""
echo "🔑 SSH密钥:    $SSH_KEY"
echo "🖥️  服务器:      $SERVER_ADDR"
echo "📛 名称:         $INPUT_NAME"
echo "📂 服务器路径:   $SERVER_DATA_DIR"
echo "📦 远程临时包:  $SERVER_TMP_ARCHIVE"
echo "💻 本地目录:    $LOCAL_DATA_DIR/$TARGET_NAME/"
echo "📌 策略:        服务器手动清理 · MacBook永久备份 · 覆盖不重复"
echo ""

# Step 1 — 远程打包到 /tmp
echo "━━━ 1/4 远程打包"
ssh -i "$SSH_KEY" "$SERVER_ADDR" "bash -s" <<EOF
set -e
DATA_DIR='$SERVER_DATA_DIR'
OUTPUT='$SERVER_TMP_ARCHIVE'

if [ ! -d "\$DATA_DIR" ]; then
    echo "❌ 目录不存在: \$DATA_DIR"
    exit 1
fi

HAS_LOGS=0
HAS_RES=0
[ -d "\$DATA_DIR/logs" ] && HAS_LOGS=1
[ -d "\$DATA_DIR/daily_results" ] && HAS_RES=1
if [ \$HAS_LOGS -eq 0 ] && [ \$HAS_RES -eq 0 ]; then
    echo "❌ 未找到 logs/ 或 daily_results/"
    exit 1
fi

rm -f "\$OUTPUT"
PARENT_DIR=\$(dirname "\$DATA_DIR")
BASE_NAME=\$(basename "\$DATA_DIR")
cd "\$PARENT_DIR"
ARCHIVE_PATHS=""
[ \$HAS_LOGS -eq 1 ] && ARCHIVE_PATHS="\$ARCHIVE_PATHS \$BASE_NAME/logs"
[ \$HAS_RES -eq 1 ] && ARCHIVE_PATHS="\$ARCHIVE_PATHS \$BASE_NAME/daily_results"
tar -czf "\$OUTPUT" \$ARCHIVE_PATHS
SIZE=\$(du -h "\$OUTPUT" | cut -f1)
echo "✅ 打包完成: \$OUTPUT (\$SIZE)"
echo "🔒 服务器原始数据: 未改动 — 由你手动管理空间"
EOF
echo ""

# Step 2 — 下载
echo "━━━ 2/4 下载到 MacBook"
mkdir -p "$LOCAL_DATA_DIR"
cd "$LOCAL_DATA_DIR"
scp -i "$SSH_KEY" "$SERVER_ADDR:$SERVER_TMP_ARCHIVE" ./
echo "✅ 下载完成"
echo ""

# Step 3 — 清理服务器 /tmp
echo "━━━ 3/4 清理服务器临时包"
ssh -i "$SSH_KEY" "$SERVER_ADDR" "rm -f $SERVER_TMP_ARCHIVE && echo '✅ 服务器 /tmp 临时包已删除'"
echo ""

# Step 4 — 解压覆盖
echo "━━━ 4/4 解压覆盖更新"
tar -xzf "$ARCHIVE_NAME"
rm "$ARCHIVE_NAME"
echo "✅ 解压完成，本地压缩包已清理"
echo ""

echo "═══════════════════════════════════════════════════════════"
echo "✅ 同步完成！"
echo ""
echo "📂 位置: $LOCAL_DATA_DIR/$TARGET_NAME/"
ls -lh "$TARGET_NAME/"
echo ""
echo "💡 新文件补充 · 同名更新 · MacBook原有文件保留"
echo ""
