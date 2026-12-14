#!/usr/bin/env python3
"""
audit_alignment.py — F2-6 对齐质量审计

两件事：
  1. 分层抽 20 笔（固定 seed=42，按置信档分配），自动核验三条匹配规则：
     品种命中 / 信号时间不晚于开仓（signal_age_hours ≥ 0）/ 方向映射正确；
     抽样明细落 data/processed/mc/audit_sample.csv 供人工逐笔复核。
  2. 评估 HIGH / MEDIUM / LOW / VERY_LOW 档位样本量与结论资格：
     n ≥ 1000 可下结论；300–999 仅作参考；< 300 标注"不结论"。
     Fib 小样本档（如 F618）同样标注。

审计笔记落 data/processed/mc/AUDIT.md。
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from mc_alignment_core import ROOT

MC_DIR = ROOT / "data" / "processed" / "mc"
DETAIL = MC_DIR / "mc_trade_full_report.csv"

# 抽样配额（合计 20），保证三档都有代表
QUOTA = {"HIGH": 10, "MEDIUM": 7, "LOW": 3, "VERY_LOW": 0, "NO_DATA": 0}
SEED = 42

# 样本量结论资格
def tier_verdict(n: int) -> str:
    if n >= 1000:
        return "可下结论（样本充足）"
    if n >= 300:
        return "有限参考（样本中等，结论需谨慎）"
    return "不结论（样本不足）"


def df_to_md(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    header = "| " + " | ".join(cols) + " |"
    sep = "| " + " | ".join("---" for _ in cols) + " |"
    rows = ["| " + " | ".join(str(v) for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join([header, sep, *rows])


def main() -> int:
    df = pd.read_csv(DETAIL)

    # ── 1. 分层抽样与规则核验 ──────────────────────────────────
    samples = []
    for band, k in QUOTA.items():
        if k <= 0:
            continue
        pool = df[df["confidence_band"] == band]
        take = min(k, len(pool))
        samples.append(pool.sample(n=take, random_state=SEED))
    sample = pd.concat(samples).sort_values("open_time").reset_index(drop=True)

    expected_dir = sample["direction"].str.upper().map({"LONG": "UP", "SHORT": "DOWN"})
    sample["rule_pair_ok"] = sample["match_status"] == "MATCHED"
    sample["rule_time_ok"] = sample["signal_age_hours"].fillna(-1) >= 0
    sample["rule_dir_ok"] = (sample["mc_direction"] == expected_dir) == sample["direction_match"]
    sample["all_rules_ok"] = sample[["rule_pair_ok", "rule_time_ok", "rule_dir_ok"]].all(axis=1)

    sample_cols = ["open_time", "instrument", "currency_group", "direction", "mc_direction",
                   "direction_match", "confidence_band", "mc_confidence", "signal_age_hours",
                   "realized_pl", "exit_reason", "rule_pair_ok", "rule_time_ok",
                   "rule_dir_ok", "all_rules_ok"]
    sample[sample_cols].to_csv(MC_DIR / "audit_sample.csv", index=False)

    agreement = sample["all_rules_ok"].mean() * 100
    n_ok = int(sample["all_rules_ok"].sum())

    # ── 2. 档位样本量评估 ──────────────────────────────────────
    band_stats = df.groupby("confidence_band").agg(
        trades=("realized_pl", "size"),
        win_rate_pct=("win", lambda s: round(s.mean() * 100, 2)),
        total_pl=("realized_pl", lambda s: round(s.sum(), 2)),
    ).reset_index()
    band_stats["verdict"] = band_stats["trades"].apply(tier_verdict)

    fib_stats = df[df["mc_found"]].groupby("mc_fib_zone").agg(
        trades=("realized_pl", "size"),
        win_rate_pct=("win", lambda s: round(s.mean() * 100, 2)),
        total_pl=("realized_pl", lambda s: round(s.sum(), 2)),
    ).reset_index()
    fib_stats["verdict"] = fib_stats["trades"].apply(tier_verdict)

    # ── 3. 审计笔记 ────────────────────────────────────────────
    lines = [
        "# 对齐质量审计笔记（F2-6）",
        "",
        f"- 明细行数：{len(df):,}；MATCHED：{int(df['mc_found'].sum()):,}（{df['mc_found'].mean()*100:.1f}%）",
        f"- 抽样：分层 {len(sample)} 笔（seed={SEED}，HIGH 10 / MEDIUM 7 / LOW 3）",
        f"- 规则核验一致率：**{n_ok}/{len(sample)} = {agreement:.1f}%**（验收阈值 ≥95%）",
        "",
        "## 核验规则",
        "1. 品种命中：`match_status == MATCHED`（归一化键在 MC 30 品种集合内）",
        "2. 时间合法：`signal_age_hours ≥ 0`（信号快照不晚于开仓时刻，取前置最新一条）",
        "3. 方向映射：long↔UP、short↔DOWN；`mc_direction` 与交易方向的异同必须等于 `direction_match`",
        "",
        "抽样明细：`audit_sample.csv`。",
        "",
        "## 置信档样本量与结论资格",
        "",
        df_to_md(band_stats),
        "",
        "## Fib 档位样本量（小样本档禁止单独下结论）",
        "",
        df_to_md(fib_stats),
        "",
        "## 已知保留意见",
    ]
    # 保留意见中的数字一律由明细/汇总表现场复算，不硬编码。
    low_row = band_stats[band_stats["confidence_band"] == "LOW"]
    if len(low_row):
        lr = low_row.iloc[0]
        others = band_stats[band_stats["confidence_band"].isin(["HIGH", "MEDIUM"])]
        higher = len(others) > 0 and float(lr["win_rate_pct"]) > float(others["win_rate_pct"].max())
        cmp_txt = "、高于 HIGH/MEDIUM" if higher else ""
        lines.append(
            f"- LOW 档 {int(lr['trades']):,} 笔、胜率 {lr['win_rate_pct']:.1f}%{cmp_txt}"
            f"（资格：{lr['verdict']}）：分布集中于少数品种与较短 age 区间，"
            "不得仅据此上调 LOW 档权重；需 F3-3 日频相关性与更多样本复核。"
        )
    small_fib = fib_stats[fib_stats["verdict"].str.startswith("不结论")]
    if len(small_fib):
        lines.append("- Fib 小样本档（不结论）："
                     + "；".join(f"{r['mc_fib_zone']} {int(r['trades'])} 笔"
                                  for _, r in small_fib.iterrows()) + "。")
    ok_fib = fib_stats[fib_stats["verdict"].str.startswith("可下结论")]
    if len(ok_fib):
        lines.append("- Fib 可下结论档："
                     + "；".join(f"{r['mc_fib_zone']} {int(r['trades'])} 笔"
                                  for _, r in ok_fib.iterrows()) + "。")
    active = df[df["is_active"] == True]  # noqa: E712
    lines.append(
        f"- 全部统计含 {len(active):,} 笔 ACTIVE 浮动 P&L（{float(active['floating_pl'].sum()):+,.2f}）；"
        "正式口径待 D2-Q4，风控规则回测（F3）仅使用 TP/SL 闭合样本。"
    )
    (MC_DIR / "AUDIT.md").write_text("\n".join(lines), encoding="utf-8")

    print(f"✅ 抽样核验一致率 {n_ok}/{len(sample)} ({agreement:.1f}%)")
    print(band_stats.to_string(index=False))
    print("\n💾 audit_sample.csv / AUDIT.md →", MC_DIR)
    return 0 if agreement >= 95 else 1


if __name__ == "__main__":
    raise SystemExit(main())
