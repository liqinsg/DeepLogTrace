import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime

# ==========================================
# 配置
# ==========================================
DATA_DIR = Path("data/raw/ai_training_cnn/daily_results")
OUTPUT_DIR = Path("data/processed/ai_training_cnn")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

PROFILES = ["profile1", "profile2", "profile3", "profile4"]

# ==========================================
# 1. 加载所有交易数据
# ==========================================

def load_trades(profile):
    """加载指定Profile的所有交易CSV并合并"""
    profile_dir = DATA_DIR / f"daily_results_{profile}"
    csv_files = sorted(profile_dir.glob("*.csv"))
    
    dfs = []
    for f in csv_files:
        df = pd.read_csv(f)
        df["source_file"] = f.name
        df["profile"] = profile
        dfs.append(df)
    
    data = pd.concat(dfs, ignore_index=True)
    
    # 时间解析
    data["open_time"] = pd.to_datetime(data["open_time"], errors="coerce")
    data["close_time"] = pd.to_datetime(data["close_time"], errors="coerce")
    
    # 衍生字段
    data["date"] = data["open_time"].dt.date
    data["hour_open"] = data["open_time"].dt.hour
    data["hold_hours"] = (data["close_time"] - data["open_time"]).dt.total_seconds() / 3600
    data["is_profit"] = data["realized_pl"] > 0
    data["is_loss"] = data["realized_pl"] < 0
    data["day_of_week"] = data["open_time"].dt.day_name()
    
    # 时段分类
    def session(hour):
        if 7 <= hour < 15: return "Asia"
        elif 15 <= hour < 21: return "Europe"
        elif 21 <= hour < 24 or 0 <= hour < 7: return "NY/Overnight"
        else: return "Unknown"
    data["session"] = data["hour_open"].apply(session)
    
    return data

# 加载全部
print("📂 加载交易数据...")
all_dfs = {}
for p in PROFILES:
    df = load_trades(p)
    all_dfs[p] = df
    print(f"  {p}: {len(df):>6,} 笔交易")

all_trades = pd.concat(all_dfs.values(), ignore_index=True)
print(f"\n✅ 总计: {len(all_trades):,} 笔交易  |  时间范围: {all_trades['date'].min()} ~ {all_trades['date'].max()}")

# ==========================================
# 2. 核心统计函数
# ==========================================

def calc_metrics(df, name=""):
    """计算完整性能指标"""
    if len(df) == 0:
        return {}
    
    total = len(df)
    wins = df["is_profit"].sum()
    losses = df["is_loss"].sum()
    win_rate = wins / total * 100 if total > 0 else 0
    
    pl = df["realized_pl"]
    avg_win = pl[pl > 0].mean() if (pl > 0).any() else 0
    avg_loss = abs(pl[pl < 0].mean()) if (pl < 0).any() else 0
    profit_factor = (pl[pl > 0].sum()) / abs(pl[pl < 0].sum()) if (pl < 0).any() and (pl < 0).sum() != 0 else np.inf
    
    # 最大回撤
    cum = pl.cumsum()
    peak = cum.cummax()
    drawdown = cum - peak
    max_drawdown = drawdown.min()
    
    # 连胜/连败
    df_sorted = df.sort_values("open_time")
    streak = (df_sorted["is_profit"] != df_sorted["is_profit"].shift()).cumsum()
    win_streaks = df_sorted.groupby(streak)["is_profit"].sum()
    max_win_streak = win_streaks[win_streaks.index[win_streaks > 0]].max() if len(win_streaks) else 0
    max_loss_streak = (-df_sorted.groupby(streak)["is_loss"].sum()).max() if len(win_streaks) else 0
    
    # 盈亏比
    win_loss_ratio = avg_win / avg_loss if avg_loss > 0 else np.inf
    
    return {
        "name": name,
        "total_trades": total,
        "wins": wins,
        "losses": losses,
        "win_rate_pct": round(win_rate, 2),
        "total_pl": round(pl.sum(), 4),
        "avg_pl": round(pl.mean(), 4),
        "avg_win": round(avg_win, 4),
        "avg_loss": round(avg_loss, 4),
        "profit_factor": round(profit_factor, 2),
        "win_loss_ratio": round(win_loss_ratio, 2),
        "max_drawdown": round(max_drawdown, 4),
        "max_win_streak": int(max_win_streak),
        "max_loss_streak": int(max_loss_streak),
        "avg_hold_hours": round(df["hold_hours"].mean(), 2),
    }

# ==========================================
# 3. 逐Profile完整分析
# ==========================================

print("\n" + "=" * 80)
print("📊 一、各Profile 整体性能对比")
print("=" * 80)

metrics_list = []
for p in PROFILES:
    m = calc_metrics(all_dfs[p], p)
    metrics_list.append(m)

summary = pd.DataFrame(metrics_list).set_index("name")
print(summary.to_string())

# ==========================================
# 4. 盈亏归因 — 出场原因分析
# ==========================================

print("\n" + "=" * 80)
print("📊 二、出场原因分布与盈亏贡献")
print("=" * 80)

for p in PROFILES:
    df = all_dfs[p]
    exit_breakdown = df.groupby("exit_reason").agg(
        trades=("trade_id", "count"),
        pct_of_total=("trade_id", lambda x: f"{len(x)/len(df)*100:.1f}%"),
        total_pl=("realized_pl", lambda x: f"{x.sum():.4f}"),
        avg_pl=("realized_pl", lambda x: f"{x.mean():.4f}"),
        win_rate=("is_profit", lambda x: f"{x.mean()*100:.1f}%"),
    )
    print(f"\n--- {p} ---")
    print(exit_breakdown.to_string())

# ==========================================
# 5. 品种分析 — 谁赚谁亏
# ==========================================

print("\n" + "=" * 80)
print("📊 三、品种盈亏分析 (以Profile2为基准)")
print("=" * 80)

df_p2 = all_dfs["profile2"]
inst = df_p2.groupby("instrument").agg(
    trades=("trade_id", "count"),
    total_pl=("realized_pl", "sum"),
    avg_pl=("realized_pl", "mean"),
    win_rate=("is_profit", lambda x: f"{x.mean()*100:.1f}%"),
    avg_pips=("pips", "mean"),
).sort_values("total_pl", ascending=False)
print(inst.to_string())

# ==========================================
# 6. 时段分析 — 何时表现最好/最差
# ==========================================

print("\n" + "=" * 80)
print("📊 四、交易时段分析 (以Profile2为基准)")
print("=" * 80)

session = df_p2.groupby("session").agg(
    trades=("trade_id", "count"),
    total_pl=("realized_pl", "sum"),
    avg_pl=("realized_pl", lambda x: f"{x.mean():.4f}"),
    win_rate=("is_profit", lambda x: f"{x.mean()*100:.1f}%"),
).reindex(["Asia", "Europe", "NY/Overnight"])
print(session.to_string())

# ==========================================
# 7. 方向分析 — long vs short
# ==========================================

print("\n" + "=" * 80)
print("📊 五、多空方向分析 (以Profile2为基准)")
print("=" * 80)

direction = df_p2.groupby("direction").agg(
    trades=("trade_id", "count"),
    total_pl=("realized_pl", "sum"),
    avg_pl=("realized_pl", "mean"),
    win_rate=("is_profit", lambda x: f"{x.mean()*100:.1f}%"),
)
print(direction.to_string())

# ==========================================
# 8. 持有期分析
# ==========================================

print("\n" + "=" * 80)
print("📊 六、持仓时长 vs 盈亏 (以Profile2为基准)")
print("=" * 80)

df_p2["hold_bucket"] = pd.cut(df_p2["hold_hours"], bins=[0, 1, 4, 12, 24, 1000], 
                              labels=["<1h", "1-4h", "4-12h", "12-24h", ">24h"])
hold_analysis = df_p2.groupby("hold_bucket", observed=False).agg(
    trades=("trade_id", "count"),
    total_pl=("realized_pl", "sum"),
    avg_pl=("realized_pl", "mean"),
    win_rate=("is_profit", lambda x: f"{x.mean()*100:.1f}%"),
)
print(hold_analysis.to_string())

# ==========================================
# 9. 根因诊断与优化建议
# ==========================================

print("\n" + "=" * 80)
print("🔍 七、盈亏根因诊断与优化建议 — Profile2 基准")
print("=" * 80)

# 关键指标
total_p2 = len(df_p2)
tp_pl = df_p2[df_p2["exit_reason"]=="TP"]["realized_pl"].sum()
sl_pl = df_p2[df_p2["exit_reason"]=="SL"]["realized_pl"].sum()
active_pl = df_p2[df_p2["exit_reason"]=="ACTIVE"]["realized_pl"].sum()
tp_count = len(df_p2[df_p2["exit_reason"]=="TP"])
sl_count = len(df_p2[df_p2["exit_reason"]=="SL"])
tp_rate = tp_count / total_p2 * 100
sl_rate = sl_count / total_p2 * 100
avg_win_p2 = df_p2[df_p2["realized_pl"]>0]["realized_pl"].mean()
avg_loss_p2 = abs(df_p2[df_p2["realized_pl"]<0]["realized_pl"].mean())
wlr_p2 = avg_win_p2 / avg_loss_p2 if avg_loss_p2 > 0 else 0
profitable_insts = len(inst[inst["total_pl"] > 0])
total_insts = len(inst)

print(f"""
📌 当前状态
─────────────
总交易: {total_p2}笔  |  胜率: {summary.loc['profile2','win_rate_pct']}%  |  盈亏比: {summary.loc['profile2','profit_factor']}
TP出场: {tp_count}笔 ({tp_rate:.1f}%)  贡献: {tp_pl:+.4f}
SL出场: {sl_count}笔 ({sl_rate:.1f}%)  贡献: {sl_pl:+.4f}
主动退出: {total_p2 - tp_count - sl_count}笔  贡献: {active_pl:+.4f}
平均盈利: {avg_win_p2:.4f}  |  平均亏损: {avg_loss_p2:.4f}  |  盈亏比: {wlr_p2:.2f}
盈利品种: {profitable_insts}/{total_insts}  ({profitable_insts/total_insts*100:.0f}%)
""")

# 诊断规则
problems = []
opportunities = []

# 规则1: SL占比过高
if sl_rate > 45:
    problems.append(f"🔴 SL出场占比偏高({sl_rate:.1f}%) → 假信号多 / SL过近")
    problems.append("   → 建议: 放宽SL距离 或 提高入场置信门槛")
elif sl_rate > 35:
    problems.append(f"🟡 SL出场占比适中偏高({sl_rate:.1f}%) → 关注连续亏损时段")
else:
    opportunities.append(f"✅ SL控制良好({sl_rate:.1f}%)")

# 规则2: TP占比偏低
if tp_rate < 40:
    problems.append(f"🔴 TP出场偏少({tp_rate:.1f}%) → 目标过远 / 出场过早")
    problems.append("   → 建议: 适度降低TP比例 或 延长持有观察期")
elif tp_rate > 55:
    opportunities.append(f"✅ TP触发充分({tp_rate:.1f}%) — 趋势延续性良好")

# 规则3: 盈亏比
if wlr_p2 < 1.3:
    problems.append(f"🔴 盈亏比偏低({wlr_p2:.2f}) → 赚小钱亏大钱")
    problems.append("   → 建议: 优先扩大盈利端(TP)，其次缩小亏损端(SL)")
elif wlr_p2 >= 1.5:
    opportunities.append(f"✅ 盈亏比健康({wlr_p2:.2f})")

# 规则4: 品种集中度
top2_pl = inst["total_pl"].nlargest(2).sum()
total_pl_sum = inst["total_pl"].sum()
if abs(top2_pl) / abs(total_pl_sum) > 0.7:
    problems.append("🟡 盈利过度依赖少数品种 → 关注弱势品种或调整参数")

# 规则5: 时段差异
best_session = session["total_pl"].idxmax()
worst_session = session["total_pl"].idxmin()
best_session_pl = session.loc[best_session, "total_pl"]
worst_session_pl = session.loc[worst_session, "total_pl"]
if float(worst_session_pl) < -0.1 * float(best_session_pl):
    problems.append(f"🔴 {worst_session}时段持续亏损 → 建议降低此时段频率/暂停交易")
    opportunities.append(f"💡 {best_session}时段表现最佳 → 可适度放大手数/提高参与度")

# 规则6: 主动退出盈亏
if active_pl < 0:
    problems.append("🟡 主动/时间退出整体亏损 → 离场时机判断需优化")

print("📋 诊断结论")
print("─" * 60)
for p in problems:
    print(p)
print()
print("✨ 优化机会")
print("─" * 60)
for o in opportunities:
    print(o)

print("\n🎯 优先行动建议")
print("─" * 60)
print("  1) 先统计: 连续亏损集中在哪些品种/时段/市场状态")
print("  2) 单改: 只调整一个参数 → 重新跑P2 → 对比上表指标")
print("  3) 优先顺序: 先控亏损(SL/过滤) → 再放盈利(TP) → 最后优化时段/品种适配")
print("  4) 每次改完，本表全部指标自动重新计算，看整体变化而非单一数字")

# ==========================================
# 保存完整结果
# ==========================================
summary.to_csv(OUTPUT_DIR / "performance_summary.csv")
inst.to_csv(OUTPUT_DIR / "instrument_analysis.csv")
session.to_csv(OUTPUT_DIR / "session_analysis.csv")

# 保存完整交易明细
all_trades.to_parquet(OUTPUT_DIR / "all_trades.parquet", index=False)
all_trades.to_csv(OUTPUT_DIR / "all_trades.csv", index=False)

print(f"\n💾 结果已保存 → {OUTPUT_DIR}/")
print("  - performance_summary.csv   各Profile总览")
print("  - instrument_analysis.csv   品种盈亏明细")
print("  - session_analysis.csv      时段表现分析")
print("  - all_trades.parquet        完整交易明细")
