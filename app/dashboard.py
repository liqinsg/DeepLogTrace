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

import altair as alt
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

# #2 勾稽硬校验：概览数字 ↔ 明细 ↔ 累计曲线终点；不一致则高优先告警（不静默）
_recon = dl.reconcile_dataset()
if not _recon["ok"]:
    _bad = "；".join(f"{n}（{d}）" for n, ok, d in _recon["checks"] if not ok)
    st.error(f"⚠️ HIGH-PRIORITY 数据勾稽失败：概览数字与明细/曲线不一致，请先运行 "
             f"`bash scripts/run_pipeline.sh` 重算。不一致项：{_bad}")

tab_ov, tab_inst, tab_sess, tab_mc, tab_rules, tab_sizing, tab_profile, tab_drift = st.tabs(
    ["① 概览", "② 品种盈亏", "③ 时段表现", "④ MC 置信度分层", "⑤ 规则结果", "⑥ 赢面×仓位",
     "⑦ Profile 对比", "⑧ 稳定性/漂移"]
)


# ── ① 概览 ────────────────────────────────────────────────────────────────
with tab_ov:
    st.subheader("总体口径（D2：TP/SL 闭合样本，P&L 单位 SGD）")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("明细总行数", f"{summary['total_rows']:,}")
    c2.metric("闭合笔数", f"{summary['closed_n']:,}",
              help="D2 闭合样本 = is_active==False 且 exit_reason ∈ {TP, SL}（计数可跨组累计，P&L 不可）")
    c3.metric("闭合胜率", f"{summary['win_rate_closed_pct']:.2f}%",
              help="闭合胜笔 / 闭合笔数（D2 口径）")
    c4.metric("ACTIVE 浮动 floating_pl", f"{summary['floating_pl']:,.2f}",
              help="浮动 P&L 单列、不计入合计与胜率分母（D2）")

    st.caption(
        "D2 口径：ACTIVE 浮动 P&L 不计入总 P&L 与胜率分母；live_101 与 live_small_001 为独立账户组，"
        "**P&L 禁止跨组相加**，故闭合 closed_pl 按组分别列出（下表与曲线亦分组），不提供跨组合计值。"
    )
    gcols = st.columns(max(len(summary["by_account_group"]), 1))
    for col, grp in zip(gcols, summary["by_account_group"]):
        col.metric(
            f"{grp['account_group']} closed_pl", f"{grp['closed_pl']:,.2f}",
            help=f"组内闭合 {grp['closed_n']} 笔 · 胜率 {grp['win_rate_pct']:.2f}% · {eligibility(grp['closed_n'])}档",
        )

    st.warning(
        f"样本量提示：全样本闭合 {summary['closed_n']:,} 笔（{eligibility(summary['closed_n'])}档）。"
        "按资格三档（n≥1000 可结论 / 300–999 有限参考 / <300 不结论），本页所有数字至多「有限参考」，"
        "不构成策略结论。"
    )

    st.subheader("各账户组分解")
    st.dataframe(pd.DataFrame(summary["by_account_group"]), use_container_width=True, hide_index=True)

    st.subheader("闭合 P&L 累计曲线（分账户组，禁止跨组相加）")
    st.caption("为**闭合 P&L 累计值**，非账户权益曲线（无起始资金/余额序列，见 F1-3 阻塞说明）；"
               "各账户组独立成线，**不跨组相加**。")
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


# ── ⑦ Profile 对比（#3，双层 profile × 账户组）─────────────────────────────
with tab_profile:
    st.subheader("4-Profile 对比（D2：profile × 账户组双层，禁止跨组相加）")
    ps = dl.load_profile_summary()
    if ps.empty:
        st.info("未找到 profile 对比产物：请运行 `bash scripts/run_pipeline.sh`（⑧g）。")
    else:
        st.caption("每行为一个 profile 在一个账户组内的闭合口径；profile2/profile4 横跨两组，"
                   "故按组拆分、**不跨组相加**。各 profile 组内闭合 n 均 <300 → 不结论档，仅描述性。")
        st.dataframe(ps, use_container_width=True, hide_index=True)

        curves = dl.load_profile_curves()
        if not curves.empty:
            profiles = sorted(curves["profile"].unique())
            ymin = min(0.0, float(curves["cum_closed_pl"].min()))
            ymax = max(0.0, float(curves["cum_closed_pl"].max()))
            xmin = curves["close_time"].min()
            xmax = curves["close_time"].max()

            st.markdown("**对齐累计闭合 P&L（4 张同级图：时间轴与纵轴一致；每张图按账户组分线）**")
            st.caption("纵轴固定区间便于横向比较；各线为该 (profile, 账户组) 的累计 closed_pl，不跨组相加。")
            grid = st.columns(2)
            for i, p in enumerate(profiles):
                sub = curves[curves["profile"] == p]
                ch = (
                    alt.Chart(sub)
                    .mark_line()
                    .encode(
                        x=alt.X("close_time:T", scale=alt.Scale(domain=[xmin, xmax]),
                                title="close_time (UTC)"),
                        y=alt.Y("cum_closed_pl:Q", scale=alt.Scale(domain=[ymin, ymax]),
                                title="累计 closed_pl (SGD)"),
                        color=alt.Color("account_group:N", title="账户组"),
                        tooltip=["profile", "account_group", "close_time:T", "cum_closed_pl:Q"],
                    )
                    .properties(title=str(p), height=200)
                )
                with grid[i % 2]:
                    st.altair_chart(ch, use_container_width=True)

            st.markdown("**归一化累计指数（起点 = 100）**")
            st.caption("指数 = 100 + 累计 closed_pl；为 closed_pl 的指数化偏移，**非收益率/权益曲线**"
                       "（无起始资金序列，见 F1-3 阻塞）；所有序列起点均为 100，仅供形态比较。")
            norm = curves.copy()
            norm["series"] = norm["profile"].astype(str) + "·" + norm["account_group"].astype(str)
            norm["index100"] = 100.0 + norm["cum_closed_pl"].astype(float)
            nch = (
                alt.Chart(norm)
                .mark_line()
                .encode(
                    x=alt.X("close_time:T", title="close_time (UTC)"),
                    y=alt.Y("index100:Q", title="指数（起点 100）"),
                    color=alt.Color("series:N", title="profile·账户组"),
                )
                .properties(height=260)
            )
            st.altair_chart(nch, use_container_width=True)

            tn = dl.load_profile_topn()
            st.markdown("**每个 profile × 账户组 的 Top3 / Bot3 品种（描述性）**")
            if tn.empty:
                st.info("无 Top3/Bot3 数据。")
            else:
                st.dataframe(tn, use_container_width=True, hide_index=True)
                st.caption("单品种 n 很小，仅为描述性记录，不构成品种优劣结论。")


# ── ⑧ 稳定性/漂移（#4，描述性 + 样本量门槛联动）────────────────────────────
with tab_drift:
    st.subheader("稳定性 / 漂移监控（描述性，样本量门槛联动）")
    st.caption("滚动 7d/30d 窗口样本常 <300，**不构成「性能稳定/漂移」结论**；"
               "divergence 标记仅为提示，需更多样本方可检验。")
    rm = dl.load_rolling_metrics()
    if rm.empty:
        st.info("未找到漂移产物：请运行 `bash scripts/run_pipeline.sh`（⑧h）。")
    else:
        for w in sorted(rm["window_days"].unique()):
            sub = rm[rm["window_days"] == w]
            st.markdown(f"**滚动 {int(w)} 天胜率（分账户组）**")
            wch = (
                alt.Chart(sub)
                .mark_line()
                .encode(
                    x=alt.X("date:T", title="date (UTC)"),
                    y=alt.Y("win_rate_pct:Q", title="滚动胜率 %"),
                    color=alt.Color("account_group:N", title="账户组"),
                    tooltip=["account_group", "date:T", "win_rate_pct:Q", "n:Q", "profit_factor:Q"],
                )
                .properties(height=220)
            )
            st.altair_chart(wch, use_container_width=True)
            st.markdown(f"**滚动 {int(w)} 天 profit factor（分账户组）**")
            pch = (
                alt.Chart(sub)
                .mark_line()
                .encode(
                    x=alt.X("date:T", title="date (UTC)"),
                    y=alt.Y("profit_factor:Q", title="滚动 PF"),
                    color=alt.Color("account_group:N", title="账户组"),
                )
                .properties(height=200)
            )
            st.altair_chart(pch, use_container_width=True)

        st.markdown("**滚动窗口样本量与资格（联动门槛）**")
        st.dataframe(
            rm.groupby(["account_group", "window_days"])
              .agg(n_min=("n", "min"), n_max=("n", "max"),
                   win_rate_min=("win_rate_pct", "min"), win_rate_max=("win_rate_pct", "max"))
              .reset_index(),
            use_container_width=True, hide_index=True,
        )

        wd = dl.load_window_distribution()
        st.markdown("**各时间窗口的赢/亏分布（描述性）**")
        if wd.empty:
            st.info("无窗口分布数据。")
        else:
            st.dataframe(wd, use_container_width=True, hide_index=True)

        fl = dl.load_drift_flags()
        st.markdown("**Divergence 标记（描述性，非统计结论）**")
        if fl.empty:
            st.info("无 divergence 标记。")
        else:
            st.dataframe(fl, use_container_width=True, hide_index=True)

