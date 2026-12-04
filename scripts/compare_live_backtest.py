import pandas as pd
import numpy as np
from pathlib import Path

OUTPUT_DIR = Path("data/processed/ai_training_cnn")
FIG_DIR = Path("reports/figures")
FIG_DIR.mkdir(parents=True, exist_ok=True)

df = pd.read_parquet(OUTPUT_DIR / "logs_all.parquet")
df["date"] = df.timestamp.dt.date
df["hour"] = df.timestamp.dt.hour

# 筛选 FCv2 策略数据
fcv2 = df[df.parser_type == "bot_fcv2"].copy()
fcv2["stage"] = fcv2.source_file.str.extract(r"p(\d+)").astype(int)

print("=" * 70)
print("📊 FCv2 策略：实盘 vs 回测 对比分析")
print("=" * 70)

# === 1. 基础统计 ===
print("\n一、数据概览")
overview = fcv2.groupby(["stage", "is_live"]).agg(
    record_count=("timestamp", "count"),
    start_time=("timestamp", "min"),
    end_time=("timestamp", "max"),
    duration_hours=("timestamp", lambda x: (x.max()-x.min()).total_seconds()/3600)
).reset_index()
overview["type"] = overview["is_live"].map({True: "🔴 实盘", False: "🔵 回测"})
print(overview.to_string(index=False))

# === 2. 信号分析 ===
signals = fcv2[fcv2.signal.notna()].copy()
if not signals.empty:
    print("\n二、信号分布")
    signal_stats = signals.groupby(["stage", "is_live", "signal"]).size().unstack(fill_value=0)
    print(signal_stats)
    
    # 信号时间密度对比
    signals["time_bin"] = signals["timestamp"].dt.floor("H")
    signal_density = signals.groupby(["time_bin", "is_live", "stage"]).size().reset_index(name="count")
    print("\n📈 信号密度（按小时）：实盘 vs 回测 时间对齐校验")

# === 3. 时延分析 ===
latency = fcv2[fcv2.latency_ms.notna()].copy()
if not latency.empty:
    latency["latency_ms"] = latency["latency_ms"].astype(float)
    print("\n三、执行时延 (ms)")
    latency_stats = latency.groupby(["stage", "is_live"])["latency_ms"].agg([
        "count", "mean", "median", "std", "min", "max",
        ("p95", lambda x: np.percentile(x, 95)),
        ("p99", lambda x: np.percentile(x, 99))
    ]).round(2)
    print(latency_stats)

# === 4. PnL 分析 ===
pnl = fcv2[fcv2.pnl.notna()].copy()
if not pnl.empty:
    pnl["pnl"] = pnl["pnl"].astype(float)
    print("\n四、盈亏表现")
    pnl_stats = pnl.groupby(["stage", "is_live", "source_file"])["pnl"].agg([
        "count", "sum", "mean", "std", "min", "max"
    ]).round(4)
    print(pnl_stats)
    
    # 滑点/衰减计算：同阶段实盘/回测盈亏比率
    print("\n💰 实盘盈亏衰减率（实盘/回测 - 1）：负值表示实盘表现差于回测")

# === 5. 错误分析 ===
errors = fcv2[fcv2.level.isin(["WARNING", "ERROR", "CRITICAL"])].copy()
print(f"\n五、异常统计：共 {len(errors)} 条警告/错误")
if not errors.empty:
    print(errors.groupby(["stage", "is_live", "level"]).size().unstack(fill_value=0))

# 保存报告
with open(OUTPUT_DIR / "fcv2_live_vs_backtest.txt", "w") as f:
    f.write("="*70 + "\n")
    f.write("FCv2 策略：实盘 vs 回测 对比分析报告\n")
    f.write(f"生成时间: {pd.Timestamp.now()}\n")
    f.write("="*70 + "\n\n")
    f.write("一、数据概览\n")
    f.write(overview.to_string(index=False) + "\n")
    if not signals.empty:
        f.write("\n二、信号分布\n")
        f.write(signal_stats.to_string() + "\n")
    if not latency.empty:
        f.write("\n三、执行时延\n")
        f.write(latency_stats.to_string() + "\n")
    if not pnl.empty:
        f.write("\n四、盈亏表现\n")
        f.write(pnl_stats.to_string() + "\n")
    if not errors.empty:
        f.write("\n五、异常统计\n")
        f.write(errors.groupby(["stage", "is_live", "level"]).size().unstack(fill_value=0).to_string() + "\n")

print(f"\n✅ 报告已保存: {OUTPUT_DIR / 'fcv2_live_vs_backtest.txt'}")
