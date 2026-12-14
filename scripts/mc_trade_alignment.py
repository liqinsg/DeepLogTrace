#!/usr/bin/env python3
"""
MC Signal ↔ OANDA Trade Log Alignment Analyzer
Matches each trade OPEN time with the latest MC signal before that moment
Outputs: confidence effectiveness, fib zone performance, edge vs no-edge
"""

import pandas as pd
import numpy as np
from datetime import datetime
import os, sys

# ─── CONFIG ───────────────────────────────────────────────────────
MC_REPORT = "mc_analysis_report.csv"   # From analyze_mc_history.py
THRESHOLD = 0.55                       # High-confidence threshold

# ─── LOAD MC SIGNALS ───────────────────────────────────────────────
def load_mc_signals():
    if not os.path.exists(MC_REPORT):
        print(f"❌ MC report not found at {MC_REPORT}")
        print("   Run analyze_mc_history.py first!")
        sys.exit(1)
    df = pd.read_csv(MC_REPORT)
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    df["pair_short"] = df["pair"].apply(
        lambda x: x.replace("=X", "").replace("=", "")
    )
    print(f"✅ Loaded {len(df)} MC signals ({df['timestamp'].min().date()} → {df['timestamp'].max().date()})")
    return df

# ─── NORMALIZE PAIR NAMES ──────────────────────────────────────────
def normalize_pair(pair):
    """OANDA: EUR_USD → MC: EURUSD"""
    return str(pair).strip().upper().replace("_", "").replace("/", "")

# ─── MATCH SIGNAL TO TRADE ─────────────────────────────────────────
def find_mc_signal(mc_df, pair, open_time_utc):
    """Find the most recent MC signal before trade open time"""
    p_short = normalize_pair(pair)
    mask = mc_df["pair_short"].str.upper() == p_short
    if not mask.any():
        return None
    pair_df = mc_df[mask].copy()
    open_time_utc = pd.to_datetime(open_time_utc, utc=True)
    t_mask = pair_df["timestamp"] <= open_time_utc
    if not t_mask.any():
        idx = pair_df["timestamp"].idxmin()
    else:
        idx = pair_df[t_mask]["timestamp"].idxmax()
    return pair_df.loc[idx]

# ─── ALIGNMENT ENGINE ─────────────────────────────────────────────
def align_trades(mc_df, trades_df):
    results = []
    for _, trade in trades_df.iterrows():
        open_time = pd.Timestamp(trade["open_time"])
        pair = trade["instrument"]
        direction = str(trade["direction"]).upper()
        pnl = trade["realized_pl"]
        
        sig = find_mc_signal(mc_df, pair, open_time)
        
        if sig is None:
            results.append({
                **trade.to_dict(),
                "mc_found": False,
                "mc_verdict": None,
                "mc_confidence": np.nan,
                "mc_direction": None,
                "mc_fib_zone": None,
                "mc_fib_action": None,
                "direction_match": np.nan,
                "high_confidence": False,
                "has_edge": False,
            })
            continue
        
        dir_match = (
            (direction == "LONG" and sig["argmax"] == "UP") or
            (direction == "SHORT" and sig["argmax"] == "DOWN")
        )
        high_conf = sig["edge_value"] >= THRESHOLD
        has_edge = sig["verdict"] != "NO_EDGE"
        
        results.append({
            **trade.to_dict(),
            "mc_found": True,
            "mc_verdict": sig["verdict"],
            "mc_confidence": round(sig["edge_value"], 4),
            "mc_direction": sig["argmax"],
            "mc_fib_zone": sig["fib_zone"],
            "mc_fib_action": sig["fib_action"],
            "direction_match": dir_match,
            "high_confidence": high_conf,
            "has_edge": has_edge,
        })
    return pd.DataFrame(results)

# ─── REPORT GENERATOR ──────────────────────────────────────────────
def print_report(df):
    total = len(df)
    matched = df["mc_found"].sum()
    print("\n" + "="*72)
    print("📊 TRADE × MC SIGNAL — ALIGNMENT REPORT")
    print("="*72)
    print(f"Total Trades: {total} | MC Matched: {matched} ({matched/total*100:.1f}%)")
    print(f"Date Range: {df['open_time'].min()[:10]} → {df['open_time'].max()[:10]}")
    print(f"High-confidence threshold: ≥{THRESHOLD:.0%}")
    
    # ─── 1. High vs Low Confidence ───
    print("\n📌 1. Performance BY CONFIDENCE at Entry")
    g = df.groupby("high_confidence").agg(
        trades=("high_confidence", "count"),
        win_rate=("realized_pl", lambda x: (x>0).mean()*100),
        avg_pnl=("realized_pl", "mean"),
        total_pnl=("realized_pl", "sum"),
    )
    g = g.rename(index={
        False: "Low/No-Confidence",
        True: "High-Confidence",
    })
    print(g.to_string(float_format="%.2f"))
    
    # ─── 2. Edge vs No-Edge ───
    print("\n📌 2. Performance EDGE vs NO-EDGE")
    g2 = df.groupby("has_edge").agg(
        trades=("has_edge", "count"),
        win_rate=("realized_pl", lambda x: (x>0).mean()*100),
        avg_pnl=("realized_pl", "mean"),
        total_pnl=("realized_pl", "sum"),
    )
    g2 = g2.rename(index={
        False: "NO_EDGE (Skip!)",
        True: "Has Edge",
    })
    print(g2.to_string(float_format="%.2f"))
    
    # ─── 3. Direction Match ───
    matched_df = df[df["mc_found"]].copy()
    print("\n📌 3. Performance DIRECTION MATCH")
    g3 = matched_df.groupby("direction_match").agg(
        trades=("direction_match", "count"),
        win_rate=("realized_pl", lambda x: (x>0).mean()*100),
        avg_pnl=("realized_pl", "mean"),
        total_pnl=("realized_pl", "sum"),
    )
    g3 = g3.rename(index={
        False: "❌ Counter-Signal",
        True: "✅ Signal-Aligned",
    })
    print(g3.to_string(float_format="%.2f"))
    
    # ─── 4. Fib Zone ───
    print("\n📌 4. Performance BY FIBONACCI ZONE at Entry")
    g4 = matched_df.groupby("mc_fib_zone").agg(
        trades=("mc_fib_zone", "count"),
        win_rate=("realized_pl", lambda x: (x>0).mean()*100),
        avg_pnl=("realized_pl", "mean"),
        total_pnl=("realized_pl", "sum"),
    ).sort_values("total_pnl", ascending=False)
    print(g4.to_string(float_format="%.2f"))
    
    # ─── 5. Currency Pair ───
    print("\n📌 5. Performance BY CURRENCY PAIR")
    g5 = df.groupby("instrument").agg(
        trades=("instrument", "count"),
        win_rate=("realized_pl", lambda x: (x>0).mean()*100),
        avg_pnl=("realized_pl", "mean"),
        total_pnl=("realized_pl", "sum"),
    ).sort_values("total_pnl", ascending=False)
    print(g5.to_string(float_format="%.2f"))
    
    # ─── 6. Exit Reason ───
    print("\n📌 6. Performance BY EXIT REASON")
    g6 = df.groupby("exit_reason").agg(
        trades=("exit_reason", "count"),
        win_rate=("realized_pl", lambda x: (x>0).mean()*100),
        avg_pnl=("realized_pl", "mean"),
        total_pnl=("realized_pl", "sum"),
    )
    print(g6.to_string(float_format="%.2f"))
    
    # ─── 7. The "Woulda Saved" Summary ───
    bad = df[~df["high_confidence"] & df["mc_found"]]
    bad_count = len(bad)
    bad_pnl = bad["realized_pl"].sum()
    total_pnl = df["realized_pl"].sum()
    print(f"\n📌 7. 💡 THE DISCIPLINE CHECK")
    print(f"   Total P&L Period: {total_pnl:,.2f}")
    if bad_count > 0:
        print(f"   Low/No-Confidence trades entered: {bad_count} → Total P&L: {bad_pnl:,.2f}")
        if bad_pnl < 0:
            print(f"   🎯 If you'd ONLY taken High-Confidence signals, you'd have AVOIDED {bad_pnl:,.2f} loss!")
            print(f"   📈 Hypothetical P&L (high-conf only): {total_pnl - bad_pnl:,.2f}")
        else:
            print(f"   These low-conf trades happened to be profitable — but over time they're risky")
    else:
        print("   ✅ Perfect discipline — all trades were high-confidence!")
    
    # ─── SAVE ───
    out_csv = "mc_trade_alignment_result.csv"
    df.to_csv(out_csv, index=False)
    print(f"\n💾 Full results → {out_csv}")
    print("✅ Analysis complete!\n")

# ─── MAIN ─────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("🔍 Loading MC signals...")
    mc_df = load_mc_signals()
    
    # ─── PASTE YOUR TRADES HERE ──────────────────────────────────────
    # Option A: Save your trades as CSV and read it:
    # trades_df = pd.read_csv("my_trades.csv")
    
    # Option B: Direct inline data — paste your CSV block below
    import io
    csv_text = """trade_id,instrument,direction,units,entry_price,exit_price,sl_price,tp_price,pips,realized_pl,exit_reason,open_time,close_time,account,profile
1385,AUD_JPY,short,4,107.698,107.473,108.58,107.08,22.5,0.0072,ACTIVE,2026-11-16T16:01:28.761668308Z,2026-11-16T19:01:52.049477993Z,001-003-21515688-003,profile2
1381,GBP_JPY,short,4,210.432,210.228,211.443,209.75,20.4,0.0065,ACTIVE,2026-11-16T16:01:27.273019821Z,2026-11-16T19:03:59.242008531Z,001-003-21515688-003,profile2
1371,GBP_CHF,short,4,1.1063,1.11199,1.11172,1.10358,-56.9,-0.0352,SL,2026-11-16T15:28:15.716028834Z,2026-11-17T22:04:55.030625301Z,001-003-21515688-003,profile2
5240,USD_CHF,long,10000,0.83968,0.83978,0.83978,0.84253,1.0,1.5193,SL,2026-11-16T17:01:14.550314622Z,2026-11-17T02:58:06.216682887Z,101-003-39389016-001,profile1
5208,GBP_USD,short,10000,1.31976,1.32248,1.32248,1.31539,-27.2,-35.3762,SL,2026-11-16T13:02:49.790347119Z,2026-11-17T17:16:00.480022288Z,101-003-39389016-001,profile1
4507,GBP_JPY,short,10000,211.26,210.965,211.542,210.965,29.5,23.7475,TP,2026-10-30T09:45:54.632995015Z,2026-10-30T11:07:11.657563589Z,101-003-39389016-001,profile1
"""
    # Replace the above with your FULL trade list — I've only put a sample here!
    
    trades_df = pd.read_csv(io.StringIO(csv_text))
    print(f"✅ Loaded {len(trades_df)} trades")
    
    # Align & analyze
    print("🔗 Matching trades to MC signals...")
    result_df = align_trades(mc_df, trades_df)
    
    # Print report
    print_report(result_df)
