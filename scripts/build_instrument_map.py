#!/usr/bin/env python3
"""
build_instrument_map.py — F1-8 / F2-3 品种归一化映射表生成器

产出 `config/instrument_map.csv`，覆盖：
  · 交易明细 13 个品种（`all_trades.parquet.instrument`，下划线风格 `EUR_USD`）
  · MC 信号 30 个品种（`data/processed/mc/mc_analysis_report.csv.pair`，`EURUSD=X` 风格；F1-7 已从根目录归位）

字段：
  normalized   归一化主键（如 EURUSD，两源共用）
  trade_symbol 交易侧原始名（不在交易集为空）
  mc_symbol    MC 侧原始名（不在 MC 集为空）
  base / quote 三字母基准币 / 报价币
  currency_group 粗桶：jpy / eur / gbp / chf / commodity（供 F3-3 相关性分桶）

分组规则（与计划 §F3-3 R1-L1 一致）：
  quote=JPY          → jpy
  base=EUR           → eur
  base=GBP           → gbp
  quote=CHF          → chf
  其余（USD 主对、AUD/NZD/CAD 商品货币交叉）→ commodity
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from mc_alignment_core import DEFAULT_MC_REPORT, DEFAULT_TRADES, normalize_pair, ROOT

OUT_PATH = ROOT / "config" / "instrument_map.csv"


def split_pair(normalized: str) -> tuple[str, str]:
    return normalized[:3], normalized[3:]


def currency_group(base: str, quote: str) -> str:
    if quote == "JPY":
        return "jpy"
    if base == "EUR":
        return "eur"
    if base == "GBP":
        return "gbp"
    if quote == "CHF":
        return "chf"
    return "commodity"


def main() -> int:
    mc = pd.read_csv(DEFAULT_MC_REPORT)
    trades = pd.read_parquet(DEFAULT_TRADES)

    mc_raw = {normalize_pair(p): p for p in mc["pair"].dropna().unique()}
    tr_raw = {normalize_pair(p): p for p in trades["instrument"].dropna().unique()}

    rows = []
    for norm in sorted(set(mc_raw) | set(tr_raw)):
        base, quote = split_pair(norm)
        rows.append({
            "normalized": norm,
            "trade_symbol": tr_raw.get(norm),
            "mc_symbol": mc_raw.get(norm),
            "base": base,
            "quote": quote,
            "currency_group": currency_group(base, quote),
            "in_trade_set": norm in tr_raw,
            "in_mc_set": norm in mc_raw,
        })

    df = pd.DataFrame(rows)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT_PATH, index=False)

    print(f"✅ {len(df)} instruments → {OUT_PATH}")
    print(f"   trade set: {df['in_trade_set'].sum()} | mc set: {df['in_mc_set'].sum()} | "
          f"trade-only: {(df['in_trade_set'] & ~df['in_mc_set']).sum()}")
    print("\ncurrency_group counts (union):")
    print(df.groupby("currency_group").size().to_string())
    missing = df[df["in_trade_set"] & ~df["in_mc_set"]]
    if not missing.empty:
        print("\n⚠️ trade instruments without MC coverage:")
        print(missing[["normalized", "trade_symbol"]].to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
