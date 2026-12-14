#!/usr/bin/env python3
"""
rules_common.py — 规则层共享口径（单一来源）

样本量资格三档（F3-3 / F3-6 通用口径）：
  · 可结论     n ≥ 1000
  · 有限参考   300 ≤ n < 1000
  · 不结论     n < 300

纪律：各规则脚本一律引用本模块，禁止在脚本内重复定义阈值（此前 6 份拷贝易漂移）。
阈值调整只需改此处，并同步更新 `docs/SCHEMA.md` 与各摘要说明。

用法：
  from rules_common import eligibility
"""

from __future__ import annotations

# ── 阈值（单一来源）──────────────────────────────────────────────────────
ELIGIBLE_MIN = 1000    # n ≥ 此值：可结论
REFERENCE_MIN = 300    # REFERENCE_MIN ≤ n < ELIGIBLE_MIN：有限参考；n < 此值：不结论

# ── 档位标签 ─────────────────────────────────────────────────────────────
ELIGIBLE = "可结论"
REFERENCE = "有限参考"
INCONCLUSIVE = "不结论"


def eligibility(n: int) -> str:
    """样本量资格三档：≥1000 可结论；300–999 有限参考；<300 不结论。"""
    if n >= ELIGIBLE_MIN:
        return ELIGIBLE
    if n >= REFERENCE_MIN:
        return REFERENCE
    return INCONCLUSIVE
