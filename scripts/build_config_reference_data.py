#!/usr/bin/env python3
"""
build_config_reference_data.py — F3-0 规则数据源现状（配置派生数据）

产出两个配置文件，全部由本地既有数据派生，不联网、不抓取外部行情/日历：

1. config/instrument_groups.csv
   由 config/instrument_map.csv 派生，列：
     currency_group, members(normalized 列表), trade_symbols,
     mc_symbol_count, trade_count_hint
   trade_count_hint 由 data/processed/mc/mc_trade_full_report.csv 明细统计各组笔数
   （全部 9,051 行；闭合口径笔数见规则表 r1_direction_filter.csv，不在此重复口径）。

2. config/event_calendar.csv
   当前**无外部事件源**（无 OANDA/forexfactory feed、无 .env 与 token）：
   仅输出字段表头 schema + 若干 status=placeholder_no_source 的结构示例行；
   这些行不是真实事件，禁止作为交易依据。schema 供未来接入事件源后直接落数。

用法（仓库根目录）：
  ./venv/bin/python scripts/build_config_reference_data.py
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
MAP_PATH = ROOT / "config" / "instrument_map.csv"
DETAIL = ROOT / "data" / "processed" / "mc" / "mc_trade_full_report.csv"
OUT_GROUPS = ROOT / "config" / "instrument_groups.csv"
OUT_CAL = ROOT / "config" / "event_calendar.csv"

# 事件日历占位行：仅演示字段结构；status 固定 placeholder_no_source，日期/事件名均非真实。
CAL_COLUMNS = ["date", "event_name", "currency_group", "affected_pairs",
               "pre_lock_minutes", "resume_minutes", "source", "status"]
PLACEHOLDER_ROWS = [
    {"date": "", "event_name": "EXAMPLE_PLACEHOLDER_NOT_REAL_EVENT",
     "currency_group": "jpy", "affected_pairs": "USD_JPY;EUR_JPY;GBP_JPY;AUD_JPY",
     "pre_lock_minutes": 30, "resume_minutes": 60,
     "source": "none_offline", "status": "placeholder_no_source"},
    {"date": "", "event_name": "EXAMPLE_PLACEHOLDER_NOT_REAL_EVENT",
     "currency_group": "eur", "affected_pairs": "EUR_USD;EUR_JPY;EUR_GBP;EUR_CHF",
     "pre_lock_minutes": 30, "resume_minutes": 60,
     "source": "none_offline", "status": "placeholder_no_source"},
    {"date": "", "event_name": "EXAMPLE_PLACEHOLDER_NOT_REAL_EVENT",
     "currency_group": "gbp", "affected_pairs": "GBP_USD;GBP_JPY;GBP_CHF",
     "pre_lock_minutes": 30, "resume_minutes": 60,
     "source": "none_offline", "status": "placeholder_no_source"},
    {"date": "", "event_name": "EXAMPLE_PLACEHOLDER_NOT_REAL_EVENT",
     "currency_group": "commodity", "affected_pairs": "AUD_USD;NZD_USD;USD_CAD",
     "pre_lock_minutes": 15, "resume_minutes": 30,
     "source": "none_offline", "status": "placeholder_no_source"},
]


def build_instrument_groups() -> pd.DataFrame:
    mp = pd.read_csv(MAP_PATH)
    detail = pd.read_csv(DETAIL)
    hint = detail.groupby("currency_group").size().rename("trade_count_hint")

    rows = []
    for group, g in mp.groupby("currency_group"):
        members = ";".join(sorted(g["normalized"].dropna().astype(str).tolist()))
        trade_symbols = ";".join(sorted(
            x for x in g["trade_symbol"].dropna().astype(str).tolist() if x.strip()))
        mc_symbol_count = int(g["mc_symbol"].notna().sum())
        rows.append({
            "currency_group": group,
            "members": members,
            "trade_symbols": trade_symbols,
            "mc_symbol_count": mc_symbol_count,
            "trade_count_hint": int(hint.get(group, 0)),
        })
    out = pd.DataFrame(rows).sort_values("currency_group").reset_index(drop=True)
    return out


def main() -> int:
    groups = build_instrument_groups()
    groups.to_csv(OUT_GROUPS, index=False, encoding="utf-8")
    print(f"💾 {OUT_GROUPS}（{len(groups)} 组）")
    print(groups.to_string(index=False))

    cal = pd.DataFrame(PLACEHOLDER_ROWS, columns=CAL_COLUMNS)
    cal.to_csv(OUT_CAL, index=False, encoding="utf-8")
    print(f"\n💾 {OUT_CAL}（schema 表头 + {len(cal)} 行 placeholder_no_source 示例，非真实事件）")
    print("✅ F3-0 配置派生数据完成；事件日历无外部源，规则维持休眠（见 r2_event_downgrade.md）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
