#!/usr/bin/env python3
"""
verify_alignment_summaries.py — F2-5 验收：由对齐明细复算各汇总表并比对落盘结果。

覆盖：
  ① summary_band.csv            置信档：trades / win_rate_pct / total_pl
  ② summary_direction_match.csv 顺/逆信号（matched only）
  ③ summary_pair.csv            品种：trades / total_pl
  ⑥ summary_exit_reason.csv     出场原因
  F2-3 summary_match_status.csv 匹配状态计数
  ⑧ summary_counterfactual.json 高置信同向有边际子集 trades/total_pl

退出码：0 全部一致（容差 0.02）；1 存在不一致。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

from mc_alignment_core import ROOT

MC_DIR = ROOT / "data" / "processed" / "mc"
DETAIL = MC_DIR / "mc_trade_full_report.csv"
TOL = 0.02

checks: list[tuple[str, bool, str]] = []


def compare(name: str, recomputed: pd.DataFrame, on: list[str], disk: pd.DataFrame,
            num_cols: list[str]) -> None:
    m = recomputed.merge(disk, on=on, suffixes=("_calc", "_disk"))
    ok = len(m) == len(recomputed)
    detail = ""
    for c in num_cols:
        col_c, col_d = f"{c}_calc", f"{c}_disk"
        if col_c not in m or col_d not in m:
            ok = False
            detail += f" missing column {c};"
            continue
        diff = (pd.to_numeric(m[col_c], errors="coerce").fillna(0)
                - pd.to_numeric(m[col_d], errors="coerce").fillna(0)).abs()
        bad = diff[diff > TOL]
        if len(bad):
            ok = False
            detail += f" {c}: {len(bad)} rows beyond tol;"
    checks.append((name, ok, detail or f"{len(m)} rows matched"))


def main() -> int:
    if not DETAIL.exists():
        print(f"❌ 明细不存在: {DETAIL}")
        return 1
    df = pd.read_csv(DETAIL)

    # ① band
    calc_band = df.groupby("confidence_band").agg(
        trades=("realized_pl", "size"),
        win_rate_pct=("win", lambda s: round(s.mean() * 100, 2)),
        total_pl=("realized_pl", lambda s: round(s.sum(), 2)),
    ).reset_index()
    disk_band = pd.read_csv(MC_DIR / "summary_band.csv")
    compare("band", calc_band, ["confidence_band"], disk_band,
            ["trades", "win_rate_pct", "total_pl"])

    # ② direction match（仅 matched）
    calc_dir = df[df["mc_found"]].groupby("direction_match").agg(
        trades=("realized_pl", "size"),
        total_pl=("realized_pl", lambda s: round(s.sum(), 2)),
    ).reset_index()
    disk_dir = pd.read_csv(MC_DIR / "summary_direction_match.csv")
    disk_dir["direction_match"] = disk_dir["direction_match"].map({"aligned": True, "counter": False})
    compare("direction_match", calc_dir, ["direction_match"], disk_dir, ["trades", "total_pl"])

    # ③ pair
    calc_pair = df.groupby("instrument").agg(
        trades=("realized_pl", "size"),
        total_pl=("realized_pl", lambda s: round(s.sum(), 2)),
    ).reset_index()
    disk_pair = pd.read_csv(MC_DIR / "summary_pair.csv")
    compare("pair", calc_pair, ["instrument"], disk_pair, ["trades", "total_pl"])

    # ⑥ exit reason
    calc_exit = df.groupby("exit_reason").agg(
        trades=("realized_pl", "size"),
        total_pl=("realized_pl", lambda s: round(s.sum(), 2)),
    ).reset_index()
    disk_exit = pd.read_csv(MC_DIR / "summary_exit_reason.csv")
    compare("exit_reason", calc_exit, ["exit_reason"], disk_exit, ["trades", "total_pl"])

    # match status
    calc_status = df.groupby("match_status").size().rename("trades").reset_index()
    disk_status = pd.read_csv(MC_DIR / "summary_match_status.csv")
    compare("match_status", calc_status, ["match_status"], disk_status, ["trades"])

    # ⑧ counterfactual subset
    sub = df[df["high_confidence"] & df["direction_match"] & df["has_edge"]]
    cf = json.loads((MC_DIR / "summary_counterfactual.json").read_text(encoding="utf-8"))["counterfactual"]
    cf_trades_ok = len(sub) == cf["high_conf_aligned_edge_only"]["trades"]
    cf_pl_ok = abs(round(sub["realized_pl"].sum(), 2) - cf["high_conf_aligned_edge_only"]["total_pl"]) <= TOL
    checks.append(("counterfactual_subset", cf_trades_ok and cf_pl_ok,
                   f"calc n={len(sub)} pl={sub['realized_pl'].sum():.2f} vs disk "
                   f"n={cf['high_conf_aligned_edge_only']['trades']} "
                   f"pl={cf['high_conf_aligned_edge_only']['total_pl']}"))

    # 明细行数验收：读取 analyze_trades.py 产出的 all_trades.parquet 实际行数，
    # 不再硬编码 9051（不同数据集行数不同）。
    trades_path = ROOT / "data" / "processed" / "ai_training_cnn" / "all_trades.parquet"
    expected_rows = len(pd.read_parquet(trades_path)) if trades_path.exists() else len(df)
    rows_ok = len(df) == expected_rows
    checks.append((f"detail_rows_{expected_rows}", rows_ok,
                   f"rows={len(df)} (expected={expected_rows})"))

    failed = 0
    for name, ok, detail in checks:
        print(f"{'✅' if ok else '❌'} {name}: {detail}")
        failed += 0 if ok else 1
    print("-" * 60)
    print(f"{'ALL CHECKS PASSED' if failed == 0 else f'{failed} CHECK(S) FAILED'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
