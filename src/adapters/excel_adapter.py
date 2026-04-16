"""
Excel 文档适配器

使用 openpyxl 读取 .xlsx 文件，提取每个 sheet 的行列数据。
"""

import logging
from pathlib import Path
from typing import List, Dict, Any, Optional

from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet

from .base import (
    BaseAdapter,
    DocumentContent,
    Table,
    TableCell,
    TextBlock,
)

logger = logging.getLogger(__name__)


class ExcelAdapter(BaseAdapter):
    """
    Excel 文档适配器

    继承 BaseAdapter，使用 openpyxl 提取 .xlsx 文件的多 sheet 数据。
    """

    supported_extensions = ["xlsx"]

    def extract(self) -> DocumentContent:
        """
        提取 Excel 文档内容

        Returns:
            DocumentContent: 统一格式的文档内容
        """
        logger.info(f"开始提取 Excel 文档: {self.file_path}")

        try:
            wb = load_workbook(
                str(self.file_path),
                data_only=True,  # 读取公式的计算结果而非公式
                read_only=True,  # 只读模式提升大文件性能
            )
        except Exception as e:
            logger.error(f"无法读取 Excel 文档: {e}")
            raise RuntimeError(f"Excel 文档读取失败: {e}")

        # 提取所有 sheet
        sheets = self._extract_sheets(wb)

        # 提取所有表格
        tables = self._extract_tables_from_sheets(wb, sheets)

        # 提取文档元信息
        metadata = self._extract_metadata(wb, sheets)

        # 构建 text_blocks（sheet名称作为文本块）
        text_blocks = self._build_text_blocks(sheets)

        # 构建 sections（按 sheet 分段）
        sections = self._build_sections(sheets)

        content = DocumentContent(
            doc_type="excel",
            source_path=str(self.file_path),
            sections=sections,
            text_blocks=text_blocks,
            tables=tables,
            metadata=metadata,
            needs_ocr=False,
            ocr_applied=False,
        )

        logger.info(
            f"Excel 文档提取完成: {len(sheets)} 个 sheet, {len(tables)} 个表格"
        )

        # 关闭工作簿
        wb.close()

        return content

    def _extract_sheets(self, wb) -> List[Dict[str, Any]]:
        """
        提取所有 sheet 的基本信息

        Args:
            wb: Workbook 对象

        Returns:
            Sheet 信息列表
        """
        sheets = []
        for idx, sheet_name in enumerate(wb.sheetnames):
            sheet = wb[sheet_name]
            sheets.append({
                "name": sheet_name,
                "index": idx,
                "max_row": sheet.max_row,
                "max_col": sheet.max_column,
            })
            logger.debug(f"发现 Sheet: {sheet_name} ({sheet.max_row}x{sheet.max_column})")
        return sheets

    def _extract_tables_from_sheets(
        self, wb, sheets: List[Dict[str, Any]]
    ) -> List[Table]:
        """
        从所有 sheet 中提取表格数据

        Args:
            wb: Workbook 对象
            sheets: Sheet 信息列表

        Returns:
            Table 结构列表
        """
        tables = []

        for sheet_info in sheets:
            sheet_name = sheet_info["name"]
            sheet = wb[sheet_name]

            rows = sheet_info["max_row"]
            cols = sheet_info["max_col"]

            if rows == 0 or cols == 0:
                logger.debug(f"Sheet '{sheet_name}' 为空，跳过")
                continue

            cells = []
            headers = []
            sheet_rows_data = []

            for row_idx, row in enumerate(sheet.iter_rows(max_row=rows, max_col=cols)):
                row_data = []
                for col_idx, cell in enumerate(row):
                    cell_text = self._get_cell_text(cell)
                    row_data.append(cell_text)

                    cells.append(TableCell(
                        row=row_idx,
                        col=col_idx,
                        text=cell_text,
                    ))

                    # 第一行作为表头
                    if row_idx == 0 and cell_text.strip():
                        headers.append(cell_text)

                sheet_rows_data.append(row_data)

                logger.debug(f"Sheet '{sheet_name}' 行 {row_idx}: {row_data[:5]}...")

            # 构建 sheet 元信息（用于后续分析）
            sheet_metadata = {
                "sheet_name": sheet_name,
                "total_rows": rows,
                "total_cols": cols,
                "header_row": sheet_rows_data[0] if sheet_rows_data else [],
                "data_rows": sheet_rows_data[1:] if len(sheet_rows_data) > 1 else [],
            }

            tables.append(Table(
                rows=rows,
                cols=cols,
                cells=cells,
                headers=headers,
            ))

            logger.debug(
                f"提取 Sheet '{sheet_name}' 表格: {rows}x{cols}, "
                f"表头: {headers[:3]}..."
            )

        return tables

    def _get_cell_text(self, cell) -> str:
        """
        获取单元格文本值

        处理不同类型的单元格值（数字、日期、公式等）

        Args:
            cell: Cell 对象

        Returns:
            单元格的文本表示
        """
        if cell.value is None:
            return ""

        # 数值类型
        if isinstance(cell.value, (int, float)):
            # 避免浮点数精度问题
            if isinstance(cell.value, float) and cell.value.is_integer():
                return str(int(cell.value))
            return str(cell.value)

        # 字符串或其他类型
        return str(cell.value)

    def _extract_metadata(
        self, wb, sheets: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        提取文档元信息

        Args:
            wb: Workbook 对象
            sheets: Sheet 信息列表

        Returns:
            元信息字典
        """
        metadata = {
            "sheet_count": len(sheets),
            "sheet_names": [s["name"] for s in sheets],
            "sheets_summary": [
                {
                    "name": s["name"],
                    "rows": s["max_row"],
                    "cols": s["max_col"],
                }
                for s in sheets
            ],
        }

        # 尝试提取文档属性
        if hasattr(wb, "properties"):
            props = wb.properties
            if props.title:
                metadata["title"] = props.title
            if props.creator:
                metadata["author"] = props.creator
            if props.description:
                metadata["description"] = props.description

        return metadata

    def _build_text_blocks(self, sheets: List[Dict[str, Any]]) -> List[TextBlock]:
        """
        将 sheet 名称构建为 text_blocks

        Args:
            sheets: Sheet 信息列表

        Returns:
            TextBlock 列表
        """
        text_blocks = []

        for sheet_info in sheets:
            text_blocks.append(TextBlock(
                text=f"[Sheet: {sheet_info['name']}]",
                line_num=sheet_info["index"],
            ))

        return text_blocks

    def _build_sections(self, sheets: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        将 sheet 组织为 sections

        Args:
            sheets: Sheet 信息列表

        Returns:
            sections 列表
        """
        sections = []

        for sheet_info in sheets:
            sections.append({
                "title": sheet_info["name"],
                "content": f"行数: {sheet_info['max_row']}, 列数: {sheet_info['max_col']}",
                "level": 1,
                "sheet_index": sheet_info["index"],
            })

        return sections