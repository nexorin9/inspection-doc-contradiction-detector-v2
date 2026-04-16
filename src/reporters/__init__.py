"""
报告生成层

提供 Markdown、JSON、HTML 等多种格式的报告生成功能。
"""

from .markdown_reporter import MarkdownReporter, generate_markdown_report
from .json_reporter import JSONReporter, generate_json_report
from .html_reporter import HTMLReporter, generate_html_report

__all__ = [
    "MarkdownReporter",
    "generate_markdown_report",
    "JSONReporter",
    "generate_json_report",
    "HTMLReporter",
    "generate_html_report",
]