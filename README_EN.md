# Inspection Document Cross-Document Contradiction Intelligent Detector v2

## Project Overview

This tool is designed for hospital grade assessment and unannounced inspection preparation, providing **cross-document intelligent contradiction detection** across multiple formats including department self-review reports (Word), paper rectification ledgers (Excel/photos), and meeting minutes (PDF/scanned documents). It assists the medical affairs department in pre-submission self-inspection of material consistency, detecting issues such as numeric contradictions, time contradictions, status contradictions, and summary contradictions.

### Core Value

- **Pre-submission Self-inspection**: Automatically detect contradictions before material submission, reducing inspection risk
- **Paper Material Support**: Supports OCR recognition of photo scans, solving the digitization problem of paper ledgers
- **Rectification Priority Sorting**: Automatically prioritizes rectification list by severity, handling high-risk contradictions first
- **Material Credibility Scoring**: 0-100 quantitative scoring, intuitively reflecting material consistency level

## Core Features

- **Multi-format Document Support**: Word (.docx), Excel (.xlsx), PDF, Image scans (OCR)
- **Cross-document Entity Extraction**: Department names, time expressions, numeric indicators, problem description paragraphs
- **Rule-based Contradiction Detection**: Numeric, time, status, and summary contradictions
- **LLM Semantic Contradiction Detection**: Large model-based semantic-level contradiction recognition (optional)
- **Contradiction Priority Sorting**: Comprehensive severity, number of documents involved, and contradiction type weights
- **Material Credibility Scoring**: 0-100 credibility score + individual document scores
- **Multiple Report Formats**: Markdown, JSON, structured HTML visualization reports

## Technical Architecture

```mermaid
flowchart TB
    subgraph InputLayer
        A1[Word Self-Review Report] --> D[Unified Document Loader]
        A2[Excel Rectification Ledger] --> D
        A3[PDF Meeting Minutes] --> D
        A4[Scans/Photos] --> O[OCR Engine]
        O --> D
    end

    subgraph ProcessingLayer
        D --> E[Entity Extraction Engine]
        E --> EA[Cross-Document Entity Alignment]
        EA --> RE[Rule Contradiction Detection]
        EA --> LE[LLM Contradiction Detection]
        RE --> CM[Contradiction Merge & Deduplication]
        LE --> CM
        CM --> PS[Priority Sorting]
        PS --> CS[Credibility Scoring]
    end

    subgraph OutputLayer
        CS --> MR[Markdown Report]
        CS --> JR[JSON Report]
        CS --> HR[HTML Visualization Report]
    end
```

### Directory Structure

```
inspection-doc-contradiction-detector-v2/
├── src/
│   ├── adapters/          # Data adapter layer
│   │   ├── base.py        # Adapter base class
│   │   ├── registry.py   # Adapter registration factory
│   │   ├── word_adapter.py
│   │   ├── excel_adapter.py
│   │   ├── pdf_adapter.py
│   │   ├── image_adapter.py  # OCR image adapter
│   │   ├── text_adapter.py
│   │   └── document_loader.py  # Unified loader entry
│   ├── engines/           # Business engines
│   │   ├── entity_extractor.py    # Entity extraction
│   │   ├── entity_aligner.py       # Cross-document alignment
│   │   ├── rule_contradiction_engine.py  # Rule contradiction detection
│   │   ├── llm_contradiction_engine.py # LLM contradiction detection
│   │   ├── contradiction_merger.py      # Contradiction merge & dedup
│   │   ├── priority_scorer.py          # Priority sorting
│   │   ├── credibility_scorer.py       # Credibility scoring
│   │   └── keyword_dicts.py             # Dictionary configuration
│   ├── reporters/         # Report generation
│   │   ├── markdown_reporter.py
│   │   ├── json_reporter.py
│   │   └── html_reporter.py
│   ├── cli.py            # CLI main entry
│   ├── main.py           # Package entry
│   ├── config.py         # Configuration management
│   └── logging_config.py # Logging system
├── data/                 # Mock data & test data
│   ├── dept_a/          # Department A example (self-review + ledger + scans)
│   ├── dept_b/          # Department B example
│   ├── dept_c/          # Department C example
│   ├── boundary_test/    # Boundary test data
│   └── ground_truth_contradictions.json  # Ground truth
├── config.yaml           # Main configuration file
├── requirements.txt     # Python dependencies
└── .env.example         # Environment variable template
```

## Quick Start

### Environment Requirements

- Python 3.10+
- Windows/Linux/macOS

### Install Dependencies

```bash
# Clone the project
cd inspection-doc-contradiction-detector-v2

# Install Python dependencies
pip install -r requirements.txt

# Download PaddleOCR model (auto-downloaded on first run)
python -c "from paddleocr import PaddleOCR; ocr = PaddleOCR()"
```

### Configure Environment Variables (Optional)

```bash
# Copy environment variable template
cp .env.example .env

# Edit .env to add API Key
# ANTHROPIC_API_KEY=sk-xxx  # For Claude semantic detection
# OPENAI_API_KEY=sk-xxx     # Or use OpenAI
```

> **Note**: You can also test with Mock mode without configuring API keys.

### Basic Usage (Without LLM)

```bash
# Detect single department material directory, output HTML report
python -m src.cli -i ./data/dept_a -o ./output/report.html -f html

# Output Markdown report
python -m src.cli -i ./data/dept_a -o ./output/report.md -f md

# Batch detect multiple departments, output all formats
python -m src.cli -i ./data -o ./output -f all
```

### Mock Mode (Local Testing, No API Required)

```bash
# Use preset contradictions for demo
python -m src.cli -i ./data/dept_a -o ./output/report.html -f html --mock
```

### Enable LLM Semantic Detection

```bash
# Ensure ANTHROPIC_API_KEY or OPENAI_API_KEY is configured in .env
python -m src.cli -i ./data -o ./output -f all --use-llm
```

### Using Ollama Local Models

If you want to use local open-source models (such as llama3, qwen2, mistral, deepseek-r1), you can use Ollama:

```bash
# 1. Install Ollama (macOS/Linux/Windows)
# See https://ollama.com/download

# 2. Download model (e.g., llama3)
ollama pull llama3

# 3. Enable Ollama in .env
USE_OLLAMA=true
OLLAMA_MODEL=llama3
# Or just set USE_OLLAMA=true, the system will auto-detect

# 4. Ensure Ollama service is running (start in background)
ollama serve

# 5. Run detection
python -m src.cli -i ./data -o ./output -f all --use-llm
```

**Supported Ollama Models**:

| Model | Use Case | Notes |
|------|---------|-------|
| `llama3` | General purpose | Recommended first choice |
| `qwen2` | Chinese scenarios | Better Chinese understanding |
| `mistral` | General purpose | Balanced performance |
| `deepseek-r1` | Reasoning tasks | Suitable for complex analysis |

**Ollama Configuration**:

```bash
# Modify the following in .env:
USE_OLLAMA=true          # Set to true to prioritize Ollama
OLLAMA_HOST=http://localhost:11434   # Ollama service address
OLLAMA_MODEL=llama3      # Model name to use
```

### CLI Complete Parameters

```bash
python -m src.cli \
    -i ./data/dept_a \           # Input directory or file
    -o ./output/report.html \    # Output path
    -f html \                    # Report format: md/json/html/all
    --use-llm \                  # Enable LLM semantic detection
    --mock \                     # Mock mode (skip LLM)
    --recursive \                # Recursively process subdirectories (enabled by default)
    --extensions docx,pdf,jpg \  # Specify file extensions to process
    --force-ocr \                # Force OCR on all documents
    --parallel 4 \              # Number of concurrent document processing
    -v \                         # Verbose logging
    -q \                         # Quiet mode (only output report path)
    --config custom.yaml         # Custom config file
```

## Configuration Guide

The main configuration file `config.yaml` controls detection behavior:

### Contradiction Type Weights

```yaml
priority:
  type_weights:
    numeric: 2.0      # Numeric contradiction weight
    time: 1.5         # Time contradiction weight
    status: 2.5       # Status contradiction weight (most severe)
    summary: 1.2      # Summary contradiction weight
```

### Severity Scoring

```yaml
priority:
  severity_base:
    1: 10    # Minor
    2: 25    # Small issue
    3: 40    # Medium issue
    4: 60    # Larger issue
    5: 80    # Severe issue
```

### LLM Configuration

```yaml
contradiction_detection:
  llm:
    enabled: true
    provider: anthropic    # anthropic / openai / ollama / mock
    model: claude-3-sonnet-20240229
    temperature: 0.3
    mock_mode: true       # Set to true to use mock data
```

### OCR Configuration

```yaml
ocr:
  language: chs           # Simplified Chinese
  use_angle_cls: true     # Enable direction classification
  table_structure: true   # Enable table structure restoration
```

### Credibility Level Thresholds

```yaml
credibility:
  thresholds:
    excellent: 90    # Score 90+ is excellent
    good: 75         # Score 75+ is good
    suspicious: 60   # Score 60+ is suspicious
    dangerous: 0     # Score below 60 is dangerous
```

## Output Report Examples

### Markdown Report

```markdown
# Inspection Material Contradiction Detection Report

## Executive Summary

| Metric | Value |
|------|------|
| Total Contradictions | 5 |
| Highest Priority Score | 78.5 |
| Overall Credibility | 72.0 (Suspicious) |

## Contradiction List (Sorted by Priority)

### 1. [Severe] Numeric Contradiction - Hospital Admissions
- **Score**: 78.5
- **Documents Involved**: Internal Medicine Self-Review Report.docx, Internal Medicine Rectification Ledger.xlsx
- **Contradiction Description**: Self-review report records Q3 hospital admissions as 1,250, rectification ledger records 1,180
- **Rectification Suggestion**: Verify statistical data sources, ensure consistency between documents

### 2. [Medium] Time Contradiction - Rectification Completion Time
...
```

### HTML Report Preview

HTML report includes:
- **Contradiction Overview Cards**: Total count, severity distribution, credibility level
- **Priority Bar Chart**: Contradiction priority score comparison
- **Credibility Dashboard**: Overall score and individual document scores
- **Contradiction Detail Table**: Sortable and filterable

### JSON Report

Structured JSON output, suitable for downstream system integration:

```json
{
  "report_title": "Inspection Material Contradiction Detection Report",
  "summary": {
    "total_contradictions": 5,
    "overall_credibility_score": 72.0,
    "overall_level": "Suspicious"
  },
  "contradictions": [...],
  "document_scores": [...]
}
```

## Use Cases

| Scenario | Users | Document Types |
|------|---------|---------|
| Grade Assessment Material Self-inspection | Medical Affairs, Quality Control Office | Self-review report + Rectification ledger |
| Unannounced Inspection Preparation | Hospital Infection Control, Nursing Department | Department materials + Meeting minutes |
| Department Rectification Ledger Verification | Medical Affairs | Paper ledger (photo) + Excel |
| Multi-department Joint Signature Material Check | Hospital Office | Materials from all departments |
| Daily Quality Control Self-inspection | All Departments | Periodic submitted materials |

## Tech Stack

| Category | Technology | Purpose |
|------|------|------|
| **Core Language** | Python 3.10+ | Core logic, OCR, document parsing |
| **OCR Engine** | PaddleOCR | Image/scanned document text recognition |
| **Document Reading** | python-docx, openpyxl, PyPDF2 | Word/Excel/PDF parsing |
| **LLM Interface** | Anthropic / OpenAI API / Ollama (optional) | Semantic contradiction detection |
| **Terminal Output** | Rich | Colorful CLI output, progress bars |
| **Configuration** | PyYAML | Config file parsing |
| **Date Processing** | python-dateutil | Time expression parsing |

## Project Structure Details

### Data Adapter Layer (adapters/)

Responsible for extracting text content from different format documents:

| Adapter | Supported Formats | Key Dependencies |
|--------|---------|---------|
| WordDocumentAdapter | .docx | python-docx |
| ExcelAdapter | .xlsx | openpyxl |
| PDFAdapter | .pdf | PyPDF2 |
| ImageAdapter | .jpg/.png | PaddleOCR |
| TextAdapter | .txt | Built-in (auto encoding detection) |

### Business Engines (engines/)

1. **entity_extractor.py**: Extract department names, times, quantity indicators, problem descriptions from text
2. **entity_aligner.py**: Cross-document entity disambiguation, establish global unique entity_id
3. **rule_contradiction_engine.py**: Rule-based contradiction detection (numeric/time/status/summary)
4. **llm_contradiction_engine.py**: LLM semantic contradiction detection
5. **contradiction_merger.py**: Merge rule and LLM results, deduplicate
6. **priority_scorer.py**: Calculate contradiction priority scores
7. **credibility_scorer.py**: Calculate material credibility scores

### Report Generators (reporters/)

| Reporter | Output Format | Features |
|--------|---------|------|
| MarkdownReporter | .md | Plain text, easy archiving |
| JSONReporter | .json | Structured data, easy programmatic processing |
| HTMLReporter | .html | Visualization charts, interactive viewing |

## FAQ

**Q: OCR recognition is slow, what should I do?**
A: Use `--parallel` parameter to enable multi-threaded concurrent processing, or use `--extensions` to only process specified formats.

**Q: How to handle vertical PDFs or tilted scans?**
A: OCR engine automatically supports direction detection and tilt correction; combine with `--force-ocr` to ensure OCR is used.

**Q: LLM detection is time-consuming or expensive?**
A: Use `--mock` mode for quick testing; or set `mock_mode: true` in config.yaml.

**Q: How to detect only specific contradiction types?**
A: Modify `priority.type_weights` in `config.yaml`, set unwanted types to 0.

## Example Scripts

The project provides three complete example scripts in the `examples/` directory:

| Example | Path | Description |
|------|------|---------|
| Example 1: Basic Usage | `examples/example1_basic/run.sh` | Detect single department materials, output Markdown report |
| Example 2: Batch Detection | `examples/example2_batch/run.sh` | Batch detect multiple departments, enable 4 concurrency, output JSON |
| Example 3: LLM Mode | `examples/example3_llm/run.sh` | Enable LLM semantic detection (requires API Key configuration) |

Run examples:

```bash
cd inspection-doc-contradiction-detector-v2

# Example 1: Basic usage
bash examples/example1_basic/run.sh

# Example 2: Batch detection
bash examples/example2_batch/run.sh

# Example 3: LLM mode (requires API Key configuration)
bash examples/example3_llm/run.sh
```

## License

MIT License

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
