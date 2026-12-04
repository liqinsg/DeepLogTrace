import pandas as pd
import numpy as np
from pathlib import Path

OUTPUT_DIR = Path("data/processed/ai_training_cnn")

df = pd.read_parquet(OUTPUT_DIR / "logs_all.parquet")
df["date"] = df.timestamp.dt.date
df["hour"] = df.timestamp.dt.hour

# 按文件分组识别阶段
df["stage"] = df.source_file.str.extract(r"p(\d+)").fillna(0).astype(int)

print("=" * 70)
print("📊 FCv2 策略日志分析报告")
print("=" * 70)

# 1. 数据概览
print("\n📁 一、数据概览")
overview = df.groupby(["stage", "is_live", "source_file"]).agg(
    records=("timestamp", "count"),
    start=("timestamp", "min"),
    end=("timestamp", "max"),
).reset_index()
overview["type"] = overview["is_live"].map({True: "🔴 实盘", False: "🔵 回测"})
print(overview.to_string(index=False))

# 2. 日志级别分布
print("\n📈 二、日志级别分布")
level_dist = df.groupby(["source_file", "level"]).size().unstack(fill_value=0)
print(level_dist)

# 3. Profile/配置信息 — 安全检查列是否存在
print("\n⚙️ 三、Profile 信息")
if "profile" in df.columns and df["profile"].notna().any():
    profiles = df[df["profile"].notna()].groupby(["source_file", "profile"]).size()
    print(profiles)
else:
    print("ℹ️  未提取到 profile 字段（不影响核心分析）")

# 4. 权重配置时间线 — 安全检查
print("\n⚖️ 四、权重配置")
if "weights" in df.columns and df["weights"].notna().any():
    weights = df[df.weights.notna()].copy()
    print(f"共 {len(weights)} 条权重记录")
    # 简化：只显示各文件首次出现的权重
    first_weights = weights.sort_values("timestamp").groupby("source_file").first()
    print("\n各文件首次权重配置:")
    for src, row in first_weights.iterrows():
        print(f"  {src:30s} | {row['timestamp']} | {row.get('weights', 'N/A')}")
else:
    print("ℹ️  未提取到 weights 字段（不影响核心分析）")

# 5. 错误/异常统计
print("\n⚠️ 五、异常统计")
# 组合判断：级别为 WARNING/ERROR/CRITICAL 或 消息含错误关键词
error_mask = (
    df.level.isin(["WARNING", "ERROR", "CRITICAL"])
    | df.message.str.contains("ERROR|Error|error|Exception|Traceback|failed|Failed", case=False, na=False)
)
errors = df[error_mask].copy()

if not errors.empty:
    print(f"共 {len(errors)} 条异常记录\n")
    print("按文件/级别分布:")
    err_dist = errors.groupby(["source_file", "level"]).size().unstack(fill_value=0)
    print(err_dist)
    print("\n最新 15 条异常:")
    recent_err = errors.sort_values("timestamp", ascending=False).head(15)
    for _, row in recent_err.iterrows():
        msg = row["message"][:100] + ("..." if len(row["message"]) > 100 else "")
        print(f"  {row['timestamp']} | {row['source_file']:25s} | {row['level']:10s} | {msg}")
else:
    print("✅ 未发现异常记录")

# 6. 每日活跃度趋势
print("\n📅 六、每日日志量趋势")
daily = df.groupby(["date", "is_live"]).size().unstack(fill_value=0)
daily.columns = ["回测" if c is False else "实盘" for c in daily.columns]
print(daily.to_string())

# 7. 实盘 vs 回测 — 数据密度对比
print("\n📊 七、实盘 vs 回测 数据密度对比")
density = overview.pivot_table(
    index="stage",
    columns="is_live",
    values="records",
    fill_value=0
)
density.columns = ["回测", "实盘"]
density["实盘/回测比率"] = (density["实盘"] / density["回测"]).round(4)
print(density.to_string())

# 保存报告
with open(OUTPUT_DIR / "fcv2_analysis.txt", "w", encoding="utf-8") as f:
    f.write("=" * 70 + "\n")
    f.write("FCv2 策略日志分析报告\n")
    f.write(f"生成时间: {pd.Timestamp.now()}\n")
    f.write("=" * 70 + "\n\n")
    
    f.write("一、数据概览\n")
    f.write(overview.to_string(index=False) + "\n")
    
    f.write("\n二、日志级别分布\n")
    f.write(level_dist.to_string() + "\n")
    
    f.write("\n三、异常统计\n")
    if not errors.empty:
        f.write(errors.groupby(["source_file", "level"]).size().unstack(fill_value=0).to_string() + "\n")
        f.write("\n最新异常:\n")
        for _, row in errors.sort_values("timestamp", ascending=False).head(20).iterrows():
            f.write(f"  {row['timestamp']} | {row['source_file']} | {row['level']} | {row['message'][:80]}\n")
    else:
        f.write("✅ 未发现异常记录\n")
    
    f.write("\n四、实盘 vs 回测 数据密度\n")
    f.write(density.to_string() + "\n")

print(f"\n✅ 报告已保存 → {OUTPUT_DIR / 'fcv2_analysis.txt'}")
print("\n💡 提示：如需提取更多字段（信号/时延/PnL），先确认日志样例包含这些内容，再扩展 parse_logs.py 的 EXTRACTORS")
