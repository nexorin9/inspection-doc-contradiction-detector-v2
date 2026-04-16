"""
实体提取引擎

从统一文档内容中提取关键实体：科室名、时间表达式、数值型指标、问题描述段落。
"""

import re
import logging
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Set
from pathlib import Path
from collections import defaultdict

from dateutil import parser as date_parser
from dateutil.relativedelta import relativedelta

from ..adapters.base import DocumentContent, TextBlock, Table, TableCell
from .keyword_dicts import (
    DEPARTMENT_FULL_NAMES,
    DEPARTMENT_SHORT_NAMES,
    DEPARTMENT_ALIASES,
    PROBLEM_KEYWORDS,
    INDICATOR_NAMES,
    STATUS_KEYWORDS,
    TIME_PATTERNS,
    NUMERIC_PATTERNS,
    get_all_department_names,
    get_all_indicator_names,
)

logger = logging.getLogger(__name__)


@dataclass
class Entity:
    """实体结构"""
    type: str  # "department", "time", "numeric", "problem", "status"
    value: str  # 实体文本值
    source_doc: str  # 来源文档
    source_location: str  # 来源位置，如 "page_1:line_5" 或 "table_0:row_2:col_3"
    confidence: float = 1.0  # 置信度
    metadata: Dict[str, Any] = field(default_factory=dict)  # 额外元数据

    def to_dict(self) -> Dict[str, Any]:
        return {
            "type": self.type,
            "value": self.value,
            "source_doc": self.source_doc,
            "source_location": self.source_location,
            "confidence": self.confidence,
            "metadata": self.metadata,
        }


@dataclass
class ExtractionResult:
    """提取结果"""
    entities: List[Entity] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)  # 统计信息等

    def to_dict(self) -> Dict[str, Any]:
        return {
            "entities": [e.to_dict() for e in self.entities],
            "metadata": self.metadata,
        }

    def get_by_type(self, entity_type: str) -> List[Entity]:
        """按类型获取实体"""
        return [e for e in self.entities if e.type == entity_type]

    def get_departments(self) -> List[Entity]:
        return self.get_by_type("department")

    def get_times(self) -> List[Entity]:
        return self.get_by_type("time")

    def get_numerics(self) -> List[Entity]:
        return self.get_by_type("numeric")

    def get_problems(self) -> List[Entity]:
        return self.get_by_type("problem")

    def get_statuses(self) -> List[Entity]:
        return self.get_by_type("status")


class EntityExtractor:
    """
    实体提取引擎

    从文档内容中提取：科室名、时间表达式、数值型指标、问题描述段落、状态描述。
    """

    def __init__(self, use_dict_matching: bool = True):
        """
        初始化实体提取引擎

        Args:
            use_dict_matching: 是否使用词典匹配（增强正则匹配效果）
        """
        self.use_dict_matching = use_dict_matching
        self._department_pattern = None
        self._time_pattern = None
        self._numeric_pattern = None
        self._indicator_pattern = None

    @property
    def department_pattern(self) -> re.Pattern:
        """科室名正则模式（懒加载）"""
        if self._department_pattern is None:
            self._department_pattern = self._build_department_pattern()
        return self._department_pattern

    @property
    def time_pattern(self) -> re.Pattern:
        """时间表达式正则模式"""
        if self._time_pattern is None:
            patterns = list(TIME_PATTERNS.values())
            combined = "|".join(f"(?P<{name}>{pat})" for name, pat in TIME_PATTERNS.items())
            self._time_pattern = re.compile(combined, re.IGNORECASE)
        return self._time_pattern

    @property
    def numeric_pattern(self) -> re.Pattern:
        """数值型指标正则模式"""
        if self._numeric_pattern is None:
            patterns = []
            for name, pat in NUMERIC_PATTERNS.items():
                patterns.append(f"(?P<{name}>{pat})")
            self._numeric_pattern = re.compile("|".join(patterns))
        return self._numeric_pattern

    @property
    def indicator_pattern(self) -> re.Pattern:
        """指标名正则模式"""
        if self._indicator_pattern is None:
            indicators = get_all_indicator_names()
            escaped = [re.escape(ind) for ind in indicators]
            escaped.sort(key=len, reverse=True)
            self._indicator_pattern = re.compile(
                "|".join(escaped),
                re.IGNORECASE
            )
        return self._indicator_pattern

    def _build_department_pattern(self) -> re.Pattern:
        """构建科室名正则模式"""
        all_depts = get_all_department_names()
        escaped = [re.escape(name) for name in all_depts]
        escaped.sort(key=len, reverse=True)
        pattern = "|".join(escaped)
        return re.compile(pattern, re.IGNORECASE)

    def extract(self, doc_content: DocumentContent) -> ExtractionResult:
        """
        从文档内容中提取所有实体

        Args:
            doc_content: 统一格式的文档内容

        Returns:
            ExtractionResult: 包含所有实体的提取结果
        """
        logger.info(f"开始实体提取: {doc_content.source_path}")

        entities: List[Entity] = []
        source_doc = Path(doc_content.source_path).name

        # 提取文本块中的实体
        for block in doc_content.text_blocks:
            block_entities = self._extract_from_text_block(block, source_doc)
            entities.extend(block_entities)

        # 提取表格中的实体
        for table_idx, table in enumerate(doc_content.tables):
            table_entities = self._extract_from_table(table, source_doc, table_idx)
            entities.extend(table_entities)

        # 提取段落/sections中的实体
        for section in doc_content.sections:
            section_entities = self._extract_from_section(section, source_doc)
            entities.extend(section_entities)

        # 去重（基于类型和值）
        entities = self._deduplicate_entities(entities)

        result = ExtractionResult(
            entities=entities,
            metadata={
                "total_entities": len(entities),
                "entity_counts": self._count_by_type(entities),
                "source_doc": source_doc,
            }
        )

        logger.info(
            f"实体提取完成: 共 {len(entities)} 个实体, "
            f"科室={len(result.get_departments())}, "
            f"时间={len(result.get_times())}, "
            f"数值={len(result.get_numerics())}, "
            f"问题={len(result.get_problems())}"
        )

        return result

    def _extract_from_text_block(
        self,
        block: TextBlock,
        source_doc: str,
    ) -> List[Entity]:
        """从文本块中提取实体"""
        entities: List[Entity] = []
        text = block.text

        if not text or not text.strip():
            return entities

        location = self._build_location("text", block)

        # 提取科室名
        entities.extend(
            self._extract_departments(text, source_doc, location)
        )

        # 提取时间表达式
        entities.extend(
            self._extract_times(text, source_doc, location)
        )

        # 提取数值型指标
        entities.extend(
            self._extract_numerics(text, source_doc, location)
        )

        # 提取问题描述
        entities.extend(
            self._extract_problems(text, source_doc, location)
        )

        # 提取状态描述
        entities.extend(
            self._extract_statuses(text, source_doc, location)
        )

        return entities

    def _extract_from_table(
        self,
        table: Table,
        source_doc: str,
        table_idx: int,
    ) -> List[Entity]:
        """从表格中提取实体"""
        entities: List[Entity] = []

        for cell in table.cells:
            cell_text = cell.text
            if not cell_text or not cell_text.strip():
                continue

            location = self._build_location("table", cell, table_idx)

            # 提取数值
            entities.extend(
                self._extract_numerics(cell_text, source_doc, location)
            )

            # 提取科室名
            entities.extend(
                self._extract_departments(cell_text, source_doc, location)
            )

            # 提取时间
            entities.extend(
                self._extract_times(cell_text, source_doc, location)
            )

            # 提取状态
            entities.extend(
                self._extract_statuses(cell_text, source_doc, location)
            )

        return entities

    def _extract_from_section(
        self,
        section: Dict[str, Any],
        source_doc: str,
    ) -> List[Entity]:
        """从段落/section中提取实体"""
        entities: List[Entity] = []

        if "content" in section:
            text = section["content"]
            location = f"section:{section.get('title', 'unknown')}"

            entities.extend(
                self._extract_departments(text, source_doc, location)
            )
            entities.extend(
                self._extract_times(text, source_doc, location)
            )
            entities.extend(
                self._extract_numerics(text, source_doc, location)
            )
            entities.extend(
                self._extract_problems(text, source_doc, location)
            )

        return entities

    def _extract_departments(
        self,
        text: str,
        source_doc: str,
        location: str,
    ) -> List[Entity]:
        """提取科室名"""
        entities: List[Entity] = []
        seen: Set[str] = set()

        # 词典匹配
        if self.use_dict_matching:
            all_depts = get_all_department_names()
            for dept in all_depts:
                if dept in text and dept not in seen:
                    seen.add(dept)
                    entities.append(Entity(
                        type="department",
                        value=dept,
                        source_doc=source_doc,
                        source_location=location,
                        confidence=0.9,
                        metadata={"method": "dict"},
                    ))

        # 正则匹配（增强）
        for match in self.department_pattern.finditer(text):
            dept_name = match.group().strip()
            if dept_name and dept_name not in seen:
                seen.add(dept_name)
                entities.append(Entity(
                    type="department",
                    value=dept_name,
                    source_doc=source_doc,
                    source_location=location,
                    confidence=0.85,
                    metadata={"method": "regex", "matched": match.group()},
                ))

        return entities

    def _extract_times(
        self,
        text: str,
        source_doc: str,
        location: str,
    ) -> List[Entity]:
        """提取时间表达式"""
        entities: List[Entity] = []
        seen: Set[str] = set()

        # 正则模式匹配
        for match in self.time_pattern.finditer(text):
            time_value = match.group().strip()
            if time_value and time_value not in seen:
                seen.add(time_value)

                # 尝试解析日期
                parsed_date = self._parse_date(time_value)

                entities.append(Entity(
                    type="time",
                    value=time_value,
                    source_doc=source_doc,
                    source_location=location,
                    confidence=0.9 if parsed_date else 0.7,
                    metadata={
                        "parsed": str(parsed_date) if parsed_date else None,
                    },
                ))

        # 额外检测：日期util解析（更灵活）
        self._extract_times_with_dateutil(text, source_doc, location, seen, entities)

        return entities

    def _extract_times_with_dateutil(
        self,
        text: str,
        source_doc: str,
        location: str,
        seen: Set[str],
        entities: List[Entity],
    ) -> None:
        """使用 dateutil 提取时间表达式"""
        # 常见日期格式正则
        date_patterns = [
            r"\d{4}[-/年]\d{1,2}[-/月]\d{1,2}[日]?",
            r"\d{4}[-/年]\d{1,2}[月]",
            r"\d{1,2}[月]\d{1,2}[日]?",
            r"\d{4}年\d{1,2}月\d{1,2}日",
            r"(今天|明天|后天|昨天|前天)",
            r"(上周|本周|下周)",
            r"(上月|本季|下季)",
        ]

        combined = "|".join(date_patterns)
        for match in re.finditer(combined, text):
            date_str = match.group().strip()
            if date_str and date_str not in seen:
                seen.add(date_str)
                parsed_date = self._parse_date(date_str)
                entities.append(Entity(
                    type="time",
                    value=date_str,
                    source_doc=source_doc,
                    source_location=location,
                    confidence=0.85 if parsed_date else 0.6,
                    metadata={
                        "parsed": str(parsed_date) if parsed_date else None,
                        "method": "dateutil",
                    },
                ))

    def _parse_date(self, date_str: str):
        """尝试解析日期字符串"""
        try:
            return date_parser.parse(date_str, fuzzy=True)
        except (ValueError, TypeError):
            return None

    def _extract_numerics(
        self,
        text: str,
        source_doc: str,
        location: str,
    ) -> List[Entity]:
        """提取数值型指标"""
        entities: List[Entity] = []
        seen: Set[str] = set()

        # 先检测是否在指标名上下文中
        indicator_context = self._get_indicator_context(text)

        # 数值匹配
        for match in self.numeric_pattern.finditer(text):
            num_str = match.group().strip()
            if num_str and num_str not in seen:
                seen.add(num_str)

                # 尝试解析数值
                numeric_value = self._parse_numeric(num_str)

                # 获取周围上下文判断是否是指标
                context = self._get_surrounding_context(text, match.start(), match.end())
                is_indicator = self._is_indicator_value(context, indicator_context)

                entities.append(Entity(
                    type="numeric",
                    value=num_str,
                    source_doc=source_doc,
                    source_location=location,
                    confidence=0.9 if is_indicator else 0.6,
                    metadata={
                        "numeric_value": numeric_value,
                        "is_indicator": is_indicator,
                        "context": context[:50] if context else None,
                    },
                ))

        # 额外：指标名 + 数值组合检测
        if indicator_context:
            num_pattern = r"\d+(\.\d+)?"
            for match in re.finditer(num_pattern, text):
                num_str = match.group().strip()
                if num_str and num_str not in seen:
                    seen.add(num_str)
                    context = self._get_surrounding_context(
                        text, match.start(), match.end()
                    )
                    if self._is_indicator_value(context, indicator_context):
                        entities.append(Entity(
                            type="numeric",
                            value=num_str,
                            source_doc=source_doc,
                            source_location=location,
                            confidence=0.95,
                            metadata={
                                "numeric_value": self._parse_numeric(num_str),
                                "is_indicator": True,
                                "context": context[:50],
                                "method": "indicator_context",
                            },
                        ))

        return entities

    def _get_indicator_context(self, text: str) -> Optional[str]:
        """获取文本中是否包含指标名"""
        match = self.indicator_pattern.search(text)
        return match.group() if match else None

    def _get_surrounding_context(
        self,
        text: str,
        start: int,
        end: int,
        window: int = 20,
    ) -> str:
        """获取匹配值周围的上下文"""
        ctx_start = max(0, start - window)
        ctx_end = min(len(text), end + window)
        return text[ctx_start:ctx_end]

    def _is_indicator_value(
        self,
        context: str,
        indicator_name: Optional[str] = None,
    ) -> bool:
        """判断上下文中数值是否是指标值"""
        if not context:
            return False

        # 指标名在上下文中
        if indicator_name and indicator_name in context:
            return True

        # 检查是否在指标名附近
        if self.indicator_pattern.search(context):
            return True

        # 检查常见指标格式：如 "占比XX%"、"达到XX"等
        indicator_phrases = [
            "达到", "占比", "比例", "率为", "为", "等于",
            "高于", "低于", "超过", "不足", "约",
        ]
        for phrase in indicator_phrases:
            if phrase in context:
                return True

        return False

    def _parse_numeric(self, num_str: str) -> Optional[float]:
        """解析数值字符串"""
        try:
            # 移除百分号等
            cleaned = num_str.replace("%", "").replace("‰", "")
            return float(cleaned)
        except (ValueError, TypeError):
            return None

    def _extract_problems(
        self,
        text: str,
        source_doc: str,
        location: str,
    ) -> List[Entity]:
        """提取问题描述"""
        entities: List[Entity] = []

        # 检测问题相关关键词
        problem_indicators = set()
        for keywords in PROBLEM_KEYWORDS.values():
            problem_indicators.update(keywords)

        # 将文本分割成句子
        sentences = self._split_sentences(text)

        for sent in sentences:
            sent = sent.strip()
            if not sent:
                continue

            # 检查是否包含问题关键词
            for indicator in problem_indicators:
                if indicator in sent:
                    entities.append(Entity(
                        type="problem",
                        value=sent,
                        source_doc=source_doc,
                        source_location=location,
                        confidence=0.8,
                        metadata={
                            "trigger_keyword": indicator,
                            "length": len(sent),
                        },
                    ))
                    break  # 一个句子只提取一次

        return entities

    def _extract_statuses(
        self,
        text: str,
        source_doc: str,
        location: str,
    ) -> List[Entity]:
        """提取状态描述"""
        entities: List[Entity] = []
        seen: Set[str] = set()

        # 检测状态关键词
        status_categories = {
            "已完成": STATUS_KEYWORDS.get("完成类", []),
            "进行中": STATUS_KEYWORDS.get("进行类", []),
            "未完成": STATUS_KEYWORDS.get("未完成类", []),
            "计划中": STATUS_KEYWORDS.get("计划类", []),
        }

        for category, keywords in status_categories.items():
            for keyword in keywords:
                if keyword in text and keyword not in seen:
                    seen.add(keyword)
                    entities.append(Entity(
                        type="status",
                        value=keyword,
                        source_doc=source_doc,
                        source_location=location,
                        confidence=0.85,
                        metadata={"category": category},
                    ))

        return entities

    def _split_sentences(self, text: str) -> List[str]:
        """将文本分割成句子"""
        # 中文句子分割符
        sentence_endings = r"[。！？；\n]"
        sentences = re.split(sentence_endings, text)
        return [s for s in sentences if s.strip()]

    def _build_location(
        self,
        loc_type: str,
        obj: Any,
        table_idx: Optional[int] = None,
    ) -> str:
        """构建位置字符串"""
        if loc_type == "text":
            block: TextBlock = obj
            parts = []
            if block.page_num:
                parts.append(f"page_{block.page_num}")
            if block.line_num:
                parts.append(f"line_{block.line_num}")
            elif block.page_num:
                parts.append(f"block_{block.page_num}")
            return ":".join(parts) if parts else "unknown"

        elif loc_type == "table":
            cell: TableCell = obj
            parts = [f"table_{table_idx}" if table_idx is not None else "table"]
            parts.append(f"row_{cell.row}")
            parts.append(f"col_{cell.col}")
            return ":".join(parts)

        return "unknown"

    def _deduplicate_entities(self, entities: List[Entity]) -> List[Entity]:
        """实体去重"""
        seen: Set[tuple] = set()
        result: List[Entity] = []

        for entity in entities:
            key = (entity.type, entity.value, entity.source_doc)
            if key not in seen:
                seen.add(key)
                result.append(entity)

        return result

    def _count_by_type(self, entities: List[Entity]) -> Dict[str, int]:
        """按类型统计实体数量"""
        counts: Dict[str, int] = defaultdict(int)
        for entity in entities:
            counts[entity.type] += 1
        return dict(counts)


def extract_entities(
    doc_content: DocumentContent,
    use_dict_matching: bool = True,
) -> ExtractionResult:
    """
    便捷函数：从文档内容中提取所有实体

    Args:
        doc_content: 统一格式的文档内容
        use_dict_matching: 是否使用词典匹配

    Returns:
        ExtractionResult: 包含所有实体的提取结果
    """
    extractor = EntityExtractor(use_dict_matching=use_dict_matching)
    return extractor.extract(doc_content)
