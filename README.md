# 迎检材料跨文档矛盾智能检测器 v2

## 项目简介

本工具面向**医院等级评审、飞行检查**等迎检材料准备工作，对科室自查报告（Word）、纸质整改台账（Excel/拍照）、会议室纪要（PDF/扫描件）等多格式文档进行**跨文档矛盾智能检测**，辅助医务科在提交前自查材料一致性，发现材料间的数值矛盾、时间矛盾、状态矛盾、汇总矛盾等问题。

### 核心价值

- **提交前自查**：在材料上报前自动发现矛盾，降低迎检风险
- **纸质材料支持**：支持拍照扫描件 OCR识别，解决纸质台账数字化问题
- **整改优先级排序**：按严重程度自动排序整改清单，优先处理高风险矛盾
- **材料可信度评分**：0-100量化评分，直观反映材料一致性水平

## 核心功能

- **多格式文档支持**：Word (.docx)、Excel (.xlsx)、PDF、图片扫描件（OCR）
- **跨文档实体提取**：科室名、时间表达式、数值型指标、问题描述段落
- **规则型矛盾检测**：数值矛盾、时间矛盾、状态矛盾、汇总矛盾
- **LLM 语义矛盾检测**：基于大模型的语义级矛盾识别（可选）
- **矛盾优先级排序**：综合严重程度、涉及文档数、矛盾类型权重
- **材料可信度评分**：0-100 可信度分数 + 各文档分项评分
- **多种报告格式**：Markdown、JSON、结构化 HTML 可视化报告

## 技术架构

```mermaid
flowchart TB
    subgraph 输入层
        A1[Word 自查报告] --> D[统一文档加载器]
        A2[Excel 整改台账] --> D
        A3[PDF 会议纪要] --> D
        A4[扫描件/拍照] --> O[OCR 引擎]
        O --> D
    end

    subgraph 处理层
        D --> E[实体提取引擎]
        E --> EA[跨文档实体对齐]
        EA --> RE[规则矛盾检测]
        EA --> LE[LLM 矛盾检测]
        RE --> CM[矛盾融合去重]
        LE --> CM
        CM --> PS[优先级排序]
        PS --> CS[可信度评分]
    end

    subgraph 输出层
        CS --> MR[Markdown 报告]
        CS --> JR[JSON 报告]
        CS --> HR[HTML 可视化报告]
    end
```

### 目录结构

```
inspection-doc-contradiction-detector-v2/
├── src/
│   ├── adapters/          # 数据适配层
│   │   ├── base.py        # 适配器基类
│   │   ├── registry.py   # 适配器注册工厂
│   │   ├── word_adapter.py
│   │   ├── excel_adapter.py
│   │   ├── pdf_adapter.py
│   │   ├── image_adapter.py  # OCR 图像适配器
│   │   ├── text_adapter.py
│   │   └── document_loader.py  # 统一加载入口
│   ├── engines/           # 业务引擎
│   │   ├── entity_extractor.py    # 实体提取
│   │   ├── entity_aligner.py       # 跨文档对齐
│   │   ├── rule_contradiction_engine.py  # 规则矛盾检测
│   │   ├── llm_contradiction_engine.py # LLM 矛盾检测
│   │   ├── contradiction_merger.py      # 矛盾融合去重
│   │   ├── priority_scorer.py          # 优先级排序
│   │   ├── credibility_scorer.py       # 可信度评分
│   │   └── keyword_dicts.py             # 词典配置
│   ├── reporters/         # 报告生成
│   │   ├── markdown_reporter.py
│   │   ├── json_reporter.py
│   │   └── html_reporter.py
│   ├── cli.py            # CLI 主入口
│   ├── main.py           # Package 入口
│   ├── config.py         # 配置管理
│   └── logging_config.py # 日志系统
├── data/                 # 模拟数据 & 测试数据
│   ├── dept_a/          # 科室A示例（自查报告+台账+扫描件）
│   ├── dept_b/          # 科室B示例
│   ├── dept_c/          # 科室C示例
│   ├── boundary_test/    # 边界测试数据
│   └── ground_truth_contradictions.json  # 标准答案
├── config.yaml           # 主配置文件
├── requirements.txt     # Python 依赖
└── .env.example         # 环境变量示例
```

## 快速开始

### 环境要求

- Python 3.10+
- Windows/Linux/macOS

### 安装依赖

```bash
# 克隆项目
cd inspection-doc-contradiction-detector-v2

# 安装 Python 依赖
pip install -r requirements.txt

# 下载 PaddleOCR 模型（首次运行自动下载）
python -c "from paddleocr import PaddleOCR; ocr = PaddleOCR()"
```

### 配置环境变量（可选）

```bash
# 复制环境变量模板
cp .env.example .env

# 编辑 .env 填入 API Key
# ANTHROPIC_API_KEY=sk-xxx  # 如需使用 Claude 语义检测
# OPENAI_API_KEY=sk-xxx     # 或使用 OpenAI
```

> **提示**：不配置 API Key 也可以使用 Mock 模式进行测试。

### 基础用法（无 LLM）

```bash
# 检测单个科室材料目录，输出 HTML 报告
python -m src.cli -i ./data/dept_a -o ./output/report.html -f html

# 输出 Markdown 报告
python -m src.cli -i ./data/dept_a -o ./output/report.md -f md

# 批量检测多科室，输出所有格式
python -m src.cli -i ./data -o ./output -f all
```

### Mock 模式（本地测试，无需 API）

```bash
# 使用预设矛盾进行演示
python -m src.cli -i ./data/dept_a -o ./output/report.html -f html --mock
```

### 启用 LLM 语义检测

```bash
# 确保 .env 中配置了 ANTHROPIC_API_KEY 或 OPENAI_API_KEY
python -m src.cli -i ./data -o ./output -f all --use-llm
```

### 使用 Ollama 本地模型

若希望使用本地开源模型（如 llama3、qwen2、mistral、deepseek-r1），可使用 Ollama：

```bash
# 1. 安装 Ollama（macOS/Linux/Windows）
# 参见 https://ollama.com/download

# 2. 下载模型（如 llama3）
ollama pull llama3

# 3. 在 .env 中启用 Ollama
USE_OLLAMA=true
OLLAMA_MODEL=llama3
# 或直接设置 USE_OLLAMA=true，系统会自动检测

# 4. 确保 Ollama 服务正在运行（后台启动）
ollama serve

# 5. 运行检测
python -m src.cli -i ./data -o ./output -f all --use-llm
```

**支持的 Ollama 模型**：

| 模型 | 适用场景 | 备注 |
|------|---------|------|
| `llama3` | 通用场景 | 推荐首选 |
| `qwen2` | 中文场景 | 中文理解更好 |
| `mistral` | 通用场景 | 平衡性能 |
| `deepseek-r1` | 推理任务 | 适合复杂分析 |

**Ollama 配置说明**：

```bash
# 修改 .env 中的以下配置：
USE_OLLAMA=true          # 设为 true 优先使用 Ollama
OLLAMA_HOST=http://localhost:11434   # Ollama 服务地址
OLLAMA_MODEL=llama3      # 使用的模型名称
```

### CLI 完整参数

```bash
python -m src.cli \
    -i ./data/dept_a \           # 输入目录或文件
    -o ./output/report.html \    # 输出路径
    -f html \                    # 报告格式：md/json/html/all
    --use-llm \                  # 启用 LLM 语义检测
    --mock \                     # Mock 模式（跳过 LLM）
    --recursive \                # 递归处理子目录（默认开启）
    --extensions docx,pdf,jpg \  # 指定处理的文件扩展名
    --force-ocr \                # 强制对所有文档使用 OCR
    --parallel 4 \               # 并发处理文档数
    -v \                         # 详细日志
    -q \                         # 静默模式（仅输出报告路径）
    --config custom.yaml         # 自定义配置文件
```

## 配置说明

主配置文件 `config.yaml` 控制检测行为：

### 矛盾类型权重

```yaml
priority:
  type_weights:
    numeric: 2.0      # 数值矛盾权重
    time: 1.5         # 时间矛盾权重
    status: 2.5       # 状态矛盾权重（最严重）
    summary: 1.2      # 汇总矛盾权重
```

### 严重程度打分

```yaml
priority:
  severity_base:
    1: 10    # 轻微
    2: 25    # 小问题
    3: 40    # 中等问题
    4: 60    # 较大问题
    5: 80    # 严重问题
```

### LLM 配置

```yaml
contradiction_detection:
  llm:
    enabled: true
    provider: anthropic    # anthropic / openai / ollama / mock
    model: claude-3-sonnet-20240229
    temperature: 0.3
    mock_mode: true       # 设为 true 使用模拟数据
```

### OCR 配置

```yaml
ocr:
  language: chs           # 简体中文
  use_angle_cls: true     # 启用方向分类
  table_structure: true   # 启用表格结构还原
```

### 可信度等级阈值

```yaml
credibility:
  thresholds:
    excellent: 90    # 90分以上为优秀
    good: 75         # 75分以上为良好
    suspicious: 60   # 60分以上为可疑
    dangerous: 0     # 60分以下为危险
```

## 输出报告示例

### Markdown 报告

```markdown
# 迎检材料矛盾检测报告

## 执行摘要

| 指标 | 数值 |
|------|------|
| 总矛盾数 | 5 |
| 最高优先级分数 | 78.5 |
| 整体可信度 | 72.0 (可疑) |

## 矛盾清单（按优先级排序）

### 1. [严重] 数值矛盾 - 住院人次
- **分数**: 78.5
- **涉及文档**: 内科自查报告.docx, 内科整改台账.xlsx
- **矛盾描述**: 自查报告记载 Q3 住院人次为 1,250 人次，整改台账记载为 1,180 人次
- **整改建议**: 核实统计数据来源，确保两文档一致

### 2. [中等] 时间矛盾 - 整改完成时间
...
```

### HTML 报告预览

HTML 报告包含：
- **矛盾概览卡片**：总数、严重程度分布、可信度等级
- **优先级柱状图**：各矛盾优先级分数对比
- **可信度仪表盘**：整体评分与各文档分项评分
- **矛盾详情表格**：支持排序和筛选

### JSON 报告

结构化 JSON 输出，适合下游系统对接：

```json
{
  "report_title": "迎检材料矛盾检测报告",
  "summary": {
    "total_contradictions": 5,
    "overall_credibility_score": 72.0,
    "overall_level": "可疑"
  },
  "contradictions": [...],
  "document_scores": [...]
}
```

## 使用场景

| 场景 | 使用对象 | 文档类型 |
|------|---------|---------|
| 等级评审材料自查 | 医务科、质控办 | 自查报告 + 整改台账 |
| 飞行检查准备 | 院感科、护理部 | 科室材料 + 会议纪要 |
| 科室整改台账核对 | 医务科 | 纸质台账（拍照）+ Excel |
| 多部门会签材料检查 | 院办 | 各部门提交材料 |
| 日常质控自查 | 各科室 | 定期上报材料 |

## 技术栈

| 类别 | 技术 | 用途 |
|------|------|------|
| **核心语言** | Python 3.10+ | 核心逻辑、OCR、文档解析 |
| **OCR 引擎** | PaddleOCR | 图像/扫描件文字识别 |
| **文档读取** | python-docx, openpyxl, PyPDF2 | Word/Excel/PDF 解析 |
| **LLM 接口** | Anthropic / OpenAI API / Ollama（可选） | 语义矛盾检测 |
| **终端输出** | Rich | 彩色 CLI 输出、进度条 |
| **配置管理** | PyYAML | 配置文件解析 |
| **日期处理** | python-dateutil | 时间表达式解析 |

## 项目结构说明

### 数据适配层（adapters/）

负责从不同格式文档中提取文本内容：

| 适配器 | 支持格式 | 关键依赖 |
|--------|---------|---------|
| WordDocumentAdapter | .docx | python-docx |
| ExcelAdapter | .xlsx | openpyxl |
| PDFAdapter | .pdf | PyPDF2 |
| ImageAdapter | .jpg/.png | PaddleOCR |
| TextAdapter | .txt | 内置（编码自动检测） |

### 业务引擎（engines/）

1. **entity_extractor.py**：从文本中提取科室名、时间、数量指标、问题描述
2. **entity_aligner.py**：跨文档实体消歧，建立全局唯一 entity_id
3. **rule_contradiction_engine.py**：规则型矛盾检测（数值/时间/状态/汇总）
4. **llm_contradiction_engine.py**：LLM 语义矛盾检测
5. **contradiction_merger.py**：合并规则与 LLM 结果，去重
6. **priority_scorer.py**：计算矛盾优先级分数
7. **credibility_scorer.py**：计算材料可信度评分

### 报告生成器（reporters/）

| 报告器 | 输出格式 | 特点 |
|--------|---------|------|
| MarkdownReporter | .md | 纯文本，便于存档 |
| JSONReporter | .json | 结构化数据，便于程序处理 |
| HTMLReporter | .html | 可视化图表，交互式查看 |

## 常见问题

**Q: OCR 识别速度慢怎么办？**
A: 使用 `--parallel` 参数启用多线程并发处理，或使用 `--extensions` 只处理指定格式。

**Q: 如何处理竖版PDF或倾斜扫描件？**
A: OCR 引擎自动支持方向检测和倾斜校正；可配合 `--force-ocr` 确保使用 OCR。

**Q: LLM 检测耗时长或费用高？**
A: 使用 `--mock` 模式进行快速测试；或设置 `mock_mode: true` 在 config.yaml 中。

**Q: 如何只检测特定矛盾类型？**
A: 可修改 `config.yaml` 中 `priority.type_weights`，将不需要的类型设为 0。

## 示例脚本

项目提供了三个完整示例脚本，位于 `examples/` 目录：

| 示例 | 路径 | 功能说明 |
|------|------|---------|
| 示例1：基础用法 | `examples/example1_basic/run.sh` | 检测单个科室材料，输出 Markdown 报告 |
| 示例2：批量检测 | `examples/example2_batch/run.sh` | 批量检测多科室，启用 4 并发，输出 JSON |
| 示例3：LLM 模式 | `examples/example3_llm/run.sh` | 启用 LLM 语义检测（需配置 API Key） |

运行示例：

```bash
cd inspection-doc-contradiction-detector-v2

# 示例1：基础用法
bash examples/example1_basic/run.sh

# 示例2：批量检测
bash examples/example2_batch/run.sh

# 示例3：LLM 模式（需配置 API Key）
bash examples/example3_llm/run.sh
```

## 许可

MIT License

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
