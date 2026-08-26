from __future__ import annotations

from typing import Any, Protocol

from ..models import (
    LLMEvidence,
    LLMGenerationResult,
    LLMIntentCandidate,
    LLMIntentResult,
    LLMQueryConcept,
    LLMQueryUnderstandingResult,
)


class LLMProvider(Protocol):
    """本地/云端模型证据约束生成协议；模型不接触可修改的回答对象。"""

    name: str

    def understand_query(
        self,
        query: str,
        concepts: tuple[LLMQueryConcept, ...],
    ) -> LLMQueryUnderstandingResult:
        ...

    def interpret(
        self,
        query: str,
        conversation_context: tuple[str, ...],
        candidates: tuple[LLMIntentCandidate, ...],
    ) -> LLMIntentResult:
        ...

    def generate(
        self,
        query: str,
        evidence: tuple[LLMEvidence, ...],
        primary_record_id: str,
        related_record_ids: tuple[str, ...],
        conversation_context: tuple[str, ...] = (),
    ) -> LLMGenerationResult:
        ...

    def runtime_status(self) -> dict[str, Any]:
        ...
