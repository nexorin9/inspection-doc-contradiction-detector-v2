"""
材料可信度评分引擎

根据矛盾数量 × 严重程度 + 缺填字段率，
计算 0-100 可信度分数，并输出各文档的分项评分。
"""

import logging
import re
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from enum import Enum

from .contradiction_merger import MergeResult, MergedContradiction
from .priority_scorer import PriorityResult

logger = logging.getLogger(__name__)


class CredibilityLevel(Enum):
    """可信度等级"""
    EXCELLENT = "优秀"      # 90-100
    GOOD = "良好"           # 70-89
    SUSPICIOUS = "可疑"     # 50-69
    DANGEROUS = "危险"      # 0-49


@dataclass
class MissingDocument:
    """缺失文档信息"""
    required_name: str           # 必含文档名称
    category: str                # 文档类别
    patterns: List[str]          # 匹配模式
    matched_files: List[str]      # 实际匹配到的文件（模糊）
    is_required: bool            # 是否为必含文档

    def to_dict(self) -> Dict[str, Any]:
        return {
            "required_name": self.required_name,
            "category": self.category,
            "patterns": self.patterns,
            "matched_files": self.matched_files,
            "is_required": self.is_required,
        }


@dataclass
class IntegrityCheckResult:
    """完整性检查结果"""
    total_required: int                    # 必含文档总数
    total_found: int                       # 实际找到的文档数
    missing_required: List[MissingDocument]  # 缺失的必含文档
    missing_optional: List[MissingDocument]  # 缺失的可选文档
    all_missing: List[MissingDocument]      # 所有缺失的文档
    integrity_score: float                  # 完整性分数 0-100
    penalty_applied: float                  # 对可信度的扣分
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_required": self.total_required,
            "total_found": self.total_found,
            "missing_required": [m.to_dict() for m in self.missing_required],
            "missing_optional": [m.to_dict() for m in self.missing_optional],
            "all_missing": [m.to_dict() for m in self.all_missing],
            "integrity_score": round(self.integrity_score, 2),
            "penalty_applied": round(self.penalty_applied, 2),
            "metadata": self.metadata,
        }


# 默认严重程度扣分权重
DEFAULT_SEVERITY_PENALTY = {
    1: 5,    # 轻微
    2: 10,   # 小问题
    3: 20,   # 中等问题
    4: 35,   # 较大问题
    5: 50,   # 严重问题
}

# 可信度等级阈值
CREDIBILITY_THRESHOLDS = {
    CredibilityLevel.EXCELLENT: 90,
    CredibilityLevel.GOOD: 70,
    CredibilityLevel.SUSPICIOUS: 50,
    # DANGEROUS: 0-49
}


@dataclass
class DocumentCredibility:
    """单文档可信度评分"""
    doc_path: str              # 文档路径
    doc_name: str              # 文档名称
    credibility_score: float    # 可信度分数 0-100
    level: str                 # 等级描述
    contradiction_count: int   # 矛盾数量
    severity_sum: int          # 严重程度累计
    missing_field_rate: float  # 缺填字段率
    deduction_details: Dict[str, Any]  # 扣分明细

    def to_dict(self) -> Dict[str, Any]:
        return {
            "doc_path": self.doc_path,
            "doc_name": self.doc_name,
            "credibility_score": round(self.credibility_score, 2),
            "level": self.level,
            "contradiction_count": self.contradiction_count,
            "severity_sum": self.severity_sum,
            "missing_field_rate": round(self.missing_field_rate, 4),
            "deduction_details": self.deduction_details,
        }


@dataclass
class CredibilityResult:
    """整体可信度评分结果"""
    overall_score: float                      # 整体可信度 0-100
    overall_level: str                        # 整体等级
    document_scores: List[DocumentCredibility]  # 各文档分项评分
    total_contradictions: int                 # 总矛盾数
    avg_contradiction_per_doc: float          # 平均每文档矛盾数
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "overall_score": round(self.overall_score, 2),
            "overall_level": self.overall_level,
            "document_scores": [ds.to_dict() for ds in self.document_scores],
            "total_contradictions": self.total_contradictions,
            "avg_contradiction_per_doc": round(self.avg_contradiction_per_doc, 2),
            "metadata": self.metadata,
        }

    def get_worst_document(self) -> Optional[DocumentCredibility]:
        """获取可信度最低的文档"""
        if not self.document_scores:
            return None
        return min(self.document_scores, key=lambda x: x.credibility_score)

    def get_best_document(self) -> Optional[DocumentCredibility]:
        """获取可信度最高的文档"""
        if not self.document_scores:
            return None
        return max(self.document_scores, key=lambda x: x.credibility_score)


class CredibilityScorer:
    """
    材料可信度评分引擎

    综合考虑以下因素计算可信度分数：
    1. 矛盾数量 × 严重程度
    2. 缺填字段率
    3. 各文档分项评分
    """

    def __init__(
        self,
        severity_penalty: Optional[Dict[int, int]] = None,
        base_score: int = 100,
        missing_field_weight: float = 0.3,
        contradiction_weight: float = 0.7,
    ):
        """
        初始化可信度评分引擎

        Args:
            severity_penalty: 严重程度扣分配置
            base_score: 基础分数
            missing_field_weight: 缺填字段率权重
            contradiction_weight: 矛盾扣分权重
        """
        self.severity_penalty = severity_penalty or DEFAULT_SEVERITY_PENALTY
        self.base_score = base_score
        self.missing_field_weight = missing_field_weight
        self.contradiction_weight = contradiction_weight

    def score(
        self,
        merge_result: Optional[MergeResult] = None,
        priority_result: Optional[PriorityResult] = None,
        document_paths: Optional[List[str]] = None,
        doc_missing_rates: Optional[Dict[str, float]] = None,
    ) -> CredibilityResult:
        """
        计算材料可信度评分

        Args:
            merge_result: 矛盾融合结果
            priority_result: 优先级排序结果（可选，用于更精细的评分）
            document_paths: 文档路径列表
            doc_missing_rates: 各文档缺填字段率字典 {doc_path: rate}

        Returns:
            CredibilityResult: 可信度评分结果
        """
        # 初始化参数
        doc_paths = document_paths or []
        missing_rates = doc_missing_rates or {}

        # 计算整体矛盾统计
        total_contradictions = 0
        severity_sum = 0
        doc_contradiction_map: Dict[str, List[MergedContradiction]] = {}

        if merge_result and merge_result.merged_contradictions:
            for contradiction in merge_result.merged_contradictions:
                total_contradictions += 1
                severity_sum += contradiction.severity

                # 按文档统计矛盾
                for doc in contradiction.involved_docs:
                    if doc not in doc_contradiction_map:
                        doc_contradiction_map[doc] = []
                    doc_contradiction_map[doc].append(contradiction)

        # 计算整体可信度分数
        overall_score = self._calculate_overall_score(
            total_contradictions, severity_sum, doc_paths
        )
        overall_level = self._get_credibility_level(overall_score)

        # 计算各文档分项评分
        document_scores = []
        for doc_path in doc_paths:
            doc_contradictions = doc_contradiction_map.get(doc_path, [])
            doc_severity = sum(c.severity for c in doc_contradictions)
            doc_missing_rate = missing_rates.get(doc_path, 0.0)

            doc_score = self._calculate_document_score(
                len(doc_contradictions),
                doc_severity,
                doc_missing_rate,
            )
            doc_level = self._get_credibility_level(doc_score)

            doc_name = doc_path.split("/")[-1] if "/" in doc_path else doc_path

            document_scores.append(DocumentCredibility(
                doc_path=doc_path,
                doc_name=doc_name,
                credibility_score=doc_score,
                level=doc_level,
                contradiction_count=len(doc_contradictions),
                severity_sum=doc_severity,
                missing_field_rate=doc_missing_rate,
                deduction_details={
                    "contradiction_deduction": self._calc_contradiction_deduction(
                        len(doc_contradictions), doc_severity
                    ),
                    "missing_field_deduction": doc_missing_rate * self.base_score * self.missing_field_weight,
                },
            ))

        # 构建元数据
        metadata = {
            "scoring_method": "credibility_scorer_v1",
            "base_score": self.base_score,
            "contradiction_weight": self.contradiction_weight,
            "missing_field_weight": self.missing_field_weight,
            "severity_penalty": self.severity_penalty,
            "total_documents": len(doc_paths),
            "documents_with_contradictions": len(doc_contradiction_map),
            "severity_distribution": self._count_severity_distribution(
                merge_result.merged_contradictions if merge_result else []
            ),
        }

        result = CredibilityResult(
            overall_score=overall_score,
            overall_level=overall_level,
            document_scores=document_scores,
            total_contradictions=total_contradictions,
            avg_contradiction_per_doc=(
                total_contradictions / len(doc_paths) if doc_paths else 0
            ),
            metadata=metadata,
        )

        logger.info(
            f"可信度评分完成: 整体分数={overall_score:.2f}, "
            f"等级={overall_level}, 矛盾总数={total_contradictions}, "
            f"文档数={len(doc_paths)}"
        )

        return result

    def _calculate_overall_score(
        self,
        total_contradictions: int,
        severity_sum: int,
        doc_paths: List[str],
    ) -> float:
        """
        计算整体可信度分数

        公式: base_score - 矛盾扣分 - 缺填字段扣分
        """
        # 矛盾扣分
        contradiction_deduction = self._calc_contradiction_deduction(
            total_contradictions, severity_sum
        )

        # 缺填字段扣分（假设无文档缺填时为 0）
        # 这里使用平均缺填率
        missing_deduction = 0.0

        score = self.base_score - contradiction_deduction - missing_deduction
        return max(0.0, min(self.base_score, score))

    def _calculate_document_score(
        self,
        contradiction_count: int,
        severity_sum: int,
        missing_field_rate: float,
    ) -> float:
        """
        计算单文档可信度分数
        """
        # 矛盾扣分
        contradiction_deduction = self._calc_contradiction_deduction(
            contradiction_count, severity_sum
        )

        # 缺填字段扣分
        missing_deduction = (
            missing_field_rate * self.base_score * self.missing_field_weight
        )

        score = self.base_score - contradiction_deduction - missing_deduction
        return max(0.0, min(self.base_score, score))

    def _calc_contradiction_deduction(
        self, count: int, severity_sum: int
    ) -> float:
        """
        计算矛盾扣分

        综合考虑矛盾数量和严重程度
        """
        if count == 0:
            return 0.0

        # 数量扣分：每条矛盾扣基础分
        count_deduction = count * 3

        # 严重度扣分：按严重度累加
        severity_deduction = severity_sum * 2

        # 综合扣分
        deduction = (
            count_deduction * self.contradiction_weight +
            severity_deduction * (1 - self.contradiction_weight)
        )

        return deduction

    def _get_credibility_level(self, score: float) -> str:
        """根据分数获取可信度等级"""
        if score >= CREDIBILITY_THRESHOLDS[CredibilityLevel.EXCELLENT]:
            return CredibilityLevel.EXCELLENT.value
        elif score >= CREDIBILITY_THRESHOLDS[CredibilityLevel.GOOD]:
            return CredibilityLevel.GOOD.value
        elif score >= CREDIBILITY_THRESHOLDS[CredibilityLevel.SUSPICIOUS]:
            return CredibilityLevel.SUSPICIOUS.value
        else:
            return CredibilityLevel.DANGEROUS.value

    def _count_severity_distribution(
        self, contradictions: List[MergedContradiction]
    ) -> Dict[int, int]:
        """统计各严重程度等级的数量"""
        distribution: Dict[int, int] = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
        for c in contradictions:
            level = min(max(c.severity, 1), 5)
            distribution[level] = distribution.get(level, 0) + 1
        return distribution


def score_credibility(
    merge_result: Optional[MergeResult] = None,
    priority_result: Optional[PriorityResult] = None,
    document_paths: Optional[List[str]] = None,
    doc_missing_rates: Optional[Dict[str, float]] = None,
) -> CredibilityResult:
    """
    便捷函数：计算材料可信度评分

    Args:
        merge_result: 矛盾融合结果
        priority_result: 优先级排序结果
        document_paths: 文档路径列表
        doc_missing_rates: 各文档缺填字段率

    Returns:
        CredibilityResult: 可信度评分结果
    """
    scorer = CredibilityScorer()
    return scorer.score(
        merge_result=merge_result,
        priority_result=priority_result,
        document_paths=document_paths,
        doc_missing_rates=doc_missing_rates,
    )


class IntegrityChecker:
    """
    材料完整性检查器

    根据配置的必含文档清单，检查实际材料中是否存在所需文档，
    输出缺失文档清单和完整性评分。
    """

    def __init__(
        self,
        required_documents: Optional[List[Dict[str, Any]]] = None,
        missing_penalty: int = 10,
        apply_to_credibility: bool = True,
    ):
        """
        初始化完整性检查器

        Args:
            required_documents: 必含文档配置列表
            missing_penalty: 每缺失一项的扣分
            apply_to_credibility: 是否将缺失纳入可信度评分
        """
        self.required_documents = required_documents or []
        self.missing_penalty = missing_penalty
        self.apply_to_credibility = apply_to_credibility

    def check(
        self,
        document_paths: List[str],
    ) -> IntegrityCheckResult:
        """
        检查材料完整性

        Args:
            document_paths: 实际文档路径列表

        Returns:
            IntegrityCheckResult: 完整性检查结果
        """
        if not self.required_documents:
            # 无配置时返回空结果
            return IntegrityCheckResult(
                total_required=0,
                total_found=len(document_paths),
                missing_required=[],
                missing_optional=[],
                all_missing=[],
                integrity_score=100.0,
                penalty_applied=0.0,
            )

        missing_required: List[MissingDocument] = []
        missing_optional: List[MissingDocument] = []
        total_required_count = 0

        for req_doc in self.required_documents:
            patterns = req_doc.get("patterns", [])
            name = req_doc.get("name", "")
            category = req_doc.get("category", "general")
            is_required = req_doc.get("required", True)

            if is_required:
                total_required_count += 1

            # 检查是否有文档匹配
            matched = self._find_matching_documents(document_paths, patterns)

            if not matched:
                missing_doc = MissingDocument(
                    required_name=name,
                    category=category,
                    patterns=patterns,
                    matched_files=[],
                    is_required=is_required,
                )
                if is_required:
                    missing_required.append(missing_doc)
                else:
                    missing_optional.append(missing_doc)

        all_missing = missing_required + missing_optional

        # 计算完整性分数
        if self.required_documents:
            found_count = len(self.required_documents) - len(all_missing)
            integrity_score = (found_count / len(self.required_documents)) * 100
        else:
            integrity_score = 100.0

        # 计算扣分
        penalty_applied = len(missing_required) * self.missing_penalty if self.apply_to_credibility else 0.0

        result = IntegrityCheckResult(
            total_required=total_required_count,
            total_found=len(document_paths),
            missing_required=missing_required,
            missing_optional=missing_optional,
            all_missing=all_missing,
            integrity_score=integrity_score,
            penalty_applied=penalty_applied,
            metadata={
                "checking_method": "integrity_checker_v1",
                "total_required_configs": len(self.required_documents),
                "missing_required_count": len(missing_required),
                "missing_optional_count": len(missing_optional),
            },
        )

        logger.info(
            f"完整性检查完成: 必含文档{len(missing_required)}项缺失, "
            f"完整性分数={integrity_score:.1f}, 扣分={penalty_applied}"
        )

        return result

    def _find_matching_documents(
        self,
        document_paths: List[str],
        patterns: List[str],
    ) -> List[str]:
        """
        根据模式列表查找匹配的文档

        Args:
            document_paths: 文档路径列表
            patterns: 匹配模式列表

        Returns:
            匹配的文档路径列表
        """
        if not patterns:
            return []

        matched: List[str] = []
        for doc_path in document_paths:
            doc_name = doc_path.split("/")[-1] if "/" in doc_path else doc_path
            doc_name_lower = doc_name.lower()

            for pattern in patterns:
                pattern_lower = pattern.lower()
                # 检查文件名是否包含模式（子串匹配）
                if pattern_lower in doc_name_lower:
                    matched.append(doc_path)
                    break
                # 检查是否通过正则匹配
                try:
                    if re.search(pattern, doc_name, re.IGNORECASE):
                        matched.append(doc_path)
                        break
                except re.error:
                    # 正则表达式错误时跳过
                    pass

        return matched

    def get_missing_report(self, result: IntegrityCheckResult) -> str:
        """
        生成缺失文档报告文本

        Args:
            result: 完整性检查结果

        Returns:
            格式化的缺失文档报告
        """
        if not result.all_missing:
            return "✅ 所有必含文档均已提交，材料完整。"

        lines = []

        if result.missing_required:
            lines.append("### 🔴 缺失必含文档")
            lines.append("")
            for doc in result.missing_required:
                lines.append(f"- **{doc.required_name}**（类别: {doc.category}）")
                if doc.patterns:
                    lines.append(f"  - 匹配模式: {', '.join(doc.patterns)}")
            lines.append("")

        if result.missing_optional:
            lines.append("### 🟡 缺失可选文档")
            lines.append("")
            for doc in result.missing_optional:
                lines.append(f"- {doc.required_name}（类别: {doc.category}）")
            lines.append("")

        return "\n".join(lines)


def check_integrity(
    document_paths: List[str],
    required_documents: Optional[List[Dict[str, Any]]] = None,
    missing_penalty: int = 10,
) -> IntegrityCheckResult:
    """
    便捷函数：检查材料完整性

    Args:
        document_paths: 文档路径列表
        required_documents: 必含文档配置
        missing_penalty: 缺失扣分

    Returns:
        IntegrityCheckResult: 完整性检查结果
    """
    checker = IntegrityChecker(
        required_documents=required_documents,
        missing_penalty=missing_penalty,
    )
    return checker.check(document_paths)