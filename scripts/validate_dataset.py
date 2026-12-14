#!/usr/bin/env python3
"""
validate_dataset.py — F1-5 交易数据集质量校验器

职责：
  对 all_trades.parquet（及 performance_summary.csv）做结构性与口径检查，
  区分 FAIL（必须修复，退出码 1）与 WARN（提示关注，退出码 0）。

检查分级：
  FAIL  必填列缺失 / P&L 不可用 / 时间戳不可解析 / 枚举值越界 / 主键字段全空
  WARN  重复 trade_id、止损止盈价缺失、SL 行非负 P&L、ACTIVE 占比与浮动合计、
        日期范围异常、账户分组计数（D2 口径确认前仅统计不下结论）

用法：
  python scripts/validate_dataset.py                      # 校验默认产物
  python scripts/validate_dataset.py --input path.parquet   # 校验指定文件
  python scripts/validate_dataset.py --json-out path.json # 自定义机器可读报告

退出码：0 = 通过（可带 WARN）；1 = 存在 FAIL 项。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "data" / "processed" / "ai_training_cnn" / "all_trades.parquet"
DEFAULT_SUMMARY = ROOT / "data" / "processed" / "ai_training_cnn" / "performance_summary.csv"
DEFAULT_JSON_OUT = ROOT / "data" / "processed" / "validation_report.json"

REQUIRED_COLUMNS = [
    "trade_id", "instrument", "direction", "units",
    "entry_price", "realized_pl", "exit_reason",
    "open_time", "close_time", "account", "profile",
]
ALLOWED_EXIT_REASON = {"TP", "SL", "ACTIVE"}
ALLOWED_PROFILE = {"profile1", "profile2", "profile3", "profile4"}
ALLOWED_DIRECTION = {"long", "short"}
# 合理日期窗口：策略数据始于 2026-10；上限允许 1 天时钟偏移
DATE_LOWER = pd.Timestamp("2026-10-01", tz="UTC")
DATE_UPPER = pd.Timestamp.now("UTC") + pd.Timedelta(days=1)


def classify_account(account: str) -> str:
    """账户分组（D2 2026-12-14 正式口径）：
    101 前缀 → live_101（标准仓，units 主力 10,000，SGD 等值）
    001 前缀 → live_small_001（真金小额仓，units 1/2/4/1,000 混合，非模拟/shadow）
    其余    → ungrouped（校验 WARN，禁止静默并入合计）
    """
    a = str(account)
    if a.startswith("101"):
        return "live_101"
    if a.startswith("001"):
        return "live_small_001"
    return "ungrouped"


def run_checks(df: pd.DataFrame, summary: pd.DataFrame | None) -> dict:
    fails: list[dict] = []
    warns: list[dict] = []

    def fail(code: str, msg: str, detail=None):
        fails.append({"code": code, "message": msg, "detail": detail})

    def warn(code: str, msg: str, detail=None):
        warns.append({"code": code, "message": msg, "detail": detail})

    n = len(df)

    # ── 1. 必填列 ──────────────────────────────────────────────
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        fail("MISSING_COLUMN", f"缺少必填列: {missing}", missing)
        return {"fails": fails, "warns": warns, "rows": n}

    # ── 2. realized_pl 合法性 ──────────────────────────────────
    pl = pd.to_numeric(df["realized_pl"], errors="coerce")
    pl_nan_rate = pl.isna().mean()
    if pl_nan_rate > 0.05:
        fail("PL_INVALID", f"realized_pl 不可解析占比 {pl_nan_rate:.1%} > 5%",
             {"nan_rows": int(pl.isna().sum())})
    elif pl_nan_rate > 0:
        warn("PL_NAN", f"realized_pl 存在 {int(pl.isna().sum())} 个空值",
             {"nan_rows": int(pl.isna().sum())})

    # ── 3. 时间戳解析 ─────────────────────────────────────────
    ot = pd.to_datetime(df["open_time"], utc=True, errors="coerce")
    ot_bad = ot.isna().sum()
    if ot_bad / n > 0.01:
        fail("OPEN_TIME_INVALID", f"open_time 不可解析占比 {ot_bad/n:.1%} > 1%",
             {"bad_rows": int(ot_bad)})
    elif ot_bad > 0:
        warn("OPEN_TIME_NAN", f"open_time 空值 {int(ot_bad)} 行", {"bad_rows": int(ot_bad)})

    out_of_range = ((ot < DATE_LOWER) | (ot > DATE_UPPER)).fillna(False)
    if out_of_range.any():
        warn("DATE_OUT_OF_RANGE", f"{int(out_of_range.sum())} 行 open_time 超出合理窗口",
             {"min": str(ot.min()), "max": str(ot.max())})

    # ── 4. 枚举字段 ─────────────────────────────────────────────
    bad_exit = sorted(set(df["exit_reason"].dropna()) - ALLOWED_EXIT_REASON)
    if bad_exit:
        fail("EXIT_REASON_ENUM", f"exit_reason 出现枚举外值: {bad_exit}", bad_exit)

    bad_profile = sorted(set(df["profile"].dropna().astype(str)) - ALLOWED_PROFILE)
    if bad_profile:
        fail("PROFILE_ENUM", f"profile 出现枚举外值: {bad_profile}", bad_profile)

    bad_direction = sorted(set(df["direction"].dropna().astype(str).str.lower()) - ALLOWED_DIRECTION)
    if bad_direction:
        warn("DIRECTION_ENUM", f"direction 非标准值: {bad_direction}", bad_direction)

    # ── 5. 品种主键可用性 ──────────────────────────────────────
    if df["instrument"].isna().any() or (df["instrument"].astype(str).str.strip() == "").any():
        fail("INSTRUMENT_EMPTY", "存在 instrument 为空的行")

    dup_keys = df.duplicated(subset=["account", "trade_id"]).sum()
    if dup_keys > 0:
        warn("TRADE_ID_NOT_UNIQUE",
             f"(account, trade_id) 重复 {int(dup_keys)} 行；trade_id 为组内/日内序号，禁止单独作为主键",
             {"duplicate_rows": int(dup_keys)})

    # ── 6. SL/TP 价格缺失（预期集中在 shadow 账户，不判失败）─────
    for col in ["sl_price", "tp_price"]:
        if col in df.columns:
            missing_price = int(df[col].isna().sum())
            if missing_price > 0:
                by_group = df.assign(_g=df["account"].map(classify_account)) \
                             .groupby("_g")[col].apply(lambda s: int(s.isna().sum())).to_dict()
                warn("PRICE_MISSING", f"{col} 缺失 {missing_price} 行",
                     {"by_account_group": by_group})

    # ── 7. 出场原因与 P&L 符号一致性 ───────────────────────────
    sl = df[df["exit_reason"] == "SL"]
    sl_nonnegative = int((pd.to_numeric(sl["realized_pl"], errors="coerce") >= 0).sum())
    if sl_nonnegative > 0:
        warn("SL_NON_LOSS", f"{sl_nonnegative} 笔 SL 出场 P&L ≥ 0（部分平仓/费用调整？需人工复核）",
             {"rows": sl.index[pd.to_numeric(sl["realized_pl"], errors="coerce") >= 0].tolist()[:20]})

    tp = df[df["exit_reason"] == "TP"]
    tp_nonpositive = int((pd.to_numeric(tp["realized_pl"], errors="coerce") <= 0).sum())
    if tp_nonpositive > 0:
        warn("TP_NON_PROFIT", f"{tp_nonpositive} 笔 TP 出场 P&L ≤ 0", {"rows": int(tp_nonpositive)})

    # ── 8. 账户分组与 ACTIVE 正式口径（D2 2026-12-14 确认）─────────
    if "account_group" not in df.columns:
        fail("ACCOUNT_GROUP_MISSING",
             "明细表缺少 account_group 列（F1-2 v2 产物必须包含；规则见 SCHEMA §2）")
    else:
        expected = df["account"].map(classify_account)
        mismatch = int((expected != df["account_group"]).sum())
        ungrouped = int((df["account_group"] == "ungrouped").sum())
        if mismatch > 0 or ungrouped > 0:
            warn("UNGROUPED_ACCOUNT",
                 f"账户分组不一致 {mismatch} 行 / ungrouped {ungrouped} 行；新增账户前缀需先登记规则",
                 {"mismatch_rows": mismatch, "ungrouped_rows": ungrouped})
        groups = df["account_group"].value_counts().to_dict()
        warn("ACCOUNT_GROUPS",
             "账户分组（正式口径：101→live_101 标准仓；001→live_small_001 真金小额仓，非模拟）",
             groups)

    active = df[df["exit_reason"] == "ACTIVE"]
    # 闭合 / 浮动勾稽：closed_pl + floating_pl ≈ realized_pl
    if {"closed_pl", "floating_pl"}.issubset(df.columns):
        gap = abs(float(df["closed_pl"].sum() + df["floating_pl"].sum()
                        - pd.to_numeric(df["realized_pl"], errors="coerce").sum()))
        if gap > 1.0:
            fail("PLO_SPLIT_GAP", f"closed_pl + floating_pl 与 realized_pl 相差 {gap:.2f}（>1 SGD）",
                 {"gap": round(gap, 2)})
        else:
            warn("ACTIVE_CONVENTION",
                 f"ACTIVE {len(active)} 笔（{len(active)/n:.1%}）浮动 P&L {active['realized_pl'].sum():.2f} SGD；"
                 "正式口径：闭合 TP/SL 计入总 P&L 与胜率分母，ACTIVE 浮动单列、不并入；"
                 "勾稽差 {:.4f} SGD".format(gap),
                 {"active_rows": int(len(active)),
                  "floating_pl_sum": round(float(active["realized_pl"].sum()), 4),
                  "closed_pl_sum": round(float(df["closed_pl"].sum()), 4)})
    else:
        warn("ACTIVE_CONVENTION",
             f"缺少 closed_pl/floating_pl 拆分列；ACTIVE {len(active)} 笔浮动 {active['realized_pl'].sum():.2f} SGD，"
             "重跑 analyze_trades.py 生成 v2 明细",
             {"active_rows": int(len(active))})

    # ── 9. 汇总表交叉校验 ───────────────────────────────────────
    if summary is not None and not summary.empty:
        summary_profiles = set(summary.get("name", pd.Series()).astype(str))
        missing_profiles = ALLOWED_PROFILE - summary_profiles
        if missing_profiles:
            warn("SUMMARY_PROFILE_MISSING", f"performance_summary 缺少 profile: {missing_profiles}",
                 sorted(missing_profiles))
        summary_total = int(summary["total_trades"].sum()) if "total_trades" in summary else None
        if summary_total is not None and summary_total != n:
            warn("SUMMARY_ROW_MISMATCH",
                 f"汇总表笔数 {summary_total} 与明细表 {n} 不一致",
                 {"summary_rows": summary_total, "detail_rows": n})

    return {"fails": fails, "warns": warns, "rows": n}


def main() -> int:
    parser = argparse.ArgumentParser(description="DeepLogTrace 交易数据集质量校验（F1-5）")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="交易明细 parquet/csv")
    parser.add_argument("--summary", type=Path, default=DEFAULT_SUMMARY, help="performance_summary.csv")
    parser.add_argument("--json-out", type=Path, default=DEFAULT_JSON_OUT, help="机器可读报告输出路径")
    args = parser.parse_args()

    if not args.input.exists():
        print(f"❌ 找不到数据文件: {args.input}")
        return 1

    if args.input.suffix == ".csv":
        df = pd.read_csv(args.input)
    else:
        df = pd.read_parquet(args.input)

    summary = None
    if args.summary.exists():
        summary = pd.read_csv(args.summary)

    result = run_checks(df, summary)
    fails, warns, n = result["fails"], result["warns"], result["rows"]

    print("=" * 72)
    print(f"🧪 数据集质量校验 — {args.input.name}  |  行数: {n:,}")
    print("=" * 72)
    for w in warns:
        print(f"⚠️  [WARN] {w['code']}: {w['message']}")
        if w.get("detail"):
            print(f"         {w['detail']}")
    for f in fails:
        print(f"❌  [FAIL] {f['code']}: {f['message']}")
        if f.get("detail"):
            print(f"         {f['detail']}")

    print("-" * 72)
    status = "FAIL" if fails else ("PASS (with warnings)" if warns else "PASS")
    print(f"结果: {status} | FAIL {len(fails)} 项 · WARN {len(warns)} 项")

    report = {"status": status, "rows": n, "fails": fails, "warns": warns,
              "input": str(args.input)}
    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"💾 报告 → {args.json_out}")

    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
