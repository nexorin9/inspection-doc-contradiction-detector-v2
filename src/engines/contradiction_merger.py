"""
跨文档矛盾融合与去重引擎

合并规则引擎和 LLM 引擎检测到的重复矛盾，
基于实体和描述相似度进行去重，输出统一矛盾列表，
并标注来源（rule/llm/both）。
"""

import logging
import re
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Set, Tuple
from collections import defaultdict

from .rule_contradiction_engine import (
    Contradiction,
    ContradictionResult,
    ContradictionType,
)
from .llm_contradiction_engine import (
    LLMContradiction,
    LLMContradictionResult,
)

logger = logging.getLogger(__name__)


# 矛盾来源
class ContradictionSource:
    RULE = "rule"
    LLM = "llm"
    BOTH = "both"


@dataclass
class MergedContradiction:
    """融合后的矛盾结构"""
    # 基础信息
    type: str                          # 矛盾类型
    severity: int                       # 严重程度 1-5（规则矛盾评分）
    entity_ids: List[str]               # 涉及的实体 ID 列表
    involved_docs: List[str]            # 涉及的文档列表
    description: str                    # 矛盾描述

    # 来源标注
    source: str                         # rule / llm / both

    # 详细信息
    rule_contradiction: Optional[Contradiction] = None  # 规则矛盾（若有）
    llm_contradiction: Optional[LLMContradiction] = None  # LLM 矛盾（若有）

    # 评分信息
    rule_severity: Optional[int] = None       # 规则严重度
    llm_confidence: Optional[float] = None   # LLM 置信度

    # 整改建议（LLM 自动生成）
    suggestion: Optional[str] = None          # 整改建议

    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        result = {
            "type": self.type,
            "severity": self.severity,
            "entity_ids": self.entity_ids,
            "involved_docs": self.involved_docs,
            "description": self.description,
            "source": self.source,
            "rule_severity": self.rule_severity,
            "llm_confidence": self.llm_confidence,
            "suggestion": self.suggestion,
            "details": self.details,
        }
        if self.rule_contradiction:
            result["rule_contradiction"] = self.rule_contradiction.to_dict()
        if self.llm_contradiction:
            result["llm_contradiction"] = self.llm_contradiction.to_dict()
        return result


@dataclass
class MergeResult:
    """矛盾融合结果"""
    merged_contradictions: List[MergedContradiction] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "merged_contradictions": [c.to_dict() for c in self.merged_contradictions],
            "metadata": self.metadata,
        }

    def get_by_source(self, source: str) -> List[MergedContradiction]:
        return [c for c in self.merged_contradictions if c.source == source]

    def get_high_severity(self, threshold: int = 4) -> List[MergedContradiction]:
        return [c for c in self.merged_contradictions if c.severity >= threshold]


class ContradictionMerger:
    """
    矛盾融合与去重引擎

    功能：
    1. 合并规则引擎和 LLM 引擎的检测结果
    2. 基于实体重叠度和描述相似度进行去重
    3. 标注矛盾来源（rule/llm/both）
    4. 输出统一的矛盾列表
    """

    def __init__(
        self,
        entity_overlap_threshold: float = 0.5,
        description_similarity_threshold: float = 0.6,
        severity_weights: Optional[Dict[str, float]] = None,
    ):
        """
        初始化矛盾融合引擎

        Args:
            entity_overlap_threshold: 实体重叠阈值，超过此值认为两矛盾重复
            description_similarity_threshold: 描述相似度阈值
            severity_weights: 严重程度权重配置
        """
        self.entity_overlap_threshold = entity_overlap_threshold
        self.description_similarity_threshold = description_similarity_threshold
        self.severity_weights = severity_weights or {
            ContradictionType.NUMERIC: 2.0,
            ContradictionType.TIME: 1.5,
            ContradictionType.STATUS: 2.5,
            ContradictionType.SUMMARY: 1.0,
            "semantic": 1.8,
            "inference": 1.6,
            "context": 1.4,
            "implication": 1.7,
        }

    def merge(
        self,
        rule_result: ContradictionResult,
        llm_result: LLMContradictionResult,
    ) -> MergeResult:
        """
        融合规则矛盾和 LLM 矛盾

        Args:
            rule_result: 规则引擎检测结果
            llm_result: LLM 引擎检测结果

        Returns:
            MergeResult: 融合后的矛盾列表
        """
        # 1. 转换为统一格式
        rule_contradictions = self._normalize_rule_contradictions(rule_result)
        llm_contradictions = self._normalize_llm_contradictions(llm_result)

        # 2. 构建相似度矩阵
        all_pairs = self._build_similarity_pairs(
            rule_contradictions, llm_contradictions
        )

        # 3. 基于相似度进行聚类去重
        clusters = self._cluster_contradictions(all_pairs)

        # 4. 处理未配对的矛盾（当没有跨源对时，所有矛盾都未配对）
        all_items = rule_contradictions + llm_contradictions
        if not all_pairs and all_items:
            # 没有跨源对时，每个矛盾独自成簇
            for item, source in all_items:
                clusters.append([(item, source)])

        # 5. 从每个簇中选取代表示范
        merged = self._resolve_clusters(clusters)

        # 6. 构建元数据
        metadata = self._build_metadata(
            rule_result, llm_result, merged
        )

        result = MergeResult(
            merged_contradictions=merged,
            metadata=metadata,
        )

        logger.info(
            f"矛盾融合完成: 输入 rule={len(rule_contradictions)}, "
            f"llm={len(llm_contradictions)}, 输出={len(merged)}, "
            f"来源分布: rule={len(result.get_by_source(ContradictionSource.RULE))}, "
            f"llm={len(result.get_by_source(ContradictionSource.LLM))}, "
            f"both={len(result.get_by_source(ContradictionSource.BOTH))}"
        )

        return result

    def _normalize_rule_contradictions(
        self, rule_result: ContradictionResult
    ) -> List[Tuple[Contradiction, str]]:
        """将规则矛盾转换为统一格式，返回 (矛盾, source) 元组列表"""
        return [(c, ContradictionSource.RULE) for c in rule_result.contradictions]

    def _normalize_llm_contradictions(
        self, llm_result: LLMContradictionResult
    ) -> List[Tuple[LLMContradiction, str]]:
        """将 LLM 矛盾转换为统一格式"""
        return [(c, ContradictionSource.LLM) for c in llm_result.llm_contradictions]

    def _build_similarity_pairs(
        self,
        rule_contradictions: List[Tuple[Contradiction, str]],
        llm_contradictions: List[Tuple[LLMContradiction, str]],
    ) -> List[Tuple[Any, Any, float, str, str]]:
        """
        构建矛盾对的相似度列表

        Returns:
            [(矛盾A, 矛盾B, 相似度, sourceA, sourceB)] 按相似度降序
        """
        pairs = []

        # 规则矛盾之间的相似度（理论上可以比较，但实际主要是 LLM 间去重）
        # 这里主要做规则 vs LLM 的跨类型比较

        all_items: List[Tuple[Any, str]] = []
        all_items.extend(rule_contradictions)
        all_items.extend(llm_contradictions)

        for i in range(len(all_items)):
            for j in range(i + 1, len(all_items)):
                item_a, source_a = all_items[i]
                item_b, source_b = all_items[j]

                # 只比较不同来源的（rule vs llm）
                if source_a == source_b:
                    continue

                similarity = self._compute_similarity(item_a, item_b)
                if similarity > 0:
                    pairs.append((item_a, item_b, similarity, source_a, source_b))

        # 按相似度降序排列
        pairs.sort(key=lambda x: x[2], reverse=True)
        return pairs

    def _compute_similarity(
        self, a: Any, b: Any
    ) -> float:
        """
        计算两个矛盾的相似度

        Args:
            a: Contradiction 或 LLMContradiction
            b: Contradiction 或 LLMContradiction

        Returns:
            0-1 之间的相似度
        """
        # 1. 实体重叠度
        entity_ids_a = set(a.entity_ids) if hasattr(a, 'entity_ids') else set(a.entities)
        entity_ids_b = set(b.entity_ids) if hasattr(b, 'entity_ids') else set(b.entities)
        entity_overlap = self._compute_entity_overlap(entity_ids_a, entity_ids_b)

        # 2. 文档重叠度
        docs_a = set(a.involved_docs) if hasattr(a, 'involved_docs') else set()
        docs_b = set(b.involved_docs) if hasattr(b, 'involved_docs') else set()
        doc_overlap = self._compute_set_overlap(docs_a, docs_b)

        # 3. 类型一致性
        type_match = 1.0 if a.type == b.type else 0.5

        # 4. 描述相似度（基于关键词）
        desc_sim = self._compute_description_similarity(
            a.description, b.description
        )

        # 综合相似度
        # 权重：实体重叠最重要（0.4），其次文档（0.2），类型（0.2），描述（0.2）
        similarity = (
            entity_overlap * 0.4 +
            doc_overlap * 0.2 +
            type_match * 0.2 +
            desc_sim * 0.2
        )

        return similarity

    def _compute_entity_overlap(
        self, ids_a: Set[str], ids_b: Set[str]
    ) -> float:
        """计算实体 ID 集合的重叠度"""
        if not ids_a or not ids_b:
            return 0.0

        intersection = len(ids_a & ids_b)
        union = len(ids_a | ids_b)

        return intersection / union if union > 0 else 0.0

    def _compute_set_overlap(self, set_a: Set, set_b: Set) -> float:
        """计算集合重叠度"""
        if not set_a or not set_b:
            return 0.0

        intersection = len(set_a & set_b)
        union = len(set_a | set_b)

        return intersection / union if union > 0 else 0.0

    def _compute_description_similarity(
        self, desc_a: str, desc_b: str
    ) -> float:
        """
        计算描述文本的相似度

        使用关键词重叠 + 编辑距离组合
        """
        if not desc_a or not desc_b:
            return 0.0

        # 提取中文词（简单按标点和空格分词）
        words_a = set(self._tokenize_chinese(desc_a))
        words_b = set(self._tokenize_chinese(desc_b))

        # 关键词重叠
        if not words_a or not words_b:
            keyword_sim = 0.0
        else:
            keyword_intersection = len(words_a & words_b)
            keyword_union = len(words_a | words_b)
            keyword_sim = keyword_intersection / keyword_union if keyword_union > 0 else 0.0

        # 简短编辑距离（归一化）
        edit_dist = self._levenshtein_distance(desc_a, desc_b)
        max_len = max(len(desc_a), len(desc_b))
        edit_sim = 1.0 - (edit_dist / max_len) if max_len > 0 else 1.0

        # 组合
        return keyword_sim * 0.7 + edit_sim * 0.3

    def _tokenize_chinese(self, text: str) -> List[str]:
        """简单中文分词（基于字符和关键词）"""
        # 提取连续中文字符作为词
        chinese_chars = re.findall(r'[\u4e00-\u9fff]+', text)

        # 提取英文单词
        english_words = re.findall(r'[a-zA-Z0-9]+', text)

        tokens = []
        for chars in chinese_chars:
            # 进一步按常见分隔符分割
            parts = re.split(r'[,，、。.；;（）()：:\s]+', chars)
            tokens.extend([p for p in parts if len(p) >= 2])

        tokens.extend([w.lower() for w in english_words if len(w) >= 2])
        return tokens

    def _levenshtein_distance(self, s1: str, s2: str) -> int:
        """计算编辑距离（Levenshtein）"""
        if len(s1) < len(s2):
            return self._levenshtein_distance(s2, s1)

        if len(s2) == 0:
            return len(s1)

        previous_row = range(len(s2) + 1)
        for i, c1 in enumerate(s1):
            current_row = [i + 1]
            for j, c2 in enumerate(s2):
                insertions = previous_row[j + 1] + 1
                deletions = current_row[j] + 1
                substitutions = previous_row[j] + (c1 != c2)
                current_row.append(min(insertions, deletions, substitutions))
            previous_row = current_row

        return previous_row[-1]

    def _cluster_contradictions(
        self,
        pairs: List[Tuple[Any, Any, float, str, str]],
    ) -> List[List[Tuple[Any, str]]]:
        """
        基于相似度对矛盾进行聚类

        使用并查集思路：将相似矛盾归为同一簇
        """
        # 每个矛盾及其所属簇
        contradiction_to_cluster: Dict[int, int] = {}
        clusters: Dict[int, List[Tuple[Any, str]]] = defaultdict(list)
        next_cluster_id = 0

        for item_a, item_b, similarity, source_a, source_b in pairs:
            if similarity < self.entity_overlap_threshold:
                continue

            # 获取或创建簇 ID
            id_a = id(item_a)
            id_b = id(item_b)

            cluster_a = contradiction_to_cluster.get(id_a)
            cluster_b = contradiction_to_cluster.get(id_b)

            if cluster_a is None and cluster_b is None:
                # 两者都是新簇，创建新簇
                clusters[next_cluster_id] = [(item_a, source_a), (item_b, source_b)]
                contradiction_to_cluster[id_a] = next_cluster_id
                contradiction_to_cluster[id_b] = next_cluster_id
                next_cluster_id += 1

            elif cluster_a is not None and cluster_b is None:
                # a 在已有簇，b 加入
                clusters[cluster_a].append((item_b, source_b))
                contradiction_to_cluster[id_b] = cluster_a

            elif cluster_a is None and cluster_b is not None:
                # b 在已有簇，a 加入
                clusters[cluster_b].append((item_a, source_a))
                contradiction_to_cluster[id_a] = cluster_b

            elif cluster_a != cluster_b:
                # 两者在不同簇，合并
                smaller = min(cluster_a, cluster_b)
                larger = max(cluster_a, cluster_b)
                # 合并到较小 ID 的簇
                clusters[smaller].extend(clusters[larger])
                for item, source in clusters[larger]:
                    contradiction_to_cluster[id(item)] = smaller
                del clusters[larger]

        return list(clusters.values())

    def _resolve_clusters(
        self,
        clusters: List[List[Tuple[Any, str]]],
    ) -> List[MergedContradiction]:
        """
        从每个簇中选取代表示范，生成 MergedContradiction
        """
        merged = []

        for cluster in clusters:
            if len(cluster) == 1:
                # 单独一个矛盾
                item, source = cluster[0]
                merged_item = self._convert_to_merged(item, source)
                merged.append(merged_item)
            else:
                # 簇中有多个矛盾，需要融合
                merged_item = self._merge_cluster(cluster)
                merged.append(merged_item)

        # 按严重程度降序排列
        merged.sort(key=lambda x: x.severity, reverse=True)

        return merged

    def _merge_cluster(
        self, cluster: List[Tuple[Any, str]]
    ) -> MergedContradiction:
        """
        融合簇中的多个矛盾
        """
        rule_items = [(item, source) for item, source in cluster
                      if source == ContradictionSource.RULE]
        llm_items = [(item, source) for item, source in cluster
                     if source == ContradictionSource.LLM]

        # 选择主要矛盾
        primary_item = None
        primary_source = None

        if rule_items and llm_items:
            # 两者都有，选择严重程度/置信度更高的
            primary_rule = rule_items[0][0]
            primary_llm = llm_items[0][0]

            # 比较：规则用严重度，LLM 用置信度
            # 规则严重度 1-5，LLM 置信度 0-1，归一化后比较
            rule_score = primary_rule.severity / 5.0
            llm_score = primary_llm.confidence

            if rule_score >= llm_score:
                primary_item, primary_source = rule_items[0]
            else:
                primary_item, primary_source = llm_items[0]
        elif rule_items:
            primary_item, primary_source = rule_items[0]
        elif llm_items:
            primary_item, primary_source = llm_items[0]
        else:
            # 理论上不会发生
            primary_item, primary_source = cluster[0]

        merged = self._convert_to_merged(primary_item, primary_source)

        # 更新来源
        if rule_items and llm_items:
            merged.source = ContradictionSource.BOTH
        elif rule_items:
            merged.source = ContradictionSource.RULE
        else:
            merged.source = ContradictionSource.LLM

        # 融合额外信息
        all_entity_ids = set()
        all_docs = set()
        all_descriptions = []
        max_severity = 0
        max_confidence = 0.0

        for item, source in cluster:
            if hasattr(item, 'entity_ids'):
                all_entity_ids.update(item.entity_ids)
            elif hasattr(item, 'entities'):
                all_entity_ids.update(item.entities)

            if hasattr(item, 'involved_docs'):
                all_docs.update(item.involved_docs)

            all_descriptions.append(item.description)

            if hasattr(item, 'severity'):
                max_severity = max(max_severity, item.severity)
            if hasattr(item, 'confidence'):
                max_confidence = max(max_confidence, item.confidence)

        merged.entity_ids = list(all_entity_ids)
        merged.involved_docs = list(all_docs)
        merged.severity = max_severity if max_severity > 0 else merged.severity
        merged.rule_severity = max_severity
        merged.llm_confidence = max_confidence

        # 构建融合描述
        merged.description = self._build_merged_description(
            primary_item.description,
            all_descriptions,
            merged.source
        )

        # 保存详细信息
        merged.details = {
            "cluster_size": len(cluster),
            "all_descriptions": all_descriptions,
            "all_sources": [source for _, source in cluster],
        }

        if rule_items:
            merged.rule_contradiction = rule_items[0][0]
        if llm_items:
            merged.llm_contradiction = llm_items[0][0]

        return merged

    def _convert_to_merged(
        self, item: Any, source: str
    ) -> MergedContradiction:
        """将单个矛盾转换为 MergedContradiction"""
        if isinstance(item, Contradiction):
            return self._convert_rule_to_merged(item, source)
        elif isinstance(item, LLMContradiction):
            return self._convert_llm_to_merged(item, source)
        else:
            raise TypeError(f"Unknown contradiction type: {type(item)}")

    def _convert_rule_to_merged(
        self, rule: Contradiction, source: str
    ) -> MergedContradiction:
        """将规则矛盾转换为融合矛盾"""
        return MergedContradiction(
            type=rule.type,
            severity=rule.severity,
            entity_ids=rule.entity_ids,
            involved_docs=rule.involved_docs,
            description=rule.description,
            source=source,
            rule_contradiction=rule,
            llm_contradiction=None,
            rule_severity=rule.severity,
            llm_confidence=None,
            details=rule.details,
        )

    def _convert_llm_to_merged(
        self, llm: LLMContradiction, source: str
    ) -> MergedContradiction:
        """将 LLM 矛盾转换为融合矛盾"""
        # LLM 矛盾没有 involved_docs，需要从 entities 推断
        # 这里暂时留空，在后续处理中填充
        involved_docs = llm.details.get("involved_docs", [])

        return MergedContradiction(
            type=llm.type,
            severity=int(llm.confidence * 5),  # 置信度转换为严重度
            entity_ids=llm.entities,
            involved_docs=involved_docs,
            description=llm.description,
            source=source,
            rule_contradiction=None,
            llm_contradiction=llm,
            rule_severity=None,
            llm_confidence=llm.confidence,
            details=llm.details,
        )

    def _build_merged_description(
        self,
        primary_desc: str,
        all_descriptions: List[str],
        source: str,
    ) -> str:
        """构建融合后的描述"""
        if len(all_descriptions) <= 1:
            return primary_desc

        if source == ContradictionSource.BOTH:
            return (
                f"【规则+LLM双重确认】{primary_desc}"
            )
        elif source == ContradictionSource.RULE:
            return f"【规则检测】{primary_desc}"
        else:
            return f"【LLM检测】{primary_desc}"

    def _build_metadata(
        self,
        rule_result: ContradictionResult,
        llm_result: LLMContradictionResult,
        merged: List[MergedContradiction],
    ) -> Dict[str, Any]:
        """构建元数据"""
        source_counts = defaultdict(int)
        for m in merged:
            source_counts[m.source] += 1

        type_counts = defaultdict(int)
        for m in merged:
            type_counts[m.type] += 1

        return {
            "input_rule_count": len(rule_result.contradictions),
            "input_llm_count": len(llm_result.llm_contradictions),
            "output_count": len(merged),
            "deduplication_ratio": (
                (len(rule_result.contradictions) + len(llm_result.llm_contradictions) - len(merged))
                / max(1, len(rule_result.contradictions) + len(llm_result.llm_contradictions))
            ) if (rule_result.contradictions or llm_result.llm_contradictions) else 0,
            "source_distribution": dict(source_counts),
            "type_distribution": dict(type_counts),
            "rule_metadata": rule_result.metadata,
            "llm_metadata": llm_result.metadata,
        }


def merge_contradictions(
    rule_result: ContradictionResult,
    llm_result: LLMContradictionResult,
    entity_overlap_threshold: float = 0.5,
    description_similarity_threshold: float = 0.6,
) -> MergeResult:
    """
    便捷函数：融合矛盾

    Args:
        rule_result: 规则引擎检测结果
        llm_result: LLM 引擎检测结果
        entity_overlap_threshold: 实体重叠阈值
        description_similarity_threshold: 描述相似度阈值

    Returns:
        MergeResult: 融合后的矛盾列表
    """
    merger = ContradictionMerger(
        entity_overlap_threshold=entity_overlap_threshold,
        description_similarity_threshold=description_similarity_threshold,
    )
    return merger.merge(rule_result, llm_result)
