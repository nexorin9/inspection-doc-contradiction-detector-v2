"""
HTML 可视化报告生成器

生成包含矛盾概览卡片、优先级柱状图、
可信度仪表盘、矛盾详情表格的 HTML 可视化报告，
支持 CSS 内嵌（单文件输出）。
"""

import logging
from dataclasses import dataclass
from typing import List, Dict, Any, Optional
from datetime import datetime
from pathlib import Path

from ..engines.priority_scorer import PriorityResult, PrioritizedContradiction
from ..engines.credibility_scorer import CredibilityResult, DocumentCredibility

logger = logging.getLogger(__name__)


# 严重程度配置
SEVERITY_COLORS = {
    1: "#3B82F6",  # 蓝色-轻微
    2: "#10B981",  # 绿色-小问题
    3: "#F59E0B",  # 黄色-中等问题
    4: "#F97316",  # 橙色-较大问题
    5: "#EF4444",  # 红色-严重问题
}

SEVERITY_LABELS = {
    1: "轻微",
    2: "小问题",
    3: "中等问题",
    4: "较大问题",
    5: "严重问题",
}

# 可信度等级颜色
CREDIBILITY_COLORS = {
    "优秀": "#10B981",
    "良好": "#3B82F6",
    "可疑": "#F59E0B",
    "危险": "#EF4444",
}

# 来源标签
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


class HTMLReporter:
    """
    HTML 可视化报告生成器

    生成包含以下内容的单文件 HTML 报告：
    1. 矛盾概览卡片（统计摘要）
    2. 优先级柱状图（Chart.js）
    3. 可信度仪表盘
    4. 矛盾详情表格
    """

    def __init__(self):
        pass

    def generate(
        self,
        priority_result: Optional[PriorityResult],
        credibility_result: Optional[CredibilityResult],
        metadata: Optional[ReportMetadata] = None,
    ) -> str:
        """
        生成 HTML 格式报告

        Args:
            priority_result: 优先级排序结果
            credibility_result: 可信度评分结果
            metadata: 报告元数据

        Returns:
            HTML 格式报告字符串
        """
        metadata = metadata or ReportMetadata()

        # 构建各部分内容
        header = self._build_header(metadata)
        summary_cards = self._build_summary_cards(priority_result, credibility_result, metadata)
        charts_section = self._build_charts_section(priority_result, credibility_result)
        credibility_section = self._build_credibility_section(credibility_result)
        contradiction_table = self._build_contradiction_table(priority_result)
        recommendations = self._build_recommendations(priority_result, credibility_result)

        # 组装完整 HTML
        html = self._assemble_html(
            header=header,
            summary_cards=summary_cards,
            charts_section=charts_section,
            credibility_section=credibility_section,
            contradiction_table=contradiction_table,
            recommendations=recommendations,
            metadata=metadata,
        )

        return html

    def save(
        self,
        output_path: str,
        priority_result: Optional[PriorityResult],
        credibility_result: Optional[CredibilityResult],
        metadata: Optional[ReportMetadata] = None,
    ) -> None:
        """
        生成报告并保存到文件

        Args:
            output_path: 输出文件路径
            priority_result: 优先级排序结果
            credibility_result: 可信度评分结果
            metadata: 报告元数据
        """
        content = self.generate(priority_result, credibility_result, metadata)

        # 确保输出目录存在
        output_path_obj = Path(output_path)
        output_path_obj.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, "w", encoding="utf-8") as f:
            f.write(content)

        logger.info(f"HTML 报告已保存到: {output_path}")

    def _build_header(self, metadata: ReportMetadata) -> str:
        """构建报告头部"""
        return f"""
        <header class="header">
            <h1>{metadata.report_title}</h1>
            <div class="header-meta">
                <span>生成时间: {metadata.generated_at}</span>
                <span>分析文档数: {metadata.total_documents} 份</span>
            </div>
        </header>
        """

    def _build_summary_cards(
        self,
        priority_result: Optional[PriorityResult],
        credibility_result: Optional[CredibilityResult],
        metadata: ReportMetadata,
    ) -> str:
        """构建统计概览卡片"""
        # 计算统计数据
        total_contradictions = 0
        high_severity = 0
        medium_severity = 0
        low_severity = 0

        if priority_result and priority_result.prioritized_contradictions:
            total_contradictions = len(priority_result.prioritized_contradictions)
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

        credibility_score = 0
        credibility_level = "未知"
        if credibility_result:
            credibility_score = credibility_result.overall_score
            credibility_level = credibility_result.overall_level

        # 来源分布
        source_html = ""
        if priority_result and priority_result.prioritized_contradictions:
            source_dist = priority_result.metadata.get("source_distribution", {})
            if source_dist:
                source_parts = []
                for source, count in source_dist.items():
                    label = SOURCE_LABELS.get(source, source)
                    source_parts.append(f'<span class="source-tag source-{source}">{label}: {count}</span>')
                source_html = '<div class="source-distribution">' + "".join(source_parts) + '</div>'

        cards = f"""
        <section class="summary-cards">
            <div class="card card-total">
                <div class="card-value">{total_contradictions}</div>
                <div class="card-label">矛盾总数</div>
            </div>
            <div class="card card-high">
                <div class="card-value">{high_severity}</div>
                <div class="card-label">严重问题 (4-5级)</div>
            </div>
            <div class="card card-medium">
                <div class="card-value">{medium_severity}</div>
                <div class="card-label">中等问题 (2-3级)</div>
            </div>
            <div class="card card-low">
                <div class="card-value">{low_severity}</div>
                <div class="card-label">轻微问题 (1级)</div>
            </div>
            <div class="card card-credibility">
                <div class="card-value">{credibility_score:.1f}</div>
                <div class="card-label">可信度评分 ({credibility_level})</div>
            </div>
        </section>
        {source_html}
        """
        return cards

    def _build_charts_section(
        self,
        priority_result: Optional[PriorityResult],
        credibility_result: Optional[CredibilityResult],
    ) -> str:
        """构建图表区域"""
        # 准备柱状图数据
        chart_data_js = self._prepare_chart_data(priority_result)

        return f"""
        <section class="charts-section">
            <h2>矛盾分析图表</h2>
            <div class="charts-container">
                <div class="chart-wrapper">
                    <h3>矛盾优先级分布</h3>
                    <canvas id="priorityChart"></canvas>
                </div>
                <div class="chart-wrapper">
                    <h3>矛盾类型分布</h3>
                    <canvas id="typeChart"></canvas>
                </div>
                <div class="chart-wrapper">
                    <h3>严重程度分布</h3>
                    <canvas id="severityChart"></canvas>
                </div>
            </div>
        </section>
        <script>
            // 图表数据
            const chartData = {chart_data_js};

            // Chart.js 全局配置
            Chart.defaults.font.family = '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif';
            Chart.defaults.color = '#6B7280';

            // 优先级柱状图
            const priorityCtx = document.getElementById('priorityChart').getContext('2d');
            new Chart(priorityCtx, {{
                type: 'bar',
                data: {{
                    labels: chartData.priorityLabels,
                    datasets: [{{
                        label: '优先级分数',
                        data: chartData.priorityScores,
                        backgroundColor: chartData.priorityColors,
                        borderRadius: 4,
                    }}]
                }},
                options: {{
                    responsive: true,
                    plugins: {{
                        legend: {{ display: false }},
                    }},
                    scales: {{
                        y: {{
                            beginAtZero: true,
                            title: {{ display: true, text: '优先级分数' }}
                        }},
                        x: {{
                            title: {{ display: true, text: '矛盾排名' }}
                        }}
                    }}
                }}
            }});

            // 类型分布饼图
            const typeCtx = document.getElementById('typeChart').getContext('2d');
            new Chart(typeCtx, {{
                type: 'doughnut',
                data: {{
                    labels: chartData.typeLabels,
                    datasets: [{{
                        data: chartData.typeData,
                        backgroundColor: chartData.typeColors,
                    }}]
                }},
                options: {{
                    responsive: true,
                    plugins: {{
                        legend: {{ position: 'bottom' }},
                    }}
                }}
            }});

            // 严重程度柱状图
            const severityCtx = document.getElementById('severityChart').getContext('2d');
            new Chart(severityCtx, {{
                type: 'bar',
                data: {{
                    labels: chartData.severityLabels,
                    datasets: [{{
                        label: '矛盾数量',
                        data: chartData.severityData,
                        backgroundColor: chartData.severityColors,
                        borderRadius: 4,
                    }}]
                }},
                options: {{
                    responsive: true,
                    plugins: {{
                        legend: {{ display: false }},
                    }},
                    scales: {{
                        y: {{
                            beginAtZero: true,
                            ticks: {{ stepSize: 1 }},
                            title: {{ display: true, text: '矛盾数量' }}
                        }},
                        x: {{
                            title: {{ display: true, text: '严重程度' }}
                        }}
                    }}
                }}
            }});
        </script>
        """

    def _prepare_chart_data(
        self,
        priority_result: Optional[PriorityResult],
    ) -> str:
        """准备图表数据"""
        import json

        # 优先级数据（取前10条）
        priority_labels = []
        priority_scores = []
        priority_colors = []

        if priority_result and priority_result.prioritized_contradictions:
            for pc in priority_result.prioritized_contradictions[:10]:
                priority_labels.append(f"#{pc.rank}")
                priority_scores.append(round(pc.priority_score, 1))
                priority_colors.append(SEVERITY_COLORS.get(pc.contradiction.severity, "#6B7280"))

        # 类型分布
        type_labels = []
        type_data = []
        type_colors = [
            "#3B82F6", "#10B981", "#F59E0B", "#F97316", "#EF4444",
            "#8B5CF6", "#EC4899", "#06B6D4", "#84CC16", "#6B7280"
        ]

        if priority_result and priority_result.prioritized_contradictions:
            type_dist = priority_result.metadata.get("type_distribution", {})
            for i, (t, count) in enumerate(type_dist.items()):
                type_labels.append(t)
                type_data.append(count)

        # 严重程度分布
        severity_labels = ["轻微", "小问题", "中等问题", "较大问题", "严重问题"]
        severity_data = [0, 0, 0, 0, 0]
        severity_colors = [
            SEVERITY_COLORS[1], SEVERITY_COLORS[2], SEVERITY_COLORS[3],
            SEVERITY_COLORS[4], SEVERITY_COLORS[5]
        ]

        if priority_result and priority_result.prioritized_contradictions:
            for pc in priority_result.prioritized_contradictions:
                idx = min(max(pc.contradiction.severity - 1, 0), 4)
                severity_data[idx] += 1

        data = {
            "priorityLabels": priority_labels,
            "priorityScores": priority_scores,
            "priorityColors": priority_colors,
            "typeLabels": type_labels,
            "typeData": type_data,
            "typeColors": type_colors[:len(type_labels)] if type_labels else type_colors,
            "severityLabels": severity_labels,
            "severityData": severity_data,
            "severityColors": severity_colors,
        }

        return json.dumps(data, ensure_ascii=False)

    def _build_credibility_section(
        self,
        credibility_result: Optional[CredibilityResult],
    ) -> str:
        """构建可信度仪表盘"""
        if not credibility_result:
            return '<section class="credibility-section"><h2>材料可信度评分</h2><p>无可用数据</p></section>'

        score = credibility_result.overall_score
        level = credibility_result.overall_level
        level_color = CREDIBILITY_COLORS.get(level, "#6B7280")

        # 计算仪表盘角度 (0-100 -> -135 到 45 度)
        angle = (score / 100) * 180 - 135

        # 仪表盘颜色
        gauge_color = level_color

        # 各文档评分
        doc_scores_html = ""
        if credibility_result.document_scores:
            doc_items = []
            for ds in credibility_result.document_scores:
                doc_level_color = CREDIBILITY_COLORS.get(ds.level, "#6B7280")
                doc_items.append(f"""
                <div class="doc-score-item">
                    <div class="doc-name" title="{ds.doc_path}">{ds.doc_name}</div>
                    <div class="doc-score-bar">
                        <div class="doc-score-fill" style="width: {ds.credibility_score}%; background-color: {doc_level_color}"></div>
                    </div>
                    <div class="doc-score-value" style="color: {doc_level_color}">{ds.credibility_score:.1f}</div>
                    <div class="doc-meta">矛盾{ds.contradiction_count}条 | 严重度累计{ds.severity_sum}</div>
                </div>
                """)
            doc_scores_html = '<div class="doc-scores">' + "".join(doc_items) + '</div>'

        # 严重程度分布
        severity_dist_html = ""
        severity_dist = credibility_result.metadata.get("severity_distribution", {})
        if severity_dist and sum(severity_dist.values()) > 0:
            sev_items = []
            for level_num in range(1, 6):
                count = severity_dist.get(level_num, 0)
                if count > 0:
                    color = SEVERITY_COLORS.get(level_num, "#6B7280")
                    sev_items.append(f"""
                    <div class="severity-badge" style="background-color: {color}20; border-color: {color}">
                        <span class="severity-dot" style="background-color: {color}"></span>
                        <span class="severity-label">{SEVERITY_LABELS.get(level_num, level_num)}</span>
                        <span class="severity-count">{count}</span>
                    </div>
                    """)
            severity_dist_html = '<div class="severity-distribution">' + "".join(sev_items) + '</div>'

        html = f"""
        <section class="credibility-section">
            <h2>材料可信度评分</h2>
            <div class="credibility-dashboard">
                <div class="gauge-wrapper">
                    <svg class="gauge-svg" viewBox="0 0 200 120">
                        <!-- 背景弧 -->
                        <path d="M 20 100 A 80 80 0 0 1 180 100" fill="none" stroke="#E5E7EB" stroke-width="16" stroke-linecap="round"/>
                        <!-- 前景弧 -->
                        <path d="M 20 100 A 80 80 0 0 1 180 100" fill="none" stroke="{gauge_color}" stroke-width="16" stroke-linecap="round"
                            stroke-dasharray="{score * 2.51} 251" stroke-dashoffset="0"/>
                        <!-- 刻度 -->
                        <text x="25" y="115" font-size="10" fill="#9CA3AF">0</text>
                        <text x="170" y="115" font-size="10" fill="#9CA3AF">100</text>
                    </svg>
                    <div class="gauge-value" style="color: {level_color}">{score:.1f}</div>
                    <div class="gauge-label">{level}</div>
                </div>
                <div class="credibility-details">
                    <div class="detail-item">
                        <span class="detail-label">矛盾总数</span>
                        <span class="detail-value">{credibility_result.total_contradictions}</span>
                    </div>
                    <div class="detail-item">
                        <span class="detail-label">涉及文档</span>
                        <span class="detail-value">{len(credibility_result.document_scores)}</span>
                    </div>
                    <div class="detail-item">
                        <span class="detail-label">平均矛盾/文档</span>
                        <span class="detail-value">{credibility_result.avg_contradiction_per_doc:.2f}</span>
                    </div>
                    {severity_dist_html}
                </div>
            </div>
            <h3>各文档可信度评分</h3>
            {doc_scores_html}
        </section>
        """
        return html

    def _build_contradiction_table(
        self,
        priority_result: Optional[PriorityResult],
    ) -> str:
        """构建矛盾详情表格"""
        if not priority_result or not priority_result.prioritized_contradictions:
            return """
            <section class="contradiction-section">
                <h2>矛盾详情清单</h2>
                <div class="no-contradiction">
                    <span class="check-icon">✓</span>
                    <p>未检测到明显矛盾</p>
                    <p class="hint">所有分析的材料在规则检测和语义检测层面均未发现明显的跨文档矛盾。</p>
                </div>
            </section>
            """

        rows = []
        for pc in priority_result.prioritized_contradictions:
            c = pc.contradiction
            severity_color = SEVERITY_COLORS.get(c.severity, "#6B7280")
            source_label = SOURCE_LABELS.get(c.source, c.source)
            source_class = f"source-{c.source}" if c.source in ["rule", "llm", "both"] else ""

            # 涉及文档
            docs_short = []
            for doc in c.involved_docs[:2]:
                doc_name = doc.split("/")[-1] if "/" in doc else doc
                docs_short.append(f'<span class="doc-tag">{doc_name}</span>')
            docs_display = "".join(docs_short)
            if len(c.involved_docs) > 2:
                docs_display += f'<span class="more-docs">+{len(c.involved_docs) - 2}</span>'

            # 优先级分数条
            score_bar_width = min(pc.priority_score / 100 * 100, 100)
            score_bar = f'<div class="score-bar-bg"><div class="score-bar-fill" style="width: {score_bar_width}%; background-color: {severity_color}"></div></div>'

            row = f"""
            <tr class="severity-{c.severity}">
                <td class="col-rank">#{pc.rank}</td>
                <td class="col-priority">
                    <div class="priority-value">{pc.priority_score:.1f}</div>
                    {score_bar}
                </td>
                <td class="col-severity">
                    <span class="severity-badge" style="background-color: {severity_color}20; border-color: {severity_color}; color: {severity_color}">
                        {SEVERITY_LABELS.get(c.severity, c.severity)}
                    </span>
                </td>
                <td class="col-type">{c.type}</td>
                <td class="col-docs">{docs_display}</td>
                <td class="col-desc" title="{c.description}">{c.description[:60]}{'...' if len(c.description) > 60 else ''}</td>
                <td class="col-source"><span class="source-tag {source_class}">{source_label}</span></td>
            </tr>
            """
            rows.append(row)

        table_html = "".join(rows)

        return f"""
        <section class="contradiction-section">
            <h2>矛盾详情清单 <span class="count-badge">共 {len(priority_result.prioritized_contradictions)} 条</span></h2>
            <div class="table-wrapper">
                <table class="contradiction-table">
                    <thead>
                        <tr>
                            <th class="col-rank">优先级</th>
                            <th class="col-priority">综合分数</th>
                            <th class="col-severity">严重程度</th>
                            <th class="col-type">类型</th>
                            <th class="col-docs">涉及文档</th>
                            <th class="col-desc">矛盾描述</th>
                            <th class="col-source">来源</th>
                        </tr>
                    </thead>
                    <tbody>
                        {table_html}
                    </tbody>
                </table>
            </div>
        </section>
        """

    def _build_recommendations(
        self,
        priority_result: Optional[PriorityResult],
        credibility_result: Optional[CredibilityResult],
    ) -> str:
        """构建整改建议"""
        items = []

        # 高优先级问题
        if priority_result and priority_result.prioritized_contradictions:
            high_priority = [
                pc for pc in priority_result.prioritized_contradictions
                if pc.contradiction.severity >= 4
            ]

            if high_priority:
                items.append("<h3>重点整改事项（4-5级严重）</h3>")
                items.append("<ol class='recommendation-list'>")
                for i, pc in enumerate(high_priority[:5], 1):
                    c = pc.contradiction
                    items.append(f"""
                    <li>
                        <strong>{c.description[:80]}{'...' if len(c.description) > 80 else ''}</strong>
                        <ul class="recommendation-meta">
                            <li>类型: {c.type}</li>
                            <li>涉及文档: {', '.join([d.split('/')[-1] for d in c.involved_docs[:2]])}</li>
                            <li>建议: 请核实相关文档内容，确保信息一致</li>
                        </ul>
                    </li>
                    """)
                items.append("</ol>")

        # 可信度警告
        if credibility_result and credibility_result.overall_score < 70:
            level = credibility_result.overall_level
            score = credibility_result.overall_score
            items.append(f"""
            <div class="warning-box warning-{level}">
                <span class="warning-icon">⚠️</span>
                <div>
                    <strong>材料可信度警示</strong>
                    <p>当前材料整体可信度评分为 {score:.1f} 分（{level}），建议进行全面自查。</p>
                </div>
            </div>
            """)

        if not items:
            items.append("""
            <div class="success-box">
                <span class="success-icon">✓</span>
                <div>
                    <strong>未发现重大问题</strong>
                    <p>材料矛盾严重程度较低，建议按优先级逐一核实即可。</p>
                </div>
            </div>
            """)

        return f"""
        <section class="recommendations-section">
            <h2>整改建议</h2>
            {"".join(items)}
        </section>
        """

    def _assemble_html(
        self,
        header: str,
        summary_cards: str,
        charts_section: str,
        credibility_section: str,
        contradiction_table: str,
        recommendations: str,
        metadata: ReportMetadata,
    ) -> str:
        """组装完整 HTML 页面"""

        return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{metadata.report_title}</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
    <style>
        /* CSS 变量 */
        :root {{
            --primary-color: #3B82F6;
            --success-color: #10B981;
            --warning-color: #F59E0B;
            --danger-color: #EF4444;
            --gray-50: #F9FAFB;
            --gray-100: #F3F4F6;
            --gray-200: #E5E7EB;
            --gray-300: #D1D5DB;
            --gray-400: #9CA3AF;
            --gray-500: #6B7280;
            --gray-600: #4B5563;
            --gray-700: #374151;
            --gray-800: #1F2937;
            --gray-900: #111827;
        }}

        /* 重置样式 */
        *, *::before, *::after {{
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }}

        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            font-size: 14px;
            line-height: 1.6;
            color: var(--gray-700);
            background-color: var(--gray-50);
        }}

        /* 主容器 */
        .container {{
            max-width: 1400px;
            margin: 0 auto;
            padding: 20px;
        }}

        /* 头部 */
        .header {{
            background: linear-gradient(135deg, var(--primary-color), #1D4ED8);
            color: white;
            padding: 30px;
            border-radius: 12px;
            margin-bottom: 24px;
        }}

        .header h1 {{
            font-size: 28px;
            font-weight: 600;
            margin-bottom: 8px;
        }}

        .header-meta {{
            display: flex;
            gap: 24px;
            font-size: 14px;
            opacity: 0.9;
        }}

        /* 统计卡片 */
        .summary-cards {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
            gap: 16px;
            margin-bottom: 24px;
        }}

        .card {{
            background: white;
            border-radius: 12px;
            padding: 20px;
            text-align: center;
            box-shadow: 0 1px 3px rgba(0,0,0,0.1);
            transition: transform 0.2s, box-shadow 0.2s;
        }}

        .card:hover {{
            transform: translateY(-2px);
            box-shadow: 0 4px 12px rgba(0,0,0,0.15);
        }}

        .card-value {{
            font-size: 36px;
            font-weight: 700;
            color: var(--gray-800);
        }}

        .card-label {{
            font-size: 13px;
            color: var(--gray-500);
            margin-top: 4px;
        }}

        .card-total .card-value {{ color: var(--primary-color); }}
        .card-high .card-value {{ color: var(--danger-color); }}
        .card-medium .card-value {{ color: var(--warning-color); }}
        .card-low .card-value {{ color: var(--success-color); }}
        .card-credibility .card-value {{ color: var(--primary-color); }}

        /* 来源分布 */
        .source-distribution {{
            display: flex;
            gap: 12px;
            justify-content: center;
            flex-wrap: wrap;
            margin-bottom: 24px;
        }}

        .source-tag {{
            display: inline-flex;
            align-items: center;
            gap: 6px;
            padding: 6px 12px;
            border-radius: 20px;
            font-size: 13px;
            font-weight: 500;
            background-color: var(--gray-100);
            border: 1px solid var(--gray-200);
        }}

        .source-rule {{ background-color: #DBEAFE; border-color: #93C5FD; color: #1E40AF; }}
        .source-llm {{ background-color: #F3E8FF; border-color: #C4B5FD; color: #6B21A8; }}
        .source-both {{ background-color: #DCFCE7; border-color: #86EFAC; color: #166534; }}

        /* 图表区域 */
        .charts-section {{
            background: white;
            border-radius: 12px;
            padding: 24px;
            margin-bottom: 24px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.1);
        }}

        .charts-section h2 {{
            font-size: 18px;
            font-weight: 600;
            color: var(--gray-800);
            margin-bottom: 20px;
        }}

        .charts-section h3 {{
            font-size: 14px;
            font-weight: 500;
            color: var(--gray-600);
            margin-bottom: 12px;
        }}

        .charts-container {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 24px;
        }}

        .chart-wrapper {{
            background: var(--gray-50);
            border-radius: 8px;
            padding: 16px;
        }}

        /* 可信度仪表盘 */
        .credibility-section {{
            background: white;
            border-radius: 12px;
            padding: 24px;
            margin-bottom: 24px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.1);
        }}

        .credibility-section h2 {{
            font-size: 18px;
            font-weight: 600;
            color: var(--gray-800);
            margin-bottom: 20px;
        }}

        .credibility-section h3 {{
            font-size: 15px;
            font-weight: 500;
            color: var(--gray-700);
            margin: 20px 0 12px 0;
        }}

        .credibility-dashboard {{
            display: flex;
            gap: 40px;
            align-items: center;
            flex-wrap: wrap;
        }}

        .gauge-wrapper {{
            position: relative;
            width: 200px;
            text-align: center;
        }}

        .gauge-svg {{
            width: 100%;
        }}

        .gauge-value {{
            position: absolute;
            bottom: 15px;
            left: 50%;
            transform: translateX(-50%);
            font-size: 32px;
            font-weight: 700;
        }}

        .gauge-label {{
            position: absolute;
            bottom: 0;
            left: 50%;
            transform: translateX(-50%);
            font-size: 14px;
            color: var(--gray-500);
        }}

        .credibility-details {{
            flex: 1;
            min-width: 200px;
        }}

        .detail-item {{
            display: flex;
            justify-content: space-between;
            padding: 10px 0;
            border-bottom: 1px solid var(--gray-100);
        }}

        .detail-label {{
            color: var(--gray-500);
        }}

        .detail-value {{
            font-weight: 600;
            color: var(--gray-700);
        }}

        .severity-distribution {{
            display: flex;
            gap: 8px;
            flex-wrap: wrap;
            margin-top: 12px;
        }}

        .severity-badge {{
            display: inline-flex;
            align-items: center;
            gap: 6px;
            padding: 4px 10px;
            border-radius: 12px;
            font-size: 12px;
            border: 1px solid;
        }}

        .severity-dot {{
            width: 8px;
            height: 8px;
            border-radius: 50%;
        }}

        /* 文档评分 */
        .doc-scores {{
            display: flex;
            flex-direction: column;
            gap: 12px;
        }}

        .doc-score-item {{
            display: grid;
            grid-template-columns: 1fr 200px 60px;
            gap: 12px;
            align-items: center;
            padding: 12px;
            background: var(--gray-50);
            border-radius: 8px;
        }}

        .doc-name {{
            font-weight: 500;
            color: var(--gray-700);
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }}

        .doc-score-bar {{
            height: 8px;
            background: var(--gray-200);
            border-radius: 4px;
            overflow: hidden;
        }}

        .doc-score-fill {{
            height: 100%;
            border-radius: 4px;
            transition: width 0.5s ease;
        }}

        .doc-score-value {{
            font-weight: 600;
            text-align: right;
        }}

        .doc-meta {{
            grid-column: 1 / -1;
            font-size: 12px;
            color: var(--gray-400);
        }}

        /* 矛盾表格 */
        .contradiction-section {{
            background: white;
            border-radius: 12px;
            padding: 24px;
            margin-bottom: 24px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.1);
        }}

        .contradiction-section h2 {{
            font-size: 18px;
            font-weight: 600;
            color: var(--gray-800);
            margin-bottom: 20px;
            display: flex;
            align-items: center;
            gap: 12px;
        }}

        .count-badge {{
            font-size: 13px;
            font-weight: 500;
            color: var(--gray-500);
            background: var(--gray-100);
            padding: 4px 10px;
            border-radius: 12px;
        }}

        .table-wrapper {{
            overflow-x: auto;
        }}

        .contradiction-table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 13px;
        }}

        .contradiction-table th {{
            background: var(--gray-50);
            color: var(--gray-600);
            font-weight: 500;
            text-align: left;
            padding: 12px;
            border-bottom: 2px solid var(--gray-200);
            white-space: nowrap;
        }}

        .contradiction-table td {{
            padding: 12px;
            border-bottom: 1px solid var(--gray-100);
            vertical-align: middle;
        }}

        .contradiction-table tbody tr:hover {{
            background: var(--gray-50);
        }}

        .col-rank {{
            width: 60px;
            font-weight: 600;
            color: var(--primary-color);
        }}

        .col-priority {{
            width: 120px;
        }}

        .priority-value {{
            font-weight: 600;
            color: var(--gray-700);
            margin-bottom: 4px;
        }}

        .score-bar-bg {{
            height: 4px;
            background: var(--gray-200);
            border-radius: 2px;
            overflow: hidden;
        }}

        .score-bar-fill {{
            height: 100%;
            border-radius: 2px;
            transition: width 0.3s ease;
        }}

        .col-severity {{ width: 100px; }}
        .col-type {{ width: 100px; }}
        .col-docs {{ width: 150px; }}
        .col-source {{ width: 90px; }}
        .col-desc {{ min-width: 200px; }}

        .doc-tag {{
            display: inline-block;
            background: var(--gray-100);
            padding: 2px 8px;
            border-radius: 4px;
            font-size: 12px;
            margin: 2px;
            white-space: nowrap;
        }}

        .more-docs {{
            color: var(--gray-400);
            font-size: 12px;
        }}

        /* 无矛盾提示 */
        .no-contradiction {{
            text-align: center;
            padding: 60px 20px;
            color: var(--gray-500);
        }}

        .check-icon {{
            display: inline-flex;
            align-items: center;
            justify-content: center;
            width: 64px;
            height: 64px;
            background: #DCFCE7;
            color: #166534;
            border-radius: 50%;
            font-size: 32px;
            margin-bottom: 16px;
        }}

        .no-contradiction p {{
            font-size: 16px;
            margin-bottom: 8px;
        }}

        .hint {{
            font-size: 13px;
            color: var(--gray-400);
        }}

        /* 整改建议 */
        .recommendations-section {{
            background: white;
            border-radius: 12px;
            padding: 24px;
            margin-bottom: 24px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.1);
        }}

        .recommendations-section h2 {{
            font-size: 18px;
            font-weight: 600;
            color: var(--gray-800);
            margin-bottom: 20px;
        }}

        .recommendations-section h3 {{
            font-size: 15px;
            font-weight: 500;
            color: var(--gray-700);
            margin: 16px 0 12px 0;
        }}

        .recommendation-list {{
            padding-left: 24px;
        }}

        .recommendation-list li {{
            margin-bottom: 16px;
            padding: 16px;
            background: var(--gray-50);
            border-radius: 8px;
            border-left: 4px solid var(--warning-color);
        }}

        .recommendation-list strong {{
            color: var(--gray-800);
            display: block;
            margin-bottom: 8px;
        }}

        .recommendation-meta {{
            list-style: none;
            font-size: 13px;
            color: var(--gray-500);
        }}

        .recommendation-meta li {{
            margin-bottom: 4px;
            padding: 0;
            background: none;
            border: none;
            border-radius: 0;
        }}

        .warning-box, .success-box {{
            display: flex;
            gap: 16px;
            padding: 16px;
            border-radius: 8px;
            margin-top: 16px;
        }}

        .warning-box {{
            background: #FEF3C7;
            border: 1px solid #FCD34D;
        }}

        .warning-icon, .success-icon {{
            font-size: 24px;
        }}

        .warning-box strong, .success-box strong {{
            display: block;
            margin-bottom: 4px;
        }}

        .warning-Dangerous {{ background: #FEE2E2; border-color: #FECACA; }}
        .warning-Suspicious {{ background: #FEF3C7; border-color: #FCD34D; }}
        .success-box {{
            background: #DCFCE7;
            border: 1px solid #86EFAC;
        }}

        /* 打印样式 */
        @media print {{
            /* 基础设置 */
            body {{
                background: white !important;
                font-size: 12pt;
                line-height: 1.4;
                color: #000;
            }}

            /* 页面设置 */
            @page {{
                size: A4;
                margin: 1.5cm 1.5cm 1.5cm 1.5cm;
            }}

            /* 确保彩色打印 */
            .header, .card, .charts-section, .credibility-section,
            .contradiction-section, .recommendations-section,
            .source-tag, .severity-badge, .doc-score-fill {{
                -webkit-print-color-adjust: exact !important;
                print-color-adjust: exact !important;
                color-adjust: exact !important;
            }}

            /* 隐藏打印无关元素 */
            .card:hover {{
                transform: none;
                box-shadow: none;
            }}

            /* 主容器 */
            .container {{
                max-width: none;
                padding: 0;
                margin: 0;
            }}

            /* 头部 */
            .header {{
                background: var(--primary-color) !important;
                padding: 20px;
                border-radius: 8px;
                page-break-after: avoid;
                margin-bottom: 16px;
            }}

            .header h1 {{
                font-size: 20pt;
                color: #fff !important;
            }}

            .header-meta {{
                font-size: 10pt;
                color: rgba(255,255,255,0.9) !important;
            }}

            /* 统计卡片 */
            .summary-cards {{
                display: grid;
                grid-template-columns: repeat(5, 1fr);
                gap: 8px;
                margin-bottom: 16px;
                page-break-inside: avoid;
            }}

            .card {{
                padding: 12px 8px;
                box-shadow: none;
                border: 1px solid var(--gray-200);
                page-break-inside: avoid;
            }}

            .card-value {{
                font-size: 18pt;
            }}

            .card-label {{
                font-size: 9pt;
            }}

            /* 来源分布 */
            .source-distribution {{
                page-break-after: avoid;
            }}

            /* 图表区域 */
            .charts-section {{
                page-break-inside: avoid;
                margin-bottom: 16px;
            }}

            .charts-container {{
                display: grid;
                grid-template-columns: repeat(3, 1fr);
                gap: 12px;
            }}

            .chart-wrapper {{
                background: var(--gray-50);
                padding: 8px;
                page-break-inside: avoid;
            }}

            .chart-wrapper canvas {{
                max-width: 100%;
                height: auto !important;
            }}

            /* Canvas 图表打印适配 */
            canvas {{
                max-width: 100% !important;
                height: auto !important;
                page-break-inside: avoid;
            }}

            /* 可信度仪表盘 */
            .credibility-section {{
                page-break-inside: avoid;
                margin-bottom: 16px;
            }}

            .credibility-dashboard {{
                display: flex;
                gap: 20px;
            }}

            .gauge-wrapper {{
                width: 150px;
            }}

            .gauge-value {{
                font-size: 24pt;
            }}

            .detail-item {{
                padding: 6px 0;
            }}

            /* 文档评分 */
            .doc-score-item {{
                padding: 8px;
            }}

            /* 矛盾表格 */
            .contradiction-section {{
                page-break-inside: auto;
                margin-bottom: 16px;
            }}

            .table-wrapper {{
                overflow-x: visible;
                max-width: 100%;
            }}

            .contradiction-table {{
                font-size: 10pt;
                width: 100%;
            }}

            .contradiction-table th {{
                background: var(--gray-100) !important;
                padding: 8px 6px;
            }}

            .contradiction-table td {{
                padding: 6px;
                vertical-align: top;
            }}

            .contradiction-table tbody tr:hover {{
                background: none;
            }}

            /* 控制表格内换行 */
            .col-desc {{
                word-break: break-word;
            }}

            /* 表格分页控制 */
            .contradiction-table tr {{
                page-break-inside: avoid;
                break-inside: avoid;
            }}

            /* 整改建议 */
            .recommendations-section {{
                page-break-inside: avoid;
                margin-bottom: 0;
            }}

            .recommendation-list li {{
                padding: 10px;
                margin-bottom: 10px;
            }}

            .warning-box, .success-box {{
                page-break-inside: avoid;
            }}
        }}

        /* 响应式 */
        @media (max-width: 768px) {{
            .header h1 {{
                font-size: 22px;
            }}
            .header-meta {{
                flex-direction: column;
                gap: 4px;
            }}
            .summary-cards {{
                grid-template-columns: repeat(2, 1fr);
            }}
            .charts-container {{
                grid-template-columns: 1fr;
            }}
            .credibility-dashboard {{
                flex-direction: column;
            }}
            .doc-score-item {{
                grid-template-columns: 1fr;
            }}
            .contradiction-table {{
                font-size: 12px;
            }}
        }}
    </style>
</head>
<body>
    <div class="container">
        {header}
        {summary_cards}
        {charts_section}
        {credibility_section}
        {contradiction_table}
        {recommendations}
    </div>
</body>
</html>"""


def generate_html_report(
    output_path: str,
    priority_result: Optional[PriorityResult] = None,
    credibility_result: Optional[CredibilityResult] = None,
    input_documents: Optional[List[str]] = None,
    report_title: str = "迎检材料矛盾检测报告",
) -> None:
    """
    便捷函数：生成 HTML 报告并保存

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

    reporter = HTMLReporter()
    reporter.save(output_path, priority_result, credibility_result, metadata)