"""
DeepLogTrace — 数据源路径集中配置
=================================

三个外部数据源（不在本仓库内，由各自项目维护，通过自动探测定位）：
  1. ai_training_cnn     — 交易明细 (daily_results_profile*) + 运行日志 (logs/)
  2. fx_monte_carlo      — MC 信号 (mc_results/*.json)
  3. shadow 日志          — gemini_ai/logs 或 ai_training_cnn/logs

探测顺序（优先级从高到低）：
  环境变量 > ~/projects/<项目> > 父目录并列 > 仓库内默认相对路径

覆盖方式：
  export AI_TRAINING_CNN_DIR=/path/to/ai_training_cnn
  export MC_ARCHIVE_DIR=/path/to/fx_monte_carlo/mc_results
  export SHADOW_LOG_DIR=/path/to/gemini_ai/logs
"""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]


def _find(candidates: list, check_subpath: str | None = None) -> Path:
    """依次尝试候选路径，返回第一个通过校验的。
    若指定 check_subpath，则要求该子路径存在（用于校验目录内容而非仅目录存在）。
    """
    for p in candidates:
        if not p:
            continue
        pp = Path(p)
        if check_subpath:
            if (pp / check_subpath).exists():
                return pp
        elif pp.exists():
            return pp
    return Path(candidates[-1])  # fallback to last candidate


# ── 1. ai_training_cnn（交易明细 + 运行日志）─────────────────────────────
AI_TRAINING_CNN_DIR = _find([
    os.environ.get("AI_TRAINING_CNN_DIR"),
    Path.home() / "projects" / "ai_training_cnn",
    BASE_DIR.parent / "ai_training_cnn",
    BASE_DIR / "data" / "raw" / "ai_training_cnn",
], check_subpath="daily_results_profile1")

# daily_results_profile1..4 直接位于 AI_TRAINING_CNN_DIR 根下
AI_DAILY_RESULTS_DIR = AI_TRAINING_CNN_DIR
AI_LOGS_DIR = AI_TRAINING_CNN_DIR / "logs"

# ── 2. fx_monte_carlo / mc_results（MC 信号 JSON）────────────────────────
MC_RESULTS_DIR = _find([
    os.environ.get("MC_ARCHIVE_DIR"),
    Path.home() / "projects" / "fx_monte_carlo" / "mc_results",
    BASE_DIR.parent / "fx_monte_carlo" / "mc_results",
    BASE_DIR / "mc_results",
])

# ── 3. shadow 日志（gemini_ai 优先，回退到 ai_training_cnn/logs）────────
SHADOW_LOG_DIR = _find([
    os.environ.get("SHADOW_LOG_DIR"),
    Path.home() / "projects" / "gemini_ai" / "logs",
    AI_LOGS_DIR,
    BASE_DIR / "data" / "raw" / "gemini_ai" / "logs",
])

# ── 输出目录（本仓库内，固定）─────────────────────────────────────────────
PROCESSED_DIR = BASE_DIR / "data" / "processed"
RAW_DIR = BASE_DIR / "data" / "raw"


def report() -> str:
    """返回当前解析到的数据源路径（用于启动时打印）。"""
    lines = [
        f"  ai_training_cnn : {AI_TRAINING_CNN_DIR}  {'✓' if AI_DAILY_RESULTS_DIR.exists() else '✗'}",
        f"  ai_training logs: {AI_LOGS_DIR}  {'✓' if AI_LOGS_DIR.exists() else '✗'}",
        f"  mc_results      : {MC_RESULTS_DIR}  {'✓' if MC_RESULTS_DIR.exists() else '✗'}",
        f"  shadow_logs     : {SHADOW_LOG_DIR}  {'✓' if SHADOW_LOG_DIR.exists() else '✗'}",
    ]
    return "\n".join(lines)
