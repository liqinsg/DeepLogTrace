"""
tests/test_mc_alignment_core.py — F2-2 共享对齐引擎单元测试

零第三方测试框架依赖：仅使用 assert；可直接运行：
    ./venv/bin/python tests/test_mc_alignment_core.py
亦可被 pytest 自动发现（test_* 函数）。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from mc_alignment_core import (  # noqa: E402
    align_trades,
    confidence_band,
    find_mc_signal,
    normalize_pair,
)


def _mc_frame() -> pd.DataFrame:
    df = pd.DataFrame([
        {"timestamp": pd.Timestamp("2026-11-10T00:00:00Z"), "pair": "EURUSD=X",
         "verdict": "UP", "argmax": "UP", "edge_value": 0.60, "confidence": 0.60,
         "fib_zone": "above_05", "fib_action": "long_bias"},
        {"timestamp": pd.Timestamp("2026-11-10T12:00:00Z"), "pair": "EURUSD=X",
         "verdict": "DOWN", "argmax": "DOWN", "edge_value": 0.50, "confidence": 0.50,
         "fib_zone": "below_618", "fib_action": "short_bias"},
        {"timestamp": pd.Timestamp("2026-11-10T12:00:00Z"), "pair": "GBPUSD=X",
         "verdict": "DOWN", "argmax": "DOWN", "edge_value": 0.70, "confidence": 0.70,
         "fib_zone": None, "fib_action": None},
    ])
    df["pair_short"] = df["pair"].apply(normalize_pair)
    return df


def _trade(instrument: str, direction: str, open_time: str, pl: float = -1.0) -> dict:
    return {
        "trade_id": 1, "instrument": instrument, "direction": direction, "units": 10000,
        "entry_price": 1.1, "realized_pl": pl, "exit_reason": "SL",
        "open_time": open_time, "close_time": open_time, "account": "101-x", "profile": "profile1",
    }


# ─── 1. 品种归一化 ────────────────────────────────────────────────
def test_normalize_pair_variants():
    assert normalize_pair("EUR_USD") == "EURUSD"
    assert normalize_pair("EURUSD=X") == "EURUSD"
    assert normalize_pair("eur/usd") == "EURUSD"
    assert normalize_pair(" EUR-USD ") == "EURUSD"
    assert normalize_pair("GBPJPY=X") == "GBPJPY"


# ─── 2. 置信分档边界 ──────────────────────────────────────────────
def test_confidence_band_thresholds():
    assert confidence_band(0.55) == "HIGH"
    assert confidence_band(0.72) == "HIGH"
    assert confidence_band(0.45) == "MEDIUM"
    assert confidence_band(0.44) == "LOW"
    assert confidence_band(0.30) == "LOW"
    assert confidence_band(0.20) == "VERY_LOW"
    assert confidence_band(None) == "NO_DATA"
    assert confidence_band(float("nan")) == "NO_DATA"


# ─── 3. 前置信号选择：取最新且不使用未来信号 ──────────────────────
def test_find_uses_latest_prior_not_future():
    mc = _mc_frame()
    # 11:00 开仓 → 只能取 00:00 的 UP 信号（12:00 的 DOWN 是未来）
    sig = find_mc_signal(mc, "EUR_USD", pd.Timestamp("2026-11-10T11:00:00Z"))
    assert sig is not None and sig["argmax"] == "UP"
    # 13:00 开仓 → 取 12:00 的 DOWN 信号
    sig = find_mc_signal(mc, "EUR_USD", pd.Timestamp("2026-11-10T13:00:00Z"))
    assert sig is not None and sig["argmax"] == "DOWN"


def test_find_no_prior_strict_vs_fallback():
    mc = _mc_frame()
    early = pd.Timestamp("2026-09-01T00:00:00Z")
    assert find_mc_signal(mc, "EUR_USD", early) is None
    sig = find_mc_signal(mc, "EUR_USD", early, allow_fallback=True)
    assert sig is not None and sig["argmax"] == "UP"


# ─── 4. 对齐结果字段与方向判定 ────────────────────────────────────
def test_align_matched_fields_and_direction():
    mc = _mc_frame()
    trades = pd.DataFrame([_trade("EUR_USD", "short", "2026-11-10T13:00:00Z")])
    out = align_trades(mc, trades).iloc[0]
    assert bool(out["mc_found"]) is True
    assert out["match_status"] == "MATCHED"
    assert out["mc_direction"] == "DOWN"
    assert bool(out["direction_match"]) is True        # short ↔ DOWN
    assert out["confidence_band"] == "MEDIUM"          # 0.50 ∈ [0.45, 0.55)
    assert float(out["signal_age_hours"]) == 1.0
    # long 开在 DOWN 信号后 → 反向
    trades_long = pd.DataFrame([_trade("EUR_USD", "long", "2026-11-10T13:00:00Z")])
    out2 = align_trades(mc, trades_long).iloc[0]
    assert bool(out2["direction_match"]) is False


def test_align_no_prior_and_no_pair_status():
    mc = _mc_frame()
    # 早于全部信号 → NO_PRIOR_SIGNAL
    early = pd.DataFrame([_trade("GBP_USD", "long", "2026-09-01T00:00:00Z")])
    out = align_trades(mc, early).iloc[0]
    assert bool(out["mc_found"]) is False
    assert out["match_status"] == "NO_PRIOR_SIGNAL"
    assert out["confidence_band"] == "NO_DATA"
    # 数据集中不存在的品种 → NO_PAIR
    unknown = pd.DataFrame([_trade("XYZ_ABC", "long", "2026-11-10T13:00:00Z")])
    out2 = align_trades(mc, unknown).iloc[0]
    assert bool(out2["mc_found"]) is False
    assert out2["match_status"] == "NO_PAIR"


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
