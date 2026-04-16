"""
整改优先级排序引擎

根据矛盾严重程度打分 × 涉及文档数 × 矛盾类型权重，
计算综合优先级分数，输出按优先级排序的矛盾清单。
"""

import logging
import yaml
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from pathlib import Path

from .contradiction_merger import MergeResult, MergedContradiction

logger = logging.getLogger(__name__)


# 默认矛盾类型权重配置
DEFAULT_TYPE_WEIGHTS = {
    # 规则型矛盾类型
    "numeric": 2.0,       # 数值矛盾：影响结算和考核
    "time": 1.5,          # 时间矛盾：影响时效性判断
    "status": 2.5,        # 状态矛盾：最严重，整改状态与事实不符
    "summary": 1.2,       # 汇总矛盾：影响数据准确性
    # LLM 语义矛盾类型
    "semantic": 1.8,      # 语义矛盾：描述不一致
    "inference": 1.6,     # 推理矛盾：逻辑推断冲突
    "context": 1.4,        # 上下文矛盾：场景/条件不匹配
    "implication": 1.7,   # 隐含矛盾：从信息中隐含的冲突
    "factual": 2.2,       # 事实矛盾：与已知事实不符
    "temporal": 1.5,      # 时序矛盾：时间顺序冲突
}

# 默认严重程度基础分
DEFAULT_SEVERITY_BASE = {
    1: 10,   # 轻微：建议核实
    2: 25,   # 小问题：需确认
    3: 40,   # 中等问题：需整改
    4: 60,   # 较大问题：重点整改
    5: 80,   # 严重问题：立即整改
}

# 文档数量权重（涉及文档越多，优先级越高）
DOC_COUNT_WEIGHTS = {
    1: 1.0,
    2: 1.3,
    3: 1.6,
    4: 2.0,
    5: 2.5,
}

# 来源可信度权重
SOURCE_WEIGHTS = {
    "rule": 1.0,    # 规则确定
    "llm": 0.8,     # LLM 推断
    "both": 1.2,    # 双重确认
}


@dataclass
class PrioritizedContradiction:
    """带优先级的矛盾"""
    rank: int                           # 优先级排名（1为最高）
    contradiction: MergedContradiction  # 原始矛盾
    priority_score: float               # 综合优先级分数
    score_breakdown: Dict[str, Any]     # 分数明细

    def to_dict(self) -> Dict[str, Any]:
        return {
            "rank": self.rank,
            "priority_score": round(self.priority_score, 2),
            "score_breakdown": self.score_breakdown,
            "contradiction": self.contradiction.to_dict(),
        }


@dataclass
class PriorityResult:
    """优先级排序结果"""
    prioritized_contradictions: List[PrioritizedContradiction] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "prioritized_contradictions": [pc.to_dict() for pc in self.prioritized_contradictions],
            "metadata": self.metadata,
        }

    def get_top_n(self, n: int) -> List[PrioritizedContradiction]:
        """获取前 N 条最高优先级矛盾"""
        return self.prioritized_contradictions[:n]

    def get_by_score_range(
        self, min_score: float, max_score: float
    ) -> List[PrioritizedContradiction]:
        """获取指定分数范围的矛盾"""
        return [
            pc for pc in self.prioritized_contradictions
            if min_score <= pc.priority_score < max_score
        ]


class PriorityScorer:
    """
    整改优先级排序引擎

    综合考虑以下因素计算优先级分数：
    1. 矛盾严重程度（1-5分）
    2. 涉及文档数量（越多越重要）
    3. 矛盾类型权重（不同类型优先级不同）
    4. 来源可信度（rule/llm/both）
    """

    def __init__(
        self,
        type_weights: Optional[Dict[str, float]] = None,
        severity_base: Optional[Dict[int, int]] = None,
        doc_count_weights: Optional[Dict[int, float]] = None,
        source_weights: Optional[Dict[str, float]] = None,
    ):
        """
        初始化优先级排序引擎

        Args:
            type_weights: 矛盾类型权重配置
            severity_base: 严重程度基础分配置
            doc_count_weights: 文档数量权重配置
            source_weights: 来源可信度权重配置
        """
        self.type_weights = type_weights or DEFAULT_TYPE_WEIGHTS
        self.severity_base = severity_base or DEFAULT_SEVERITY_BASE
        self.doc_count_weights = doc_count_weights or DOC_COUNT_WEIGHTS
        self.source_weights = source_weights or SOURCE_WEIGHTS

    @classmethod
    def from_config_file(cls, config_path: str) -> "PriorityScorer":
        """
        从 YAML 配置文件加载配置

        Args:
            config_path: 配置文件路径

        Returns:
            PriorityScorer 实例
        """
        config_path = Path(config_path)
        if not config_path.exists():
            logger.warning(f"配置文件不存在: {config_path}，使用默认配置")
            return cls()

        with open(config_path, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f)

        priority_config = config.get("priority", {})

        type_weights = priority_config.get("type_weights", DEFAULT_TYPE_WEIGHTS)
        severity_base = priority_config.get("severity_base", DEFAULT_SEVERITY_BASE)
        doc_count_weights = priority_config.get("doc_count_weights", DOC_COUNT_WEIGHTS)
        source_weights = priority_config.get("source_weights", SOURCE_WEIGHTS)

        # 处理 YAML 中可能的手写格式（如 {"key": value} 而非 {key: value}）
        if isinstance(type_weights, str):
            type_weights = cls._parse_simple_dict(type_weights)
        if isinstance(severity_base, str):
            severity_base = cls._parse_simple_dict(severity_base)
        if isinstance(doc_count_weights, str):
            doc_count_weights = cls._parse_simple_dict(doc_count_weights)
        if isinstance(source_weights, str):
            source_weights = cls._parse_simple_dict(source_weights)

        return cls(
            type_weights=type_weights,
            severity_base=severity_base,
            doc_count_weights=doc_count_weights,
            source_weights=source_weights,
        )

    @staticmethod
    def _parse_simple_dict(s: str) -> Dict:
        """解析简单字典字符串"""
        # 处理 "key: value, key2: value2" 格式
        result = {}
        pairs = s.replace(" ", "").split(",")
        for pair in pairs:
            if ":" in pair:
                key, value = pair.split(":", 1)
                try:
                    result[key.strip()] = float(value.strip())
                except ValueError:
                    result[key.strip()] = value.strip()
        return result

    def score(self, merge_result: MergeResult) -> PriorityResult:
        """
        对矛盾进行优先级排序

        Args:
            merge_result: 矛盾融合结果

        Returns:
            PriorityResult: 带优先级的矛盾列表
        """
        if not merge_result.merged_contradictions:
            return PriorityResult(
                prioritized_contradictions=[],
                metadata={
                    "total_input": 0,
                    "total_output": 0,
                    "scoring_method": "priority_scorer_v1",
                    "score_stats": {"max": 0, "min": 0, "avg": 0},
                    "type_distribution": {},
                    "source_distribution": {},
                },
            )

        scored = []
        for contradiction in merge_result.merged_contradictions:
            score, breakdown = self._calculate_priority_score(contradiction)
            scored.append({
                "contradiction": contradiction,
                "score": score,
                "breakdown": breakdown,
            })

        # 按分数降序排列
        scored.sort(key=lambda x: x["score"], reverse=True)

        # 添加排名
        prioritized = []
        for i, item in enumerate(scored):
            pc = PrioritizedContradiction(
                rank=i + 1,
                contradiction=item["contradiction"],
                priority_score=item["score"],
                score_breakdown=item["breakdown"],
            )
            prioritized.append(pc)

        # 构建元数据
        scores = [pc.priority_score for pc in prioritized]
        metadata = {
            "total_input": len(merge_result.merged_contradictions),
            "total_output": len(prioritized),
            "scoring_method": "priority_scorer_v1",
            "score_stats": {
                "max": max(scores) if scores else 0,
                "min": min(scores) if scores else 0,
                "avg": sum(scores) / len(scores) if scores else 0,
            },
            "type_distribution": self._count_by_type(prioritized),
            "source_distribution": self._count_by_source(prioritized),
        }

        result = PriorityResult(
            prioritized_contradictions=prioritized,
            metadata=metadata,
        )

        logger.info(
            f"优先级排序完成: 输入={len(merge_result.merged_contradictions)}, "
            f"输出={len(prioritized)}, 最高分={metadata['score_stats']['max']:.2f}"
        )

        return result

    def _calculate_priority_score(
        self, contradiction: MergedContradiction
    ) -> tuple[float, Dict[str, Any]]:
        """
        计算单条矛盾的优先级分数

        公式: base_score × type_weight × doc_count_weight × source_weight

        Returns:
            (综合分数, 分数明细)
        """
        # 1. 严重程度基础分
        severity = contradiction.severity
        severity_level = min(max(severity, 1), 5)  # 限制在 1-5
        base_score = self.severity_base.get(severity_level, 40)

        # 2. 类型权重
        contradiction_type = contradiction.type.lower()
        type_weight = self.type_weights.get(contradiction_type, 1.0)

        # 3. 文档数量权重
        doc_count = len(contradiction.involved_docs)
        # 超过5个文档的按5个计算
        doc_count_key = min(doc_count, 5)
        doc_weight = self.doc_count_weights.get(doc_count_key, 2.5)

        # 4. 来源可信度权重
        source = contradiction.source
        source_weight = self.source_weights.get(source, 1.0)

        # 综合分数
        priority_score = base_score * type_weight * doc_weight * source_weight

        breakdown = {
            "base_score": base_score,
            "severity_level": severity_level,
            "type": contradiction_type,
            "type_weight": type_weight,
            "doc_count": doc_count,
            "doc_weight": doc_weight,
            "source": source,
            "source_weight": source_weight,
            "formula": f"{base_score} × {type_weight} × {doc_weight} × {source_weight}",
        }

        return priority_score, breakdown

    def _count_by_type(
        self, prioritized: List[PrioritizedContradiction]
    ) -> Dict[str, int]:
        """统计各类型矛盾数量"""
        counts: Dict[str, int] = {}
        for pc in prioritized:
            t = pc.contradiction.type
            counts[t] = counts.get(t, 0) + 1
        return counts

    def _count_by_source(
        self, prioritized: List[PrioritizedContradiction]
    ) -> Dict[str, int]:
        """统计各来源矛盾数量"""
        counts: Dict[str, int] = {}
        for pc in prioritized:
            s = pc.contradiction.source
            counts[s] = counts.get(s, 0) + 1
        return counts


def score_contradictions(
    merge_result: MergeResult,
    type_weights: Optional[Dict[str, float]] = None,
    severity_base: Optional[Dict[int, int]] = None,
) -> PriorityResult:
    """
    便捷函数：对矛盾进行优先级排序

    Args:
        merge_result: 矛盾融合结果
        type_weights: 矛盾类型权重配置
        severity_base: 严重程度基础分配置

    Returns:
        PriorityResult: 带优先级的矛盾列表
    """
    scorer = PriorityScorer(
        type_weights=type_weights,
        severity_base=severity_base,
    )
    return scorer.score(merge_result)