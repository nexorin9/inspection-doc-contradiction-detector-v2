"""
JSON 报告生成器

生成结构化 JSON 格式矛盾检测报告，
包含完整矛盾列表、可信度评分、文档元数据，
供下游系统对接。
"""

import json
import logging
from dataclasses import dataclass
from typing import List, Dict, Any, Optional
from datetime import datetime

from ..engines.priority_scorer import PriorityResult, PrioritizedContradiction
from ..engines.credibility_scorer import CredibilityResult, DocumentCredibility, IntegrityCheckResult
from ..engines.contradiction_merger import MergedContradiction

logger = logging.getLogger(__name__)


@dataclass
class ReportMetadata:
    """报告元数据"""
    report_title: str = "迎检材料矛盾检测报告"
    generated_at: str = ""
    input_documents: List[str] = None
    total_documents: int = 0
    analysis_version: str = "v2.0"

    def __post_init__(self):
        if not self.generated_at:
            self.generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if self.input_documents is None:
            self.input_documents = []


class JSONReporter:
    """
    JSON 格式报告生成器

    生成包含以下内容的结构化 JSON 报告：
    1. 报告元数据
    2. 执行摘要
    3. 矛盾清单（按优先级排序）
    4. 各文档可信度评分
    5. 整改建议
    6. 技术元数据
    """

    def __init__(self, indent: int = 2, ensure_ascii: bool = False):
        """
        初始化 JSON 报告生成器

        Args:
            indent: JSON 缩进空格数
            ensure_ascii: 是否确保 ASCII 编码（中文将转为 \\uXXXX）
        """
        self.indent = indent
        self.ensure_ascii = ensure_ascii

    def generate(
        self,
        priority_result: Optional[PriorityResult],
        credibility_result: Optional[CredibilityResult],
        metadata: Optional[ReportMetadata] = None,
        integrity_result: Optional[IntegrityCheckResult] = None,
    ) -> str:
        """
        生成 JSON 格式报告

        Args:
            priority_result: 优先级排序结果
            credibility_result: 可信度评分结果
            metadata: 报告元数据
            integrity_result: 完整性检查结果

        Returns:
            JSON 格式报告字符串
        """
        metadata = metadata or ReportMetadata()

        report = {
            "metadata": self._build_metadata(metadata),
            "summary": self._build_summary(priority_result, credibility_result, metadata, integrity_result),
            "contradictions": self._build_contradictions(priority_result),
            "credibility": self._build_credibility(credibility_result),
            "integrity": self._build_integrity(integrity_result),
            "recommendations": self._build_recommendations(priority_result, credibility_result),
            "documents": self._build_document_list(metadata),
            "technical": self._build_technical(priority_result, credibility_result),
        }

        return json.dumps(
            report,
            indent=self.indent,
            ensure_ascii=self.ensure_ascii,
        )

    def save(
        self,
        output_path: str,
        priority_result: Optional[PriorityResult],
        credibility_result: Optional[CredibilityResult],
        metadata: Optional[ReportMetadata] = None,
        integrity_result: Optional[IntegrityCheckResult] = None,
    ) -> None:
        """
        生成报告并保存到文件

        Args:
            output_path: 输出文件路径
            priority_result: 优先级排序结果
            credibility_result: 可信度评分结果
            metadata: 报告元数据
            integrity_result: 完整性检查结果
        """
        content = self.generate(priority_result, credibility_result, metadata, integrity_result)

        with open(output_path, "w", encoding="utf-8") as f:
            f.write(content)

        logger.info(f"JSON 报告已保存到: {output_path}")

    def _build_metadata(self, metadata: ReportMetadata) -> Dict[str, Any]:
        """构建报告元数据"""
        return {
            "report_title": metadata.report_title,
            "generated_at": metadata.generated_at,
            "analysis_version": metadata.analysis_version,
            "total_documents": metadata.total_documents,
            "input_documents": metadata.input_documents,
        }

    def _build_summary(
        self,
        priority_result: Optional[PriorityResult],
        credibility_result: Optional[CredibilityResult],
        metadata: ReportMetadata,
        integrity_result: Optional[IntegrityCheckResult] = None,
    ) -> Dict[str, Any]:
        """构建执行摘要"""
        summary: Dict[str, Any] = {
            "total_contradictions": 0,
            "high_severity_count": 0,
            "medium_severity_count": 0,
            "low_severity_count": 0,
        }

        if priority_result and priority_result.prioritized_contradictions:
            total = len(priority_result.prioritized_contradictions)
            high_severity = len([
                pc for pc in priority_result.prioritized_contradictions
                if pc.contradiction.severity >= 4
            ])
            medium_severity = len([
                pc for pc in priority_result.prioritized_contradictions
                if 2 <= pc.contradiction.severity < 4
            ])
            low_severity = len([
                pc for pc in priority_result.prioritized_contradictions
                if pc.contradiction.severity < 2
            ])

            summary["total_contradictions"] = total
            summary["high_severity_count"] = high_severity
            summary["medium_severity_count"] = medium_severity
            summary["low_severity_count"] = low_severity

            # 来源分布
            source_dist = priority_result.metadata.get("source_distribution", {})
            if source_dist:
                summary["source_distribution"] = source_dist

            # 类型分布
            type_dist = priority_result.metadata.get("type_distribution", {})
            if type_dist:
                summary["type_distribution"] = type_dist

        if credibility_result:
            summary["overall_credibility_score"] = round(credibility_result.overall_score, 2)
            summary["overall_credibility_level"] = credibility_result.overall_level
            summary["total_documents_analyzed"] = len(credibility_result.document_scores)

        # 完整性检查摘要
        if integrity_result:
            summary["integrity_score"] = round(integrity_result.integrity_score, 2)
            summary["missing_required_count"] = len(integrity_result.missing_required)
            summary["missing_optional_count"] = len(integrity_result.missing_optional)
            summary["documents_analyzed"] = metadata.total_documents

        return summary

    def _build_contradictions(
        self,
        priority_result: Optional[PriorityResult],
    ) -> Dict[str, Any]:
        """构建矛盾清单"""
        result: Dict[str, Any] = {
            "count": 0,
            "items": [],
            "by_type": {},
            "by_source": {},
            "by_severity": {"5": 0, "4": 0, "3": 0, "2": 0, "1": 0},
        }

        if not priority_result or not priority_result.prioritized_contradictions:
            result["items"] = []
            return result

        items = []
        type_counts: Dict[str, int] = {}
        source_counts: Dict[str, int] = {}

        for pc in priority_result.prioritized_contradictions:
            c = pc.contradiction

            item = {
                "rank": pc.rank,
                "priority_score": round(pc.priority_score, 2),
                "score_breakdown": pc.score_breakdown,
                "contradiction": {
                    "type": c.type,
                    "severity": c.severity,
                    "entity_ids": c.entity_ids,
                    "involved_docs": c.involved_docs,
                    "description": c.description,
                    "source": c.source,
                    "rule_severity": c.rule_severity,
                    "llm_confidence": c.llm_confidence,
                    "suggestion": c.suggestion,
                },
            }

            items.append(item)

            # 统计
            type_counts[c.type] = type_counts.get(c.type, 0) + 1
            source_counts[c.source] = source_counts.get(c.source, 0) + 1
            severity_key = str(min(max(c.severity, 1), 5))
            result["by_severity"][severity_key] += 1

        result["count"] = len(items)
        result["items"] = items
        result["by_type"] = type_counts
        result["by_source"] = source_counts

        return result

    def _build_credibility(
        self,
        credibility_result: Optional[CredibilityResult],
    ) -> Dict[str, Any]:
        """构建可信度评分"""
        result: Dict[str, Any] = {
            "overall_score": 0.0,
            "overall_level": "",
            "document_scores": [],
            "total_contradictions": 0,
        }

        if not credibility_result:
            return result

        result["overall_score"] = round(credibility_result.overall_score, 2)
        result["overall_level"] = credibility_result.overall_level
        result["total_contradictions"] = credibility_result.total_contradictions
        result["avg_contradiction_per_doc"] = round(
            credibility_result.avg_contradiction_per_doc, 2
        )

        # 各文档评分
        doc_scores = []
        for ds in credibility_result.document_scores:
            doc_scores.append({
                "doc_path": ds.doc_path,
                "doc_name": ds.doc_name,
                "credibility_score": round(ds.credibility_score, 2),
                "level": ds.level,
                "contradiction_count": ds.contradiction_count,
                "severity_sum": ds.severity_sum,
                "missing_field_rate": round(ds.missing_field_rate, 4),
                "deduction_details": ds.deduction_details,
            })
        result["document_scores"] = doc_scores

        # 严重程度分布
        severity_dist = credibility_result.metadata.get("severity_distribution", {})
        if severity_dist:
            result["severity_distribution"] = severity_dist

        return result

    def _build_integrity(
        self,
        integrity_result: Optional[IntegrityCheckResult],
    ) -> Dict[str, Any]:
        """构建完整性检查"""
        result: Dict[str, Any] = {
            "checked": False,
            "integrity_score": 100.0,
            "total_found": 0,
            "missing_required": [],
            "missing_optional": [],
        }

        if not integrity_result:
            return result

        result["checked"] = True
        result["integrity_score"] = round(integrity_result.integrity_score, 2)
        result["total_found"] = integrity_result.total_found
        result["total_required"] = integrity_result.total_required
        result["penalty_applied"] = round(integrity_result.penalty_applied, 2)

        for doc in integrity_result.missing_required:
            result["missing_required"].append({
                "name": doc.required_name,
                "category": doc.category,
                "patterns": doc.patterns,
            })

        for doc in integrity_result.missing_optional:
            result["missing_optional"].append({
                "name": doc.required_name,
                "category": doc.category,
                "patterns": doc.patterns,
            })

        return result

    def _build_recommendations(
        self,
        priority_result: Optional[PriorityResult],
        credibility_result: Optional[CredibilityResult],
    ) -> Dict[str, Any]:
        """构建整改建议"""
        recommendations: Dict[str, Any] = {
            "priority_items": [],
            "general_suggestions": [],
        }

        if not priority_result or not priority_result.prioritized_contradictions:
            recommendations["general_suggestions"].append({
                "type": "info",
                "message": "未发现明显矛盾，建议保持现有材料管理流程",
            })
            return recommendations

        # 高优先级问题（4-5级）
        high_priority = [
            pc for pc in priority_result.prioritized_contradictions
            if pc.contradiction.severity >= 4
        ]

        for pc in high_priority[:10]:  # 最多10条
            c = pc.contradiction
            recommendations["priority_items"].append({
                "rank": pc.rank,
                "severity": c.severity,
                "type": c.type,
                "description": c.description,
                "involved_docs": c.involved_docs,
                "suggestion": f"请核实「{c.type}」类型矛盾，涉及文档：{', '.join(c.involved_docs)}",
            })

        # 一般建议
        total = len(priority_result.prioritized_contradictions)
        high_count = len(high_priority)

        if high_count > 0:
            recommendations["general_suggestions"].append({
                "type": "warning",
                "message": f"存在 {high_count} 条较严重矛盾（4-5级），需重点整改",
            })
        else:
            recommendations["general_suggestions"].append({
                "type": "info",
                "message": "矛盾严重程度较低，建议按优先级逐一核实",
            })

        if credibility_result:
            if credibility_result.overall_score < 70:
                recommendations["general_suggestions"].append({
                    "type": "danger",
                    "message": f"材料整体可信度较低（{credibility_result.overall_score:.1f}分），建议全面自查",
                })

        return recommendations

    def _build_document_list(
        self,
        metadata: ReportMetadata,
    ) -> List[Dict[str, Any]]:
        """构建文档清单"""
        documents = []
        for doc_path in metadata.input_documents:
            doc_name = doc_path.split("/")[-1] if "/" in doc_path else doc_path
            documents.append({
                "path": doc_path,
                "name": doc_name,
                "type": self._infer_doc_type(doc_name),
            })
        return documents

    def _infer_doc_type(self, doc_name: str) -> str:
        """根据文件名推断文档类型"""
        name_lower = doc_name.lower()
        if "自查" in name_lower or "报告" in name_lower:
            return "self_check_report"
        elif "整改" in name_lower or "台账" in name_lower:
            return "rectification_record"
        elif "纪要" in name_lower or "会议" in name_lower:
            return "meeting_minutes"
        elif "检查" in name_lower or "巡查" in name_lower:
            return "inspection_record"
        elif "PDF" in name_lower or ".pdf" in name_lower:
            return "pdf_scan"
        elif "JPG" in name_lower or "JPEG" in name_lower or ".jpg" in name_lower or ".png" in name_lower:
            return "image_scan"
        else:
            return "unknown"

    def _build_technical(
        self,
        priority_result: Optional[PriorityResult],
        credibility_result: Optional[CredibilityResult],
    ) -> Dict[str, Any]:
        """构建技术元数据"""
        technical: Dict[str, Any] = {
            "scoring_method": "inspection_doc_contradiction_detector_v2",
        }

        if priority_result:
            technical["priority_metadata"] = priority_result.metadata

        if credibility_result:
            technical["credibility_metadata"] = credibility_result.metadata

        return technical


def generate_json_report(
    output_path: str,
    priority_result: Optional[PriorityResult] = None,
    credibility_result: Optional[CredibilityResult] = None,
    input_documents: Optional[List[str]] = None,
    report_title: str = "迎检材料矛盾检测报告",
) -> None:
    """
    便捷函数：生成 JSON 报告并保存

    Args:
        output_path: 输出文件路径
        priority_result: 优先级排序结果
        credibility_result: 可信度评分结果
        input_documents: 输入文档路径列表
        report_title: 报告标题
    """
    metadata = ReportMetadata(
        report_title=report_title,
        input_documents=input_documents or [],
        total_documents=len(input_documents) if input_documents else 0,
    )

    reporter = JSONReporter()
    reporter.save(output_path, priority_result, credibility_result, metadata)