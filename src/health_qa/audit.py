from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any


class AuditLogger:
    """只记录运行证据，不写入完整回答或额外个人信息。"""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def record(self, payload: dict[str, Any]) -> None:
        primary = payload.get("primary") or {}
        related = payload.get("related") or []
        dialogue = payload.get("dialogue_understanding", {})
        enhancement = payload.get("enhancement", {})
        entry = {
            "created_at": payload.get("created_at"),
            "request_id": payload.get("request_id"),
            "conversation_id": payload.get("conversation_id"),
            "status": payload.get("status"),
            "mode": payload.get("mode"),
            "features": payload.get("features", {}),
            "context_available_turns": payload.get("context", {}).get("available_turns", 0),
            "context_used_for_retrieval": payload.get("context", {}).get("used_for_retrieval", False),
            "dialogue_intent": dialogue.get("intent", "standalone"),
            "dialogue_source": dialogue.get("source", "deterministic"),
            "dialogue_tried_record_ids": dialogue.get("tried_record_ids", []),
            "dialogue_excluded_record_ids": dialogue.get("excluded_record_ids", []),
            "intent_llm_used": dialogue.get("llm", {}).get("used", False),
            "intent_llm_status": dialogue.get("llm", {}).get("status", "not_invoked"),
            "intent_llm_latency_ms": dialogue.get("llm", {}).get("latency_ms"),
            "query_length": len(payload.get("query", "")),
            "concept_ids": [item.get("concept_id") for item in payload.get("concepts", [])],
            "record_ids": [item for item in [primary.get("record_id"), *[row.get("record_id") for row in related]] if item],
            "scores": [item for item in [primary.get("score"), *[row.get("score") for row in related]] if item is not None],
            "red_flags": payload.get("analysis", {}).get("red_flags", []),
            "boundary_triggered": payload.get("boundary", {}).get("triggered", False)
            if payload.get("boundary")
            else False,
            "boundary_ids": payload.get("boundary", {}).get("boundary_ids", [])
            if payload.get("boundary")
            else [],
            "llm_used": payload.get("llm", {}).get("used", False),
            "llm_provider": payload.get("llm", {}).get("provider", "disabled"),
            "llm_model": payload.get("llm", {}).get("model", ""),
            "llm_status": payload.get("llm", {}).get("status", ""),
            "llm_latency_ms": payload.get("llm", {}).get("latency_ms"),
            "llm_fallback_reason": payload.get("llm", {}).get("fallback_reason", ""),
            "llm_evidence_verified": payload.get("llm", {}).get("evidence_verified", False),
            "llm_cited_record_ids": payload.get("llm", {}).get("cited_record_ids", []),
            "llm_generated_section_count": (
                1 + len(payload.get("generated_answer", {}).get("points", []))
                if payload.get("generated_answer")
                else 0
            ),
            "enhancement_task_id": enhancement.get("task_id", ""),
            "enhancement_state": enhancement.get("state", "not_requested"),
            "enhancement_cache_hit": enhancement.get("cache_hit", False),
        }
        with self._lock, self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
