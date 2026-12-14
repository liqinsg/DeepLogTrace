#!/usr/bin/env python3
"""
parse_shadow_logs.py — F1-4 / F1-9 shadow 遥测日志全量解析 + 对账摘要

定位口径
  · 仓库根：ROOT = Path(__file__).resolve().parents[1]（不依赖运行 cwd）。
  · 输入目录：data/raw/gemini_ai/logs/（递归扫描，含 arm/ 子目录）。
  · 输出目录：data/processed/shadow/。

输入文件分类
  1. *.jsonl            逐行 JSON 事件：shadow 信号/仓位/风控遥测
                        （lots_sizing / shadow_entry / weak_exit / scale_out /
                         mc_topup_cap_guard / router_shadow / jpy_weighted_gate 等）。
  2. *.json             状态快照：arbitration_shadow_state_*.json、scale_out_state.json。
  3. *.log              纯文本运行日志：scheduled_runner_*.log、gemini_ai_p*.log、
                        fx_bot_*.log；流式逐行读取，禁止一次性 read()。
  4. jpy_index_history.csv 为行情数据（非日志），不纳入日志对账（见 reconciliation
                        的 excluded 行与 README 说明）。

输出产物（data/processed/shadow/）
  · shadow_events.parquet / shadow_events.csv  统一事件明细（三类来源同构字段）。
  · reconciliation.csv                         逐文件对账：
                        source_file, file_type, size_bytes, total_lines,
                        parsed_lines, skipped_lines, status, reason。
  · parse_report.csv                           按文件类型汇总：文件数、总行数、
                        解析行数、解析率、未解析原因分布（F1-9）。
  · README.md                                  字段口径、解析率结论、未解析原因清单、
                        老 fx_bot 日志排查实证（F1-4 第 1 项）。

口径声明（D2，硬性）
  · 本目录全部为 shadow 模式下的信号/仓位/风控遥测记录，不是真金成交台账；
    本脚本不输出任何 P&L 结论，不汇总盈亏。
  · P&L 主口径仍以 F1-2 闭合表 data/processed/ai_training_cnn/all_trades.parquet
    （closed_pl SGD 主口径；floating_pl 单列）为准。
  · 不对未命中的纯文本行做猜测性归因；解析率达不到阈值的文件在 reason 列逐文件说明。
"""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

# ── 路径定位 ──────────────────────────────────────────────────────────
ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))  # 允许 import config.data_paths
# 从集中配置导入 shadow 日志路径
from config.data_paths import SHADOW_LOG_DIR as INPUT_DIR  # noqa: E402
OUT_DIR = ROOT / "data" / "processed" / "shadow"

# ── 复用既有解析器的正则/函数（避免复制口径逻辑）──────────────────────
sys.path.insert(0, str(SCRIPTS_DIR))
import parse_logs as parser_v1            # noqa: E402  PATTERN_BRACKET_TS / PATTERN_STANDARD
import parse_logs_v2 as parser_v2         # noqa: E402  PARSER_RULES / parse_line / EXTRACTORS

# fx_bot 管道格式补充正则（旧两版均不命中的格式，见 README 排查结论③）：
#   2026-11-22 19:42:53 Singapore | INFO    | fx_bot.utils.logger | message
PIPE_FX_BOT = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\s+"
    r"(?P<tz>Singapore|UTC(?:[+-]\d+)?)?\s*\|\s*"
    r"(?P<level>INFO|DEBUG|WARNING|ERROR|CRITICAL|NOTICE)\s*\|\s*"
    r"(?P<module>[^|]+?)\s*\|\s*"
    r"(?P<message>.+)$"
)

# 纯文本未命中行的原因分桶
TEXT_BUCKETS = (
    ("blank", lambda s: not s.strip()),
    ("banner_separator", lambda s: set(s.strip()) <= set("=-*# ")),
    (
        "tag_no_timestamp",
        lambda s: s.lstrip().startswith("[")
        and not parser_v1.PATTERN_BRACKET_TS.match(s.strip()),
    ),
    ("body_detail", lambda s: s.startswith((" ", "\t")) or s.strip().startswith(("●", "▍", "█", "1.", "2."))),
)

# 统一事件明细列（固定 schema，混合来源按列填充，缺失为 None）
EVENT_COLUMNS = [
    "record_kind",        # event(jsonl) / text_line(log) / snapshot(json)
    "ts",                 # ISO 字符串（可解析时）；无法解析保留原始值于 ts_raw
    "ts_raw",
    "source_file",
    "file_type",          # jsonl / json_snapshot / text_log
    "event",
    "pair",
    "pair_norm",
    "direction",
    "verdict",
    "applied",
    "skip",
    "reason",
    "level",
    "module",
    "message",
    "positions_count",
    "mode",
    "account",
    "units",
    "action",
    "snapshot_meta",    # JSON 快照：顶层标量字段展平（version / last_cycle_id / updated_ts 等）
    "raw_line_idx",
]

# jsonl 文件名前缀 → event 兜底类型（行内无 event 字段时使用）
FILENAME_EVENT_HINT = [
    ("lots_sizing_shadow", "LOTS_SIZING_SHADOW"),
    ("shadow_entry", "ENTRY_SHADOW"),
    ("weak_exit_shadow", "WEAK_EXIT_SHADOW"),
    ("scale_out_shadow", "SCALE_OUT_SHADOW"),
    ("mc_topup_cap_guard", "MC_TOPUP_CAP_GUARD"),
    ("router_shadow", "ROUTER_SHADOW"),
    ("jpy_weighted_gate", "WEIGHTED_GATE_SHADOW"),
]


# ── 工具函数 ──────────────────────────────────────────────────────────
def _normalize_pair(pair: object) -> str | None:
    if pair is None:
        return None
    s = str(pair).strip().upper().replace("=X", "")
    for ch in ("/", "-", " "):
        s = s.replace(ch, "_")
    return s or None


def _normalize_direction(direction: object) -> str | None:
    if direction is None:
        return None
    s = str(direction).strip().upper()
    if s in ("BUY", "LONG", "UP"):
        return "LONG"
    if s in ("SELL", "SHORT", "DOWN"):
        return "SHORT"
    return s or None


def _to_iso_ts(value: object) -> tuple[str | None, object]:
    """把 ts/ts_utc/timestamp_utc 统一成 ISO 字符串；返回 (iso, raw)。"""
    if value is None:
        return None, None
    if isinstance(value, (int, float)):
        try:
            iso = datetime.fromtimestamp(float(value), tz=timezone.utc).isoformat()
            return iso, value
        except (OverflowError, OSError, ValueError):
            return None, value
    s = str(value)
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat(), value
    except ValueError:
        return None, s


def _new_record(**kwargs) -> dict:
    rec = {col: None for col in EVENT_COLUMNS}
    rec.update({k: v for k, v in kwargs.items() if k in rec})
    return rec


# ── JSONL 解析 ────────────────────────────────────────────────────────
def parse_jsonl_file(path: Path, rel_name: str) -> tuple[list[dict], dict]:
    records: list[dict] = []
    total = parsed = bad = blank = 0
    reasons: dict[str, int] = {}

    for idx, raw in enumerate(path.open(encoding="utf-8", errors="ignore"), 1):
        total += 1
        line = raw.strip()
        if not line:
            blank += 1
            reasons["blank_line"] = reasons.get("blank_line", 0) + 1
            continue
        try:
            obj = json.loads(line)
            if not isinstance(obj, dict):
                raise ValueError("JSON 顶层不是对象(dict)")
        except Exception as exc:  # 坏行计数跳过，不中断
            bad += 1
            reasons["json_decode_error"] = reasons.get("json_decode_error", 0) + 1
            continue

        parsed += 1

        router = obj.get("router") if isinstance(obj.get("router"), dict) else {}
        pair_raw = obj.get("pair") or obj.get("instrument") or router.get("pair")
        direction_raw = obj.get("direction") or obj.get("side") or router.get("side")
        iso, raw_ts = _to_iso_ts(
            obj.get("ts", obj.get("ts_utc", obj.get("timestamp_utc")))
        )

        event = obj.get("event")
        if not event:
            for prefix, hint in FILENAME_EVENT_HINT:
                if prefix in path.name:
                    event = hint
                    break

        positions = obj.get("positions")
        positions_count = len(positions) if isinstance(positions, list) else None
        if positions_count is None and isinstance(obj.get("details"), list):
            positions_count = len(obj["details"])
        if positions_count is None and isinstance(obj.get("basket"), list):
            positions_count = len(obj["basket"])

        units = (
            obj.get("size_units")
            or obj.get("units")
            or obj.get("close_units")
            or obj.get("add_units")
        )

        records.append(_new_record(
            record_kind="event",
            ts=iso,
            ts_raw=raw_ts,
            source_file=rel_name,
            file_type="jsonl",
            event=event,
            pair=pair_raw,
            pair_norm=_normalize_pair(pair_raw),
            direction=_normalize_direction(direction_raw),
            verdict=obj.get("verdict"),
            applied=obj.get("applied"),
            skip=obj.get("skip"),
            reason=obj.get("reason"),
            positions_count=positions_count,
            mode=obj.get("mode"),
            account=obj.get("account_id") or obj.get("account"),
            units=units,
            action=obj.get("action"),
            raw_line_idx=idx,
        ))

    status = "ok" if bad == 0 and blank == 0 else "jsonl_with_bad_or_blank_lines"
    reason = ";".join(f"{k}={v}" for k, v in sorted(reasons.items())) or "all_lines_parsed"
    meta = {
        "source_file": rel_name,
        "file_type": "jsonl",
        "size_bytes": path.stat().st_size,
        "total_lines": total,
        "parsed_lines": parsed,
        "skipped_lines": bad + blank,
        "status": status,
        "reason": reason,
    }
    return records, meta


# ── JSON 快照解析 ────────────────────────────────────────────────────
def parse_json_snapshot_file(path: Path, rel_name: str) -> tuple[list[dict], dict]:
    size = path.stat().st_size
    if size == 0:
        meta = {
            "source_file": rel_name, "file_type": "json_snapshot", "size_bytes": 0,
            "total_lines": 0, "parsed_lines": 0, "skipped_lines": 0,
            "status": "empty_file", "reason": "empty_file",
        }
        return [], meta

    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        meta = {
            "source_file": rel_name, "file_type": "json_snapshot", "size_bytes": size,
            "total_lines": 1, "parsed_lines": 0, "skipped_lines": 1,
            "status": "json_load_error", "reason": f"json_load_error: {type(exc).__name__}",
        }
        return [], meta

    if "arbitration" in path.name:
        snapshot_type = "arbitration_shadow_state"
        cycles = obj.get("cycles") if isinstance(obj.get("cycles"), dict) else {}
        positions = obj.get("last_positions") if isinstance(obj.get("last_positions"), list) else []
        snapshot_ts = obj.get("updated_ts")
        if snapshot_ts is None and cycles:
            snapshot_ts = max((c.get("ts") for c in cycles.values() if isinstance(c, dict)), default=None)
        aggregates = {
            "cycles_count": len(cycles),
            "positions_count": len(positions),
        }
    elif "scale_out_state" in path.name:
        snapshot_type = "scale_out_state"
        snapshot_ts = None
        aggregates = {"cycles_count": None, "positions_count": len(obj) if isinstance(obj, dict) else None}
    else:
        snapshot_type = "json_snapshot_other"
        snapshot_ts = obj.get("updated_ts") or obj.get("ts")
        aggregates = {"cycles_count": None, "positions_count": None}

    iso, raw_ts = _to_iso_ts(snapshot_ts)
    scalar_meta = {
        k: v for k, v in obj.items()
        if not isinstance(v, (dict, list))
    } if isinstance(obj, dict) else {}
    record = _new_record(
        record_kind="snapshot",
        ts=iso,
        ts_raw=raw_ts,
        source_file=rel_name,
        file_type="json_snapshot",
        event=snapshot_type,
        reason=f"snapshot_type={snapshot_type};top_level_keys={','.join(obj.keys())[:200]}" if isinstance(obj, dict) else None,
        positions_count=aggregates.get("positions_count"),
        account=obj.get("last_cycle_id") if isinstance(obj, dict) else None,
        snapshot_meta=json.dumps(scalar_meta, ensure_ascii=False, default=str)[:1000],
        raw_line_idx=0,
    )

    meta = {
        "source_file": rel_name,
        "file_type": "json_snapshot",
        "size_bytes": size,
        "total_lines": 1,
        "parsed_lines": 1,
        "skipped_lines": 0,
        "status": "ok",
        "reason": f"snapshot_type={snapshot_type};cycles_count={aggregates['cycles_count']}",
    }
    return [record], meta


# ── 纯文本日志解析（流式逐行）──────────────────────────────────────────
def _classify_unparsed(s: str) -> str:
    for bucket, predicate in TEXT_BUCKETS:
        if predicate(s):
            return bucket
    return "unknown_no_timestamp"


def parse_text_log_file(path: Path, rel_name: str) -> tuple[list[dict], dict]:
    records: list[dict] = []
    total = parsed = 0
    reasons: dict[str, int] = {}
    fname = path.name

    # 先看 v2 是否有匹配的文件名解析器（复用其正则与函数）
    v2_name, v2_rule = parser_v2.detect_parser(fname)

    with path.open(encoding="utf-8", errors="ignore") as f:
        for idx, raw in enumerate(f, 1):
            total += 1
            s = raw.rstrip("\n").rstrip("\r")
            stripped = s.strip()

            hit = None

            # 1) 复用 parse_logs_v2 的文件名规则正则
            if v2_rule:
                rec = parser_v2.parse_line(v2_name, s)
                if rec and rec.get("timestamp"):
                    hit = ("v2_rule", rec)

            # 2) 复用 parse_logs.PATTERN_BRACKET_TS：[YYYY-MM-DD HH:MM:SS] message
            if hit is None:
                m = parser_v1.PATTERN_BRACKET_TS.match(stripped)
                if m:
                    hit = ("bracket_ts", {"ts": m.group(1), "level": "HEADER_BRACKET",
                                           "module": None, "message": m.group(2).strip()})

            # 3) fx_bot 管道格式（补充正则）
            if hit is None:
                m = PIPE_FX_BOT.match(stripped)
                if m:
                    hit = ("pipe_fx_bot", {"ts": m.group("ts"), "level": m.group("level"),
                                           "module": m.group("module").strip(),
                                           "message": m.group("message").strip()})

            if hit is None:
                bucket = _classify_unparsed(s)
                reasons[bucket] = reasons.get(bucket, 0) + 1
                continue

            parsed += 1
            kind, rec = hit
            ts_value = rec.get("ts") or (
                rec["timestamp"].isoformat() if hasattr(rec.get("timestamp"), "isoformat") else None
            )
            iso, raw_ts = _to_iso_ts(ts_value)

            # 消息内字段提取（复用 v2 EXTRACTORS）
            message = rec.get("message") or ""
            pair_raw = direction_raw = None
            for field, pat in parser_v2.EXTRACTORS.items():
                m2 = pat.search(message)
                if not m2:
                    continue
                val = m2.group(1) if m2.groups() else None
                if field == "pair":
                    pair_raw = val
                elif field == "direction":
                    direction_raw = val

            records.append(_new_record(
                record_kind="text_line",
                ts=iso,
                ts_raw=raw_ts,
                source_file=rel_name,
                file_type="text_log",
                event=kind,
                pair=pair_raw,
                pair_norm=_normalize_pair(pair_raw),
                direction=_normalize_direction(direction_raw),
                level=rec.get("level"),
                module=rec.get("module"),
                message=message,
                raw_line_idx=idx,
            ))

    size = path.stat().st_size
    if size == 0:
        meta = {
            "source_file": rel_name, "file_type": "text_log", "size_bytes": 0,
            "total_lines": 0, "parsed_lines": 0, "skipped_lines": 0,
            "status": "empty_file", "reason": "empty_file",
        }
        return [], meta

    if parsed == 0:
        status = "no_parseable_line"
    elif reasons:
        status = "partial_unparsed_body"
    else:
        status = "ok"

    reason = ";".join(f"{k}={v}" for k, v in sorted(reasons.items())) or "all_lines_parsed"
    meta = {
        "source_file": rel_name,
        "file_type": "text_log",
        "size_bytes": size,
        "total_lines": total,
        "parsed_lines": parsed,
        "skipped_lines": total - parsed,
        "status": status,
        "reason": reason,
    }
    return records, meta


# ── 主流程 ────────────────────────────────────────────────────────────
def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if not INPUT_DIR.exists():
        print(f"⚠️  输入目录不存在: {INPUT_DIR}（可选步骤，跳过）")
        return 0

    all_records: list[dict] = []
    reconciliation: list[dict] = []

    files = sorted(p for p in INPUT_DIR.rglob("*") if p.is_file())
    for path in files:
        rel = str(path.relative_to(INPUT_DIR))
        suffix = path.suffix.lower()

        if suffix == ".jsonl":
            records, meta = parse_jsonl_file(path, rel)
        elif suffix == ".json":
            records, meta = parse_json_snapshot_file(path, rel)
        elif suffix == ".log":
            records, meta = parse_text_log_file(path, rel)
        elif suffix == ".csv":
            # 行情数据（jpy_index_history.csv 等）：非日志，显式登记排除，不静默丢弃
            meta = {
                "source_file": rel,
                "file_type": "csv_excluded",
                "size_bytes": path.stat().st_size,
                "total_lines": sum(1 for _ in path.open(encoding="utf-8", errors="ignore")),
                "parsed_lines": 0,
                "skipped_lines": 0,
                "status": "excluded_non_log_market_data",
                "reason": "行情数据文件，非 shadow 日志，不纳入日志事件解析",
            }
            records = []
        else:
            meta = {
                "source_file": rel,
                "file_type": suffix.lstrip(".") or "unknown",
                "size_bytes": path.stat().st_size,
                "total_lines": 0,
                "parsed_lines": 0,
                "skipped_lines": 0,
                "status": "unsupported_suffix",
                "reason": "未支持的文件后缀",
            }
            records = []

        all_records.extend(records)
        reconciliation.append(meta)

    # ── 统一事件明细（统一列类型，避免 pyarrow 推断失败）─────────────────
    for rec in all_records:
        if rec.get("ts_raw") is not None:
            rec["ts_raw"] = str(rec["ts_raw"])
        if rec.get("units") is not None:
            rec["units"] = str(rec["units"])
        if rec.get("positions_count") is not None:
            rec["positions_count"] = int(rec["positions_count"])
    df_events = pd.DataFrame(all_records, columns=EVENT_COLUMNS)
    df_events["positions_count"] = df_events["positions_count"].astype("Int64")
    df_events.to_parquet(OUT_DIR / "shadow_events.parquet", index=False)
    df_events.to_csv(OUT_DIR / "shadow_events.csv", index=False)

    # ── 逐文件对账表 ──────────────────────────────────────────────────
    df_recon = pd.DataFrame(reconciliation)
    df_recon.to_csv(OUT_DIR / "reconciliation.csv", index=False)

    # ── F1-9 按文件类型汇总（并入 parse_report.csv）────────────────────
    log_types = ["jsonl", "json_snapshot", "text_log"]
    rows = []
    for ftype in log_types:
        sub = df_recon[df_recon["file_type"] == ftype]
        if sub.empty:
            continue
        total_lines = int(sub["total_lines"].sum())
        parsed_lines = int(sub["parsed_lines"].sum())
        skipped_lines = int(sub["skipped_lines"].sum())
        rate = (parsed_lines / total_lines * 100) if total_lines else 0.0
        reason_dist: dict[str, int] = {}
        ignored_keys = {"json_decode_error", "snapshot_type", "cycles_count",
                        "all_lines_parsed", "empty_file"}
        for reason in sub["reason"]:
            for part in str(reason).split(";"):
                if "=" not in part:
                    continue
                k, _, v = part.partition("=")
                if k in ignored_keys:
                    continue
                try:
                    reason_dist[k] = reason_dist.get(k, 0) + int(v)
                except ValueError:
                    pass
        rows.append({
            "file_type": ftype,
            "file_count": len(sub),
            "total_lines": total_lines,
            "parsed_lines": parsed_lines,
            "skipped_lines": skipped_lines,
            "parse_rate_pct": round(rate, 2),
            "unparsed_reason_distribution": ";".join(
                f"{k}={v}" for k, v in sorted(reason_dist.items(), key=lambda x: -x[1])
            ) or "none",
            "note": {
                "jsonl": "物理行=有效 JSON 对象行；坏行计入 skipped",
                "json_snapshot": "每个快照文件 1 条汇总记录（cycles/positions 为计数聚合）",
                "text_log": "物理行口径；无逐行时间戳的周期体明细行计入 skipped，逐文件原因见 reconciliation.csv",
            }[ftype],
        })
    df_report = pd.DataFrame(rows)
    df_report.to_csv(OUT_DIR / "parse_report.csv", index=False)

    # ── 控制台汇总 ────────────────────────────────────────────────────
    print(f"📂 扫描目录: {INPUT_DIR}")
    print(f"📦 事件明细: {len(df_events):,} 行 → shadow_events.parquet / .csv")
    print(f"📋 对账文件: {len(df_recon):,} 个源文件 → reconciliation.csv")
    print("\n== 按文件类型解析率（parse_report.csv）==")
    print(df_report.to_string(index=False))
    print("\n== 纯文本日志逐文件原因（skipped > 0）==")
    txt = df_recon[df_recon["file_type"] == "text_log"]
    for _, r in txt.iterrows():
        print(f"  {r['source_file']:34s} {r['parsed_lines']:>7}/{r['total_lines']:<7} "
              f"status={r['status']} reason={r['reason']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
