"""
旧版 Word 文档适配器 (.doc)

支持 .doc 旧版 Word 格式，使用 pywin32（Windows）或 antiword（Linux/Mac）作为备选。
由于旧版 .doc 格式复杂，提取能力有限：Windows/pywin32 可提取段落和表格，antiword 仅提取纯文本。
"""

import logging
import platform
import subprocess
import tempfile
from pathlib import Path
from typing import List, Dict, Any, Optional

from .base import (
    BaseAdapter,
    DocumentContent,
    Table,
    TableCell,
    TextBlock,
)

logger = logging.getLogger(__name__)


class DocOldAdapter(BaseAdapter):
    """
    旧版 Word 文档适配器 (.doc)

    继承 BaseAdapter，支持 .doc 格式。
    使用 pywin32（Windows）或 antiword（Linux/Mac）提取内容。
    """

    supported_extensions = ["doc"]

    def extract(self) -> DocumentContent:
        """
        提取旧版 Word 文档内容

        Returns:
            DocumentContent: 统一格式的文档内容
        """
        logger.info(f"开始提取旧版 Word 文档: {self.file_path}")

        system = platform.system()

        try:
            if system == "Windows":
                content = self._extract_with_pywin32()
            elif system == "Linux":
                content = self._extract_with_antiword()
            elif system == "Darwin":
                # macOS 也尝试 antiword
                content = self._extract_with_antiword()
            else:
                # 未知系统，尝试 antiword
                content = self._extract_with_antiword()
        except Exception as e:
            logger.error(f"无法读取 .doc 文档: {e}")
            # 最后尝试基于文本的提取
            content = self._extract_as_text_fallback()

        logger.info(f"旧版 Word 文档提取完成")
        return content

    def _extract_with_pywin32(self) -> DocumentContent:
        """
        使用 pywin32 提取 .doc 内容（仅 Windows）

        Returns:
            DocumentContent: 统一格式的文档内容
        """
        try:
            import win32com.client
            import pythoncom
        except ImportError:
            logger.warning("pywin32 未安装，尝试使用 antiword 或文本模式")
            return self._extract_with_antiword()

        # 初始化 COM
        pythoncom.CoInitialize()

        try:
            # 启动 Word 应用
            word = win32com.client.Dispatch("Word.Application")
            word.Visible = False

            try:
                # 打开文档
                doc = word.Documents.Open(str(self.file_path.absolute()))

                try:
                    # 提取段落
                    paragraphs = []
                    for idx, para in enumerate(doc.Paragraphs):
                        text = para.Range.Text.strip()
                        if text:
                            paragraphs.append({
                                "text": text,
                                "index": idx,
                                "style": para.Style.Name if para.Style else None,
                            })

                    # 提取表格
                    tables = []
                    for table_idx, word_table in enumerate(doc.Tables):
                        rows = word_table.Rows.Count
                        cols = word_table.Columns.Count

                        cells = []
                        headers = []

                        for row_idx in range(1, rows + 1):
                            row_cells = []
                            for col_idx in range(1, cols + 1):
                                cell = word_table.Cell(row_idx, col_idx)
                                cell_text = cell.Range.Text.strip().replace("\r", "").replace("\x07", "")
                                row_cells.append(cell_text)

                                if row_idx == 1:
                                    headers.append(cell_text)

                                cells.append(TableCell(
                                    row=row_idx - 1,
                                    col=col_idx - 1,
                                    text=cell_text,
                                ))

                        tables.append(Table(
                            rows=rows,
                            cols=cols,
                            cells=cells,
                            headers=headers,
                        ))

                    # 构建 sections
                    sections = self._build_sections(paragraphs)

                    # 构建 text_blocks
                    text_blocks = [
                        TextBlock(text=p["text"], line_num=p["index"])
                        for p in paragraphs
                        if p["text"].strip()
                    ]

                    # 提取元信息
                    metadata = {
                        "paragraph_count": len(paragraphs),
                        "table_count": len(tables),
                        "author": doc.BuiltInDocumentProperties.get("Author", None) if doc.BuiltInDocumentProperties else None,
                        "title": doc.BuiltInDocumentProperties.get("Title", None) if doc.BuiltInDocumentProperties else None,
                        "extraction_method": "pywin32",
                    }

                    return DocumentContent(
                        doc_type="word_old",
                        source_path=str(self.file_path),
                        sections=sections,
                        text_blocks=text_blocks,
                        tables=tables,
                        metadata=metadata,
                        needs_ocr=False,
                        ocr_applied=False,
                    )

                finally:
                    doc.Close(False)

            finally:
                word.Quit()

        finally:
            pythoncom.CoUninitialize()

    def _extract_with_antiword(self) -> DocumentContent:
        """
        使用 antiword 提取 .doc 内容（Linux/Mac）

        antiword 只支持纯文本提取，不支持表格。

        Returns:
            DocumentContent: 统一格式的文档内容
        """
        # 检查 antiword 是否安装
        try:
            subprocess.run(
                ["antiword"],
                capture_output=True,
                check=False,
            )
        except FileNotFoundError:
            logger.warning("antiword 未安装，尝试文本模式提取")
            return self._extract_as_text_fallback()

        try:
            # 使用 antiword 提取文本
            result = subprocess.run(
                ["antiword", "-f", str(self.file_path)],
                capture_output=True,
                text=True,
                timeout=60,
            )

            if result.returncode != 0:
                logger.warning(f"antiword 提取失败: {result.stderr}")
                return self._extract_as_text_fallback()

            text = result.stdout

            # 按行分割构建段落
            paragraphs = []
            for idx, line in enumerate(text.split("\n")):
                line = line.strip()
                if line:
                    paragraphs.append({
                        "text": line,
                        "index": idx,
                        "style": None,
                    })

            # 构建 sections
            sections = [{"title": "文档内容", "content": text, "level": 0}]

            # 构建 text_blocks
            text_blocks = [
                TextBlock(text=p["text"], line_num=p["index"])
                for p in paragraphs
            ]

            metadata = {
                "paragraph_count": len(paragraphs),
                "table_count": 0,
                "extraction_method": "antiword",
                "note": "antiword 仅支持纯文本提取，表格未提取",
            }

            return DocumentContent(
                doc_type="word_old",
                source_path=str(self.file_path),
                sections=sections,
                text_blocks=text_blocks,
                tables=[],  # antiword 不支持表格
                metadata=metadata,
                needs_ocr=False,
                ocr_applied=False,
            )

        except subprocess.TimeoutExpired:
            logger.error("antiword 处理超时")
            return self._extract_as_text_fallback()
        except Exception as e:
            logger.error(f"antiword 提取失败: {e}")
            return self._extract_as_text_fallback()

    def _extract_as_text_fallback(self) -> DocumentContent:
        """
        基于文本的降级提取（当 pywin32 和 antiword 都不可用时）

        尝试直接读取文件文本内容。

        Returns:
            DocumentContent: 统一格式的文档内容
        """
        logger.warning("使用降级文本提取模式，内容可能不完整")

        text_parts = []

        # 尝试不同编码
        encodings = ["utf-8", "gbk", "gb2312", "latin-1"]

        for encoding in encodings:
            try:
                with open(self.file_path, "r", encoding=encoding) as f:
                    content = f.read()
                    # 过滤掉二进制字符
                    text = "".join(
                        c for c in content
                        if c.isprintable() or c in "\n\r\t"
                    )
                    if text.strip():
                        text_parts.append(text)
                        break
            except (UnicodeDecodeError, LookupError):
                continue

        # 如果所有编码都失败，使用二进制读取后过滤
        if not text_parts:
            try:
                with open(self.file_path, "rb") as f:
                    content = f.read()
                    # 尝试提取可见字符
                    text = ""
                    for byte in content:
                        if 32 <= byte < 127 or byte in (9, 10, 13):
                            text += chr(byte)
                        else:
                            text += " "
                    text_parts.append(text)
            except Exception as e:
                logger.error(f"降级文本提取也失败: {e}")
                text_parts.append("[无法提取文档内容]")

        text = "\n".join(text_parts)

        # 按行分割
        paragraphs = []
        for idx, line in enumerate(text.split("\n")):
            line = line.strip()
            if line:
                paragraphs.append({
                    "text": line,
                    "index": idx,
                    "style": None,
                })

        sections = [{"title": "文档内容", "content": text, "level": 0}]
        text_blocks = [
            TextBlock(text=p["text"], line_num=p["index"])
            for p in paragraphs
        ]

        metadata = {
            "paragraph_count": len(paragraphs),
            "table_count": 0,
            "extraction_method": "text_fallback",
            "note": "内容可能不完整，请安装 pywin32 (Windows) 或 antiword (Linux/Mac) 以获得完整提取",
        }

        return DocumentContent(
            doc_type="word_old",
            source_path=str(self.file_path),
            sections=sections,
            text_blocks=text_blocks,
            tables=[],
            metadata=metadata,
            needs_ocr=False,
            ocr_applied=False,
        )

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

            # 检测标题样式
            if style and ("Heading" in style or "标题" in style or "标题 " in str(style)):
                # 保存当前章节
                if current_section["content"]:
                    sections.append(current_section)

                # 解析标题级别
                level = 1
                if "Heading" in style:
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