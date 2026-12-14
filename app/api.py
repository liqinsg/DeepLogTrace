"""
DeepLogTrace — FastAPI Service Layer（F4-3：只读真实端点，无下单/写入）

端点：
  · GET /health                   服务与平台信息
  · GET /api/trades/summary       交易总体口径摘要（D2 闭合样本）
  · GET /api/trades/by-instrument 品种盈亏
  · GET /api/mc/signals           MC 信号分布（verdict / above_threshold）
  · GET /api/alignment/report     MC×交易对齐：置信分层 × 胜率 + 高置信反事实

数据经 app/data_loader.py 读取 data/processed/ 产物，全部只读。
"""

from __future__ import annotations

import platform
import sys
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).parent.parent))

from app import data_loader as dl  # noqa: E402

# ── Platform detection ─────────────────────────────────────
IS_MAC = platform.system() == "Darwin"

app = FastAPI(
    title="DeepLogTrace API",
    description="FX × MC 交易复盘工作台 — 只读数据接口",
    version="0.2.0",
)


class HealthResponse(BaseModel):
    status: str
    platform: str
    mlx_available: bool
    version: str


@app.get("/", include_in_schema=False)
async def root():
    return {"name": "DeepLogTrace API", "docs": "/docs", "health": "/health"}


@app.get("/health", response_model=HealthResponse)
async def health_check():
    """服务健康 & 平台信息"""
    mlx_avail = False
    if IS_MAC:
        try:
            import mlx.core as mx  # noqa: F401
            mlx_avail = True
        except ImportError:
            pass
    return HealthResponse(
        status="ok",
        platform=f"{platform.system()} {platform.machine()}",
        mlx_available=mlx_avail,
        version="0.2.0",
    )


@app.get("/api/trades/summary")
async def trades_summary():
    """交易总体口径摘要（TP/SL 闭合样本；浮动 P&L 单列）。"""
    s = dl.dataset_summary()
    if not s.get("available"):
        raise HTTPException(status_code=503, detail="all_trades.parquet 未就绪，请先运行 run_pipeline.sh")
    return s


@app.get("/api/trades/by-instrument")
async def trades_by_instrument(limit: int = 50):
    """品种盈亏（闭合口径），按净 P&L 降序。"""
    df = dl.by_instrument()
    if df.empty:
        raise HTTPException(status_code=503, detail="品种汇总不可用")
    return {"count": int(len(df)), "rows": df.head(limit).to_dict(orient="records")}


@app.get("/api/mc/signals")
async def mc_signals():
    """MC 信号分布：verdict 计数 + above_threshold 计数。"""
    df = dl.load_mc_signals()
    if df.empty:
        raise HTTPException(status_code=503, detail="mc_analysis_report.csv 未就绪")
    by_verdict = df["verdict"].value_counts().to_dict() if "verdict" in df else {}
    return {
        "total": int(len(df)),
        "pairs": int(df["pair"].nunique()) if "pair" in df else 0,
        "by_verdict": {str(k): int(v) for k, v in by_verdict.items()},
        "above_threshold": int(df["above_threshold"].sum()) if "above_threshold" in df else 0,
    }


@app.get("/api/alignment/report")
async def alignment_report():
    """MC×交易对齐报告：置信分层 × 胜率/P&L + 高置信（≥0.55）反事实子集。"""
    rep = dl.load_alignment_report()
    if rep.empty:
        raise HTTPException(status_code=503, detail="mc_trade_full_report.csv 未就绪")
    closed = rep[(rep["is_active"] == False) & rep["exit_reason"].isin(["TP", "SL"])].copy()  # noqa: E712
    band = closed.groupby("confidence_band").agg(
        n=("win", "size"), wins=("win", "sum"), closed_pl=("closed_pl", "sum"),
    ).reset_index()
    band["win_rate_pct"] = (band["wins"] / band["n"] * 100).round(2)
    band["closed_pl"] = band["closed_pl"].round(2)
    hc = closed[closed["high_confidence"] == True]  # noqa: E712
    return {
        "closed_n": int(len(closed)),
        "by_confidence_band": band.to_dict(orient="records"),
        "high_confidence": {
            "n": int(len(hc)),
            "win_rate_pct": round(float(hc["win"].mean()) * 100, 2) if len(hc) else None,
            "closed_pl": round(float(hc["closed_pl"].sum()), 2) if len(hc) else 0.0,
        },
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8123, reload=True)
