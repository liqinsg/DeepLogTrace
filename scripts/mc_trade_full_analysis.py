#!/usr/bin/env python3
"""
mc_trade_full_analysis.py — F2-1 修复版：MC 信号 × 全部交易的完整对齐分析

修复要点（F2-1）：
  · 删除重复的第二个 `if __name__ == "__main__"` 块
  · 不再依赖根目录手工 trades.csv，直接读取 all_trades.parquet
  · 品种归一化、信号匹配、置信分档统一走共享引擎 mc_alignment_core.py（F2-2）

用法（仓库根目录）：
  python scripts/mc_trade_full_analysis.py
  python scripts/mc_trade_full_analysis.py --trades data/processed/ai_training_cnn/all_trades.parquet

输出：
  明细 data/processed/mc/mc_trade_full_report.csv（每笔交易 + 对齐列）
  汇总 data/processed/mc/summary_*.csv（8 个分析模块的落盘结果）
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from mc_alignment_core import (
    ROOT,
    DEFAULT_MC_REPORT,
    DEFAULT_TRADES,
    THRESHOLD_HIGH,
    align_trades,
    attach_instrument_group,
    load_mc_signals,
    load_trades,
)

OUT_DIR = ROOT / "data" / "processed" / "mc"

# 持仓时长分桶（小时），与策略短线特征匹配
HOLD_BUCKETS = [(-np.inf, 2, "<2h"), (2, 6, "2-6h"), (6, 12, "6-12h"), (12, np.inf, ">12h")]


def hold_bucket(hours: float) -> str:
    if pd.isna(hours):
        return "unknown"
    for lo, hi, label in HOLD_BUCKETS:
        if lo <= hours < hi:
            return label
    return "unknown"


# ─── 分析模块 ─────────────────────────────────────────────────────
def agg_block(df: pd.DataFrame, key: str) -> pd.DataFrame:
    g = df.groupby(key, dropna=False).agg(
        trades=("realized_pl", "count"),
        win_rate_pct=("win", lambda s: round(s.mean() * 100, 2)),
        avg_pl=("realized_pl", lambda s: round(s.mean(), 2)),
        total_pl=("realized_pl", lambda s: round(s.sum(), 2)),
    )
    return g.sort_values("total_pl", ascending=False).reset_index()


def report_band(aligned: pd.DataFrame) -> pd.DataFrame:
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2, "VERY_LOW": 3, "NO_DATA": 4}
    g = agg_block(aligned, "confidence_band")
    g["_o"] = g["confidence_band"].map(order).fillna(9)
    return g.sort_values("_o").drop(columns="_o")


def report_direction(aligned: pd.DataFrame) -> pd.DataFrame:
    matched = aligned[aligned["mc_found"]].copy()
    g = agg_block(matched, "direction_match")
    g["direction_match"] = g["direction_match"].map({True: "aligned", False: "counter"})
    return g


def report_fib(aligned: pd.DataFrame) -> pd.DataFrame:
    return agg_block(aligned[aligned["mc_found"]], "mc_fib_zone")


def report_pair(aligned: pd.DataFrame) -> pd.DataFrame:
    return agg_block(aligned, "instrument")


def report_hold(aligned: pd.DataFrame) -> pd.DataFrame:
    d = aligned[aligned["close_time"].notna()].copy()
    d["open_hours"] = (d["close_time"] - d["open_time"]).dt.total_seconds() / 3600
    d["hold_bucket"] = d["open_hours"].apply(hold_bucket)
    g = agg_block(d, "hold_bucket")
    order = {label: i for i, (_, _, label) in enumerate(HOLD_BUCKETS)}
    order["unknown"] = 9
    g["_o"] = g["hold_bucket"].map(order)
    return g.sort_values("_o").drop(columns="_o")


def report_exit(aligned: pd.DataFrame) -> pd.DataFrame:
    return agg_block(aligned, "exit_reason")


def report_counterfactual(aligned: pd.DataFrame) -> dict:
    """反事实：高置信 + 信号同向 + 有边际子集 vs 全量。
    total_pl 为描述性口径（含 ACTIVE 浮动）；closed_total_pl 为 TP/SL 闭合口径（风控主口径，D2 2026-12-14）。"""
    d = aligned
    closed = d["closed_pl"] if "closed_pl" in d.columns else pd.Series(dtype=float)
    total = dict(
        trades=len(d),
        total_pl=round(d["realized_pl"].sum(), 2),
        closed_total_pl=round(closed.sum(), 2),
        win_rate_pct=round(d["win"].mean() * 100, 2),
    )
    filtered = d[d["high_confidence"] & d["direction_match"] & d["has_edge"]]
    subset = dict(
        trades=len(filtered),
        total_pl=round(filtered["realized_pl"].sum(), 2),
        closed_total_pl=round(filtered["closed_pl"].sum(), 2) if "closed_pl" in filtered else None,
        win_rate_pct=round(filtered["win"].mean() * 100, 2) if len(filtered) else None,
    )
    counter = d[d["mc_found"] & ~(d["high_confidence"] & d["direction_match"])]
    counter_block = dict(
        trades=len(counter),
        total_pl=round(counter["realized_pl"].sum(), 2),
        closed_total_pl=round(counter["closed_pl"].sum(), 2) if "closed_pl" in counter else None,
        win_rate_pct=round(counter["win"].mean() * 100, 2) if len(counter) else None,
    )
    return {
        "all_trades": total,
        "high_conf_aligned_edge_only": subset,
        "remaining_trades": counter_block,
        "threshold_high_confidence": THRESHOLD_HIGH,
        "pl_convention": "closed_total_pl = TP/SL realized only (primary); total_pl includes ACTIVE floating (descriptive)",
    }


def _streak_and_dd(sub: pd.DataFrame) -> dict:
    """单账户子集：最长连亏（pl<0）与最大金额回撤（权益曲线峰值回撤）。"""
    if sub.empty:
        return {"trades": 0}
    longest = run = 0
    for p in sub["realized_pl"]:
        if p < 0:
            run += 1
            longest = max(longest, run)
        else:
            run = 0
    cum = sub["realized_pl"].cumsum()
    return {
        "trades": int(len(sub)),
        "total_pl": round(float(sub["realized_pl"].sum()), 2),
        "max_drawdown_pl": round(float((cum.cummax() - cum).max()), 2),
        "max_loss_streak": int(longest),
    }


def report_drawdown_streaks(aligned: pd.DataFrame) -> dict:
    """
    闭合交易：连败与回撤均按 account 分组计算（与 analyze_trades.py 的组内口径一致），
    避免把不同账户/组合的交易交错拼接成虚假长连败。各组结果取：笔数合计、
    合计 P&L、最大回撤（各组峰值回撤的最大值）、最长连败（各组最长值）。
    """
    closed = aligned[aligned["exit_reason"].isin(["TP", "SL"])].sort_values("open_time").copy()
    out = {}
    masks = {
        "all": pd.Series(True, index=closed.index),
        "high_conf_aligned": closed["high_confidence"] & closed["direction_match"],
        "others": ~(closed["high_confidence"] & closed["direction_match"]),
    }
    for label, mask in masks.items():
        sub = closed[mask]
        if sub.empty:
            out[label] = {"trades": 0}
            continue
        rows = [_streak_and_dd(g) for _, g in sub.groupby("account")]
        out[label] = {
            "trades": sum(r["trades"] for r in rows),
            "total_pl": round(sum(r["total_pl"] for r in rows), 2),
            "max_drawdown_pl": max(r["max_drawdown_pl"] for r in rows if "max_drawdown_pl" in r),
            "max_loss_streak": max(r["max_loss_streak"] for r in rows if "max_loss_streak" in r),
            "by_account": rows,
        }
    return out


# ─── 主流程 ──────────────────────────────────────────────────────
def report_match_coverage(aligned: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """F2-3：匹配状态总表 + 品种级覆盖（NO_DATA 单列原因）。"""
    status = aligned.groupby("match_status").size().rename("trades").reset_index()
    status["share_pct"] = (status["trades"] / len(aligned) * 100).round(2)
    by_pair = aligned.groupby(["instrument", "currency_group", "match_status"]).size().rename("trades").reset_index()
    pivot = by_pair.pivot_table(index=["instrument", "currency_group"], columns="match_status",
                                values="trades", fill_value=0).reset_index()
    pivot["total"] = pivot.drop(columns=["instrument", "currency_group"]).sum(axis=1)
    pivot["match_rate_pct"] = (pivot.get("MATCHED", 0) / pivot["total"] * 100).round(2)
    return status, pivot


def report_signal_age(aligned: pd.DataFrame) -> pd.DataFrame:
    """F2-4：信号新鲜度（signal_age_hours）总体分位 + 按置信档中位。"""
    age = aligned["signal_age_hours"].dropna()

    def row(slice_name: str, a: pd.Series) -> dict:
        return {
            "slice": slice_name, "trades": int(a.count()),
            "median_hours": round(a.median(), 2), "q25_hours": round(a.quantile(.25), 2),
            "q75_hours": round(a.quantile(.75), 2), "max_hours": round(a.max(), 2),
        }

    rows = [row("ALL", age)]
    for band, g in aligned.dropna(subset=["signal_age_hours"]).groupby("confidence_band"):
        rows.append(row(f"band:{band}", g["signal_age_hours"]))
    return pd.DataFrame(rows)


def report_pair_x_band(aligned: pd.DataFrame) -> pd.DataFrame:
    """F2-5④：品种 × 置信档 交叉（笔数、胜率、总 P&L、均 P&L）。"""
    g = aligned.groupby(["instrument", "currency_group", "confidence_band"]).agg(
        trades=("realized_pl", "count"),
        win_rate_pct=("win", lambda s: round(s.mean() * 100, 2)),
        avg_pl=("realized_pl", lambda s: round(s.mean(), 2)),
        total_pl=("realized_pl", lambda s: round(s.sum(), 2)),
    ).reset_index()
    return g.sort_values(["instrument", "total_pl"], ascending=[True, False])


def report_streaks_closed(aligned: pd.DataFrame) -> pd.DataFrame:
    """F2-5⑦：闭合交易按账户的最长连胜 / 连败 / 最大金额回撤。"""
    closed = aligned[aligned["exit_reason"].isin(["TP", "SL"])].sort_values("open_time")
    rows = []
    for acct, sub in closed.groupby("account"):
        win_run = loss_run = best_win = best_loss = 0
        for p in sub["realized_pl"]:
            if p > 0:
                win_run += 1; loss_run = 0; best_win = max(best_win, win_run)
            elif p < 0:
                loss_run += 1; win_run = 0; best_loss = max(best_loss, loss_run)
            else:
                win_run = loss_run = 0
        cum = sub["realized_pl"].cumsum()
        rows.append({
            "account": acct,
            "trades": int(len(sub)),
            "total_pl": round(float(sub["realized_pl"].sum()), 2),
            "max_win_streak": best_win,
            "max_loss_streak": best_loss,
            "max_drawdown_pl": round(float((cum.cummax() - cum).max()), 2),
        })
    return pd.DataFrame(rows).sort_values("total_pl", ascending=False)


def main() -> int:
    ap = argparse.ArgumentParser(description="MC × 全部交易完整对齐分析（F2-1）")
    ap.add_argument("--trades", type=Path, default=DEFAULT_TRADES)
    ap.add_argument("--mc-report", type=Path, default=DEFAULT_MC_REPORT)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR)
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)

    print("🔄 加载 MC 信号 ...")
    mc_df = load_mc_signals(args.mc_report)
    print(f"   {len(mc_df):,} 条信号 | {mc_df['timestamp'].min()} → {mc_df['timestamp'].max()}")

    print("🔄 加载交易明细 ...")
    trades = load_trades(args.trades)
    print(f"   {len(trades):,} 笔交易")

    aligned = attach_instrument_group(align_trades(mc_df, trades))
    matched_rate = aligned["mc_found"].mean() * 100
    print(f"🔗 对齐完成：命中 {aligned['mc_found'].sum():,} 笔（{matched_rate:.1f}%）")

    # 明细落盘
    detail_path = args.out_dir / "mc_trade_full_report.csv"
    aligned.to_csv(detail_path, index=False)

    # 八个分析模块的汇总表
    status_tab, pair_cov = report_match_coverage(aligned)
    modules = {
        "summary_band.csv": report_band(aligned),                      # ① 置信分档
        "summary_direction_match.csv": report_direction(aligned),      # ② 顺/逆信号
        "summary_fib.csv": report_fib(aligned),                        # ③ Fib 区
        "summary_pair_x_band.csv": report_pair_x_band(aligned),       # ④ 品种 × 信号质量
        "summary_hold_bucket.csv": report_hold(aligned),               # ⑤ 持仓时长
        "summary_exit_reason.csv": report_exit(aligned),               # ⑥ 出场原因
        "summary_streaks.csv": report_streaks_closed(aligned),        # ⑦ 连胜/连败/回撤
        "summary_pair.csv": report_pair(aligned),
        "summary_match_status.csv": status_tab,                        # F2-3 覆盖统计
        "summary_pair_coverage.csv": pair_cov,
        "summary_signal_age.csv": report_signal_age(aligned),          # F2-4 信号年龄
    }
    for fname, table in modules.items():
        table.to_csv(args.out_dir / fname, index=False)

    cf = report_counterfactual(aligned)
    dd = report_drawdown_streaks(aligned)
    (args.out_dir / "summary_counterfactual.json").write_text(
        json.dumps({"counterfactual": cf, "drawdown_streaks": dd}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # 控制台摘要
    print("\n" + "=" * 72)
    print("📊 MC × TRADE FULL ALIGNMENT — SUMMARY")
    print("=" * 72)
    print("\n[匹配覆盖]", status_tab.to_string(index=False))
    print("\n[1] 置信分档（confidence band）")
    print(modules["summary_band.csv"].to_string(index=False))
    print("\n[2] 方向对齐（direction match, matched only）")
    print(modules["summary_direction_match.csv"].to_string(index=False))
    print("\n[4] 品种 × 置信档（前 12 行，按总 P&L）")
    print(modules["summary_pair_x_band.csv"].head(12).to_string(index=False))
    print("\n[7] 连胜/连败（闭合交易，按账户）")
    print(modules["summary_streaks.csv"].to_string(index=False))
    print("\n[8] 反事实（high-conf + aligned + edge）")
    print(json.dumps(cf, ensure_ascii=False, indent=2))

    print("\n💾 明细 →", detail_path)
    print("💾 汇总 →", args.out_dir)
    print("✅ F2 全量分析完成")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
