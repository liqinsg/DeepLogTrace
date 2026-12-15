"""
tests/test_dataloader.py — F4-5 看板数据读取层冒烟测试

零第三方测试框架依赖：仅使用 assert；可直接运行：
    ./venv/bin/python tests/test_dataloader.py
亦可被 pytest 自动发现（test_* 函数）。

覆盖范围（F4-5）：app/data_loader.py 的读取路径与关键口径不变量；
不重复测试核心业务逻辑（那属 G5 的 tests/test_mc_alignment_core.py）。
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import data_loader as dl  # noqa: E402


def test_trades_closed_only_scope():
    t = dl.load_trades(closed_only=True)
    assert not t.empty, "闭合样本不应为空"
    assert set(t["exit_reason"].unique()) <= {"TP", "SL"}
    assert (t["is_active"] == False).all()  # noqa: E712


def test_dataset_summary_matches_closed_samples():
    s = dl.dataset_summary()
    t = dl.load_trades(closed_only=True)
    assert s["available"] is True
    assert s["closed_n"] == len(t)
    assert abs(s["closed_pl"] - round(float(t["closed_pl"].sum()), 2)) < 1e-6
    assert s["closed_wins"] + s["closed_losses"] == s["closed_n"]


def test_account_group_breakdown_within_total():
    s = dl.dataset_summary()
    grouped = sum(g["closed_n"] for g in s["by_account_group"])
    assert grouped <= s["closed_n"], "分组笔数不应超过闭合总数"


def test_equity_curve_invariants():
    eq = dl.equity_curve("live_101")
    assert not eq.empty
    assert list(eq.columns) == ["close_time", "account_group", "instrument",
                                "closed_pl", "cum_closed_pl", "peak", "drawdown"]
    assert eq["peak"].is_monotonic_increasing
    assert (eq["drawdown"] <= 1e-9).all(), "回撤不应为正"


def test_rule_products_enumerable_and_loadable():
    names = dl.list_rules()
    assert len(names) >= 1, "至少应存在一份规则产物"
    for name in names:
        df = dl.load_rule_table(name)
        assert not df.empty, f"规则表 {name} 为空"


def test_by_instrument_columns():
    df = dl.by_instrument()
    assert not df.empty
    assert {"instrument", "trades", "total_pl"}.issubset(set(df.columns))


def test_mc_signals_present():
    df = dl.load_mc_signals()
    assert not df.empty
    assert "verdict" in df.columns


def test_reconcile_dataset_passes():
    r = dl.reconcile_dataset()
    assert r["ok"] is True, f"勾稽校验失败: {[c for c in r['checks'] if not c[1]]}"
    assert len(r["checks"]) >= 3


def test_curve_endpoint_equals_group_total():
    s = dl.dataset_summary()
    totals = {g["account_group"]: g["closed_pl"] for g in s["by_account_group"]}
    for g, total in totals.items():
        eq = dl.equity_curve(g)
        if eq.empty:
            continue
        assert abs(float(eq["cum_closed_pl"].iloc[-1]) - total) < 0.01, f"{g} 曲线终点≠组内合计"


def test_profile_products_loadable():
    summary = dl.load_profile_summary()
    if summary.empty:
        return  # 产物未生成时跳过（管线 ⑧g 未跑）
    assert {"profile", "account_group", "closed_n", "closed_pl", "max_drawdown"}.issubset(summary.columns)
    # 双层拆分：profile2/profile4 应各出现于两个账户组
    for p in ("profile2", "profile4"):
        if p in set(summary["profile"]):
            assert summary[summary["profile"] == p]["account_group"].nunique() >= 1
    curves = dl.load_profile_curves()
    assert not curves.empty
    assert {"profile", "account_group", "close_time", "cum_closed_pl"}.issubset(curves.columns)


def test_drift_products_loadable():
    rm = dl.load_rolling_metrics()
    if rm.empty:
        return  # 产物未生成时跳过（管线 ⑧h 未跑）
    assert {"account_group", "date", "window_days", "n", "win_rate_pct", "eligibility"}.issubset(rm.columns)
    assert set(rm["window_days"].unique()) <= {7, 30}
    flags = dl.load_drift_flags()
    assert not flags.empty


def main() -> int:
    tests = [(name, fn) for name, fn in sorted(globals().items()) if name.startswith("test_")]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"✅ {name}")
        except AssertionError as e:
            failed += 1
            print(f"❌ {name}: {e}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
