"""
DeepLogTrace — Streamlit Dashboard
赢面 × 仓位管理 可视化

消耗 data/processed/win_sizing/ 的产物（由 scripts/analyze_win_sizing.py 生成）。
运行:  streamlit run app/dashboard.py
"""

from __future__ import annotations

import json
import platform
from pathlib import Path

import pandas as pd
import streamlit as st

BASE_DIR = Path(__file__).resolve().parent.parent
IN_DIR = BASE_DIR / "data" / "processed" / "win_sizing"

st.set_page_config(page_title="DeepLogTrace · 赢面×仓位", page_icon="📊", layout="wide")

st.title("📊 赢面 × 仓位管理 · 分析面板")
st.caption(f"归属项目：ai_training_cnn（只读复盘） ｜ 平台：{platform.system()} {platform.machine()}")


@st.cache_data(show_spinner=False)
def load_all():
    if not (IN_DIR / "summary.json").exists():
        return None, None
    summary = json.loads((IN_DIR / "summary.json").read_text(encoding="utf-8"))
    trades = pd.read_csv(IN_DIR / "trades_enriched.csv")
    return summary, trades


summary, trades = load_all()
if summary is None:
    st.warning("未找到分析产物。请先运行：`python scripts/analyze_win_sizing.py`")
    st.stop()

resolved = trades[trades["resolved"]].copy()

# ── 侧边栏：交互筛选 ────────────────────────────────────────────────────────
st.sidebar.header("筛选")


def _multi(label, col):
    opts = sorted(resolved[col].dropna().unique().tolist())
    return st.sidebar.multiselect(label, opts, default=opts)


f_pair = _multi("币种", "instrument")
f_dow = _multi("星期", "dow")
f_sess = _multi("时段", "session")
f_vol = _multi("MC 波动率", "mc_vol_bucket")
f_prof = _multi("Profile", "profile")
f_acct = _multi("账户", "acct_type")

f = resolved[
    resolved["instrument"].isin(f_pair)
    & resolved["dow"].isin(f_dow)
    & resolved["session"].isin(f_sess)
    & resolved["mc_vol_bucket"].astype(str).isin([str(x) for x in f_vol])
    & resolved["profile"].isin(f_prof)
    & resolved["acct_type"].isin(f_acct)
]

st.markdown("### ⚡ 交互结果（随左侧筛选实时重算）")
n = len(f)
tp = int(f["is_tp"].sum())
wr = tp / n * 100 if n else 0.0
pl = float(f["realized_pl"].sum())
wins = f.loc[f["realized_pl"] > 0, "realized_pl"].sum()
losses = f.loc[f["realized_pl"] < 0, "realized_pl"].sum()
pf = float(wins / abs(losses)) if losses else float("inf")
exp_t = float(f["realized_pl"].mean()) if n else 0.0

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("筛选后赢面", f"{wr:.1f}%")
c2.metric("筛选后笔数", n)
c3.metric("期望/笔", f"{exp_t:+.2f}")
c4.metric("盈亏比 PF", f"{pf:.2f}" if pf != float("inf") else "∞")
c5.metric("基准净盈亏", f"{pl:,.0f}")

# ── 赢面梯度仓位：反事实 ────────────────────────────────────────────────────
tiers = summary["cuts"].get("by_pair", [])
pair_wr = {r["instrument"]: r["win_rate_pct"] for r in tiers}


def tier_of(pair):
    w = pair_wr.get(pair, 60)
    return "A" if w >= 75 else "B" if w >= 65 else "C" if w >= 55 else "D"


st.markdown("#### 赢面梯度仓位乘数（反事实重算）")
m1, m2, m3, m4 = st.columns(4)
mA = m1.number_input("A 档 (赢面≥75%)", 0.0, 5.0, 1.5, 0.1)
mB = m2.number_input("B 档 (65-75%)", 0.0, 5.0, 1.0, 0.1)
mC = m3.number_input("C 档 (55-65%)", 0.0, 5.0, 0.75, 0.1)
mD = m4.number_input("D 档 (<55%)", 0.0, 5.0, 0.5, 0.1)
MULT = {"A": mA, "B": mB, "C": mC, "D": mD}
spl = float((f["realized_pl"] * f["instrument"].map(lambda p: MULT[tier_of(p)])).sum())
st.metric("梯度仓位净盈亏", f"{spl:,.0f}", delta=f"{spl - pl:,.0f}")
st.caption("说明：按各币种赢面档位乘数线性缩放每笔盈亏（近似，未含费用）。")

st.divider()
ov = summary["overall"]
exp = summary["expectancy"]["all"]
gap = summary["sizing_gap"]
st.caption(f"全样本：赢面 {ov['win_rate_pct']}% ｜ 净盈亏 {ov['pl_total']:,.0f} ｜ "
           f"期望/笔 {exp['expectancy_per_trade']:+.2f} ｜ PF {exp['profit_factor']:.2f} ｜ "
           f"平均盈/亏 {exp['avg_win']:.1f}/{exp['avg_loss']:.1f}")

st.subheader("① 仓位管理诊断")
a, b = st.columns(2)
with a:
    sizing = pd.DataFrame({"结果": ["TP 命中", "SL 止损"],
                           "平均 units": [gap["units_tp_mean"], gap["units_sl_mean"]]})
    st.bar_chart(sizing, x="结果", y="平均 units", height=260)
with b:
    st.markdown(
        f"""
- E[units|TP] − E[units|SL] = **{gap['gap_tp_minus_sl']:.0f}**（比值 {gap['ratio_tp_over_sl']:.2f}）
- corr(units, MC对齐概率) = **{gap['corr_units_aligned_prob']:.3f}**
- corr(units, 赢面) = {gap['corr_units_winrate']:.3f}
- corr(units, SL距离) = {gap['corr_units_sl_dist']:.3f}
""")
    st.error("仓位与赢面背离：越有把握的入场仓位反而越小 → 未达成“SL 小仓、TP 大仓”。")

st.subheader("② 赢面切面")
tabs = {
    "币种": ("instrument", "by_pair"),
    "星期": ("dow", "by_dow"),
    "时段": ("session", "by_session"),
    "UTC 小时": ("hour_utc", "by_hour_utc"),
    "MC 波动率": ("mc_vol_bucket", "by_mc_vol"),
    "MC 对齐概率": ("mc_prob_bucket", "by_mc_prob"),
    "MC Regime": ("mc_regime", "by_mc_regime"),
    "Profile": ("profile", "by_profile"),
}
labels = st.tabs(list(tabs.keys()))
for tab, (label, key) in zip(labels, tabs.values()):
    with tab:
        df = pd.DataFrame(summary["cuts"].get(key, []))
        if df.empty:
            st.info("无数据")
            continue
        lk = label
        st.bar_chart(df.set_index(lk)["win_rate_pct"], height=300)
        st.dataframe(df, use_container_width=True, hide_index=True)

st.subheader("③ 纪律回测（PRIOR 待审批）")
fbt = pd.DataFrame(summary["filter_backtest"])
st.dataframe(fbt, use_container_width=True, hide_index=True)

st.subheader("④ 交易明细")
st.dataframe(trades, use_container_width=True, height=360)
