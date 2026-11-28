#!/bin/bash
# ============================================================
# 💻  CLIENT-SIDE ONLY — Run on your MacBook
# Location: scripts/client/pull_logs.sh
# Usage: ./scripts/client/pull_logs.sh <user@server> <remote_archive_path>
# Example: ./scripts/client/pull_logs.sh ubuntu@192.168.50.55 /home/ubuntu/projects/DeepLogTrace/deeplogtrace_archive_20261128.tar.gz
# ============================================================

set -e

# ── Help & Validation ───────────────────────────────────────────
show_help() {
    echo ""
    echo "╔══════════════════════════════════════════════════════════╗"
    echo "║   💻  DEEPLOGTRACE — CLIENT-SIDE DATA PULL TOOL         ║"
    echo "╚══════════════════════════════════════════════════════════╝"
    echo ""
    echo "💡 Run THIS script on YOUR MACBOOK, NOT on the server!"
    echo ""
    echo "Usage: ./scripts/client/pull_logs.sh <user@server> <remote_archive_path>"
    echo ""
    echo "Example:"
    echo "  ./scripts/client/pull_logs.sh ubuntu@192.168.50.55 \\"
    echo "      /home/ubuntu/projects/DeepLogTrace/deeplogtrace_archive_20261128.tar.gz"
    echo ""
    echo "First run: ./scripts/server/pack_and_clean.sh <data_dir>  ← ON SERVER!"
    echo ""
}

if [ $# -ne 2 ]; then
    show_help
    exit 1
fi

SERVER_ADDR="$1"
REMOTE_PATH="$2"
ARCHIVE_NAME=$(basename "$REMOTE_PATH")
DATA_DIR="./data/raw"

# ── Header ──────────────────────────────────────────────────────
echo ""
echo "╔══════════════════════════════════════════════════════════╗"
echo "║   💻  DEEPLOGTRACE — CLIENT-SIDE DATA PULL TOOL         ║"
echo "╚══════════════════════════════════════════════════════════╝"
echo ""
echo "  🖥️  Server:      $SERVER_ADDR"
echo "  📤 Remote file:  $REMOTE_PATH"
echo "  📂 Local dir:    $DATA_DIR"
echo ""

# ── Step 1: Prepare ─────────────────────────────────────────────
echo "━━━ Step 1/3 — Preparing local directory"
mkdir -p "$DATA_DIR"
cd "$DATA_DIR"
echo "   ✅ Ready at: $(pwd)"
echo ""

# ── Step 2: Download ────────────────────────────────────────────
echo "━━━ Step 2/3 — Downloading from server"
scp -i ~/.ssh/oracle.pem "$SERVER_ADDR:$REMOTE_PATH" ./
echo "   ✅ Download complete"
echo ""

# ── Step 3: Extract ────────────────────────────────────────────
echo "━━━ Step 3/3 — Extracting archive"
tar -xzf "$ARCHIVE_NAME"
rm "$ARCHIVE_NAME"
echo "   ✅ Extracted & archive cleaned up"
echo ""

# ── Done ────────────────────────────────────────────────────────
echo "═══════════════════════════════════════════════════════════"
echo "✅ ALL DONE! Files are ready:"
echo ""
ls -lh
echo ""
echo "📋 Next: Run your log parser in the Dashboard"
echo "   → http://127.0.0.1:8501"
echo ""
