"""
文本文件适配器

读取 .txt 文件，支持 UTF-8 和 GBK 编码自动检测。
"""

import logging
from pathlib import Path
from typing import List, Dict, Any

from .base import (
    BaseAdapter,
    DocumentContent,
    TextBlock,
)

logger = logging.getLogger(__name__)

# 支持的编码列表（按优先级）
SUPPORTED_ENCODINGS = ["utf-8", "utf-8-sig", "gbk", "gb2312", "gb18030", "big5"]


class TextAdapter(BaseAdapter):
    """
    文本文件适配器

    继承 BaseAdapter，读取 .txt 文件，支持编码自动检测。
    """

    supported_extensions = ["txt"]

    def extract(self) -> DocumentContent:
        """
        提取文本文件内容

        Returns:
            DocumentContent: 统一格式的文档内容
        """
        logger.info(f"开始提取文本文件: {self.file_path}")

        # 自动检测编码
        encoding = self._detect_encoding()
        logger.info(f"检测到编码: {encoding}")

        # 读取文件内容
        lines = self._read_lines(encoding)

        # 构建 text_blocks
        text_blocks = [
            TextBlock(text=line["text"].strip(), line_num=line["line_num"])
            for line in lines
            if line["text"].strip()
        ]

        # 构建 sections（将内容组织成章节）
        sections = self._build_sections(lines)

        # 提取元信息
        metadata = self._extract_metadata(lines, encoding)

        content = DocumentContent(
            doc_type="text",
            source_path=str(self.file_path),
            sections=sections,
            text_blocks=text_blocks,
            tables=[],  # 纯文本文件无表格
            metadata=metadata,
            needs_ocr=False,
            ocr_applied=False,
        )

        logger.info(f"文本文件提取完成: {len(lines)} 行")
        return content

    def _detect_encoding(self) -> str:
        """
        自动检测文件编码

        尝试多种编码，返回第一个成功解码的编码。

        Returns:
            str: 检测到的编码名称
        """
        # 首先尝试检测 BOM
        with open(self.file_path, "rb") as f:
            raw = f.read(4)

        # 检查 BOM
        if raw.startswith(b"\xef\xbb\xbf"):
            return "utf-8-sig"
        elif raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
            # UTF-16 小端或大端
            return "utf-16"

        # 尝试逐个编码检测
        for encoding in SUPPORTED_ENCODINGS:
            try:
                with open(self.file_path, "r", encoding=encoding) as f:
                    f.read()
                return encoding
            except (UnicodeDecodeError, LookupError):
                continue

        # 最后尝试二进制读取后解码
        logger.warning(
            f"无法确定编码，使用默认 utf-8 编码: {self.file_path}"
        )
        return "utf-8"

    def _read_lines(self, encoding: str) -> List[Dict[str, Any]]:
        """
        读取文件所有行

        Args:
            encoding: 文件编码

        Returns:
            行列表，每项包含 line_num 和 text
        """
        lines = []
        try:
            with open(self.file_path, "r", encoding=encoding) as f:
                for idx, line in enumerate(f, start=1):
                    lines.append({
                        "line_num": idx,
                        "text": line.rstrip("\r\n"),
                    })
        except Exception as e:
            logger.error(f"读取文件失败: {e}")
            raise RuntimeError(f"文本文件读取失败: {e}")

        return lines

    def _build_sections(
        self, lines: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        将行数据组织成 sections

        按空行分割成段落，每段作为一个 section。

        Args:
            lines: 行列表

        Returns:
            sections 列表
        """
        sections = []
        current_section: Dict[str, Any] = {"title": "段落 1", "content": "", "level": 0}
        section_index = 1

        for line in lines:
            text = line["text"].strip()

            # 空行作为段落分隔符
            if not text:
                if current_section["content"]:
                    sections.append(current_section)
                    section_index += 1
                    current_section = {"title": f"段落 {section_index}", "content": "", "level": 0}
                continue

            # 追加到当前段落
            if current_section["content"]:
                current_section["content"] += "\n" + text
            else:
                current_section["content"] = text

        # 添加最后一个段落
        if current_section["content"]:
            sections.append(current_section)

        # 如果没有分段，创建默认段落
        if not sections and lines:
            sections.append({
                "title": "全文",
                "content": "\n".join(line["text"] for line in lines if line["text"].strip()),
                "level": 0,
            })

        return sections

    def _extract_metadata(
        self, lines: List[Dict[str, Any]], encoding: str
    ) -> Dict[str, Any]:
        """
        提取文件元信息

        Args:
            lines: 行列表
            encoding: 检测到的编码

        Returns:
            元信息字典
        """
        total_lines = len(lines)
        non_empty_lines = sum(1 for line in lines if line["text"].strip())
        total_chars = sum(len(line["text"]) for line in lines)

        return {
            "encoding": encoding,
            "total_lines": total_lines,
            "non_empty_lines": non_empty_lines,
            "total_chars": total_chars,
        }