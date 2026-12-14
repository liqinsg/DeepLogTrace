#!/usr/bin/env python3
"""
build_rules_drawdown_breaker.py — F3-5 R3 回撤熔断规则对比（纯本地数据，无外部行情）

输入：data/processed/mc/mc_trade_full_report.csv（MC × 交易对齐明细）

口径（D2 硬性约束）：
  · 闭合样本 = is_active == False 且 exit_reason ∈ {TP, SL}，P&L 主列 closed_pl；
  · 序列按 close_time 升序，按 (account_group, profile) 分别成序列；
    live_101 与 live_small_001 两组 P&L 不混合、不相加；同一账户组内不同 profile/账户
    也不交错拼接（避免把多账户交易拼成虚假长连败）；
  · 仓位缩放为**反事实模拟**：触发后新笔仓位倍数（0.5 减半 / 0 冻结）只作用于 P&L
    贡献（scaled_pl = raw_closed_pl × multiplier），不引入新成交价、不生成新订单。

规则变体：
  R3-a 连续 N 笔亏损后减半仓（half, N=3 / N=5；盈利一笔后恢复 1.0）
  R3-b 累计回撤超阈值后减半仓（half；阈值 = 该序列毛盈利 × 5% / 10%；回撤回落阈值内恢复）
  R3-c 单币种组（currency_group）连续亏损 3 笔熔断冻结（frozen, multiplier=0；
        该组出现盈利一笔后解除冻结）

局限（F1-3 阻塞项，不得编造）：
  · 无起始资金 / 账户余额序列，**不输出权益净值百分比曲线**；
  · 仅在闭合 P&L 序列层面做熔断模拟；倍数只缩放历史 P&L，不代表可成交执行。

输出：
  data/processed/rules/r3_drawdown_breaker.csv  规则对比明细（基线 + 各变体，按 account_group 汇总）
  data/processed/rules/r3_trigger_log.csv      触发时点记录（含 profile / currency_group）
  data/processed/rules/r3_drawdown_breaker_summary.md  文字结论与局限说明

只读参考（不修改）：data/processed/ai_training_cnn/performance_summary.csv、
account_group_summary.csv（其口径为 realized_pl、按 profile/account、按 open_time 排序，
仅做口径一致性核对，不改动文件）。

用法（仓库根目录）：
  ./venv/bin/python scripts/build_rules_drawdown_breaker.py
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from rules_common import eligibility  # noqa: E402  样本量资格三档（单一来源）

ROOT = Path(__file__).resolve().parents[1]
DETAIL = ROOT / "data" / "processed" / "mc" / "mc_trade_full_report.csv"
CNN_DIR = ROOT / "data" / "processed" / "ai_training_cnn"
OUT_DIR = ROOT / "data" / "processed" / "rules"

# D2 闭合基准自检：不再硬编码历史行数（不同数据集行数不同），改为从权威明细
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

ACCOUNT_GROUPS = ["live_101", "live_small_001"]


@dataclass
class SimResult:
    rule_id: str
    variant: str
    mode: str
    threshold_desc: str
    triggers: int = 0
    first_trigger_time: str = ""
    half_trades: int = 0
    frozen_trades: int = 0
    sim_pl: float = 0.0
    sim_gross_profit: float = 0.0
    sim_gross_loss: float = 0.0
    sim_pf: float = 0.0
    sim_max_dd: float = 0.0
    rows: list[dict] = field(default_factory=list)


def baseline_stats(seq: pd.DataFrame) -> dict:
    """单条 (account_group, profile) 序列的闭合统计。"""
    pl = seq["closed_pl"].astype(float)
    gp = float(pl[pl > 0].sum())
    gl = float(-pl[pl < 0].sum())
    cum = pl.cumsum()
    max_dd = float((cum.cummax() - cum).max()) if len(cum) else 0.0
    longest = run = 0
    for p in pl:
        if p < 0:
            run += 1
            longest = max(longest, run)
        else:
            run = 0
    return {
        "n": int(len(seq)),
        "wins": int(seq["win"].sum()),
        "closed_pl": round(float(pl.sum()), 2),
        "gross_profit": round(gp, 2),
        "gross_loss": round(gl, 2),
        "pf": round(gp / gl, 4) if gl > 0 else (float("inf") if gp > 0 else 0.0),
        "max_loss_streak": int(longest),
        "max_drawdown": round(max_dd, 2),
    }


def simulate(seq: pd.DataFrame, rule_id: str, variant: str, mode: str,
             threshold_desc: str, account_group: str, profile: str) -> SimResult:
    """单序列仓位缩放模拟；状态机由 rule_id 决定。"""
    res = SimResult(rule_id=rule_id, variant=variant, mode=mode, threshold_desc=threshold_desc)
    if seq.empty:
        return res

    pl = seq["closed_pl"].astype(float).to_numpy()
    times = seq["close_time"].astype(str).to_numpy()
    tids = seq["trade_id"].astype(str).to_numpy()
    insts = seq["instrument"].astype(str).to_numpy()
    cgs = seq["currency_group"].astype(str).to_numpy()

    # R3-a 状态
    a_loss_streak = 0
    a_broken = False
    # R3-b 状态
    b_peak = 0.0
    b_cum = 0.0
    b_broken = False
    b_threshold = None
    if rule_id == "R3-b":
        gp_baseline = float(pl[pl > 0].sum())
        ratio = 0.05 if "5pct" in variant else 0.10
        b_threshold = ratio * gp_baseline
    # R3-c 状态（按 currency_group）
    cg_streak: dict[str, int] = {}
    cg_frozen: dict[str, bool] = {}

    sim_cum = 0.0
    sim_peak = 0.0
    sim_max_dd = 0.0
    sim_gp = 0.0
    sim_gl = 0.0

    for i in range(len(pl)):
        raw = float(pl[i])
        mult = 1.0
        trigger_reason = ""

        if rule_id == "R3-a":
            n_loss = 3 if "N3" in variant else 5
            if a_broken:
                mult = 0.5
            if raw < 0:
                a_loss_streak += 1
                if not a_broken and a_loss_streak == n_loss:
                    res.triggers += 1
                    trigger_reason = f"连续亏损 {n_loss} 笔触发（第 {i + 1} 笔）→ 后续减半仓"
                    res.first_trigger_time = res.first_trigger_time or times[i]
                    a_broken = True
                    mult = 0.5
            else:
                a_loss_streak = 0
                if a_broken:
                    a_broken = False  # 盈利一笔后恢复正常仓位

        elif rule_id == "R3-b":
            if b_broken:
                mult = 0.5
            b_cum += raw
            b_peak = max(b_peak, b_cum)
            dd = b_peak - b_cum
            ratio_label = "5%" if "5pct" in variant else "10%"
            if not b_broken and dd > b_threshold:
                res.triggers += 1
                trigger_reason = (f"累计回撤 {dd:.2f} > 阈值 {b_threshold:.2f}"
                                  f"（毛盈利 × {ratio_label}）→ 减半仓")
                res.first_trigger_time = res.first_trigger_time or times[i]
                b_broken = True
                mult = 0.5
            elif b_broken and dd <= b_threshold:
                b_broken = False  # 回撤回落阈值内恢复

        elif rule_id == "R3-c":
            cg = cgs[i]
            cg_streak.setdefault(cg, 0)
            cg_frozen.setdefault(cg, False)
            if cg_frozen[cg]:
                mult = 0.0
            if raw < 0:
                cg_streak[cg] += 1
                if not cg_frozen[cg] and cg_streak[cg] == 3:
                    res.triggers += 1
                    trigger_reason = f"币种组 {cg} 连续亏损 3 笔触发熔断 → 冻结该组新仓"
                    res.first_trigger_time = res.first_trigger_time or times[i]
                    cg_frozen[cg] = True
                    mult = 0.0
            else:
                cg_streak[cg] = 0
                if cg_frozen[cg]:
                    cg_frozen[cg] = False

        scaled = raw * mult
        sim_cum += scaled
        sim_peak = max(sim_peak, sim_cum)
        sim_max_dd = max(sim_max_dd, sim_peak - sim_cum)
        if scaled > 0:
            sim_gp += scaled
        elif scaled < 0:
            sim_gl += -scaled

        if mult == 0.5:
            res.half_trades += 1
        elif mult == 0.0:
            res.frozen_trades += 1

        if trigger_reason:
            res.rows.append({
                "account_group": account_group,
                "profile": profile,
                "rule_id": rule_id,
                "variant": variant,
                "triggered_at": times[i],
                "trade_id": tids[i],
                "instrument": insts[i],
                "currency_group": cgs[i],
                "reason": trigger_reason,
                "applied_multiplier": mult,
                "raw_closed_pl": round(raw, 4),
                "scaled_pl": round(scaled, 4),
            })

    res.sim_pl = round(sim_cum, 2)
    res.sim_gross_profit = round(sim_gp, 2)
    res.sim_gross_loss = round(sim_gl, 2)
    res.sim_pf = round(sim_gp / sim_gl, 4) if sim_gl > 0 else (float("inf") if sim_gp > 0 else 0.0)
    res.sim_max_dd = round(sim_max_dd, 2)
    return res


def agg_baseline(items: list[dict]) -> dict:
    n = sum(x["n"] for x in items)
    wins = sum(x["wins"] for x in items)
    gp = round(sum(x["gross_profit"] for x in items), 2)
    gl = round(sum(x["gross_loss"] for x in items), 2)
    pl = round(sum(x["closed_pl"] for x in items), 2)
    return {
        "n": n,
        "wins": wins,
        "win_rate_pct": round(wins / n * 100, 2) if n else 0.0,
        "closed_pl": pl,
        "gross_profit": gp,
        "gross_loss": gl,
        "pf": round(gp / gl, 4) if gl > 0 else 0.0,
        "max_loss_streak": max((x["max_loss_streak"] for x in items), default=0),
        "max_drawdown": round(max((x["max_drawdown"] for x in items), default=0.0), 2),
        "dd_pct_of_gross_profit": round(
            max((x["max_drawdown"] for x in items), default=0.0) / gp * 100, 2) if gp > 0 else 0.0,
    }


def agg_sim(results: list[SimResult]) -> dict:
    gp = round(sum(r.sim_gross_profit for r in results), 2)
    gl = round(sum(r.sim_gross_loss for r in results), 2)
    times = [r.first_trigger_time for r in results if r.first_trigger_time]
    return {
        "triggers": sum(r.triggers for r in results),
        "first_trigger_time": min(times) if times else "",
        "half_trades": sum(r.half_trades for r in results),
        "frozen_trades": sum(r.frozen_trades for r in results),
        "sim_pl": round(sum(r.sim_pl for r in results), 2),
        "sim_gross_profit": gp,
        "sim_gross_loss": gl,
        "sim_pf": round(gp / gl, 4) if gl > 0 else (float("inf") if gp > 0 else 0.0),
        "sim_max_dd": round(max((r.sim_max_dd for r in results), default=0.0), 2),
        "rows": [row for r in results for row in r.rows],
    }


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(DETAIL)
    closed = df[(df["is_active"] == False) & (df["exit_reason"].isin(["TP", "SL"]))].copy()  # noqa: E712
    closed["close_time"] = pd.to_datetime(closed["close_time"], utc=True, errors="coerce")
    closed = closed.sort_values("close_time").reset_index(drop=True)

    total_rows = len(df)
    closed_n = len(closed)
    closed_wins = int(closed["win"].sum())
    closed_pl_sum = round(float(closed["closed_pl"].sum()), 2)
    basesrc = baseline_from_source()

    def _ok(a, b) -> str:
        if a is None or b is None:
            return "—"
        return "✅" if abs(float(a) - float(b)) < 1e-6 else "❌"

    print("=" * 72)
    print("F3-5 R3 回撤熔断规则对比 — 自检（对照 all_trades.parquet）")
    print("=" * 72)
    if basesrc:
        print(f"明细总行数          : {total_rows:,}（对照 {basesrc['total_rows']:,}）{_ok(total_rows, basesrc['total_rows'])}")
        print(f"闭合样本 n          : {closed_n:,}（对照 {basesrc['closed_n']:,}）{_ok(closed_n, basesrc['closed_n'])}")
        print(f"闭合胜笔 wins        : {closed_wins:,}（对照 {basesrc['closed_wins']:,}）{_ok(closed_wins, basesrc['closed_wins'])}")
        print(f"闭合 closed_pl 合计  : {closed_pl_sum:,.2f} SGD（对照 {basesrc['closed_pl']:,.2f}）{_ok(closed_pl_sum, basesrc['closed_pl'])}")
    else:
        print("⚠️  未找到 all_trades.parquet，仅打印重算值，跳过对照")
        print(f"明细总行数          : {total_rows:,}")
        print(f"闭合样本 n          : {closed_n:,}")
        print(f"闭合胜笔 wins        : {closed_wins:,}")
        print(f"闭合 closed_pl 合计  : {closed_pl_sum:,.2f} SGD")

    if basesrc and (total_rows != basesrc["total_rows"] or closed_n != basesrc["closed_n"]
                    or closed_wins != basesrc["closed_wins"]
                    or abs(closed_pl_sum - basesrc["closed_pl"]) >= 1e-6):
        print("❌ 基准自检不通过：明细与 all_trades.parquet 不一致（中间产物可能过期），终止。")
        return 1

    # ── 只读参考核对（不修改这两个文件）────────────────────────────
    ref_notes: list[str] = []
    ag_path = CNN_DIR / "account_group_summary.csv"
    if ag_path.exists():
        ag = pd.read_csv(ag_path)
        ref_notes.append("account_group_summary.csv（既有口径：realized_pl / open_time 升序 / 按 account 汇总）：")
        for _, r in ag.iterrows():
            ref_notes.append(
                f"  · {r['name']}: closed_trades={int(r['closed_trades'])}, "
                f"total_pl_closed={r['total_pl_closed']:.4f}, max_drawdown_closed={r['max_drawdown_closed']:.4f}, "
                f"max_loss_streak={int(r['max_loss_streak'])}"
            )
    ps_path = CNN_DIR / "performance_summary.csv"
    if ps_path.exists():
        ps = pd.read_csv(ps_path)
        ref_notes.append("performance_summary.csv（既有口径：realized_pl / open_time 升序 / 按 profile）：")
        for _, r in ps.iterrows():
            ref_notes.append(
                f"  · {r['name']}: closed_trades={int(r['closed_trades'])}, "
                f"total_pl_closed={r['total_pl_closed']:.4f}, max_drawdown_closed={r['max_drawdown_closed']:.4f}"
            )

    cmp_rows: list[dict] = []
    trigger_rows: list[dict] = []
    baseline_block: dict[str, dict] = {}
    sub_baselines: list[dict] = []

    variants = [
        ("R3-a", "a_N3_half", "half", "连续 3 笔亏损后减半仓（盈利一笔恢复）"),
        ("R3-a", "a_N5_half", "half", "连续 5 笔亏损后减半仓（盈利一笔恢复）"),
        ("R3-b", "b_5pct_half", "half", "回撤 > 序列毛盈利 5% 后减半仓（回落阈值内恢复）"),
        ("R3-b", "b_10pct_half", "half", "回撤 > 序列毛盈利 10% 后减半仓（回落阈值内恢复）"),
        ("R3-c", "c_cg_freeze", "freeze", "单币种组连续亏损 3 笔冻结（该组盈利一笔解除）"),
    ]

    for g in ACCOUNT_GROUPS:
        subs = []
        for profile, sub in closed[closed["account_group"] == g].groupby("profile"):
            seq = sub.sort_values("close_time").reset_index(drop=True)
            b = baseline_stats(seq)
            b["profile"] = profile
            b["account_group"] = g
            subs.append(b)
            sub_baselines.append(b)
        base = agg_baseline(subs)
        baseline_block[g] = base
        print(f"\n[{g}] n={base['n']:,} 胜率={base['win_rate_pct']}% closed_pl={base['closed_pl']:,.2f} "
              f"PF={base['pf']} 最长连亏(子序列最大)={base['max_loss_streak']} "
              f"最大回撤(子序列最大)={base['max_drawdown']:,.2f} dd%GP={base['dd_pct_of_gross_profit']}%")

        cmp_rows.append({
            "account_group": g,
            "rule_id": "baseline",
            "variant": "无规则基线",
            "mode": "baseline",
            "threshold_desc": "—",
            "triggers": 0,
            "first_trigger_time": "",
            "half_trades": 0,
            "frozen_trades": 0,
            "n": base["n"],
            "baseline_closed_pl": base["closed_pl"],
            "variant_closed_pl": base["closed_pl"],
            "delta_pl": 0.0,
            "baseline_win_rate_pct": base["win_rate_pct"],
            "variant_win_rate_pct": base["win_rate_pct"],
            "baseline_pf": base["pf"],
            "variant_pf": base["pf"],
            "baseline_max_dd": base["max_drawdown"],
            "variant_max_dd": base["max_drawdown"],
            "baseline_gross_profit": base["gross_profit"],
            "baseline_gross_loss": base["gross_loss"],
            "max_loss_streak": base["max_loss_streak"],
            "eligibility": eligibility(base["n"]),
        })

        for rid, variant, mode, desc in variants:
            results = []
            for profile, sub in closed[closed["account_group"] == g].groupby("profile"):
                seq = sub.sort_values("close_time").reset_index(drop=True)
                results.append(simulate(seq, rid, variant, mode, desc, g, profile))
            agg = agg_sim(results)
            trigger_rows.extend(agg.pop("rows"))
            cmp_rows.append({
                "account_group": g,
                "rule_id": rid,
                "variant": variant,
                "mode": mode,
                "threshold_desc": desc,
                "triggers": agg["triggers"],
                "first_trigger_time": agg["first_trigger_time"],
                "half_trades": agg["half_trades"],
                "frozen_trades": agg["frozen_trades"],
                "n": base["n"],
                "baseline_closed_pl": base["closed_pl"],
                "variant_closed_pl": agg["sim_pl"],
                "delta_pl": round(agg["sim_pl"] - base["closed_pl"], 2),
                "baseline_win_rate_pct": base["win_rate_pct"],
                "variant_win_rate_pct": base["win_rate_pct"],
                "baseline_pf": base["pf"],
                "variant_pf": agg["sim_pf"],
                "baseline_max_dd": base["max_drawdown"],
                "variant_max_dd": agg["sim_max_dd"],
                "baseline_gross_profit": base["gross_profit"],
                "baseline_gross_loss": base["gross_loss"],
                "max_loss_streak": base["max_loss_streak"],
                "eligibility": eligibility(base["n"]),
            })

    cmp_df = pd.DataFrame(cmp_rows)
    cmp_path = OUT_DIR / "r3_drawdown_breaker.csv"
    cmp_df.to_csv(cmp_path, index=False, encoding="utf-8-sig")
    print(f"💾 {cmp_path}（{len(cmp_df)} 行）")

    trig_df = pd.DataFrame(trigger_rows, columns=[
        "account_group", "profile", "rule_id", "variant", "triggered_at", "trade_id",
        "instrument", "currency_group", "reason", "applied_multiplier",
        "raw_closed_pl", "scaled_pl"])
    trig_path = OUT_DIR / "r3_trigger_log.csv"
    trig_df.to_csv(trig_path, index=False, encoding="utf-8-sig")
    print(f"💾 {trig_path}（{len(trig_df)} 条触发记录）")

    write_summary(cmp_df, baseline_block, sub_baselines, ref_notes,
                   closed_n, closed_pl_sum, basesrc)
    print("✅ F3-5 回撤熔断对比完成")
    return 0


def write_summary(cmp_df: pd.DataFrame, baseline_block: dict, sub_baselines: list[dict],
                  ref_notes: list[str], closed_n: int, closed_pl_sum: float, base: dict) -> None:
    lines: list[str] = []
    lines += [
        "# F3-5 R3 回撤熔断规则对比（闭合 P&L 序列层面模拟）",
        "",
        "> 口径：闭合样本（`is_active==False` 且 `exit_reason ∈ {TP,SL}`），主列 `closed_pl`（SGD）；",
        "> 序列按 `close_time` 升序、按 `(account_group, profile)` 分别建立，组间 P&L 不混合、不相加。",
        "> 仓位倍数（0.5 减半 / 0 冻结）只缩放历史 P&L 贡献，**不引入新成交价、不生成订单**。",
        "",
        "## 0. 数据基准自检（对照 all_trades.parquet）",
        "",
    ]
    if base:
        lines += [
            f"- 闭合样本 n：{closed_n:,}（对照 {base['closed_n']:,}）"
            f"{'✅' if closed_n == base['closed_n'] else '❌'}",
            f"- 闭合 closed_pl 合计：{closed_pl_sum:,.2f} SGD（对照 {base['closed_pl']:,.2f}）"
            f"{'✅' if abs(closed_pl_sum - base['closed_pl']) < 1e-6 else '❌'}",
            "",
        ]
    else:
        lines += [
            f"- 未找到 all_trades.parquet，跳过对照；闭合 n {closed_n:,}，"
            f"closed_pl {closed_pl_sum:,.2f} SGD。",
            "",
        ]
    lines += [
        "## 1. 基线统计（无规则，account_group 汇总；明细为各 profile 子序列取最大值/合计）",
        "",
        "| account_group | n | 胜率% | closed_pl | 毛盈利 | 毛亏损 | PF | 最长连亏(子序列最大) | 最大回撤(子序列最大,SGD) | 回撤/毛盈利% | 资格 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for g, b in baseline_block.items():
        lines.append(
            f"| {g} | {b['n']:,} | {b['win_rate_pct']:.2f} | {b['closed_pl']:,.2f} | "
            f"{b['gross_profit']:,.2f} | {b['gross_loss']:,.2f} | {b['pf']} | "
            f"{b['max_loss_streak']} | {b['max_drawdown']:,.2f} | {b['dd_pct_of_gross_profit']:.2f} | {eligibility(b['n'])} |"
        )

    lines += ["", "### 子序列（account_group × profile）基线明细", "",
              "| account_group | profile | n | closed_pl | 最大回撤 | 最长连亏 |",
              "| --- | --- | ---: | ---: | ---: | ---: |"]
    for s in sub_baselines:
        lines.append(
            f"| {s['account_group']} | {s['profile']} | {s['n']:,} | {s['closed_pl']:,.2f} | "
            f"{s['max_drawdown']:,.2f} | {s['max_loss_streak']} |"
        )

    lines += ["", "### 与既有汇总文件的口径核对（只读，未改动）", ""]
    lines += ["```", *ref_notes, "```", ""]
    lines += [
        "口径差异说明：既有 `performance_summary.csv` 使用 `realized_pl`、按 `open_time` 排序、按",
        "profile 分组；`account_group_summary.csv` 进一步把同组多账户按时间交错汇总。本表使用闭合列",
        "`closed_pl`、按 `close_time` 排序、按 `(account_group, profile)` 子序列统计（不交错拼接）。",
        "闭合行 `closed_pl == realized_pl`，子序列 P&L 合计与 `performance_summary.csv` 各 profile 行",
        "应基本一致（浮点尾差）；回撤金额因排序键与分组粒度不同不逐位相等，属预期差异，不构成冲突。",
        "",
        "## 2. 规则变体对比（account_group 汇总）",
        "",
        "| account_group | 规则 | 变体 | 模式 | 触发次数 | 首次触发(UTC) | 减半笔数 | 冻结笔数 | 基线P&L | 变体P&L | ΔP&L | 基线PF | 变体PF | 基线最大回撤 | 变体最大回撤 | 资格 |",
        "| --- | --- | --- | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for _, r in cmp_df.iterrows():
        lines.append(
            f"| {r['account_group']} | {r['rule_id']} | {r['variant']} | {r['mode']} | "
            f"{int(r['triggers'])} | {str(r['first_trigger_time'])[:19] or '—'} | "
            f"{int(r['half_trades'])} | {int(r['frozen_trades'])} | {r['baseline_closed_pl']:,.2f} | "
            f"{r['variant_closed_pl']:,.2f} | {r['delta_pl']:+.2f} | {r['baseline_pf']} | "
            f"{r['variant_pf']} | {r['baseline_max_dd']:,.2f} | {r['variant_max_dd']:,.2f} | {r['eligibility']} |"
        )

    lines += [
        "",
        "## 3. 结论措辞",
        "",
        f"- `live_101`（n={baseline_block['live_101']['n']:,}，"
        f"{eligibility(baseline_block['live_101']['n'])}档）：触发次数与 ΔP&L 可作为规则**敏感性参考**；",
        "  但属历史反事实缩放，不是前向回测，不得解读为实盘预期收益。",
        f"- `live_small_001`（n={baseline_block['live_small_001']['n']:,}，"
        f"{eligibility(baseline_block['live_small_001']['n'])}档）：样本不足，所有变体数字仅作记录，不参与规则选型。",
        "- 胜率不随仓位倍数改变（倍数只缩放金额、不改变盈亏方向）；表中基线/变体胜率相同属预期。",
        "- ΔP&L 方向不定：冻结/减半主要压缩亏损贡献，净额可能高于基线（亏损被削去），",
        "  但毛盈利同步缩水、变体交易笔数不变；该表用于比较回撤（最大回撤列）压缩幅度，",
        "  ΔP&L 与变体 PF 不得解读为可实现的策略收益提升。",
        "",
        "## 4. 局限与阻塞项（F1-3，不得编造）",
        "",
        "1. **无起始资金 / 余额序列**：不输出权益净值百分比曲线；`最大回撤` 为闭合 P&L 累计序列",
        "   的峰谷金额（SGD），不是账户权益回撤百分比。",
        "2. 模拟未计滑点、点差、佣金与流动性约束；冻结/减半倍数为事后仓位缩放，未验证可成交性。",
        "3. R3-b 阈值锚定序列**历史毛盈利**比例，仅用于当期敏感性比较；实盘阈值应结合资金曲线设定。",
        "4. 前置资金余额序列（F1-3）补齐前，本规则不进入可执行风控参数；逐笔触发明细见 `r3_trigger_log.csv`。",
        "",
    ]
    (OUT_DIR / "r3_drawdown_breaker_summary.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"💾 {OUT_DIR / 'r3_drawdown_breaker_summary.md'}")


if __name__ == "__main__":
    raise SystemExit(main())
