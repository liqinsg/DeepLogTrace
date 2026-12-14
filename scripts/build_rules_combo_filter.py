#!/usr/bin/env python3
"""
build_rules_combo_filter.py — F3-3 R1-L1 × R1-L2 组合过滤（MC 方向 + MA 趋势双确认）

目标：把 R1-L1 的 MC 方向一致性（direction_match）与 R1-L2 的 MA 趋势（顺势/逆势/盘整）
逐笔绑在一起，做双确认交叉对比：
  · 双确认 = MC 同向 且 MA 顺势（两个独立信号同时看多/看空）
  · 双反向 = MC 逆向 且 MA 逆势
并给出各自的 MC / MA 单因子边际对照。

输入：
  data/processed/mc/mc_trade_full_report.csv            （含 direction_match 等 MC 字段）
  data/raw/oanda_kline/{instrument}_{granularity}.parquet （K 线缓存；缺失则自动拉取）

口径（与 R1-L1 / R1-L2 一致）：
  · 闭合样本 = is_active == False 且 exit_reason ∈ {TP, SL}
  · MC 方向：direction_match True=同向 / False=逆向
  · MA 趋势：复用 build_rules_direction_filter_hf 的定义
    （close>MA20>MA50=BULL；close<MA20<MA50=BEAR；否则 RANGING）
    顺势 = BULL 做多 / BEAR 做空；逆势 = BULL 做空 / BEAR 做多；RANGING = 盘整
  · live_101 与 live_small_001 分组分列，禁止跨组相加

输出：
  data/processed/rules/r1_direction_filter_combo.csv
  data/processed/rules/r1_combo_summary.md

用法（仓库根目录）：
  ./venv/bin/python scripts/build_rules_combo_filter.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

# 复用 R1-L2 的 K 线拉取 / 缓存 / 指标 / 趋势 / 资格定义，保证 MA 口径单一来源
import build_rules_direction_filter_hf as hf  # noqa: E402

OUT_DIR = ROOT / "data" / "processed" / "rules"
MC_DETAIL = ROOT / "data" / "processed" / "mc" / "mc_trade_full_report.csv"

GRANULARITIES = ["M30", "H1"]
ACCOUNT_GROUPS = ["live_101", "live_small_001"]
MA_BUCKETS = ["顺势", "逆势", "盘整"]
MC_BUCKETS = ["同向", "逆向"]


def ma_bucket(row) -> str:
    if row["trend"] == "RANGING":
        return "盘整"
    if (row["trend"] == "BULL" and row["is_long"]) or (row["trend"] == "BEAR" and row["is_short"]):
        return "顺势"
    if (row["trend"] == "BULL" and row["is_short"]) or (row["trend"] == "BEAR" and row["is_long"]):
        return "逆势"
    return "未知"


def mc_bucket(row) -> str:
    v = row["direction_match"]
    if pd.isna(v):
        return "无信号"
    return "同向" if bool(v) else "逆向"


def stats_row(gran: str, g: str, family: str, cell_id: str, label: str,
              condition: str, sub: pd.DataFrame) -> dict:
    s = hf.baseline_stats(sub)
    avg_pl = round(s["closed_pl"] / s["n"], 4) if s["n"] else 0.0
    return {
        "granularity": gran, "account_group": g, "family": family,
        "cell_id": cell_id, "cell_label": label, "filter_condition": condition,
        "n": s["n"], "wins": s["wins"], "win_rate_pct": s["win_rate_pct"],
        "closed_pl": s["closed_pl"], "gross_profit": s["gross_profit"],
        "gross_loss": s["gross_loss"], "profit_factor": s["pf"], "avg_pl": avg_pl,
        "eligibility": hf.eligibility(s["n"]),
    }


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    mc = pd.read_csv(MC_DETAIL)
    closed = mc[(mc["is_active"] == False) & mc["exit_reason"].isin(["TP", "SL"])].copy()  # noqa: E712
    closed["open_time"] = pd.to_datetime(closed["open_time"], utc=True)
    print("=" * 72)
    print("F3-3 R1-L1 × R1-L2 组合过滤（MC 方向 + MA 趋势双确认）")
    print("=" * 72)
    print(f"闭合样本 n = {len(closed)}")

    if not hf.HAS_OANDA:
        print("❌ 未找到 config_oanda.py / oandapyV20，无法读取 K 线")
        return 1

    rows: list[dict] = []

    for gran in GRANULARITIES:
        print(f"\n{'=' * 72}\n{gran} 组合过滤\n{'=' * 72}")
        enriched = hf.attach_indicators(closed, gran)
        enriched = enriched[enriched["trend"] != "UNKNOWN"].copy()
        if enriched.empty:
            print("  ⚠️  无可用 K 线指标，跳过")
            continue
        enriched["is_long"] = enriched["direction"].str.lower().str.contains("long|buy")
        enriched["is_short"] = enriched["direction"].str.lower().str.contains("short|sell")
        enriched["ma_bucket"] = enriched.apply(ma_bucket, axis=1)
        enriched["mc_bucket"] = enriched.apply(mc_bucket, axis=1)
        enriched = enriched[enriched["ma_bucket"] != "未知"].copy()

        for g in ACCOUNT_GROUPS:
            gdf = enriched[enriched["account_group"] == g]
            if gdf.empty:
                continue
            base = hf.baseline_stats(gdf)
            print(f"\n[{g} {gran}] 基线 n={base['n']} wr={base['win_rate_pct']}% "
                  f"pl={base['closed_pl']:.0f} pf={base['pf']:.2f}")
            rows.append(stats_row(gran, g, "baseline", "baseline", "基线：该组全部闭合样本",
                                  "无过滤（TP/SL 闭合口径）", gdf))

            # MC 单因子边际
            for b in MC_BUCKETS:
                sub = gdf[gdf["mc_bucket"] == b]
                if len(sub) < 10:
                    continue
                cond = "direction_match == True" if b == "同向" else "direction_match == False"
                rows.append(stats_row(gran, g, "mc_align", f"mc_{b}", f"MC {b}", cond, sub))

            # MA 单因子边际
            for b in MA_BUCKETS:
                sub = gdf[gdf["ma_bucket"] == b]
                if len(sub) < 10:
                    continue
                rows.append(stats_row(gran, g, "ma_trend", f"ma_{b}", f"MA {b}",
                                      f"MA趋势 = {b}", sub))

            # 组合网格 MC × MA
            for mb in MC_BUCKETS:
                for ab in MA_BUCKETS:
                    sub = gdf[(gdf["mc_bucket"] == mb) & (gdf["ma_bucket"] == ab)]
                    if len(sub) < 10:
                        continue
                    tag = "（双确认）" if (mb == "同向" and ab == "顺势") else (
                        "（双反向）" if (mb == "逆向" and ab == "逆势") else "")
                    rows.append(stats_row(gran, g, "combo", f"{mb}x{ab}",
                                          f"MC{mb} × MA{ab}{tag}",
                                          f"direction_match={'True' if mb == '同向' else 'False'} 且 MA={ab}",
                                          sub))
                    print(f"  MC{mb} × MA{ab:2s} n={sub.shape[0]:4d}")

    out = pd.DataFrame(rows)
    cols = ["granularity", "account_group", "family", "cell_id", "cell_label",
            "filter_condition", "n", "wins", "win_rate_pct", "closed_pl",
            "gross_profit", "gross_loss", "profit_factor", "avg_pl", "eligibility"]
    out = out[cols]
    csv_path = OUT_DIR / "r1_direction_filter_combo.csv"
    out.to_csv(csv_path, index=False, encoding="utf-8-sig")
    print(f"\n💾 {csv_path}（{len(out)} 行）")

    write_summary(out)
    print("✅ R1-L1 × R1-L2 组合过滤完成")
    return 0


def _fmt_pf(pf: float) -> str:
    return "∞" if pf == float("inf") else f"{pf:.2f}"


def _get(df: pd.DataFrame, gran: str, g: str, family: str, cell_id: str):
    m = ((df["granularity"] == gran) & (df["account_group"] == g)
         & (df["family"] == family) & (df["cell_id"] == cell_id))
    sub = df[m]
    return sub.iloc[0] if len(sub) else None


def _cell_str(r) -> str:
    if r is None:
        return "—"
    return (f"{int(r['n'])} / {r['win_rate_pct']:.1f}% / {_fmt_pf(r['profit_factor'])} / {r['eligibility']}")


def write_summary(df: pd.DataFrame) -> None:
    lines: list[str] = [
        "# F3-3 R1-L1 × R1-L2 组合过滤（MC 方向 + MA 趋势双确认）",
        "",
        "> 口径：闭合样本 = `is_active == False` 且 `exit_reason ∈ {TP, SL}`；P&L 主列 `closed_pl`（SGD）。",
        "> MC 方向：`direction_match` True=同向 / False=逆向；",
        "> MA 趋势（复用 R1-L2）：close>MA20>MA50=BULL / close<MA20<MA50=BEAR / 否则 RANGING；",
        "> 顺势 = BULL 做多或 BEAR 做空；逆势 = BULL 做空或 BEAR 做多；RANGING = 盘整。",
        "> `live_101` 与 `live_small_001` 分组分列，**两组 P&L 禁止跨组相加**。",
        "",
        "**双确认** = MC 同向 且 MA 顺势；**双反向** = MC 逆向 且 MA 逆势。",
        "单元格格式：`n / 赢面% / PF / 资格`。",
        "",
        "## 样本量资格标注约定",
        "",
        "- **可结论**：n ≥ 1,000；**有限参考**：300 ≤ n < 1,000；**不结论**：n < 300。",
        "",
    ]

    for gran in GRANULARITIES:
        lines += [f"## {gran}", ""]
        for g in ACCOUNT_GROUPS:
            base = _get(df, gran, g, "baseline", "baseline")
            if base is None:
                continue
            lines += [
                f"### 账户组 `{g}`",
                "",
                f"基线（无过滤）：n={int(base['n'])}，赢面 {base['win_rate_pct']:.2f}%，"
                f"closed_pl {base['closed_pl']:,.2f} SGD，PF {_fmt_pf(base['profit_factor'])}。",
                "",
                "| MA 趋势 ＼ MC 方向 | 同向 | 逆向 |",
                "| --- | --- | --- |",
            ]
            for ab in MA_BUCKETS:
                cells = []
                for mb in MC_BUCKETS:
                    r = _get(df, gran, g, "combo", f"{mb}x{ab}")
                    cells.append(_cell_str(r))
                lines.append(f"| {ab} | {cells[0]} | {cells[1]} |")
            lines.append("")

            dc = _get(df, gran, g, "combo", "同向x顺势")
            dr = _get(df, gran, g, "combo", "逆向x逆势")
            if dc is not None:
                delta_wr = dc["win_rate_pct"] - base["win_rate_pct"]
                lines += [
                    "**双确认（MC 同向 × MA 顺势）**：",
                    f"n={int(dc['n'])}，赢面 {dc['win_rate_pct']:.2f}%（相对基线 {delta_wr:+.2f}pp），"
                    f"closed_pl {dc['closed_pl']:,.2f} SGD，PF {_fmt_pf(dc['profit_factor'])}，资格 {dc['eligibility']}。",
                    "",
                ]
            if dr is not None:
                lines += [
                    "**双反向（MC 逆向 × MA 逆势）**：",
                    f"n={int(dr['n'])}，赢面 {dr['win_rate_pct']:.2f}%，closed_pl {dr['closed_pl']:,.2f} SGD，"
                    f"PF {_fmt_pf(dr['profit_factor'])}，资格 {dr['eligibility']}。",
                    "",
                ]

    lines += [
        "## 结论措辞与使用限制",
        "",
        "1. 组合单元格样本量普遍偏小，多数落在「不结论」档；仅可描述当期表现，不外推为稳定规律。",
        "2. 本表为**历史闭合样本的事后分组统计**，不是前向回测；未扣除滑点、点差与执行延迟。",
        "3. MC 方向来自 `mc_trade_full_report.csv`，MA 趋势来自 OANDA K 线缓存逐笔 `merge_asof`；",
        "   两者口径分别沿用 R1-L1 / R1-L2，指标定义单一来源。",
        "4. `live_small_001` 为小额仓（units=4），P&L 量级与 `live_101` 不可比、不可加总。",
        "",
    ]
    (OUT_DIR / "r1_combo_summary.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"💾 {OUT_DIR / 'r1_combo_summary.md'}")


if __name__ == "__main__":
    raise SystemExit(main())
