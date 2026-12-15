#!/usr/bin/env bash
# =============================================================================
# run_pipeline.sh — F3-1 一键管线（取数 → 处理 → 校验 → 规则产物 → 周报）
#
# 用法（仓库根目录执行）：
#   bash scripts/run_pipeline.sh
#   ./venv/bin/python tests/test_mc_alignment_core.py      # 单测（6/6，管线外单独运行）
#
# 预留参数（暂不生效，如实说明）：
#   可选 --start YYYY-MM-DD --end YYYY-MM-DD 为后续日期过滤预留；当前各分析脚本
#   不接受日期参数，本脚本不解析、不过滤日期，传入时仅打印提示并按全量数据运行。
#
# 步骤：
#   ⓪ snapshot_inputs.py            输入快照 + SHA-256 指纹（防数据漂移，可溯源）
#   ① analyze_trades.py            原始交易日志 → ai_training_cnn 汇总/明细
#   ② validate_dataset.py           数据集质量校验（FAIL 非零退出；WARN 不阻断）
#   ③ build_instrument_map.py       品种归一化映射 config/instrument_map.csv
#   ③.⑤ analyze_mc_history.py       MC 信号汇总 → data/processed/mc/mc_analysis_report.csv（步骤④依赖）
#   ④ mc_trade_full_analysis.py     MC 信号 × 交易对齐 → mc_trade_full_report.csv + summary_*.csv
#   ⑤ verify_alignment_summaries.py 汇总表复算比对（ALL CHECKS PASSED 才通过）
#   ⑥ audit_alignment.py            分层抽样审计 + AUDIT.md
#   ⑦ shadow 对账（可选）            scripts/parse_shadow_logs.py 存在则运行，否则 WARN 跳过
#   ⑧ 规则产物（可选，存在则运行）：
#        build_rules_direction_filter.py     F3-3 R1-L1 方向/置信过滤对比
#        build_rules_direction_filter_hf.py  F3-3 R1-L2 高频技术指标过滤
#        build_rules_combo_filter.py         F3-3 R1-L1×R1-L2 组合过滤（MC 方向 + MA 趋势双确认）
#        build_rules_drawdown_breaker.py     F3-5 R3 回撤熔断模拟
#        build_rules_sizing.py               F3-6 仓位管理规则（赢面梯度 + 币种组冻结）
#        build_weekly_report.py              F3-2 最新完整周周报
#        build_validation_split.py           F3-6 样本内/外切分验证
#        build_profile_comparison.py         #3 4-Profile 对比（双层 profile × 账户组）
#        build_drift_monitor.py              #4 稳定性/漂移监控（描述性）
#
# 口径：D2 闭合样本 = is_active==False 且 exit_reason ∈ {TP,SL}；规则脚本自检
# 基准由 all_trades.parquet 现场复算（不硬编码行数）；明细与基准不一致时脚本以
# 非零退出，管线随之终止。
# 不执行 git commit；不开发任何下单/交易执行功能（R1-L2 高频技术指标过滤与
# R1-L1×R1-L2 组合过滤已作为只读分析纳入 ⑧b / ⑧b2）。
# =============================================================================
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PY="$ROOT/venv/bin/python"
# 兼容：无 venv 时回退到系统 python3
[ -x "$PY" ] || PY="python3"

# 预留日期参数：当前不解析
if [ "$#" -gt 0 ]; then
  echo "NOTE: 收到参数 $*；--start/--end 为预留项，当前脚本不解析、不过滤日期，按全量数据运行。"
fi

run_required() {
  local name="$1"; local script="$2"
  echo "=== ${name}: ${script} ==="
  if [ ! -f "${ROOT}/${script}" ]; then
    echo "❌ 必需脚本缺失: ${script}（管线终止，非零退出）"
    exit 1
  fi
  if ! "${PY}" "${ROOT}/${script}"; then
    echo "❌ 步骤失败: ${script}（Python 非零退出，管线终止）"
    exit 1
  fi
}

run_optional() {
  local name="$1"; local script="$2"
  echo "=== ${name}: ${script} ==="
  if [ ! -f "${ROOT}/${script}" ]; then
    echo "WARN: ${script} 缺失，跳过该步骤（不阻断管线）"
    return 0
  fi
  if ! "${PY}" "${ROOT}/${script}"; then
    echo "❌ 可选步骤失败: ${script}（非零退出，管线终止）"
    exit 1
  fi
}

echo "########## F3 一键管线启动（ROOT=${ROOT}） ##########"

run_required "⓪ snapshot_inputs.py 输入快照+指纹"           "scripts/snapshot_inputs.py"
run_required "① analyze_trades.py 原始交易汇总"            "scripts/analyze_trades.py"
run_required "② validate_dataset.py 数据集质量校验"         "scripts/validate_dataset.py"
run_required "③ build_instrument_map.py 品种映射表"         "scripts/build_instrument_map.py"
run_required "③.⑤ analyze_mc_history.py MC信号汇总"         "scripts/analyze_mc_history.py"
run_required "④ mc_trade_full_analysis.py MC×交易对齐分析"  "scripts/mc_trade_full_analysis.py"
run_required "⑤ verify_alignment_summaries.py 汇总复算校验"  "scripts/verify_alignment_summaries.py"
run_required "⑥ audit_alignment.py 对齐抽样审计"            "scripts/audit_alignment.py"

# ⑦ shadow 对账：并行片 A 负责 parse_shadow_logs.py；不存在时 WARN 跳过，仍 exit 0
run_optional "⑦ shadow 对账（可选）" "scripts/parse_shadow_logs.py"

# ⑧ 规则产物：脚本存在则依次运行，缺失仅告警跳过
run_optional "⑧a F3-3 R1-L1 方向/置信过滤"  "scripts/build_rules_direction_filter.py"
run_optional "⑧b F3-3 R1-L2 高频技术指标过滤" "scripts/build_rules_direction_filter_hf.py"
run_optional "⑧b2 F3-3 R1-L1×R1-L2 组合过滤" "scripts/build_rules_combo_filter.py"
run_optional "⑧c F3-5 R3 回撤熔断模拟"      "scripts/build_rules_drawdown_breaker.py"
run_optional "⑧d F3-6 仓位管理规则"          "scripts/build_rules_sizing.py"
run_optional "⑧e F3-2 周报生成器"            "scripts/build_weekly_report.py"
run_optional "⑧f F3-6 样本内/外切分验证"      "scripts/build_validation_split.py"
run_optional "⑧g #3 4-Profile 对比"          "scripts/build_profile_comparison.py"
run_optional "⑧h #4 稳定性/漂移监控"          "scripts/build_drift_monitor.py"

echo "########## 管线全部步骤结束 ##########"
echo "单测（手动执行，非管线内步骤）: ./venv/bin/python tests/test_mc_alignment_core.py"
