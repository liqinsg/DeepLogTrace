#!/usr/bin/env python3
"""
DeepLogTrace — 赢面/仓位 可视化面板生成器
=========================================
读取 data/processed/win_sizing/ 的产物，渲染**单文件、可离线交互**的 HTML 面板。
- 静态诊断区：KPI / 仓位诊断 / 赢面切面 / 纪律回测 / 几何 / 建议
- ⚡ 交互筛选台：勾选币种/星期/时段/波动率等，实时重算 赢面 / PF / 期望，
  并可用「赢面梯度仓位乘数」实时反事实重算净值。

无外部依赖（无 CDN / 无框架），Mac 上双击即可打开。
输出: reports/win_sizing_dashboard.html
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
IN_DIR = BASE_DIR / "data" / "processed" / "win_sizing"
OUT = BASE_DIR / "reports" / "win_sizing_dashboard.html"


def load():
    if not (IN_DIR / "summary.json").exists():
        raise SystemExit(
            f"❌ 未找到分析产物: {IN_DIR / 'summary.json'}\n"
            "   请先运行:  python scripts/analyze_win_sizing.py\n"
            "   再运行:    python scripts/build_dashboard.py")
    s = json.loads((IN_DIR / "summary.json").read_text(encoding="utf-8"))
    trades = pd.read_csv(IN_DIR / "trades_enriched.csv")
    return s, trades


def _j(obj) -> str:
    """安全嵌入 <script> 的 JSON。"""
    return json.dumps(obj, ensure_ascii=False, default=str).replace("</", "<\\/")


def pair_tiers(trades: pd.DataFrame) -> dict:
    """按赢面（TP 命中率）给币种分 A/B/C/D 档（数据驱动，PRIOR）。"""
    res = trades[trades["resolved"]]
    wr = res.groupby("instrument").agg(n=("is_tp", "size"), tp=("is_tp", "sum"))
    wr["wr"] = wr["tp"] / wr["n"] * 100
    tiers = {}
    for pair, r in wr.iterrows():
        if r["n"] < 5:
            tiers[pair] = "C"
        elif r["wr"] >= 75:
            tiers[pair] = "A"
        elif r["wr"] >= 65:
            tiers[pair] = "B"
        elif r["wr"] >= 55:
            tiers[pair] = "C"
        else:
            tiers[pair] = "D"
    return tiers


def bars(rows, label_key, value_key, n_key, unit="%", maxv=None, warn_below=None):
    if not rows:
        return "<p class='muted'>无数据</p>"
    vals = [float(r[value_key]) for r in rows if r.get(value_key) is not None]
    if not vals:
        return "<p class='muted'>无数据</p>"
    mx = maxv if maxv else max(vals + [1.0])
    out = ["<div class='bars'>"]
    for r in rows:
        v = float(r[value_key])
        n = r.get(n_key, "")
        w = max(1.0, min(100.0, v / mx * 100))
        cls = "bar"
        if warn_below is not None and v < warn_below:
            cls += " bar-warn"
        out.append(
            f"<div class='bar-row'><div class='bar-label' title='{r[label_key]}'>{r[label_key]}</div>"
            f"<div class='bar-track'><div class='{cls}' style='width:{w:.1f}%'></div></div>"
            f"<div class='bar-val'>{v:.1f}{unit}</div>"
            f"<div class='bar-n'>n={n}</div></div>")
    out.append("</div>")
    return "".join(out)


def table(rows, cols, headers):
    if not rows:
        return "<p class='muted'>无数据</p>"
    head = "".join(f"<th>{h}</th>" for h in headers)
    body = []
    for r in rows:
        tds = []
        for c in cols:
            v = r.get(c, "")
            if isinstance(v, float):
                v = f"{v:,.2f}"
            tds.append(f"<td>{v}</td>")
        body.append("<tr>" + "".join(tds) + "</tr>")
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table>"


def kpi(label, value, sub="", tone=""):
    return (f"<div class='kpi {tone}'><div class='kpi-val'>{value}</div>"
            f"<div class='kpi-label'>{label}</div><div class='kpi-sub'>{sub}</div></div>")


# ── 交互区数据压缩 ──────────────────────────────────────────────────────────
def compact(trades: pd.DataFrame, tiers: dict) -> list:
    recs = []
    for _, r in trades.iterrows():
        recs.append({
            "p": r["instrument"], "d": r["dow"], "s": r["session"],
            "v": r["mc_vol_bucket"] if pd.notna(r.get("mc_vol_bucket")) else "NA",
            "pr": r["mc_prob_bucket"] if pd.notna(r.get("mc_prob_bucket")) else "NA",
            "rg": r["mc_regime"] if pd.notna(r.get("mc_regime")) else "NA",
            "pf": r["profile"], "at": r["acct_type"],
            "r": r["exit_reason"], "pl": round(float(r["realized_pl"]), 2),
            "tp": 1 if r["is_tp"] else 0,
            "t": tiers.get(r["instrument"], "C"),
        })
    return recs


def main():
    s, trades = load()
    tiers = pair_tiers(trades)
    ov = s["overall"]
    exp = s["expectancy"]
    gap = s["sizing_gap"]
    cfs = s["counterfactual"]
    cuts = s["cuts"]
    fbt = s["filter_backtest"]
    geom = s["geometry"]

    data = compact(trades, tiers)
    # 各筛选项的可选值（保持稳定顺序）
    def uniq(key):
        seen, out = set(), []
        for r in data:
            if r[key] not in seen:
                seen.add(r[key]); out.append(r[key])
        return out
    facets = {
        "p": {"label": "币种", "values": uniq("p")},
        "d": {"label": "星期", "values": ["Monday", "Tuesday", "Wednesday", "Thursday",
                                          "Friday", "Saturday", "Sunday"]},
        "s": {"label": "时段", "values": uniq("s")},
        "v": {"label": "MC波动率", "values": uniq("v")},
        "pr": {"label": "MC对齐概率", "values": uniq("pr")},
        "pf": {"label": "Profile", "values": uniq("pf")},
        "at": {"label": "账户", "values": uniq("at")},
    }

    html = []
    html.append("""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>赢面 × 仓位管理 · 交互分析面板</title>
<style>
:root{--bg:#0f1420;--card:#1a2233;--card2:#212b40;--fg:#e8edf6;--muted:#8a97b0;
--accent:#4da3ff;--good:#39d98a;--bad:#ff6b6b;--warn:#ffb454;--line:#2b364d;}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);
font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;
font-size:14px;line-height:1.5}
.wrap{max-width:1180px;margin:0 auto;padding:28px 20px 60px}
h1{font-size:22px;margin:0 0 4px}h2{font-size:16px;margin:34px 0 12px;color:var(--accent);
border-left:3px solid var(--accent);padding-left:10px}
.sub{color:var(--muted);font-size:13px;margin-bottom:20px}
.grid{display:grid;gap:14px}
.kpis{grid-template-columns:repeat(auto-fit,minmax(150px,1fr))}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px}
.kpi-val{font-size:24px;font-weight:700}.kpi-label{color:var(--muted);font-size:12px;margin-top:2px}
.kpi-sub{color:var(--muted);font-size:11px;margin-top:6px}
.kpi.good .kpi-val{color:var(--good)}.kpi.bad .kpi-val{color:var(--bad)}.kpi.warn .kpi-val{color:var(--warn)}
.two{grid-template-columns:1fr 1fr}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px}
.card h3{margin:0 0 12px;font-size:14px;color:var(--fg)}
.bars{display:flex;flex-direction:column;gap:7px}
.bar-row{display:grid;grid-template-columns:120px 1fr 64px 56px;align-items:center;gap:8px}
.bar-label{font-size:12px;color:var(--fg);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.bar-track{background:#0c111b;border-radius:5px;height:16px;overflow:hidden}
.bar{height:100%;background:linear-gradient(90deg,#2f6fd0,#4da3ff);border-radius:5px}
.bar-warn{background:linear-gradient(90deg,#a33,#ff6b6b)}
.bar-val{font-size:12px;text-align:right;font-variant-numeric:tabular-nums}
.bar-n{font-size:11px;color:var(--muted);text-align:right}
table{width:100%;border-collapse:collapse;font-size:12.5px;font-variant-numeric:tabular-nums}
th,td{text-align:right;padding:7px 9px;border-bottom:1px solid var(--line)}
th{color:var(--muted);font-weight:600}td:first-child,th:first-child{text-align:left}
tbody tr:hover{background:var(--card2)}
.note{background:#241a1a;border:1px solid #5a2b2b;border-radius:10px;padding:14px 16px;margin:10px 0}
.note.ok{background:#12241b;border-color:#245a3b}
.note.warn{background:#241f12;border-color:#5a4a24}
.note b{color:var(--warn)}
.muted{color:var(--muted)}
.tabs{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px}
.tab{background:var(--card2);border:1px solid var(--line);color:var(--muted);border-radius:8px;
padding:6px 12px;cursor:pointer;font-size:12px}
.tab.active{background:var(--accent);color:#06121f;border-color:var(--accent);font-weight:600}
.panel{display:none}.panel.active{display:block}
code{background:#0c111b;padding:1px 6px;border-radius:5px;font-size:12px}
/* 交互筛选台 */
.fgroup{margin-bottom:12px}
.fgt{font-size:12px;color:var(--muted);margin-bottom:6px}
.chips{display:flex;flex-wrap:wrap;gap:6px}
.chip{border:1px solid var(--line);background:#0c111b;color:var(--muted);border-radius:16px;
padding:3px 11px;font-size:12px;cursor:pointer;user-select:none;transition:.12s}
.chip.on{background:var(--accent);color:#06121f;border-color:var(--accent);font-weight:600}
.chip:hover{border-color:var(--accent)}
.toolbar{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-top:6px}
.btn{background:var(--card2);border:1px solid var(--line);color:var(--fg);border-radius:8px;
padding:5px 12px;font-size:12px;cursor:pointer}
.btn:hover{border-color:var(--accent)}
.mult{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin-top:8px}
.mult label{font-size:12px;color:var(--muted);display:flex;align-items:center;gap:5px}
.mult input{width:58px;background:#0c111b;border:1px solid var(--line);color:var(--fg);
border-radius:6px;padding:4px 6px;font-size:12px}
.live-kpis .kpi-val{font-size:20px}
.tierA{color:var(--good)}.tierB{color:#7fd6a0}.tierC{color:var(--warn)}.tierD{color:var(--bad)}
</style></head><body><div class="wrap">""")

    html.append("<h1>赢面 × 仓位管理 · 交互分析面板</h1>")
    html.append(f"<div class='sub'>样本窗口 <b>{ov['date_min']} → {ov['date_max']}</b> ｜ "
                f"项目 <code>ai_training_cnn</code> ｜ 只读复盘 ｜ "
                f"生成 {s['generated_at'][:19]}Z</div>")
    html.append("<div class='grid kpis'>")
    html.append(kpi("赢面 TP/(TP+SL)", f"{ov['win_rate_pct']}%",
                    f"TP {ov['n_tp']} / SL {ov['n_sl']} / ACTIVE {ov['n_active']}", "good"))
    html.append(kpi("净盈亏", f"{ov['pl_total']:,.0f}", "USD（未含费用）", "good"))
    html.append(kpi("期望/笔", f"{exp['all']['expectancy_per_trade']:+.2f}", "已了结单均值"))
    html.append(kpi("盈亏比 PF", f"{exp['all']['profit_factor']:.2f}", "总盈利/总亏损"))
    html.append(kpi("平均盈/亏", f"{exp['all']['avg_win']:.1f} / {exp['all']['avg_loss']:.1f}",
                    "赢<亏 → 小赚大亏", "bad"))
    html.append("</div>")

    # ⚡ 交互筛选台
    html.append("<h2>⚡ 交互筛选台（勾选即实时重算）</h2>")
    html.append("<div class='card'>")
    html.append("<div id='filters'></div>")
    html.append("<div class='toolbar'>"
                "<button class='btn' onclick='allOn()'>全选</button>"
                "<button class='btn' onclick='onlyGood()'>仅高赢面组合</button>"
                "<button class='btn' onclick='resetAll()'>重置</button>"
                "<span class='muted' id='fcount'></span></div>")
    html.append("<hr style='border-color:var(--line);margin:16px 0'>")
    html.append("<div class='fgt'>赢面梯度仓位（按币种档位乘数）—— 实时反事实重算净值</div>")
    html.append("<div class='mult'>"
                "<label><input type='checkbox' id='useMult'> 启用</label>"
                "<label>A档 <input type='number' step='0.1' id='mA' value='1.5'></label>"
                "<label>B档 <input type='number' step='0.1' id='mB' value='1.0'></label>"
                "<label>C档 <input type='number' step='0.1' id='mC' value='0.75'></label>"
                "<label>D档 <input type='number' step='0.1' id='mD' value='0.5'></label>"
                "</div>")
    html.append("<div class='grid kpis live-kpis' id='live' style='margin-top:16px'></div>")
    html.append("<div id='live-note' style='margin-top:12px'></div>")
    html.append("</div>")

    # 静态：仓位诊断
    html.append("<h2>① 仓位管理诊断（全样本）</h2>")
    html.append("<div class='grid two'>")
    html.append("<div class='card'><h3>结果 vs 平均仓位 (units)</h3>")
    size_rows = [{"k": "TP 命中", "v": gap["units_tp_mean"]}, {"k": "SL 止损", "v": gap["units_sl_mean"]}]
    html.append(bars(size_rows, "k", "v", "k", unit="",
                     maxv=max(gap["units_tp_mean"], gap["units_sl_mean"]) * 1.25))
    html.append("</div>")
    html.append("<div class='card'><h3>仓位一致性信号</h3>")
    html.append(f"<p>E[units|TP] − E[units|SL] = <b>{gap['gap_tp_minus_sl']:.0f}</b> "
                f"（比值 {gap['ratio_tp_over_sl']:.2f}）</p>")
    html.append(f"<p>corr(units, MC对齐概率) = <b>{gap['corr_units_aligned_prob']:.3f}</b></p>")
    html.append(f"<p>corr(units, 赢面) = <b>{gap['corr_units_winrate']:.3f}</b> ｜ "
                f"corr(units, SL距离) = <b>{gap['corr_units_sl_dist']:.3f}</b></p>")
    html.append("</div></div>")
    html.append("<div class='note warn'><b>关键问题：仓位与赢面背离。</b> "
                f"E[units|TP] 与 E[units|SL] 几乎相同（比值 {gap['ratio_tp_over_sl']:.2f} ≈ 1），"
                f"且 <b>corr(units, MC对齐概率) = {gap['corr_units_aligned_prob']:.2f}</b> 为负相关——"
                "越有把握的入场反而下越小的仓。用上方交互台可验证“赢面梯度仓位”的效果。</div>")

    if cfs:
        html.append("<div class='card'><h3>全样本反事实：按 MC 概率线性加权仓位</h3>")
        html.append(f"<p>现状净盈亏 <b>{cfs['base_pl']:.0f}</b> → 加权后 <b>{cfs['weighted_pl']:.0f}</b>。"
                    "线性按概率加权未改善，因为 MC 对齐概率对 TP 命中几乎无区分度；"
                    "应先用下方赢面切面做筛选，再按筛选后赢面做仓位梯度。</p></div>")

    # 静态：赢面切面
    html.append("<h2>② 赢面切面（全样本）</h2>")
    tab_defs = [
        ("by_pair", "币种", "instrument"), ("by_dow", "星期", "dow"),
        ("by_session", "时段", "session"), ("by_hour_utc", "UTC 小时", "hour_utc"),
        ("by_mc_vol", "MC 波动率", "mc_vol_bucket"), ("by_mc_prob", "MC 对齐概率", "mc_prob_bucket"),
        ("by_mc_regime", "MC Regime", "mc_regime"),
        ("by_mc_touch_aligned", "MC 触摸概率", "mc_touch_bucket"),
        ("by_profile", "Profile", "profile"), ("by_acct_type", "DEMO/LIVE", "acct_type"),
    ]
    html.append("<div class='tabs'>")
    for i, (key, label, _) in enumerate(tab_defs):
        html.append(f"<div class='tab{' active' if i == 0 else ''}' data-t='{key}'>{label}</div>")
    html.append("</div>")
    for i, (key, label, lk) in enumerate(tab_defs):
        rows = cuts.get(key, [])
        html.append(f"<div class='panel{' active' if i == 0 else ''}' id='p-{key}'><div class='card'>")
        html.append(f"<h3>{label} · 赢面排序（红条=赢面<55%）</h3>")
        html.append(bars(rows, lk, "win_rate_pct", "n", warn_below=55.0, maxv=100.0))
        html.append("</div></div>")

    # 静态：纪律回测
    html.append("<h2>③ 纪律回测（高赢面子集筛选 · PRIOR）</h2>")
    html.append("<div class='card'>")
    html.append(table(fbt, ["scenario", "n", "win_rate_pct", "avg_win", "avg_loss",
                            "profit_factor", "expectancy_per_trade", "total_pl"],
                      ["场景", "n", "赢面%", "平均盈", "平均亏", "PF", "期望/笔", "净盈亏"]))
    _single = [r for r in fbt if r["scenario"].startswith(("S1", "S2", "S3"))]
    if _single:
        _bfb = max(_single, key=lambda r: r["total_pl"])
        html.append(f"<p class='muted' style='margin-top:12px'>{_bfb['scenario']} 赢面→{_bfb['win_rate_pct']}% "
                    f"且净盈亏→{_bfb['total_pl']:,.0f}，为“赢面与净值同向”的最优单条规则。</p>")
    html.append("</div>")

    # 静态：规则层对比（R1 + R3 + 仓位管理）
    r3_path = IN_DIR.parent / "rules" / "r3_drawdown_breaker.csv"
    sizing_path = IN_DIR.parent / "rules" / "sizing_rules.csv"
    tiers_path = IN_DIR.parent / "rules" / "pair_tiers.csv"
    r1hf_path = IN_DIR.parent / "rules" / "r1_direction_filter_hf.csv"
    if r3_path.exists() and sizing_path.exists():
        r3 = pd.read_csv(r3_path)
        sizing = pd.read_csv(sizing_path)
        html.append("<h2>③.5 规则层对比（反事实模拟 · live_101）</h2>")

        # R1-L2 高频技术指标过滤（新增，区分度最强）
        if r1hf_path.exists():
            r1hf = pd.read_csv(r1hf_path)
            html.append("<div class='card'><h3>R1-L2 高频技术指标过滤（H1，区分度最强）</h3>")
            h1 = r1hf[(r1hf["granularity"] == "H1") & (r1hf["account_group"] == "live_101")]
            html.append(table(
                h1[["rule", "filter", "n", "win_rate_pct", "pf"]].to_dict("records"),
                ["rule", "filter", "n", "win_rate_pct", "pf"],
                ["规则", "过滤条件", "n", "赢面%", "PF"]))

            def _hf(rule, pref):
                m = h1[(h1["rule"] == rule) & (h1["filter"].str.startswith(pref))]
                return m.iloc[0] if len(m) else None

            _bs = h1[h1["rule"] == "baseline"]
            _mt, _mi = _hf("ma_trend", "顺势"), _hf("ma_trend", "逆势")
            _ovs, _ovb = _hf("rsi", "RSI_OVERSOLD"), _hf("rsi", "RSI_OVERBOUGHT")
            if all(x is not None for x in (_mt, _mi, _ovs, _ovb)):
                html.append("<p class='muted' style='margin-top:10px'>"
                            "<b>关键发现</b>："
                            f"H1 MA 趋势顺势 PF={_mt['pf']:.2f} vs 逆势 PF={_mi['pf']:.2f}；"
                            f"RSI 超卖(OVERSOLD) PF={_ovs['pf']:.2f} 赢面 {_ovs['win_rate_pct']:.0f}%；"
                            f"RSI 超买 PF={_ovb['pf']:.2f} 赢面 {_ovb['win_rate_pct']:.0f}%。"
                            "MA 趋势方向过滤的区分度远强于 MC 方向过滤。</p>")
            html.append("</div>")
            if all(x is not None for x in (_mt, _ovs)) and len(_bs):
                _b0 = _bs.iloc[0]
                _hi = max(_mt["win_rate_pct"], _ovs["win_rate_pct"])
                _lo = min(_mt["win_rate_pct"], _ovs["win_rate_pct"])
                html.append("<div class='note ok'><b>R1-L2 结论</b>：MA 趋势顺势 + RSI 非超买 + 低 ATR "
                            f"可组合为强力入场过滤，赢面可从 {_b0['win_rate_pct']:.0f}% "
                            f"提升至 {_lo:.0f}-{_hi:.0f}%。</div>")

        # 仓位管理规则
        html.append("<div class='card'><h3>仓位管理规则（赢面梯度 + 币种组冻结）</h3>")
        s101 = sizing[sizing["account_group"] == "live_101"]
        html.append(table(
            s101[["rule_id", "variant", "baseline_closed_pl", "variant_closed_pl",
                  "delta_pl", "baseline_pf", "variant_pf", "baseline_max_dd", "variant_max_dd"]].to_dict("records"),
            ["rule_id", "variant", "baseline_closed_pl", "variant_closed_pl",
             "delta_pl", "baseline_pf", "variant_pf", "baseline_max_dd", "variant_max_dd"],
            ["规则", "变体", "基线P&L", "变体P&L", "ΔP&L", "基线PF", "变体PF", "基线回撤", "变体回撤"]))
        best = s101.loc[s101["delta_pl"].idxmax()]
        html.append(f"<p class='muted' style='margin-top:10px'>最优：<b>{best['variant']}</b>，"
                    f"ΔP&L = <b>{best['delta_pl']:+.0f} SGD</b>，PF {best['baseline_pf']}→{best['variant_pf']}，"
                    f"回撤 {best['baseline_max_dd']:.0f}→{best['variant_max_dd']:.0f} SGD。</p></div>")

        # R3 回撤熔断
        html.append("<div class='card' style='margin-top:14px'><h3>R3 回撤熔断规则</h3>")
        r101 = r3[r3["account_group"] == "live_101"]
        html.append(table(
            r101[["rule_id", "variant", "delta_pl", "variant_pf", "variant_max_dd", "triggers", "frozen_trades"]].to_dict("records"),
            ["rule_id", "variant", "delta_pl", "variant_pf", "variant_max_dd", "triggers", "frozen_trades"],
            ["规则", "变体", "ΔP&L", "变体PF", "变体回撤", "触发次数", "冻结笔数"]))
        html.append("</div>")

        # 币种档位
        if tiers_path.exists():
            tiers_df = pd.read_csv(tiers_path)
            html.append("<div class='card' style='margin-top:14px'><h3>币种赢面档位（仓位乘数来源）</h3>")
            html.append(table(
                tiers_df.to_dict("records"),
                ["instrument", "n", "win_rate_pct", "tier", "multiplier"],
                ["币种", "n", "赢面%", "档位", "乘数"]))
            html.append("</div>")

        html.append("<div class='note warn'><b>规则层结论：</b>"
                    "S3 组合规则（赢面梯度 + 币种组冻结）净盈亏提升最大，且同步降回撤；"
                    "R3-c 币种组冻结单独也有效（主要降回撤）。所有数字为<strong>反事实模拟</strong>"
                    "（只缩放历史 P&L，不引入新成交价），实盘需通过统一执行网关验证。</div>")

    # 静态：几何
    html.append("<h2>④ TP/SL 几何</h2><div class='card'>")
    html.append(table(geom, ["exit_reason", "n", "tp_dist_mean", "sl_dist_mean",
                             "rr_planned_mean", "pips_mean"],
                      ["出场", "n", "TP距离(avg)", "SL距离(avg)", "计划R:R(avg)", "实际pips均值"]))
    _gtp = next((r for r in geom if r["exit_reason"] == "TP"), None)
    _gsl = next((r for r in geom if r["exit_reason"] == "SL"), None)
    if _gtp and _gsl:
        html.append(f"<p class='muted' style='margin-top:12px'>TP 单平均 {_gtp['pips_mean']:+.0f} pips、"
                    f"SL 单平均 {_gsl['pips_mean']:+.0f} pips → 高命中、小赚大亏，"
                    f"净值全靠 {ov['win_rate_pct']:.0f}% 赢面。</p>")
    html.append("</div>")

    # 建议
    html.append("<h2>⑤ 调参建议（PRIOR · 待审批）</h2>")
    html.append("<div class='note ok'><b>建议 1｜入场赢面过滤</b><br>"
                "主力腿 AUD_USD / EUR_USD / GBP_USD / AUD_JPY；对赢面&lt;55% 的品种降频或抬门槛。</div>")
    _dow = {r["dow"]: r for r in cuts.get("by_dow", [])}
    _tue, _sun = _dow.get("Tuesday"), _dow.get("Sunday")
    if _tue and _sun:
        _msg2 = (f"排除周二、周日（赢面 {_tue['win_rate_pct']:.1f}% / {_sun['win_rate_pct']:.1f}% 且净值为负）；"
                 "优先周四/周五与 NY-Late。")
    else:
        _msg2 = "排除低赢面且净值为负的星期；优先高赢面星期与时段。"
    html.append("<div class='note ok'><b>建议 2｜时段/星期闸门</b><br>" + _msg2 + "</div>")
    _vol = {r["mc_vol_bucket"]: r for r in cuts.get("by_mc_vol", [])}
    _q34 = [v["win_rate_pct"] for k, v in _vol.items() if k.startswith(("Q3", "Q4"))]
    _msg3 = (f"Q3/Q4 赢面降至约 {min(_q34):.0f}%，维持低波动优先的门控。"
             if _q34 else "维持低波动优先的门控。")
    html.append("<div class='note ok'><b>建议 3｜波动率闸门</b><br>" + _msg3 + "</div>")
    html.append("<div class='note warn'><b>建议 4｜赢面梯度仓位（核心）</b><br>"
                "把固定手数改为按赢面档位乘数（可用上方交互台调参验证），设上限与多样性约束。</div>")
    _lv = next((r for r in cuts.get("by_acct_type", []) if r["acct_type"] == "LIVE"), None)
    _msg5 = (f"LIVE 已了结 {_lv['n']} 笔、units≈{_lv['avg_units']:.2f}、净值≈{_lv['total_pl']:.0f}，"
             "无法验证 demo 赢面。" if _lv else "LIVE 样本不足，无法验证 demo 赢面。")
    html.append("<div class='note warn'><b>建议 5｜修复 LIVE 腿</b><br>" + _msg5 + "</div>")

    html.append("</div>")

    # ── 脚本 ────────────────────────────────────────────────────────────
    html.append("<script>\nconst DATA = /*__DATA__*/[];\nconst FACETS = /*__FACETS__*/{};")
    html.append("""
const state = {};
for (const k in FACETS) state[k] = new Set(FACETS[k].values);

function buildFilters(){
  const root = document.getElementById('filters');
  root.innerHTML = '';
  for (const k in FACETS){
    const f = FACETS[k];
    const box = document.createElement('div'); box.className='fgroup';
    const t = document.createElement('div'); t.className='fgt'; t.textContent=f.label;
    const chips = document.createElement('div'); chips.className='chips';
    f.values.forEach(v=>{
      const c=document.createElement('span'); c.className='chip'+(state[k].has(v)?' on':'');
      c.textContent=v; c.dataset.k=k; c.dataset.v=v;
      c.onclick=()=>{ if(state[k].has(v)) state[k].delete(v); else state[k].add(v);
                      c.classList.toggle('on'); render(); };
      chips.appendChild(c);
    });
    box.appendChild(t); box.appendChild(chips); root.appendChild(box);
  }
}

function pass(r){
  for (const k in state){ if(!state[k].has(r[k])) return false; }
  return true;
}

function fmt(x,d){ return (Math.round(x*Math.pow(10,d))/Math.pow(10,d)).toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d}); }

function render(){
  const rows = DATA.filter(pass);
  const res = rows.filter(r=> r.r==='TP'||r.r==='SL');
  const act = rows.filter(r=> r.r==='ACTIVE');
  const n = res.length;
  const tp = res.filter(r=>r.tp===1).length;
  const wr = n? tp/n*100 : 0;
  let pl=0, wins=0, losses=0;
  res.forEach(r=>{ pl+=r.pl; if(r.pl>0) wins+=r.pl; else losses+=r.pl; });
  const exp = n? pl/n : 0;
  const pf = losses<0? wins/Math.abs(losses) : (wins>0?Infinity:0);

  // 反事实
  const useM = document.getElementById('useMult').checked;
  const val = id => parseFloat(document.getElementById(id).value) || 0;
  const M = {A:val('mA'), B:val('mB'), C:val('mC'), D:val('mD')};
  let sPl=0; res.forEach(r=>{ sPl += r.pl * (useM? (M[r.t]!==undefined?M[r.t]:1):1); });

  document.getElementById('fcount').textContent =
     `已选 ${rows.length} 笔（有效 ${n} / ACTIVE ${act.length}）`;
  const L = document.getElementById('live');
  const tone = sPl>pl? 'good' : (sPl<pl? 'bad':'');
  L.innerHTML =
    card('筛选后赢面', fmt(wr,1)+'%', 'TP '+tp+' / SL '+(n-tp), wr>=66?'good':'bad') +
    card('筛选后笔数', n, 'ACTIVE '+act.length,'') +
    card('期望/笔', (exp>=0?'+':'')+fmt(exp,2), '均值','') +
    card('盈亏比 PF', isFinite(pf)?fmt(pf,2):'∞', '总盈利/总亏损','') +
    card('基准净盈亏', fmt(pl,0), '实际仓位', pl>=0?'good':'bad') +
    card('梯度仓位净盈亏', fmt(sPl,0), useM?'按档位乘数':'未启用', tone);
  document.getElementById('live-note').innerHTML =
     useM ? "<span class='tierA'>A</span>×"+M.A+" <span class='tierB'>B</span>×"+M.B+
            " <span class='tierC'>C</span>×"+M.C+" <span class='tierD'>D</span>×"+M.D+
            " ｜ 变化 <b>"+(sPl-pl>=0?'+':'')+fmt(sPl-pl,0)+"</b>"
          : "<span class='muted'>勾选“启用”并按赢面档位调乘数，即可实时反事实重算净值。</span>";
}

function card(l,v,s,tone){
  return "<div class='kpi "+(tone||"")+"'><div class='kpi-val'>"+v+"</div>"+
         "<div class='kpi-label'>"+l+"</div><div class='kpi-sub'>"+s+"</div></div>";
}

function allOn(){ for(const k in state){ state[k]=new Set(FACETS[k].values); } buildFilters(); render(); }
function resetAll(){ allOn(); document.getElementById('useMult').checked=false; render(); }
function onlyGood(){
  // 高赢面组合：强币种 + 非周二/周日 + 低波动
  state.p = new Set(['AUD_USD','EUR_USD','GBP_USD','AUD_JPY','USD_CHF']);
  state.d = new Set(['Monday','Wednesday','Thursday','Friday']);
  state.s = new Set(FACETS.s.values);
  state.v = new Set(['Q1低波动','Q2']);
  state.pr = new Set(FACETS.pr.values); state.pf = new Set(FACETS.pf.values);
  state.at = new Set(['DEMO']);
  buildFilters(); render();
}

document.querySelectorAll('.tab').forEach(function(t){
  t.addEventListener('click',function(){
    document.querySelectorAll('.tab').forEach(x=>x.classList.remove('active'));
    document.querySelectorAll('.panel').forEach(x=>x.classList.remove('active'));
    t.classList.add('active');
    var p=document.getElementById('p-'+t.dataset.t); if(p) p.classList.add('active');
  });
});
['useMult','mA','mB','mC','mD'].forEach(id=>{
  const el=document.getElementById(id); el.addEventListener('input',render); el.addEventListener('change',render);
});
buildFilters(); render();
""")
    html.append("</script></body></html>")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    content = "".join(html)
    content = content.replace("/*__DATA__*/[]", _j(data)).replace("/*__FACETS__*/{}", _j(facets))
    OUT.write_text(content, encoding="utf-8")
    print(f"✅ 交互面板已生成 → {OUT}")
    print(f"   品种档位: {tiers}")


if __name__ == "__main__":
    main()
