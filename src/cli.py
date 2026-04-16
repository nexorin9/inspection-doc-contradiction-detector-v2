"""
CLI 主入口

迎检材料跨文档矛盾智能检测器命令行工具。
支持目录/文件列表输入，多格式报告输出（Markdown/JSON/HTML）。
"""

import argparse
import logging
import os
import sys
from pathlib import Path
from typing import List, Optional

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.logging import RichHandler
from tqdm import tqdm

# 配置日志（使用 RichHandler 实现彩色输出）
# 注意：basicConfig 只配置 root logger，子 logger 需要单独配置
logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    datefmt="[%X]",
    handlers=[RichHandler(console=Console(stderr=True), rich_tracebacks=True)]
)
logger = logging.getLogger("inspection_detector")


def setup_logging(verbose: bool = False, quiet: bool = False):
    """配置日志级别

    Args:
        verbose: 详细日志模式，输出 DEBUG 级别日志
        quiet: 静默模式，仅输出最终报告路径
    """
    if verbose and quiet:
        # 优先级：verbose > quiet
        quiet = False

    # 获取 root logger（basicConfig 配置的是 root logger）
    root_logger = logging.getLogger()

    if quiet:
        # 静默模式：只显示 ERROR 级别日志
        root_logger.setLevel(logging.ERROR)
        for handler in root_logger.handlers:
            handler.setLevel(logging.ERROR)
    elif verbose:
        root_logger.setLevel(logging.DEBUG)
        for handler in root_logger.handlers:
            handler.setLevel(logging.DEBUG)
    else:
        # 默认：INFO 级别
        root_logger.setLevel(logging.INFO)
        for handler in root_logger.handlers:
            handler.setLevel(logging.INFO)


def parse_args():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        prog="inspection-detector",
        description="迎检材料跨文档矛盾智能检测器 v2",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例用法:
  # 检测单个科室材料目录
  python -m src.cli -i ./data/sample_dept_a -o ./output/report.md

  # 批量检测多科室，使用 mock LLM 模式
  python -m src.cli -i ./data -o ./output/ -f md --mock

  # 生成 HTML 可视化报告
  python -m src.cli -i ./data/sample_dept_a -o ./output/report.html -f html

  # 启用 LLM 语义检测（需配置 API Key）
  python -m src.cli -i ./data -o ./output/ -f json --use-llm
        """
    )

    parser.add_argument(
        "-i", "--input",
        required=True,
        help="输入目录路径或文件列表（逗号分隔，多文件用引号包裹）"
    )
    parser.add_argument(
        "-o", "--output",
        required=True,
        help="输出报告路径（文件或目录）"
    )
    parser.add_argument(
        "-f", "--format",
        choices=["md", "json", "html", "all"],
        default="md",
        help="报告格式（md/json/html/all），默认 md"
    )
    parser.add_argument(
        "--use-llm",
        action="store_true",
        help="启用 LLM 语义矛盾检测（需配置 API Key）"
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Mock 模式：跳过 LLM，使用预设矛盾进行演示"
    )
    parser.add_argument(
        "--recursive",
        action="store_true",
        default=True,
        help="递归处理子目录（默认启用）"
    )
    parser.add_argument(
        "--extensions",
        default=None,
        help="指定处理的文件扩展名，逗号分隔，如 docx,pdf,jpg"
    )
    parser.add_argument(
        "--force-ocr",
        action="store_true",
        help="强制对所有文档使用 OCR（即使有文字层）"
    )
    parser.add_argument(
        "--ocr-language",
        default="ch",
        choices=["ch", "en", "ch_cht"],
        help="OCR 语言设置，默认简体中文（ch）"
    )
    parser.add_argument(
        "--parallel",
        type=int,
        default=1,
        help="并发处理文档数（默认 1，>1 启用多线程）"
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="输出详细日志"
    )
    parser.add_argument(
        "-q", "--quiet",
        action="store_true",
        help="仅输出最终报告路径"
    )
    parser.add_argument(
        "--config",
        default="config.yaml",
        help="配置文件路径，默认 config.yaml"
    )

    return parser.parse_args()


def run_pipeline(
    input_path: str,
    output_path: str,
    format: str,
    use_llm: bool,
    mock: bool,
    recursive: bool,
    extensions: Optional[str],
    force_ocr: bool,
    ocr_language: str,
    parallel: int,
    config_path: str,
    console: Console,
    quiet: bool = False,
) -> int:
    """
    执行完整检测 pipeline

    Args:
        quiet: 静默模式，仅输出最终报告路径

    Returns:
        0 表示成功，非 0 表示失败
    """
    from src.adapters.document_loader import load_documents_batch, DocumentLoadError
    from src.engines.entity_extractor import EntityExtractor, ExtractionResult
    from src.engines.entity_aligner import EntityAligner, AlignmentResult
    from src.engines.rule_contradiction_engine import (
    RuleContradictionEngine,
    ContradictionResult,
    add_suggestions_to_contradictions,
    auto_detect_suggestion_provider,
)
    from src.engines.llm_contradiction_engine import LLMContradictionEngine, LLMContradictionResult
    from src.engines.contradiction_merger import ContradictionMerger, MergeResult
    from src.engines.priority_scorer import PriorityScorer, PriorityResult
    from src.engines.credibility_scorer import CredibilityScorer, CredibilityResult, IntegrityChecker
    from src.reporters.markdown_reporter import MarkdownReporter, ReportMetadata as MDRMetadata
    from src.reporters.json_reporter import JSONReporter, ReportMetadata as JSONMetadata
    from src.reporters.html_reporter import HTMLReporter

    if not quiet:
        console.print(Panel.fit(
            "[bold cyan]迎检材料矛盾检测器 v2[/bold cyan]\n"
            "等级评审/飞检材料一致性自动检测",
            border_style="cyan"
        ))

    # 1. 加载配置
    config_path_obj = Path(config_path)
    if config_path_obj.exists():
        try:
            import yaml
            with open(config_path_obj, "r", encoding="utf-8") as f:
                config = yaml.safe_load(f)
            logger.info(f"配置文件加载成功: {config_path}")
        except Exception as e:
            logger.warning(f"配置文件加载失败，使用默认配置: {e}")
            config = {}
    else:
        logger.warning(f"配置文件不存在: {config_path}，使用默认配置")
        config = {}

    # 2. 收集输入文件
    input_path_obj = Path(input_path)
    file_paths: List[str] = []

    if input_path_obj.is_dir():
        # 目录模式：收集目录下所有支持的文件
        recursive_flag = recursive
        ext_filter = None
        if extensions:
            ext_filter = [e.strip().lstrip(".").lower() for e in extensions.split(",")]

        # 使用 tqdm 进度条显示文件扫描进度
        try:
            files = []
            pattern = "**/*" if recursive_flag else "*"
            all_paths = list(input_path_obj.glob(pattern))
            for p in tqdm(all_paths, desc="扫描文件", unit="文件", disable=quiet):
                if p.is_file():
                    if ext_filter is None or p.suffix.lstrip(".").lower() in ext_filter:
                        files.append(str(p))
            file_paths = files
        except Exception as e:
            if not quiet:
                console.print(f"[red]扫描目录失败: {e}[/red]")
            return 1

        if not quiet:
            console.print(f"[green]✓[/green] 找到 {len(file_paths)} 个文件")
        else:
            logger.info(f"找到 {len(file_paths)} 个文件")
    elif "," in input_path:
        # 逗号分隔的文件列表
        file_paths = [p.strip() for p in input_path.split(",")]
    else:
        # 单文件
        file_paths = [input_path]

    if not file_paths:
        if not quiet:
            console.print("[red]错误: 未找到任何支持的文件[/red]")
        return 1

    # 3. 加载文档
    if not quiet:
        console.print(f"\n[bold cyan]步骤 1/7:[/bold cyan] 加载文档...")
    loaded_docs = []
    doc_paths_for_credibility = []

    # 使用 load_documents_batch 支持并发
    batch_results = load_documents_batch(
        file_paths,
        force_ocr=force_ocr,
        ocr_language=ocr_language,
        max_workers=parallel,
    )

    # 重建 doc_paths 映射（保持与 loaded_docs 顺序一致）
    loaded_docs = batch_results
    doc_paths_for_credibility = file_paths[:len(loaded_docs)]

    logger.info(f"文档加载完成: {len(loaded_docs)}/{len(file_paths)} 成功")

    if not loaded_docs:
        if not quiet:
            console.print("[red]错误: 没有成功加载任何文档[/red]")
        return 1

    # 4. 提取实体
    if not quiet:
        console.print(f"\n[bold cyan]步骤 2/7:[/bold cyan] 提取实体...")
    extractor = EntityExtractor()
    extraction_results: List[ExtractionResult] = []

    # 使用 tqdm 进度条显示实体提取进度
    for doc_content in tqdm(loaded_docs, desc="提取实体", unit="文档", disable=quiet):
        result = extractor.extract(doc_content)
        extraction_results.append(result)

    total_entities = sum(len(r.entities) for r in extraction_results)
    logger.info(f"实体提取完成: 共 {total_entities} 个实体")

    # 5. 对齐实体
    if not quiet:
        console.print(f"\n[bold cyan]步骤 3/7:[/bold cyan] 对齐实体...")
    aligner = EntityAligner()
    alignment_result = aligner.align(extraction_results, doc_paths_for_credibility)

    logger.info(
        f"实体对齐完成: {len(alignment_result.aligned_entities)} 个对齐实体"
    )

    # 6. 矛盾检测
    if not quiet:
        console.print(f"\n[bold cyan]步骤 4/7:[/bold cyan] 矛盾检测...")

    # 规则矛盾检测
    rule_engine = RuleContradictionEngine()
    rule_result: ContradictionResult = rule_engine.detect(alignment_result)
    logger.info(f"规则矛盾检测完成: {len(rule_result.contradictions)} 个矛盾")

    # LLM 矛盾检测
    if mock:
        if not quiet:
            console.print("[yellow]  Mock 模式：跳过 LLM 调用，使用预设矛盾[/yellow]")
        llm_result = LLMContradictionResult(
            llm_contradictions=[],
            provider="mock",
            metadata={"mode": "mock", "note": "mock mode, no LLM calls"}
        )
    elif use_llm:
        llm_config = config.get("contradiction_detection", {}).get("llm", {})
        mock_mode = llm_config.get("mock_mode", True)
        if mock_mode:
            if not quiet:
                console.print("[yellow]  LLM 配置为 mock 模式，使用预设矛盾[/yellow]")
            llm_result = LLMContradictionResult(
                llm_contradictions=[],
                provider="mock",
                metadata={"mode": "mock", "note": "configured mock mode"}
            )
        else:
            llm_provider = llm_config.get("provider", "anthropic")
            llm_model = llm_config.get("model", "")
            llm_engine = LLMContradictionEngine(
                provider=llm_provider,
                model=llm_model,
                mock_mode=False,
            )
            llm_result = llm_engine.detect(alignment_result)
            logger.info(f"LLM 矛盾检测完成: {len(llm_result.llm_contradictions)} 个矛盾")
    else:
        if not quiet:
            console.print("[dim]  未启用 LLM 模式（添加 --use-llm 启用）[/dim]")
        llm_result = LLMContradictionResult(
            llm_contradictions=[],
            provider="none",
            metadata={"mode": "disabled"}
        )

    # 7. 融合矛盾
    if not quiet:
        console.print(f"\n[bold cyan]步骤 5/7:[/bold cyan] 融合矛盾...")
    merger = ContradictionMerger()
    merge_result: MergeResult = merger.merge(rule_result, llm_result)
    logger.info(f"矛盾融合完成: {len(merge_result.merged_contradictions)} 个矛盾")

    if not merge_result.merged_contradictions:
        if not quiet:
            console.print("[green]✓ 未检测到矛盾！材料一致性良好。[/green]")

    # 7.5 生成整改建议（LLM 辅助）
    if merge_result.merged_contradictions:
        if mock or (not use_llm and not config.get("contradiction_detection", {}).get("llm", {}).get("enabled", False)):
            # Mock 模式或未启用 LLM：使用 mock 生成整改建议
            if not quiet:
                console.print("[dim]  整改建议使用 mock 模式生成[/dim]")
            add_suggestions_to_contradictions(
                merge_result.merged_contradictions,
                provider="mock",
            )
        else:
            # 使用真实 LLM 生成整改建议
            llm_config = config.get("contradiction_detection", {}).get("llm", {})
            llm_provider = llm_config.get("provider", "anthropic")
            llm_model = llm_config.get("model", "")
            if not quiet:
                console.print(f"[dim]  整改建议使用 {llm_provider} 模式生成[/dim]")
            add_suggestions_to_contradictions(
                merge_result.merged_contradictions,
                provider=llm_provider,
                model=llm_model,
            )
        logger.info(f"整改建议生成完成")

    # 8. 优先级排序
    if not quiet:
        console.print(f"\n[bold cyan]步骤 6/7:[/bold cyan] 优先级排序...")
    priority_config = config.get("priority", {})
    if priority_config:
        scorer = PriorityScorer.from_config_file(config_path)
    else:
        scorer = PriorityScorer()
    priority_result: PriorityResult = scorer.score(merge_result)
    logger.info(
        f"优先级排序完成: 最高分={priority_result.metadata['score_stats']['max']:.2f}"
    )

    # 9. 可信度评分
    credibility_config = config.get("credibility", {})
    if credibility_config:
        cred_scorer = CredibilityScorer()
    else:
        cred_scorer = CredibilityScorer()
    credibility_result: CredibilityResult = cred_scorer.score(
        merge_result=merge_result,
        priority_result=priority_result,
        document_paths=doc_paths_for_credibility,
    )
    logger.info(
        f"可信度评分完成: 整体分数={credibility_result.overall_score:.2f} "
        f"({credibility_result.overall_level})"
    )

    # 10. 材料完整性检查
    integrity_config = config.get("integrity_check", {})
    integrity_checker = IntegrityChecker(
        required_documents=integrity_config.get("required_documents", []),
        missing_penalty=integrity_config.get("missing_document_penalty", 10),
        apply_to_credibility=integrity_config.get("apply_to_credibility", True),
    )
    integrity_result = integrity_checker.check(doc_paths_for_credibility)
    logger.info(
        f"完整性检查完成: 缺失{len(integrity_result.missing_required)}项必含文档, "
        f"完整性分数={integrity_result.integrity_score:.1f}"
    )

    # 11. 生成报告
    if not quiet:
        console.print(f"\n[bold cyan]步骤 7/7:[/bold cyan] 生成报告...")

    # 构建报告元数据
    md_metadata = MDRMetadata(
        report_title="迎检材料矛盾检测报告",
        input_documents=doc_paths_for_credibility,
        total_documents=len(doc_paths_for_credibility),
    )
    json_metadata = JSONMetadata(
        report_title="迎检材料矛盾检测报告",
        input_documents=doc_paths_for_credibility,
        total_documents=len(doc_paths_for_credibility),
        analysis_version="v2.0",
    )

    output_path_obj = Path(output_path)
    output_dir = output_path_obj.parent if output_path_obj.suffix not in [".md", ".json", ".html"] else output_path_obj.parent
    output_dir.mkdir(parents=True, exist_ok=True)

    report_files = []

    if format in ["md", "all"]:
        md_reporter = MarkdownReporter()
        if format == "all":
            md_output = output_dir / "contradiction_report.md"
        else:
            md_output = output_path_obj if output_path_obj.suffix == ".md" else output_dir / output_path_obj.name
        if md_output.suffix != ".md":
            md_output = md_output.with_suffix(".md")
        md_reporter.save(
            str(md_output),
            priority_result,
            credibility_result,
            md_metadata,
            integrity_result,
        )
        report_files.append(str(md_output))
        if not quiet:
            console.print(f"[green]✓[/green] Markdown 报告: {md_output}")

    if format in ["json", "all"]:
        json_reporter = JSONReporter()
        if format == "all":
            json_output = output_dir / "contradiction_report.json"
        else:
            json_output = output_path_obj if output_path_obj.suffix == ".json" else output_dir / output_path_obj.name
        if json_output.suffix != ".json":
            json_output = json_output.with_suffix(".json")
        json_reporter.save(
            str(json_output),
            priority_result,
            credibility_result,
            json_metadata,
            integrity_result,
        )
        report_files.append(str(json_output))
        if not quiet:
            console.print(f"[green]✓[/green] JSON 报告: {json_output}")

    if format in ["html", "all"]:
        html_reporter = HTMLReporter()
        if format == "all":
            html_output = output_dir / "contradiction_report.html"
        else:
            html_output = output_path_obj if output_path_obj.suffix == ".html" else output_dir / output_path_obj.name
        if html_output.suffix != ".html":
            html_output = html_output.with_suffix(".html")
        html_reporter.save(
            str(html_output),
            priority_result,
            credibility_result,
        )
        report_files.append(str(html_output))
        if not quiet:
            console.print(f"[green]✓[/green] HTML 报告: {html_output}")

    # 11. 打印摘要（quiet 模式下仅输出报告路径）
    if quiet:
        # 静默模式：只输出最终报告路径
        for f in report_files:
            print(f)
    else:
        _print_summary(console, priority_result, credibility_result, report_files)

    return 0


def _print_summary(
    console: Console,
    priority_result: "PriorityResult",
    credibility_result: "CredibilityResult",
    report_files: List[str],
):
    """打印检测摘要"""
    console.print()

    # 矛盾摘要表
    table = Table(title="矛盾检测摘要", show_header=True, header_style="bold cyan")
    table.add_column("指标", style="cyan")
    table.add_column("数值", justify="right", style="green")

    table.add_row("总矛盾数", str(priority_result.metadata.get("total_output", 0)))
    if priority_result.metadata.get("score_stats"):
        stats = priority_result.metadata["score_stats"]
        table.add_row("最高优先级分数", f"{stats['max']:.1f}")
        table.add_row("平均优先级分数", f"{stats['avg']:.1f}")

    table.add_row("整体可信度", f"{credibility_result.overall_score:.1f} ({credibility_result.overall_level})")
    table.add_row("检测报告数", str(len(report_files)))

    console.print(table)

    # 可信度详情
    if credibility_result.document_scores:
        doc_table = Table(title="各文档可信度评分", show_header=True, header_style="bold magenta")
        doc_table.add_column("文档", style="cyan")
        doc_table.add_column("分数", justify="right")
        doc_table.add_column("等级", justify="center")
        doc_table.add_column("矛盾数", justify="right")

        for ds in credibility_result.document_scores:
            level_color = {
                "优秀": "green",
                "良好": "cyan",
                "可疑": "yellow",
                "危险": "red",
            }.get(ds.level, "white")
            doc_table.add_row(
                ds.doc_name,
                f"{ds.credibility_score:.1f}",
                f"[{level_color}]{ds.level}[/{level_color}]",
                str(ds.contradiction_count),
            )
        console.print(doc_table)

    # 输出路径
    if report_files:
        console.print("\n[bold green]报告已生成:[/bold green]")
        for f in report_files:
            console.print(f"  • {f}")


def main():
    """CLI 主入口"""
    args = parse_args()
    setup_logging(verbose=args.verbose, quiet=args.quiet)

    console = Console()

    try:
        exit_code = run_pipeline(
            input_path=args.input,
            output_path=args.output,
            format=args.format,
            use_llm=args.use_llm,
            mock=args.mock,
            recursive=args.recursive,
            extensions=args.extensions,
            force_ocr=args.force_ocr,
            ocr_language=args.ocr_language,
            parallel=args.parallel,
            config_path=args.config,
            console=console,
            quiet=args.quiet,
        )
        sys.exit(exit_code)
    except KeyboardInterrupt:
        console.print("\n[yellow]用户中断[/yellow]")
        sys.exit(130)
    except Exception as e:
        console.print(f"[red]错误: {e}[/red]")
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
