"""
tests/test_api.py — F4-5 API 只读端点冒烟测试

零第三方测试框架依赖：仅使用 assert + fastapi.testclient（依赖 httpx）；可直接运行：
    ./venv/bin/python tests/test_api.py
亦可被 pytest 自动发现（test_* 函数）。

覆盖范围（F4-5）：app/api.py 四个只读端点返回状态与关键数字与数据层一致；
每个断言独立解析一次 JSON，不跨用例保留状态。
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app import data_loader as dl  # noqa: E402
from app.api import app  # noqa: E402

client = TestClient(app)


def test_health_ok():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_trades_summary_matches_loader():
    r = client.get("/api/trades/summary")
    assert r.status_code == 200
    j = r.json()
    s = dl.dataset_summary()
    assert j["closed_n"] == s["closed_n"]
    assert j["closed_pl"] == s["closed_pl"]
    assert j["win_rate_closed_pct"] == s["win_rate_closed_pct"]


def test_by_instrument_respects_limit():
    r = client.get("/api/trades/by-instrument", params={"limit": 5})
    assert r.status_code == 200
    j = r.json()
    assert j["count"] >= 1
    assert len(j["rows"]) <= 5
    assert "instrument" in j["rows"][0]


def test_mc_signals_distribution():
    r = client.get("/api/mc/signals")
    assert r.status_code == 200
    j = r.json()
    assert j["total"] > 0
    assert isinstance(j["by_verdict"], dict) and j["by_verdict"]


def test_alignment_report_bands():
    r = client.get("/api/alignment/report")
    assert r.status_code == 200
    j = r.json()
    assert j["closed_n"] > 0
    bands = {b["confidence_band"] for b in j["by_confidence_band"]}
    assert "MEDIUM" in bands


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
