#!/bin/bash
# ============================================================
# 🖥️  SERVER-SIDE ONLY — Run on your Ubuntu server
# Location: scripts/server/pack_and_clean.sh
# Usage: ./scripts/server/pack_and_clean.sh <data_directory>
# Example: ./scripts/server/pack_and_clean.sh ~/projects/ai_training_cnn
# ============================================================

set -e

# ── Argument Check ──────────────────────────────────────────────
if [ $# -ne 1 ]; then
    echo ""
    echo "  🖥️  THIS IS THE SERVER-SIDE SCRIPT"
    echo "  Run it on your UBUNTU SERVER, NOT on your MacBook!"
    echo ""
    echo "❌ Usage: ./scripts/server/pack_and_clean.sh <data_directory>"
    echo "   Example: ./scripts/server/pack_and_clean.sh ~/projects/ai_training_cnn"
    echo ""
    exit 1
fi

DATA_DIR="$1"
DATA_DIR=$(cd "$DATA_DIR" && pwd) || {
    echo "❌ Directory not found: $DATA_DIR"
    exit 1
}

# ── Header ──────────────────────────────────────────────────────
echo ""
echo "╔══════════════════════════════════════════════════════════╗"
echo "║   🖥️  DEEPLOGTRACE — SERVER-SIDE ARCHIVE TOOL            ║"
echo "╚══════════════════════════════════════════════════════════╝"
echo ""
echo "📂 Data directory: $DATA_DIR"
echo ""

# ── Scan Directories ────────────────────────────────────────────
HAS_LOGS=0
HAS_RES=0

if [ -d "$DATA_DIR/logs" ]; then
    echo "  ✅ logs/              found"
    HAS_LOGS=1
else
    echo "  ⚠️  logs/              not found — skipping"
fi

if [ -d "$DATA_DIR/daily_results" ]; then
    echo "  ✅ daily_results/    found"
    HAS_RES=1
else
    echo "  ⚠️  daily_results/    not found — skipping"
fi

if [ $HAS_LOGS -eq 0 ] && [ $HAS_RES -eq 0 ]; then
    echo ""
    echo "❌ Nothing to archive. Exiting."
    exit 1
fi

# ── Create Archive ─────────────────────────────────────────────
DATE_SUFFIX=$(date +%Y%m%d)
OUTPUT_FILE="deeplogtrace_archive_${DATE_SUFFIX}.tar.gz"

echo ""
echo "📦 Creating archive: $OUTPUT_FILE"

PARENT_DIR=$(dirname "$DATA_DIR")
BASE_NAME=$(basename "$DATA_DIR")
cd "$PARENT_DIR"

ARCHIVE_PATHS=""
[ $HAS_LOGS -eq 1 ] && ARCHIVE_PATHS="$ARCHIVE_PATHS $BASE_NAME/logs"
[ $HAS_RES -eq 1 ] && ARCHIVE_PATHS="$ARCHIVE_PATHS $BASE_NAME/daily_results"

tar -czf "$OUTPUT_FILE" $ARCHIVE_PATHS
mv "$OUTPUT_FILE" "$OLDPWD/"
cd "$OLDPWD"

SIZE=$(du -h "$OUTPUT_FILE" | cut -f1)
FULL_REMOTE_PATH="$(pwd)/$OUTPUT_FILE"

echo "✅ Archive created successfully"
echo "   📁 File:  $FULL_REMOTE_PATH"
echo "   📊 Size:  $SIZE"
echo ""

# ── Cleanup Option ──────────────────────────────────────────────
read -p "⚠️  Delete original files from server? (y/N): " CONFIRM
if [ "$CONFIRM" = "y" ] || [ "$CONFIRM" = "Y" ]; then
    if [ $HAS_LOGS -eq 1 ]; then
        echo "  Deleting logs/ ..."
        rm -rf "$DATA_DIR/logs"
    fi
    if [ $HAS_RES -eq 1 ]; then
        echo "  Deleting daily_results/ ..."
        rm -rf "$DATA_DIR/daily_results"
    fi
    echo "✅ Original files removed. Server space freed up."
else
    echo "ℹ️  Original files kept at: $DATA_DIR"
fi

# ── Next Steps ──────────────────────────────────────────────────
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "📤 NEXT STEP — Run THIS command on YOUR MACBOOK:"
echo ""
echo "   cd ~/projects/DeepLogTrace"
echo "   ./scripts/client/pull_logs.sh ubuntu@YOUR_SERVER_IP $FULL_REMOTE_PATH"
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
