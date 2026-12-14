#!/usr/bin/env python3
"""
build_rules_direction_filter_hf.py — F3-3 R1-L2 高频版（M30/H1 技术指标过滤）

目标：用 M30/H1 K 线的技术指标（MA 趋势方向、RSI、ATR）作为入场过滤，
验证它们对赢面的区分度，作为 R1-L1（MC 方向过滤）的补充。

输入：
  data/processed/ai_training_cnn/all_trades.parquet  （交易明细）
  data/raw/oanda_kline/{instrument}_{granularity}.parquet  （K 线缓存，自动拉取）

口径：
  · 闭合样本 = is_active == False 且 exit_reason ∈ {TP, SL}
  · 对每笔交易，取 open_time 之前最近一根已收盘 K 线的指标
  · MA 趋势：close > MA20 且 MA20 > MA50 → BULL；close < MA20 且 MA20 < MA50 → BEAR；否则 RANGING
  · RSI(14)：> 70 超买；< 30 超卖；中间中性
  · ATR(14)：分 Q1/Q2/Q3/Q4 四档

输出：
  data/processed/rules/r1_direction_filter_hf.csv   高频规则对比表
  data/processed/rules/r1_hf_summary.md             结论

依赖：oandapyV20（从 ai_training_cnn 拷贝的 config_oanda.py）
用法：
  python scripts/build_rules_direction_filter_hf.py
"""

from __future__ import annotations

import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from config.data_paths import AI_DAILY_RESULTS_DIR  # noqa: E402

# OANDA 配置（从 ai_training_cnn 拷贝的 config_oanda.py）
try:
    import config_oanda  # noqa: F401
    from config_oanda import get_oanda_profile, request_with_retry
    HAS_OANDA = True
except ImportError:
    HAS_OANDA = False

import oandapyV20.endpoints.instruments as instruments  # noqa: E402

OUT_DIR = ROOT / "data" / "processed" / "rules"
KLINE_CACHE = ROOT / "data" / "raw" / "oanda_kline"
KLINE_CACHE.mkdir(parents=True, exist_ok=True)

GRANULARITIES = ["M30", "H1"]
INSTRUMENTS = [
    "AUD_CHF", "AUD_JPY", "AUD_USD", "EUR_AUD", "EUR_CHF", "EUR_JPY", "EUR_USD",
    "GBP_AUD", "GBP_CHF", "GBP_JPY", "GBP_USD", "USD_CHF", "USD_JPY",
]

ACCOUNT_GROUPS = ["live_101", "live_small_001"]


def fetch_kline(instrument: str, granularity: str, from_dt: datetime, to_dt: datetime) -> pd.DataFrame:
    """从 OANDA 拉取 K 线并缓存到本地。已缓存则直接读取。"""
    cache_file = KLINE_CACHE / f"{instrument}_{granularity}.parquet"
    if cache_file.exists():
        return pd.read_parquet(cache_file)

    if not HAS_OANDA:
        print(f"⚠️  无 OANDA 配置，跳过 {instrument} {granularity}")
        return pd.DataFrame()

    profile = get_oanda_profile()
    client = profile["api"]
    account_id = profile["account_ids"][0]

    all_candles = []
    # M30 50天 ≈ 2400 根，H1 ≈ 1200 根，均在 OANDA 单次 5000 根限制内，一次拉取
    params = {
        "granularity": granularity,
        "from": from_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "to": to_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    try:
        r = instruments.InstrumentsCandles(instrument=instrument, params=params)
        resp = request_with_retry(client, r, label=f"Candles/{instrument}/{granularity}", attempts=2)
        all_candles = resp.get("candles", [])
    except Exception as e:
        print(f"  ❌ {instrument} {granularity} 拉取失败: {str(e)[:120]}")
        return pd.DataFrame()

    if not all_candles:
        return pd.DataFrame()

    df = pd.DataFrame([{
        "time": c["time"],
        "open": float(c["mid"]["o"]),
        "high": float(c["mid"]["h"]),
        "low": float(c["mid"]["l"]),
        "close": float(c["mid"]["c"]),
        "volume": c["volume"],
    } for c in all_candles])
    df["time"] = pd.to_datetime(df["time"], utc=True)
    df = df.sort_values("time").reset_index(drop=True)
    df.to_parquet(cache_file, index=False)
    print(f"  💾 {instrument} {granularity}: {len(df)} 根 K 线 → {cache_file.name}")
    return df


def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """计算技术指标：MA20, MA50, RSI(14), ATR(14)。"""
    if df.empty:
        return df
    df = df.copy()
    df["ma20"] = df["close"].rolling(20).mean()
    df["ma50"] = df["close"].rolling(50).mean()
    # RSI(14)
    delta = df["close"].diff()
    gain = delta.where(delta > 0, 0.0).rolling(14).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(14).mean()
    rs = gain / loss.replace(0, np.nan)
    df["rsi"] = 100 - (100 / (1 + rs))
    # ATR(14)
    high_low = df["high"] - df["low"]
    high_close = (df["high"] - df["close"].shift()).abs()
    low_close = (df["low"] - df["close"].shift()).abs()
    tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    df["atr"] = tr.rolling(14).mean()
    return df


def classify_trend(row) -> str:
    if pd.isna(row["ma20"]) or pd.isna(row["ma50"]):
        return "UNKNOWN"
    if row["close"] > row["ma20"] and row["ma20"] > row["ma50"]:
        return "BULL"
    if row["close"] < row["ma20"] and row["ma20"] < row["ma50"]:
        return "BEAR"
    return "RANGING"


def classify_rsi(rsi: float) -> str:
    if pd.isna(rsi):
        return "UNKNOWN"
    if rsi < 30:
        return "OVERSOLD"
    if rsi > 70:
        return "OVERBOUGHT"
    return "NEUTRAL"


def attach_indicators(trades: pd.DataFrame, granularity: str) -> pd.DataFrame:
    """给每笔交易附加入场时（open_time 前最近一根已收盘 K 线）的技术指标。"""
    results = []
    for inst in trades["instrument"].unique():
        kline = fetch_kline(inst, granularity,
                            trades["open_time"].min() - timedelta(days=5),
                            trades["open_time"].max() + timedelta(days=1))
        if kline.empty:
            continue
        kline = compute_indicators(kline)
        sub = trades[trades["instrument"] == inst].copy()
        # 用 merge_asof 找 open_time 之前最近的 K 线
        sub = sub.sort_values("open_time")
        kline = kline.sort_values("time")
        merged = pd.merge_asof(
            sub, kline[["time", "close", "ma20", "ma50", "rsi", "atr"]],
            left_on="open_time", right_on="time", direction="backward",
        )
        results.append(merged)
    if not results:
        return trades.assign(trend=np.nan, rsi_class=np.nan, atr=np.nan)
    df = pd.concat(results, ignore_index=True)
    df["trend"] = df.apply(classify_trend, axis=1)
    df["rsi_class"] = df["rsi"].apply(classify_rsi)
    return df


def baseline_stats(seq: pd.DataFrame) -> dict:
    pl = seq["closed_pl"].astype(float)
    gp = float(pl[pl > 0].sum())
    gl = float(-pl[pl < 0].sum())
    wins = int((pl > 0).sum())
    n = int(len(seq))
    return {
        "n": n, "wins": wins,
        "win_rate_pct": round(wins / n * 100, 2) if n else 0.0,
        "closed_pl": round(float(pl.sum()), 2),
        "gross_profit": round(gp, 2), "gross_loss": round(gl, 2),
        "pf": round(gp / gl, 4) if gl > 0 else (float("inf") if gp > 0 else 0.0),
    }


def eligibility(n: int) -> str:
    if n >= 1000:
        return "可结论"
    if n >= 300:
        return "有限参考"
    return "不结论"


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # 1. 加载闭合样本
    df = pd.read_parquet(ROOT / "data" / "processed" / "ai_training_cnn" / "all_trades.parquet")
    closed = df[(df["is_active"] == False) & df["exit_reason"].isin(["TP", "SL"])].copy()  # noqa: E712
    closed["open_time"] = pd.to_datetime(closed["open_time"], utc=True)
    print(f"闭合样本 n = {len(closed)}")

    if not HAS_OANDA:
        print("❌ 未找到 config_oanda.py，请从 ai_training_cnn 拷贝到 DeepLogTrace 根目录")
        return 1

    rows: list[dict] = []

    for gran in GRANULARITIES:
        print(f"\n{'='*72}\n{gran} 技术指标分析\n{'='*72}")
        enriched = attach_indicators(closed, gran)
        enriched = enriched[enriched["trend"] != "UNKNOWN"].copy()

        # 按 ATR 分四档
        if not enriched.empty and enriched["atr"].notna().any():
            enriched["atr_q"] = pd.qcut(enriched["atr"], 4, labels=["Q1低", "Q2", "Q3", "Q4高"], duplicates="drop")
        else:
            enriched["atr_q"] = "NA"

        for g in ACCOUNT_GROUPS:
            gdf = enriched[enriched["account_group"] == g]
            if gdf.empty:
                continue
            base = baseline_stats(gdf)
            print(f"\n[{g} {gran}] 基线 n={base['n']} wr={base['win_rate_pct']}% "
                  f"pl={base['closed_pl']:.0f} pf={base['pf']}")

            # 基线
            rows.append({
                "granularity": gran, "account_group": g, "rule": "baseline",
                "filter": "无过滤", **base, "eligibility": eligibility(base["n"]),
            })

            # MA 趋势方向：只做顺势（BULL 做多 / BEAR 做空）
            if "direction" in gdf.columns:
                gdf["is_long"] = gdf["direction"].str.lower().str.contains("long|buy")
                gdf["is_short"] = gdf["direction"].str.lower().str.contains("short|sell")
                # 顺势：BULL 且做多，或 BEAR 且做空
                trend_aligned = gdf[
                    ((gdf["trend"] == "BULL") & gdf["is_long"]) |
                    ((gdf["trend"] == "BEAR") & gdf["is_short"])
                ]
                # 逆势：BULL 且做空，或 BEAR 且做多
                trend_against = gdf[
                    ((gdf["trend"] == "BULL") & gdf["is_short"]) |
                    ((gdf["trend"] == "BEAR") & gdf["is_long"])
                ]
                # 盘整
                trend_ranging = gdf[gdf["trend"] == "RANGING"]

                for label, sub in [("顺势(BULL多/BEAR空)", trend_aligned),
                                    ("逆势(BULL空/BEAR多)", trend_against),
                                    ("盘整(RANGING)", trend_ranging)]:
                    if len(sub) < 10:
                        continue
                    s = baseline_stats(sub)
                    rows.append({
                        "granularity": gran, "account_group": g, "rule": "ma_trend",
                        "filter": label, **s, "eligibility": eligibility(s["n"]),
                    })
                    print(f"  {label:30s} n={s['n']:4d} wr={s['win_rate_pct']:5.1f}% "
                          f"pf={s['pf']:.2f} {eligibility(s['n'])}")

            # RSI 过滤
            for rsi_cls in ["OVERBOUGHT", "NEUTRAL", "OVERSOLD"]:
                sub = gdf[gdf["rsi_class"] == rsi_cls]
                if len(sub) < 10:
                    continue
                s = baseline_stats(sub)
                rows.append({
                    "granularity": gran, "account_group": g, "rule": "rsi",
                    "filter": f"RSI_{rsi_cls}", **s, "eligibility": eligibility(s["n"]),
                })
                print(f"  RSI {rsi_cls:12s} n={s['n']:4d} wr={s['win_rate_pct']:5.1f}% "
                      f"pf={s['pf']:.2f} {eligibility(s['n'])}")

            # ATR 波动过滤
            for q in ["Q1低", "Q2", "Q3", "Q4高"]:
                sub = gdf[gdf["atr_q"] == q]
                if len(sub) < 10:
                    continue
                s = baseline_stats(sub)
                rows.append({
                    "granularity": gran, "account_group": g, "rule": "atr",
                    "filter": f"ATR_{q}", **s, "eligibility": eligibility(s["n"]),
                })
                print(f"  ATR {q:8s} n={s['n']:4d} wr={s['win_rate_pct']:5.1f}% "
                      f"pf={s['pf']:.2f} {eligibility(s['n'])}")

    out = pd.DataFrame(rows)
    out_path = OUT_DIR / "r1_direction_filter_hf.csv"
    out.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(f"\n💾 {out_path}（{len(out)} 行）")

    write_summary(out)
    print("✅ R1-L2 高频版规则对比完成")
    return 0


def write_summary(df: pd.DataFrame) -> None:
    lines = [
        "# R1-L2 高频版规则对比（M30/H1 技术指标过滤）",
        "",
        "> 口径：闭合样本，取 open_time 前最近一根已收盘 K 线的指标。",
        "> MA 趋势：close>MA20>MA50=BULL；close<MA20<MA50=BEAR；否则 RANGING。",
        "> RSI(14)：<30 超卖 / 30-70 中性 / >70 超买。ATR(14) 分四档。",
        "",
        "## 关键结论",
        "",
    ]
    # 对每个粒度，找出最优过滤
    for gran in ["M30", "H1"]:
        sub = df[df["granularity"] == gran]
        if sub.empty:
            continue
        lines.append(f"### {gran}")
        lines.append("")
        lines.append("| 过滤规则 | n | 赢面% | PF | 资格 |")
        lines.append("| --- | ---: | ---: | ---: | --- |")
        # 按 PF 排序，取各规则最优
        for rule in sub["rule"].unique():
            if rule == "baseline":
                b = sub[sub["rule"] == "baseline"].iloc[0]
                lines.append(f"| 基线 | {b['n']} | {b['win_rate_pct']:.1f} | {b['pf']:.2f} | {b['eligibility']} |")
            else:
                rsub = sub[sub["rule"] == rule]
                best = rsub.loc[rsub["pf"].idxmax()]
                lines.append(f"| {best['filter']} | {best['n']} | {best['win_rate_pct']:.1f} | {best['pf']:.2f} | {best['eligibility']} |")
        lines.append("")

    lines += [
        "## 调参建议（PRIOR）",
        "",
        "1. MA 趋势方向过滤：顺势交易（BULL 做多 / BEAR 做空）的赢面/PF 是否优于逆势？",
        "   - 若顺势 PF > 逆势 PF，可作为入场过滤（只做顺势）。",
        "   - 若区分度不显著，MA 趋势不应作为硬过滤。",
        "2. RSI：超买/超卖区是否有均值回归效应？需要分方向看（BULL+超买 vs BEAR+超卖）。",
        "3. ATR：低波动（Q1/Q2）是否赢面更高？与 win_sizing 分析的结论对照。",
        "4. 与 R1-L1（MC 方向过滤）组合：MC 方向 + MA 趋势双重确认。",
        "",
    ]
    (OUT_DIR / "r1_hf_summary.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"💾 {OUT_DIR / 'r1_hf_summary.md'}")


if __name__ == "__main__":
    raise SystemExit(main())
