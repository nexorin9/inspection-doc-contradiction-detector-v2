"""
规则型矛盾检测引擎

基于预定义规则进行矛盾检测：
1. 数值矛盾：同一指标在不同文档中数值不一致
2. 时间矛盾：时间先后违反逻辑
3. 状态矛盾：整改状态与完成时间矛盾
4. 汇总矛盾：子项相加与汇总数不符
"""

import json
import logging
import os
import re
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Set, Tuple, Literal
from collections import defaultdict

from dateutil import parser as date_parser
from dateutil.relativedelta import relativedelta

from .entity_aligner import AlignmentResult, AlignedEntity, EntityMention
from .keyword_dicts import STATUS_KEYWORDS

logger = logging.getLogger(__name__)


# LLM 提供商类型
LLMProvider = Literal["anthropic", "openai", "ollama", "mock"]


# 矛盾类型
class ContradictionType:
    NUMERIC = "numeric"          # 数值矛盾
    TIME = "time"               # 时间矛盾
    STATUS = "status"           # 状态矛盾
    SUMMARY = "summary"          # 汇总矛盾


# 严重程度权重（用于打分）
SEVERITY_WEIGHTS = {
    ContradictionType.NUMERIC: 2.0,
    ContradictionType.TIME: 1.5,
    ContradictionType.STATUS: 2.5,
    ContradictionType.SUMMARY: 1.0,
}


@dataclass
class Contradiction:
    """矛盾结构"""
    type: str            # 矛盾类型
    severity: int        # 严重程度 1-5
    entity_ids: List[str]   # 涉及的实体ID列表
    involved_docs: List[str]  # 涉及的文档列表
    description: str     # 矛盾描述
    details: Dict[str, Any] = field(default_factory=dict)  # 额外详情

    def to_dict(self) -> Dict[str, Any]:
        return {
            "type": self.type,
            "severity": self.severity,
            "entity_ids": self.entity_ids,
            "involved_docs": self.involved_docs,
            "description": self.description,
            "details": self.details,
        }


@dataclass
class ContradictionResult:
    """矛盾检测结果"""
    contradictions: List[Contradiction] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "contradictions": [c.to_dict() for c in self.contradictions],
            "metadata": self.metadata,
        }

    def get_by_type(self, ctype: str) -> List[Contradiction]:
        return [c for c in self.contradictions if c.type == ctype]

    def get_by_severity(self, min_severity: int) -> List[Contradiction]:
        return [c for c in self.contradictions if c.severity >= min_severity]

    def get_high_severity(self) -> List[Contradiction]:
        return self.get_by_severity(4)


class RuleContradictionEngine:
    """
    规则型矛盾检测引擎

    检测四类矛盾：数值矛盾、时间矛盾、状态矛盾、汇总矛盾
    """

    def __init__(
        self,
        numeric_tolerance: float = 0.01,
        time_window_days: int = 1,
        status_priority: Optional[Dict[str, int]] = None,
    ):
        """
        初始化规则矛盾检测引擎

        Args:
            numeric_tolerance: 数值比较的容差（相对误差）
            time_window_days: 时间窗口（天数），用于判断是否"同一时间"
            status_priority: 状态优先级映射，如 {"已完成": 4, "进行中": 2, "未完成": 1}
        """
        self.numeric_tolerance = numeric_tolerance
        self.time_window_days = time_window_days
        self.status_priority = status_priority or {
            "已完成": 4,
            "整改中": 3,
            "进行中": 2,
            "计划中": 1,
            "未完成": 0,
            "待整改": 1,
        }

    def detect(self, alignment_result: AlignmentResult) -> ContradictionResult:
        """
        检测所有类型的矛盾

        Args:
            alignment_result: 跨文档对齐结果

        Returns:
            ContradictionResult: 包含所有检测到的矛盾
        """
        contradictions: List[Contradiction] = []
        stats: Dict[str, int] = defaultdict(int)

        # 1. 数值矛盾检测
        numeric_contradictions = self._detect_numeric_contradictions(alignment_result)
        contradictions.extend(numeric_contradictions)
        stats[ContradictionType.NUMERIC] = len(numeric_contradictions)

        # 2. 时间矛盾检测
        time_contradictions = self._detect_time_contradictions(alignment_result)
        contradictions.extend(time_contradictions)
        stats[ContradictionType.TIME] = len(time_contradictions)

        # 3. 状态矛盾检测
        status_contradictions = self._detect_status_contradictions(alignment_result)
        contradictions.extend(status_contradictions)
        stats[ContradictionType.STATUS] = len(status_contradictions)

        # 4. 汇总矛盾检测
        summary_contradictions = self._detect_summary_contradictions(alignment_result)
        contradictions.extend(summary_contradictions)
        stats[ContradictionType.SUMMARY] = len(summary_contradictions)

        result = ContradictionResult(
            contradictions=contradictions,
            metadata={
                "total_contradictions": len(contradictions),
                "by_type": dict(stats),
                "high_severity_count": len([c for c in contradictions if c.severity >= 4]),
            },
        )

        logger.info(
            f"规则矛盾检测完成: 共 {len(contradictions)} 个矛盾, "
            f"数值={stats[ContradictionType.NUMERIC]}, "
            f"时间={stats[ContradictionType.TIME]}, "
            f"状态={stats[ContradictionType.STATUS]}, "
            f"汇总={stats[ContradictionType.SUMMARY]}, "
            f"高严重度={result.metadata['high_severity_count']}"
        )

        return result

    def _detect_numeric_contradictions(
        self,
        alignment_result: AlignmentResult,
    ) -> List[Contradiction]:
        """
        检测数值矛盾

        逻辑：同一指标名在不同文档中出现，但数值不同
        """
        contradictions: List[Contradiction] = []
        numeric_entities = alignment_result.get_by_type("numeric")

        for aligned_entity in numeric_entities:
            if len(aligned_entity.mentions) < 2:
                continue

            # 按指标类型/名称分组（同指标的数值才能比较）
            # 使用 entity_id 前缀来判断（如 NUM_XXX 前缀）
            # 这里按 canonical_name 分组比较
            values_by_doc: Dict[str, Tuple[str, float]] = {}

            for mention in aligned_entity.mentions:
                entity = mention.entity
                numeric_value = entity.metadata.get("numeric_value")
                if numeric_value is not None:
                    values_by_doc[mention.doc] = (mention.value, numeric_value)

            if len(values_by_doc) < 2:
                continue

            # 检查是否有不一致的数值
            unique_values = set(v[1] for v in values_by_doc.values())
            if len(unique_values) > 1:
                # 发现数值不一致
                docs = list(values_by_doc.keys())
                value_pairs = [(d, values_by_doc[d]) for d in docs]

                # 计算严重程度
                numeric_values = [v[1] for v in value_pairs]
                max_val = max(numeric_values)
                min_val = min(numeric_values)
                if max_val != 0:
                    relative_diff = abs(max_val - min_val) / abs(max_val)
                else:
                    relative_diff = abs(max_val - min_val)

                severity = self._compute_numeric_severity(
                    numeric_values, relative_diff
                )

                contradiction = Contradiction(
                    type=ContradictionType.NUMERIC,
                    severity=severity,
                    entity_ids=[aligned_entity.entity_id],
                    involved_docs=docs,
                    description=self._build_numeric_description(
                        aligned_entity, value_pairs
                    ),
                    details={
                        "values": {
                            doc: {"text": v[0], "numeric": v[1]}
                            for doc, v in value_pairs
                        },
                        "relative_difference": relative_diff,
                        "aligned_entity": aligned_entity.to_dict(),
                    },
                )
                contradictions.append(contradiction)

        return contradictions

    def _detect_time_contradictions(
        self,
        alignment_result: AlignmentResult,
    ) -> List[Contradiction]:
        """
        检测时间矛盾

        逻辑：时间顺序违反业务逻辑（如完成时间早于开始时间）
        """
        contradictions: List[Contradiction] = []

        # 获取时间实体
        time_entities = alignment_result.get_by_type("time")
        time_entities_by_doc: Dict[str, List[Tuple[AlignedEntity, EntityMention]]] = defaultdict(list)

        for aligned_entity in time_entities:
            for mention in aligned_entity.mentions:
                parsed = mention.entity.metadata.get("parsed")
                if parsed:
                    time_entities_by_doc[mention.doc].append((aligned_entity, mention))

        # 检查同一实体在不同文档中的时间是否矛盾
        for aligned_entity in time_entities:
            if len(aligned_entity.mentions) < 2:
                continue

            # 按文档分组时间
            times_by_doc: Dict[str, Optional[str]] = {}
            parsed_times: Dict[str, Any] = {}

            for mention in aligned_entity.mentions:
                parsed = mention.entity.metadata.get("parsed")
                if parsed:
                    times_by_doc[mention.doc] = mention.value
                    parsed_times[mention.doc] = parsed

            if len(times_by_doc) < 2:
                continue

            # 检查时间悖论
            doc_list = list(times_by_doc.keys())
            for i in range(len(doc_list)):
                for j in range(i + 1, len(doc_list)):
                    doc_a, doc_b = doc_list[i], doc_list[j]
                    time_a = parsed_times.get(doc_a)
                    time_b = parsed_times.get(doc_b)

                    if not time_a or not time_b:
                        continue

                    # 同一事件的时间应该相近（允许time_window_days误差）
                    try:
                        delta = abs((time_a - time_b).days)
                        if delta > self.time_window_days:
                            # 时间差异过大，可能是矛盾
                            # 判断严重程度
                            severity = min(5, max(1, int(delta / 30) + 1))

                            contradiction = Contradiction(
                                type=ContradictionType.TIME,
                                severity=severity,
                                entity_ids=[aligned_entity.entity_id],
                                involved_docs=[doc_a, doc_b],
                                description=(
                                    f"同一事件「{aligned_entity.canonical_name}」在不同文档中时间差异较大："
                                    f"文档A({doc_a})为{times_by_doc[doc_a]}，"
                                    f"文档B({doc_b})为{times_by_doc[doc_b]}，"
                                    f"相差{delta}天"
                                ),
                                details={
                                    "times": times_by_doc,
                                    "days_apart": delta,
                                    "aligned_entity": aligned_entity.to_dict(),
                                },
                            )
                            contradictions.append(contradiction)
                    except (TypeError, AttributeError):
                        pass

        return contradictions

    def _detect_status_contradictions(
        self,
        alignment_result: AlignmentResult,
    ) -> List[Contradiction]:
        """
        检测状态矛盾

        逻辑：整改状态与完成时间矛盾（如状态为"已完成"但无完成时间，
              或完成时间早于当前时间但状态为"未完成"等）
        """
        contradictions: List[Contradiction] = []

        # 获取状态实体
        status_entities = alignment_result.get_by_type("status")
        # 获取时间实体
        time_entities = alignment_result.get_by_type("time")

        # 按文档聚合状态和时间
        status_by_doc: Dict[str, List[str]] = defaultdict(list)
        for aligned_entity in status_entities:
            for mention in aligned_entity.mentions:
                category = mention.entity.metadata.get("category", "未知")
                status_by_doc[mention.doc].append(category)

        # 检查同一实体在不同文档中的状态矛盾
        for aligned_entity in status_entities:
            if len(aligned_entity.mentions) < 2:
                continue

            statuses_by_doc: Dict[str, str] = {}
            for mention in aligned_entity.mentions:
                statuses_by_doc[mention.doc] = mention.value

            docs = list(statuses_by_doc.keys())
            if len(docs) < 2:
                continue

            # 检查状态不一致
            unique_statuses = set(statuses_by_doc.values())
            if len(unique_statuses) > 1:
                # 发现状态不一致
                severity = self._compute_status_severity(list(unique_statuses))

                contradiction = Contradiction(
                    type=ContradictionType.STATUS,
                    severity=severity,
                    entity_ids=[aligned_entity.entity_id],
                    involved_docs=docs,
                    description=self._build_status_description(aligned_entity, statuses_by_doc),
                    details={
                        "statuses": statuses_by_doc,
                        "aligned_entity": aligned_entity.to_dict(),
                    },
                )
                contradictions.append(contradiction)

        return contradictions

    def _detect_summary_contradictions(
        self,
        alignment_result: AlignmentResult,
    ) -> List[Contradiction]:
        """
        检测汇总矛盾

        逻辑：子项相加与汇总数不符（如科室总和与全院总数不符）
        此处简化检测：查找包含"合计"、"总计"、"汇总"等关键词的数值实体
        与其他明细数值进行比对
        """
        contradictions: List[Contradiction] = []

        # 获取所有数值实体
        numeric_entities = alignment_result.get_by_type("numeric")

        # 查找可能的汇总项（包含"合计"、"总计"等关键词）
        summary_entities: List[AlignedEntity] = []
        detail_entities: List[AlignedEntity] = []

        for aligned_entity in numeric_entities:
            canonical = aligned_entity.canonical_name.lower()
            if any(kw in canonical for kw in ["合计", "总计", "汇总", "总和", "总计"]):
                summary_entities.append(aligned_entity)
            else:
                detail_entities.append(aligned_entity)

        # 简单检测：同一文档中，汇总数值与明细之和不匹配
        # 这里的逻辑比较简化，实际需要更复杂的上下文分析
        for summary_entity in summary_entities:
            summary_mentions = summary_entity.mentions
            if not summary_mentions:
                continue

            summary_doc = summary_mentions[0].doc
            summary_value = summary_entity.mentions[0].entity.metadata.get("numeric_value")

            if summary_value is None:
                continue

            # 查找同一文档中的相关明细项
            related_details: List[AlignedEntity] = []
            for detail in detail_entities:
                for mention in detail.mentions:
                    if mention.doc == summary_doc:
                        related_details.append(detail)
                        break

            if len(related_details) >= 2:
                # 尝试计算明细之和
                detail_sum = 0.0
                valid_details = 0
                for detail in related_details:
                    for mention in detail.mentions:
                        if mention.doc == summary_doc:
                            val = mention.entity.metadata.get("numeric_value")
                            if val is not None:
                                detail_sum += val
                                valid_details += 1
                                break

                if valid_details >= 2:
                    # 检查汇总与明细之和的差异
                    if abs(summary_value - detail_sum) > 0.01 * max(abs(summary_value), 1):
                        severity = min(
                            5, max(1, int(abs(summary_value - detail_sum) / max(summary_value, 1) * 5))
                        )

                        contradiction = Contradiction(
                            type=ContradictionType.SUMMARY,
                            severity=severity,
                            entity_ids=[e.entity_id for e in [summary_entity] + related_details],
                            involved_docs=[summary_doc],
                            description=(
                                f"汇总矛盾：汇总值 {summary_value} 与明细之和 {detail_sum:.2f} 不符，"
                                f"差异 {abs(summary_value - detail_sum):.2f}"
                            ),
                            details={
                                "summary_value": summary_value,
                                "detail_sum": detail_sum,
                                "difference": abs(summary_value - detail_sum),
                                "summary_entity": summary_entity.to_dict(),
                                "detail_entities": [e.to_dict() for e in related_details],
                            },
                        )
                        contradictions.append(contradiction)

        return contradictions

    def _compute_numeric_severity(
        self, values: List[float], relative_diff: float
    ) -> int:
        """计算数值矛盾的严重程度"""
        if relative_diff > 0.5:
            return 5
        elif relative_diff > 0.2:
            return 4
        elif relative_diff > 0.1:
            return 3
        elif relative_diff > 0.05:
            return 2
        else:
            return 1

    def _compute_status_severity(self, statuses: List[str]) -> int:
        """计算状态矛盾的严重程度"""
        # 根据状态优先级判断冲突程度
        priorities = [self.status_priority.get(s, 0) for s in statuses]
        max_priority = max(priorities)
        min_priority = min(priorities)

        # 完成 vs 未完成 是最严重的
        if max_priority == 4 and min_priority < 4:
            return 5
        elif max_priority - min_priority >= 3:
            return 4
        elif max_priority - min_priority >= 2:
            return 3
        else:
            return 2

    def _build_numeric_description(
        self,
        aligned_entity: AlignedEntity,
        value_pairs: List[Tuple[str, Tuple[str, float]]],
    ) -> str:
        """构建数值矛盾描述"""
        indicator_name = aligned_entity.canonical_name
        doc_values = {doc: f"{v[0]}={v[1]}" for doc, v in value_pairs}

        parts = []
        for doc, val_str in doc_values.items():
            parts.append(f"{doc}: {val_str}")

        return (
            f"数值矛盾：指标「{indicator_name}」在不同文档中数值不一致。"
            f"{' '.join(parts)}"
        )

    def _build_status_description(
        self,
        aligned_entity: AlignedEntity,
        statuses_by_doc: Dict[str, str],
    ) -> str:
        """构建状态矛盾描述"""
        entity_name = aligned_entity.canonical_name
        parts = [f"{doc}: {status}" for doc, status in statuses_by_doc.items()]

        return (
            f"状态矛盾：实体「{entity_name}」在不同文档中状态不一致。"
            f"{' '.join(parts)}"
        )


def detect_rule_contradictions(
    alignment_result: AlignmentResult,
    numeric_tolerance: float = 0.01,
    time_window_days: int = 1,
) -> ContradictionResult:
    """
    便捷函数：规则型矛盾检测

    Args:
        alignment_result: 跨文档对齐结果
        numeric_tolerance: 数值比较容差
        time_window_days: 时间窗口天数

    Returns:
        ContradictionResult: 包含所有检测到的矛盾
    """
    engine = RuleContradictionEngine(
        numeric_tolerance=numeric_tolerance,
        time_window_days=time_window_days,
    )
    return engine.detect(alignment_result)


# =============================================================================
# 整改建议生成器（LLM 辅助）
# =============================================================================


class RemediationSuggestionClient:
    """LLM 整改建议生成客户端"""

    def __init__(
        self,
        provider: LLMProvider = "mock",
        model: str = "",
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
    ):
        self.provider = provider
        self.model = model
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("OPENAI_API_KEY", "")
        self.base_url = base_url or os.environ.get("OPENAI_BASE_URL", "")
        self.ollama_host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
        self.ollama_model = model or os.environ.get("OLLAMA_MODEL", "llama3")

    def generate(self, prompt: str, max_tokens: int = 512) -> str:
        """调用 LLM 生成整改建议"""
        if self.provider == "anthropic":
            return self._call_anthropic(prompt, max_tokens)
        elif self.provider == "openai":
            return self._call_openai(prompt, max_tokens)
        elif self.provider == "ollama":
            return self._call_ollama(prompt, max_tokens)
        else:
            return self._call_mock(prompt, max_tokens)

    def _call_anthropic(self, prompt: str, max_tokens: int) -> str:
        """调用 Anthropic Claude API"""
        try:
            import anthropic
        except ImportError:
            return self._call_anthropic_http(prompt, max_tokens)

        client = anthropic.Anthropic(api_key=self.api_key)
        response = client.messages.create(
            model=self.model or "claude-3-5-sonnet-20241022",
            max_tokens=max_tokens,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.content[0].text

    def _call_anthropic_http(self, prompt: str, max_tokens: int) -> str:
        """通过 HTTP 调用 Anthropic API"""
        import urllib.request
        import urllib.error

        if not self.api_key:
            raise ValueError("ANTHROPIC_API_KEY 未设置")

        url = "https://api.anthropic.com/v1/messages"
        payload = {
            "model": self.model or "claude-3-5-sonnet-20241022",
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }

        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                return result["content"][0]["text"]
        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8")
            raise RuntimeError(f"Anthropic API 错误 {e.code}: {error_body}")

    def _call_openai(self, prompt: str, max_tokens: int) -> str:
        """调用 OpenAI Chat Completions API"""
        try:
            from openai import OpenAI
        except ImportError:
            return self._call_openai_http(prompt, max_tokens)

        client = OpenAI(api_key=self.api_key, base_url=self.base_url or None)
        response = client.chat.completions.create(
            model=self.model or "gpt-4o",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=max_tokens,
        )
        return response.choices[0].message.content or ""

    def _call_openai_http(self, prompt: str, max_tokens: int) -> str:
        """通过 HTTP 调用 OpenAI API"""
        import urllib.request
        import urllib.error

        api_key = self.api_key or os.environ.get("OPENAI_API_KEY", "")
        base_url = self.base_url or "https://api.openai.com/v1"

        if not api_key:
            raise ValueError("OPENAI_API_KEY 未设置")

        url = f"{base_url.rstrip('/')}/chat/completions"
        payload = {
            "model": self.model or "gpt-4o",
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
        }

        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Authorization": f"Bearer {api_key}",
                "content-type": "application/json",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                return result["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8")
            raise RuntimeError(f"OpenAI API 错误 {e.code}: {error_body}")

    def _call_ollama(self, prompt: str, max_tokens: int) -> str:
        """调用 Ollama 本地模型 API"""
        import urllib.request
        import urllib.error

        url = f"{self.ollama_host.rstrip('/')}/api/chat"
        payload = {
            "model": self.ollama_model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
        }

        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"content-type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                return result["message"]["content"]
        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8")
            raise RuntimeError(f"Ollama API 错误 {e.code}: {error_body}")
        except urllib.error.URLError as e:
            raise RuntimeError(f"Ollama 连接失败，请确保 Ollama 服务正在运行: {e}")

    def _call_mock(self, prompt: str, max_tokens: int) -> str:
        """Mock 模式：返回预设整改建议"""
        logger.info("整改建议生成使用 mock 模式")
        return "【Mock 模式】请核实相关文档内容，如有疑问请咨询医务科或相关部门。"


def _build_suggestion_prompt(
    contradiction_type: str,
    description: str,
    involved_docs: List[str],
    severity: int,
) -> str:
    """
    构建整改建议 prompt

    Args:
        contradiction_type: 矛盾类型
        description: 矛盾描述
        involved_docs: 涉及文档列表
        severity: 严重程度 1-5

    Returns:
        构造的 prompt 字符串
    """
    # 矛盾类型中文映射
    type_labels = {
        "numeric": "数值矛盾",
        "time": "时间矛盾",
        "status": "状态矛盾",
        "summary": "汇总矛盾",
        "semantic": "语义矛盾",
        "inference": "推断矛盾",
        "context": "上下文矛盾",
        "implication": "隐含矛盾",
    }
    type_label = type_labels.get(contradiction_type, contradiction_type)

    # 严重程度中文映射
    severity_labels = {
        1: "轻微",
        2: "较小",
        3: "中等",
        4: "较严重",
        5: "非常严重",
    }
    severity_label = severity_labels.get(severity, str(severity))

    # 文档名称（简化路径）
    doc_names = [d.split("/")[-1] if "/" in d else d for d in involved_docs]
    docs_str = "、".join(doc_names) if doc_names else "未知文档"

    prompt = f"""你是一位医院等级评审材料审核专家。请根据以下矛盾信息，生成简洁、实用的中文整改建议。

## 矛盾信息

- **矛盾类型**: {type_label}
- **严重程度**: {severity_label}（{severity}/5）
- **涉及文档**: {docs_str}
- **矛盾描述**: {description}

## 整改建议要求

1. 建议应简洁明了，便于科室直接执行
2. 建议应针对具体矛盾，避免泛泛而谈
3. 格式：「请核对 X 文档中的 XX 内容，与 Y 文档保持一致」
4. 如涉及数值矛盾，应指出需要核对的具体数值
5. 如涉及状态矛盾，应建议以哪个文档为准
6. 最多 2 句话，30 字以内

## 输出格式

请直接输出整改建议，不要包含任何解释或其他内容。例如：
- 「请核对自查报告中"已完成整改"状态，与整改台账记录保持一致」
- 「请核实外科自查报告中手术感染率(0.8%)，与质控系统数据(0.5%)的差异原因」

整改建议："""
    return prompt


def generate_remediation_suggestion(
    contradiction_type: str,
    description: str,
    involved_docs: List[str],
    severity: int,
    provider: LLMProvider = "mock",
    model: str = "",
    api_key: Optional[str] = None,
) -> str:
    """
    为单条矛盾生成整改建议（LLM 辅助）

    Args:
        contradiction_type: 矛盾类型
        description: 矛盾描述
        involved_docs: 涉及文档列表
        severity: 严重程度 1-5
        provider: LLM 提供商
        model: 模型名称
        api_key: API Key

    Returns:
        整改建议字符串
    """
    # 构建 prompt
    prompt = _build_suggestion_prompt(
        contradiction_type, description, involved_docs, severity
    )

    # 创建客户端并生成
    client = RemediationSuggestionClient(
        provider=provider,
        model=model,
        api_key=api_key,
    )

    try:
        suggestion = client.generate(prompt, max_tokens=256)
        # 清理输出（去除引号和空白）
        suggestion = suggestion.strip().strip('"').strip("'")
        return suggestion
    except Exception as e:
        logger.warning(f"整改建议生成失败: {e}")
        return f"请核实相关文档内容，确保信息一致"


def add_suggestions_to_contradictions(
    contradictions: List["MergedContradiction"],
    provider: LLMProvider = "mock",
    model: str = "",
    api_key: Optional[str] = None,
) -> None:
    """
    为矛盾列表批量添加整改建议

    Args:
        contradictions: 矛盾列表（MergedContradiction）
        provider: LLM 提供商
        model: 模型名称
        api_key: API Key
    """
    from .contradiction_merger import MergedContradiction

    for contradiction in contradictions:
        if isinstance(contradiction, MergedContradiction):
            suggestion = generate_remediation_suggestion(
                contradiction_type=contradiction.type,
                description=contradiction.description,
                involved_docs=contradiction.involved_docs,
                severity=contradiction.severity,
                provider=provider,
                model=model,
                api_key=api_key,
            )
            contradiction.suggestion = suggestion


def auto_detect_suggestion_provider() -> LLMProvider:
    """
    自动检测应使用的 LLM 提供商用于整改建议生成。

    Returns:
        LLMProvider: 检测到的提供商
    """
    if os.environ.get("USE_OLLAMA", "").lower() in ("true", "1", "yes"):
        return "ollama"
    if os.environ.get("ANTHROPIC_API_KEY", "").startswith("sk-"):
        return "anthropic"
    if os.environ.get("OPENAI_API_KEY", "").startswith("sk-"):
        return "openai"
    return "mock"
