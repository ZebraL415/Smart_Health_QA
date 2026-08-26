from __future__ import annotations

from typing import Any

from ..models import (
    LLMEvidence,
    LLMGenerationResult,
    LLMIntentCandidate,
    LLMIntentResult,
    LLMQueryConcept,
    LLMQueryUnderstandingResult,
)


class DisabledLLMProvider:
    name = "disabled"

    def understand_query(
        self,
        query: str,
        concepts: tuple[LLMQueryConcept, ...],
    ) -> LLMQueryUnderstandingResult:
        del query, concepts
        return LLMQueryUnderstandingResult(
            used=False,
            status="disabled",
            note="LLM 未启用，零召回问题保持本地拒答",
        )

    def interpret(
        self,
        query: str,
        conversation_context: tuple[str, ...],
        candidates: tuple[LLMIntentCandidate, ...],
    ) -> LLMIntentResult:
        del query, conversation_context, candidates
        return LLMIntentResult(status="disabled", note="LLM 未启用，使用本地对话规则")

    def generate(
        self,
        query: str,
        evidence: tuple[LLMEvidence, ...],
        primary_record_id: str,
        related_record_ids: tuple[str, ...],
        conversation_context: tuple[str, ...] = (),
    ) -> LLMGenerationResult:
        del query, primary_record_id, related_record_ids, conversation_context
        return LLMGenerationResult(
            used=False,
            evidence_record_ids=tuple(item.record_id for item in evidence),
        )

    def runtime_status(self) -> dict[str, Any]:
        return {
            "configured": False,
            "enabled": False,
            "provider": self.name,
            "model": "",
            "endpoint": "",
            "state": "disabled",
            "available": False,
            "display_name": "未启用",
            "note": "DisabledProvider · 完全使用本地 CSV / OWL 模板流程",
        }
