from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class KnowledgeRecord:
    record_id: str
    keywords: tuple[str, ...]
    answer_summary: str
    concept_id: str
    source_id: str
    relieved_by_ids: tuple[str, ...] = ()
    boundary_ids: tuple[str, ...] = ()
    title: str = ""
    record_kind: str = ""
    intent_id: str = ""
    scenario_id: str = ""
    body_region_id: str = ""
    boundary_level: str = "self_care"
    review_status: str = ""
    updated_at: str = ""
    evidence_ids: tuple[str, ...] = ()
    source_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class EvidenceLink:
    evidence_id: str
    record_id: str
    source_id: str
    locator: str
    support_scope: str
    evidence_note: str
    evidence_level: str
    directness: str
    applicability: str
    boundary_note: str
    review_status: str
    reviewer: str
    review_date: str


@dataclass(frozen=True)
class OntologyIndividual:
    individual_id: str
    concept_id: str
    keywords: tuple[str, ...]
    answer_summary: str
    source_id: str
    title: str = ""


@dataclass
class OntologyData:
    namespace: str
    class_hierarchy: dict[str, str]
    individuals: dict[str, OntologyIndividual]
    relieved_by: dict[str, tuple[str, ...]]
    has_boundary: dict[str, tuple[str, ...]] = field(default_factory=dict)
    boundary_messages: dict[str, str] = field(default_factory=dict)


@dataclass
class SearchHit:
    record: KnowledgeRecord
    score: float
    channels: list[str] = field(default_factory=list)
    matched_terms: list[str] = field(default_factory=list)
    related_from: list[str] = field(default_factory=list)

    def to_dict(self, source: dict[str, Any], concept_label: str) -> dict[str, Any]:
        return {
            "record_id": self.record.record_id,
            "answer": self.record.answer_summary,
            "keywords": list(self.record.keywords),
            "concept_id": self.record.concept_id,
            "concept_label": concept_label,
            "source_id": self.record.source_id,
            "source": source,
            "score": round(self.score, 3),
            "channels": self.channels,
            "matched_terms": self.matched_terms,
            "related_from": self.related_from,
            "boundary_ids": list(self.record.boundary_ids),
            "title": self.record.title,
            "record_kind": self.record.record_kind,
            "intent_id": self.record.intent_id,
            "scenario_id": self.record.scenario_id,
            "body_region_id": self.record.body_region_id,
            "boundary_level": self.record.boundary_level,
            "review_status": self.record.review_status,
            "updated_at": self.record.updated_at,
            "evidence_ids": list(self.record.evidence_ids),
            "source_ids": list(self.record.source_ids),
        }


@dataclass(frozen=True)
class LLMEvidence:
    """交给 LLM Provider 的最小不可变证据。"""

    record_id: str
    source_id: str
    concept_id: str
    answer: str


@dataclass(frozen=True)
class LLMIntentCandidate:
    """上一轮已展示的本地记录；供模型做受限指代解析。"""

    record_id: str
    concept_id: str
    role: str
    keywords: tuple[str, ...]
    answer: str


@dataclass(frozen=True)
class LLMIntentResult:
    """模型只能返回对话意图与候选记录 ID，不生成医学内容。"""

    used: bool
    provider: str = "disabled"
    model: str = ""
    status: str = "not_invoked"
    intent: str = "standalone"
    use_previous_topic: bool = False
    tried_record_ids: tuple[str, ...] = ()
    latency_ms: int | None = None
    note: str = "未调用模型意图解析"

    def to_payload(self) -> dict[str, Any]:
        return {
            "used": self.used,
            "provider": self.provider,
            "model": self.model,
            "status": self.status,
            "intent": self.intent,
            "use_previous_topic": self.use_previous_topic,
            "tried_record_ids": list(self.tried_record_ids),
            "latency_ms": self.latency_ms,
            "note": self.note,
        }


@dataclass(frozen=True)
class LLMQueryConcept:
    """模型可选择的本体概念白名单；不包含回答正文。"""

    concept_id: str
    label: str
    examples: tuple[str, ...] = ()


@dataclass(frozen=True)
class LLMQueryUnderstandingResult:
    """零召回时的受约束语义解析结果；不能直接生成回答。"""

    used: bool
    provider: str = "disabled"
    model: str = ""
    status: str = "not_invoked"
    concept_ids: tuple[str, ...] = ()
    intent: str = "direct"
    confidence: str = "low"
    needs_clarification: bool = True
    latency_ms: int | None = None
    note: str = "未调用模型查询理解"

    def to_payload(self) -> dict[str, Any]:
        return {
            "used": self.used,
            "provider": self.provider,
            "model": self.model,
            "status": self.status,
            "concept_ids": list(self.concept_ids),
            "intent": self.intent,
            "confidence": self.confidence,
            "needs_clarification": self.needs_clarification,
            "latency_ms": self.latency_ms,
            "note": self.note,
        }


@dataclass(frozen=True)
class LLMGeneratedSection:
    """模型生成的一段文本；每段必须绑定本次检索证据。"""

    text: str
    evidence_ids: tuple[str, ...]

    def to_payload(self) -> dict[str, Any]:
        return {"text": self.text, "evidence_ids": list(self.evidence_ids)}


@dataclass(frozen=True)
class LLMGenerationResult:
    """受约束的知识增强结果；原始证据对象始终保持只读。"""

    used: bool
    provider: str = "disabled"
    model: str = ""
    status: str = "disabled"
    note: str = "本地生成模型未启用"
    latency_ms: int | None = None
    fallback_reason: str = ""
    evidence_verified: bool = False
    evidence_record_ids: tuple[str, ...] = ()
    cited_record_ids: tuple[str, ...] = ()
    ordered_related_ids: tuple[str, ...] = ()
    summary: LLMGeneratedSection | None = None
    points: tuple[LLMGeneratedSection, ...] = ()

    def to_payload(self) -> dict[str, Any]:
        return {
            "used": self.used,
            "provider": self.provider,
            "model": self.model,
            "status": self.status,
            "note": self.note,
            "latency_ms": self.latency_ms,
            "fallback_reason": self.fallback_reason,
            "evidence_verified": self.evidence_verified,
            "evidence_record_ids": list(self.evidence_record_ids),
            "cited_record_ids": list(self.cited_record_ids),
            "ordered_related_ids": list(self.ordered_related_ids),
        }

    def generated_answer_payload(self) -> dict[str, Any] | None:
        if not self.used or self.summary is None:
            return None
        return {
            "summary": self.summary.to_payload(),
            "points": [point.to_payload() for point in self.points],
        }


def dataclass_dict(value: Any) -> dict[str, Any]:
    return asdict(value)
