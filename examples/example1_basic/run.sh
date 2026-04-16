#!/bin/bash
# 示例1：基础用法 - 检测单个科室材料
# 功能：检测 sample_dept_a 目录下的迎检材料，输出 Markdown 报告

set -e

# 进入项目根目录（根据脚本位置调整）
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

cd "$PROJECT_ROOT"

echo "=========================================="
echo "示例1：基础用法 - 单科室材料检测"
echo "=========================================="

# 创建输出目录
mkdir -p ./output/example1

# 运行检测（使用 mock 模式，无需 API Key）
python -m src.cli \
    -i ./data/dept_a \
    -o ./output/example1/report.md \
    -f md \
    --mock

echo ""
echo "检测完成！报告已生成："
echo "  ./output/example1/report.md"
echo ""
echo "如需查看 HTML 可视化报告，可运行："
echo "  python -m src.cli -i ./data/dept_a -o ./output/example1/report.html -f html --mock"