#!/bin/bash
# 示例2：批量检测 - 多科室并行处理
# 功能：批量检测 data 目录下所有科室材料，生成 JSON 报告

set -e

# 进入项目根目录（根据脚本位置调整）
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

cd "$PROJECT_ROOT"

echo "=========================================="
echo "示例2：批量检测 - 多科室并行处理"
echo "=========================================="

# 创建输出目录
mkdir -p ./output/example2

# 批量检测（使用 mock 模式，启用 4 并发）
echo "开始批量检测 data/ 目录下所有科室材料..."
python -m src.cli \
    -i ./data \
    -o ./output/example2/ \
    -f json \
    --mock \
    --parallel 4 \
    --recursive

echo ""
echo "批量检测完成！"
echo "报告已生成在 ./output/example2/ 目录"
echo ""
echo "如需同时生成 HTML 报告，可将 -f json 改为 -f all"