#!/usr/bin/env python3
"""
build_validation_split.py — F3-6 样本内 / 样本外切分验证

目的：把 F3-3 / F3-5 已交付的各「规则对比表」在**样本内**（2026-10-22 → 2026-11-30）
与**样本外**（2026-12-01 → 数据截止）两个窗口上分别复算，检验规则边际是否在样本外保持，
并标注疑似过拟合规则。

口径（与各规则脚本单一来源，不在此复制规则定义）：
  · 闭合样本 = is_active == False 且 exit_reason ∈ {TP, SL}；P&L 主列 closed_pl（SGD）；
  · 复用 build_rules_direction_filter（R1-L1）、build_rules_direction_filter_hf / combo
    （R1-L2 与组合）、build_rules_drawdown_breaker（R3）、build_rules_sizing（仓位管理）
    的定义函数；窗口归属以 close_time（UTC）判定；
  · live_101 与 live_small_001 分组分列，禁止跨组相加。

无泄漏约束（"规则参数不得使用样本外信息拟合"）：
  · 由数据拟合的参数一律**只用样本内拟合、再原样应用到样本外**：
      - R1-L2 的 ATR(14) 四分位分档边界；
      - 仓位管理的币种赢面档位 A/B/C/D（赢面由样本内逐币种复算）；
  · 固定先验阈值（confidence 0.55/0.45/0.30、R3 的 N=3/5 与 5%/10%、赢面 75/65/55）
    不随窗口变化，天然无泄漏。

输出：
  reports/rules/validation_split.md           人读报告（每份规则对比表给出样本内/外两行）
  data/processed/rules/validation_split.csv   机读明细

用法（仓库根目录）：
  ./venv/bin/python scripts/build_validation_split.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import build_rules_direction_filter as r1  # noqa: E402
import build_rules_drawdown_breaker as r3  # noqa: E402
import build_rules_sizing as sz  # noqa: E402
import build_rules_direction_filter_hf as hf  # noqa: E402
import build_rules_combo_filter as cb  # noqa: E402  （间接复用 hf，保证 MA/MC 口径单一来源）
from rules_common import eligibility  # noqa: E402  样本量资格三档（单一来源）

DETAIL = ROOT / "data" / "processed" / "mc" / "mc_trade_full_report.csv"
OUT_MD = ROOT / "reports" / "rules" / "validation_split.md"
OUT_CSV = ROOT / "data" / "processed" / "rules" / "validation_split.csv"

ACCOUNT_GROUPS = ["live_101", "live_small_001"]
GRANULARITIES = ["M30", "H1"]
W_IN, W_OUT = "样本内", "样本外"
IN_END = pd.Timestamp("2026-11-30 23:59:59", tz="UTC")

# 判定阈值（描述性筛查，非统计检验）
OOS_MIN = 60            # 样本外子集 n 低于此，仅记录不做过拟合判定
OVERFIT_EDGE_PP = 3.0   # 样本内相对基线胜率抬升阈值（百分点）

CSV_COLS = [
    "table", "account_group", "rule_id", "rule_label", "window",
    "n", "win_rate_pct", "baseline_win_rate_pct", "uplift_pp",
    "closed_pl", "baseline_pl", "variant_pl", "delta_pl", "profit_factor",
    "baseline_max_dd", "variant_max_dd", "avg_multiplier", "frozen_triggers",
    "eligibility", "verdict", "overfit",
]


def fstats(sub) -> dict:
    """过滤类子集统计，复用 R1-L1 口径（含胜率、PF、资格）。"""
    if sub is None or len(sub) == 0:
        return {"n": 0, "wins": 0, "win_rate_pct": 0.0, "closed_pl": 0.0,
                "profit_factor": 0.0, "eligibility": "不结论"}
    m = r1.metrics(sub)
    m["eligibility"] = eligibility(m["n"])
    return m


def judge(uplift_in, uplift_out, n_out) -> tuple[str, bool]:
    """过滤类规则过拟合筛查：uplift 为相对**同窗口**基线的胜率差（pp）。"""
    if uplift_in is None or n_out == 0:
        return "样本外无数据", False
    if n_out < OOS_MIN:
        return ("样本外不足（疑似待验）" if uplift_in >= OVERFIT_EDGE_PP else "样本外不足"), False
    if uplift_in >= OVERFIT_EDGE_PP and uplift_out < 0:
        return "疑似过拟合（样本外反转）", True
    if uplift_in >= OVERFIT_EDGE_PP and uplift_out < 1.0:
        return "边际消失", False
    if uplift_in > 0 and uplift_out > 0:
        return "边际保持", False
    if uplift_in > 0:
        return "边际衰减", False
    return "无边际", False


def judge_sim(effect_in, effect_out, n_out) -> tuple[str, bool]:
    """模拟类规则（R3/仓位）方向一致性筛查。effect 为规则主效应（>0 为改善）。"""
    if n_out == 0:
        return "样本外无数据", False
    if n_out < OOS_MIN:
        return "样本外不足", False
    if effect_in > 0 and effect_out > 0:
        return "方向保持", False
    if effect_in > 0 and effect_out <= 0:
        return "可疑（样本外未保持）", True
    return "无改善", False


def load_windows() -> dict:
    df = pd.read_csv(DETAIL)
    closed = df[(df["is_active"] == False) & df["exit_reason"].isin(["TP", "SL"])].copy()  # noqa: E712
    for c in ("open_time", "close_time"):
        closed[c] = pd.to_datetime(closed[c], utc=True, errors="coerce")
    closed = closed.sort_values("close_time").reset_index(drop=True)
    return {
        W_IN: closed[closed["close_time"] <= IN_END].copy(),
        W_OUT: closed[closed["close_time"] > IN_END].copy(),
    }


def emit_pair(rows, table, g, rid, label, stats, bases):
    """统一发射：同一规则给出样本内/样本外两行。"""
    s_in, s_out = stats[W_IN], stats[W_OUT]
    b_in, b_out = bases[W_IN], bases[W_OUT]
    up_in = round(s_in["win_rate_pct"] - b_in["win_rate_pct"], 2) if s_in["n"] else None
    up_out = round(s_out["win_rate_pct"] - b_out["win_rate_pct"], 2) if s_out["n"] else None
    verdict, overfit = judge(up_in, up_out, s_out["n"])
    for wname in (W_IN, W_OUT):
        s, b = stats[wname], bases[wname]
        rows.append({
            "table": table, "account_group": g, "rule_id": rid, "rule_label": label,
            "window": wname, "n": s["n"], "win_rate_pct": s["win_rate_pct"],
            "baseline_win_rate_pct": b["win_rate_pct"],
            "uplift_pp": up_in if wname == W_IN else up_out,
            "closed_pl": s["closed_pl"], "baseline_pl": b["closed_pl"],
            "variant_pl": s["closed_pl"], "delta_pl": round(s["closed_pl"] - b["closed_pl"], 2),
            "profit_factor": s.get("profit_factor", s.get("pf", 0.0)),
            "eligibility": eligibility(s["n"]), "verdict": verdict, "overfit": overfit,
        })


# ── R1-L1 方向 / 置信过滤 ────────────────────────────────────────────────
def build_r1l1_rows(windows) -> list[dict]:
    rows: list[dict] = []
    for g in ACCOUNT_GROUPS:
        bases, rulesets = {}, {}
        for wname, wdf in windows.items():
            gdf = wdf[wdf["account_group"] == g]
            bases[wname] = fstats(gdf)
            rulesets[wname] = {
                f"{fam}|{rid}": (fam, rid, label, mask)
                for fam, rid, label, cond, mask in r1.build_rules(gdf)
            } if len(gdf) else {}
        for key, (fam, rid, label, mask_in) in rulesets[W_IN].items():
            stats = {}
            for wname in (W_IN, W_OUT):
                gdf = windows[wname][windows[wname]["account_group"] == g]
                entry = rulesets[wname].get(key)
                if entry is None:
                    stats[wname] = fstats(None)
                else:
                    mask = entry[3].reindex(gdf.index, fill_value=False).astype(bool)
                    stats[wname] = fstats(gdf[mask])
            emit_pair(rows, "R1-L1 方向/置信过滤", g, rid, label, stats, bases)
    return rows


# ── R1-L2 高频技术指标 + R1-L1×R1-L2 组合 ────────────────────────────────
def build_hf_combo_rows(windows) -> list[dict]:
    rows: list[dict] = []
    for gran in GRANULARITIES:
        enriched = {}
        for wname, wdf in windows.items():
            e = hf.attach_indicators(wdf.copy(), gran)
            enriched[wname] = e[e["trend"] != "UNKNOWN"].copy()

        # ATR 四分位边界：仅用样本内拟合，再应用到两个窗口
        ins_atr = enriched[W_IN]["atr"].dropna()
        bins, labels = None, []
        if len(ins_atr) >= 4:
            _, bins = pd.qcut(ins_atr, 4, retbins=True, duplicates="drop")
            k = len(bins) - 1
            labels = ["Q1低", "Q2", "Q3", "Q4高"][:k] if k == 4 else [f"Q{i + 1}" for i in range(k)]

        for wname in (W_IN, W_OUT):
            e = enriched[wname]
            if bins is not None:
                e = e.assign(atr_q=pd.cut(e["atr"], bins=bins, labels=labels, include_lowest=True))
            else:
                e = e.assign(atr_q="NA")
            enriched[wname] = e

        for g in ACCOUNT_GROUPS:
            bases_hf, bases_cb = {}, {}
            sub_hf, sub_cb = {}, {}
            for wname in (W_IN, W_OUT):
                gdf = enriched[wname][enriched[wname]["account_group"] == g].copy()
                if gdf.empty:
                    bases_hf[wname] = bases_cb[wname] = fstats(None)
                    sub_hf[wname] = sub_cb[wname] = {}
                    continue
                gdf["is_long"] = gdf["direction"].str.lower().str.contains("long|buy")
                gdf["is_short"] = gdf["direction"].str.lower().str.contains("short|sell")
                bases_hf[wname] = hf.baseline_stats(gdf)

                hf_rules = {
                    "ma_顺势": gdf[((gdf["trend"] == "BULL") & gdf["is_long"]) |
                                   ((gdf["trend"] == "BEAR") & gdf["is_short"])],
                    "ma_逆势": gdf[((gdf["trend"] == "BULL") & gdf["is_short"]) |
                                   ((gdf["trend"] == "BEAR") & gdf["is_long"])],
                    "ma_盘整": gdf[gdf["trend"] == "RANGING"],
                }
                for rc in ("OVERBOUGHT", "NEUTRAL", "OVERSOLD"):
                    hf_rules[f"RSI_{rc}"] = gdf[gdf["rsi_class"] == rc]
                for q in labels:
                    hf_rules[f"ATR_{q}"] = gdf[gdf["atr_q"] == q]
                sub_hf[wname] = {k: (hf.baseline_stats(v) if len(v) else fstats(None))
                                 for k, v in hf_rules.items()}

                # 组合：复用 combo 的 ma_bucket / mc_bucket
                gdf = gdf.assign(ma_bucket=gdf.apply(cb.ma_bucket, axis=1),
                                 mc_bucket=gdf.apply(cb.mc_bucket, axis=1))
                bases_cb[wname] = hf.baseline_stats(gdf)
                sub_cb[wname] = {
                    "双确认(MC同向×MA顺势)": hf.baseline_stats(
                        gdf[(gdf["mc_bucket"] == "同向") & (gdf["ma_bucket"] == "顺势")]) or fstats(None),
                    "双反向(MC逆向×MA逆势)": hf.baseline_stats(
                        gdf[(gdf["mc_bucket"] == "逆向") & (gdf["ma_bucket"] == "逆势")]) or fstats(None),
                }

            if not sub_hf[W_IN]:
                continue
            for rid in sub_hf[W_IN]:
                stats = {w: sub_hf[w].get(rid, fstats(None)) for w in (W_IN, W_OUT)}
                emit_pair(rows, f"R1-L2 高频技术指标（{gran}）", g, rid, rid, stats, bases_hf)
            for rid in sub_cb[W_IN]:
                stats = {w: sub_cb[w].get(rid, fstats(None)) for w in (W_IN, W_OUT)}
                emit_pair(rows, f"R1-L1×R1-L2 组合（{gran}）", g, rid, rid, stats, bases_cb)
    return rows


# ── R3 回撤熔断 ──────────────────────────────────────────────────────────
R3_VARIANTS = [
    ("R3-a", "a_N3_half", "half", "连续 3 笔亏损后减半仓（盈利一笔恢复）"),
    ("R3-a", "a_N5_half", "half", "连续 5 笔亏损后减半仓（盈利一笔恢复）"),
    ("R3-b", "b_5pct_half", "half", "回撤 > 序列毛盈利 5% 后减半仓（回落阈值内恢复）"),
    ("R3-b", "b_10pct_half", "half", "回撤 > 序列毛盈利 10% 后减半仓（回落阈值内恢复）"),
    ("R3-c", "c_cg_freeze", "freeze", "单币种组连续亏损 3 笔冻结（该组盈利一笔解除）"),
]


def _seq_subs(gdf):
    return [sub.sort_values("close_time").reset_index(drop=True) for _, sub in gdf.groupby("profile")]


def build_r3_rows(windows) -> list[dict]:
    rows: list[dict] = []
    for g in ACCOUNT_GROUPS:
        meta = {}
        for wname, wdf in windows.items():
            gdf = wdf[wdf["account_group"] == g]
            subs = [r3.baseline_stats(s) for s in _seq_subs(gdf)]
            base = r3.agg_baseline(subs) if subs else {"n": 0, "closed_pl": 0.0, "max_drawdown": 0.0}
            variants = {}
            for rid, variant, mode, desc in R3_VARIANTS:
                res = [r3.simulate(s, rid, variant, mode, desc, g, "") for s in _seq_subs(gdf)]
                agg = r3.agg_sim(res)
                agg.pop("rows", None)
                variants[variant] = (rid, desc, agg)
            meta[wname] = (base, variants)
        if meta[W_IN][0]["n"] == 0:
            continue
        for variant, (rid, desc, agg_in) in meta[W_IN][1].items():
            base_in, base_out = meta[W_IN][0], meta[W_OUT][0]
            agg_out = meta[W_OUT][1][variant][2]
            eff_in = round(base_in["max_drawdown"] - agg_in["sim_max_dd"], 2)
            eff_out = round(base_out["max_drawdown"] - agg_out["sim_max_dd"], 2)
            verdict, overfit = judge_sim(eff_in, eff_out, base_out["n"])
            for wname, base, agg in ((W_IN, base_in, agg_in), (W_OUT, base_out, agg_out)):
                rows.append({
                    "table": "R3 回撤熔断", "account_group": g, "rule_id": rid,
                    "rule_label": desc, "window": wname, "n": base["n"],
                    "win_rate_pct": base["win_rate_pct"], "baseline_win_rate_pct": base["win_rate_pct"],
                    "uplift_pp": None, "closed_pl": agg["sim_pl"], "baseline_pl": base["closed_pl"],
                    "variant_pl": agg["sim_pl"], "delta_pl": round(agg["sim_pl"] - base["closed_pl"], 2),
                    "profit_factor": agg["sim_pf"], "baseline_max_dd": base["max_drawdown"],
                    "variant_max_dd": agg["sim_max_dd"], "eligibility": eligibility(base["n"]),
                    "verdict": verdict, "overfit": overfit,
                })
    return rows


# ── 仓位管理（S1/S2/S3，赢面档位仅用样本内拟合）────────────────────────
def build_sizing_rows(windows) -> list[dict]:
    closed = sz.load_closed()
    closed["close_time"] = pd.to_datetime(closed["close_time"], utc=True, errors="coerce")
    w = {
        W_IN: closed[closed["close_time"] <= IN_END].copy(),
        W_OUT: closed[closed["close_time"] > IN_END].copy(),
    }
    ins = w[W_IN]
    wr = ins.groupby("instrument").agg(
        n=("closed_pl", "size"), wins=("closed_pl", lambda s: int((s > 0).sum())))
    wr["win_rate_pct"] = wr["wins"] / wr["n"] * 100
    tier_map = {inst: sz.TIER_MULT[sz.tier_of(r["win_rate_pct"], int(r["n"]))]
                for inst, r in wr.iterrows()}

    rows: list[dict] = []
    for g in ACCOUNT_GROUPS:
        base_by, sim_by = {}, {}
        for wname in (W_IN, W_OUT):
            gdf = w[wname][w[wname]["account_group"] == g]
            if gdf.empty:
                base_by[wname] = {"n": 0, "closed_pl": 0.0, "max_drawdown": 0.0, "win_rate_pct": 0.0}
                sim_by[wname] = {}
                continue
            subs = [sz.baseline_stats(s) for s in _seq_subs(gdf)]
            n = sum(x["n"] for x in subs)
            wins = sum(x["wins"] for x in subs)
            base_by[wname] = {
                "n": n, "wins": wins,
                "win_rate_pct": round(wins / n * 100, 2) if n else 0.0,
                "closed_pl": round(sum(x["closed_pl"] for x in subs), 2),
                "max_drawdown": round(max((x["max_drawdown"] for x in subs), default=0.0), 2),
            }
            sim_by[wname] = {
                "S1": sz.agg_sim([sz.simulate_winrate_tier(s, tier_map) for s in _seq_subs(gdf)]),
                "S2": sz.agg_sim([sz.simulate_cg_freeze(s) for s in _seq_subs(gdf)]),
                "S3": sz.agg_sim([sz.simulate_combined(s, tier_map) for s in _seq_subs(gdf)]),
            }
        if base_by[W_IN]["n"] == 0:
            continue
        for sid in ("S1", "S2", "S3"):
            delta_in = round(sim_by[W_IN][sid]["sim_pl"] - base_by[W_IN]["closed_pl"], 2)
            delta_out = round(sim_by[W_OUT][sid]["sim_pl"] - base_by[W_OUT]["closed_pl"], 2)
            verdict, overfit = judge_sim(delta_in, delta_out, base_by[W_OUT]["n"])
            for wname in (W_IN, W_OUT):
                base, sim = base_by[wname], sim_by[wname][sid]
                rows.append({
                    "table": "仓位管理（S1/S2/S3）", "account_group": g, "rule_id": sid,
                    "rule_label": {"S1": "赢面梯度仓位", "S2": "币种组连亏3笔冻结",
                                   "S3": "赢面梯度 + 币种组冻结"}[sid],
                    "window": wname, "n": base["n"], "win_rate_pct": base["win_rate_pct"],
                    "baseline_win_rate_pct": base["win_rate_pct"], "uplift_pp": None,
                    "closed_pl": sim["sim_pl"], "baseline_pl": base["closed_pl"],
                    "variant_pl": sim["sim_pl"], "delta_pl": round(sim["sim_pl"] - base["closed_pl"], 2),
                    "profit_factor": sim["sim_pf"], "baseline_max_dd": base["max_drawdown"],
                    "variant_max_dd": sim["sim_max_dd"], "avg_multiplier": sim["avg_multiplier"],
                    "frozen_triggers": f"{sim['frozen_trades']}/{sim['triggers']}",
                    "eligibility": eligibility(base["n"]), "verdict": verdict, "overfit": overfit,
                })
    return rows


def _pf(x):
    return "∞" if x == float("inf") else f"{x:.2f}"


def write_report(rows: list[dict], windows: dict) -> None:
    out = pd.DataFrame(rows)[CSV_COLS]
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT_CSV, index=False, encoding="utf-8-sig")

    L: list[str] = [
        "# F3-6 样本内 / 样本外切分验证",
        "",
        "> **切分口径**：样本内 `close_time ≤ 2026-11-30`（2026-10-22 → 11-30 调参）；"
        "样本外 `close_time > 2026-11-30`（2026-12-01 → 数据截止验证）。",
        "> 闭合口径 = `is_active == False` 且 `exit_reason ∈ {TP, SL}`，P&L 主列 `closed_pl`（SGD）。",
        "> **无泄漏约束**：由数据拟合的参数（R1-L2 的 ATR 四分位边界、仓位管理的币种赢面档位）"
        "仅用样本内拟合后原样应用到样本外；固定先验阈值不随窗口变化。",
        "> 各规则定义直接复用对应规则脚本（口径单一来源），本报告只做窗口切分复算。",
        "",
        "## 0. 窗口样本量",
        "",
        "| 窗口 | 区间 | live_101 | live_small_001 | 合计 | closed_pl (SGD) |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for wname, wdf in windows.items():
        g1 = int((wdf["account_group"] == "live_101").sum())
        g2 = int((wdf["account_group"] == "live_small_001").sum())
        rng = f"{wdf['close_time'].min():%Y-%m-%d} → {wdf['close_time'].max():%Y-%m-%d}" if len(wdf) else "—"
        L.append(f"| {wname} | {rng} | {g1:,} | {g2:,} | {len(wdf):,} | {wdf['closed_pl'].sum():,.2f} |")
    L += [
        "",
        "> 样本外仅百余笔（全部落在「不结论」档 n<300），任何样本外数字均为**描述性**，"
        "不足以据以确认或推翻规则。判定阈值仅为透明的描述性筛查，非统计检验。",
        "",
        "**判定图例**：`边际保持 / 方向保持`（样本内外同向改善）· `边际衰减`（同向但走弱）· "
        "`边际消失 / 无可结论` · `疑似过拟合`（样本内强、样本外反转）· `样本外不足`（样本外子集 n<60）。",
        "**判定依据**：过滤类规则以「相对同窗口基线的胜率差(pp)」为主效应；"
        "R3 回撤熔断以「最大回撤压缩额(SGD)」为主效应（其目的是压回撤，而非提升 P&L）；"
        "仓位管理以「ΔP&L」为主效应。样本外子集 n<60 一律不下过拟合判定。",
        "",
    ]

    tables = ["R1-L1 方向/置信过滤", "R1-L2 高频技术指标（M30）", "R1-L2 高频技术指标（H1）",
              "R1-L1×R1-L2 组合（M30）", "R1-L1×R1-L2 组合（H1）",
              "R3 回撤熔断", "仓位管理（S1/S2/S3）"]
    for table in tables:
        trs = [r for r in rows if r["table"] == table]
        if not trs:
            continue
        L += [f"## {table}", ""]
        for g in ACCOUNT_GROUPS:
            gt = [r for r in trs if r["account_group"] == g]
            if not gt:
                continue
            L += [f"### 账户组 `{g}`", ""]
            sim = table.startswith("R3") or table.startswith("仓位")
            if sim:
                L += ["| rule_id | 变体 | 窗口 | n | 基线P&L | 变体P&L | ΔP&L | 变体PF | 基线回撤 | 变体回撤 | 资格 | 判定 |",
                      "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |"]
            else:
                L += ["| rule_id | 规则 | 窗口 | n | 胜率% | PF | closed_pl | Δ基线(pp) | 资格 | 判定 |",
                      "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- |"]
            seen: list[str] = []
            for r in gt:
                if r["rule_id"] not in seen:
                    seen.append(r["rule_id"])
            for rid in seen:
                pair = [r for r in gt if r["rule_id"] == rid]
                for r in pair:
                    flag = " **①**" if r["overfit"] else ""
                    if sim:
                        L.append(
                            f"| {r['rule_id']} | {r['rule_label']} | {r['window']} | {r['n']:,} | "
                            f"{r['baseline_pl']:,.2f} | {r['variant_pl']:,.2f} | {r['delta_pl']:+,.2f} | "
                            f"{_pf(r['profit_factor'])} | {r['baseline_max_dd']:,.2f} | "
                            f"{r['variant_max_dd']:,.2f} | {r['eligibility']} | {r['verdict']}{flag} |")
                    else:
                        up = "—" if r["uplift_pp"] is None else f"{r['uplift_pp']:+.2f}"
                        L.append(
                            f"| {r['rule_id']} | {r['rule_label']} | {r['window']} | {r['n']:,} | "
                            f"{r['win_rate_pct']:.2f} | {_pf(r['profit_factor'])} | {r['closed_pl']:,.2f} | "
                            f"{up} | {r['eligibility']} | {r['verdict']}{flag} |")
            L.append("")

    # 过拟合汇总
    flagged = sorted({(r["table"], r["account_group"], r["rule_id"], r["rule_label"])
                      for r in rows if r["overfit"]})
    L += ["## 过拟合标注汇总", ""]
    if flagged:
        L += ["| 规则表 | 账户组 | rule_id | 规则 |", "| --- | --- | --- | --- |"]
        for t, g, rid, lbl in flagged:
            L.append(f"| {t} | {g} | {rid} | {lbl} |")
        L += ["", "> 标注条件：样本内相对基线胜率抬升 ≥ 3pp，且样本外出现反转（样本外子集 n≥60）。"
              "样本外 n<60 的规则一律只记「样本外不足」，不做过拟合判定。", ""]
    else:
        L += ["- 无规则满足「样本内强边际 + 样本外反转且样本外 n≥60」的过拟合判定条件。", ""]

    # 结论
    hold = [r for r in rows if r["verdict"] in ("边际保持", "方向保持")]
    L += [
        "## 结论（采纳 / 不采纳 / 继续观察 三选一）",
        "",
        "**结论：继续观察。**",
        "",
        f"- 样本外窗口仅 {len(windows[W_OUT]):,} 笔（live_101 / live_small_001 各组更少），"
        "全部落在「不结论」档（n<300），无法在样本外确认或推翻任何规则；",
        "- 样本内拟合、样本外应用的参数（币种赢面档位、ATR 四分位）在样本外因样本量过小"
        "无法给出稳定读数；",
        f"- 本期无规则达到「边际保持 / 方向保持」且样本外样本量达标的采纳条件"
        f"（当前满足方向一致且 n≥{OOS_MIN} 的条目：{len(hold)} 条，均为描述性，不作采纳依据）；",
        f"- 标注为疑似过拟合的规则 {len(flagged)} 条，仅作后续观察重点，不据此调整参数。",
        "",
        "## 使用限制",
        "",
        "1. 本报告为**历史闭合样本的窗口切分事后统计**，不是前向回测，未计滑点/点差/执行延迟。",
        "2. 样本外窗口短、样本少，窗口切分本身不消除数据选择偏差；规则参数未在任何窗口内被"
        "优化，仅做「同口径跨窗口是否存续」的描述性检验。",
        "3. R3 / 仓位管理为闭合 P&L 序列层面的**反事实缩放**，窗口切分处状态机重置，"
        "窗口内触发序列与全期并非简单加和关系，ΔP&L 不得解读为可实现收益。",
        "4. `live_small_001`（units=4）与 `live_101`（units≈10,000）P&L 量级不可比、不可加总。",
        "",
    ]
    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text("\n".join(L), encoding="utf-8")


def main() -> int:
    windows = load_windows()
    print("=" * 72)
    print("F3-6 样本内/外切分验证")
    print("=" * 72)
    for wname, wdf in windows.items():
        print(f"{wname}: n={len(wdf):,}  closed_pl={wdf['closed_pl'].sum():,.2f} SGD")

    rows: list[dict] = []
    rows += build_r1l1_rows(windows)
    print(f"  R1-L1 行数            : {len(rows)}")
    n0 = len(rows)
    rows += build_hf_combo_rows(windows)
    print(f"  R1-L2/组合 新增行数   : {len(rows) - n0}")
    n0 = len(rows)
    rows += build_r3_rows(windows)
    print(f"  R3 新增行数           : {len(rows) - n0}")
    n0 = len(rows)
    rows += build_sizing_rows(windows)
    print(f"  仓位管理 新增行数     : {len(rows) - n0}")

    write_report(rows, windows)
    flagged = {(r["table"], r["account_group"], r["rule_id"]) for r in rows if r["overfit"]}
    print(f"💾 {OUT_MD}")
    print(f"💾 {OUT_CSV}（{len(rows)} 行，疑似过拟合规则 {len(flagged)} 条）")
    print("✅ F3-6 样本内外切分验证完成")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
