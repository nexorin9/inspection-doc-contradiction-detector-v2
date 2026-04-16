"""
业务引擎层

提供实体提取、矛盾检测、报告生成等核心业务逻辑。
"""

from .entity_extractor import Entity, ExtractionResult, EntityExtractor, extract_entities
from .entity_aligner import (
    EntityAligner,
    EntityMention,
    AlignedEntity,
    AlignmentResult,
    align_entities,
)
from .keyword_dicts import (
    DEPARTMENT_FULL_NAMES,
    DEPARTMENT_SHORT_NAMES,
    DEPARTMENT_ALIASES,
    PROBLEM_KEYWORDS,
    INDICATOR_NAMES,
    STATUS_KEYWORDS,
    TIME_PATTERNS,
    get_all_department_names,
    get_all_indicator_names,
)
from .rule_contradiction_engine import (
    ContradictionType,
    Contradiction,
    ContradictionResult,
    RuleContradictionEngine,
    detect_rule_contradictions,
)
from .llm_contradiction_engine import (
    LLMContradiction,
    LLMContradictionResult,
    LLMContradictionEngine,
    LLMProvider,
    detect_llm_contradictions,
)
from .contradiction_merger import (
    ContradictionSource,
    MergedContradiction,
    MergeResult,
    ContradictionMerger,
    merge_contradictions,
)
from .priority_scorer import (
    PriorityScorer,
    PrioritizedContradiction,
    PriorityResult,
    DEFAULT_TYPE_WEIGHTS,
    DEFAULT_SEVERITY_BASE,
    score_contradictions,
)
from .credibility_scorer import (
    CredibilityLevel,
    CredibilityScorer,
    DocumentCredibility,
    CredibilityResult,
    score_credibility,
)

__all__ = [
    "Entity",
    "ExtractionResult",
    "EntityExtractor",
    "extract_entities",
    "EntityAligner",
    "EntityMention",
    "AlignedEntity",
    "AlignmentResult",
    "align_entities",
    "DEPARTMENT_FULL_NAMES",
    "DEPARTMENT_SHORT_NAMES",
    "DEPARTMENT_ALIASES",
    "PROBLEM_KEYWORDS",
    "INDICATOR_NAMES",
    "STATUS_KEYWORDS",
    "TIME_PATTERNS",
    "get_all_department_names",
    "get_all_indicator_names",
    "ContradictionType",
    "Contradiction",
    "ContradictionResult",
    "RuleContradictionEngine",
    "detect_rule_contradictions",
    "LLMContradiction",
    "LLMContradictionResult",
    "LLMContradictionEngine",
    "LLMProvider",
    "detect_llm_contradictions",
    "ContradictionSource",
    "MergedContradiction",
    "MergeResult",
    "ContradictionMerger",
    "merge_contradictions",
    "PriorityScorer",
    "PrioritizedContradiction",
    "PriorityResult",
    "DEFAULT_TYPE_WEIGHTS",
    "DEFAULT_SEVERITY_BASE",
    "score_contradictions",
    "CredibilityLevel",
    "CredibilityScorer",
    "DocumentCredibility",
    "CredibilityResult",
    "score_credibility",
]
