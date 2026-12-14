#!/usr/bin/env python3
"""
build_weekly_report.py — F3-2 周报生成器（最新一个完整交易周，闭合口径）

输入（现有产物优先读取，数字一律由明细复算，保证与底层 CSV 一致）：
  · data/processed/mc/mc_trade_full_report.csv（主明细，数字以此为准）
  · data/processed/ai_training_cnn/{performance_summary,account_group_summary,
    instrument_analysis,session_analysis}.csv（总体参考，描述性引用）
  · data/processed/mc/summary_counterfactual.json（高置信过滤总体参考）
  · data/processed/rules/*.csv（规则产物存在则在周报附引用链接）

口径（D2）：
  · 闭合样本 = is_active==False 且 exit_reason ∈ {TP,SL}，P&L 主列 closed_pl（SGD）；
  · 按 close_time（UTC）推导 ISO 周（如 2026-W48）；取数据中最新一个**完整**周
    （该周周日结束时刻 ≤ 数据最大 close_time）；
  · live_101 / live_small_001 分组展示，禁止跨组相加；
  · ACTIVE 浮动 floating_pl 无 close_time，不归属到任何交易周，仅作全期描述性单列；
  · 不编造权益净值曲线；模板保留人工补充占位段落。

输出：
  · reports/weekly/<YYYY>-W<ww>.md              周报 Markdown 骨架
  · reports/weekly/<YYYY>-W<ww>_appendix.csv    分组合计（account_group / 品种 / 时段 /
                                                 置信档 / 币种组 / 反事实子集）

用法（仓库根目录）：
  ./venv/bin/python scripts/build_weekly_report.py
  ./venv/bin/python scripts/build_weekly_report.py --week 2026-W48   # 指定周（调试用）
"""

from __future__ import annotations

import argparse
import json
from datetime import timedelta, timezone
from pathlib import Path

import pandas as pd

from rules_common import eligibility  # noqa: E402  样本量资格三档（单一来源）

ROOT = Path(__file__).resolve().parents[1]
DETAIL = ROOT / "data" / "processed" / "mc" / "mc_trade_full_report.csv"
CNN_DIR = ROOT / "data" / "processed" / "ai_training_cnn"
MC_DIR = ROOT / "data" / "processed" / "mc"
RULES_DIR = ROOT / "data" / "processed" / "rules"
WEEKLY_DIR = ROOT / "reports" / "weekly"

# 自检基准：不再硬编码历史行数（不同数据集行数不同），改为从权威明细
# all_trades.parquet（步骤① analyze_trades.py 产出）现场复算对照。


def baseline_from_source() -> dict:
    """从 all_trades.parquet 复算闭合基准作为自检对照；文件缺失时返回空 dict。"""
    p = CNN_DIR / "all_trades.parquet"
    if not p.exists():
        return {}
    d = pd.read_parquet(p)
    c = d[(d["is_active"] == False) & d["exit_reason"].isin(["TP", "SL"])]  # noqa: E712
    return {
        "total_rows": int(len(d)),
        "closed_n": int(len(c)),
        "closed_wins": int(c["is_profit"].sum()),
        "closed_pl": round(float(c["closed_pl"].sum()), 2),
    }


def metrics(sub: pd.DataFrame) -> dict:
    n = int(len(sub))
    wins = int(sub["win"].sum()) if n else 0
    pl = sub["closed_pl"].astype(float)
    gp = float(pl[pl > 0].sum())
    gl = float(-pl[pl < 0].sum())
    return {
        "n": n,
        "wins": wins,
        "win_rate_pct": round(wins / n * 100, 2) if n else 0.0,
        "closed_pl": round(float(pl.sum()), 2),
        "gross_profit": round(gp, 2),
        "gross_loss": round(gl, 2),
        "profit_factor": round(gp / gl, 4) if gl > 0 else (float("inf") if gp > 0 else 0.0),
        "avg_pl": round(float(pl.sum()) / n, 4) if n else 0.0,
        "eligibility": eligibility(n),
    }


def week_bounds(ts: pd.Timestamp) -> tuple[pd.Timestamp, pd.Timestamp]:
    iso = ts.isocalendar()
    monday = pd.Timestamp(year=int(iso.year), month=1, day=1, tzinfo=timezone.utc)
    # 找到该 ISO 周的周一
    monday = monday + timedelta(weeks=int(iso.week) - 1)
    monday = monday - timedelta(days=monday.weekday())
    sunday = monday + timedelta(days=6, hours=23, minutes=59, seconds=59, milliseconds=999)
    return monday, sunday


def pick_latest_complete_week(closed: pd.DataFrame) -> tuple[str, pd.Timestamp, pd.Timestamp]:
    ct = closed["close_time"].dropna()
    max_ct = ct.max()
    iso = closed.assign(_iso=ct.dt.isocalendar().week.astype(str).str.zfill(2)
                        ).assign(_yr=ct.dt.isocalendar().year.astype(str))
    labels = (iso["_yr"] + "-W" + iso["_iso"]).dropna()
    latest = None
    for label in sorted(labels.unique()):
        wk = closed.loc[labels[labels == label].index]
        b0, b1 = week_bounds(wk["close_time"].dropna().iloc[0])
        if b1 <= max_ct:
            latest = (label, b0, b1)
    if latest is None:
        # 数据不足一个完整周时退回最近一周并在报告中标注不完整
        label = labels.iloc[-1]
        wk = closed.loc[labels[labels == label].index]
        latest = (label, *week_bounds(wk["close_time"].dropna().iloc[0]))
    return latest


def main() -> int:
    ap = argparse.ArgumentParser(description="F3-2 周报生成器")
    ap.add_argument("--week", help="指定 ISO 周标签，如 2026-W48；默认最新完整周")
    args = ap.parse_args()
    WEEKLY_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(DETAIL)
    closed = df[(df["is_active"] == False) & (df["exit_reason"].isin(["TP", "SL"]))].copy()  # noqa: E712
    closed["close_time"] = pd.to_datetime(closed["close_time"], utc=True, errors="coerce")
    closed["iso_year"] = closed["close_time"].dt.isocalendar().year
    closed["iso_week"] = closed["close_time"].dt.isocalendar().week
    closed["week"] = closed["iso_year"].astype(str) + "-W" + closed["iso_week"].astype(str).str.zfill(2)

    total_rows = len(df)
    closed_n = len(closed)
    closed_wins = int(closed["win"].sum())
    closed_pl_sum = round(float(closed["closed_pl"].sum()), 2)
    floating_sum = round(float(df.loc[df["is_active"] == True, "floating_pl"].sum()), 4)  # noqa: E712
    base = baseline_from_source()

    def _ok(a, b) -> str:
        if a is None or b is None:
            return "—"
        return "✅" if abs(float(a) - float(b)) < 1e-6 else "❌"

    print("=" * 72)
    print("F3-2 周报生成器 — 自检（对照 all_trades.parquet）")
    print("=" * 72)
    if base:
        print(f"明细总行数            : {total_rows:,}（对照 {base['total_rows']:,}）{_ok(total_rows, base['total_rows'])}")
        print(f"闭合样本 n            : {closed_n:,}（对照 {base['closed_n']:,}）{_ok(closed_n, base['closed_n'])}")
        print(f"闭合胜笔 wins         : {closed_wins:,}（对照 {base['closed_wins']:,}）{_ok(closed_wins, base['closed_wins'])}")
        print(f"闭合 closed_pl 合计   : {closed_pl_sum:,.2f} SGD（对照 {base['closed_pl']:,.2f}）{_ok(closed_pl_sum, base['closed_pl'])}")
    else:
        print("⚠️  未找到 all_trades.parquet，仅打印重算值，跳过对照")
        print(f"明细总行数            : {total_rows:,}")
        print(f"闭合样本 n            : {closed_n:,}")
        print(f"闭合胜笔 wins         : {closed_wins:,}")
        print(f"闭合 closed_pl 合计   : {closed_pl_sum:,.2f} SGD")
    print(f"ACTIVE 浮动（全期单列）: {floating_sum:,.4f} SGD（无 close_time，不归属交易周）")

    if base and (total_rows != base["total_rows"] or closed_n != base["closed_n"]
                 or closed_wins != base["closed_wins"]
                 or abs(closed_pl_sum - base["closed_pl"]) >= 1e-6):
        print("❌ 基准自检不通过：明细与 all_trades.parquet 不一致（中间产物可能过期），终止。")
        return 1

    if args.week:
        week_label = args.week
        wk = closed[closed["week"] == week_label]
        if wk.empty:
            raise SystemExit(f"❌ 指定周 {week_label} 在闭合样本中无数据")
        b0, b1 = week_bounds(wk["close_time"].iloc[0])
        complete = b1 <= closed["close_time"].max()
    else:
        week_label, b0, b1 = pick_latest_complete_week(closed)
        wk = closed[closed["week"] == week_label]
        complete = b1 <= closed["close_time"].max()

    print(f"本周标签            : {week_label}（{'完整周' if complete else '⚠ 不完整周，仅描述'}）")
    print(f"窗口（UTC）         : {b0:%Y-%m-%d %H:%M} → {b1:%Y-%m-%d %H:%M}")
    wm = metrics(wk)
    print(f"本周闭合 n={wm['n']:,} 胜率={wm['win_rate_pct']:.2f}% closed_pl={wm['closed_pl']:,.2f} SGD "
          f"PF={wm['profit_factor']} 资格={wm['eligibility']}")

    # ── 附录明细 ─────────────────────────────────────────────────
    appendix: list[dict] = []

    def add(section: str, key: str, sub: pd.DataFrame, account_group: str = "") -> None:
        m = metrics(sub)
        appendix.append({"section": section, "key": key, "account_group": account_group, **m})

    add("overview", "ALL", wk)
    for g, gsub in wk.groupby("account_group"):
        add("account_group", g, gsub, g)
    for inst, sub in wk.groupby("instrument"):
        add("instrument", inst, sub)
    for sess, sub in wk.groupby("session"):
        add("session", str(sess), sub)
    for band, sub in wk.groupby("confidence_band"):
        add("confidence_band", str(band), sub)
    for cg, sub in wk.groupby("currency_group"):
        add("currency_group", str(cg), sub)

    cf_mask = wk["high_confidence"] & wk["direction_match"] & wk["has_edge"]
    add("counterfactual", "high_conf_aligned_edge", wk[cf_mask])
    add("counterfactual", "remaining", wk[~cf_mask])

    app_df = pd.DataFrame(appendix)
    app_path = WEEKLY_DIR / f"{week_label}_appendix.csv"
    app_df.to_csv(app_path, index=False, encoding="utf-8-sig")

    # 自检：概览分组合计 = 本周合计
    grp = app_df[app_df.section == "account_group"]
    assert int(grp.n.sum()) == wm["n"], "分组 n 与本周合计不一致"
    assert abs(grp.closed_pl.sum() - wm["closed_pl"]) < 0.05, "分组 P&L 与本周合计不一致"
    print(f"✅ 分组合计自检通过：n={int(grp.n.sum())}，closed_pl={grp.closed_pl.sum():,.2f}")
    print(f"💾 {app_path}")

    write_markdown(week_label, b0, b1, complete, wk, wm, app_df, cf_mask, floating_sum,
                   closed_n, closed_pl_sum, base)
    print(f"✅ F3-2 周报完成：{WEEKLY_DIR / (week_label + '.md')}")
    return 0


def _ref_json() -> dict:
    p = MC_DIR / "summary_counterfactual.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8")).get("counterfactual", {})
    return {}


def read_overall_refs() -> list[str]:
    """既有汇总 CSV 的全期对照（描述性引用，口径多为 realized_pl / 全交易，不与本周 closed_pl 相加）。"""
    lines: list[str] = [
        "",
        "### 全期汇总参考（既有 CSV，口径为 realized_pl / 全交易描述性对照，不与本周 closed_pl 相加）",
        "",
    ]
    ag = CNN_DIR / "account_group_summary.csv"
    if ag.exists():
        d = pd.read_csv(ag)
        lines += ["| account_group | closed_trades | 胜率% | total_pl_closed | PF |",
                  "| --- | ---: | ---: | ---: | ---: |"]
        for _, r in d.iterrows():
            lines.append(f"| {r['name']} | {int(r['closed_trades']):,} | "
                         f"{r['win_rate_closed_pct']:.2f} | {r['total_pl_closed']:,.4f} | "
                         f"{r['profit_factor_closed']:.2f} |")
    sess = CNN_DIR / "session_analysis.csv"
    if sess.exists():
        d = pd.read_csv(sess)
        lines += ["", "时段全期参考（session_analysis.csv）：",
                  "| session | trades | total_pl | 胜率% |", "| --- | ---: | ---: | ---: |"]
        for _, r in d.iterrows():
            lines.append(f"| {r['session']} | {int(r['trades']):,} | {float(r['total_pl']):,.2f} | {r['win_rate']} |")
    band = MC_DIR / "summary_band.csv"
    if band.exists():
        d = pd.read_csv(band)
        lines += ["", "置信档全期参考（summary_band.csv，全交易 realized_pl 口径）：",
                  "| confidence_band | trades | 胜率% | total_pl |", "| --- | ---: | ---: | ---: |"]
        for _, r in d.iterrows():
            lines.append(f"| {r['confidence_band']} | {int(r['trades']):,} | "
                         f"{r['win_rate_pct']:.2f} | {float(r['total_pl']):,.2f} |")
    return lines


def write_markdown(week_label: str, b0: pd.Timestamp, b1: pd.Timestamp, complete: bool,
                    wk: pd.DataFrame, wm: dict, app: pd.DataFrame, cf_mask: pd.Series,
                    floating_sum: float, total_closed_n: int, total_closed_pl: float,
                    base: dict) -> None:
    lines: list[str] = []
    lines += [
        f"# 周报 {week_label}（闭合口径，TP/SL）",
        "",
        f"- 交易周（UTC）：{b0:%Y-%m-%d}（周一）00:00 → {b1:%Y-%m-%d}（周日）23:59",
        f"- 完整性：{'完整交易周' if complete else '⚠ 数据截至周日之前，本周不完整，数字仅描述'}",
        "- 数据来源：`data/processed/mc/mc_trade_full_report.csv`（数字由明细复算）",
        "- 口径：`closed_pl`（SGD，1 unit≈1 SGD）；`floating_pl` 为 ACTIVE 浮动单列，不进本周合计；",
        "  `live_101` 与 `live_small_001` 分组展示，P&L 不跨组相加。",
        "",
        "## 1. 本周闭合概览",
        "",
        "| 口径 | n | 胜笔 | 胜率% | closed_pl (SGD) | 毛盈利 | 毛亏损 | PF | 资格 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
        f"| 全部闭合（本周） | {wm['n']:,} | {wm['wins']:,} | {wm['win_rate_pct']:.2f} | "
        f"{wm['closed_pl']:,.2f} | {wm['gross_profit']:,.2f} | {wm['gross_loss']:,.2f} | "
        f"{wm['profit_factor']} | {wm['eligibility']} |",
        "",
        "### 按账户分组（禁止跨组相加）",
        "",
        "| account_group | n | 胜率% | closed_pl | PF | 资格 |",
        "| --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for _, r in app[app.section == "account_group"].iterrows():
        lines.append(
            f"| {r['key']} | {int(r['n']):,} | {r['win_rate_pct']:.2f} | {r['closed_pl']:,.2f} | "
            f"{r['profit_factor']} | {r['eligibility']} |"
        )
    lines += [
        "",
        f"> 全期对照：闭合样本共 {total_closed_n:,} 笔、closed_pl 合计 {total_closed_pl:,.2f} SGD；",
    ]
    if base:
        lines.append(
            f"> 基准自检（对照 all_trades.parquet）：闭合 n {total_closed_n:,} vs {base['closed_n']:,} "
            f"{'✅' if total_closed_n == base['closed_n'] else '❌'}；"
            f"closed_pl {total_closed_pl:,.2f} vs {base['closed_pl']:,.2f} SGD "
            f"{'✅' if abs(total_closed_pl - base['closed_pl']) < 1e-6 else '❌'}。"
        )
    lines += [
        f"> ACTIVE 浮动全期合计 {floating_sum:,.4f} SGD（无 close_time，不归属本周，仅描述性单列）。",
        "",
        "## 2. 品种贡献（Top 5 / Bot 5，按本周 closed_pl）",
        "",
    ]
    inst = app[app.section == "instrument"].set_index("key")
    top = inst.sort_values("closed_pl", ascending=False).head(5)
    bot = inst.sort_values("closed_pl", ascending=True).head(5)
    lines += ["**Top 5（盈利贡献）**", "",
              "| instrument | n | 胜率% | closed_pl | 资格 |", "| --- | ---: | ---: | ---: | --- |"]
    for k, r in top.iterrows():
        lines.append(f"| {k} | {int(r['n']):,} | {r['win_rate_pct']:.2f} | {r['closed_pl']:,.2f} | {r['eligibility']} |")
    lines += ["", "**Bot 5（亏损贡献）**", "",
              "| instrument | n | 胜率% | closed_pl | 资格 |", "| --- | ---: | ---: | ---: | --- |"]
    for k, r in bot.iterrows():
        lines.append(f"| {k} | {int(r['n']):,} | {r['win_rate_pct']:.2f} | {r['closed_pl']:,.2f} | {r['eligibility']} |")

    lines += ["", "## 3. 时段贡献（session）", "",
              "| session | n | 胜率% | closed_pl | PF | 资格 |", "| --- | ---: | ---: | ---: | ---: | --- |"]
    for _, r in app[app.section == "session"].sort_values("closed_pl", ascending=False).iterrows():
        lines.append(f"| {r['key']} | {int(r['n']):,} | {r['win_rate_pct']:.2f} | {r['closed_pl']:,.2f} | "
                     f"{r['profit_factor']} | {r['eligibility']} |")

    lines += ["", "## 4. MC 置信档表现（confidence_band）", "",
              "| confidence_band | n | 胜率% | closed_pl | PF | 资格 |", "| --- | ---: | ---: | ---: | ---: | --- |"]
    for _, r in app[app.section == "confidence_band"].iterrows():
        lines.append(f"| {r['key']} | {int(r['n']):,} | {r['win_rate_pct']:.2f} | {r['closed_pl']:,.2f} | "
                     f"{r['profit_factor']} | {r['eligibility']} |")

    cf = app[app.section == "counterfactual"].set_index("key")
    sub_row = cf.loc["high_conf_aligned_edge"] if "high_conf_aligned_edge" in cf.index else None
    rest_row = cf.loc["remaining"] if "remaining" in cf.index else None
    lines += ["", "## 5. 反事实高置信过滤对比（本周内，high_confidence ∧ direction_match ∧ has_edge）",
              "",
              "| 子集 | n | 胜率% | closed_pl | PF | 资格 |",
              "| --- | ---: | ---: | ---: | ---: | --- |"]
    if sub_row is not None:
        lines.append(f"| 高置信同向有边际 | {int(sub_row['n']):,} | {sub_row['win_rate_pct']:.2f} | "
                     f"{sub_row['closed_pl']:,.2f} | {sub_row['profit_factor']} | {sub_row['eligibility']} |")
    if rest_row is not None:
        lines.append(f"| 其余闭合交易 | {int(rest_row['n']):,} | {rest_row['win_rate_pct']:.2f} | "
                     f"{rest_row['closed_pl']:,.2f} | {rest_row['profit_factor']} | {rest_row['eligibility']} |")
    ref = _ref_json()
    if ref:
        hs = ref.get("high_conf_aligned_edge_only", {})
        lines += ["",
                  f"> 全期参考（`summary_counterfactual.json`，含 ACTIVE 口径差异，不与本周数字相加）："
                  f"高置信同向有边际 {hs.get('trades', '—')} 笔、closed_total_pl="
                  f"{hs.get('closed_total_pl', '—')}、胜率 {hs.get('win_rate_pct', '—')}%；"
                  f"阈值 mc_confidence ≥ 0.55。本周该子集样本量小，结论以资格档为准。"]

    lines += ["", "## 6. 币种组贡献（currency_group）", "",
              "| currency_group | n | 胜率% | closed_pl | 资格 |", "| --- | ---: | ---: | ---: | --- |"]
    for _, r in app[app.section == "currency_group"].sort_values("closed_pl", ascending=False).iterrows():
        lines.append(f"| {r['key']} | {int(r['n']):,} | {r['win_rate_pct']:.2f} | {r['closed_pl']:,.2f} | {r['eligibility']} |")

    lines += read_overall_refs()

    lines += [
        "",
        "## 7. 下周关注（人工补充占位，脚本不自动填充结论）",
        "",
        "- [ ] 待补充：本周 Bot 5 品种是否为持续性弱势（结合 `data/processed/rules/r1_direction_filter.csv`）",
        "- [ ] 待补充：R3 熔断触发密集时段（参考 `data/processed/rules/r3_trigger_log.csv`）",
        "- [ ] 待补充：事件日历接入前 R2 维持休眠，无事件窗口参数可调（见 `rules/r2_event_downgrade.md`）",
        "- [ ] 待补充：资金权益曲线（F1-3）缺失期间，本报告不提供净值百分比与回撤曲线",
        "",
        "## 8. 口径与局限",
        "",
        "1. 本周数字全部来自闭合样本 `closed_pl`；ACTIVE 浮动 `floating_pl` 不归属本周。",
        "2. 样本资格：n≥1000 可结论；300–999 有限参考；<300 不结论；本周多数分群 n<300，按档措辞。",
        "3. 无起始资金/余额序列，不输出权益净值曲线；周报 P&L 为闭合金额汇总，非账户权益变动。",
        "4. 规则产物引用（存在时）：`data/processed/rules/r1_direction_filter.csv`、"
        "`data/processed/rules/r3_drawdown_breaker.csv`、`data/processed/rules/r3_trigger_log.csv`。",
    ]
    (WEEKLY_DIR / f"{week_label}.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
