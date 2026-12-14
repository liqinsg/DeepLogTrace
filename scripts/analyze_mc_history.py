#!/usr/bin/env python3
"""
MC History Analyzer — Parse all mc_D_*.json, aggregate signals & backtest
Outputs: summary report + per-pair stats + signal effectiveness
"""

import json
import glob
import os
import sys
from datetime import datetime
from collections import defaultdict
import pandas as pd

# 从集中配置导入数据源路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config.data_paths import MC_RESULTS_DIR  # noqa: E402

# ─── CONFIG ───────────────────────────────────────────────────────
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MC_DIR = str(MC_RESULTS_DIR)
FILE_PATTERN = os.path.join(MC_DIR, "mc_D_all_pairs_*.json")
# F1-7 归位：输出统一到 data/processed/mc/（原仓库根散落 CSV）
OUT_DIR = os.path.join(ROOT, "data", "processed", "mc")
os.makedirs(OUT_DIR, exist_ok=True)
THRESHOLD = 0.55  # confidence threshold τ
REFERENCE_DATE = None  # set to filter: "2026-12-04" or None=all

# ─── HELPERS ──────────────────────────────────────────────────────
def parse_timestamp(filename):
    """Extract datetime from filename: mc_D_all_pairs_YYYYMMDD_HHMM.json"""
    base = os.path.basename(filename).replace(".json", "")
    parts = base.split("_")
    if len(parts) >= 5:
        date_str = parts[4]
        time_str = parts[5]
        try:
            return datetime.strptime(f"{date_str}_{time_str}", "%Y%m%d_%H%M")
        except ValueError:
            return None
    return None

def load_all_files():
    """Load & sort all MC JSON files"""
    files = sorted(glob.glob(FILE_PATTERN))
    print(f"📂 Found {len(files)} MC files")
    
    records = []
    for fpath in files:
        ts = parse_timestamp(fpath)
        if ts is None:
            continue
        date_key = ts.strftime("%Y-%m-%d")
        if REFERENCE_DATE and date_key != REFERENCE_DATE:
            continue
        
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            print(f"⚠️  Skipping {fpath}: {e}")
            continue
        
        results = data.get("results", data)
        if not isinstance(results, dict):
            continue

        for pair, info in results.items():
            if not isinstance(info, dict):
                continue
            
            belief = info.get("belief")
            fib = info.get("fib", {})
            pmc = info.get("prob_bands", {})
            
            if isinstance(belief, dict):
                verdict = belief.get("verdict", "UNKNOWN")
                posterior = belief.get("posterior", {})
                p_up = posterior.get("UP", 0)
                p_down = posterior.get("DOWN", 0)
                p_range = posterior.get("RANGE", 0)
                edge_val = belief.get("edge", {}).get("value", 0)
                argmax = belief.get("edge", {}).get("argmax", "NONE")
                confidence = edge_val
            else:
                if "p_up" not in info and "p_up_pct" not in info:
                    continue
                p_up = float(info.get("p_up_pct", info.get("p_up", 0)))
                p_down = float(info.get("p_down_pct", info.get("p_down", 0)))
                if max(p_up, p_down) > 1:
                    p_up /= 100
                    p_down /= 100
                p_range = max(0, 1 - p_up - p_down)
                argmax = "UP" if p_up > p_down else "DOWN" if p_down > p_up else "NONE"
                verdict = argmax if argmax != "NONE" else "NEUTRAL"
                edge_val = None
                confidence = max(p_up, p_down)
            
            # Fib zone
            current_zone = fib.get("current_zone", {})
            fib_tag = current_zone.get("tag", "N/A")
            fib_label = current_zone.get("label", "")
            fib_action = fib.get("labels", {}).get("action", "N/A")
            
            # Price & regime
            price = info.get("current_price")
            regime = info.get("regime", "UNKNOWN")
            pct_rank = info.get("percentile_rank")
            
            # Prob bands
            band = pmc.get("current", {}).get("tag", "N/A")
            prob_above = pmc.get("shape", {}).get("prob_above")
            prob_below = pmc.get("shape", {}).get("prob_below")
            
            records.append({
                "timestamp": ts,
                "date": date_key,
                "pair": pair,
                "price": price,
                "verdict": verdict,
                "argmax": argmax,
                "edge_value": edge_val,
                "confidence": confidence,
                "p_up": p_up,
                "p_down": p_down,
                "p_range": p_range,
                "above_threshold": confidence >= THRESHOLD,
                "fib_zone": fib_tag,
                "fib_label": fib_label,
                "fib_action": fib_action,
                "regime": regime,
                "percentile_rank": pct_rank,
                "prob_band": band,
                "prob_above": prob_above,
                "prob_below": prob_below,
            })
    
    print(f"✅ Loaded {len(records)} pair-records")
    return pd.DataFrame(records)

# ─── ANALYSIS ─────────────────────────────────────────────────────
def analyze(df):
    print("\n" + "="*72)
    print("📊 MC HISTORY ANALYSIS — SUMMARY REPORT")
    print("="*72)
    print(f"Date range: {df['timestamp'].min().strftime('%Y-%m-%d %H:%M')} → "
          f"{df['timestamp'].max().strftime('%Y-%m-%d %H:%M')}")
    print(f"Total records: {len(df)} | Unique pairs: {df['pair'].nunique()}")
    print(f"Confidence threshold τ = {THRESHOLD:.0%}")
    
    # 1. Verdict distribution
    print("\n📌 1. Signal Distribution")
    verdict_counts = df["verdict"].value_counts()
    for v, c in verdict_counts.items():
        pct = c / len(df) * 100
        print(f"   {v:12s} {c:5d}  {pct:5.1f}%")
    
    high_conf = df[df["above_threshold"]]
    print(f"   └─ High-confidence signals (≥τ): {len(high_conf)} "
          f"({len(high_conf)/len(df)*100:.1f}%)")
    
    # 2. Per-pair overview
    print("\n📌 2. Per Currency Pair Overview")
    pair_stats = df.groupby("pair").agg(
        records=("pair", "count"),
        high_conf=("above_threshold", "sum"),
        p_up_avg=("p_up", "mean"),
        p_down_avg=("p_down", "mean"),
        p_range_avg=("p_range", "mean"),
        avg_confidence=("confidence", "mean"),
        avg_edge=("edge_value", "mean"),
    ).sort_values("records", ascending=False)
    print(pair_stats.to_string(float_format="%.3f"))
    
    # 3. High-confidence signals only
    print("\n📌 3. HIGH-CONFIDENCE Signals Only (τ ≥ 55%)")
    hc = high_conf.groupby(["pair", "argmax"]).size().reset_index(name="count")
    for pair in hc["pair"].unique():
        pair_data = hc[hc["pair"] == pair]
        total = pair_data["count"].sum()
        print(f"\n   {pair}: {total} high-confidence signals")
        for _, row in pair_data.iterrows():
            print(f"      {row['argmax']:6s} × {row['count']}")
    
    # 4. Fib zone distribution
    print("\n📌 4. Fib Zone Distribution")
    fib_counts = df["fib_zone"].value_counts()
    for zone, c in fib_counts.items():
        pct = c / len(df) * 100
        hc_count = len(df[(df["fib_zone"] == zone) & df["above_threshold"]])
        print(f"   {zone:8s} {c:5d}  {pct:5.1f}%  |  High-conf: {hc_count}")
    
    # 5. Today's latest snapshot
    latest_ts = df["timestamp"].max()
    latest = df[df["timestamp"] == latest_ts]
    print(f"\n📌 5. LATEST SNAPSHOT — {latest_ts.strftime('%Y-%m-%d %H:%M UTC')}")
    latest = latest.sort_values("pair")
    cols = ["pair", "price", "verdict", "argmax", "confidence", "edge_value",
            "fib_zone", "fib_action", "regime"]
    print(latest[cols].to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    
    # Save to CSV for further analysis（F1-7：统一落到 data/processed/mc/）
    out_csv = os.path.join(OUT_DIR, "mc_analysis_report.csv")
    df.to_csv(out_csv, index=False)
    print(f"\n💾 Full data saved to: {out_csv}")

    # High-confidence signals CSV
    hc_csv = os.path.join(OUT_DIR, "mc_analysis_highconf.csv")
    high_conf.to_csv(hc_csv, index=False)
    print(f"💾 High-confidence signals saved to: {hc_csv}")
    
    print("\n✅ Analysis complete!")

# ─── MAIN ─────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("🔍 Loading MC history files...")
    df = load_all_files()
    
    if df.empty:
        print("❌ No valid MC data found. Check mc_results/ directory path.")
        exit(1)
    
    analyze(df)
