#!/usr/bin/env python3
"""
build_rules_direction_filter.py — F3-3 R1-L1 日频方向 / 置信过滤规则对比表

输入：data/processed/mc/mc_trade_full_report.csv（MC × 交易对齐明细，41 列）

口径（D2 硬性约束，2026-12-14 用户确认）：
  · 闭合样本 = is_active == False 且 exit_reason ∈ {"TP", "SL"}；
  · P&L 主列 = closed_pl；floating_pl 仅描述性单列，不进入任何规则合计与胜率分母；
  · live_101 与 live_small_001 两组规模不同，规则表按 account_group 分列，禁止跨组相加；
  · 基准行 = 全部闭合样本；规则行 = 启用样本；另给“被规则剔除样本”对照行。

对比维度（可组合）：
  ① direction_match   同向 True / 逆向 False / 无信号 NO_DATA
  ② confidence_band   HIGH / MEDIUM / LOW（无信号 NO_DATA / VERY_LOW 若出现则单列）
  ③ mc_verdict        UP / DOWN / NO_EDGE / RANGE
  ④ currency_group    jpy / eur / gbp / chf / commodity
  ⑤ high_confidence   mc_confidence ≥ 0.55 开 / 关
  ⑥ 组合条件          同向+HIGH、同向+MEDIUM、同向+LOW、逆向+HIGH/MEDIUM/LOW

每一行输出：n、胜率%、closed_pl 合计、毛盈利、毛亏损、盈利因子 PF、平均每笔 P&L、
样本量资格标注（n≥1000 可结论；300–999 有限参考；<300 不结论）。

输出：
  data/processed/rules/r1_direction_filter.csv        规则对比明细（基线 / 启用 / 剔除）
  data/processed/rules/r1_direction_filter_summary.md 谨慎措辞结论摘要

R1-L2（M30/H1 高频滚动相关性版本）本期不开发，理由见 data/processed/rules/r1_l2_feasibility.md。

用法（仓库根目录）：
  ./venv/bin/python scripts/build_rules_direction_filter.py
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from rules_common import eligibility  # noqa: E402  样本量资格三档（单一来源）

ROOT = Path(__file__).resolve().parents[1]
DETAIL = ROOT / "data" / "processed" / "mc" / "mc_trade_full_report.csv"
OUT_DIR = ROOT / "data" / "processed" / "rules"

# ── D2 闭合基准自检：不再硬编码历史行数（不同数据集行数不同），改为从权威明细
#    all_trades.parquet（步骤① analyze_trades.py 产出）现场复算对照。──────────
CNN_DIR = ROOT / "data" / "processed" / "ai_training_cnn"
ACCOUNT_GROUPS = ["live_101", "live_small_001"]


def baseline_from_source() -> dict:
    """从 all_trades.parquet 复算闭合基准作为自检对照；文件缺失时返回空 dict。"""
    p = CNN_DIR / "all_trades.parquet"
    if not p.exists():
        return {}
    d = pd.read_parquet(p)
    c = d[(d["is_active"] == False) & d["exit_reason"].isin(["TP", "SL"])]  # noqa: E712
    return {
        "total_rows": int(len(d)),
        "closed_n": int(len(c)),
        "closed_wins": int(c["is_profit"].sum()),
        "closed_pl": round(float(c["closed_pl"].sum()), 2),
    }


def metrics(sub: pd.DataFrame) -> dict:
    n = int(len(sub))
    wins = int(sub["win"].sum()) if n else 0
    pl = sub["closed_pl"] if n else pd.Series(dtype=float)
    closed_pl_sum = round(float(pl.sum()), 2)
    gross_profit = round(float(pl[pl > 0].sum()), 2)
    gross_loss = round(float(-pl[pl < 0].sum()), 2)
    pf = round(gross_profit / gross_loss, 4) if gross_loss > 0 else (float("inf") if gross_profit > 0 else 0.0)
    avg_pl = round(closed_pl_sum / n, 4) if n else 0.0
    return {
        "n": n,
        "wins": wins,
        "win_rate_pct": round(wins / n * 100, 2) if n else 0.0,
        "closed_pl": closed_pl_sum,
        "gross_profit": gross_profit,
        "gross_loss": gross_loss,
        "profit_factor": pf,
        "avg_pl": avg_pl,
        "eligibility": eligibility(n),
    }


def band_label(row: pd.Series) -> str:
    if pd.isna(row.get("confidence_band")) or str(row.get("confidence_band")) == "":
        return "NO_DATA"
    return str(row["confidence_band"])


def verdict_label(row: pd.Series) -> str:
    if pd.isna(row.get("mc_verdict")) or str(row.get("mc_verdict")) == "":
        return "NO_DATA"
    return str(row["mc_verdict"])


def match_label(row: pd.Series) -> str:
    v = row.get("direction_match")
    if pd.isna(v):
        return "NO_DATA"
    return "aligned" if bool(v) else "counter"


# ── 规则定义：(family, rule_id, 中文标签, 条件说明, mask) ─────────────
def build_rules(df: pd.DataFrame) -> list[tuple]:
    rules: list[tuple] = [
        # ① 信号方向一致性
        ("direction", "dir_aligned", "信号同向 (direction_match=True)", "direction_match == True",
         df["direction_match"] == True),  # noqa: E712
        ("direction", "dir_counter", "信号逆向 (direction_match=False)", "direction_match == False",
         df["direction_match"] == False),  # noqa: E712
        ("direction", "dir_nodata", "无信号 (direction_match 缺失 / NO_DATA)", "direction_match 缺失",
         df["direction_match"].isna()),
        # ② 置信档
        ("band", "band_HIGH", "置信档 HIGH (mc_confidence≥0.55)", "confidence_band == HIGH",
         df["confidence_band"] == "HIGH"),
        ("band", "band_MEDIUM", "置信档 MEDIUM (0.45–0.55)", "confidence_band == MEDIUM",
         df["confidence_band"] == "MEDIUM"),
        ("band", "band_LOW", "置信档 LOW (0.30–0.45)", "confidence_band == LOW",
         df["confidence_band"] == "LOW"),
        ("band", "band_VERY_LOW", "置信档 VERY_LOW (<0.30)", "confidence_band == VERY_LOW",
         df["confidence_band"] == "VERY_LOW"),
        ("band", "band_NO_DATA", "无置信信号 (NO_DATA)", "confidence_band == NO_DATA 或缺失",
         df["confidence_band"].isna() | (df["confidence_band"] == "NO_DATA")),
        # ③ MC 判定方向
        ("verdict", "verdict_UP", "MC 判定 UP", "mc_verdict == UP", df["mc_verdict"] == "UP"),
        ("verdict", "verdict_DOWN", "MC 判定 DOWN", "mc_verdict == DOWN", df["mc_verdict"] == "DOWN"),
        ("verdict", "verdict_NO_EDGE", "MC 判定 NO_EDGE（无边际）", "mc_verdict == NO_EDGE",
         df["mc_verdict"] == "NO_EDGE"),
        ("verdict", "verdict_RANGE", "MC 判定 RANGE", "mc_verdict == RANGE",
         df["mc_verdict"] == "RANGE"),
        # ④ 币种组
        ("currency_group", "cg_jpy", "币种组 jpy", "currency_group == jpy", df["currency_group"] == "jpy"),
        ("currency_group", "cg_eur", "币种组 eur", "currency_group == eur", df["currency_group"] == "eur"),
        ("currency_group", "cg_gbp", "币种组 gbp", "currency_group == gbp", df["currency_group"] == "gbp"),
        ("currency_group", "cg_chf", "币种组 chf", "currency_group == chf", df["currency_group"] == "chf"),
        ("currency_group", "cg_commodity", "币种组 commodity（商品货币/USD 主对）",
         "currency_group == commodity", df["currency_group"] == "commodity"),
        # ⑤ 高置信过滤开关
        ("high_confidence", "hc_on", "高置信过滤开 (high_confidence=True, ≥0.55)",
         "high_confidence == True", df["high_confidence"] == True),  # noqa: E712
        ("high_confidence", "hc_off", "高置信过滤关（其余全部）", "high_confidence == False 或不满足阈值",
         ~(df["high_confidence"] == True)),  # noqa: E712
        # ⑥ 组合条件：同向 / 逆向 × 置信档
        ("combo", "aligned_HIGH", "同向 + HIGH", "direction_match=True 且 confidence_band=HIGH",
         (df["direction_match"] == True) & (df["confidence_band"] == "HIGH")),  # noqa: E712
        ("combo", "aligned_MEDIUM", "同向 + MEDIUM", "direction_match=True 且 confidence_band=MEDIUM",
         (df["direction_match"] == True) & (df["confidence_band"] == "MEDIUM")),  # noqa: E712
        ("combo", "aligned_LOW", "同向 + LOW", "direction_match=True 且 confidence_band=LOW",
         (df["direction_match"] == True) & (df["confidence_band"] == "LOW")),  # noqa: E712
        ("combo", "counter_HIGH", "逆向 + HIGH", "direction_match=False 且 confidence_band=HIGH",
         (df["direction_match"] == False) & (df["confidence_band"] == "HIGH")),  # noqa: E712
        ("combo", "counter_MEDIUM", "逆向 + MEDIUM", "direction_match=False 且 confidence_band=MEDIUM",
         (df["direction_match"] == False) & (df["confidence_band"] == "MEDIUM")),  # noqa: E712
        ("combo", "counter_LOW", "逆向 + LOW", "direction_match=False 且 confidence_band=LOW",
         (df["direction_match"] == False) & (df["confidence_band"] == "LOW")),  # noqa: E712
    ]
    return rules


def row(account_group: str, family: str, rule_id: str, label: str, condition: str,
        role: str, sub: pd.DataFrame) -> dict:
    m = metrics(sub)
    return {
        "account_group": account_group,
        "family": family,
        "rule_id": rule_id,
        "rule_label": label,
        "sample_role": role,
        "filter_condition": condition,
        **m,
    }


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(DETAIL)

    # ── 自检：总量与闭合基准 ──────────────────────────────────────
    closed = df[(df["is_active"] == False) & (df["exit_reason"].isin(["TP", "SL"]))].copy()  # noqa: E712
    active = df[df["is_active"] == True]  # noqa: E712
    total_rows = len(df)
    closed_n = len(closed)
    closed_wins = int(closed["win"].sum())
    closed_pl_sum = round(float(closed["closed_pl"].sum()), 2)
    floating_sum = round(float(active["floating_pl"].sum()), 4)
    base = baseline_from_source()

    def _ok(a, b) -> str:
        if a is None or b is None:
            return "—"
        return "✅" if abs(float(a) - float(b)) < 1e-6 else "❌"

    print("=" * 72)
    print("F3-3 R1-L1 方向/置信过滤规则对比 — 自检（对照 all_trades.parquet）")
    print("=" * 72)
    if base:
        print(f"明细总行数            : {total_rows:,}（对照 {base['total_rows']:,}）{_ok(total_rows, base['total_rows'])}")
        print(f"闭合样本 n            : {closed_n:,}（对照 {base['closed_n']:,}）{_ok(closed_n, base['closed_n'])}")
        print(f"闭合胜笔 wins         : {closed_wins:,}（对照 {base['closed_wins']:,}）{_ok(closed_wins, base['closed_wins'])}")
        print(f"闭合 closed_pl 合计   : {closed_pl_sum:,.2f} SGD（对照 {base['closed_pl']:,.2f}）{_ok(closed_pl_sum, base['closed_pl'])}")
    else:
        print("⚠️  未找到 all_trades.parquet，仅打印重算值，跳过对照")
        print(f"明细总行数            : {total_rows:,}")
        print(f"闭合样本 n            : {closed_n:,}")
        print(f"闭合胜笔 wins         : {closed_wins:,}")
        print(f"闭合 closed_pl 合计   : {closed_pl_sum:,.2f} SGD")
    print(f"ACTIVE 浮动 floating  : {floating_sum:,.4f} SGD（描述性单列，不进规则合计）")

    if base and (total_rows != base["total_rows"] or closed_n != base["closed_n"]
                 or closed_wins != base["closed_wins"]
                 or abs(closed_pl_sum - base["closed_pl"]) >= 1e-6):
        print("❌ 基准自检不通过：明细与 all_trades.parquet 不一致（中间产物可能过期），终止。")
        return 1

    rows: list[dict] = []
    rules = build_rules(closed)

    for g in ACCOUNT_GROUPS:
        gdf = closed[closed["account_group"] == g].copy()
        # 基线行：该组全部闭合样本
        rows.append(row(g, "baseline", "baseline", "基线：该组全部闭合样本", "无过滤（TP/SL 闭合口径）",
                        "baseline", gdf))
        for family, rid, label, condition, mask in rules:
            mask_g = mask.reindex(gdf.index, fill_value=False).astype(bool)
            enabled = gdf[mask_g]
            excluded = gdf[~mask_g]
            rows.append(row(g, family, rid, label, condition, "enabled", enabled))
            rows.append(row(g, family, rid, label + "（被剔除对照）", condition, "excluded", excluded))

    out = pd.DataFrame(rows)
    # 列顺序
    cols = ["account_group", "family", "rule_id", "rule_label", "sample_role", "filter_condition",
            "n", "wins", "win_rate_pct", "closed_pl", "gross_profit", "gross_loss",
            "profit_factor", "avg_pl", "eligibility"]
    out = out[cols]
    csv_path = OUT_DIR / "r1_direction_filter.csv"
    out.to_csv(csv_path, index=False, encoding="utf-8-sig")
    print(f"💾 {csv_path}（{len(out)} 行）")

    write_summary(out, closed, total_rows, closed_n, closed_wins, closed_pl_sum,
                  floating_sum, base)
    print("✅ F3-3 规则对比表完成")
    return 0


def _tbl(df: pd.DataFrame, role: str, family: str | None = None, account_group: str = "") -> pd.DataFrame:
    m = (df["sample_role"] == role) & (df["account_group"] == account_group)
    if family:
        m &= df["family"] == family
    t = df[m].copy()
    t = t[["rule_id", "rule_label", "n", "win_rate_pct", "closed_pl",
           "gross_profit", "gross_loss", "profit_factor", "avg_pl", "eligibility"]]
    return t


def write_summary(out: pd.DataFrame, closed: pd.DataFrame, total_rows: int, closed_n: int,
                  closed_wins: int, closed_pl_sum: float, floating_sum: float,
                  base: dict) -> None:
    lines: list[str] = []
    lines += [
        "# F3-3 R1-L1 日频方向 / 置信过滤规则对比（结论摘要）",
        "",
        "> 口径：闭合样本 = `is_active == False` 且 `exit_reason ∈ {TP, SL}`；P&L 主列 `closed_pl`（SGD）。",
        "> `floating_pl`（ACTIVE 浮动）仅描述性单列，不进任何合计与胜率分母；",
        "> `live_101` 与 `live_small_001` 分组分列，**两组 P&L 禁止跨组相加**。",
        "",
        "## 0. 数据基准自检（对照 all_trades.parquet）",
        "",
    ]
    if base:
        lines += [
            "| 指标 | 脚本重算 | all_trades.parquet | 一致 |",
            "| --- | ---: | ---: | :---: |",
            f"| 明细总行数 | {total_rows:,} | {base['total_rows']:,} | {'✅' if total_rows == base['total_rows'] else '❌'} |",
            f"| 闭合样本 n | {closed_n:,} | {base['closed_n']:,} | {'✅' if closed_n == base['closed_n'] else '❌'} |",
            f"| 闭合胜笔 | {closed_wins:,} | {base['closed_wins']:,} | {'✅' if closed_wins == base['closed_wins'] else '❌'} |",
            f"| 闭合 closed_pl 合计 (SGD) | {closed_pl_sum:,.2f} | {base['closed_pl']:,.2f} | "
            f"{'✅' if abs(closed_pl_sum - base['closed_pl']) < 1e-6 else '❌'} |",
            f"| ACTIVE 浮动 floating_pl (SGD，单列) | {floating_sum:,.4f} | — | — |",
            "",
            "对照口径与规则表一致；规则表全部以本脚本重算值为准。",
            "",
        ]
    else:
        lines += [
            f"- 未找到 all_trades.parquet，跳过对照；明细总行数 {total_rows:,}，闭合 n {closed_n:,}，"
            f"闭合胜笔 {closed_wins:,}，闭合 closed_pl {closed_pl_sum:,.2f} SGD。",
            "",
        ]
    lines += [
        "## 样本量资格标注约定",
        "",
        "- **可结论**：n ≥ 1,000，可在本口径下陈述方向性结论；",
        "- **有限参考**：300 ≤ n < 1,000，仅作辅助参考，不外推为稳定规律；",
        "- **不结论**：n < 300，样本不足，不据此调整任何规则参数。",
        "",
    ]

    family_titles = [
        ("direction", "① 信号方向一致性（direction_match）"),
        ("band", "② 置信档（confidence_band）"),
        ("verdict", "③ MC 判定（mc_verdict）"),
        ("currency_group", "④ 币种组（currency_group）"),
        ("high_confidence", "⑤ 高置信过滤开关（high_confidence ≥ 0.55）"),
        ("combo", "⑥ 组合条件（同向 / 逆向 × 置信档）"),
    ]

    for g in ACCOUNT_GROUPS:
        base = out[(out["account_group"] == g) & (out["sample_role"] == "baseline")].iloc[0]
        lines += [
            f"## 账户组 `{g}`",
            "",
            "### 基线（无过滤，全部闭合样本）",
            "",
            "| n | 胜率% | closed_pl (SGD) | 毛盈利 | 毛亏损 | PF | 平均每笔 | 资格 |",
            "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
            f"| {int(base['n']):,} | {base['win_rate_pct']:.2f} | {base['closed_pl']:,.2f} | "
            f"{base['gross_profit']:,.2f} | {base['gross_loss']:,.2f} | {base['profit_factor']} | "
            f"{base['avg_pl']:.4f} | {base['eligibility']} |",
            "",
        ]
        for fam, title in family_titles:
            t = _tbl(out, "enabled", fam, g)
            if t.empty or t["n"].max() == 0:
                continue
            lines += [f"### {title} — 规则启用样本", ""]
            lines += ["| rule_id | 条件 | n | 胜率% | closed_pl | PF | 平均每笔 | 资格 |",
                      "| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |"]
            for _, r in t.iterrows():
                lines.append(
                    f"| {r['rule_id']} | {r['rule_label']} | {int(r['n']):,} | {r['win_rate_pct']:.2f} | "
                    f"{r['closed_pl']:,.2f} | {r['profit_factor']} | {r['avg_pl']:.4f} | {r['eligibility']} |"
                )
            # 剔除对照
            tx = _tbl(out, "excluded", fam, g)
            lines += ["", "<details><summary>被规则剔除样本对照（启用前 vs 启用后可比口径）</summary>", "",
                      "| rule_id | 剔除 n | 剔除胜率% | 剔除 closed_pl | 剔除 PF | 资格 |",
                      "| --- | ---: | ---: | ---: | ---: | --- |"]
            for _, r in tx.iterrows():
                lines.append(
                    f"| {r['rule_id']} | {int(r['n']):,} | {r['win_rate_pct']:.2f} | "
                    f"{r['closed_pl']:,.2f} | {r['profit_factor']} | {r['eligibility']} |"
                )
            lines += ["</details>", ""]

    lines += [
        "## 结论措辞与使用限制",
        "",
        "1. 仅「可结论」档（n≥1,000）可陈述方向性判断；「有限参考」档只描述当期表现，",
        "   不外推为稳定边际；「不结论」档不参与任何参数决策。",
        "2. 本表为**历史闭合样本的事后分组统计**，不是前向回测；过滤规则未扣除滑点、",
        "   点差与执行延迟，不能直接等同于实盘可执行收益。",
        "3. `live_small_001` 为小额仓（units=4），P&L 量级与 `live_101`（units≈10,000）不可比、不可加总。",
        "4. R1-L2（M30/H1 高频滚动相关性版本）本期**不开发**：缺 OANDA v20 K 线 token、",
        "   本地 M30/H1 K 线管道与 `.env` 配置；详见 `r1_l2_feasibility.md`。",
        "",
    ]
    (OUT_DIR / "r1_direction_filter_summary.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"💾 {OUT_DIR / 'r1_direction_filter_summary.md'}")


if __name__ == "__main__":
    raise SystemExit(main())
