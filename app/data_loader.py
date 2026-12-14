"""
app/data_loader.py — F4-2 看板 / API 共用的只读数据读取层

直接读取 data/processed/ 下的 parquet / csv 产物，不经过 API 也可独立使用；
列名口径以 docs/SCHEMA.md 为准。所有函数返回 pandas.DataFrame / dict，产物缺失时
返回空对象（并在 stderr 记录一次），不抛异常，保证看板与 API 在部分产物缺失时仍可启动。

只读约束：本模块不写任何文件、不发起交易动作。
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
PROCESSED = BASE_DIR / "data" / "processed"
CNN_DIR = PROCESSED / "ai_training_cnn"
MC_DIR = PROCESSED / "mc"
RULES_DIR = PROCESSED / "rules"
WIN_SIZING_DIR = PROCESSED / "win_sizing"

# D2：闭合样本口径 = is_active == False 且 exit_reason ∈ {TP, SL}
CLOSED_EXITS = ("TP", "SL")
ACCOUNT_GROUPS = ["live_101", "live_small_001"]


def _read(path: Path) -> pd.DataFrame:
    """按扩展名读取 parquet / csv；缺失或读取失败返回空 DataFrame。"""
    p = Path(path)
    if not p.exists():
        print(f"⚠️  data_loader: 产物缺失 {p}")
        return pd.DataFrame()
    try:
        return pd.read_parquet(p) if p.suffix == ".parquet" else pd.read_csv(p)
    except Exception as e:  # 损坏文件不应拖垮看板
        print(f"⚠️  data_loader: 读取失败 {p}: {str(e)[:120]}")
        return pd.DataFrame()


# ── 交易明细 ─────────────────────────────────────────────────────────────
@lru_cache(maxsize=8)
def load_trades(closed_only: bool = True) -> pd.DataFrame:
    """交易明细（all_trades.parquet）。closed_only=True 仅返回 TP/SL 闭合样本。"""
    df = _read(CNN_DIR / "all_trades.parquet")
    if df.empty:
        return df
    for c in ("open_time", "close_time"):
        if c in df.columns:
            df[c] = pd.to_datetime(df[c], utc=True, errors="coerce")
    if closed_only:
        df = df[(df["is_active"] == False) & df["exit_reason"].isin(CLOSED_EXITS)].copy()  # noqa: E712
    return df


@lru_cache(maxsize=4)
def load_alignment_report() -> pd.DataFrame:
    """MC × 交易对齐明细（含 confidence_band / direction_match / currency_group 等）。"""
    df = _read(MC_DIR / "mc_trade_full_report.csv")
    if not df.empty:
        for c in ("open_time", "close_time"):
            if c in df.columns:
                df[c] = pd.to_datetime(df[c], utc=True, errors="coerce")
    return df


# ── 汇总表 ───────────────────────────────────────────────────────────────
def load_performance_summary() -> pd.DataFrame:
    return _read(CNN_DIR / "performance_summary.csv")


def load_account_group_summary() -> pd.DataFrame:
    return _read(CNN_DIR / "account_group_summary.csv")


def load_instrument_analysis() -> pd.DataFrame:
    return _read(CNN_DIR / "instrument_analysis.csv")


def load_session_analysis() -> pd.DataFrame:
    return _read(CNN_DIR / "session_analysis.csv")


def load_mc_signals() -> pd.DataFrame:
    """MC 信号快照（mc_analysis_report.csv，30 品种）。"""
    df = _read(MC_DIR / "mc_analysis_report.csv")
    if not df.empty and "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True, errors="coerce")
    return df


# ── 规则产物（F3-3 ~ F3-6）───────────────────────────────────────────────
RULESET_FILES = {
    "R1-L1 方向/置信过滤": "r1_direction_filter.csv",
    "R1-L2 高频技术指标": "r1_direction_filter_hf.csv",
    "R1-L1×R1-L2 组合": "r1_direction_filter_combo.csv",
    "R3 回撤熔断": "r3_drawdown_breaker.csv",
    "仓位管理 S1/S2/S3": "sizing_rules.csv",
    "样本内外切分验证": "validation_split.csv",
}


def list_rules() -> list[str]:
    """返回实际存在产物的规则表名。"""
    return [name for name, fn in RULESET_FILES.items() if (RULES_DIR / fn).exists()]


def load_rule_table(name: str) -> pd.DataFrame:
    fn = RULESET_FILES.get(name)
    if not fn:
        return pd.DataFrame()
    return _read(RULES_DIR / fn)


# ── 派生：闭合权益曲线（累计 closed_pl + 回撤）────────────────────────────
def equity_curve(account_group: str | None = None) -> pd.DataFrame:
    """按 close_time 升序累计闭合 closed_pl，输出累计曲线与运行回撤。

    注意：这是**闭合 P&L 累计曲线**，不是账户权益曲线（无起始资金/余额序列，
    见 F1-3 阻塞说明）；回撤为累计曲线的峰谷差，非账户级权益回撤。
    """
    df = load_trades(closed_only=True)
    if df.empty:
        return df
    if account_group:
        df = df[df["account_group"] == account_group]
    df = df.sort_values("close_time").reset_index(drop=True)
    df["cum_closed_pl"] = df["closed_pl"].astype(float).cumsum()
    df["peak"] = df["cum_closed_pl"].cummax()
    df["drawdown"] = df["cum_closed_pl"] - df["peak"]
    return df[["close_time", "account_group", "instrument", "closed_pl",
               "cum_closed_pl", "peak", "drawdown"]]


# ── 派生：总体摘要（供 API / 看板首屏）────────────────────────────────────
def dataset_summary() -> dict:
    """总体口径摘要：闭合笔数 / 胜率 / closed_pl / 浮动 P&L，并按账户组分解。"""
    raw = _read(CNN_DIR / "all_trades.parquet")
    if raw.empty:
        return {"available": False}
    closed = raw[(raw["is_active"] == False) & raw["exit_reason"].isin(CLOSED_EXITS)]  # noqa: E712
    n = int(len(closed))
    wins = int(closed["is_profit"].sum())
    by_group = []
    for g in ACCOUNT_GROUPS:
        sub = closed[closed["account_group"] == g]
        gg = int(len(sub))
        by_group.append({
            "account_group": g,
            "closed_n": gg,
            "closed_wins": int(sub["is_profit"].sum()),
            "win_rate_pct": round(int(sub["is_profit"].sum()) / gg * 100, 2) if gg else 0.0,
            "closed_pl": round(float(sub["closed_pl"].sum()), 2),
            "floating_pl": round(float(sub["floating_pl"].sum()), 2),
        })
    return {
        "available": True,
        "total_rows": int(len(raw)),
        "closed_n": n,
        "closed_wins": wins,
        "closed_losses": n - wins,
        "win_rate_closed_pct": round(wins / n * 100, 2) if n else 0.0,
        "closed_pl": round(float(closed["closed_pl"].sum()), 2),
        "floating_pl": round(float(raw.loc[raw["is_active"] == True, "floating_pl"].sum()), 2),  # noqa: E712
        "by_account_group": by_group,
    }


def by_instrument() -> pd.DataFrame:
    """品种盈亏（优先读汇总 CSV；缺失时由明细现场复算）。"""
    df = load_instrument_analysis()
    if not df.empty:
        return df
    t = load_trades(closed_only=True)
    if t.empty:
        return t
    g = t.groupby("instrument").agg(
        trades=("closed_pl", "size"),
        total_pl=("closed_pl", "sum"),
        win_rate=("is_profit", lambda s: round(float(s.mean()) * 100, 1)),
    ).reset_index()
    g["avg_pl"] = (g["total_pl"] / g["trades"]).round(2)
    g["total_pl"] = g["total_pl"].round(2)
    return g.sort_values("total_pl", ascending=False).reset_index(drop=True)


def clear_caches() -> None:
    """清空 lru_cache（供测试在数据变更后重载）。"""
    load_trades.cache_clear()
    load_alignment_report.cache_clear()
