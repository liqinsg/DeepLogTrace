#!/usr/bin/env python3
"""
DeepLogTrace — 赢面 (TP-hit) + 仓位管理 分析引擎
====================================================

只读分析器：消费 ai_training_cnn 的交易台账 + shadow 日志 + fx_monte_carlo 的 MC 快照，
产出结构化 CSV / JSON，供 dashboard 与本项目文档消费。本脚本不修改任何源数据。

分析主线（对应用户需求）：
  1. 赢面 = 达到 TP 的几率 (TP / (TP+SL))，分层切面：币种 / 方向 / 时段 / 持仓 /
     MC P(up) 置信分层 / Regime / 分位数区间 / 波动率。
  2. 仓位管理：SL 是否小仓、TP 是否大仓；仓位与赢面是否同向；
     并按「赢面加权」做反事实盈亏模拟。

用法:
    python scripts/analyze_win_sizing.py
"""

from __future__ import annotations

import os
import json
import glob
import sys
from pathlib import Path
from datetime import datetime, timezone

import numpy as np
import pandas as pd

# ── 路径配置（可移植：环境变量 > 邻近目录 > 常见位置） ────────────────────────
BASE_DIR = Path(__file__).resolve().parent.parent
OUT_DIR = BASE_DIR / "data" / "processed" / "win_sizing"
OUT_DIR.mkdir(parents=True, exist_ok=True)

PROFILES = ["profile1", "profile2", "profile3", "profile4"]


def _resolve_dir(env_var: str, candidates, validator=None) -> Path | None:
    """解析数据源目录：优先环境变量，其次按候选列表逐个校验。"""
    ordered = []
    if os.environ.get(env_var):
        ordered.append(Path(os.environ[env_var]).expanduser())
    ordered += [Path(c).expanduser() for c in candidates]
    for p in ordered:
        if p.is_dir() and (validator is None or validator(p)):
            return p
    for p in ordered:  # 兜底：存在但不完整也返回，便于报错定位
        if p.is_dir():
            return p
    return None


def _has_trades(p: Path) -> bool:
    return any((p / f"daily_results_{x}").is_dir() for x in PROFILES)


def _has_mc(p: Path) -> bool:
    return any(p.glob("mc_D_*.json"))


# ai_training_cnn 数据目录：环境变量 AI_TRAINING_CNN_DIR 可覆盖
AI_DIR = _resolve_dir("AI_TRAINING_CNN_DIR", [
    BASE_DIR.parent / "ai_training_cnn",       # 与本项目并列
    BASE_DIR / "ai_training_cnn",
    Path.home() / "projects" / "ai_training_cnn",
    "/home/ubuntu/projects/ai_training_cnn",
], validator=_has_trades)

# MC 快照归档：环境变量 MC_ARCHIVE_DIR 可覆盖
MC_ARCHIVE = _resolve_dir("MC_ARCHIVE_DIR", [
    BASE_DIR.parent / "fx_monte_carlo" / "mc_results",
    Path.home() / "projects" / "fx_monte_carlo" / "mc_results",
    BASE_DIR.parent / "mc_results",
    "/home/ubuntu/projects/fx_monte_carlo/mc_results",
], validator=_has_mc)


# ══════════════════════════════════════════════════════════════════════════
# 1. 载入交易台账
# ══════════════════════════════════════════════════════════════════════════
def load_trades() -> pd.DataFrame:
    """合并 daily_results_profile*/ 的交易 CSV，按 (account, trade_id) 去重。"""
    if AI_DIR is None:
        raise SystemExit(
            "❌ 未找到 ai_training_cnn 数据目录。\n"
            "   请设置环境变量后重试，例如：\n"
            "   export AI_TRAINING_CNN_DIR=~/projects/ai_training_cnn")
    print(f"📂 交易数据源: {AI_DIR}")
    frames = []
    for p in PROFILES:
        d = AI_DIR / f"daily_results_{p}"
        for f in sorted(d.glob("*_trade_log.csv")):
            try:
                df = pd.read_csv(f)
            except Exception as e:  # noqa: BLE001
                print(f"  ⚠️ 跳过 {f.name}: {e}")
                continue
            if df.empty:
                continue
            df["_src"] = f.name
            frames.append(df)
    if not frames:
        raise SystemExit("❌ 未找到任何交易 CSV")
    raw = pd.concat(frames, ignore_index=True, sort=False)

    # 去重：以 (account, trade_id) 为唯一键（见交接班文档修复口径）
    raw = raw.sort_values("_src")
    trades = raw.drop_duplicates(subset=["account", "trade_id"], keep="first").copy()

    trades["open_time"] = pd.to_datetime(trades["open_time"], utc=True, errors="coerce", format="ISO8601")
    trades["close_time"] = pd.to_datetime(trades["close_time"], utc=True, errors="coerce", format="ISO8601")
    for c in ["units", "entry_price", "exit_price", "sl_price", "tp_price", "pips", "realized_pl"]:
        trades[c] = pd.to_numeric(trades[c], errors="coerce")

    trades["direction"] = trades["direction"].str.lower().str.strip()
    trades["exit_reason"] = trades["exit_reason"].str.upper().str.strip()
    trades["pair"] = trades["instrument"].str.replace("_", "", regex=False).str.upper()

    trades["hold_hours"] = (trades["close_time"] - trades["open_time"]).dt.total_seconds() / 3600.0
    trades["hour_utc"] = trades["open_time"].dt.hour
    trades["dow"] = trades["open_time"].dt.day_name()
    trades["date"] = trades["open_time"].dt.date

    # 出场细分
    trades["is_tp"] = trades["exit_reason"].eq("TP")
    trades["is_sl"] = trades["exit_reason"].eq("SL")
    trades["is_active"] = trades["exit_reason"].eq("ACTIVE")
    # 赢面分母：仅已了结的 TP/SL
    trades["resolved"] = trades["is_tp"] | trades["is_sl"]

    trades["session"] = trades["hour_utc"].map(_session)

    # 几何：TP / SL 距离（pips，绝对值）与 R:R
    trades["tp_dist"] = (trades["tp_price"] - trades["entry_price"]).abs()
    trades["sl_dist"] = (trades["sl_price"] - trades["entry_price"]).abs()
    trades["rr_planned"] = trades["tp_dist"] / trades["sl_dist"].replace(0, np.nan)

    # 账户类型：demo(101-*) / live(其它)
    trades["acct_type"] = np.where(
        trades["account"].astype(str).str.startswith("101"), "DEMO", "LIVE")
    return trades


def _session(h: int) -> str:
    if 0 <= h < 7:
        return "Sydney/Asia"
    if 7 <= h < 13:
        return "Asia"
    if 13 <= h < 17:
        return "Europe"
    if 17 <= h < 22:
        return "NY"
    return "NY-Late"


# ══════════════════════════════════════════════════════════════════════════
# 2. 载入 MC 快照 (Daily)
# ══════════════════════════════════════════════════════════════════════════
def load_mc() -> pd.DataFrame:
    """解析 MC 归档中所有 Daily 资产包，构建 (pair, gen_utc) 快照表。"""
    if MC_ARCHIVE is None:
        print("⚠️ 未找到 MC 归档目录，跳过 MC 对齐（设置 MC_ARCHIVE_DIR 可覆盖）。")
        return pd.DataFrame(columns=["pair", "gen_utc"])
    print(f"📂 MC 数据源: {MC_ARCHIVE}")
    rows = []
    files = sorted(glob.glob(str(MC_ARCHIVE / "mc_D_*.json")))
    for f in files:
        try:
            d = json.loads(Path(f).read_text())
        except Exception:  # noqa: BLE001
            continue
        meta = d.get("metadata", {})
        if str(meta.get("timeframe", "D")).upper() != "D":
            continue
        gen = meta.get("generated_utc")
        results = d.get("results", {})
        if not isinstance(results, dict):
            continue
        for key, rec in results.items():
            if not isinstance(rec, dict):
                continue
            rng = rec.get("range_90") or [np.nan, np.nan]
            p_up = rec.get("p_up", rec.get("p_up_pct"))
            p_dn = rec.get("p_down", rec.get("p_down_pct"))
            rows.append({
                "pair": str(rec.get("pair", key)).replace("=X", "").replace("_", "").upper(),
                "gen_utc": gen,
                "mc_p_up": _num(p_up),
                "mc_p_down": _num(p_dn),
                "mc_regime": rec.get("regime"),
                "mc_percentile": _num(rec.get("percentile_rank")),
                "mc_touch_upper": _num(rec.get("touch_upper_pct")),
                "mc_touch_lower": _num(rec.get("touch_lower_pct")),
                "mc_ann_vol": _num(rec.get("ann_vol_pct")),
                "mc_ann_drift": _num(rec.get("ann_drift_pct")),
                "mc_var95": _num(rec.get("var_95")),
                "mc_cvar95": _num(rec.get("cvar_95")),
                "mc_range_lo": _num(rng[0]) if isinstance(rng, (list, tuple)) else np.nan,
                "mc_range_hi": _num(rng[1]) if isinstance(rng, (list, tuple)) else np.nan,
                "mc_price": _num(rec.get("current_price")),
            })
    if not rows:
        return pd.DataFrame(columns=["pair", "gen_utc"])
    mc = pd.DataFrame(rows)
    mc = mc.dropna(subset=["gen_utc"])
    mc["gen_utc"] = pd.to_datetime(mc["gen_utc"], utc=True, errors="coerce", format="ISO8601")
    mc = mc.dropna(subset=["gen_utc"])
    # 同 (pair, gen_utc) 去重（all_pairs 与单币种文件可能重复）
    mc = mc.drop_duplicates(subset=["pair", "gen_utc"], keep="first")
    mc = mc.sort_values(["pair", "gen_utc"]).reset_index(drop=True)
    return mc


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return np.nan


# ══════════════════════════════════════════════════════════════════════════
# 3. 交易 × MC 对齐 (as-of 最近历史快照)
# ══════════════════════════════════════════════════════════════════════════
def enrich(trades: pd.DataFrame, mc: pd.DataFrame) -> pd.DataFrame:
    if mc.empty:
        for c in ["mc_p_up", "mc_p_down", "mc_regime", "mc_percentile", "mc_touch_upper",
                  "mc_touch_lower", "mc_ann_vol", "mc_ann_drift", "mc_var95", "mc_cvar95",
                  "mc_range_lo", "mc_range_hi", "mc_price"]:
            trades[c] = np.nan
        trades["mc_age_h"] = np.nan
        return trades

    mc_by_pair = {k: v.sort_values("gen_utc") for k, v in mc.groupby("pair")}
    cols = ["mc_p_up", "mc_p_down", "mc_regime", "mc_percentile", "mc_touch_upper",
            "mc_touch_lower", "mc_ann_vol", "mc_ann_drift", "mc_var95", "mc_cvar95",
            "mc_range_lo", "mc_range_hi", "mc_price"]
    out = {c: [] for c in cols}
    out["mc_age_h"] = []

    for _, t in trades.iterrows():
        rec = None
        sub = mc_by_pair.get(t["pair"])
        if sub is not None and pd.notna(t["open_time"]):
            prior = sub[sub["gen_utc"] <= t["open_time"]]
            if not prior.empty:
                rec = prior.iloc[-1]
        if rec is None:
            for c in cols:
                out[c].append(np.nan)
            out["mc_age_h"].append(np.nan)
        else:
            for c in cols:
                out[c].append(rec[c])
            out["mc_age_h"].append((t["open_time"] - rec["gen_utc"]).total_seconds() / 3600.0)

    for c, vals in out.items():
        trades[c] = vals

    # 方向对齐概率 & 边际
    trades["mc_aligned_prob"] = np.where(
        trades["direction"] == "long", trades["mc_p_up"], trades["mc_p_down"])
    trades["mc_aligned_prob"] = pd.to_numeric(trades["mc_aligned_prob"], errors="coerce")
    trades["mc_edge"] = trades["mc_aligned_prob"] - 50.0
    # 对齐方向的触摸概率（作为 TP 命中先验）
    trades["mc_touch_aligned"] = np.where(
        trades["direction"] == "long", trades["mc_touch_upper"], trades["mc_touch_lower"])
    trades["mc_touch_opposite"] = np.where(
        trades["direction"] == "long", trades["mc_touch_lower"], trades["mc_touch_upper"])
    return trades


# ══════════════════════════════════════════════════════════════════════════
# 4. 指标切面
# ══════════════════════════════════════════════════════════════════════════
def winrate_table(df: pd.DataFrame, by: str, min_n: int = 1) -> pd.DataFrame:
    g = df[df["resolved"]].groupby(by, dropna=False, observed=True)
    out = g.agg(
        n=("trade_id", "count"),
        tp=("is_tp", "sum"),
        sl=("is_sl", "sum"),
        total_pl=("realized_pl", "sum"),
        avg_pl=("realized_pl", "mean"),
        avg_units=("units", "mean"),
    ).reset_index()
    out["win_rate_pct"] = (out["tp"] / out["n"] * 100).round(1)
    out = out[out["n"] >= min_n].sort_values("win_rate_pct", ascending=False)
    return out


def expectancy(df: pd.DataFrame) -> dict:
    """赢面 + 期望值口径（仅已了结单）。"""
    r = df[df["resolved"]]
    if r.empty:
        return {}
    wins = r[r["realized_pl"] > 0]["realized_pl"]
    losses = r[r["realized_pl"] < 0]["realized_pl"]
    avg_win = float(wins.mean()) if len(wins) else 0.0
    avg_loss = float(abs(losses.mean())) if len(losses) else 0.0
    p = float(r["is_tp"].mean())
    return {
        "n": int(len(r)),
        "win_rate_pct": round(p * 100, 1),
        "avg_win": round(avg_win, 2),
        "avg_loss": round(avg_loss, 2),
        "win_loss_ratio": round(avg_win / avg_loss, 2) if avg_loss else np.nan,
        "profit_factor": round(float(wins.sum() / abs(losses.sum())), 2) if len(losses) and losses.sum() != 0 else np.nan,
        "expectancy_per_trade": round(float(r["realized_pl"].mean()), 3),
        "total_pl": round(float(r["realized_pl"].sum()), 2),
    }


def geometry(df: pd.DataFrame) -> pd.DataFrame:
    """TP/SL 距离几何 vs 结果。"""
    rows = []
    for reason in ["TP", "SL"]:
        sub = df[df["exit_reason"] == reason]
        if sub.empty:
            continue
        rows.append({
            "exit_reason": reason,
            "n": len(sub),
            "tp_dist_mean": round(sub["tp_dist"].mean(), 4),
            "sl_dist_mean": round(sub["sl_dist"].mean(), 4),
            "rr_planned_mean": round(sub["rr_planned"].mean(), 2),
            "pips_mean": round(sub["pips"].mean(), 1),
        })
    return pd.DataFrame(rows)


def sizing_by_outcome(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for reason in ["TP", "SL", "ACTIVE"]:
        sub = df[df["exit_reason"] == reason]
        if sub.empty:
            continue
        rows.append({
            "exit_reason": reason,
            "n": len(sub),
            "units_mean": round(sub["units"].mean(), 1),
            "units_median": round(sub["units"].median(), 1),
            "units_p90": round(sub["units"].quantile(0.9), 1),
            "units_min": round(sub["units"].min(), 1),
            "units_max": round(sub["units"].max(), 1),
            "units_sum": round(sub["units"].sum(), 1),
            "pl_sum": round(sub["realized_pl"].sum(), 2),
        })
    out = pd.DataFrame(rows)
    return out


def sizing_gap(df: pd.DataFrame) -> dict:
    """仓位-结果一致性：理想 E[units|TP] > E[units|SL]。"""
    tp = df[df["is_tp"]]["units"]
    sl = df[df["is_sl"]]["units"]
    res = {
        "units_tp_mean": float(tp.mean()) if len(tp) else np.nan,
        "units_sl_mean": float(sl.mean()) if len(sl) else np.nan,
    }
    res["gap_tp_minus_sl"] = res["units_tp_mean"] - res["units_sl_mean"]
    res["ratio_tp_over_sl"] = (res["units_tp_mean"] / res["units_sl_mean"]
                               if res["units_sl_mean"] else np.nan)
    # 仓位与赢面相关性（已了结单）
    r = df[df["resolved"]].dropna(subset=["units", "mc_aligned_prob"])
    res["corr_units_winrate"] = (
        float(np.corrcoef(r["units"], r["is_tp"].astype(float))[0, 1]) if len(r) > 3 else np.nan)
    res["corr_units_aligned_prob"] = (
        float(np.corrcoef(r["units"], r["mc_aligned_prob"])[0, 1]) if len(r) > 3 else np.nan)
    return res


def counterfactual_sizing(df: pd.DataFrame, base_units_col: str = "units") -> pd.DataFrame:
    """
    反事实：按「赢面对齐概率」给仓位加权（概率越高仓位越大），
    重算缩放后的 P&L，衡量仓位管理是否能改善净值。
    """
    d = df[df["resolved"]].copy()
    d = d.dropna(subset=["mc_aligned_prob"])
    if d.empty:
        return pd.DataFrame()
    # 目标权重：以对齐概率超过中性的部分为强度（>=50 才给基础仓）
    strength = (d["mc_aligned_prob"] - 50.0).clip(lower=0.0)
    if strength.sum() == 0:
        return pd.DataFrame()
    # 归一：保持总名义仓位规模与现状可比
    w = strength / strength.mean()
    d["cf_units"] = d[base_units_col] * w
    d["cf_pl"] = d["realized_pl"] * w
    return d


def filter_backtest(df: pd.DataFrame) -> pd.DataFrame:
    """
    纪律回测：把「高赢面子集」逐条排除亏损段，观察赢面与净值变化。
    规则为经验先验（PRIOR），供 Owner 进一步审批，不自动上线。
    """
    bad_pairs = ["USD_JPY", "EUR_CHF", "GBP_CHF", "EUR_AUD", "GBP_AUD"]
    bad_dows = ["Tuesday", "Sunday"]
    scenarios = {
        "S0 全部": df["resolved"],
        "S1 剔除弱赢面币种": df["resolved"] & (~df["instrument"].isin(bad_pairs)),
        "S2 剔除周二/周日": df["resolved"] & (~df["dow"].isin(bad_dows)),
        "S3 剔除高波动Q4": df["resolved"] & (~df["mc_vol_bucket"].astype(str).eq("Q4高波动")),
        "S4 S1+S2+S3": df["resolved"] & (~df["instrument"].isin(bad_pairs))
                                   & (~df["dow"].isin(bad_dows))
                                   & (~df["mc_vol_bucket"].astype(str).eq("Q4高波动")),
    }
    rows = []
    for name, mask in scenarios.items():
        sub = df[mask.fillna(False)]
        e = expectancy(sub)
        rows.append({"scenario": name, **e})
    return pd.DataFrame(rows)


# ══════════════════════════════════════════════════════════════════════════
# 5. 主流程
# ══════════════════════════════════════════════════════════════════════════
def main() -> int:
    print("🚀 赢面 + 仓位管理 分析引擎")
    print("=" * 72)
    trades = load_trades()
    print(f"✅ 交易台账: {len(trades)} 笔（去重后） | "
          f"{trades['date'].min()} → {trades['date'].max()}")
    print(f"   出场: TP={int(trades['is_tp'].sum())} / SL={int(trades['is_sl'].sum())} / "
          f"ACTIVE={int(trades['is_active'].sum())}")

    print("📥 载入 MC Daily 快照 ...")
    mc = load_mc()
    print(f"✅ MC 快照: {len(mc)} 行 | {mc['pair'].nunique() if not mc.empty else 0} 品种")
    trades = enrich(trades, mc)
    matched = trades["mc_aligned_prob"].notna().sum()
    print(f"✅ 交易×MC 对齐命中: {matched}/{len(trades)} "
          f"({matched/len(trades)*100:.1f}%)")

    # ── 总体 ────────────────────────────────────────────────────────────
    res = trades[trades["resolved"]]
    overall = {
        "n_total": int(len(trades)),
        "n_tp": int(trades["is_tp"].sum()),
        "n_sl": int(trades["is_sl"].sum()),
        "n_active": int(trades["is_active"].sum()),
        "win_rate_pct": round(res["is_tp"].mean() * 100, 1) if len(res) else np.nan,
        "pl_total": round(float(trades["realized_pl"].sum()), 2),
        "pl_demo": round(float(trades[trades["account"].str.startswith("101", na=False)]["realized_pl"].sum()), 2),
        "date_min": str(trades["date"].min()),
        "date_max": str(trades["date"].max()),
    }
    print(f"\n📊 总体赢面 (TP/(TP+SL)) = {overall['win_rate_pct']}%  |  净盈亏 {overall['pl_total']}")

    # ── 切面 ────────────────────────────────────────────────────────────
    cuts = {
        "by_profile": winrate_table(trades, "profile"),
        "by_pair": winrate_table(trades, "instrument", min_n=3),
        "by_direction": winrate_table(trades, "direction"),
        "by_session": winrate_table(trades, "session"),
        "by_dow": winrate_table(trades, "dow"),
        "by_units_bucket": winrate_table(trades.assign(
            units_bucket=pd.cut(trades["units"], [0, 2500, 5000, 10000, 20000, 1e9],
                                labels=["≤2.5k", "2.5-5k", "5-10k", "10-20k", ">20k"])), "units_bucket"),
    }
    if matched:
        trades["mc_prob_bucket"] = pd.cut(
            trades["mc_aligned_prob"], [0, 50, 55, 60, 70, 101],
            labels=["<50", "50-55", "55-60", "60-70", "≥70"])
        cuts["by_mc_prob"] = winrate_table(trades, "mc_prob_bucket")
        cuts["by_mc_regime"] = winrate_table(trades, "mc_regime", min_n=3)
        trades["mc_pct_bucket"] = pd.cut(
            trades["mc_percentile"], [0, 20, 40, 60, 80, 101],
            labels=["0-20", "20-40", "40-60", "60-80", "80-100"])
        cuts["by_mc_percentile"] = winrate_table(trades, "mc_pct_bucket")
        trades["mc_vol_bucket"] = pd.qcut(
            trades["mc_ann_vol"], 4, labels=["Q1低波动", "Q2", "Q3", "Q4高波动"], duplicates="drop")
        cuts["by_mc_vol"] = winrate_table(trades, "mc_vol_bucket")
        trades["mc_touch_bucket"] = pd.cut(
            trades["mc_touch_aligned"], [0, 2, 4, 6, 9, 101],
            labels=["<2%", "2-4%", "4-6%", "6-9%", "≥9%"])
        cuts["by_mc_touch_aligned"] = winrate_table(trades, "mc_touch_bucket")

    cuts["by_acct_type"] = winrate_table(trades, "acct_type")
    cuts["by_hour_utc"] = winrate_table(trades, "hour_utc")

    # ── 几何 & 期望 ─────────────────────────────────────────────────────
    geom = geometry(trades)
    exp_overall = expectancy(trades)
    exp_demo = expectancy(trades[trades["acct_type"] == "DEMO"])
    exp_live = expectancy(trades[trades["acct_type"] == "LIVE"])

    # ── 仓位管理 ────────────────────────────────────────────────────────
    sizing = sizing_by_outcome(trades)
    gap = sizing_gap(trades)
    cf = counterfactual_sizing(trades)
    # 仓位与 SL 宽度的关系（验证"风险距离定价"而非"赢面定价"）
    r2 = trades[trades["resolved"]].dropna(subset=["units", "sl_dist"])
    gap["corr_units_sl_dist"] = (
        float(np.corrcoef(r2["units"], r2["sl_dist"])[0, 1]) if len(r2) > 3 else np.nan)

    fbt = filter_backtest(trades)

    print("\n📊 仓位 × 结果")
    print(sizing.to_string(index=False))
    print("\n📊 几何：TP/SL 距离")
    print(geom.to_string(index=False))
    print(f"\n   赢面仓位一致性: E[units|TP]={gap['units_tp_mean']:.0f}  "
          f"E[units|SL]={gap['units_sl_mean']:.0f}  "
          f"差={gap['gap_tp_minus_sl']:.0f}  比={gap['ratio_tp_over_sl']:.2f}")
    print(f"   corr(units, 赢面)={gap['corr_units_winrate']:.3f}  "
          f"corr(units, 对齐概率)={gap['corr_units_aligned_prob']:.3f}  "
          f"corr(units, SL距离)={gap['corr_units_sl_dist']:.3f}")
    print("\n📊 期望值")
    print(f"   全量: {exp_overall}")
    print(f"   DEMO: {exp_demo}")
    print(f"   LIVE: {exp_live}")

    for name, tbl in cuts.items():
        print(f"\n📊 赢面切面 — {name}")
        print(tbl.to_string(index=False))

    if not cf.empty:
        print("\n📊 反事实：按赢面加权仓位")
        print(f"   现状净盈亏: {cf['realized_pl'].sum():.2f}")
        print(f"   加权后净盈亏: {cf['cf_pl'].sum():.2f}")

    print("\n📊 纪律回测（高赢面子集筛选）")
    print(fbt.to_string(index=False))

    # ── 落盘 ────────────────────────────────────────────────────────────
    trades.to_csv(OUT_DIR / "trades_enriched.csv", index=False)
    for name, tbl in cuts.items():
        tbl.to_csv(OUT_DIR / f"{name}.csv", index=False)
    sizing.to_csv(OUT_DIR / "sizing_by_outcome.csv", index=False)
    geom.to_csv(OUT_DIR / "geometry.csv", index=False)
    fbt.to_csv(OUT_DIR / "filter_backtest.csv", index=False)

    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "overall": overall,
        "expectancy": {"all": exp_overall, "demo": exp_demo, "live": exp_live},
        "geometry": geom.to_dict(orient="records"),
        "sizing_gap": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in gap.items()},
        "counterfactual": {
            "base_pl": round(float(cf["realized_pl"].sum()), 2),
            "weighted_pl": round(float(cf["cf_pl"].sum()), 2),
            "n": int(len(cf)),
        } if not cf.empty else None,
        "cuts": {k: v.to_dict(orient="records") for k, v in cuts.items()},
        "filter_backtest": fbt.to_dict(orient="records"),
    }
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\n💾 输出 → {OUT_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
