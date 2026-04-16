"""
Markdown 报告生成器

生成格式化的 Markdown 矛盾检测报告，
包含执行摘要、矛盾清单、可信度评分和整改建议。
"""

import logging
from dataclasses import dataclass
from typing import List, Dict, Any, Optional
from datetime import datetime

from ..engines.priority_scorer import PriorityResult, PrioritizedContradiction
from ..engines.credibility_scorer import CredibilityResult, DocumentCredibility, IntegrityCheckResult
from ..engines.contradiction_merger import MergedContradiction

logger = logging.getLogger(__name__)


# 严重程度中文描述
SEVERITY_LABELS = {
    1: "轻微",
    2: "小问题",
    3: "中等问题",
    4: "较大问题",
    5: "严重问题",
}

# 严重程度 emoji 装饰
SEVERITY_EMOJI = {
    1: "🔵",
    2: "🟢",
    3: "🟡",
    4: "🟠",
    5: "🔴",
}

# 来源中文描述
SOURCE_LABELS = {
    "rule": "规则检测",
    "llm": "LLM 检测",
    "both": "双重确认",
}


@dataclass
class ReportMetadata:
    """报告元数据"""
    report_title: str = "迎检材料矛盾检测报告"
    generated_at: str = ""
    input_documents: List[str] = None
    total_documents: int = 0

    def __post_init__(self):
        if not self.generated_at:
            self.generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if self.input_documents is None:
            self.input_documents = []


class MarkdownReporter:
    """
    Markdown 格式报告生成器

    生成包含以下内容的报告：
    1. 执行摘要
    2. 矛盾清单（按优先级排序）
    3. 各文档可信度评分
    4. 整改建议
    """

    def __init__(self):
        pass

    def generate(
        self,
        priority_result: Optional[PriorityResult],
        credibility_result: Optional[CredibilityResult],
        metadata: Optional[ReportMetadata] = None,
        integrity_result: Optional[IntegrityCheckResult] = None,
    ) -> str:
        """
        生成 Markdown 格式报告

        Args:
            priority_result: 优先级排序结果
            credibility_result: 可信度评分结果
            metadata: 报告元数据
            integrity_result: 完整性检查结果

        Returns:
            Markdown 格式报告字符串
        """
        metadata = metadata or ReportMetadata()

        sections = []

        # 1. 报告头部
        sections.append(self._build_header(metadata))

        # 2. 执行摘要
        sections.append(self._build_executive_summary(priority_result, credibility_result, integrity_result, metadata))

        # 3. 矛盾清单
        if priority_result and priority_result.prioritized_contradictions:
            sections.append(self._build_contradiction_list(priority_result))
        else:
            sections.append(self._build_no_contradiction_section())

        # 4. 可信度评分
        if credibility_result:
            sections.append(self._build_credibility_section(credibility_result))

        # 5. 材料完整性检查
        if integrity_result:
            sections.append(self._build_integrity_section(integrity_result))

        # 6. 整改建议
        sections.append(self._build_remediation_section(priority_result, credibility_result))

        # 7. 附录：文档清单
        if metadata.input_documents:
            sections.append(self._build_document_list(metadata))

        return "\n\n".join(sections)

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

        logger.info(f"Markdown 报告已保存到: {output_path}")

    def _build_header(self, metadata: ReportMetadata) -> str:
        """构建报告头部"""
        lines = [
            f"# {metadata.report_title}",
            "",
            f"**生成时间**: {metadata.generated_at}",
        ]
        return "\n".join(lines)

    def _build_executive_summary(
        self,
        priority_result: Optional[PriorityResult],
        credibility_result: Optional[CredibilityResult],
        integrity_result: Optional[IntegrityCheckResult],
        metadata: ReportMetadata,
    ) -> str:
        """构建执行摘要"""
        lines = [
            "## 执行摘要",
            "",
        ]

        # 统计摘要
        summary_items = []

        if priority_result and priority_result.prioritized_contradictions:
            total = len(priority_result.prioritized_contradictions)
            high_severity = len([pc for pc in priority_result.prioritized_contradictions
                                 if pc.contradiction.severity >= 4])
            summary_items.append(f"共检测到 **{total}** 条矛盾")
            if high_severity > 0:
                summary_items.append(f"其中 **{high_severity}** 条为较严重问题（4-5级）")
        else:
            summary_items.append("未检测到明显矛盾")

        if credibility_result:
            score = credibility_result.overall_score
            level = credibility_result.overall_level
            summary_items.append(f"材料整体可信度评分: **{score:.1f}** 分（{level}）")

        if metadata.total_documents > 0:
            summary_items.append(f"分析了 **{metadata.total_documents}** 份材料")

        # 完整性检查
        if integrity_result:
            if integrity_result.missing_required:
                summary_items.append(
                    f"⚠️ **缺失 {len(integrity_result.missing_required)} 项必含文档**"
                )
            elif integrity_result.all_missing:
                summary_items.append(f"材料完整性: **{integrity_result.integrity_score:.0f}** 分")
            else:
                summary_items.append("✅ 材料完整性良好")

        lines.extend(summary_items)
        lines.append("")

        # 来源分布
        if priority_result and priority_result.prioritized_contradictions:
            source_dist = priority_result.metadata.get("source_distribution", {})
            if source_dist:
                lines.append("**矛盾来源分布**:")
                for source, count in source_dist.items():
                    source_label = SOURCE_LABELS.get(source, source)
                    lines.append(f"- {source_label}: {count} 条")
                lines.append("")

        return "\n".join(lines)

    def _build_contradiction_list(self, priority_result: PriorityResult) -> str:
        """构建矛盾清单"""
        lines = [
            "## 矛盾清单（按优先级排序）",
            "",
            "| 优先级 | 严重程度 | 类型 | 涉及文档 | 矛盾描述 | 整改建议 | 来源 |",
            "|--------|---------|------|---------|---------|---------|------|",
        ]

        for pc in priority_result.prioritized_contradictions:
            c = pc.contradiction
            severity_emoji = SEVERITY_EMOJI.get(c.severity, "⚪")
            severity_label = SEVERITY_LABELS.get(c.severity, str(c.severity))
            source_label = SOURCE_LABELS.get(c.source, c.source)

            # 截断长描述
            desc = c.description[:40] + "..." if len(c.description) > 40 else c.description
            desc = desc.replace("|", "\\|").replace("\n", " ")

            # 涉及文档（简化为文件名）
            docs = ", ".join([d.split("/")[-1] if "/" in d else d for d in c.involved_docs[:2]])
            if len(c.involved_docs) > 2:
                docs += f" (+{len(c.involved_docs) - 2})"

            # 整改建议（截断）
            suggestion = c.suggestion or "（待生成）"
            if len(suggestion) > 30:
                suggestion = suggestion[:30] + "..."
            suggestion = suggestion.replace("|", "\\|").replace("\n", " ")

            lines.append(
                f"| {pc.rank} | {severity_emoji} {severity_label} | "
                f"{c.type} | {docs} | {desc} | {suggestion} | {source_label} |"
            )

        lines.append("")
        return "\n".join(lines)

    def _build_no_contradiction_section(self) -> str:
        """构建无矛盾时的提示"""
        return """## 矛盾清单

✅ **未检测到明显矛盾**

所有分析的材料在规则检测和语义检测层面均未发现明显的跨文档矛盾。建议继续保持材料的一致性管理。
"""

    def _build_credibility_section(self, credibility_result: CredibilityResult) -> str:
        """构建可信度评分部分"""
        lines = [
            "## 材料可信度评分",
            "",
        ]

        # 整体评分卡片
        score = credibility_result.overall_score
        level = credibility_result.overall_level
        total_contradictions = credibility_result.total_contradictions

        score_emoji = "🟢" if score >= 70 else "🟡" if score >= 50 else "🔴"

        lines.append(f"### 整体评分: {score_emoji} {score:.1f} 分（{level}）")
        lines.append("")
        lines.append(f"- 矛盾总数: {total_contradictions} 条")
        lines.append(f"- 涉及文档数: {len(credibility_result.document_scores)} 份")
        lines.append("")

        # 分文档评分表
        if credibility_result.document_scores:
            lines.append("### 各文档分项评分")
            lines.append("")
            lines.append("| 文档 | 可信度评分 | 等级 | 矛盾数 | 严重度累计 | 缺填率 |")
            lines.append("|------|-----------|------|-------|----------|-------|")

            for doc in credibility_result.document_scores:
                doc_name = doc.doc_name
                level_emoji = "🟢" if doc.credibility_score >= 70 else "🟡" if doc.credibility_score >= 50 else "🔴"
                lines.append(
                    f"| {doc_name} | {level_emoji} {doc.credibility_score:.1f} | "
                    f"{doc.level} | {doc.contradiction_count} | "
                    f"{doc.severity_sum} | {doc.missing_field_rate:.1%} |"
                )

            lines.append("")

        # 严重程度分布
        severity_dist = credibility_result.metadata.get("severity_distribution", {})
        if severity_dist and sum(severity_dist.values()) > 0:
            lines.append("### 矛盾严重程度分布")
            lines.append("")
            for level_num in range(1, 6):
                count = severity_dist.get(level_num, 0)
                emoji = SEVERITY_EMOJI.get(level_num, "⚪")
                bar = "█" * count
                lines.append(f"| {emoji} {SEVERITY_LABELS.get(level_num, level_num)} 级 | {bar} {count} |")
            lines.append("")

        return "\n".join(lines)

    def _build_integrity_section(self, integrity_result: IntegrityCheckResult) -> str:
        """构建材料完整性检查部分"""
        lines = [
            "## 材料完整性检查",
            "",
        ]

        # 完整性评分
        score = integrity_result.integrity_score
        score_emoji = "🟢" if score >= 80 else "🟡" if score >= 60 else "🔴"

        lines.append(f"### 完整性评分: {score_emoji} {score:.1f} 分")
        lines.append("")
        lines.append(f"- 实际提交文档数: {integrity_result.total_found} 份")
        lines.append(f"- 必含文档缺失: {len(integrity_result.missing_required)} 项")
        lines.append(f"- 可选文档缺失: {len(integrity_result.missing_optional)} 项")
        lines.append("")

        # 缺失文档详情
        if integrity_result.all_missing:
            if integrity_result.missing_required:
                lines.append("### 🔴 缺失必含文档清单")
                lines.append("")
                lines.append("| 文档类别 | 文档名称 | 匹配模式 |")
                lines.append("|---------|---------|---------|")
                for doc in integrity_result.missing_required:
                    lines.append(
                        f"| {doc.category} | **{doc.required_name}** | "
                        f"{', '.join(doc.patterns) if doc.patterns else '-'} |"
                    )
                lines.append("")
                lines.append("**请补充上述必含文档后重新提交。**")
                lines.append("")

            if integrity_result.missing_optional:
                lines.append("### 🟡 缺失可选文档清单")
                lines.append("")
                lines.append("| 文档类别 | 文档名称 | 匹配模式 |")
                lines.append("|---------|---------|---------|")
                for doc in integrity_result.missing_optional:
                    lines.append(
                        f"| {doc.category} | {doc.required_name} | "
                        f"{', '.join(doc.patterns) if doc.patterns else '-'} |"
                    )
                lines.append("")
        else:
            lines.append("✅ **所有必含文档均已提交，材料完整。**")
            lines.append("")

        return "\n".join(lines)

    def _build_remediation_section(
        self,
        priority_result: Optional[PriorityResult],
        credibility_result: Optional[CredibilityResult],
    ) -> str:
        """构建整改建议部分"""
        lines = [
            "## 整改建议",
            "",
        ]

        if not priority_result or not priority_result.prioritized_contradictions:
            lines.append("✅ 未发现需要整改的问题，保持现有材料管理流程即可。")
            lines.append("")
            return "\n".join(lines)

        # 高优先级问题
        high_priority = [pc for pc in priority_result.prioritized_contradictions
                         if pc.contradiction.severity >= 4]

        if high_priority:
            lines.append("### 🔴 重点整改事项（4-5级严重）")
            lines.append("")
            for i, pc in enumerate(high_priority[:5], 1):
                c = pc.contradiction
                lines.append(f"**{i}. {c.description}**")
                lines.append(f"- 类型: {c.type}")
                lines.append(f"- 涉及文档: {', '.join(c.involved_docs)}")
                lines.append(f"- 建议: 请核实相关文档内容，确保信息一致")
                lines.append("")
        else:
            lines.append("### 🟡 一般整改事项")
            lines.append("")
            lines.append("存在少量中等严重度矛盾，建议按优先级逐一核实。")
            lines.append("")

        # 整改优先级说明
        lines.append("### 整改优先级参考")
        lines.append("")
        lines.append("| 优先级依据 | 说明 |")
        lines.append("|-----------|------|")
        lines.append("| 严重程度 | 5级最严重，需立即整改 |")
        lines.append("| 涉及文档数 | 跨文档越多，影响范围越大 |")
        lines.append("| 矛盾类型 | 状态矛盾 > 数值矛盾 > 时间矛盾 |")
        lines.append("| 来源确认 | 规则+LLM 双重确认的更可信 |")
        lines.append("")

        return "\n".join(lines)

    def _build_document_list(self, metadata: ReportMetadata) -> str:
        """构建文档清单附录"""
        lines = [
            "## 附录：分析文档清单",
            "",
        ]

        for i, doc in enumerate(metadata.input_documents, 1):
            doc_name = doc.split("/")[-1] if "/" in doc else doc
            lines.append(f"{i}. `{doc_name}`")

        lines.append("")
        return "\n".join(lines)


def generate_markdown_report(
    output_path: str,
    priority_result: Optional[PriorityResult] = None,
    credibility_result: Optional[CredibilityResult] = None,
    input_documents: Optional[List[str]] = None,
    report_title: str = "迎检材料矛盾检测报告",
) -> None:
    """
    便捷函数：生成 Markdown 报告并保存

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

    reporter = MarkdownReporter()
    reporter.save(output_path, priority_result, credibility_result, metadata)
