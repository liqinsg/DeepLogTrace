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

ov = summary["overall"]
exp = summary["expectancy"]["all"]
gap = summary["sizing_gap"]

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("赢面 TP/(TP+SL)", f"{ov['win_rate_pct']}%")
c2.metric("净盈亏", f"{ov['pl_total']:,.0f}")
c3.metric("期望/笔", f"{exp['expectancy_per_trade']:+.2f}")
c4.metric("盈亏比 PF", f"{exp['profit_factor']:.2f}")
c5.metric("平均盈/亏", f"{exp['avg_win']:.1f}/{exp['avg_loss']:.1f}", delta="小赚大亏", delta_color="inverse")
st.divider()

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
