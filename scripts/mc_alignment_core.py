#!/usr/bin/env python3
"""
mc_alignment_core.py — F2-2 共享对齐引擎（MC 信号 × 实盘交易）

被 `mc_trade_alignment.py` 与 `mc_trade_full_analysis.py` 共同调用，
保证两套脚本对同一笔交易给出完全一致的匹配结果。

核心规则：
  1. 品种名归一化：EUR_USD / EURUSD=X / EURUSD → EURUSD
  2. 信号匹配：取该品种在开仓时刻之前（含同一时刻）最新一条 MC 快照；
     严格模式下无前置信号 → None（NO_PRIOR_SIGNAL），不使用更早快照兜底，避免误配。
  3. 置信分档：≥0.55 HIGH / ≥0.45 MEDIUM / ≥0.30 LOW / 其余 VERY_LOW；无信号 NO_DATA
  4. 方向对齐：long ↔ UP，short ↔ DOWN
  5. 记录 signal_age_hours（信号时间 → 开仓时间），供有效性衰减分析
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
# F1-7：MC 信号汇总由仓库根归位到 data/processed/mc/（analyze_mc_history.py 同目录输出）
DEFAULT_MC_REPORT = ROOT / "data" / "processed" / "mc" / "mc_analysis_report.csv"
DEFAULT_TRADES = ROOT / "data" / "processed" / "ai_training_cnn" / "all_trades.parquet"
DEFAULT_MAP_PATH = ROOT / "config" / "instrument_map.csv"

# 置信度阈值（与 analyze_mc_history.py 的 τ=0.55 对齐）
THRESHOLD_HIGH = 0.55
THRESHOLD_MED = 0.45
THRESHOLD_LOW = 0.30

# 方向映射：交易方向 → MC 信号方向
DIRECTION_TO_MC = {"LONG": "UP", "SHORT": "DOWN"}


# ─── 品种名归一化 ───────────────────────────────────────────────
def normalize_pair(pair: object) -> str:
    """EUR_USD / EURUSD=X / EURUSD / eur/usd → EURUSD（大写、无分隔符、无 =X 后缀）。"""
    s = str(pair).strip().upper()
    s = s.replace("=X", "")
    for ch in ("/", "_", "=", "-", " "):
        s = s.replace(ch, "")
    return s


# ─── MC 信号加载 ─────────────────────────────────────────────────
def load_mc_signals(path: Path | str = DEFAULT_MC_REPORT) -> pd.DataFrame:
    """读取 MC 历史信号汇总，解析时间戳并派生归一化品种列。"""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"MC report not found: {path}\n"
            f"Run scripts/analyze_mc_history.py first to build {path.name}."
        )
    df = pd.read_csv(path)
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True, errors="coerce")
    df = df.dropna(subset=["timestamp"]).copy()
    df["pair_short"] = df["pair"].apply(normalize_pair)
    df = df.sort_values("timestamp").reset_index(drop=True)
    return df


# ─── 单条信号匹配 ─────────────────────────────────────────────────
def find_mc_signal(
    mc_df: pd.DataFrame,
    pair: object,
    open_time: object,
    allow_fallback: bool = False,
) -> Optional[pd.Series]:
    """
    返回开仓时刻之前最新一条同品种信号。
    allow_fallback=False（默认，严格）：无前置信号返回 None。
    allow_fallback=True：无前置时退回该品种最早信号（仅调试用，不用于结论）。
    """
    p_short = normalize_pair(pair)
    mask = mc_df["pair_short"] == p_short
    if not mask.any():
        return None
    pair_df = mc_df[mask]
    open_ts = pd.to_datetime(open_time, utc=True, errors="coerce")
    if pd.isna(open_ts):
        return None
    prior = pair_df[pair_df["timestamp"] <= open_ts]
    if prior.empty:
        if allow_fallback:
            return pair_df.loc[pair_df["timestamp"].idxmin()]
        return None
    return prior.loc[prior["timestamp"].idxmax()]


# ─── 置信分档 ────────────────────────────────────────────────────
def confidence_band(score: object) -> str:
    if pd.isna(score):
        return "NO_DATA"
    try:
        s = float(score)
    except (TypeError, ValueError):
        return "NO_DATA"
    if s >= THRESHOLD_HIGH:
        return "HIGH"
    if s >= THRESHOLD_MED:
        return "MEDIUM"
    if s >= THRESHOLD_LOW:
        return "LOW"
    return "VERY_LOW"


def _signal_confidence(sig: pd.Series) -> float:
    """edge_value 优先；缺失时退回 confidence 列；都缺则 NaN。"""
    for col in ("edge_value", "confidence"):
        if col in sig.index and pd.notna(sig[col]):
            return float(sig[col])
    return np.nan


# ─── 全量对齐 ─────────────────────────────────────────────────────
def align_trades(
    mc_df: pd.DataFrame,
    trades_df: pd.DataFrame,
    allow_fallback: bool = False,
) -> pd.DataFrame:
    """
    逐笔对齐交易与 MC 信号。
    输出 = 原始交易列 + 对齐列：
      mc_found, match_status, mc_verdict, mc_confidence, mc_direction,
      mc_fib_zone, mc_fib_action, direction_match, confidence_band,
      high_confidence, has_edge, signal_age_hours
    match_status ∈ {MATCHED, NO_PRIOR_SIGNAL, NO_PAIR}
    """
    results = []
    for _, trade in trades_df.iterrows():
        row = trade.to_dict()
        open_ts = pd.to_datetime(trade.get("open_time"), utc=True, errors="coerce")
        sig = find_mc_signal(mc_df, trade.get("instrument"), open_ts, allow_fallback)

        if sig is None:
            status = "NO_PAIR" if not (mc_df["pair_short"] == normalize_pair(trade.get("instrument"))).any() \
                else "NO_PRIOR_SIGNAL"
            row.update({
                "mc_found": False,
                "match_status": status,
                "mc_verdict": None,
                "mc_confidence": np.nan,
                "mc_direction": None,
                "mc_fib_zone": None,
                "mc_fib_action": None,
                "direction_match": False,
                "confidence_band": "NO_DATA",
                "high_confidence": False,
                "has_edge": False,
                "signal_age_hours": np.nan,
            })
            results.append(row)
            continue

        direction = str(trade.get("direction", "")).upper()
        mc_dir = sig.get("argmax")
        dir_match = DIRECTION_TO_MC.get(direction) == mc_dir
        conf = _signal_confidence(sig)
        age_hours = (open_ts - sig["timestamp"]).total_seconds() / 3600 if pd.notna(open_ts) else np.nan

        row.update({
            "mc_found": True,
            "match_status": "MATCHED",
            "mc_verdict": sig.get("verdict"),
            "mc_confidence": round(conf, 4) if pd.notna(conf) else np.nan,
            "mc_direction": mc_dir,
            "mc_fib_zone": sig.get("fib_zone"),
            "mc_fib_action": sig.get("fib_action"),
            "direction_match": bool(dir_match),
            "confidence_band": confidence_band(conf),
            "high_confidence": bool(conf >= THRESHOLD_HIGH) if pd.notna(conf) else False,
            "has_edge": sig.get("verdict") != "NO_EDGE",
            "signal_age_hours": round(age_hours, 2) if pd.notna(age_hours) else np.nan,
        })
        results.append(row)

    out = pd.DataFrame(results)
    out["win"] = pd.to_numeric(out["realized_pl"], errors="coerce") > 0
    return out


# ─── 品种分组挂接（F1-8 / F2-3，配置表驱动）──────────────────────
def attach_instrument_group(df: pd.DataFrame, map_path: Path | str = DEFAULT_MAP_PATH) -> pd.DataFrame:
    """按 config/instrument_map.csv 给明细追加 currency_group 列；未命中标记 unmapped。"""
    mp = pd.read_csv(map_path)
    lookup = dict(zip(mp["normalized"], mp["currency_group"]))
    out = df.copy()
    out["currency_group"] = out["instrument"].map(
        lambda x: lookup.get(normalize_pair(x), "unmapped")
    )
    return out


# ─── 交易数据加载（parquet 优先，csv 兜底）────────────────────────
def load_trades(path: Path | str = DEFAULT_TRADES) -> pd.DataFrame:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Trades file not found: {path}")
    if path.suffix == ".csv":
        df = pd.read_csv(path)
    else:
        df = pd.read_parquet(path)
    df["open_time"] = pd.to_datetime(df["open_time"], utc=True, errors="coerce")
    if "close_time" in df.columns:
        df["close_time"] = pd.to_datetime(df["close_time"], utc=True, errors="coerce")
    df["realized_pl"] = pd.to_numeric(df["realized_pl"], errors="coerce")
    return df
