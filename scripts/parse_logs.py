import sys
import re
from pathlib import Path
from datetime import datetime
import pandas as pd

# 从集中配置导入数据源路径
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config.data_paths import AI_LOGS_DIR  # noqa: E402

LOG_DIR = AI_LOGS_DIR
OUTPUT_DIR = Path("data/processed/ai_training_cnn")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# ==========================================
# 正则规则 — 已根据实际样例校准
# ==========================================

# 格式 A: 2026-11-27 00:00:03 Singapore | INFO    | module | message
PATTERN_STANDARD = re.compile(
    r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\s+"
    r"(?:Singapore|UTC|UTC[-+]\d+)?\s*\|"
    r"\s*(INFO|DEBUG|WARNING|ERROR|CRITICAL)\s*\|"
    r"\s*([^|]*?)\s*-\s*\|"
    r"\s*(.*)$"
)

# 格式 B-头部: [2026-11-16 21:30:01] message
PATTERN_BRACKET_TS = re.compile(
    r"^\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\]\s+(.*)$"
)

# 消息内字段提取
EXTRACTORS = {
    "profile": re.compile(r"Profile[:=]\s*(\d+)|profile[:=]\s*(\d+)|⚙️ Profile:\s*(\d+)"),
    "weights": re.compile(r"S=([\d.]+)\s+R=([\d.]+)\s+G=([\d.]+)\s+A=([\d.]+)\s+X=([\d.]+)\s+M=([\d.]+)"),
    "min_slope": re.compile(r"MIN_SLOPE.*?rung=([\d.]+)"),
    "dgate": re.compile(r"D-GATE:\s*(\w+).*?EMA(\d+)×EMA(\d+)"),
    "pair": re.compile(r"([A-Z]{3}/[A-Z]{3})"),
    "signal": re.compile(r"signal[:=]\s*([A-Z_0-9]+)"),
    "latency_ms": re.compile(r"latency[:=]\s*([\d.]+)\s*ms|delay[:=]\s*([\d.]+)"),
    "pnl": re.compile(r"PnL[:=]\s*([+-]?[\d.]+)|profit[:=]\s*([\d.]+)"),
    "error": re.compile(r"ERROR|Error|error|Exception|Traceback|failed|Failed"),
}

# ==========================================
# 解析函数
# ==========================================

def parse_message_fields(message):
    """从消息文本中提取结构化字段"""
    fields = {}
    for key, pat in EXTRACTORS.items():
        m = pat.search(message)
        if m:
            # 取第一个非空分组
            value = next((g for g in m.groups() if g is not None), None)
            if value:
                fields[key] = value
    return fields

def parse_line(line, filename):
    """解析单行日志，返回结构化记录或None"""
    line = line.strip()
    if not line:
        return None
    
    rec = {"raw_line": line}
    
    # 尝试格式 A: 标准管道分隔
    m = PATTERN_STANDARD.match(line)
    if m:
        try:
            ts = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None
        rec.update({
            "timestamp": ts,
            "level": m.group(2),
            "module": m.group(3).strip(),
            "message": m.group(4).strip(),
            "format_type": "standard",
        })
        rec.update(parse_message_fields(rec["message"]))
        return rec
    
    # 尝试格式 B-头部: [timestamp] message
    m = PATTERN_BRACKET_TS.match(line)
    if m:
        try:
            ts = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None
        rec.update({
            "timestamp": ts,
            "level": "HEADER",
            "module": "system",
            "message": m.group(2).strip(),
            "format_type": "bracket_header",
        })
        rec.update(parse_message_fields(rec["message"]))
        return rec
    
    # 无时间戳的内容行（启动横幅、配置信息等）
    rec.update({
        "timestamp": None,
        "level": "METADATA",
        "module": "system",
        "message": line,
        "format_type": "no_timestamp",
    })
    return rec

def process_file(file_path):
    """处理单个日志文件"""
    fname = file_path.name
    
    # attribution_cron: 特殊处理 — 不逐行解析
    if fname == "attribution_cron.log":
        size = file_path.stat().st_size
        return [{
            "timestamp": None,
            "level": "TASK_SUMMARY",
            "module": "attribution_cron",
            "message": "Config validation summary log — no per-line timestamps",
            "format_type": "task_summary",
            "source_file": fname,
            "is_live": False,
        }], {
            "file": fname,
            "status": "summary_only",
            "total_lines": sum(1 for _ in open(file_path)),
            "parsed_lines": 0,
            "note": "Config summary only — see file for weights/validation"
        }
    
    # 空文件直接跳过
    if file_path.stat().st_size == 0:
        return [], {"file": fname, "status": "empty", "total_lines": 0, "parsed_lines": 0}
    
    is_live = "_live" in fname
    records = []
    total = 0
    parsed = 0
    
    with open(file_path, encoding="utf-8", errors="ignore") as f:
        for line in f:
            total += 1
            rec = parse_line(line, fname)
            if rec:
                rec["source_file"] = fname
                rec["is_live"] = is_live
                records.append(rec)
                if rec["timestamp"]:
                    parsed += 1
    
    meta = {
        "file": fname,
        "status": "ok",
        "total_lines": total,
        "parsed_lines": parsed,
        "is_live": is_live,
    }
    return records, meta

# ==========================================
# 主流程
# ==========================================

def main(patterns=None):
    all_records = []
    all_meta = []
    
    files = sorted(LOG_DIR.glob("*.log"))
    if patterns:
        files = [f for f in files if any(p in f.name for p in patterns)]
    
    print(f"📂 处理 {len(files)} 个日志文件...\n")
    
    for f in files:
        records, meta = process_file(f)
        all_records.extend(records)
        all_meta.append(meta)
        
        pct = meta["parsed_lines"] / max(1, meta["total_lines"]) * 100
        print(f"  ✅ {f.name:45s} {meta['parsed_lines']:>8}/{meta['total_lines']:<8} ({pct:5.1f}%)")
    
    # 转为 DataFrame
    df = pd.DataFrame(all_records)
    meta_df = pd.DataFrame(all_meta)
    
    # 提取有效时间戳记录
    df_with_ts = df[df.timestamp.notna()].copy()
    if not df_with_ts.empty:
        df_with_ts.to_parquet(OUTPUT_DIR / "logs_all.parquet", index=False)
        df_with_ts.to_csv(OUTPUT_DIR / "logs_all.csv", index=False)
        print(f"\n💾 保存: {len(df_with_ts):,} 条带时间戳记录")
        print(f"   时间范围: {df_with_ts.timestamp.min()} ~ {df_with_ts.timestamp.max()}")
        print(f"   实盘记录: {df_with_ts.is_live.sum():,}")
    
    meta_df.to_csv(OUTPUT_DIR / "parse_report.csv", index=False)
    print(f"📋 解析报告 → parse_report.csv")
    print(f"📊 总行数: {meta_df['total_lines'].sum():,}")
    
    return df, meta_df

if __name__ == "__main__":
    # 第一阶段：核心日志
    main(patterns=["bot_fcv2", "fx_bot"])
    
    # 完整解析（取消注释）:
    # main()
