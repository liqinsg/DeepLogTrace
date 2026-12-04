#!/usr/bin/env bash
set -euo pipefail

# ============================================================
# 💾 DeepLogTrace — 服务器日志 rsync 备份到外接硬盘
# 用法: ./scripts/backup_logs.sh [--server <user@host>] [--project <name>|all]
# 示例: ./scripts/backup_logs.sh --server ubuntu@arm --project cnn
#       ./scripts/backup_logs.sh --project all
# ============================================================

# ── 默认值 ─────────────────────────────────────────────────────
SERVER="ubuntu@arm"
SSH_KEY="$HOME/.ssh/oracle.pem"
BACKUP_VOL="/Volumes/Seagate1TB"
PROJECT="cnn"

# ── 项目路径映射 ──────────────────────────────────────────────
declare -A PROJECT_PATHS=(
    ["cnn"]="/home/ubuntu/projects/ai_training_cnn/logs"
    ["gemini"]="/home/ubuntu/projects/gemini_ai/logs"
    ["oanda"]="/home/ubuntu/projects/forex_oanda_v7/logs"
    ["mc"]="/home/ubuntu/projects/fx_monte_carlo/mc_results"
)

# ── 解析命令行参数 ────────────────────────────────────────────
while [[ $# -gt 0 ]]; do
    case "$1" in
        --server)
            SERVER="$2"
            shift 2
            ;;
        --project)
            PROJECT="$2"
            shift 2
            ;;
        --dry-run)
            DRY_RUN=1
            shift
            ;;
        -h|--help)
            echo "用法: $0 [--server <user@host>] [--project <cnn|gemini|oanda|mc|all>] [--dry-run]"
            echo ""
            echo "项目列表:"
            echo "  cnn      → ai_training_cnn/logs"
            echo "  gemini   → gemini_ai/logs"
            echo "  oanda    → forex_oanda_v7/logs"
            echo "  mc       → fx_monte_carlo/mc_results"
            echo "  all      → 全部四个项目"
            exit 0
            ;;
        *)
            echo "❌ 未知参数: $1" >&2
            echo "用 --help 查看用法" >&2
            exit 1
            ;;
    esac
done

# ── 检查外接硬盘 ──────────────────────────────────────────────
if ! mount | grep -q " on $BACKUP_VOL "; then
    echo "❌ 备份硬盘未挂载: $BACKUP_VOL" >&2
    echo "请先连接外接硬盘再运行" >&2
    exit 1
fi

# ── 构建备份列表 ─────────────────────────────────────────────
BACKUP_PATHS=()

if [[ "$PROJECT" == "all" ]]; then
    for name in "${!PROJECT_PATHS[@]}"; do
        BACKUP_PATHS+=("${PROJECT_PATHS[$name]}")
    done
    DEST_SUFFIX="all_projects"
else
    if [[ -z "${PROJECT_PATHS[$PROJECT]:-}" ]]; then
        echo "❌ 未知项目: $PROJECT" >&2
        echo "可用项目: cnn, gemini, oanda, mc, all" >&2
        exit 1
    fi
    BACKUP_PATHS+=("${PROJECT_PATHS[$PROJECT]}")
    DEST_SUFFIX="$PROJECT"
fi

# ── 目标目录 ──────────────────────────────────────────────────
DEST="$BACKUP_VOL/oci_backup/arm/$DEST_SUFFIX"
mkdir -p "$DEST"

# ── 显示信息 ──────────────────────────────────────────────────
echo ""
echo "╔══════════════════════════════════════════════════════════╗"
echo "║   💾 DEEPLOGTRACE — 日志备份到外接硬盘                      ║"
echo "╚══════════════════════════════════════════════════════════╝"
echo ""
echo "🔑 服务器:    $SERVER"
echo "💾 备份位置:  $DEST"
echo "📂 项目:      $PROJECT"
echo "📋 待备份路径:"
for p in "${BACKUP_PATHS[@]}"; do
    echo "              $p"
done
if [[ -n "${DRY_RUN:-}" ]]; then
    echo "🧪 试运行模式: 仅预览，不实际传输"
fi
echo ""

# ── 执行 rsync ─────────────────────────────────────────────────
for REMOTE_PATH in "${BACKUP_PATHS[@]}"; do
    echo "━━━ 正在同步: $REMOTE_PATH"
    
    # 提取项目名作为本地目录名
    BASENAME=$(basename "$(dirname "$REMOTE_PATH")")/$(basename "$REMOTE_PATH")
    
    rsync -avzR ${DRY_RUN:+--dry-run} \
        -e "ssh -i $SSH_KEY" \
        "$SERVER:$REMOTE_PATH/" "$DEST/$BASENAME/"
    
    echo "✅ 完成: $REMOTE_PATH"
    echo ""
done

echo "═══════════════════════════════════════════════════════════"
echo "✅ 全部备份完成 → $DEST"
echo ""
