#!/usr/bin/env python3
"""
=== MC Signal × Trade Full Analysis System ===
功能：
  ✅ 置信度分层分析 (Low/Med/High)
  ✅ 方向对齐胜率/盈亏贡献
  ✅ Fib区盈亏矩阵 + 风险区识别
  ✅ 币种/出场原因/持仓时间分析
  ✅ 高置信回测：只做高置信的假想P&L
  ✅ 连续亏损/盈利序列检测
  ✅ 输出CSV明细报告
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import sys, os

# ═══════════════════════════════════════════════════════════
# 配置区
# ═══════════════════════════════════════════════════════════
MC_REPORT = "mc_analysis_report.csv"
THRESHOLD_HIGH = 0.55    # ≥55% = 高置信
THRESHOLD_MED  = 0.45    # 45%-55% = 中置信
THRESHOLD_LOW  = 0.30    # <30% = 低置信

# ═══════════════════════════════════════════════════════════
# 加载MC信号库
# ═══════════════════════════════════════════════════════════
def load_mc_signals():
    if not os.path.exists(MC_REPORT):
        print(f"❌ 找不到 {MC_REPORT} → 先运行 MC 历史分析")
        sys.exit(1)
    df = pd.read_csv(MC_REPORT)
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    df["pair_short"] = df["pair"].str.replace("=X", "", regex=False).str.replace("_", "", regex=False)
    print(f"✅ MC信号库: {len(df)} 条 | {df['timestamp'].min().date()} → {df['timestamp'].max().date()}")
    return df

# ═══════════════════════════════════════════════════════════
# 信号匹配引擎
# ═══════════════════════════════════════════════════════════
def normalize_pair(pair):
    return str(pair).upper().replace("_", "")

def find_mc_signal(mc_df, pair, open_time):
    p_short = normalize_pair(pair)
    mask = mc_df["pair_short"].str.upper() == p_short
    if not mask.any():
        return None
    pair_df = mc_df[mask].copy()
    open_dt = pd.to_datetime(open_time, utc=True)
    t_mask = pair_df["timestamp"] <= open_dt
    if not t_mask.any():
        idx = pair_df["timestamp"].idxmin()
    else:
        idx = pair_df[t_mask]["timestamp"].idxmax()
    return pair_df.loc[idx]

def confidence_band(score):
    if score >= THRESHOLD_HIGH: return "HIGH"
    if score >= THRESHOLD_MED:  return "MEDIUM"
    if score >= THRESHOLD_LOW:  return "LOW"
    return "VERY_LOW"

# ═══════════════════════════════════════════════════════════
# 主分析函数
# ═══════════════════════════════════════════════════════════
def analyze(trades_df, mc_df):
    results = []
    for _, t in trades_df.iterrows():
        sig = find_mc_signal(mc_df, t["instrument"], t["open_time"])
        open_dt = pd.to_datetime(t["open_time"], utc=True)
        close_dt = pd.to_datetime(t["close_time"], utc=True)
        duration = close_dt - open_dt
        minutes = duration.total_seconds() / 60
        
        r = dict(t)
        r["open_time_utc"] = open_dt
        r["close_time_utc"] = close_dt
        r["hold_minutes"] = round(minutes, 1)
        
        if sig is None:
            r.update({
                "mc_found": False, "mc_confidence": np.nan, "mc_direction": None,
                "mc_fib_zone": None, "mc_verdict": None, "direction_match": np.nan,
                "confidence_band": "NO_DATA"
            })
        else:
            dir_match = (
                (t["direction"].upper() == "LONG" and sig["argmax"] == "UP") or
                (t["direction"].upper() == "SHORT" and sig["argmax"] == "DOWN")
            )
            conf = round(sig["edge_value"], 4)
            r.update({
                "mc_found": True, "mc_confidence": conf, "mc_direction": sig["argmax"],
                "mc_fib_zone": sig["fib_zone"], "mc_verdict": sig["verdict"],
                "direction_match": dir_match, "confidence_band": confidence_band(conf)
            })
        results.append(r)
    
    df = pd.DataFrame(results)
    df["win"] = df["realized_pl"] > 0
    return df

# ═══════════════════════════════════════════════════════════
# 报告生成器
# ═══════════════════════════════════════════════════════════
def report(df):
    total = len(df)
    matched = df["mc_found"].sum()
    pl_total = df["realized_pl"].sum()
    winrate_total = df["win"].mean() * 100
    
    print("\n" + "="*78)
    print("📊  完整交易分析报告 — MC信号 × 实盘")
    print("="*78)
    print(f"交易期: {df['open_time_utc'].min().date()} → {df['open_time_utc'].max().date()}")
    print(f"总单数: {total} | MC匹配: {matched} ({matched/total*100:.1f}%)")
    print(f"总盈亏: {pl_total:,.2f} | 胜率: {winrate_total:.1f}% | 平均盈亏: {pl_total/total:.2f}")
    
    # ─── 1. 置信度分层 ───
    print("\n" + "─"*50)
    print("📈 1. 置信度分层表现")
    g1 = df[df["mc_found"]].groupby("confidence_band").agg(
        trades=("confidence_band", "count"),
        win_rate=("win", lambda x: f"{x.mean()*100:.1f}%"),
        avg_pl=("realized_pl", "mean"),
        total_pl=("realized_pl", "sum"),
        pct_of_total=("realized_pl", lambda x: f"{x.sum()/pl_total*100:.1f}%" if pl_total else "N/A")
    ).sort_values("total_pl", ascending=False)
    print(g1.to_string())
    
    # ─── 2. 方向对齐 ───
    print("\n" + "─"*50)
    print("🧭 2. 交易方向 vs MC信号方向")
    g2 = df[df["mc_found"]].groupby("direction_match").agg(
        trades=("direction_match", "count"),
        win_rate=("win", lambda x: f"{x.mean()*100:.1f}%"),
        avg_pl=("realized_pl", "mean"),
        total_pl=("realized_pl", "sum")
    )
    g2 = g2.rename(index={
        False: "❌ 逆信号",
        True: "✅ 顺信号",
    })
    print(g2.to_string())
    
    # ─── 3. Fib区 ───
    print("\n" + "─"*50)
    print("〰️  3. Fibonacci 入场区分析")
    g3 = df[df["mc_found"]].groupby("mc_fib_zone").agg(
        trades=("mc_fib_zone", "count"),
        win_rate=("win", lambda x: f"{x.mean()*100:.1f}%"),
        avg_pl=("realized_pl", "mean"),
        total_pl=("realized_pl", "sum")
    ).sort_values("total_pl", ascending=False)
    print(g3.to_string())
    
    # ─── 4. 币种 ───
    print("\n" + "─"*50)
    print("💱 4. 分币种表现")
    g4 = df.groupby("instrument").agg(
        trades=("instrument", "count"),
        win_rate=("win", lambda x: f"{x.mean()*100:.1f}%"),
        avg_pl=("realized_pl", "mean"),
        total_pl=("realized_pl", "sum"),
        sl_rate=("exit_reason", lambda x: f"{(x=='SL').mean()*100:.1f}%")
    ).sort_values("total_pl", ascending=False)
    print(g4.to_string())
    
    # ─── 5. 持仓时间 ───
    print("\n" + "─"*50)
    print("⏱️  5. 持仓时间分析")
    q = df["hold_minutes"].describe(percentiles=[0.25, 0.5, 0.75, 0.9])
    print(f"  平均: {q['mean']:.1f} 分钟 | 中位数: {q['50%']:.1f}")
    print(f"  25% < {q['25%']:.1f} 分钟 | 75% < {q['75%']:.1f} 分钟 | 最长: {q['max']:.1f}")
    short = df[df["hold_minutes"] < 60]["realized_pl"].mean()
    long_ = df[df["hold_minutes"] >= 60]["realized_pl"].mean()
    print(f"  <60分钟: 平均盈亏 {short:.2f} | ≥60分钟: 平均盈亏 {long_:.2f}")
    
    # ─── 6. 出场原因 ───
    print("\n" + "─"*50)
    print("🚪 6. 出场方式统计")
    g6 = df.groupby("exit_reason").agg(
        trades=("exit_reason", "count"),
        win_rate=("win", lambda x: f"{x.mean()*100:.1f}%"),
        avg_pl=("realized_pl", "mean"),
        total_pl=("realized_pl", "sum")
    )
    print(g6.to_string())
    
    # ─── 7. 策略回测 ───
    print("\n" + "─"*50)
    print("🎯 7. 纪律回测：只做高置信信号")
    high_only = df[df["confidence_band"] == "HIGH"]
    med_high = df[df["confidence_band"].isin(["MEDIUM", "HIGH"])]
    print(f"  实际全部交易: {len(df)} 单 → {pl_total:,.2f}")
    print(f"  仅高置信(≥{THRESHOLD_HIGH:.0%}): {len(high_only)} 单 → {high_only['realized_pl'].sum():,.2f}")
    print(f"  中+高置信(≥{THRESHOLD_MED:.0%}): {len(med_high)} 单 → {med_high['realized_pl'].sum():,.2f}")
    
    if len(df) > 5:
        # 连续盈亏
        df_sorted = df.sort_values("open_time_utc").reset_index(drop=True)
        streak, max_win_streak, max_loss_streak, curr = [], 0, 0, 0
        for p in df_sorted["realized_pl"]:
            if p > 0:
                curr = curr + 1 if curr > 0 else 1
                max_win_streak = max(max_win_streak, curr)
            else:
                curr = curr - 1 if curr < 0 else -1
                max_loss_streak = max(max_loss_streak, -curr)
        print(f"  🔥 最长连胜: {max_win_streak} 单 | 💧 最长连败: {max_loss_streak} 单")
    
    # ─── 8. 风险区识别 ───
    print("\n" + "─"*50)
    print("⚠️  8. 高风险组合识别")
    bad = df[(df["mc_found"]) & (~df["win"])]
    if len(bad) > 0:
        for combo in [
            ("F5 + 低置信", (bad["mc_fib_zone"] == "F5") & (bad["confidence_band"] != "HIGH")),
            ("F5 + GBP_USD", (bad["mc_fib_zone"] == "F5") & (bad["instrument"] == "GBP_USD")),
            ("逆信号入场", bad["direction_match"] == False),
        ]:
            name, mask = combo
            cnt = mask.sum()
            total = bad.loc[mask, "realized_pl"].sum()
            if cnt > 0:
                print(f"  {name}: {cnt}单 → {total:.2f}")
    
    # ─── 保存明细 ───
    out = "mc_trade_full_report.csv"
    df.to_csv(out, index=False)
    print(f"\n💾 完整明细 → {out}")
    print("="*78)
    print("✅ 分析完成！\n")
    return df

# ═══════════════════════════════════════════════════════════
# 主程序入口 — 读取外部CSV文件
# ═══════════════════════════════════════════════════════════
if __name__ == "__main__":
    print("🚀 MC-Trade 全量分析系统启动")
    mc_df = load_mc_signals()
    
    # 直接读取外部交易CSV文件
    trades_file = "trades.csv"
    if not os.path.exists(trades_file):
        print(f"❌ 找不到文件: {trades_file}")
        print("💡 请将交易CSV保存为: DeepLogTrace/trades.csv 后再运行")
        sys.exit(1)
    
    trades_df = pd.read_csv(trades_file)
    print(f"✅ 交易数据: {len(trades_df)} 条")
    print(f"📋 字段检测: {', '.join(trades_df.columns.tolist())}")
    
    result_df = analyze(trades_df, mc_df)
    report(result_df)
    exit(0)
# ═══════════════════════════════════════════════════════════
# 主程序入口
# ═══════════════════════════════════════════════════════════
if __name__ == "__main__":
    print("🚀 MC-Trade 全量分析系统启动")
    mc_df = load_mc_signals()
    
    # ──────────────────────────────────────────────────────
    # ↓↓↓ 把你的完整交易CSV粘贴到这里 ↓↓↓
    # ──────────────────────────────────────────────────────
    import io
    csv_text = """trade_id,instrument,direction,units,entry_price,exit_price,sl_price,tp_price,pips,realized_pl,exit_reason,open_time,close_time,account,profile

← 替换上一行这里为你的完整交易CSV！保留表头！

"""
    # ──────────────────────────────────────────────────────
    # ↑↑↑ 结束 ─────────────────────────────────────────────
    # ──────────────────────────────────────────────────────
    
    trades_df = pd.read_csv(io.StringIO(csv_text))
    required_columns = [
        "instrument", "direction", "open_time", "close_time",
        "realized_pl", "exit_reason",
    ]
    missing_columns = [column for column in required_columns if column not in trades_df]
    if missing_columns:
        print(f"❌ 交易CSV缺少必要列: {', '.join(missing_columns)}")
        sys.exit(1)
    if trades_df.empty:
        print("❌ 交易CSV没有交易记录。请将 csv_text 中的占位内容替换为实际交易数据。")
        sys.exit(1)
    trades_df["open_time"] = pd.to_datetime(trades_df["open_time"], utc=True, errors="coerce")
    trades_df["close_time"] = pd.to_datetime(trades_df["close_time"], utc=True, errors="coerce")
    trades_df["realized_pl"] = pd.to_numeric(trades_df["realized_pl"], errors="coerce")
    if trades_df[required_columns].isna().any().any():
        print("❌ 交易CSV包含占位内容或无效/缺失的必要字段。请替换 csv_text 中的占位提示。")
        sys.exit(1)
    print(f"✅ 交易数据: {len(trades_df)} 条")
    
    result_df = analyze(trades_df, mc_df)
    report(result_df)
