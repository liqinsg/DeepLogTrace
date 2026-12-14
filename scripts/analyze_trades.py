import pandas as pd
import numpy as np
import sys
from pathlib import Path
from datetime import datetime

# 从集中配置导入数据源路径
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config.data_paths import AI_DAILY_RESULTS_DIR  # noqa: E402

# ==========================================
# 配置
# ==========================================
DATA_DIR = AI_DAILY_RESULTS_DIR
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
    
    # 衍生字段
    data["open_time"] = pd.to_datetime(data["open_time"], errors="coerce")
    data["close_time"] = pd.to_datetime(data["close_time"], errors="coerce")
    data["date"] = data["open_time"].dt.date
    data["hour_open"] = data["open_time"].dt.hour
    data["hold_hours"] = (data["close_time"] - data["open_time"]).dt.total_seconds() / 3600
    data["is_profit"] = data["realized_pl"] > 0
    data["is_loss"] = data["realized_pl"] < 0
    data["day_of_week"] = data["open_time"].dt.day_name()

    # ── D2 正式口径（2026-12-14 用户确认）─────────────────────────
    # 账户分组：101 前缀 = 标准仓 live_101（units≈10,000）；
    #          001 前缀 = 小额真仓 live_small_001（units=4，真金白银小仓位，非模拟/shadow）；
    #          其余前缀 = ungrouped（校验器告警，禁止静默并入合计）。
    def account_group(a):
        a = str(a)
        if a.startswith("101"):
            return "live_101"
        if a.startswith("001"):
            return "live_small_001"
        return "ungrouped"
    data["account_group"] = data["account"].apply(account_group)

    # ACTIVE 浮动口径：离线分析平台不把浮动 P&L 计入总 P&L 与胜率分母；
    # closed_pl 仅 TP/SL 闭合行计值，floating_pl 仅 ACTIVE 行计值。
    data["is_active"] = data["exit_reason"].eq("ACTIVE")
    data["closed_pl"] = np.where(~data["is_active"], data["realized_pl"], 0.0)
    data["floating_pl"] = np.where(data["is_active"], data["realized_pl"], 0.0)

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
    """双口径性能指标（D2 2026-12-14 确认）。

    正式口径（风控/汇总主列）：仅 TP/SL 闭合交易。
      - total_pl_closed / win_rate_closed / profit_factor_closed / max_drawdown_closed
    参考口径（描述性单列，不并入闭合合计）：
      - active_floating_pl：ACTIVE 浮动合计；total_pl_incl_floating：含浮动参考总额
    P&L 单位：账户记账货币 SGD（用户确认：OANDA 1 unit ≈ 1 SGD；101 组 units≈10,000，
    001 组 units=4，两组规模不同，P&L 禁止直接相加比较）。
    """
    if len(df) == 0:
        return {}

    closed = df[df["exit_reason"].isin(["TP", "SL"])].copy()
    active = df[df["exit_reason"].eq("ACTIVE")]
    total = len(df)
    closed_n, active_n = len(closed), len(active)

    cpl = closed["realized_pl"]
    wins = int((cpl > 0).sum())
    losses = int((cpl < 0).sum())
    win_rate_closed = wins / closed_n * 100 if closed_n > 0 else 0

    gross_win = cpl[cpl > 0].sum()
    gross_loss_abs = abs(cpl[cpl < 0].sum())
    profit_factor = round(gross_win / gross_loss_abs, 2) if gross_loss_abs > 0 else np.inf
    avg_win = cpl[cpl > 0].mean() if (cpl > 0).any() else 0
    avg_loss = abs(cpl[cpl < 0].mean()) if (cpl < 0).any() else 0
    win_loss_ratio = round(avg_win / avg_loss, 2) if avg_loss > 0 else np.inf

    # 回撤口径：① 闭合口径金额（正式）；② 含浮动参考金额（描述性）；
    # ③ 回撤占闭合毛利比例（近似百分比；无起始权益资金曲线，非账户权益百分比，
    #    待资金曲线接入后替换为权益回撤百分比，见计划 F1-3）。
    cs = closed.sort_values("open_time")["realized_pl"].cumsum()
    max_drawdown_closed = float((cs.cummax() - cs).max()) if closed_n else 0.0
    all_s = df.sort_values("open_time")["realized_pl"].cumsum()
    max_drawdown_incl_floating = float((all_s.cummax() - all_s).max())
    dd_pct_of_gross_profit = round(max_drawdown_closed / gross_win * 100, 2) if gross_win > 0 else 0.0

    # 连胜 / 连败（闭合样本按 open_time 升序；pl==0 断开序列）
    c_sorted = closed.sort_values("open_time").reset_index(drop=True)
    max_win_streak = max_loss_streak = cur_win = cur_loss = 0
    for p in c_sorted["realized_pl"]:
        if p > 0:
            cur_win += 1; cur_loss = 0
            max_win_streak = max(max_win_streak, cur_win)
        elif p < 0:
            cur_loss += 1; cur_win = 0
            max_loss_streak = max(max_loss_streak, cur_loss)
        else:
            cur_win = cur_loss = 0

    floating_pl = float(active["realized_pl"].sum())

    return {
        "name": name,
        "total_trades": total,
        "closed_trades": closed_n,
        "active_trades": active_n,
        "closed_wins": wins,
        "closed_losses": losses,
        "win_rate_closed_pct": round(win_rate_closed, 2),
        "total_pl_closed": round(cpl.sum(), 4),
        "active_floating_pl": round(floating_pl, 4),
        "total_pl_incl_floating": round(df["realized_pl"].sum(), 4),
        "avg_win_closed": round(avg_win, 4),
        "avg_loss_closed": round(avg_loss, 4),
        "profit_factor_closed": profit_factor,
        "win_loss_ratio": win_loss_ratio,
        "max_drawdown_closed": round(max_drawdown_closed, 4),
        "max_drawdown_incl_floating": round(max_drawdown_incl_floating, 4),
        "dd_pct_of_gross_profit": dd_pct_of_gross_profit,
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
active_n_p2 = total_p2 - tp_count - sl_count
tp_rate = tp_count / total_p2 * 100
sl_rate = sl_count / total_p2 * 100
closed_p2 = df_p2[df_p2["exit_reason"].isin(["TP", "SL"])]
avg_win_p2 = closed_p2[closed_p2["realized_pl"]>0]["realized_pl"].mean()
avg_loss_p2 = abs(closed_p2[closed_p2["realized_pl"]<0]["realized_pl"].mean())
wlr_p2 = avg_win_p2 / avg_loss_p2 if avg_loss_p2 > 0 else 0
profitable_insts = len(inst[inst["total_pl"] > 0])
total_insts = len(inst)

print(f"""
📌 当前状态
─────────────
总交易: {total_p2}笔（闭合 {tp_count + sl_count} / ACTIVE {active_n_p2}） | 闭合胜率: {summary.loc['profile2','win_rate_closed_pct']}%  | 闭合盈亏比PF: {summary.loc['profile2','profit_factor_closed']}
TP出场: {tp_count}笔 ({tp_rate:.1f}%) 贡献(闭合): {tp_pl:+.4f}
SL出场: {sl_count}笔 ({sl_rate:.1f}%) 贡献(闭合): {sl_pl:+.4f}
ACTIVE浮动: {active_n_p2}笔 浮动P&L(单列,不计入合计): {active_pl:+.4f}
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

# 规则6: ACTIVE 浮动盈亏（描述性，不计入闭合合计）
if active_pl < 0:
    problems.append("🟡 ACTIVE 持仓浮动为负 → 关注未平仓单的离场时机（浮动口径，不进闭合合计）")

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

# 账户分组汇总（F1-2：live_101 与 live_small_001 规模不同，P&L 禁止跨组直接相加）
group_rows = []
for gname, gdf in all_trades.groupby("account_group"):
    m = calc_metrics(gdf, gname)
    m["median_units"] = round(float(gdf["units"].median()), 2)
    group_rows.append(m)
group_summary = pd.DataFrame(group_rows).set_index("name")
group_summary.to_csv(OUTPUT_DIR / "account_group_summary.csv")

# 保存完整交易明细（含 account_group / is_active / closed_pl / floating_pl）
all_trades.to_parquet(OUTPUT_DIR / "all_trades.parquet", index=False)
all_trades.to_csv(OUTPUT_DIR / "all_trades.csv", index=False)

print(f"\n💾 结果已保存 → {OUTPUT_DIR}/")
print("  - performance_summary.csv    各Profile总览（闭合口径为主，浮动单列）")
print("  - account_group_summary.csv   账户分组汇总（两组规模不同，不可直接相加）")
print("  - instrument_analysis.csv     品种盈亏明细")
print("  - session_analysis.csv        时段表现分析")
print("  - all_trades.parquet          完整交易明细（含 account_group/is_active/closed_pl/floating_pl）")

print("\n⚠️ 口径声明（D2 2026-12-14）：")
print("   · realized_pl 单位为账户记账货币 SGD（OANDA 1 unit ≈ 1 SGD）；")
print("   · 正式汇总以 TP/SL 闭合口径为准；ACTIVE 浮动 P&L 单列，不计入总 P&L 与胜率分母；")
print("   · live_101（units≈10,000）与 live_small_001（units=4，真金小额仓）规模不同，P&L 不跨组相加。")
