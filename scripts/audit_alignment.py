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

口径（D2）：分层表与 Fib 表均基于**闭合样本**（is_active==False 且 exit_reason ∈ {TP,SL}），
`total_pl` 为闭合 P&L（closed_pl 合计），**不含 ACTIVE 浮动**；浮动 P&L 单独成节展示，
仅作口径对照。另抽样 SL 出场但 P&L ≥ 0 的异常记录，并标注缺失 SL/TP 价格的记录类型。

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

    # ── 2. 档位样本量评估（D2 闭合口径）───────────────────────
    # 闭合样本 = is_active==False 且 exit_reason ∈ {TP,SL}；ACTIVE 浮动单列，不进合计。
    closed = df[(~df["is_active"]) & (df["exit_reason"].isin(["TP", "SL"]))].copy()
    active = df[df["is_active"] == True]  # noqa: E712

    band_stats = closed.groupby("confidence_band").agg(
        trades=("closed_pl", "size"),
        win_rate_pct=("win", lambda s: round(s.mean() * 100, 2)),
        total_pl=("closed_pl", "sum"),
    ).reset_index()
    band_pl_exact = round(float(band_stats["total_pl"].sum()), 2)
    band_stats["total_pl"] = band_stats["total_pl"].round(2)
    band_stats["verdict"] = band_stats["trades"].apply(tier_verdict)

    fib_stats = closed[closed["mc_found"]].groupby("mc_fib_zone").agg(
        trades=("closed_pl", "size"),
        win_rate_pct=("win", lambda s: round(s.mean() * 100, 2)),
        total_pl=("closed_pl", lambda s: round(s.sum(), 2)),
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
        "口径：D2 闭合样本（`is_active==False` 且 `exit_reason∈{TP,SL}`）；"
        "`trades` 为闭合笔数、`total_pl` 为闭合 P&L（`closed_pl` 合计），**不含 ACTIVE 浮动**。",
        "",
        df_to_md(band_stats),
        "",
        "## Fib 档位样本量（小样本档禁止单独下结论）",
        "",
        "口径同上（D2 闭合样本）。",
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
    # ACTIVE 浮动单列展示：仅作口径对照，不入上表合计。
    closed_pl_sum = round(float(closed["closed_pl"].sum()), 2)
    floating_pl_sum = round(float(active["floating_pl"].sum()), 2)
    lines += [
        "",
        "## ACTIVE 浮动（单列，不计入上表合计）",
        "",
        f"- 闭合 P&L 合计：**{closed_pl_sum:+,.2f}**（{len(closed):,} 笔闭合）",
        f"- ACTIVE 未平仓：{len(active):,} 笔，浮动 P&L **{floating_pl_sum:+,.2f}**",
        f"- 若误将浮动并入合计 = {closed_pl_sum + floating_pl_sum:+,.2f}（仅口径对照，**非正式合计**）",
        "- 正式口径：胜率分母与风控规则回测（F3）仅使用 TP/SL 闭合样本。",
    ]

    # ── 4. 异常记录抽样 ────────────────────────────────────────
    sl_cols = ["open_time", "close_time", "instrument", "direction", "units",
               "entry_price", "exit_price", "sl_price", "tp_price", "pips",
               "closed_pl", "exit_reason", "account", "account_group", "profile"]
    sl_nonloss = closed[(closed["exit_reason"] == "SL") & (closed["closed_pl"] >= 0)].copy()
    sl_nonloss = sl_nonloss.sort_values("open_time")
    sl_nonloss[sl_cols].to_csv(MC_DIR / "audit_sl_nonloss.csv", index=False)

    miss = df[df["sl_price"].isna() | df["tp_price"].isna()]
    miss_active = miss[miss["is_active"] == True]   # noqa: E712
    miss_closed = miss[miss["is_active"] == False]  # noqa: E712

    lines += [
        "",
        "## 异常记录抽样",
        "",
        f"- **SL 出场但 P&L ≥ 0：{len(sl_nonloss):,} 笔**"
        "（非必然错误：点差/滑点使 SL 成交价略优于开仓价、或分批平仓等；需逐笔复核）。",
        "  明细：`audit_sl_nonloss.csv`。",
    ]
    for _, r in sl_nonloss.head(10).iterrows():
        lines.append(
            f"  - {r['open_time']} {r['instrument']} {r['direction']} "
            f"entry={r['entry_price']} sl={r['sl_price']} exit={r['exit_price']} "
            f"pips={r['pips']} P&L={r['closed_pl']:+.2f}（{r['account_group']}）"
        )
    miss_txt = (
        f"- **缺 SL/TP 价格：{len(miss):,} 笔**，其中 ACTIVE 未平仓 {len(miss_active):,} 笔"
        f"（源日志未给未平仓单记录 SL/TP 价，**不影响闭合口径**）、闭合样本 {len(miss_closed):,} 笔。"
    )
    lines.append(miss_txt)

    # ── 5. 自检：分层合计 == 闭合总计（D2 口径勾稽）──────────
    band_n_sum = int(band_stats["trades"].sum())
    band_pl_sum = round(float(band_stats["total_pl"].sum()), 2)
    ok_n = band_n_sum == len(closed)
    ok_pl = band_pl_exact == closed_pl_sum
    lines += [
        "",
        "## 自检（勾稽）",
        "",
        f"- 分层闭合笔数合计 {band_n_sum:,} == 闭合总数 {len(closed):,}：{'✅' if ok_n else '❌'}",
        f"- 分层闭合 P&L（各行合计，含逐行四舍五入）{band_pl_sum:+,.2f} "
        f"vs 闭合 P&L {closed_pl_sum:+,.2f}：{'✅' if ok_pl else '❌'}",
    ]

    (MC_DIR / "AUDIT.md").write_text("\n".join(lines), encoding="utf-8")

    print(f"✅ 抽样核验一致率 {n_ok}/{len(sample)} ({agreement:.1f}%)")
    print(band_stats.to_string(index=False))
    if not (ok_n and ok_pl):
        print(f"❌ 勾稽失败：分层合计({band_n_sum}/{band_pl_exact}) != 闭合总计({len(closed)}/{closed_pl_sum})")
        return 1
    print("\n💾 audit_sample.csv / audit_sl_nonloss.csv / AUDIT.md →", MC_DIR)
    return 0 if agreement >= 95 else 1


if __name__ == "__main__":
    raise SystemExit(main())
