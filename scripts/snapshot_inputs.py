#!/usr/bin/env python3
"""
snapshot_inputs.py — 管线输入快照 + 指纹（防数据漂移）

背景：交易明细由 config/data_paths.py 自动探测定位（本机解析到外部活动源
~/projects/ai_training_cnn）；该目录会被实时追加，导致不同运行读到的快照不同。
本步骤在管线最开始把当次读到的输入副本落盘并记录 SHA-256 指纹，用于：
  1. 复现当次运行的输入（快照可回溯）；
  2. 解释不同运行之间的行数/P&L 差异（对比 aggregate_hash 即可判定同源/异源）。

产物：
  data/raw/snapshots/<UTC 时间戳>/ai_training_cnn/daily_results_profile*/…  （输入副本）
  data/raw/snapshots/<UTC 时间戳>/manifest.json                            （指纹清单）
  data/raw/snapshots/latest.json                                           （最近一次指针）
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config.data_paths import AI_TRAINING_CNN_DIR, RAW_DIR  # noqa: E402

PROFILES = ["profile1", "profile2", "profile3", "profile4"]
SNAP_ROOT = RAW_DIR / "snapshots"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def count_rows(path: Path) -> int:
    """CSV 数据行数（不含表头）。"""
    with path.open("rb") as f:
        n = sum(1 for _ in f)
    return max(n - 1, 0)


def main() -> int:
    source = AI_TRAINING_CNN_DIR
    if not source.exists():
        print(f"❌ 交易明细源不存在：{source}（管线终止）")
        return 1

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = SNAP_ROOT / ts
    dest.mkdir(parents=True, exist_ok=True)

    files = []
    total_rows = 0
    for profile in PROFILES:
        src_dir = source / f"daily_results_{profile}"
        if not src_dir.exists():
            print(f"WARN: 源目录缺失，跳过：{src_dir}")
            continue
        for src in sorted(src_dir.glob("*.csv")):
            rel = Path(f"daily_results_{profile}") / src.name
            dst = dest / "ai_training_cnn" / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            rows = count_rows(src)
            total_rows += rows
            files.append({
                "relpath": str(rel),
                "sha256": sha256_file(src),
                "bytes": src.stat().st_size,
                "rows": rows,
                "mtime": datetime.fromtimestamp(src.stat().st_mtime, timezone.utc).isoformat(),
            })

    if not files:
        print(f"❌ 未发现任何交易明细 CSV：{source}/daily_results_profile*（管线终止）")
        return 1

    # 整体指纹：对「相对路径 + 文件哈希」排序后取 SHA-256，任何增删改都会变化。
    agg = hashlib.sha256()
    for f in sorted(files, key=lambda x: x["relpath"]):
        agg.update(f"{f['relpath']}:{f['sha256']}\n".encode())
    aggregate_hash = agg.hexdigest()

    manifest = {
        "snapshot_ts_utc": ts,
        "source_dir": str(source),
        "file_count": len(files),
        "total_rows": total_rows,
        "aggregate_hash": aggregate_hash,
        "files": files,
    }
    (dest / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    SNAP_ROOT.mkdir(parents=True, exist_ok=True)
    (SNAP_ROOT / "latest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"📸 输入快照：{len(files)} 个文件 / {total_rows:,} 行 → {dest}")
    print(f"   源：{source}")
    print(f"   指纹 aggregate_hash = {aggregate_hash[:16]}…")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
