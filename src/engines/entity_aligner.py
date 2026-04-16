"""
跨文档实体对齐引擎

对跨文档实体进行消歧与链接：对齐同一科室在不同文档中的不同表述（别名/简写），
对齐同一指标在不同文档中的不同描述，建立 entity_id 全局唯一标识。
"""

import logging
import re
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Set, Tuple
from collections import defaultdict
from difflib import SequenceMatcher

from .entity_extractor import Entity, ExtractionResult
from .keyword_dicts import (
    DEPARTMENT_FULL_NAMES,
    DEPARTMENT_SHORT_NAMES,
    DEPARTMENT_ALIASES,
)

logger = logging.getLogger(__name__)


# 科室别名到标准名的映射
DEPARTMENT_CANONICAL_MAP: Dict[str, str] = {}
for canonical, aliases in DEPARTMENT_ALIASES.items():
    for alias in aliases:
        DEPARTMENT_CANONICAL_MAP[alias] = canonical
    DEPARTMENT_CANONICAL_MAP[canonical] = canonical

for canonical, names in DEPARTMENT_FULL_NAMES.items():
    DEPARTMENT_CANONICAL_MAP[canonical] = canonical
    for name in names:
        DEPARTMENT_CANONICAL_MAP[name] = canonical

for short_name, expansions in DEPARTMENT_SHORT_NAMES.items():
    DEPARTMENT_CANONICAL_MAP[short_name] = short_name
    for exp in expansions:
        DEPARTMENT_CANONICAL_MAP[exp] = short_name


@dataclass
class EntityMention:
    """实体提及"""
    value: str  # 原始文本值
    doc: str  # 来源文档
    location: str  # 来源位置
    entity: Entity  # 原始实体对象

    def to_dict(self) -> Dict[str, Any]:
        return {
            "value": self.value,
            "doc": self.doc,
            "location": self.location,
        }


@dataclass
class AlignedEntity:
    """对齐后的实体"""
    entity_id: str  # 全局唯一标识
    canonical_name: str  # 标准名称（如「内科」）
    entity_type: str  # 实体类型
    mentions: List[EntityMention]  # 所有提及
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "entity_id": self.entity_id,
            "canonical_name": self.canonical_name,
            "entity_type": self.entity_type,
            "mentions": [m.to_dict() for m in self.mentions],
            "metadata": self.metadata,
        }

    def add_mention(self, mention: EntityMention) -> None:
        """添加一个提及"""
        self.mentions.append(mention)

    def get_docs(self) -> Set[str]:
        """获取涉及的所有文档"""
        return {m.doc for m in self.mentions}

    def get_locations(self, doc: Optional[str] = None) -> List[str]:
        """获取涉及的位置"""
        if doc:
            return [m.location for m in self.mentions if m.doc == doc]
        return [m.location for m in self.mentions]


@dataclass
class AlignmentResult:
    """对齐结果"""
    aligned_entities: List[AlignedEntity] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "aligned_entities": [e.to_dict() for e in self.aligned_entities],
            "metadata": self.metadata,
        }

    def get_by_type(self, entity_type: str) -> List[AlignedEntity]:
        """按类型获取对齐实体"""
        return [e for e in self.aligned_entities if e.entity_type == entity_type]

    def get_by_doc(self, doc: str) -> List[AlignedEntity]:
        """获取涉及某文档的对齐实体"""
        return [e for e in self.aligned_entities if doc in e.get_docs()]

    def get_entity_by_id(self, entity_id: str) -> Optional[AlignedEntity]:
        """根据ID获取对齐实体"""
        for entity in self.aligned_entities:
            if entity.entity_id == entity_id:
                return entity
        return None


class EntityAligner:
    """
    跨文档实体对齐引擎

    功能：
    1. 字符串相似度匹配（模糊匹配）
    2. 科室别名映射
    3. 实体ID链接图谱
    """

    def __init__(
        self,
        similarity_threshold: float = 0.85,
        use_alias_mapping: bool = True,
    ):
        """
        初始化实体对齐引擎

        Args:
            similarity_threshold: 相似度阈值（低于此值不匹配）
            use_alias_mapping: 是否使用别名映射
        """
        self.similarity_threshold = similarity_threshold
        self.use_alias_mapping = use_alias_mapping
        self._entity_counter = 0
        self._alignment_graph: Dict[str, Set[str]] = defaultdict(set)  # entity_id -> related entity_ids

    def align(
        self,
        extraction_results: List[ExtractionResult],
        doc_names: Optional[List[str]] = None,
    ) -> AlignmentResult:
        """
        对多个文档的实体进行跨文档对齐

        Args:
            extraction_results: 各文档的实体提取结果列表
            doc_names: 各文档的名称列表（与extraction_results顺序对应）

        Returns:
            AlignmentResult: 包含所有对齐实体的结果
        """
        if doc_names is None:
            doc_names = [f"doc_{i}" for i in range(len(extraction_results))]

        logger.info(f"开始跨文档实体对齐: {len(extraction_results)} 个文档")

        # 第一步：按类型分组实体
        entities_by_type: Dict[str, List[Tuple[str, Entity]]] = defaultdict(list)
        for doc_idx, result in enumerate(extraction_results):
            doc_name = doc_names[doc_idx]
            for entity in result.entities:
                entities_by_type[entity.type].append((doc_name, entity))

        # 第二步：对每个类型进行对齐
        aligned_entities: List[AlignedEntity] = []
        type_stats: Dict[str, int] = defaultdict(int)

        for entity_type, entities in entities_by_type.items():
            type_aligned = self._align_entities_by_type(entity_type, entities)
            aligned_entities.extend(type_aligned)
            type_stats[entity_type] = len(type_aligned)

        # 第三步：构建实体链接图谱
        self._build_alignment_graph(aligned_entities)

        result = AlignmentResult(
            aligned_entities=aligned_entities,
            metadata={
                "total_aligned": len(aligned_entities),
                "by_type": dict(type_stats),
                "similarity_threshold": self.similarity_threshold,
                "docs_processed": len(extraction_results),
            }
        )

        logger.info(
            f"实体对齐完成: 共 {len(aligned_entities)} 个对齐实体, "
            f"科室={type_stats.get('department', 0)}, "
            f"时间={type_stats.get('time', 0)}, "
            f"数值={type_stats.get('numeric', 0)}, "
            f"问题={type_stats.get('problem', 0)}"
        )

        return result

    def _align_entities_by_type(
        self,
        entity_type: str,
        entities: List[Tuple[str, Entity]],
    ) -> List[AlignedEntity]:
        """按类型对齐实体"""
        if entity_type == "department":
            return self._align_departments(entities)
        elif entity_type == "numeric":
            return self._align_numerics(entities)
        elif entity_type == "time":
            return self._align_times(entities)
        elif entity_type == "problem":
            return self._align_problems(entities)
        elif entity_type == "status":
            return self._align_statuses(entities)
        else:
            # 默认：按精确匹配分组
            return self._align_by_exact_match(entities)

    def _align_departments(
        self,
        entities: List[Tuple[str, Entity]],
    ) -> List[AlignedEntity]:
        """对齐科室实体（使用别名映射 + 相似度匹配）"""
        aligned: List[AlignedEntity] = []
        used: Set[int] = set()

        for i, (doc_a, entity_a) in enumerate(entities):
            if i in used:
                continue

            # 创建新的对齐实体
            self._entity_counter += 1
            aligned_entity = AlignedEntity(
                entity_id=f"DPT_{self._entity_counter:04d}",
                canonical_name=self._get_canonical_dept(entity_a.value),
                entity_type="department",
                mentions=[
                    EntityMention(
                        value=entity_a.value,
                        doc=doc_a,
                        location=entity_a.source_location,
                        entity=entity_a,
                    )
                ],
                metadata={"method": "alias_mapping"},
            )
            used.add(i)

            # 查找匹配的实体
            for j, (doc_b, entity_b) in enumerate(entities):
                if j <= i or j in used:
                    continue

                if self._departments_match(entity_a.value, entity_b.value):
                    aligned_entity.add_mention(
                        EntityMention(
                            value=entity_b.value,
                            doc=doc_b,
                            location=entity_b.source_location,
                            entity=entity_b,
                        )
                    )
                    used.add(j)

            aligned.append(aligned_entity)

        return aligned

    def _get_canonical_dept(self, dept_name: str) -> str:
        """获取科室的标准名称"""
        if self.use_alias_mapping:
            return DEPARTMENT_CANONICAL_MAP.get(dept_name, dept_name)
        return dept_name

    def _departments_match(self, dept_a: str, dept_b: str) -> bool:
        """判断两个科室名是否匹配"""
        # 别名映射
        if self.use_alias_mapping:
            canon_a = DEPARTMENT_CANONICAL_MAP.get(dept_a, dept_a)
            canon_b = DEPARTMENT_CANONICAL_MAP.get(dept_b, dept_b)
            if canon_a == canon_b:
                return True
            # 简称和全称匹配
            if self._is_same_dept_group(canon_a, canon_b):
                return True

        # 模糊匹配
        similarity = self._compute_similarity(dept_a, dept_b)
        return similarity >= self.similarity_threshold

    def _is_same_dept_group(self, dept_a: str, dept_b: str) -> bool:
        """判断两个科室是否属于同一科室组"""
        for canonical, names in DEPARTMENT_FULL_NAMES.items():
            if dept_a in names and dept_b in names:
                return True
        for short_name, expansions in DEPARTMENT_SHORT_NAMES.items():
            if dept_a == short_name or dept_a in expansions:
                if dept_b == short_name or dept_b in expansions:
                    return True
        return False

    def _align_numerics(
        self,
        entities: List[Tuple[str, Entity]],
    ) -> List[AlignedEntity]:
        """对齐数值型实体（基于指标名+数值组合）"""
        aligned: List[AlignedEntity] = []
        used: Set[int] = set()

        for i, (doc_a, entity_a) in enumerate(entities):
            if i in used:
                continue

            self._entity_counter += 1
            aligned_entity = AlignedEntity(
                entity_id=f"NUM_{self._entity_counter:04d}",
                canonical_name=entity_a.value,
                entity_type="numeric",
                mentions=[
                    EntityMention(
                        value=entity_a.value,
                        doc=doc_a,
                        location=entity_a.source_location,
                        entity=entity_a,
                    )
                ],
                metadata={
                    "method": "numeric_exact",
                    "numeric_value": entity_a.metadata.get("numeric_value"),
                },
            )
            used.add(i)

            # 查找匹配的数值实体（需要数值相同）
            for j, (doc_b, entity_b) in enumerate(entities):
                if j <= i or j in used:
                    continue

                # 数值相同即匹配
                if entity_a.metadata.get("numeric_value") == entity_b.metadata.get("numeric_value"):
                    if entity_a.metadata.get("numeric_value") is not None:
                        aligned_entity.add_mention(
                            EntityMention(
                                value=entity_b.value,
                                doc=doc_b,
                                location=entity_b.source_location,
                                entity=entity_b,
                            )
                        )
                        used.add(j)

            aligned.append(aligned_entity)

        return aligned

    def _align_times(
        self,
        entities: List[Tuple[str, Entity]],
    ) -> List[AlignedEntity]:
        """对齐时间实体（基于解析后的日期）"""
        aligned: List[AlignedEntity] = []
        used: Set[int] = set()

        for i, (doc_a, entity_a) in enumerate(entities):
            if i in used:
                continue

            self._entity_counter += 1
            aligned_entity = AlignedEntity(
                entity_id=f"TIME_{self._entity_counter:04d}",
                canonical_name=entity_a.value,
                entity_type="time",
                mentions=[
                    EntityMention(
                        value=entity_a.value,
                        doc=doc_a,
                        location=entity_a.source_location,
                        entity=entity_a,
                    )
                ],
                metadata={
                    "method": "time_exact",
                    "parsed_date": entity_a.metadata.get("parsed"),
                },
            )
            used.add(i)

            # 查找时间相同或相近的实体
            parsed_a = entity_a.metadata.get("parsed")
            for j, (doc_b, entity_b) in enumerate(entities):
                if j <= i or j in used:
                    continue

                # 时间解析后相同
                parsed_b = entity_b.metadata.get("parsed")
                if parsed_a and parsed_b and parsed_a == parsed_b:
                    aligned_entity.add_mention(
                        EntityMention(
                            value=entity_b.value,
                            doc=doc_b,
                            location=entity_b.source_location,
                            entity=entity_b,
                        )
                    )
                    used.add(j)
                # 原始字符串相似
                elif self._compute_similarity(entity_a.value, entity_b.value) >= 0.9:
                    aligned_entity.add_mention(
                        EntityMention(
                            value=entity_b.value,
                            doc=doc_b,
                            location=entity_b.source_location,
                            entity=entity_b,
                        )
                    )
                    used.add(j)

            aligned.append(aligned_entity)

        return aligned

    def _align_problems(
        self,
        entities: List[Tuple[str, Entity]],
    ) -> List[AlignedEntity]:
        """对齐问题描述实体（基于相似度）"""
        aligned: List[AlignedEntity] = []
        used: Set[int] = set()

        for i, (doc_a, entity_a) in enumerate(entities):
            if i in used:
                continue

            self._entity_counter += 1
            aligned_entity = AlignedEntity(
                entity_id=f"PRB_{self._entity_counter:04d}",
                canonical_name=entity_a.value[:50],  # 使用前50字符作为标准名
                entity_type="problem",
                mentions=[
                    EntityMention(
                        value=entity_a.value,
                        doc=doc_a,
                        location=entity_a.source_location,
                        entity=entity_a,
                    )
                ],
                metadata={"method": "fuzzy_similarity"},
            )
            used.add(i)

            # 查找相似的问题描述
            for j, (doc_b, entity_b) in enumerate(entities):
                if j <= i or j in used:
                    continue

                similarity = self._compute_similarity(entity_a.value, entity_b.value)
                if similarity >= self.similarity_threshold:
                    aligned_entity.add_mention(
                        EntityMention(
                            value=entity_b.value,
                            doc=doc_b,
                            location=entity_b.source_location,
                            entity=entity_b,
                        )
                    )
                    used.add(j)

            aligned.append(aligned_entity)

        return aligned

    def _align_statuses(
        self,
        entities: List[Tuple[str, Entity]],
    ) -> List[AlignedEntity]:
        """对齐状态实体（基于状态类别）"""
        aligned: List[AlignedEntity] = []
        used: Set[int] = set()

        # 按状态类别分组
        status_groups: Dict[str, List[Tuple[str, Entity]]] = defaultdict(list)
        for doc, entity in entities:
            category = entity.metadata.get("category", "未知")
            status_groups[category].append((doc, entity))

        for category, group_entities in status_groups.items():
            self._entity_counter += 1
            mentions = [
                EntityMention(
                    value=entity.value,
                    doc=doc,
                    location=entity.source_location,
                    entity=entity,
                )
                for doc, entity in group_entities
            ]
            aligned.append(AlignedEntity(
                entity_id=f"STS_{self._entity_counter:04d}",
                canonical_name=category,
                entity_type="status",
                mentions=mentions,
                metadata={"method": "category_grouping", "category": category},
            ))

        return aligned

    def _align_by_exact_match(
        self,
        entities: List[Tuple[str, Entity]],
    ) -> List[AlignedEntity]:
        """按精确匹配分组"""
        aligned: List[AlignedEntity] = []
        used: Set[int] = set()
        value_to_aligned: Dict[str, AlignedEntity] = {}

        for i, (doc, entity) in enumerate(entities):
            if i in used:
                continue

            key = (entity.type, entity.value)
            if key in value_to_aligned:
                value_to_aligned[key].add_mention(
                    EntityMention(
                        value=entity.value,
                        doc=doc,
                        location=entity.source_location,
                        entity=entity,
                    )
                )
                used.add(i)
            else:
                self._entity_counter += 1
                aligned_entity = AlignedEntity(
                    entity_id=f"ENT_{self._entity_counter:04d}",
                    canonical_name=entity.value,
                    entity_type=entity.type,
                    mentions=[
                        EntityMention(
                            value=entity.value,
                            doc=doc,
                            location=entity.source_location,
                            entity=entity,
                        )
                    ],
                    metadata={"method": "exact_match"},
                )
                value_to_aligned[key] = aligned_entity
                aligned.append(aligned_entity)
                used.add(i)

        return aligned

    def _compute_similarity(self, str_a: str, str_b: str) -> float:
        """计算两个字符串的相似度"""
        return SequenceMatcher(None, str_a, str_b).ratio()

    def _build_alignment_graph(self, aligned_entities: List[AlignedEntity]) -> None:
        """构建实体对齐图谱"""
        self._alignment_graph.clear()

        for entity in aligned_entities:
            # 同一对齐实体内的所有提及互相关联
            docs = entity.get_docs()
            doc_list = list(docs)
            for i, doc_a in enumerate(doc_list):
                for doc_b in doc_list[i + 1:]:
                    self._alignment_graph[doc_a].add(doc_b)
                    self._alignment_graph[doc_b].add(doc_a)

    def get_related_docs(self, doc: str) -> Set[str]:
        """获取与指定文档通过实体关联的文档"""
        return self._alignment_graph.get(doc, set())

    def get_entity_graph(self) -> Dict[str, Set[str]]:
        """获取实体关联图谱"""
        return dict(self._alignment_graph)


def align_entities(
    extraction_results: List[ExtractionResult],
    doc_names: Optional[List[str]] = None,
    similarity_threshold: float = 0.85,
) -> AlignmentResult:
    """
    便捷函数：跨文档实体对齐

    Args:
        extraction_results: 各文档的实体提取结果列表
        doc_names: 各文档的名称列表
        similarity_threshold: 相似度阈值

    Returns:
        AlignmentResult: 包含所有对齐实体的结果
    """
    aligner = EntityAligner(similarity_threshold=similarity_threshold)
    return aligner.align(extraction_results, doc_names)