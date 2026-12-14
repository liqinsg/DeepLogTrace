"""
DeepLogTrace — Streamlit 看板（F4-1 / F4-4）

四个核心页签（F4-1）：概览（闭合 P&L 曲线 / 回撤）、品种盈亏、时段表现、MC 置信度分层；
第五页签「规则结果」（F4-4）只读展示 F3-3 ~ F3-6 产物，未就绪时显示占位说明；
末页签「赢面×仓位」保留原有分析面板（消耗 data/processed/win_sizing/）。

数据经由 app/data_loader.py（F4-2）读取，只读、无任何下单/写入操作。
运行:  streamlit run app/dashboard.py
"""

from __future__ import annotations

import json
import platform
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

APP_DIR = Path(__file__).resolve().parent
BASE_DIR = APP_DIR.parent
sys.path.insert(0, str(APP_DIR))
sys.path.insert(0, str(BASE_DIR / "scripts"))

import data_loader as dl  # noqa: E402

try:  # 资格三档单一来源（scripts/rules_common.py）
    from rules_common import eligibility  # noqa: E402
except Exception:  # 极端情况下回退，保证看板可启动
    def eligibility(n: int) -> str:
        return "可结论" if n >= 1000 else ("有限参考" if n >= 300 else "不结论")

WIN_SIZING_DIR = dl.WIN_SIZING_DIR

st.set_page_config(page_title="DeepLogTrace · FX×MC", page_icon="📊", layout="wide")

st.title("📊 DeepLogTrace · FX × MC 复盘工作台")
st.caption(
    f"实盘交易 × Monte Carlo 信号对齐 · 只读复盘 ｜ "
    f"平台：{platform.system()} {platform.machine()}"
)

summary = dl.dataset_summary()
if not summary.get("available"):
    st.error("未找到 `data/processed/ai_training_cnn/all_trades.parquet`。请先运行 `bash scripts/run_pipeline.sh`。")
    st.stop()

tab_ov, tab_inst, tab_sess, tab_mc, tab_rules, tab_sizing = st.tabs(
    ["① 概览", "② 品种盈亏", "③ 时段表现", "④ MC 置信度分层", "⑤ 规则结果", "⑥ 赢面×仓位"]
)


# ── ① 概览 ────────────────────────────────────────────────────────────────
with tab_ov:
    st.subheader("总体口径（D2：TP/SL 闭合样本，P&L 单位 SGD）")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("闭合笔数", f"{summary['closed_n']:,}")
    c2.metric("闭合胜率", f"{summary['win_rate_closed_pct']:.2f}%")
    c3.metric("闭合 closed_pl", f"{summary['closed_pl']:,.2f}")
    c4.metric("ACTIVE 浮动 floating_pl", f"{summary['floating_pl']:,.2f}",
              help="浮动 P&L 单列、不计入合计与胜率分母（D2）")
    c5.metric("明细总行数", f"{summary['total_rows']:,}")

    st.caption("口径：ACTIVE 浮动 P&L 不计入总 P&L 与胜率分母；live_101 与 live_small_001 规模差约三个数量级，P&L 不跨组相加。")

    st.subheader("各账户组分解")
    st.dataframe(pd.DataFrame(summary["by_account_group"]), use_container_width=True, hide_index=True)

    st.subheader("闭合 P&L 累计曲线（分账户组）")
    st.caption("为**闭合 P&L 累计值**，非账户权益曲线（无起始资金/余额序列，见 F1-3 阻塞说明）。")
    cum = {}
    dd = {}
    for g in dl.ACCOUNT_GROUPS:
        eq = dl.equity_curve(g)
        if eq.empty:
            continue
        # close_time 可能重复（同一时刻多笔闭合），按时间聚合取末值使索引唯一
        agg = (eq.groupby("close_time", as_index=True)
                 .agg(cum_closed_pl=("cum_closed_pl", "last"),
                      drawdown=("drawdown", "last")))
        cum[g] = agg["cum_closed_pl"]
        dd[g] = agg["drawdown"]
    if cum:
        st.line_chart(pd.DataFrame(cum), height=280)
        st.caption("运行回撤（累计曲线峰谷差）")
        st.line_chart(pd.DataFrame(dd), height=220)
    else:
        st.info("无闭合样本，无法绘制曲线。")


# ── ② 品种盈亏 ────────────────────────────────────────────────────────────
with tab_inst:
    st.subheader("品种盈亏（闭合口径）")
    inst = dl.by_instrument()
    if inst.empty:
        st.info("无品种数据。")
    else:
        st.bar_chart(inst, x="instrument", y="total_pl", height=320)
        st.dataframe(inst, use_container_width=True, hide_index=True)


# ── ③ 时段表现 ────────────────────────────────────────────────────────────
with tab_sess:
    st.subheader("时段表现（Asia / Europe / NY）")
    sess = dl.load_session_analysis()
    if sess.empty:
        st.info("无时段数据。")
    else:
        st.bar_chart(sess, x="session", y="total_pl", height=320)
        st.dataframe(sess, use_container_width=True, hide_index=True)


# ── ④ MC 置信度分层 ───────────────────────────────────────────────────────
with tab_mc:
    st.subheader("MC 置信度分层 × 闭合胜率 / P&L")
    rep = dl.load_alignment_report()
    if rep.empty:
        st.info("未找到对齐明细 `mc_trade_full_report.csv`。")
    else:
        closed = rep[(rep["is_active"] == False) & rep["exit_reason"].isin(["TP", "SL"])].copy()  # noqa: E712
        if closed.empty:
            st.info("对齐明细中无闭合样本。")
        else:
            agg = closed.groupby("confidence_band").agg(
                n=("win", "size"), wins=("win", "sum"), closed_pl=("closed_pl", "sum"),
            ).reset_index()
            agg["win_rate_pct"] = (agg["wins"] / agg["n"] * 100).round(2)
            agg["closed_pl"] = agg["closed_pl"].round(2)
            agg["资格"] = agg["n"].apply(eligibility)
            order = ["HIGH", "MEDIUM", "LOW", "VERY_LOW", "NO_DATA"]
            agg["_o"] = agg["confidence_band"].apply(lambda x: order.index(x) if x in order else 99)
            agg = agg.sort_values("_o").drop(columns="_o").reset_index(drop=True)

            st.bar_chart(agg, x="confidence_band", y="win_rate_pct", height=300)
            st.dataframe(agg, use_container_width=True, hide_index=True)

            st.markdown("**高置信（≥0.55）过滤对比**")
            hc = closed[closed["high_confidence"] == True]  # noqa: E712
            a, b, c = st.columns(3)
            a.metric("高置信子集 n", f"{len(hc):,}", help="样本资格：" + eligibility(len(hc)))
            b.metric("高置信胜率", f"{hc['win'].mean() * 100:.2f}%" if len(hc) else "—")
            c.metric("高置信 closed_pl", f"{hc['closed_pl'].sum():,.2f}")


# ── ⑤ 规则结果（F4-4，只读）───────────────────────────────────────────────
with tab_rules:
    st.subheader("风控规则对比结果（F3-3 ~ F3-6 产物，只读）")
    names = dl.list_rules()
    if not names:
        st.info("规则产物未就绪：请运行 `bash scripts/run_pipeline.sh`（⑧a~⑧f）后再查看。")
    else:
        st.caption("以下为历史闭合样本的规则对比与样本内外切分结果，仅供复盘，无任何下单入口。")
        pick = st.selectbox("选择规则表", names)
        tbl = dl.load_rule_table(pick)
        st.dataframe(tbl, use_container_width=True, hide_index=True)
        if pick == "样本内外切分验证":
            st.caption("过拟合标注：样本外子集 n<60 不下判定；未标注 ≠ 推荐采纳。")


# ── ⑥ 赢面×仓位（保留原有分析面板）────────────────────────────────────────
with tab_sizing:
    if not (WIN_SIZING_DIR / "summary.json").exists():
        st.info("未找到 `data/processed/win_sizing/` 产物。请先运行 `python scripts/analyze_win_sizing.py`。")
    else:
        summary_ws = json.loads((WIN_SIZING_DIR / "summary.json").read_text(encoding="utf-8"))
        trades = pd.read_csv(WIN_SIZING_DIR / "trades_enriched.csv")
        resolved = trades[trades["resolved"]].copy()

        st.subheader("① 仓位管理诊断")
        gap = summary_ws["sizing_gap"]
        ov = summary_ws["overall"]
        exp = summary_ws["expectancy"]["all"]
        st.caption(f"全样本：赢面 {ov['win_rate_pct']}% ｜ 净盈亏 {ov['pl_total']:,.0f} ｜ "
                   f"期望/笔 {exp['expectancy_per_trade']:+.2f} ｜ PF {exp['profit_factor']:.2f}")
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
        tabs_map = {
            "币种": ("instrument", "by_pair"),
            "星期": ("dow", "by_dow"),
            "时段": ("session", "by_session"),
            "UTC 小时": ("hour_utc", "by_hour_utc"),
            "MC 波动率": ("mc_vol_bucket", "by_mc_vol"),
            "MC 对齐概率": ("mc_prob_bucket", "by_mc_prob"),
            "MC Regime": ("mc_regime", "by_mc_regime"),
            "Profile": ("profile", "by_profile"),
        }
        labels = st.tabs(list(tabs_map.keys()))
        for t, (label, key) in zip(labels, tabs_map.values()):
            with t:
                df = pd.DataFrame(summary_ws["cuts"].get(key, []))
                if df.empty:
                    st.info("无数据")
                    continue
                st.bar_chart(df.set_index(label)["win_rate_pct"], height=300)
                st.dataframe(df, use_container_width=True, hide_index=True)

        st.subheader("③ 纪律回测（PRIOR 待审批）")
        st.dataframe(pd.DataFrame(summary_ws["filter_backtest"]), use_container_width=True, hide_index=True)

        st.subheader("④ 交易明细")
        st.dataframe(trades, use_container_width=True, height=360)
