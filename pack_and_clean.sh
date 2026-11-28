#!/bin/bash
# pack_and_clean.sh — 归档日志，传输后自动清理服务器空间
set -e

DATE_SUFFIX=$(date +%Y%m%d)
OUTPUT_FILE="deeplogtrace_archive_${DATE_SUFFIX}.tar.gz"

echo "📦 扫描文件..."
[ -d "logs" ] && echo "  ✅ logs/ 目录存在" && HAS_LOGS=1 || HAS_LOGS=0
[ -d "daily_results" ] && echo "  ✅ daily_results/ 目录存在" && HAS_RES=1 || HAS_RES=0

if [ $HAS_LOGS -eq 0 ] && [ $HAS_RES -eq 0 ]; then
    echo "❌ 未找到数据目录，退出"
    exit 1
fi

echo "📦 正在打包: $OUTPUT_FILE"
if [ $HAS_LOGS -eq 1 ] && [ $HAS_RES -eq 1 ]; then
    tar -czf "$OUTPUT_FILE" logs/ daily_results/
elif [ $HAS_LOGS -eq 1 ]; then
    tar -czf "$OUTPUT_FILE" logs/
else
    tar -czf "$OUTPUT_FILE" daily_results/
fi

SIZE=$(du -h "$OUTPUT_FILE" | cut -f1)
echo "✅ 打包完成: $OUTPUT_FILE ($SIZE)"

read -p "⚠️  删除服务器上的原始文件？(y/N): " CONFIRM
if [ "$CONFIRM" = "y" ] || [ "$CONFIRM" = "Y" ]; then
    [ $HAS_LOGS -eq 1 ] && rm -rf logs/ && echo "  ✅ logs/ 已删除"
    [ $HAS_RES -eq 1 ] && rm -rf daily_results/ && echo "  ✅ daily_results/ 已删除"
    echo "✅ 服务器空间已释放"
else
    echo "ℹ️  保留原始文件"
fi

echo ""
echo "📤 传输命令（在 MacBook 终端执行）："
echo "  scp ubuntu@你的服务器IP:~/projects/ai_training_cnn/$OUTPUT_FILE ~/projects/DeepLogTrace/data/raw/"
echo ""
