#!/usr/bin/env python3
"""
build_drift_monitor.py — #4 稳定性 / 漂移监控（描述性，样本量门槛联动）

口径（D2）：
  · 闭合样本 = is_active == False 且 exit_reason ∈ {TP, SL}；P&L 主列 closed_pl（SGD）；
  · 按 account_group 分组滚动，组间不混合；
  · 数据跨度仅约 7 周（2026-10-22 → 最新），滚动窗口样本量常 <300。

统计纪律（关键）：
  · 本模块输出**一律描述性**，不得据此得出「性能稳定 / 漂移」等结论；
  · divergence 仅为**提示**，附样本量资格与「未作假设检验」说明；
  · 资格三档来自 rules_common.eligibility（单一来源），逐窗口联动。

输出（data/processed/drift/）：
  · rolling_metrics.csv      逐日滚动（7d / 30d）n / 胜率 / PF / 累计 P&L / 资格
  · window_distribution.csv  按 ISO 周的赢/亏分布（n / 均值 / 中位 / 合计）
  · drift_flags.csv          描述性 divergence 标记（含门槛联动，非结论）
  · drift_summary.md         文字摘要（严格统计纪律措辞）

自检：分组合计与 all_trades.parquet 现场复算不一致即非零退出。

用法：
  ./venv/bin/python scripts/build_drift_monitor.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from rules_common import eligibility  # noqa: E402  样本量资格三档（单一来源）

ROOT = Path(__file__).resolve().parents[1]
TRADES = ROOT / "data" / "processed" / "ai_training_cnn" / "all_trades.parquet"
OUT_DIR = ROOT / "data" / "processed" / "drift"

WINDOWS = [7, 30]
DIVERGENCE_PP = 15.0     # 滚动胜率与整体胜率的最大偏离阈值（百分点），仅作提示门槛
MIN_N_FLAG = 100         # 低于此窗口样本量不生成偏离提示（门槛联动）


def load_closed() -> pd.DataFrame:
    df = pd.read_parquet(TRADES)
    closed = df[(df["is_active"] == False) & df["exit_reason"].isin(["TP", "SL"])].copy()  # noqa: E712
    closed["close_time"] = pd.to_datetime(closed["close_time"], utc=True, errors="coerce")
    closed["closed_pl"] = closed["closed_pl"].astype(float)
    return closed.sort_values("close_time").reset_index(drop=True)


def rolling_for(seq: pd.DataFrame, group: str, window_days: int) -> pd.DataFrame:
    s = seq.sort_values("close_time").set_index("close_time")
    pl = s["closed_pl"]
    win = (pl > 0).astype(float)
    roll = f"{window_days}D"
    n = pl.rolling(roll).count()
    wins = win.rolling(roll).sum()
    gp = pl.clip(lower=0).rolling(roll).sum()
    gl = (-pl.clip(upper=0)).rolling(roll).sum()
    df = pd.DataFrame({
        "account_group": group,
        "window_days": window_days,
        "n": n,
        "wins": wins,
        "win_rate_pct": (wins / n * 100).round(2),
        "gross_profit": gp.round(2),
        "gross_loss": gl.round(2),
        "profit_factor": (gp / gl.replace(0, np.nan)).round(4),
        "cum_closed_pl": pl.cumsum().round(2),
    })
    df = df.resample("1D").last().dropna(subset=["n"])
    df["n"] = df["n"].astype(int)
    df["wins"] = df["wins"].astype(int)
    df["eligibility"] = df["n"].apply(eligibility)
    df.index.name = "date"
    return df.reset_index()


def distribution_for(seq: pd.DataFrame, group: str) -> list[dict]:
    s = seq.copy()
    iso = s["close_time"].dt.isocalendar()
    s["window"] = iso["year"].astype(str) + "-W" + iso["week"].astype(str).str.zfill(2)
    rows: list[dict] = []
    for wk, sub in s.groupby("window"):
        for side, mask in (("win", sub["closed_pl"] > 0), ("loss", sub["closed_pl"] < 0)):
            v = sub.loc[mask, "closed_pl"]
            rows.append({
                "window": wk, "account_group": group, "side": side,
                "n": int(len(v)),
                "mean_pl": round(float(v.mean()), 4) if len(v) else 0.0,
                "median_pl": round(float(v.median()), 4) if len(v) else 0.0,
                "sum_pl": round(float(v.sum()), 2),
            })
    return rows


def flags_for(rolling: pd.DataFrame) -> list[dict]:
    rows: list[dict] = []
    for (g, w), sub in rolling.groupby(["account_group", "window_days"]):
        sub = sub.dropna(subset=["win_rate_pct"])
        if sub.empty:
            continue
        base = float(sub["win_rate_pct"].iloc[-1])  # 末值≈近全窗口整体，仅作对照基线
        # 仅在有足够样本量的窗口上评估偏离，避免窗口起步期小 n 人为放大偏离
        qual = sub[sub["n"] >= MIN_N_FLAG]
        n_max = int(sub["n"].max())
        if qual.empty:
            rows.append({
                "account_group": g, "window_days": w, "metric": "win_rate_pct",
                "baseline": round(base, 2),
                "rolling_min": round(float(sub["win_rate_pct"].min()), 2),
                "rolling_max": round(float(sub["win_rate_pct"].max()), 2),
                "max_delta_pp": None,
                "n_at_max_delta": n_max,
                "eligibility": eligibility(n_max),
                "flag": "样本不足，不标记",
                "note": f"所有滚动窗口 n<{MIN_N_FLAG}；仅描述性，未作稳定/漂移检验。",
            })
            continue
        qual = qual.assign(_d=(qual["win_rate_pct"] - base).abs())
        md = qual.loc[qual["_d"].idxmax()]
        max_delta = float(md["_d"])
        n_at = int(md["n"])
        flag = (f"⚠ 描述性偏离 >{DIVERGENCE_PP:.0f}pp（未作假设检验）"
                if max_delta >= DIVERGENCE_PP else f"窗口内波动 ≤{DIVERGENCE_PP:.0f}pp（描述性）")
        rows.append({
            "account_group": g, "window_days": w, "metric": "win_rate_pct",
            "baseline": round(base, 2),
            "rolling_min": round(float(qual["win_rate_pct"].min()), 2),
            "rolling_max": round(float(qual["win_rate_pct"].max()), 2),
            "max_delta_pp": round(max_delta, 2),
            "n_at_max_delta": n_at,
            "eligibility": eligibility(n_at),
            "flag": flag,
            "note": "仅描述性提示；样本量与窗口数不足以做稳定/漂移检验。",
        })
    return rows


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    closed = load_closed()
    base_n = int(len(closed))
    base_pl = round(float(closed["closed_pl"].sum()), 2)

    rolling_rows: list[pd.DataFrame] = []
    dist_rows: list[dict] = []
    groups = sorted(closed["account_group"].dropna().unique())
    for g in groups:
        seq = closed[closed["account_group"] == g]
        dist_rows += distribution_for(seq, g)
        for w in WINDOWS:
            rolling_rows.append(rolling_for(seq, g, w))

    rolling = pd.concat(rolling_rows, ignore_index=True) if rolling_rows else pd.DataFrame()
    dist = pd.DataFrame(dist_rows)
    flags = pd.DataFrame(flags_for(rolling)) if not rolling.empty else pd.DataFrame()

    # ── 自检（分组合计与基准不一致非零退出）───────────────────────────────
    sum_n = int(closed.groupby("account_group").size().sum())
    sum_pl = round(float(closed.groupby("account_group")["closed_pl"].sum().sum()), 2)
    ok_n = sum_n == base_n
    ok_pl = abs(sum_pl - base_pl) < 0.01
    print("=== 漂移监控自检 ===")
    print(f"  分组合计闭合笔数 {sum_n} vs 基准 {base_n}  {'✅' if ok_n else '❌'}")
    print(f"  分组合计 closed_pl {sum_pl} vs 基准 {base_pl}  {'✅' if ok_pl else '❌'}")

    rolling.to_csv(OUT_DIR / "rolling_metrics.csv", index=False)
    dist.to_csv(OUT_DIR / "window_distribution.csv", index=False)
    flags.to_csv(OUT_DIR / "drift_flags.csv", index=False)
    (OUT_DIR / "drift_summary.md").write_text(_render_md(rolling, dist, flags, base_n), encoding="utf-8")
    print(f"已写出: {OUT_DIR.relative_to(ROOT)}/rolling_metrics.csv, window_distribution.csv, drift_flags.csv, drift_summary.md")

    if not (ok_n and ok_pl):
        print("❌ 自检失败：分组合计与基准不一致，非零退出。")
        return 1
    return 0


def _render_md(rolling: pd.DataFrame, dist: pd.DataFrame, flags: pd.DataFrame, base_n: int) -> str:
    lines = [
        "# 稳定性 / 漂移监控（描述性，样本量门槛联动）",
        "",
        f"> 全样本闭合 {base_n:,} 笔，数据跨度约 7 周。滚动窗口样本量普遍 <300，**不构成「性能稳定/漂移」结论**。",
        f"> divergence 阈值 {DIVERGENCE_PP:.0f}pp、最小标记样本 {MIN_N_FLAG}，仅作**提示**，未作假设检验。",
        "",
    ]
    if not rolling.empty:
        lines += ["## 滚动窗口样本量区间", "",
                  "| account_group | window_days | n_min | n_max | 胜率min% | 胜率max% | PF_min | PF_max |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
        for (g, w), sub in rolling.groupby(["account_group", "window_days"]):
            lines.append(
                f"| {g} | {w} | {int(sub['n'].min())} | {int(sub['n'].max())} | "
                f"{sub['win_rate_pct'].min():.2f} | {sub['win_rate_pct'].max():.2f} | "
                f"{sub['profit_factor'].min():.4f} | {sub['profit_factor'].max():.4f} |"
            )
    if not flags.empty:
        lines += ["", "## Divergence 标记（描述性）", "",
                  "| account_group | window_days | baseline% | min% | max% | max_delta_pp | n_at | 资格 | flag |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |"]
        for _, r in flags.iterrows():
            lines.append(
                f"| {r['account_group']} | {r['window_days']} | {r['baseline']:.2f} | {r['rolling_min']:.2f} | "
                f"{r['rolling_max']:.2f} | {r['max_delta_pp']:.2f} | {r['n_at_max_delta']} | {r['eligibility']} | {r['flag']} |"
            )
    lines += [
        "", "## 观察（严格统计纪律）", "",
        "- Data shows：滚动窗口 n 普遍远低于 1000，按资格三档多为**有限参考 / 不结论**；",
        "- It is possible that 窗口间胜率/PF 存在波动，但**无法据此判定**策略性能稳定或发生漂移；",
        "- 需更长区间、样本外与滚动假设检验后，方可讨论稳定性结论。",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
