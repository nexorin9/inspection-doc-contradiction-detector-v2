"""
LLM 语义矛盾检测引擎

基于 LLM 的语义矛盾检测：将跨文档实体对以 prompt 输入 LLM，
生成矛盾描述和置信度。支持 Anthropic/OpenAI API 及 mock 模式。
"""

import json
import logging
import os
import re
import sys
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Literal
from pathlib import Path

from .entity_aligner import AlignmentResult, AlignedEntity, EntityMention
from .rule_contradiction_engine import ContradictionType

logger = logging.getLogger(__name__)


# LLM 提供商类型
LLMProvider = Literal["anthropic", "openai", "ollama", "mock"]


@dataclass
class LLMContradiction:
    """LLM 检测到的矛盾"""
    type: str           # 矛盾类型，如 "semantic", "inference", "context"
    entities: List[str]  # 涉及的实体 ID 列表
    description: str    # 矛盾描述
    confidence: float   # 置信度 0-1
    reasoning: str = ""  # LLM 推理过程
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "type": self.type,
            "entities": self.entities,
            "description": self.description,
            "confidence": self.confidence,
            "reasoning": self.reasoning,
            "details": self.details,
        }


@dataclass
class LLMContradictionResult:
    """LLM 矛盾检测结果"""
    llm_contradictions: List[LLMContradiction] = field(default_factory=list)
    provider: str = "mock"
    model: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "llm_contradictions": [c.to_dict() for c in self.llm_contradictions],
            "provider": self.provider,
            "model": self.model,
            "metadata": self.metadata,
        }

    def get_high_confidence(self, threshold: float = 0.7) -> List[LLMContradiction]:
        """获取高置信度矛盾"""
        return [c for c in self.llm_contradictions if c.confidence >= threshold]


class LLMClient:
    """LLM API 客户端封装"""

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
        # Ollama 专用配置
        self.ollama_host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
        self.ollama_model = model or os.environ.get("OLLAMA_MODEL", "llama3")

    def complete(self, prompt: str, max_tokens: int = 2048) -> str:
        """
        调用 LLM 生成回复

        Args:
            prompt: 输入提示词
            max_tokens: 最大生成本 token 数

        Returns:
            LLM 原始文本回复
        """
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
            logger.warning("anthropic SDK 未安装，尝试使用 HTTP 调用")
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
            logger.warning("openai SDK 未安装，尝试使用 HTTP 调用")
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
        except (KeyError, json.JSONDecodeError) as e:
            raise RuntimeError(f"Ollama 响应解析失败: {e}")

    def _call_mock(self, prompt: str, max_tokens: int) -> str:
        """Mock 模式：返回预设矛盾，用于无 API Key 本地测试"""
        logger.info("LLM 调用使用 mock 模式（无 API Key）")
        return json.dumps({
            "contradictions": [
                {
                    "type": "semantic",
                    "entities": ["MOCK_001"],
                    "description": "【Mock 模式】LLM 未真实调用，此矛盾为预设示例。真实场景中此处会分析跨文档语义矛盾。",
                    "confidence": 0.75,
                    "reasoning": "Mock 模式下跳过真实 LLM 调用，仅返回占位结果。",
                }
            ],
            "warning": "此结果为 mock 模式输出，未调用真实 LLM API",
        })


class LLMContradictionEngine:
    """
    LLM 语义矛盾检测引擎

    功能：
    1. 将跨文档对齐实体构造成 prompt
    2. 调用 LLM 检测语义矛盾
    3. 解析 LLM 输出，提取矛盾列表
    4. 支持 mock 模式（无 API Key 时）
    """

    # 矛盾类型分类
    CONTRADICTION_TYPES = [
        ("semantic", "语义矛盾：同一实体在不同文档中描述语义不一致"),
        ("inference", "推断矛盾：从上下文推断出的状态与实际描述矛盾"),
        ("context", "上下文矛盾：时间/地点/人物等上下文信息相互矛盾"),
        ("implication", "蕴含矛盾：文档A的描述隐含某一事实，与文档B直接描述矛盾"),
    ]

    def __init__(
        self,
        provider: LLMProvider = "mock",
        model: str = "",
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 2048,
    ):
        """
        初始化 LLM 矛盾检测引擎

        Args:
            provider: LLM 提供商 ("anthropic", "openai", "ollama", "mock")
            model: 模型名称（为空则使用默认模型）
            api_key: API Key（为空从环境变量读取）
            base_url: API base URL（仅 OpenAI 兼容）
            temperature: 生成温度（0-1，越低越确定性）
            max_tokens: 最大生成长度
        """
        self.provider = provider
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.llm_client = LLMClient(
            provider=provider,
            model=model,
            api_key=api_key,
            base_url=base_url,
        )
        # Ollama 专用配置
        self.ollama_host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
        self.ollama_model = model or os.environ.get("OLLAMA_MODEL", "llama3")
        if provider == "ollama":
            self.llm_client.ollama_host = self.ollama_host
            self.llm_client.ollama_model = self.ollama_model

    def detect(self, alignment_result: AlignmentResult) -> LLMContradictionResult:
        """
        使用 LLM 检测语义矛盾

        Args:
            alignment_result: 跨文档对齐结果

        Returns:
            LLMContradictionResult: 包含 LLM 检测到的矛盾
        """
        if not alignment_result.aligned_entities:
            logger.warning("对齐结果为空，跳过 LLM 矛盾检测")
            return LLMContradictionResult(
                llm_contradictions=[],
                provider=self.provider,
                model=self.model,
                metadata={"skipped_reason": "empty_alignment"},
            )

        # 构建 prompt
        prompt = self._build_prompt(alignment_result)

        # 调用 LLM
        try:
            raw_response = self.llm_client.complete(prompt, self.max_tokens)
        except Exception as e:
            logger.error(f"LLM 调用失败: {e}")
            return LLMContradictionResult(
                llm_contradictions=[],
                provider=self.provider,
                model=self.model,
                metadata={"error": str(e), "skipped_reason": "llm_call_failed"},
            )

        # 解析输出
        contradictions = self._parse_response(raw_response, alignment_result)

        result = LLMContradictionResult(
            llm_contradictions=contradictions,
            provider=self.provider,
            model=self.model,
            metadata={
                "total_entities_analyzed": len(alignment_result.aligned_entities),
                "contradictions_found": len(contradictions),
            },
        )

        logger.info(
            f"LLM 矛盾检测完成: 检测到 {len(contradictions)} 个语义矛盾 "
            f"(provider={self.provider}, model={self.model})"
        )

        return result

    def _build_prompt(self, alignment_result: AlignmentResult) -> str:
        """构建矛盾检测 prompt"""
        # 准备实体信息摘要
        entity_summaries = []
        for aligned_entity in alignment_result.aligned_entities:
            if len(aligned_entity.mentions) < 2:
                continue  # 只分析跨文档实体

            mentions_summary = []
            for mention in aligned_entity.mentions:
                mentions_summary.append(
                    f"  - 文档「{mention.doc}」位置{mention.location}: \"{mention.value}\""
                )

            entity_summaries.append(
                f"实体 ID: {aligned_entity.entity_id}\n"
                f"  类型: {aligned_entity.entity_type}\n"
                f"  标准名: {aligned_entity.canonical_name}\n"
                + "\n".join(mentions_summary)
            )

        if not entity_summaries:
            entity_summaries.append("(无跨文档实体可用于矛盾检测)")

        # 矛盾类型说明
        type_descriptions = "\n".join(
            f"- {ctype}: {desc}" for ctype, desc in self.CONTRADICTION_TYPES
        )

        # 构建完整 prompt
        prompt = f"""你是一位医院等级评审材料审核专家。你的任务是分析以下跨文档实体信息，检测其中可能存在的语义矛盾。

## 跨文档实体信息

{chr(10).join(entity_summaries)}

## 矛盾类型定义

{type_descriptions}

## 检测要求

1. 仔细分析每个跨文档实体的不同表述
2. 判断是否存在语义不一致、推断矛盾或上下文矛盾
3. 仅报告**高置信度**的矛盾（置信度 >= 0.6）
4. 不要报告纯粹的数值差异（数值矛盾由规则引擎检测）

## 输出格式（必须为有效 JSON）

请严格按以下 JSON 格式输出，不要包含任何其他文字：

{{
  "contradictions": [
    {{
      "type": "矛盾类型（选自上述类型之一）",
      "entities": ["涉及的实体ID列表"],
      "description": "矛盾的中文描述（清晰说明哪个实体在哪些文档中存在何种矛盾）",
      "confidence": 0.0-1.0之间的置信度数值,
      "reasoning": "你的推理过程（50字以内）"
    }}
  ]
}}

如果没有发现矛盾，请返回空的 contradictions 数组。
"""
        return prompt

    def _parse_response(
        self,
        raw_response: str,
        alignment_result: AlignmentResult,
    ) -> List[LLMContradiction]:
        """解析 LLM 输出，提取矛盾列表"""
        contradictions: List[LLMContradiction] = []

        # 尝试提取 JSON
        json_text = self._extract_json(raw_response)

        if not json_text:
            logger.warning(f"无法从 LLM 输出中提取 JSON: {raw_response[:200]}...")
            return contradictions

        try:
            data = json.loads(json_text)
        except json.JSONDecodeError as e:
            logger.warning(f"JSON 解析失败: {e}, 原始响应: {raw_response[:200]}...")
            return contradictions

        # 解析矛盾列表
        raw_contradictions = data.get("contradictions", [])
        if not isinstance(raw_contradictions, list):
            logger.warning(f"contradictions 字段应为列表，实际为 {type(raw_contradictions)}")
            return contradictions

        for item in raw_contradictions:
            try:
                ctype = item.get("type", "semantic")
                entities = item.get("entities", [])
                description = item.get("description", "")
                confidence = float(item.get("confidence", 0.5))
                reasoning = item.get("reasoning", "")

                # 置信度边界裁剪
                confidence = max(0.0, min(1.0, confidence))

                # 过滤低置信度
                if confidence < 0.6:
                    continue

                contradiction = LLMContradiction(
                    type=ctype,
                    entities=entities,
                    description=description,
                    confidence=confidence,
                    reasoning=reasoning,
                    details={
                        "raw_item": item,
                    },
                )
                contradictions.append(contradiction)

            except (ValueError, TypeError) as e:
                logger.warning(f"解析矛盾条目失败: {e}, item: {item}")
                continue

        return contradictions

    def _extract_json(self, text: str) -> Optional[str]:
        """从 LLM 输出中提取 JSON 字符串"""
        # 优先尝试 markdown 代码块
        code_block_match = re.search(
            r"```(?:json)?\s*\n?(.*?)\n?```",
            text,
            re.DOTALL | re.IGNORECASE,
        )
        if code_block_match:
            return code_block_match.group(1).strip()

        # 尝试直接解析（查找 JSON 对象）
        json_match = re.search(
            r"\{[\s\S]*\}",
            text,
        )
        if json_match:
            candidate = json_match.group(0)
            # 验证是否是有效 JSON
            try:
                json.loads(candidate)
                return candidate
            except json.JSONDecodeError:
                pass

        return None


def detect_llm_contradictions(
    alignment_result: AlignmentResult,
    provider: LLMProvider = "mock",
    model: str = "",
    api_key: Optional[str] = None,
) -> LLMContradictionResult:
    """
    便捷函数：LLM 语义矛盾检测

    Args:
        alignment_result: 跨文档对齐结果
        provider: LLM 提供商
        model: 模型名称
        api_key: API Key

    Returns:
        LLMContradictionResult: LLM 检测结果
    """
    engine = LLMContradictionEngine(
        provider=provider,
        model=model,
        api_key=api_key,
    )
    return engine.detect(alignment_result)


def auto_detect_provider() -> LLMProvider:
    """
    自动检测应使用的 LLM 提供商。

    优先级：USE_OLLAMA=true > ANTHROPIC_API_KEY > OPENAI_API_KEY > mock

    Returns:
        LLMProvider: 检测到的提供商
    """
    # 强制使用 Ollama
    if os.environ.get("USE_OLLAMA", "").lower() in ("true", "1", "yes"):
        return "ollama"

    # 检查 API Key
    if os.environ.get("ANTHROPIC_API_KEY", "").startswith("sk-"):
        return "anthropic"
    if os.environ.get("OPENAI_API_KEY", "").startswith("sk-"):
        return "openai"

    # 默认 mock
    return "mock"


def create_engine_from_env() -> LLMContradictionEngine:
    """
    根据环境变量自动创建 LLM 矛盾检测引擎。

    Returns:
        LLMContradictionEngine: 配置好的引擎实例
    """
    provider = auto_detect_provider()
    model = ""

    if provider == "ollama":
        model = os.environ.get("OLLAMA_MODEL", "llama3")
    elif provider == "anthropic":
        model = os.environ.get("LLM_MODEL", "claude-3-5-sonnet-20241022")
    elif provider == "openai":
        model = os.environ.get("LLM_MODEL", "gpt-4o")

    return LLMContradictionEngine(
        provider=provider,
        model=model,
    )
