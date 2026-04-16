"""
PDF 文档适配器

使用 PyPDF2 读取 PDF 文本内容，处理扫描件（无文字层时返回空并标记 needs_ocr）。
"""

import logging
from pathlib import Path
from typing import List, Dict, Any

from PyPDF2 import PdfReader
from PyPDF2.errors import PdfReadError

from .base import (
    BaseAdapter,
    DocumentContent,
    TextBlock,
)

logger = logging.getLogger(__name__)


class PDFAdapter(BaseAdapter):
    """
    PDF 文档适配器

    继承 BaseAdapter，使用 PyPDF2 提取 PDF 文本内容。
    对于扫描件（无文字层），标记 needs_ocr=True。
    """

    supported_extensions = ["pdf"]

    def extract(self) -> DocumentContent:
        """
        提取 PDF 文档内容

        Returns:
            DocumentContent: 统一格式的文档内容
        """
        logger.info(f"开始提取 PDF 文档: {self.file_path}")

        try:
            reader = PdfReader(str(self.file_path))
        except (PdfReadError, Exception) as e:
            logger.error(f"无法读取 PDF 文档: {e}")
            raise RuntimeError(f"PDF 文档读取失败: {e}")

        pages_data = []
        all_text_blocks: List[TextBlock] = []
        sections: List[Dict[str, Any]] = []
        needs_ocr = False

        # 提取每页内容
        for page_num, page in enumerate(reader.pages):
            page_text = self._extract_page_text(page, page_num)
            pages_data.append({
                "page_num": page_num + 1,
                "text": page_text,
                "needs_ocr": False,
            })

            # 检查是否有实际文本内容
            if not page_text.strip():
                # 可能是扫描件
                pages_data[-1]["needs_ocr"] = True
                needs_ocr = True
                logger.warning(
                    f"第 {page_num + 1} 页无文字层，可能是扫描件"
                )
            else:
                # 累积文本块
                lines = page_text.split("\n")
                for line_idx, line in enumerate(lines):
                    if line.strip():
                        all_text_blocks.append(TextBlock(
                            text=line.strip(),
                            page_num=page_num + 1,
                            line_num=line_idx,
                        ))

        # 构建 sections（按页组织）
        sections = self._build_sections(pages_data)

        # 提取 PDF 元信息
        metadata = self._extract_metadata(reader)

        content = DocumentContent(
            doc_type="pdf",
            source_path=str(self.file_path),
            sections=sections,
            text_blocks=all_text_blocks,
            tables=[],  # PDF 表格提取暂不实现（需要 pdfplumber）
            metadata=metadata,
            needs_ocr=needs_ocr,
            ocr_applied=False,
        )

        logger.info(
            f"PDF 文档提取完成: {len(reader.pages)} 页, "
            f"文本块 {len(all_text_blocks)}, needs_ocr={needs_ocr}"
        )
        return content

    def _extract_page_text(self, page, page_num: int) -> str:
        """
        提取单页文本

        Args:
            page: PdfReader 的页面对象
            page_num: 页码（从 0 开始）

        Returns:
            str: 页面文本内容
        """
        try:
            text = page.extract_text()
            if text:
                return text.strip()
            return ""
        except Exception as e:
            logger.warning(f"第 {page_num + 1} 页文本提取失败: {e}")
            return ""

    def _build_sections(
        self, pages_data: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        将页面数据组织成 sections

        Args:
            pages_data: 页面数据列表

        Returns:
            sections 列表
        """
        sections = []
        for page_info in pages_data:
            page_num = page_info["page_num"]
            text = page_info["text"]

            if text.strip():
                sections.append({
                    "title": f"第 {page_num} 页",
                    "content": text,
                    "level": 0,
                    "page_num": page_num,
                })

        return sections

    def _extract_metadata(self, reader: PdfReader) -> Dict[str, Any]:
        """
        提取 PDF 元信息

        Args:
            reader: PdfReader 对象

        Returns:
            元信息字典
        """
        metadata: Dict[str, Any] = {
            "page_count": len(reader.pages),
        }

        # 提取 PDF 信息字典
        try:
            doc_info = reader.metadata
            if doc_info:
                metadata["author"] = doc_info.get("/Author")
                metadata["title"] = doc_info.get("/Title")
                metadata["subject"] = doc_info.get("/Subject")
                metadata["creator"] = doc_info.get("/Creator")
                metadata["producer"] = doc_info.get("/Producer")
                metadata["creation_date"] = doc_info.get("/CreationDate")
                metadata["modification_date"] = doc_info.get("/ModDate")
        except Exception as e:
            logger.warning(f"提取 PDF 元信息失败: {e}")

        return metadata