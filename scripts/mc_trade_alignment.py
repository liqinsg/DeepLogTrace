#!/usr/bin/env python3
"""
mc_trade_alignment.py — 简版 MC 信号 × 交易对齐报告（F2-2 共享引擎上层）

改造说明：
  · 品种归一化 / 信号匹配 / 置信分档统一调用 mc_alignment_core.py，
    与 mc_trade_full_analysis.py 对同一笔交易给出一致结果
  · 删除内嵌粘贴 CSV 示例，默认读取 all_trades.parquet，可用 --trades 覆盖
  · 输出固定到 data/processed/mc/mc_trade_alignment_result.csv

用法：
  python scripts/mc_trade_alignment.py
  python scripts/mc_trade_alignment.py --trades path/to/trades.parquet
"""

from __future__ import annotations

import argparse
from pathlib import Path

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

OUT_PATH = ROOT / "data" / "processed" / "mc" / "mc_trade_alignment_result.csv"


def agg(df: pd.DataFrame, key: str) -> pd.DataFrame:
    return df.groupby(key, dropna=False).agg(
        trades=(key, "size"),
        win_rate_pct=("win", lambda s: round(s.mean() * 100, 2)),
        avg_pl=("realized_pl", "mean"),
        total_pl=("realized_pl", "sum"),
    ).sort_values("total_pl", ascending=False).round(2).reset_index()


def print_report(df: pd.DataFrame) -> None:
    total, matched = len(df), int(df["mc_found"].sum())
    print("\n" + "=" * 72)
    print("📊 TRADE × MC SIGNAL — ALIGNMENT REPORT（简版）")
    print("=" * 72)
    print(f"Total Trades: {total:,} | MC Matched: {matched:,} ({matched/total*100:.1f}%)")
    print(f"Date Range: {df['open_time'].min()} → {df['open_time'].max()}")
    print(f"High-confidence threshold: ≥{THRESHOLD_HIGH:.2f}")

    print("\n📌 1. Performance BY CONFIDENCE BAND")
    print(agg(df, "confidence_band").to_string(index=False))

    print("\n📌 2. Performance EDGE vs NO-EDGE (matched only)")
    print(agg(df[df["mc_found"]], "has_edge").to_string(index=False))

    print("\n📌 3. Performance DIRECTION MATCH (matched only)")
    print(agg(df[df["mc_found"]], "direction_match").to_string(index=False))

    print("\n📌 4. Performance BY FIBONACCI ZONE")
    print(agg(df[df["mc_found"]], "mc_fib_zone").to_string(index=False))

    print("\n📌 5. Performance BY CURRENCY PAIR")
    print(agg(df, "instrument").to_string(index=False))

    print("\n📌 6. Performance BY EXIT REASON")
    print(agg(df, "exit_reason").to_string(index=False))

    print("\n📌 7. 💡 THE DISCIPLINE CHECK")
    total_pl = df["realized_pl"].sum()
    bad = df[~df["high_confidence"]]
    bad_pnl = bad["realized_pl"].sum()
    print(f"   Total P&L Period: {total_pl:,.2f}")
    print(f"   Non-high-confidence trades entered: {len(bad):,} → P&L: {bad_pnl:,.2f}")
    high = df[df["high_confidence"]]
    print(f"   High-confidence subset: {len(high):,} trades → P&L: {high['realized_pl'].sum():,.2f} "
          f"(win {high['win'].mean()*100:.1f}%)")
    if bad_pnl < 0:
        print(f"   🎯 Avoiding non-high-confidence trades would have removed {bad_pnl:,.2f} P&L.")


def main() -> int:
    ap = argparse.ArgumentParser(description="简版 MC × 交易对齐报告")
    ap.add_argument("--trades", type=Path, default=DEFAULT_TRADES)
    ap.add_argument("--mc-report", type=Path, default=DEFAULT_MC_REPORT)
    args = ap.parse_args()

    print("🔍 Loading MC signals...")
    mc_df = load_mc_signals(args.mc_report)
    print(f"✅ {len(mc_df):,} signals loaded")

    trades = load_trades(args.trades)
    print(f"✅ {len(trades):,} trades loaded")

    print("🔗 Matching trades to MC signals...")
    result = attach_instrument_group(align_trades(mc_df, trades))

    print_report(result)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(OUT_PATH, index=False)
    print(f"\n💾 Full results → {OUT_PATH}")
    print("✅ Analysis complete!\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
