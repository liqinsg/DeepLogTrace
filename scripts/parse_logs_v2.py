import sys
import re
import json
from pathlib import Path
from datetime import datetime
import pandas as pd
import numpy as np

# 从集中配置导入数据源路径
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config.data_paths import AI_LOGS_DIR  # noqa: E402

LOG_DIR = AI_LOGS_DIR
OUTPUT_DIR = Path("data/processed/ai_training_cnn")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# 按文件名模式分组解析
PARSER_RULES = {
    # fx_bot_20261127.log — 标准 Y-M-D H:M:S
    "fx_bot": {
        "pattern": re.compile(
            r"^(?P<timestamp>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\s+"
            r"(?P<level>INFO|DEBUG|WARNING|ERROR|CRITICAL|NOTICE)\s+"
            r"(?P<message>.+)$"
        ),
        "file_pattern": re.compile(r"^fx_bot_\d{8}\.log$")
    },
    # bot_fcv2_p2_live.log — 策略执行日志
    "bot_fcv2": {
        "pattern": re.compile(
            r"^(?P<timestamp>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\s+"
            r"(?P<level>INFO|DEBUG|WARNING|ERROR|CRITICAL)\s+"
            r"(?P<module>\w+)\s+-\s+"
            r"(?P<message>.+)$"
        ),
        "file_pattern": re.compile(r"^bot_fcv2_p\d+(_live)?\.log$")
    },
    # bot_profile — 性能基准
    "bot_profile": {
        "pattern": re.compile(
            r"^(?P<timestamp>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\s+"
            r"(?P<level>INFO|DEBUG|WARNING|ERROR|CRITICAL)\s+"
            r"(?P<message>.+)$"
        ),
        "file_pattern": re.compile(r"^bot_profile.*\.log$")
    },
    # retrain_fcv2 — 训练日志
    "retrain": {
        "pattern": re.compile(
            r"^(?P<timestamp>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\s+"
            r"(?P<level>INFO|DEBUG|WARNING|ERROR|CRITICAL)?\s*"
            r"(?P<message>.+)$"
        ),
        "file_pattern": re.compile(r"^retrain_fcv2.*\.log$")
    },
    # trading_system — 系统日志
    "trading_system": {
        "pattern": re.compile(
            r"^(?P<timestamp>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\s+"
            r"(?P<level>INFO|DEBUG|WARNING|ERROR|CRITICAL)\s+"
            r"(?P<message>.+)$"
        ),
        "file_pattern": re.compile(r"^trading_system_\d{4}-\d{2}-\d{2}\.log$")
    },
    # bot_cron — 调度日志
    "bot_cron": {
        "pattern": re.compile(
            r"^(?P<timestamp>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\s+"
            r"(?P<message>.+)$"
        ),
        "file_pattern": re.compile(r"^bot_cron\.log$")
    }
}

# 消息内字段提取
EXTRACTORS = {
    "latency_ms": re.compile(r"(?:latency|delay|exec_time)[:=]\s*([\d.]+)"),
    "pair": re.compile(r"([A-Z]{3}/[A-Z]{3})"),
    "signal": re.compile(r"signal[:=]\s*([A-Z_0-9]+)"),
    "direction": re.compile(r"(BUY|SELL|LONG|SHORT)"),
    "pnl": re.compile(r"(?:PnL|profit|loss)[:=]\s*([+-]?[\d.]+)"),
    "order_id": re.compile(r"(?:order|OrderID)[:=]\s*(\w+)"),
    "error_code": re.compile(r"(?:error|Error|ERROR)[:\s]+([Ee]?\d+)"),
}

def detect_parser(filename):
    """根据文件名自动选择解析规则"""
    for name, rule in PARSER_RULES.items():
        if rule["file_pattern"].match(filename):
            return name, rule
    return None, None

def parse_line(parser_name, line):
    """解析单行日志 + 提取消息内字段"""
    rule = PARSER_RULES[parser_name]
    m = rule["pattern"].match(line.strip())
    if not m:
        return None
    
    rec = m.groupdict()
    
    # 时间戳转换
    try:
        fmt = "%Y-%m-%d %H:%M:%S.%f" if "." in rec["timestamp"] else "%Y-%m-%d %H:%M:%S"
        rec["timestamp"] = datetime.strptime(rec["timestamp"], fmt)
    except ValueError:
        return None
    
    # 消息内字段提取
    msg = rec.get("message", "")
    for field, pat in EXTRACTORS.items():
        found = pat.search(msg)
        rec[field] = found.group(1) if found else None
    
    return rec

def process_log_file(file_path):
    """处理单个日志文件，返回记录列表 + 元数据"""
    fname = file_path.name
    parser_name, rule = detect_parser(fname)
    
    if not parser_name:
        print(f"⚠️  跳过（无匹配解析器）: {fname}")
        return [], {"file": fname, "status": "skipped_no_parser", "lines": 0}
    
    # 标记实盘文件
    is_live = "_live" in fname
    
    records = []
    total_lines = 0
    parsed_lines = 0
    
    with open(file_path, encoding="utf-8", errors="ignore") as f:
        for line in f:
            total_lines += 1
            rec = parse_line(parser_name, line)
            if rec:
                rec["source_file"] = fname
                rec["parser_type"] = parser_name
                rec["is_live"] = is_live
                records.append(rec)
                parsed_lines += 1
    
    meta = {
        "file": fname,
        "status": "ok" if parsed_lines > 0 else "empty_or_unparseable",
        "total_lines": total_lines,
        "parsed_lines": parsed_lines,
        "parser_type": parser_name,
        "is_live": is_live
    }
    return records, meta

def process_all(pattern_filter=None):
    all_records = []
    all_meta = []
    
    log_files = sorted(LOG_DIR.glob("*.log"))
    print(f"📂 发现 {len(log_files)} 个日志文件")
    
    for f in log_files:
        # 跳过空文件
        if f.stat().st_size == 0:
            all_meta.append({
                "file": f.name,
                "status": "empty",
                "total_lines": 0,
                "parsed_lines": 0
            })
            print(f"⏭️  跳过（空文件）: {f.name}")
            continue
        
        # 可选：仅处理特定文件类型
        if pattern_filter and not any(p in f.name for p in pattern_filter):
            continue
        
        records, meta = process_log_file(f)
        all_records.extend(records)
        all_meta.append(meta)
        
        parsed_pct = meta["parsed_lines"]/max(1, meta["total_lines"])*100
        print(f"✅ {f.name:45s}  {meta['parsed_lines']:>8}/{meta['total_lines']:<8}  ({parsed_pct:.1f}%)")
    
    # 转 DataFrame
    df = pd.DataFrame(all_records) if all_records else pd.DataFrame()
    meta_df = pd.DataFrame(all_meta)
    
    # 保存结果
    if not df.empty:
        df.to_parquet(OUTPUT_DIR / "logs_all.parquet", index=False)
        df.to_csv(OUTPUT_DIR / "logs_all.csv", index=False)
        print(f"\n💾 已保存: {len(df):,} 条记录 → {OUTPUT_DIR}")
    
    meta_df.to_csv(OUTPUT_DIR / "parse_report.csv", index=False)
    print(f"📋 解析报告 → {OUTPUT_DIR / 'parse_report.csv'}")
    
    return df, meta_df

if __name__ == "__main__":
    # 第一阶段：优先解析 bot_fcv2 + fx_bot 核心日志
    df, meta = process_all(pattern_filter=["bot_fcv2", "fx_bot"])
    # df, meta = process_all()  # 取消注释：解析全部文件
