"""
适配器注册表模块

实现适配器工厂类，根据文件扩展名自动路由到对应的适配器。
"""

from typing import Dict, Type, List, Optional
from pathlib import Path
import logging

from .base import BaseAdapter, DocumentContent

logger = logging.getLogger(__name__)


class AdapterRegistry:
    """
    适配器注册表（工厂类）

    管理所有文档适配器的注册与路由，支持按扩展名自动选择适配器。
    """

    _adapters: Dict[str, Type[BaseAdapter]] = {}
    _initialized: bool = False

    @classmethod
    def register(cls, extension: str, adapter_class: Type[BaseAdapter]) -> None:
        """
        注册适配器

        Args:
            extension: 文件扩展名（不含点），如 "docx", "pdf"
            adapter_class: 适配器类
        """
        ext = extension.lower().lstrip(".")
        cls._adapters[ext] = adapter_class
        logger.debug(f"注册适配器: {ext} -> {adapter_class.__name__}")

    @classmethod
    def get_adapter(cls, file_path: str) -> BaseAdapter:
        """
        根据文件路径获取对应的适配器实例

        Args:
            file_path: 文档文件路径

        Returns:
            BaseAdapter: 适配器实例

        Raises:
            ValueError: 不支持的文件类型
        """
        path = Path(file_path)
        ext = path.suffix.lower().lstrip(".")

        if ext not in cls._adapters:
            supported = ", ".join(cls._adapters.keys())
            raise ValueError(
                f"不支持的文件类型: .{ext}。支持的类型: {supported}"
            )

        adapter_class = cls._adapters[ext]
        return adapter_class(file_path)

    @classmethod
    def get_supported_extensions(cls) -> List[str]:
        """获取所有支持的扩展名"""
        return list(cls._adapters.keys())

    @classmethod
    def is_supported(cls, file_path: str) -> bool:
        """检查文件类型是否支持"""
        path = Path(file_path)
        ext = path.suffix.lower().lstrip(".")
        return ext in cls._adapters

    @classmethod
    def load_document(cls, file_path: str) -> DocumentContent:
        """
        加载文档（便捷方法）

        相当于 get_adapter(file_path).extract()

        Args:
            file_path: 文档文件路径

        Returns:
            DocumentContent: 统一格式的文档内容
        """
        adapter = cls.get_adapter(file_path)
        return adapter.extract()

    @classmethod
    def initialize(cls) -> None:
        """
        初始化注册表，注册所有内置适配器

        此方法由 document_loader 调用，确保所有适配器已注册。
        """
        if cls._initialized:
            return

        # 延迟导入避免循环依赖
        from .word_adapter import WordDocumentAdapter
        from .doc_old_adapter import DocOldAdapter
        from .excel_adapter import ExcelAdapter
        from .pdf_adapter import PDFAdapter
        from .image_adapter import ImageAdapter
        from .text_adapter import TextAdapter

        # 注册内置适配器
        cls.register("docx", WordDocumentAdapter)
        cls.register("doc", DocOldAdapter)
        cls.register("xlsx", ExcelAdapter)
        cls.register("pdf", PDFAdapter)
        cls.register("jpg", ImageAdapter)
        cls.register("jpeg", ImageAdapter)
        cls.register("png", ImageAdapter)
        cls.register("txt", TextAdapter)

        cls._initialized = True
        logger.info(f"适配器注册表已初始化，支持类型: {cls.get_supported_extensions()}")
