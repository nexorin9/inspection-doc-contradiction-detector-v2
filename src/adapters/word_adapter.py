"""
Word 文档适配器

使用 python-docx 读取 .docx 文件，提取段落文本和表格内容。
"""

import logging
from pathlib import Path
from typing import List, Dict, Any

from docx import Document
from docx.table import Table as DocxTable
from docx.text.paragraph import Paragraph

from .base import (
    BaseAdapter,
    DocumentContent,
    Table,
    TableCell,
    TextBlock,
)

logger = logging.getLogger(__name__)


class WordDocumentAdapter(BaseAdapter):
    """
    Word 文档适配器

    继承 BaseAdapter，使用 python-docx 提取 .docx 文件的段落和表格内容。
    """

    supported_extensions = ["docx"]

    def extract(self) -> DocumentContent:
        """
        提取 Word 文档内容

        Returns:
            DocumentContent: 统一格式的文档内容
        """
        logger.info(f"开始提取 Word 文档: {self.file_path}")

        try:
            doc = Document(str(self.file_path))
        except Exception as e:
            logger.error(f"无法读取 Word 文档: {e}")
            raise RuntimeError(f"Word 文档读取失败: {e}")

        # 提取段落
        paragraphs = self._extract_paragraphs(doc)

        # 提取表格
        tables = self._extract_tables(doc)

        # 提取文档属性/元信息
        metadata = self._extract_metadata(doc)

        # 构建 sections（按标题分段）
        sections = self._build_sections(paragraphs)

        # 构建 text_blocks
        text_blocks = [
            TextBlock(text=p["text"], line_num=p["index"])
            for p in paragraphs
            if p["text"].strip()
        ]

        content = DocumentContent(
            doc_type="word",
            source_path=str(self.file_path),
            sections=sections,
            text_blocks=text_blocks,
            tables=tables,
            metadata=metadata,
            needs_ocr=False,
            ocr_applied=False,
        )

        logger.info(
            f"Word 文档提取完成: {len(paragraphs)} 段落, {len(tables)} 表格"
        )
        return content

    def _extract_paragraphs(self, doc: Document) -> List[Dict[str, Any]]:
        """
        提取文档中的所有段落

        Args:
            doc: Document 对象

        Returns:
            段落列表，每项包含 text 和 index
        """
        paragraphs = []
        for idx, para in enumerate(doc.paragraphs):
            text = para.text.strip()
            paragraphs.append({
                "text": text,
                "index": idx,
                "style": para.style.name if para.style else None,
            })
        return paragraphs

    def _extract_tables(self, doc: Document) -> List[Table]:
        """
        提取文档中的所有表格

        Args:
            doc: Document 对象

        Returns:
            Table 结构列表
        """
        tables = []
        for table_idx, docx_table in enumerate(doc.tables):
            rows = len(docx_table.rows)
            cols = len(docx_table.columns) if docx_table.rows else 0

            cells = []
            headers = []

            for row_idx, row in enumerate(docx_table.rows):
                row_cells = []
                for col_idx, cell in enumerate(row.cells):
                    cell_text = cell.text.strip()
                    row_cells.append(cell_text)

                    # 第一行作为表头
                    if row_idx == 0:
                        headers.append(cell_text)

                    cells.append(TableCell(
                        row=row_idx,
                        col=col_idx,
                        text=cell_text,
                    ))

                logger.debug(
                    f"表格 {table_idx} 行 {row_idx}: {row_cells}"
                )

            tables.append(Table(
                rows=rows,
                cols=cols,
                cells=cells,
                headers=headers,
            ))
            logger.debug(f"提取表格 {table_idx}: {rows}x{cols}")

        return tables

    def _extract_metadata(self, doc: Document) -> Dict[str, Any]:
        """
        提取文档元信息

        Args:
            doc: Document 对象

        Returns:
            元信息字典
        """
        metadata = {
            "paragraph_count": len(doc.paragraphs),
            "table_count": len(doc.tables),
        }

        # 提取核心属性
        core_props = doc.core_properties
        if core_props:
            metadata["author"] = getattr(core_props, "author", None)
            metadata["title"] = getattr(core_props, "title", None)
            metadata["subject"] = getattr(core_props, "subject", None)
            metadata["created"] = getattr(core_props, "created", None)
            metadata["modified"] = getattr(core_props, "modified", None)
            metadata["last_modified_by"] = getattr(
                core_props, "last_modified_by", None
            )

        return metadata

    def _build_sections(
        self, paragraphs: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        将段落按结构组织成 sections

        Args:
            paragraphs: 段落列表

        Returns:
            sections 列表
        """
        sections = []
        current_section = {"title": "默认章节", "content": "", "level": 0}

        for para in paragraphs:
            text = para["text"]
            style = para.get("style", "")

            # 检测标题样式（Heading 1-9）
            if style and "Heading" in style:
                # 保存当前章节
                if current_section["content"]:
                    sections.append(current_section)

                # 解析标题级别
                try:
                    level = int(style.replace("Heading ", "").replace("Heading", "1"))
                except (ValueError, AttributeError):
                    level = 1

                current_section = {
                    "title": text,
                    "content": "",
                    "level": level,
                    "style": style,
                }
            else:
                # 普通段落内容累加
                if current_section["content"]:
                    current_section["content"] += "\n" + text
                else:
                    current_section["content"] = text

        # 添加最后一个章节
        if current_section["content"]:
            sections.append(current_section)

        return sections
