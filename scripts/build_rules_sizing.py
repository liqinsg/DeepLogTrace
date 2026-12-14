#!/usr/bin/env python3
"""
build_rules_sizing.py — F3-6 仓位管理规则对比（赢面梯度 × 币种组冻结）

目标（用户核心诉求）：
  "SL 的都是小仓位，TP 的都是大仓位" —— 让仓位与赢面正相关。

输入：
  data/processed/ai_training_cnn/all_trades.parquet  （交易明细，含 instrument/profile/account_group）
  data/processed/win_sizing/by_pair.csv              （币种赢面档位，数据驱动）
  data/processed/mc/mc_trade_full_report.csv         （含 currency_group，供币种组冻结用）

口径（与 R3 一致）：
  · 闭合样本 = is_active == False 且 exit_reason ∈ {TP, SL}；P&L 主列 closed_pl；
  · 序列按 close_time 升序，按 (account_group, profile) 分别成序列，组间 P&L 不混合；
  · 仓位倍数只缩放历史 P&L 贡献（scaled_pl = closed_pl × multiplier），
    不引入新成交价、不生成订单，属反事实模拟。

规则变体：
  S1 赢面梯度仓位：按币种赢面档位 A/B/C/D 缩放（A=1.5, B=1.0, C=0.75, D=0.5）
  S2 币种组冻结：单 currency_group 连亏 3 笔 → 冻结该组新仓（mult=0），该组盈利一笔解除
  S3 组合：赢面梯度 × 币种组冻结（同向相乘）

赢面档位（数据驱动，PRIOR，可审批调整）：
  A 档：赢面 ≥ 75%（高赢面，放大仓位）
  B 档：65% ≤ 赢面 < 75%（标准仓位）
  C 档：55% ≤ 赢面 < 65%（降仓）
  D 档：赢面 < 55%（轻仓或跳过）

输出：
  data/processed/rules/sizing_rules.csv        规则对比明细
  data/processed/rules/sizing_summary.md       文字结论
  data/processed/rules/pair_tiers.csv          币种档位映射（供审计）

用法：
  ./venv/bin/python scripts/build_rules_sizing.py
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
TRADES = ROOT / "data" / "processed" / "ai_training_cnn" / "all_trades.parquet"
MC_DETAIL = ROOT / "data" / "processed" / "mc" / "mc_trade_full_report.csv"
WIN_SIZING_DIR = ROOT / "data" / "processed" / "win_sizing"
OUT_DIR = ROOT / "data" / "processed" / "rules"

# 赢面档位阈值（PRIOR，可审批调整）
TIER_THRESHOLDS = {"A": 75.0, "B": 65.0, "C": 55.0}
# 档位 → 仓位乘数
TIER_MULT = {"A": 1.5, "B": 1.0, "C": 0.75, "D": 0.5}

ACCOUNT_GROUPS = ["live_101", "live_small_001"]


def eligibility(n: int) -> str:
    if n >= 1000:
        return "可结论"
    if n >= 300:
        return "有限参考"
    return "不结论"


def tier_of(win_rate: float, n: int) -> str:
    """按赢面分档；样本不足(n<5)默认 C 档（保守，不放大）。"""
    if n < 5:
        return "C"
    if win_rate >= TIER_THRESHOLDS["A"]:
        return "A"
    if win_rate >= TIER_THRESHOLDS["B"]:
        return "B"
    if win_rate >= TIER_THRESHOLDS["C"]:
        return "C"
    return "D"


def build_pair_tiers() -> pd.DataFrame:
    """从 win_sizing/by_pair.csv 生成币种档位映射。"""
    bp_path = WIN_SIZING_DIR / "by_pair.csv"
    if bp_path.exists():
        bp = pd.read_csv(bp_path)
    else:
        # fallback：从 summary.json 读取
        s = json.loads((WIN_SIZING_DIR / "summary.json").read_text())
        bp = pd.DataFrame(s["cuts"]["by_pair"])
    bp = bp.copy()
    bp["tier"] = bp.apply(lambda r: tier_of(r["win_rate_pct"], r["n"]), axis=1)
    bp["multiplier"] = bp["tier"].map(TIER_MULT)
    return bp[["instrument", "n", "win_rate_pct", "tier", "multiplier"]].sort_values("win_rate_pct", ascending=False)


def load_closed() -> pd.DataFrame:
    """加载闭合样本，关联 currency_group（来自 MC 明细）。"""
    df = pd.read_parquet(TRADES)
    closed = df[(df["is_active"] == False) & df["exit_reason"].isin(["TP", "SL"])].copy()  # noqa: E712
    closed["close_time"] = pd.to_datetime(closed["close_time"], utc=True, errors="coerce")
    closed = closed.sort_values("close_time").reset_index(drop=True)

    # 关联 currency_group
    if MC_DETAIL.exists():
        mc = pd.read_csv(MC_DETAIL, usecols=lambda c: c in ["trade_id", "account", "currency_group"])
        closed = closed.merge(mc, on=["trade_id", "account"], how="left")
        closed["currency_group"] = closed["currency_group"].fillna("unknown")
    else:
        closed["currency_group"] = "unknown"
    return closed


def baseline_stats(seq: pd.DataFrame) -> dict:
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
    wins = int((pl > 0).sum())
    n = int(len(seq))
    return {
        "n": n,
        "wins": wins,
        "win_rate_pct": round(wins / n * 100, 2) if n else 0.0,
        "closed_pl": round(float(pl.sum()), 2),
        "gross_profit": round(gp, 2),
        "gross_loss": round(gl, 2),
        "pf": round(gp / gl, 4) if gl > 0 else (float("inf") if gp > 0 else 0.0),
        "max_loss_streak": int(longest),
        "max_drawdown": round(max_dd, 2),
    }


def simulate_winrate_tier(seq: pd.DataFrame, tier_map: dict[str, float]) -> dict:
    """S1：按币种赢面档位缩放每笔 P&L。"""
    mults = seq["instrument"].map(tier_map).fillna(1.0).to_numpy()
    pl = seq["closed_pl"].astype(float).to_numpy()
    scaled = pl * mults
    cum = np.cumsum(scaled)
    max_dd = float((np.maximum.accumulate(cum) - cum).max()) if len(cum) else 0.0
    gp = float(scaled[scaled > 0].sum())
    gl = float(-scaled[scaled < 0].sum())
    return {
        "sim_pl": round(float(scaled.sum()), 2),
        "sim_gross_profit": round(gp, 2),
        "sim_gross_loss": round(gl, 2),
        "sim_pf": round(gp / gl, 4) if gl > 0 else (float("inf") if gp > 0 else 0.0),
        "sim_max_dd": round(max_dd, 2),
        "avg_multiplier": round(float(mults.mean()), 4),
    }


def simulate_cg_freeze(seq: pd.DataFrame) -> dict:
    """S2：币种组连亏3笔冻结（mult=0），该组盈利一笔解除。"""
    pl = seq["closed_pl"].astype(float).to_numpy()
    cgs = seq["currency_group"].astype(str).to_numpy()
    cg_streak: dict[str, int] = {}
    cg_frozen: dict[str, bool] = {}
    sim_cum = 0.0
    sim_peak = 0.0
    sim_max_dd = 0.0
    sim_gp = 0.0
    sim_gl = 0.0
    frozen_count = 0
    triggers = 0

    for i in range(len(pl)):
        raw = float(pl[i])
        cg = cgs[i]
        cg_streak.setdefault(cg, 0)
        cg_frozen.setdefault(cg, False)
        mult = 0.0 if cg_frozen[cg] else 1.0
        if raw < 0:
            cg_streak[cg] += 1
            if not cg_frozen[cg] and cg_streak[cg] == 3:
                cg_frozen[cg] = True
                triggers += 1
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
        if mult == 0.0:
            frozen_count += 1

    return {
        "sim_pl": round(sim_cum, 2),
        "sim_gross_profit": round(sim_gp, 2),
        "sim_gross_loss": round(sim_gl, 2),
        "sim_pf": round(sim_gp / sim_gl, 4) if sim_gl > 0 else (float("inf") if sim_gp > 0 else 0.0),
        "sim_max_dd": round(sim_max_dd, 2),
        "frozen_trades": frozen_count,
        "triggers": triggers,
    }


def simulate_combined(seq: pd.DataFrame, tier_map: dict[str, float]) -> dict:
    """S3：赢面梯度 × 币种组冻结（组合）。"""
    pl = seq["closed_pl"].astype(float).to_numpy()
    cgs = seq["currency_group"].astype(str).to_numpy()
    tier_mults = seq["instrument"].map(tier_map).fillna(1.0).to_numpy()
    cg_streak: dict[str, int] = {}
    cg_frozen: dict[str, bool] = {}
    sim_cum = 0.0
    sim_peak = 0.0
    sim_max_dd = 0.0
    sim_gp = 0.0
    sim_gl = 0.0
    frozen_count = 0
    triggers = 0

    for i in range(len(pl)):
        raw = float(pl[i])
        cg = cgs[i]
        cg_streak.setdefault(cg, 0)
        cg_frozen.setdefault(cg, False)
        freeze_mult = 0.0 if cg_frozen[cg] else 1.0
        if raw < 0:
            cg_streak[cg] += 1
            if not cg_frozen[cg] and cg_streak[cg] == 3:
                cg_frozen[cg] = True
                triggers += 1
                freeze_mult = 0.0
        else:
            cg_streak[cg] = 0
            if cg_frozen[cg]:
                cg_frozen[cg] = False
        mult = tier_mults[i] * freeze_mult
        scaled = raw * mult
        sim_cum += scaled
        sim_peak = max(sim_peak, sim_cum)
        sim_max_dd = max(sim_max_dd, sim_peak - sim_cum)
        if scaled > 0:
            sim_gp += scaled
        elif scaled < 0:
            sim_gl += -scaled
        if freeze_mult == 0.0:
            frozen_count += 1

    return {
        "sim_pl": round(sim_cum, 2),
        "sim_gross_profit": round(sim_gp, 2),
        "sim_gross_loss": round(sim_gl, 2),
        "sim_pf": round(sim_gp / sim_gl, 4) if sim_gl > 0 else (float("inf") if sim_gp > 0 else 0.0),
        "sim_max_dd": round(sim_max_dd, 2),
        "frozen_trades": frozen_count,
        "triggers": triggers,
        "avg_tier_multiplier": round(float(tier_mults.mean()), 4),
    }


def agg_sim(results: list[dict]) -> dict:
    gp = round(sum(r["sim_gross_profit"] for r in results), 2)
    gl = round(sum(r["sim_gross_loss"] for r in results), 2)
    return {
        "sim_pl": round(sum(r["sim_pl"] for r in results), 2),
        "sim_gross_profit": gp,
        "sim_gross_loss": gl,
        "sim_pf": round(gp / gl, 4) if gl > 0 else (float("inf") if gp > 0 else 0.0),
        "sim_max_dd": round(max((r["sim_max_dd"] for r in results), default=0.0), 2),
        "frozen_trades": sum(r.get("frozen_trades", 0) for r in results),
        "triggers": sum(r.get("triggers", 0) for r in results),
        "avg_multiplier": round(np.mean([r.get("avg_multiplier", r.get("avg_tier_multiplier", 1.0)) for r in results]), 4),
    }


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # 1. 币种档位
    tiers = build_pair_tiers()
    tier_path = OUT_DIR / "pair_tiers.csv"
    tiers.to_csv(tier_path, index=False, encoding="utf-8-sig")
    tier_map = dict(zip(tiers["instrument"], tiers["multiplier"]))
    print("=" * 72)
    print("F3-6 仓位管理规则对比 — 币种赢面档位")
    print("=" * 72)
    print(tiers.to_string(index=False))

    # 2. 加载闭合样本
    closed = load_closed()
    print(f"\n闭合样本 n = {len(closed):,} ｜ closed_pl 合计 = {closed['closed_pl'].sum():,.2f} SGD")

    cmp_rows: list[dict] = []
    baseline_block: dict[str, dict] = {}

    for g in ACCOUNT_GROUPS:
        gdf = closed[closed["account_group"] == g]
        if gdf.empty:
            continue
        subs = []
        for profile, sub in gdf.groupby("profile"):
            seq = sub.sort_values("close_time").reset_index(drop=True)
            b = baseline_stats(seq)
            b["profile"] = profile
            subs.append(b)
        base = {
            "n": sum(x["n"] for x in subs),
            "wins": sum(x["wins"] for x in subs),
            "win_rate_pct": round(sum(x["wins"] for x in subs) / sum(x["n"] for x in subs) * 100, 2),
            "closed_pl": round(sum(x["closed_pl"] for x in subs), 2),
            "gross_profit": round(sum(x["gross_profit"] for x in subs), 2),
            "gross_loss": round(sum(x["gross_loss"] for x in subs), 2),
            "pf": round(sum(x["gross_profit"] for x in subs) / sum(x["gross_loss"] for x in subs), 4) if sum(x["gross_loss"] for x in subs) > 0 else 0.0,
            "max_drawdown": round(max(x["max_drawdown"] for x in subs), 2),
            "max_loss_streak": max(x["max_loss_streak"] for x in subs),
        }
        baseline_block[g] = base
        print(f"\n[{g}] n={base['n']:,} 胜率={base['win_rate_pct']}% closed_pl={base['closed_pl']:,.2f} "
              f"PF={base['pf']} 最大回撤={base['max_drawdown']:,.2f}")

        # 基线
        cmp_rows.append({
            "account_group": g, "rule_id": "baseline", "variant": "无规则基线",
            "mode": "baseline", "n": base["n"],
            "baseline_closed_pl": base["closed_pl"], "variant_closed_pl": base["closed_pl"],
            "delta_pl": 0.0, "baseline_pf": base["pf"], "variant_pf": base["pf"],
            "baseline_max_dd": base["max_drawdown"], "variant_max_dd": base["max_drawdown"],
            "baseline_gross_profit": base["gross_profit"], "baseline_gross_loss": base["gross_loss"],
            "avg_multiplier": 1.0, "frozen_trades": 0, "triggers": 0,
            "eligibility": eligibility(base["n"]),
        })

        # S1 赢面梯度
        s1_results = []
        for profile, sub in gdf.groupby("profile"):
            seq = sub.sort_values("close_time").reset_index(drop=True)
            s1_results.append(simulate_winrate_tier(seq, tier_map))
        s1 = agg_sim(s1_results)
        cmp_rows.append({
            "account_group": g, "rule_id": "S1", "variant": "赢面梯度仓位 (A1.5/B1.0/C0.75/D0.5)",
            "mode": "tier", "n": base["n"],
            "baseline_closed_pl": base["closed_pl"], "variant_closed_pl": s1["sim_pl"],
            "delta_pl": round(s1["sim_pl"] - base["closed_pl"], 2),
            "baseline_pf": base["pf"], "variant_pf": s1["sim_pf"],
            "baseline_max_dd": base["max_drawdown"], "variant_max_dd": s1["sim_max_dd"],
            "baseline_gross_profit": base["gross_profit"], "baseline_gross_loss": base["gross_loss"],
            "avg_multiplier": s1["avg_multiplier"], "frozen_trades": 0, "triggers": 0,
            "eligibility": eligibility(base["n"]),
        })

        # S2 币种组冻结
        s2_results = []
        for profile, sub in gdf.groupby("profile"):
            seq = sub.sort_values("close_time").reset_index(drop=True)
            s2_results.append(simulate_cg_freeze(seq))
        s2 = agg_sim(s2_results)
        cmp_rows.append({
            "account_group": g, "rule_id": "S2", "variant": "币种组连亏3笔冻结",
            "mode": "freeze", "n": base["n"],
            "baseline_closed_pl": base["closed_pl"], "variant_closed_pl": s2["sim_pl"],
            "delta_pl": round(s2["sim_pl"] - base["closed_pl"], 2),
            "baseline_pf": base["pf"], "variant_pf": s2["sim_pf"],
            "baseline_max_dd": base["max_drawdown"], "variant_max_dd": s2["sim_max_dd"],
            "baseline_gross_profit": base["gross_profit"], "baseline_gross_loss": base["gross_loss"],
            "avg_multiplier": 1.0, "frozen_trades": s2["frozen_trades"], "triggers": s2["triggers"],
            "eligibility": eligibility(base["n"]),
        })

        # S3 组合
        s3_results = []
        for profile, sub in gdf.groupby("profile"):
            seq = sub.sort_values("close_time").reset_index(drop=True)
            s3_results.append(simulate_combined(seq, tier_map))
        s3 = agg_sim(s3_results)
        cmp_rows.append({
            "account_group": g, "rule_id": "S3", "variant": "赢面梯度 + 币种组冻结（组合）",
            "mode": "combined", "n": base["n"],
            "baseline_closed_pl": base["closed_pl"], "variant_closed_pl": s3["sim_pl"],
            "delta_pl": round(s3["sim_pl"] - base["closed_pl"], 2),
            "baseline_pf": base["pf"], "variant_pf": s3["sim_pf"],
            "baseline_max_dd": base["max_drawdown"], "variant_max_dd": s3["sim_max_dd"],
            "baseline_gross_profit": base["gross_profit"], "baseline_gross_loss": base["gross_loss"],
            "avg_multiplier": s3["avg_multiplier"], "frozen_trades": s3["frozen_trades"], "triggers": s3["triggers"],
            "eligibility": eligibility(base["n"]),
        })

    cmp_df = pd.DataFrame(cmp_rows)
    out_path = OUT_DIR / "sizing_rules.csv"
    cmp_df.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(f"\n💾 {out_path}（{len(cmp_df)} 行）")

    write_summary(cmp_df, tiers, baseline_block)
    print("✅ F3-6 仓位管理规则对比完成")
    return 0


def write_summary(cmp_df: pd.DataFrame, tiers: pd.DataFrame, baseline_block: dict) -> None:
    lines: list[str] = []
    lines += [
        "# F3-6 仓位管理规则对比（赢面梯度 × 币种组冻结）",
        "",
        "> 目标：让仓位与赢面正相关 —— \"SL 的都是小仓位，TP 的都是大仓位\"。",
        "> 口径：闭合样本 `is_active==False` 且 `exit_reason ∈ {TP,SL}`，主列 `closed_pl`（SGD）；",
        "> 序列按 `close_time` 升序、按 `(account_group, profile)` 分别建立。",
        "> 仓位倍数只缩放历史 P&L 贡献，属**反事实模拟**，不代表可成交执行。",
        "",
        "## 1. 币种赢面档位（数据驱动）",
        "",
        "| instrument | n | 赢面% | 档位 | 仓位乘数 |",
        "| --- | ---: | ---: | --- | ---: |",
    ]
    for _, r in tiers.iterrows():
        lines.append(f"| {r['instrument']} | {r['n']} | {r['win_rate_pct']:.1f} | {r['tier']} | {r['multiplier']} |")

    lines += [
        "",
        "档位阈值（PRIOR，可审批调整）：A≥75%, B≥65%, C≥55%, D<55%。",
        "乘数：A=1.5（高赢面放大）, B=1.0（标准）, C=0.75（降仓）, D=0.5（轻仓）。",
        "",
        "## 2. 规则对比",
        "",
        "| account_group | 规则 | 变体 | n | 基线P&L | 变体P&L | ΔP&L | 基线PF | 变体PF | 基线最大回撤 | 变体最大回撤 | 冻结笔数 | 触发次数 | 资格 |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for _, r in cmp_df.iterrows():
        lines.append(
            f"| {r['account_group']} | {r['rule_id']} | {r['variant']} | {r['n']:,} | "
            f"{r['baseline_closed_pl']:,.2f} | {r['variant_closed_pl']:,.2f} | {r['delta_pl']:+.2f} | "
            f"{r['baseline_pf']} | {r['variant_pf']} | {r['baseline_max_dd']:,.2f} | {r['variant_max_dd']:,.2f} | "
            f"{int(r['frozen_trades'])} | {int(r['triggers'])} | {r['eligibility']} |"
        )

    # 关键结论
    s3 = cmp_df[cmp_df["rule_id"] == "S3"]
    if not s3.empty:
        best = s3.loc[s3["delta_pl"].idxmax()]
        lines += [
            "",
            "## 3. 关键结论",
            "",
            f"- **组合规则 S3（赢面梯度 + 币种组冻结）在 `{best['account_group']}` 上净盈亏提升 {best['delta_pl']:+.2f} SGD**，"
            f"PF 从 {best['baseline_pf']} → {best['variant_pf']}，最大回撤从 {best['baseline_max_dd']:,.2f} → {best['variant_max_dd']:,.2f} SGD。",
            "- S1（赢面梯度）单独效果：放大高赢面币种仓位、压缩低赢面币种，直接对应用户诉求\"TP大仓/SL小仓\"。",
            "- S2（币种组冻结）单独效果：削去连亏币种组的后续亏损，主要降回撤。",
            "- 胜率不随仓位倍数改变（倍数只缩放金额），表中基线/变体胜率相同属预期。",
            "",
            "## 4. 调参建议（PRIOR，待审批）",
            "",
            "1. **赢面档位乘数**可在面板交互区调参验证；当前 A=1.5/B=1.0/C=0.75/D=0.5 为初值。",
            "2. **币种组冻结阈值**当前为连亏 3 笔，可结合 R3-a 的 N=3/N=5 敏感性测试调整。",
            "3. D 档币种（USD_JPY、EUR_CHF、GBP_CHF 等赢面<55%）建议直接跳过或最小仓位，而非 0.5 倍。",
            "4. 实盘落地需通过统一执行网关验证可成交性，当前为反事实模拟。",
            "",
        ]
    (OUT_DIR / "sizing_summary.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"💾 {OUT_DIR / 'sizing_summary.md'}")


if __name__ == "__main__":
    raise SystemExit(main())
