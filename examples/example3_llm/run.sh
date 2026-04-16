#!/bin/bash
# 示例3：启用 LLM 语义检测模式
# 功能：使用 LLM 进行深度语义矛盾检测（需配置 API Key）
# 支持 Anthropic Claude 或 OpenAI GPT

set -e

# 进入项目根目录（根据脚本位置调整）
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

cd "$PROJECT_ROOT"

echo "=========================================="
echo "示例3：启用 LLM 语义矛盾检测"
echo "=========================================="

# 检查是否配置了 API Key
if [ -f .env ]; then
    echo "检测到 .env 配置文件..."
    source .env
fi

# 创建输出目录
mkdir -p ./output/example3

# LLM 模式检测
# 使用 --use-llm 启用 LLM（需在 .env 中配置 ANTHROPIC_API_KEY 或 OPENAI_API_KEY）
# 如未配置 LLM，则自动降级到 mock 模式
echo ""
echo "开始 LLM 语义检测..."
echo "（如未配置 API Key，将自动使用 mock 模式）"
echo ""

python -m src.cli \
    -i ./data/dept_a \
    -o ./output/example3/report.html \
    -f html \
    --use-llm \
    --parallel 2

echo ""
echo "LLM 检测完成！"
echo "报告已生成：./output/example3/report.html"
echo ""
echo "---"
echo "API Key 配置说明："
echo "在 .env 文件中添加以下任一配置："
echo "  ANTHROPIC_API_KEY=sk-ant-...   # Anthropic Claude"
echo "  OPENAI_API_KEY=sk-...          # OpenAI GPT"
echo ""
echo "或设置 config.yaml 中的 llm.provider 和 llm.model"