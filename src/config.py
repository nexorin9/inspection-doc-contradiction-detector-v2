"""
配置管理模块

统一管理应用程序的配置，支持：
- 从 config.yaml 加载配置
- 配置验证
- 类型安全的配置访问
- 默认值和配置合并
"""

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import yaml

logger = logging.getLogger(__name__)


# 默认配置文件名
DEFAULT_CONFIG_FILE = "config.yaml"


@dataclass
class PriorityTypeWeights:
    """矛盾类型权重配置"""
    numeric: float = 2.0
    time: float = 1.5
    status: float = 2.5
    summary: float = 1.2
    semantic: float = 1.8
    inference: float = 1.6
    context: float = 1.4
    implication: float = 1.7
    factual: float = 2.2
    temporal: float = 1.5

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "PriorityTypeWeights":
        if not data:
            return cls()
        return cls(
            numeric=data.get("numeric", 2.0),
            time=data.get("time", 1.5),
            status=data.get("status", 2.5),
            summary=data.get("summary", 1.2),
            semantic=data.get("semantic", 1.8),
            inference=data.get("inference", 1.6),
            context=data.get("context", 1.4),
            implication=data.get("implication", 1.7),
            factual=data.get("factual", 2.2),
            temporal=data.get("temporal", 1.5),
        )


@dataclass
class PriorityConfig:
    """优先级配置"""
    type_weights: PriorityTypeWeights = field(default_factory=PriorityTypeWeights)
    severity_base: Dict[int, int] = field(default_factory=lambda: {
        1: 10, 2: 25, 3: 40, 4: 60, 5: 80
    })
    doc_count_weights: Dict[int, float] = field(default_factory=lambda: {
        1: 1.0, 2: 1.3, 3: 1.6, 4: 2.0, 5: 2.5
    })
    source_weights: Dict[str, float] = field(default_factory=lambda: {
        "rule": 1.0, "llm": 0.8, "both": 1.2
    })

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "PriorityConfig":
        if not data:
            return cls()
        type_weights = PriorityTypeWeights.from_dict(data.get("type_weights"))
        severity_base = data.get("severity_base", {1: 10, 2: 25, 3: 40, 4: 60, 5: 80})
        doc_count_weights = data.get("doc_count_weights", {1: 1.0, 2: 1.3, 3: 1.6, 4: 2.0, 5: 2.5})
        source_weights = data.get("source_weights", {"rule": 1.0, "llm": 0.8, "both": 1.2})
        return cls(
            type_weights=type_weights,
            severity_base=severity_base,
            doc_count_weights=doc_count_weights,
            source_weights=source_weights,
        )


@dataclass
class RuleDetectionConfig:
    """规则矛盾检测配置"""
    numeric_tolerance: float = 0.01
    time_tolerance_hours: int = 24
    require_multi_doc: bool = True

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "RuleDetectionConfig":
        if not data:
            return cls()
        return cls(
            numeric_tolerance=data.get("numeric_tolerance", 0.01),
            time_tolerance_hours=data.get("time_tolerance_hours", 24),
            require_multi_doc=data.get("require_multi_doc", True),
        )


@dataclass
class LLMDetectionConfig:
    """LLM 矛盾检测配置"""
    enabled: bool = True
    provider: str = "anthropic"
    model: str = "claude-3-sonnet-20240229"
    temperature: float = 0.3
    max_tokens: int = 2048
    mock_mode: bool = True

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "LLMDetectionConfig":
        if not data:
            return cls()
        return cls(
            enabled=data.get("enabled", True),
            provider=data.get("provider", "anthropic"),
            model=data.get("model", "claude-3-sonnet-20240229"),
            temperature=data.get("temperature", 0.3),
            max_tokens=data.get("max_tokens", 2048),
            mock_mode=data.get("mock_mode", True),
        )


@dataclass
class ContradictionDetectionConfig:
    """矛盾检测配置"""
    rule: RuleDetectionConfig = field(default_factory=RuleDetectionConfig)
    llm: LLMDetectionConfig = field(default_factory=LLMDetectionConfig)

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "ContradictionDetectionConfig":
        if not data:
            return cls()
        rule = RuleDetectionConfig.from_dict(data.get("rule"))
        llm = LLMDetectionConfig.from_dict(data.get("llm"))
        return cls(rule=rule, llm=llm)


@dataclass
class OCRConfig:
    """OCR 配置"""
    language: str = "chs"
    use_angle_cls: bool = True
    use_text_detection: bool = True
    table_structure: bool = True
    batch_mode: bool = False

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "OCRConfig":
        if not data:
            return cls()
        return cls(
            language=data.get("language", "chs"),
            use_angle_cls=data.get("use_angle_cls", True),
            use_text_detection=data.get("use_text_detection", True),
            table_structure=data.get("table_structure", True),
            batch_mode=data.get("batch_mode", False),
        )


@dataclass
class EntityExtractionConfig:
    """实体提取配置"""
    department: Dict[str, bool] = field(default_factory=lambda: {
        "use_dict": True, "use_regex": True, "fuzzy_match": True
    })
    time: Dict[str, bool] = field(default_factory=lambda: {
        "use_dateutil": True, "use_regex": True
    })
    numeric: Dict[str, Any] = field(default_factory=lambda: {
        "use_regex": True,
        "patterns": ["\\d+\\.\\d+%", "\\d+\\.\\d+万元", "\\d+\\.\\d+床"]
    })

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "EntityExtractionConfig":
        if not data:
            return cls()
        department = data.get("department", {"use_dict": True, "use_regex": True, "fuzzy_match": True})
        time_cfg = data.get("time", {"use_dateutil": True, "use_regex": True})
        numeric = data.get("numeric", {"use_regex": True, "patterns": ["\\d+\\.\\d+%", "\\d+\\.\\d+万元", "\\d+\\.\\d+床"]})
        return cls(
            department=department,
            time=time_cfg,
            numeric=numeric,
        )


@dataclass
class ReportMarkdownConfig:
    """Markdown 报告配置"""
    include_summary: bool = True
    include_details: bool = True
    include_suggestions: bool = True

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "ReportMarkdownConfig":
        if not data:
            return cls()
        return cls(
            include_summary=data.get("include_summary", True),
            include_details=data.get("include_details", True),
            include_suggestions=data.get("include_suggestions", True),
        )


@dataclass
class ReportHTMLConfig:
    """HTML 报告配置"""
    theme: str = "light"
    include_charts: bool = True
    chart_library: str = "chart.js"

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "ReportHTMLConfig":
        if not data:
            return cls()
        return cls(
            theme=data.get("theme", "light"),
            include_charts=data.get("include_charts", True),
            chart_library=data.get("chart_library", "chart.js"),
        )


@dataclass
class ReportJSONConfig:
    """JSON 报告配置"""
    pretty_print: bool = True
    include_metadata: bool = True

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "ReportJSONConfig":
        if not data:
            return cls()
        return cls(
            pretty_print=data.get("pretty_print", True),
            include_metadata=data.get("include_metadata", True),
        )


@dataclass
class ReportConfig:
    """报告配置"""
    markdown: ReportMarkdownConfig = field(default_factory=ReportMarkdownConfig)
    html: ReportHTMLConfig = field(default_factory=ReportHTMLConfig)
    json: ReportJSONConfig = field(default_factory=ReportJSONConfig)

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "ReportConfig":
        if not data:
            return cls()
        markdown = ReportMarkdownConfig.from_dict(data.get("markdown"))
        html = ReportHTMLConfig.from_dict(data.get("html"))
        json_cfg = ReportJSONConfig.from_dict(data.get("json"))
        return cls(markdown=markdown, html=html, json=json_cfg)


@dataclass
class LoggingConfig:
    """日志配置"""
    level: str = "INFO"
    console: bool = True
    file: bool = True
    file_path: str = "data/logs/"
    max_bytes: int = 10485760
    backup_count: int = 5

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "LoggingConfig":
        if not data:
            return cls()
        return cls(
            level=data.get("level", "INFO"),
            console=data.get("console", True),
            file=data.get("file", True),
            file_path=data.get("file_path", "data/logs/"),
            max_bytes=data.get("max_bytes", 10485760),
            backup_count=data.get("backup_count", 5),
        )


@dataclass
class CredibilityConfig:
    """可信度评分配置"""
    contradiction_penalty: Dict[str, int] = field(default_factory=lambda: {
        "severity_1": 2, "severity_2": 5, "severity_3": 10,
        "severity_4": 20, "severity_5": 40
    })
    missing_field_penalty: int = 5
    thresholds: Dict[str, int] = field(default_factory=lambda: {
        "excellent": 90, "good": 75, "suspicious": 60, "dangerous": 0
    })

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "CredibilityConfig":
        if not data:
            return cls()
        penalty = data.get("contradiction_penalty", {
            "severity_1": 2, "severity_2": 5, "severity_3": 10,
            "severity_4": 20, "severity_5": 40
        })
        thresholds = data.get("thresholds", {"excellent": 90, "good": 75, "suspicious": 60, "dangerous": 0})
        return cls(
            contradiction_penalty=penalty,
            missing_field_penalty=data.get("missing_field_penalty", 5),
            thresholds=thresholds,
        )


@dataclass
class RequiredDocument:
    """必含文档定义"""
    name: str = ""
    patterns: List[str] = field(default_factory=list)
    required: bool = True
    category: str = "general"

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "RequiredDocument":
        if not data:
            return cls()
        return cls(
            name=data.get("name", ""),
            patterns=data.get("patterns", []),
            required=data.get("required", True),
            category=data.get("category", "general"),
        )


@dataclass
class IntegrityCheckConfig:
    """材料完整性检查配置"""
    required_documents: List[RequiredDocument] = field(default_factory=list)
    missing_document_penalty: int = 10
    apply_to_credibility: bool = True

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "IntegrityCheckConfig":
        if not data:
            return cls()
        required_docs = [
            RequiredDocument.from_dict(doc) for doc in data.get("required_documents", [])
        ]
        return cls(
            required_documents=required_docs,
            missing_document_penalty=data.get("missing_document_penalty", 10),
            apply_to_credibility=data.get("apply_to_credibility", True),
        )


@dataclass
class Config:
    """
    统一配置类

    包含应用程序的所有配置项，支持从 config.yaml 加载。
    """
    priority: PriorityConfig = field(default_factory=PriorityConfig)
    contradiction_detection: ContradictionDetectionConfig = field(default_factory=ContradictionDetectionConfig)
    ocr: OCRConfig = field(default_factory=OCRConfig)
    entity_extraction: EntityExtractionConfig = field(default_factory=EntityExtractionConfig)
    report: ReportConfig = field(default_factory=ReportConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    credibility: CredibilityConfig = field(default_factory=CredibilityConfig)
    integrity_check: IntegrityCheckConfig = field(default_factory=IntegrityCheckConfig)

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "Config":
        if not data:
            return cls()
        return cls(
            priority=PriorityConfig.from_dict(data.get("priority")),
            contradiction_detection=ContradictionDetectionConfig.from_dict(data.get("contradiction_detection")),
            ocr=OCRConfig.from_dict(data.get("ocr")),
            entity_extraction=EntityExtractionConfig.from_dict(data.get("entity_extraction")),
            report=ReportConfig.from_dict(data.get("report")),
            logging=LoggingConfig.from_dict(data.get("logging")),
            credibility=CredibilityConfig.from_dict(data.get("credibility")),
            integrity_check=IntegrityCheckConfig.from_dict(data.get("integrity_check")),
        )

    def to_dict(self) -> Dict[str, Any]:
        """将配置转换为字典"""
        return {
            "priority": {
                "type_weights": {
                    "numeric": self.priority.type_weights.numeric,
                    "time": self.priority.type_weights.time,
                    "status": self.priority.type_weights.status,
                    "summary": self.priority.type_weights.summary,
                    "semantic": self.priority.type_weights.semantic,
                    "inference": self.priority.type_weights.inference,
                    "context": self.priority.type_weights.context,
                    "implication": self.priority.type_weights.implication,
                    "factual": self.priority.type_weights.factual,
                    "temporal": self.priority.type_weights.temporal,
                },
                "severity_base": self.priority.severity_base,
                "doc_count_weights": self.priority.doc_count_weights,
                "source_weights": self.priority.source_weights,
            },
            "contradiction_detection": {
                "rule": {
                    "numeric_tolerance": self.contradiction_detection.rule.numeric_tolerance,
                    "time_tolerance_hours": self.contradiction_detection.rule.time_tolerance_hours,
                    "require_multi_doc": self.contradiction_detection.rule.require_multi_doc,
                },
                "llm": {
                    "enabled": self.contradiction_detection.llm.enabled,
                    "provider": self.contradiction_detection.llm.provider,
                    "model": self.contradiction_detection.llm.model,
                    "temperature": self.contradiction_detection.llm.temperature,
                    "max_tokens": self.contradiction_detection.llm.max_tokens,
                    "mock_mode": self.contradiction_detection.llm.mock_mode,
                },
            },
            "ocr": {
                "language": self.ocr.language,
                "use_angle_cls": self.ocr.use_angle_cls,
                "use_text_detection": self.ocr.use_text_detection,
                "table_structure": self.ocr.table_structure,
                "batch_mode": self.ocr.batch_mode,
            },
            "entity_extraction": {
                "department": self.entity_extraction.department,
                "time": self.entity_extraction.time,
                "numeric": self.entity_extraction.numeric,
            },
            "report": {
                "markdown": {
                    "include_summary": self.report.markdown.include_summary,
                    "include_details": self.report.markdown.include_details,
                    "include_suggestions": self.report.markdown.include_suggestions,
                },
                "html": {
                    "theme": self.report.html.theme,
                    "include_charts": self.report.html.include_charts,
                    "chart_library": self.report.html.chart_library,
                },
                "json": {
                    "pretty_print": self.report.json.pretty_print,
                    "include_metadata": self.report.json.include_metadata,
                },
            },
            "logging": {
                "level": self.logging.level,
                "console": self.logging.console,
                "file": self.logging.file,
                "file_path": self.logging.file_path,
                "max_bytes": self.logging.max_bytes,
                "backup_count": self.logging.backup_count,
            },
            "credibility": {
                "contradiction_penalty": self.credibility.contradiction_penalty,
                "missing_field_penalty": self.credibility.missing_field_penalty,
                "thresholds": self.credibility.thresholds,
            },
            "integrity_check": {
                "required_documents": [
                    {
                        "name": doc.name,
                        "patterns": doc.patterns,
                        "required": doc.required,
                        "category": doc.category,
                    }
                    for doc in self.integrity_check.required_documents
                ],
                "missing_document_penalty": self.integrity_check.missing_document_penalty,
                "apply_to_credibility": self.integrity_check.apply_to_credibility,
            },
        }


class ConfigValidationError(Exception):
    """配置验证错误"""
    pass


def validate_config(config: Config) -> List[str]:
    """
    验证配置的有效性

    Args:
        config: 配置对象

    Returns:
        验证错误列表（空列表表示验证通过）
    """
    errors: List[str] = []

    # 验证优先级权重
    for weight in config.priority.type_weights.__dict__.values():
        if not isinstance(weight, (int, float)) or weight < 0:
            errors.append(f"优先级权重必须为非负数，实际值: {weight}")

    # 验证严重程度基础分
    for level, score in config.priority.severity_base.items():
        if not isinstance(level, int) or level < 1 or level > 5:
            errors.append(f"严重程度等级必须在 1-5 之间，实际值: {level}")
        if not isinstance(score, (int, float)) or score < 0:
            errors.append(f"严重程度分数必须为非负数，level={level}, score={score}")

    # 验证文档数量权重
    for count, weight in config.priority.doc_count_weights.items():
        if not isinstance(count, int) or count < 1:
            errors.append(f"文档数量必须为正整数，实际值: {count}")
        if not isinstance(weight, (int, float)) or weight < 0:
            errors.append(f"文档数量权重必须为非负数，count={count}, weight={weight}")

    # 验证来源权重
    for source, weight in config.priority.source_weights.items():
        if not isinstance(source, str):
            errors.append(f"来源名称必须为字符串，实际值: {source}")
        if not isinstance(weight, (int, float)) or weight < 0:
            errors.append(f"来源权重必须为非负数，source={source}, weight={weight}")

    # 验证 LLM 配置
    if config.contradiction_detection.llm.temperature < 0 or config.contradiction_detection.llm.temperature > 2:
        errors.append(f"LLM temperature 必须在 0-2 之间，实际值: {config.contradiction_detection.llm.temperature}")

    if config.contradiction_detection.llm.max_tokens <= 0:
        errors.append(f"LLM max_tokens 必须为正整数，实际值: {config.contradiction_detection.llm.max_tokens}")

    # 验证可信度阈值
    thresholds = config.credibility.thresholds
    if thresholds.get("excellent", 90) <= thresholds.get("good", 75):
        errors.append("可信度阈值：excellent 必须大于 good")
    if thresholds.get("good", 75) <= thresholds.get("suspicious", 60):
        errors.append("可信度阈值：good 必须大于 suspicious")
    if thresholds.get("suspicious", 60) <= thresholds.get("dangerous", 0):
        errors.append("可信度阈值：suspicious 必须大于 dangerous")

    # 验证日志级别
    valid_log_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
    if config.logging.level not in valid_log_levels:
        errors.append(f"日志级别必须是 {valid_log_levels} 之一，实际值: {config.logging.level}")

    return errors


def load_config(
    config_path: Optional[Union[str, Path]] = None,
    validate: bool = True,
    raise_on_error: bool = False,
) -> Config:
    """
    加载配置文件

    Args:
        config_path: 配置文件路径，默认为 config.yaml
        validate: 是否进行配置验证
        raise_on_error: 验证失败时是否抛出异常

    Returns:
        Config 配置对象

    Raises:
        ConfigValidationError: 配置验证失败且 raise_on_error=True
        FileNotFoundError: 配置文件不存在
    """
    if config_path is None:
        config_path = DEFAULT_CONFIG_FILE

    config_path = Path(config_path)

    if not config_path.exists():
        logger.warning(f"配置文件不存在: {config_path}，使用默认配置")
        config = Config()
    else:
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                raw_config = yaml.safe_load(f)
            config = Config.from_dict(raw_config or {})
            logger.info(f"配置文件加载成功: {config_path}")
        except yaml.YAMLError as e:
            logger.error(f"配置文件解析失败: {e}，使用默认配置")
            config = Config()
        except Exception as e:
            logger.error(f"配置文件读取失败: {e}，使用默认配置")
            config = Config()

    # 验证配置
    if validate:
        errors = validate_config(config)
        if errors:
            error_msg = f"配置验证失败 ({len(errors)} 个错误):\n" + "\n".join(f"  - {e}" for e in errors)
            logger.warning(error_msg)
            if raise_on_error:
                raise ConfigValidationError(error_msg)

    return config


def get_config() -> Config:
    """
    获取全局配置单例

    首次调用时从默认配置文件加载，之后返回已加载的配置。

    Returns:
        Config 配置对象
    """
    global _global_config
    if _global_config is None:
        _global_config = load_config()
    return _global_config


def set_config(config: Config) -> None:
    """
    设置全局配置单例

    Args:
        config: 配置对象
    """
    global _global_config
    _global_config = config


# 全局配置单例
_global_config: Optional[Config] = None


# 便捷访问函数
def get_priority_config() -> PriorityConfig:
    """获取优先级配置"""
    return get_config().priority


def get_contradiction_detection_config() -> ContradictionDetectionConfig:
    """获取矛盾检测配置"""
    return get_config().contradiction_detection


def get_ocr_config() -> OCRConfig:
    """获取 OCR 配置"""
    return get_config().ocr


def get_entity_extraction_config() -> EntityExtractionConfig:
    """获取实体提取配置"""
    return get_config().entity_extraction


def get_report_config() -> ReportConfig:
    """获取报告配置"""
    return get_config().report


def get_logging_config() -> LoggingConfig:
    """获取日志配置"""
    return get_config().logging


def get_credibility_config() -> CredibilityConfig:
    """获取可信度评分配置"""
    return get_config().credibility
