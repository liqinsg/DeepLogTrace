#!/usr/bin/env bash
# pull_logs.sh — 从 arm 服务器把项目数据拉回「原项目路径」（与服务器保持一致）
#
#   ./pull_logs.sh data     同步项目数据 → ~/projects/<项目>（默认；旧名 project 兼容）
#   ./pull_logs.sh system   /var/log + /etc → Seagate 备份盘（未挂接则跳过，不报错）
#   ./pull_logs.sh all      data + system
#
#   DRY_RUN=1 ./pull_logs.sh data     只显示将同步内容，不做任何改动
#   MIRROR=0  ./pull_logs.sh data     关闭删除（默认 MIRROR=1：与服务器一模一样）
#
# 目标一律是原始项目路径，不写入任何备份目录：
#   ai_training_cnn/{daily_results, daily_results_profile1..4, logs} → ~/projects/ai_training_cnn/
#   gemini_ai/logs                                                   → ~/projects/gemini_ai/logs/
#
# 注意：默认 MIRROR=1 会删除目标目录内「服务器没有」的文件（与服务器逐一致）；
#       若想保留本地额外/已轮转的日志，用 MIRROR=0 运行。

set -uo pipefail
PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:${PATH:-}"   # cron starts with a tiny PATH

# ---- config (override via environment) --------------------------------------
SERVER="${SERVER:-ubuntu@arm}"
SSH_KEY="${SSH_KEY:-$HOME/.ssh/oracle.pem}"
REMOTE_ROOT="${REMOTE_ROOT:-/home/ubuntu/projects}"
LOCAL_ROOT="${LOCAL_ROOT:-$HOME/projects}"

BACKUP_VOL="${BACKUP_VOL:-/Volumes/Seagate1TB}"
SYSTEM_DEST="${SYSTEM_DEST:-$BACKUP_VOL/oci_backup/arm}"

MIRROR="${MIRROR:-1}"
RSYNC="${RSYNC:-rsync}"
MODE="${1:-data}"
case "$MODE" in project) MODE=data ;; esac   # 兼容旧参数名

# openrsync(macOS 自带) 不支持 --dry-run/--delete 长名，使用 -n / --delete-during
SSH_CMD="ssh -i $SSH_KEY -o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=15 -o ServerAliveCountMax=3"
RSYNC_BASE=(-avz ${DRY_RUN:+-n})

ts() { date '+%F %T'; }

# ---- 同步表：远程相对路径 | 本地相对路径（均相对各自根目录）------------------
SYNC_MAP="
ai_training_cnn/daily_results|ai_training_cnn/daily_results
ai_training_cnn/daily_results_profile1|ai_training_cnn/daily_results_profile1
ai_training_cnn/daily_results_profile2|ai_training_cnn/daily_results_profile2
ai_training_cnn/daily_results_profile3|ai_training_cnn/daily_results_profile3
ai_training_cnn/daily_results_profile4|ai_training_cnn/daily_results_profile4
ai_training_cnn/logs|ai_training_cnn/logs
gemini_ai/logs|gemini_ai/logs
"

# ---- steps -------------------------------------------------------------------
pull_data() {
  local rc=0 rel_src rel_dst src dst opts
  while IFS='|' read -r rel_src rel_dst; do
    [ -z "$rel_src" ] && continue
    src="$SERVER:$REMOTE_ROOT/$rel_src/"
    dst="$LOCAL_ROOT/$rel_dst/"
    mkdir -p "$dst"
    opts=("${RSYNC_BASE[@]}")
    [ "$MIRROR" = "1" ] && opts+=(--delete-during)
    echo "[$(ts)] $src -> $dst"
    if ! "$RSYNC" "${opts[@]}" -e "$SSH_CMD" "$src" "$dst"; then
      echo "[$(ts)] ✗ 同步失败: $rel_src" >&2
      rc=1
    fi
  done <<< "$SYNC_MAP"
  return "$rc"
}

pull_system() {
  if ! mount | grep -q " on $BACKUP_VOL "; then
    echo "[$(ts)] 备份盘未挂接: $BACKUP_VOL — 跳过 system（不报错）"
    return 0
  fi
  mkdir -p "$SYSTEM_DEST"
  echo "[$(ts)] system logs: $SERVER:/var/log + /etc -> $SYSTEM_DEST"
  # -R 保留 /var/log 与 /etc 的路径结构；服务器端需免密 sudo
  # 此处不加 --delete：备份盘要保留历史日志
  "$RSYNC" "${RSYNC_BASE[@]}" -R -e "$SSH_CMD" --rsync-path="sudo rsync" \
    "$SERVER:/var/log" ":/etc" "$SYSTEM_DEST/"
}

# ---- single instance per mode (cron runs can overlap if a pull is slow) -------
case "$MODE" in data|system|all) ;; *) echo "usage: $0 [data|system|all]" >&2; exit 2 ;; esac
LOCK="${TMPDIR:-/tmp}/pull_logs.$MODE.lock"
if ! mkdir "$LOCK" 2>/dev/null; then
  echo "[$(ts)] already running ($LOCK) — skipping"
  exit 0
fi
trap 'rmdir "$LOCK" 2>/dev/null || true' EXIT

# ---- run ---------------------------------------------------------------------
rc=0
case "$MODE" in
  data)   pull_data   || rc=$? ;;
  system) pull_system || rc=$? ;;
  all)    pull_data   || rc=$?
          pull_system || rc=$? ;;
esac

if [ "$rc" -eq 0 ]; then echo "[$(ts)] done ($MODE)"; else echo "[$(ts)] finished with errors ($MODE, rc=$rc)" >&2; fi
exit "$rc"
