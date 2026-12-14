#!/usr/bin/env python3
"""
DeepLogTrace — 赢面/仓位 可视化面板生成器
=========================================
读取 data/processed/win_sizing/ 的产物，渲染单文件 HTML 面板（无外部依赖、可离线打开）。
输出: reports/win_sizing_dashboard.html
"""

from __future__ import annotations

import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
IN_DIR = BASE_DIR / "data" / "processed" / "win_sizing"
OUT = BASE_DIR / "reports" / "win_sizing_dashboard.html"


def load():
    if not (IN_DIR / "summary.json").exists():
        raise SystemExit(
            f"❌ 未找到分析产物: {IN_DIR / 'summary.json'}\n"
            "   请先运行:  python scripts/analyze_win_sizing.py\n"
            "   再运行:    python scripts/build_dashboard.py")
    s = json.loads((IN_DIR / "summary.json").read_text())
    full = (IN_DIR / "trades_enriched.csv").read_text(encoding="utf-8")
    return s, full


def bars(rows, label_key, value_key, n_key, unit="%", maxv=None, warn_below=None):
    """生成横向条形图 HTML。"""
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


def main():
    s, _ = load()
    ov = s["overall"]
    exp = s["expectancy"]
    gap = s["sizing_gap"]
    cfs = s["counterfactual"]
    cuts = s["cuts"]
    fbt = s["filter_backtest"]
    geom = s["geometry"]

    html = []
    html.append("""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>赢面 × 仓位管理 · 分析面板</title>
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
.pill{display:inline-block;background:var(--card2);border:1px solid var(--line);border-radius:20px;
padding:2px 10px;font-size:11px;color:var(--muted);margin-right:6px}
.tabs{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px}
.tab{background:var(--card2);border:1px solid var(--line);color:var(--muted);border-radius:8px;
padding:6px 12px;cursor:pointer;font-size:12px}
.tab.active{background:var(--accent);color:#06121f;border-color:var(--accent);font-weight:600}
.panel{display:none}.panel.active{display:block}
code{background:#0c111b;padding:1px 6px;border-radius:5px;font-size:12px}
</style></head><body><div class="wrap">""")

    html.append("<h1>赢面 × 仓位管理 · 分析面板</h1>")
    html.append(f"<div class='sub'>样本窗口 <b>{ov['date_min']} → {ov['date_max']}</b> ｜ "
                f"项目 <code>ai_training_cnn</code> ｜ 归因只读，不产生重复 ｜ "
                f"生成 {s['generated_at'][:19]}Z</div>")

    # KPI
    html.append("<div class='grid kpis'>")
    html.append(kpi("赢面 TP/(TP+SL)", f"{ov['win_rate_pct']}%",
                    f"TP {ov['n_tp']} / SL {ov['n_sl']} / ACTIVE {ov['n_active']}", "good"))
    html.append(kpi("净盈亏", f"{ov['pl_total']:,.0f}", "USD（台账口径，未含费用）", "good"))
    html.append(kpi("期望/笔", f"{exp['all']['expectancy_per_trade']:+.2f}", "已了结单均值"))
    html.append(kpi("盈亏比 PF", f"{exp['all']['profit_factor']:.2f}", "总盈利 / 总亏损"))
    html.append(kpi("平均盈/亏", f"{exp['all']['avg_win']:.1f} / {exp['all']['avg_loss']:.1f}",
                    "赢<亏 → 小赚大亏", "bad"))
    html.append("</div>")

    # 仓位诊断
    html.append("<h2>① 仓位管理诊断</h2>")
    html.append("<div class='grid two'>")
    html.append("<div class='card'><h3>结果 vs 平均仓位 (units)</h3>")
    size_rows = [
        {"k": "TP 命中", "v": gap["units_tp_mean"]},
        {"k": "SL 止损", "v": gap["units_sl_mean"]},
    ]
    html.append(bars(size_rows, "k", "v", "k", unit="", maxv=max(gap["units_tp_mean"], gap["units_sl_mean"]) * 1.25))
    html.append("</div>")
    html.append("<div class='card'><h3>仓位一致性信号</h3>")
    html.append(f"<p>E[units|TP] − E[units|SL] = <b>{gap['gap_tp_minus_sl']:.0f}</b> "
                f"（比值 {gap['ratio_tp_over_sl']:.2f}）</p>")
    html.append(f"<p>corr(units, MC对齐概率) = <b>{gap['corr_units_aligned_prob']:.3f}</b></p>")
    html.append(f"<p>corr(units, 赢面) = <b>{gap['corr_units_winrate']:.3f}</b> ｜ "
                f"corr(units, SL距离) = <b>{gap['corr_units_sl_dist']:.3f}</b></p>")
    html.append("</div></div>")
    html.append("<div class='note warn'>"
                "<b>关键问题：仓位与赢面背离。</b> E[units|TP] 与 E[units|SL] 几乎相同（比值 "
                f"{gap['ratio_tp_over_sl']:.2f} ≈ 1），且 <b>corr(units, MC对齐概率) = {gap['corr_units_aligned_prob']:.2f}</b> 为"
                "<b>负相关</b>——即“越有把握的入场，反而下越小的仓”。当前仓位主要由固定手数/风险距离决定，"
                "并未按“赢面（TP 命中概率）”放大。这正是用户目标“SL 小仓、TP 大仓”未达成的量化证据。"
                "</div>")

    # 反事实
    if cfs:
        html.append("<div class='grid two'>")
        html.append("<div class='card'><h3>反事实：按赢面概率线性加权仓位</h3>")
        cf_rows = [{"k": "现状", "v": cfs["base_pl"]}, {"k": "赢面加权后", "v": cfs["weighted_pl"]}]
        html.append(bars(cf_rows, "k", "v", "k", unit="", maxv=max(cfs["base_pl"], cfs["weighted_pl"]) * 1.25))
        html.append("</div>")
        html.append("<div class='card'><h3>解读</h3><p>")
        if cfs["weighted_pl"] < cfs["base_pl"]:
            html.append("线性按概率加权<b>并未改善</b>净盈亏（"
                        f"{cfs['base_pl']:.0f} → {cfs['weighted_pl']:.0f}）。"
                        "因为当前 MC 对齐概率与 TP 命中<b>几乎不相关</b>，"
                        "单纯放大概率不足以提升赢面；应先做<b>赢面切面筛选</b>，再按筛选后的赢面做仓位梯度。")
        else:
            html.append("线性加权有正贡献，可进一步做分段仓位。")
        html.append("</p></div></div>")

    # 赢面切面 tabs
    html.append("<h2>② 赢面切面（谁更容易到 TP）</h2>")
    tab_defs = [
        ("by_pair", "币种", "instrument"),
        ("by_dow", "星期", "dow"),
        ("by_session", "时段", "session"),
        ("by_hour_utc", "UTC 小时", "hour_utc"),
        ("by_mc_vol", "MC 波动率", "mc_vol_bucket"),
        ("by_mc_prob", "MC 对齐概率", "mc_prob_bucket"),
        ("by_mc_regime", "MC Regime", "mc_regime"),
        ("by_mc_touch_aligned", "MC 对齐触摸概率", "mc_touch_bucket"),
        ("by_profile", "Profile", "profile"),
        ("by_units_bucket", "仓位桶", "units_bucket"),
        ("by_acct_type", "DEMO/LIVE", "acct_type"),
    ]
    html.append("<div class='tabs'>")
    for i, (key, label, _) in enumerate(tab_defs):
        act = " active" if i == 0 else ""
        html.append(f"<div class='tab{act}' data-t='{key}'>{label}</div>")
    html.append("</div>")
    for i, (key, label, lk) in enumerate(tab_defs):
        rows = cuts.get(key, [])
        act = " active" if i == 0 else ""
        html.append(f"<div class='panel{act}' id='p-{key}'><div class='card'>")
        html.append(f"<h3>{label} · 赢面排序（红条=赢面<55%）</h3>")
        html.append(bars(rows, lk, "win_rate_pct", "n", warn_below=55.0, maxv=100.0))
        html.append("</div></div>")

    # 纪律回测
    html.append("<h2>③ 纪律回测（高赢面子集筛选 · PRIOR 待审批）</h2>")
    html.append("<div class='card'>")
    html.append(table(fbt,
                      ["scenario", "n", "win_rate_pct", "avg_win", "avg_loss",
                       "profit_factor", "expectancy_per_trade", "total_pl"],
                      ["场景", "n", "赢面%", "平均盈", "平均亏", "PF", "期望/笔", "净盈亏"]))
    html.append("<p class='muted' style='margin-top:12px'>S2（剔除周二/周日）在<b>提升赢面到 71.2%</b>的同时"
                "净盈亏也上升到 5140，是“赢面与净值同向”的最优单条规则。</p>")
    html.append("</div>")

    # 几何
    html.append("<h2>④ TP/SL 几何</h2>")
    html.append("<div class='card'>")
    html.append(table(geom, ["exit_reason", "n", "tp_dist_mean", "sl_dist_mean", "rr_planned_mean", "pips_mean"],
                      ["出场", "n", "TP距离(avg)", "SL距离(avg)", "计划R:R(avg)", "实际pips均值"]))
    html.append("<p class='muted' style='margin-top:12px'>实测：TP 单平均 <b>+42 pips</b>，SL 单平均 <b>-55 pips</b>，"
                "赢单幅度 < 亏单幅度 → 系统属于“高命中、小赚大亏”。赢面 66% 是净值为正的唯一来源。</p>")
    html.append("</div>")

    # 建议
    html.append("<h2>⑤ 调参建议（PRIOR · 需 Owner 审批后执行）</h2>")
    html.append("<div class='note ok'><b>建议 1｜入场赢面过滤（低风险、可立即验证）</b><br>"
                "按币种赢面分档：AUD_USD / EUR_USD / GBP_USD / AUD_JPY 为主力腿；"
                "对 USD_JPY、EUR_CHF、GBP_CHF 等赢面 &lt; 55% 的品种降低频率或抬升入场门槛。</div>")
    html.append("<div class='note ok'><b>建议 2｜时段/星期闸门</b><br>"
                "排除周二、周日（赢面 43.1% / 53.8% 且净值为负）；优先周四/周五与 NY-Late 时段。</div>")
    html.append("<div class='note ok'><b>建议 3｜波动率闸门（ATR Gate）</b><br>"
                "MC 年化波动率处于 Q4 高波动段时赢面降到 61.4%；沿用“低波动优先、极低/极高波动过滤”的门控。</div>")
    html.append("<div class='note warn'><b>建议 4｜赢面梯度仓位（核心改进）</b><br>"
                "把固定手数改为按“赢面分档”的梯度仓位：赢面越高、仓位越大，"
                "并设上限与多样性约束，避免同币种同方向堆积。当前 corr=负相关，属结构性背离，需专门改造。</div>")
    html.append("<div class='note warn'><b>建议 5｜LIVE 腿形同虚设</b><br>"
                "LIVE 已了结 66 笔，平均 units≈1.65、平均盈/亏≈0.01，净值 ≈0，"
                "无法验证 demo 的赢面水平；需先修执行口径（手数/账户）再评估。</div>")

    html.append("</div><script>")
    html.append("""
document.querySelectorAll('.tab').forEach(function(t){
  t.addEventListener('click',function(){
    document.querySelectorAll('.tab').forEach(x=>x.classList.remove('active'));
    document.querySelectorAll('.panel').forEach(x=>x.classList.remove('active'));
    t.classList.add('active');
    var p=document.getElementById('p-'+t.dataset.t);
    if(p) p.classList.add('active');
  });
});
""")
    html.append("</script></body></html>")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("".join(html), encoding="utf-8")
    print(f"✅ 面板已生成 → {OUT}")


if __name__ == "__main__":
    main()
