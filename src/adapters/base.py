"""
数据适配层基类模块

定义统一的文档提取接口，所有文档适配器须继承 BaseAdapter 并实现 extract_text() 方法。
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from pathlib import Path


@dataclass
class TextBlock:
    """文本块结构"""
    text: str
    page_num: Optional[int] = None
    bbox: Optional[tuple] = None  # (x0, y0, x1, y1)
    confidence: Optional[float] = None
    line_num: Optional[int] = None


@dataclass
class TableCell:
    """表格单元格"""
    row: int
    col: int
    text: str
    bbox: Optional[tuple] = None


@dataclass
class Table:
    """表格结构"""
    rows: int
    cols: int
    cells: List[TableCell] = field(default_factory=list)
    headers: List[str] = field(default_factory=list)


@dataclass
class DocumentContent:
    """统一文档内容结构"""
    doc_type: str  # 如 "word", "pdf", "image", "excel", "text"
    source_path: str
    sections: List[Dict[str, Any]] = field(default_factory=list)  # [{title, content}]
    text_blocks: List[TextBlock] = field(default_factory=list)  # 纯文本块列表
    tables: List[Table] = field(default_factory=list)  # 表格列表
    metadata: Dict[str, Any] = field(default_factory=dict)  # 文档元信息
    needs_ocr: bool = False  # 是否需要 OCR 处理
    ocr_applied: bool = False  # 是否已应用 OCR

    def get_full_text(self) -> str:
        """获取所有文本内容"""
        texts = [block.text for block in self.text_blocks]
        for section in self.sections:
            if "content" in section:
                texts.append(section["content"])
        return "\n".join(texts)


class BaseAdapter(ABC):
    """
    文档适配器抽象基类

    所有文档类型适配器须继承此类并实现 extract() 方法。
    """

    # 支持的文件扩展名（子类覆盖）
    supported_extensions: List[str] = []

    def __init__(self, file_path: str):
        """
        初始化适配器

        Args:
            file_path: 文档文件路径
        """
        self.file_path = Path(file_path)
        if not self.file_path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

    @abstractmethod
    def extract(self) -> DocumentContent:
        """
        提取文档内容

        Returns:
            DocumentContent: 统一格式的文档内容

        Raises:
            NotImplementedError: 子类须实现此方法
        """
        raise NotImplementedError("子类须实现 extract() 方法")

    def get_extension(self) -> str:
        """获取文件扩展名（不含点）"""
        return self.file_path.suffix.lstrip(".").lower()

    def is_supported(self) -> bool:
        """检查当前文件是否被此适配器支持"""
        return self.get_extension() in self.supported_extensions

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} for {self.file_path.name}>"
