#!/usr/bin/env python3
"""
build_profile_comparison.py — #3 4-Profile 对比（双层 profile × 账户组）

口径（D2）：
  · 闭合样本 = is_active == False 且 exit_reason ∈ {TP, SL}；P&L 主列 closed_pl（SGD）；
  · profile 与 account_group 为**双层**维度：profile2 / profile4 横跨 live_101 与
    live_small_001，故一切 P&L 汇总一律按 (profile, account_group) 拆分，**禁止跨组相加**；
  · 累计曲线按 close_time 升序、组内累计；同一 close_time 多笔取末值使索引唯一；
  · 归一化指数 = 100 + 累计 closed_pl（指数化偏移，**非收益率/权益曲线**；无起始资金序列，F1-3 阻塞）；
  · 资格三档来自 rules_common.eligibility（单一来源）。

输出（data/processed/profiles/）：
  · profile_summary.csv     每 (profile, 账户组) 一行的闭合指标（含 max_drawdown）
  · profile_curves.csv      对齐累计曲线（close_time / cum_closed_pl / drawdown）
  · profile_topn.csv        每 (profile, 账户组) 的 Top3 / Bot3 品种（描述性）
  · comparison_summary.md   文字摘要（严格统计纪律措辞）

自检（与基准不一致即非零退出）：
  · 各 (profile, 账户组) 闭合笔数合计 == 闭合总数；
  · 每组 closed_pl 合计 == all_trades.parquet 现场复算值（容差 0.01 SGD）。

用法：
  ./venv/bin/python scripts/build_profile_comparison.py
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from rules_common import eligibility  # noqa: E402  样本量资格三档（单一来源）

ROOT = Path(__file__).resolve().parents[1]
TRADES = ROOT / "data" / "processed" / "ai_training_cnn" / "all_trades.parquet"
OUT_DIR = ROOT / "data" / "processed" / "profiles"

ACCOUNT_GROUPS = ["live_101", "live_small_001"]
TOP_N = 3


def load_closed() -> pd.DataFrame:
    df = pd.read_parquet(TRADES)
    closed = df[(df["is_active"] == False) & df["exit_reason"].isin(["TP", "SL"])].copy()  # noqa: E712
    closed["close_time"] = pd.to_datetime(closed["close_time"], utc=True, errors="coerce")
    closed["closed_pl"] = closed["closed_pl"].astype(float)
    return closed.sort_values("close_time").reset_index(drop=True)


def summarise(seq: pd.DataFrame) -> dict:
    pl = seq["closed_pl"].astype(float)
    n = int(len(pl))
    wins = int((pl > 0).sum())
    gp = float(pl[pl > 0].sum())
    gl = float(-pl[pl < 0].sum())
    cum = pl.cumsum()
    max_dd = float((cum.cummax() - cum).max()) if n else 0.0
    return {
        "closed_n": n,
        "closed_wins": wins,
        "win_rate_pct": round(wins / n * 100, 2) if n else 0.0,
        "closed_pl": float(pl.sum()),
        "avg_win": round(float(pl[pl > 0].mean()), 4) if wins else 0.0,
        "avg_loss": round(float(pl[pl < 0].mean()), 4) if (n - wins) else 0.0,
        "profit_factor": round(gp / gl, 4) if gl > 0 else (float("inf") if gp > 0 else 0.0),
        "max_drawdown": round(max_dd, 2),
        "eligibility": eligibility(n),
    }


def curves_for(seq: pd.DataFrame) -> pd.DataFrame:
    s = seq.sort_values("close_time").copy()
    s["cum_closed_pl"] = s["closed_pl"].cumsum()
    s["peak"] = s["cum_closed_pl"].cummax()
    s["drawdown"] = s["cum_closed_pl"] - s["peak"]
    # 同一 close_time 取末值，保证每 (profile, 组) 的 x 唯一
    s = (s.groupby("close_time", as_index=False)
           .agg(cum_closed_pl=("cum_closed_pl", "last"), drawdown=("drawdown", "last")))
    s["cum_closed_pl"] = s["cum_closed_pl"].round(2)
    s["drawdown"] = s["drawdown"].round(2)
    return s


def topn_for(seq: pd.DataFrame) -> list[dict]:
    if seq.empty:
        return []
    g = seq.groupby("instrument").agg(
        closed_n=("closed_pl", "size"),
        win_rate_pct=("closed_pl", lambda s: round(float((s > 0).mean()) * 100, 2)),
        closed_pl=("closed_pl", "sum"),
    ).reset_index()
    g["closed_pl"] = g["closed_pl"].round(2)
    g = g.sort_values("closed_pl", ascending=False)
    rows: list[dict] = []
    head = g.head(TOP_N)
    tail = g.tail(TOP_N).iloc[::-1]
    for _, r in head.iterrows():
        rows.append({"side": "best", **{k: r[k] for k in ("instrument", "closed_n", "win_rate_pct", "closed_pl")}})
    for _, r in tail.iterrows():
        rows.append({"side": "worst", **{k: r[k] for k in ("instrument", "closed_n", "win_rate_pct", "closed_pl")}})
    return rows


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    closed = load_closed()

    base_n = int(len(closed))
    base_pl = round(float(closed["closed_pl"].sum()), 2)

    summary_rows: list[dict] = []
    curve_rows: list[dict] = []
    topn_rows: list[dict] = []
    groups = sorted(closed["account_group"].dropna().unique())
    profiles = sorted(closed["profile"].dropna().unique())

    for g in groups:
        for p in profiles:
            seq = closed[(closed["profile"] == p) & (closed["account_group"] == g)]
            if seq.empty:
                continue
            summary_rows.append({"profile": p, "account_group": g, **summarise(seq)})
            cv = curves_for(seq)
            cv.insert(0, "profile", p)
            cv.insert(1, "account_group", g)
            curve_rows.append(cv)
            for r in topn_for(seq):
                topn_rows.append({"profile": p, "account_group": g, **r})

    summary = pd.DataFrame(summary_rows)
    curves = pd.concat(curve_rows, ignore_index=True) if curve_rows else pd.DataFrame()
    if not curves.empty:
        curves = curves.sort_values(["profile", "account_group", "close_time"]).reset_index(drop=True)
    topn = pd.DataFrame(topn_rows)
    if not topn.empty:
        topn["rank"] = topn.groupby(["profile", "account_group", "side"]).cumcount() + 1
        topn = topn[["profile", "account_group", "side", "rank",
                     "instrument", "closed_n", "win_rate_pct", "closed_pl"]]

    # ── 自检（与基准不一致非零退出；按未舍入的分组合计勾稽，避免逐行舍入累积）──
    sum_n = int(summary["closed_n"].sum())
    sum_pl = round(float(summary["closed_pl"].sum()), 2)
    ok_n = sum_n == base_n
    ok_pl = abs(sum_pl - base_pl) < 0.01
    print("=== Profile 对比自检 ===")
    print(f"  闭合笔数合计 {sum_n} vs 基准 {base_n}  {'✅' if ok_n else '❌'}")
    print(f"  closed_pl 合计 {sum_pl} vs 基准 {base_pl}  {'✅' if ok_pl else '❌'}")

    summary["closed_pl"] = summary["closed_pl"].round(2)

    summary.to_csv(OUT_DIR / "profile_summary.csv", index=False)
    curves.to_csv(OUT_DIR / "profile_curves.csv", index=False)
    topn.to_csv(OUT_DIR / "profile_topn.csv", index=False)

    (OUT_DIR / "comparison_summary.md").write_text(_render_md(summary, topn), encoding="utf-8")
    print(f"已写出: {OUT_DIR.relative_to(ROOT)}/profile_summary.csv, profile_curves.csv, profile_topn.csv, comparison_summary.md")

    if not (ok_n and ok_pl):
        print("❌ 自检失败：明细与分组汇总不一致，非零退出。")
        return 1
    return 0


def _render_md(summary: pd.DataFrame, topn: pd.DataFrame) -> str:
    lines = [
        "# 4-Profile 对比（双层 profile × 账户组，闭合口径，SGD）",
        "",
        "> 口径：D2 闭合样本（TP/SL）；profile2 / profile4 横跨两组，**一切 P&L 按组拆分、不跨组相加**。",
        "> 各 (profile, 账户组) 组内闭合 n 均 <300 → **不结论档**；本页数字仅描述性参考。",
        "",
        "## 分组闭合指标",
        "",
        "| profile | 账户组 | closed_n | wins | 胜率% | closed_pl | avg_win | avg_loss | PF | max_drawdown | 资格 |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for _, r in summary.iterrows():
        pf = "∞" if r["profit_factor"] == float("inf") else f"{r['profit_factor']:.4f}"
        lines.append(
            f"| {r['profile']} | {r['account_group']} | {r['closed_n']} | {r['closed_wins']} | "
            f"{r['win_rate_pct']:.2f} | {r['closed_pl']:,.2f} | {r['avg_win']:.2f} | {r['avg_loss']:.2f} | "
            f"{pf} | {r['max_drawdown']:,.2f} | {r['eligibility']} |"
        )
    if not topn.empty:
        lines += ["", "## Top3 / Bot3 品种（描述性，单品种 n 很小）", ""]
        for (p, g), sub in topn.groupby(["profile", "account_group"]):
            lines.append(f"**{p} · {g}**")
            lines.append("")
            lines.append("| side | # | instrument | closed_n | 胜率% | closed_pl |")
            lines.append("| --- | ---: | --- | ---: | ---: | ---: |")
            for _, r in sub.sort_values(["side", "rank"]).iterrows():
                lines.append(f"| {r['side']} | {r['rank']} | {r['instrument']} | {r['closed_n']} | "
                             f"{r['win_rate_pct']:.2f} | {r['closed_pl']:,.2f} |")
            lines.append("")
    lines += [
        "",
        "## 观察（严格统计纪律）",
        "",
        "- Data shows：各 profile 组内闭合样本量均 <300，按资格三档属**不结论档**；",
        "  profile 间 closed_pl / 胜率差异**可能**存在，但不足以支持「某 profile 更优」的结论。",
        "- 归一化指数 = 100 + 累计 closed_pl，为指数化偏移，**非收益率/权益曲线**；",
        "  无起始资金/余额序列（F1-3 阻塞），不能据此推断风险调整后表现。",
        "- 需要更长区间与样本外验证后，方可评估 profile 差异是否稳定。",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
