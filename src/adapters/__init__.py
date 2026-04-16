"""
数据适配层

提供统一的文档读取接口，支持 Word、Excel、PDF、图像（OCR）、文本等多种格式。
"""

from .base import (
    BaseAdapter,
    DocumentContent,
    TextBlock,
    Table,
    TableCell,
)
from .registry import AdapterRegistry
from .word_adapter import WordDocumentAdapter
from .excel_adapter import ExcelAdapter
from .image_adapter import ImageAdapter

__all__ = [
    "BaseAdapter",
    "DocumentContent",
    "TextBlock",
    "Table",
    "TableCell",
    "AdapterRegistry",
    "WordDocumentAdapter",
    "ExcelAdapter",
    "ImageAdapter",
]
