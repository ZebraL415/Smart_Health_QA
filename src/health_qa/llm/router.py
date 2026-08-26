from __future__ import annotations

import threading
from typing import Any

from ..models import (
    LLMEvidence,
    LLMGenerationResult,
    LLMIntentCandidate,
    LLMIntentResult,
    LLMQueryConcept,
    LLMQueryUnderstandingResult,
)
from .base import LLMProvider


class SwitchableLLMProvider:
    """在不重启应用的情况下切换已安装的 LLM Provider。"""

    def __init__(self, providers: dict[str, LLMProvider], selected: str) -> None:
        if not providers:
            raise ValueError("至少需要一个 LLM Provider")
        self._providers = dict(providers)
        self._selected = selected if selected in providers else next(iter(providers))
        self._lock = threading.RLock()

    @property
    def name(self) -> str:
        with self._lock:
            return self._selected

    def select(self, provider: str) -> None:
        with self._lock:
            if provider not in self._providers:
                raise ValueError(f"不支持的 LLM Provider：{provider}")
            self._selected = provider

    def provider_names(self) -> tuple[str, ...]:
        return tuple(self._providers)

    def configure_provider(
        self,
        provider: str,
        *,
        model: str | None = None,
        api_key: str | None = None,
        clear_api_key: bool = False,
    ) -> dict[str, Any]:
        with self._lock:
            target = self._providers.get(provider)
        if target is None:
            raise ValueError(f"不支持的 LLM Provider：{provider}")
        if api_key is not None and clear_api_key:
            raise ValueError("不能同时设置和清除 API Key")
        if model is not None:
            setter = getattr(target, "set_model", None)
            status = target.runtime_status()
            if setter is None:
                if model != status.get("model"):
                    raise ValueError(f"{provider} 不支持运行时切换模型")
            else:
                setter(model)
        if api_key is not None:
            setter = getattr(target, "set_api_key", None)
            if setter is None:
                raise ValueError(f"{provider} 不使用 API Key")
            setter(api_key)
        if clear_api_key:
            clearer = getattr(target, "clear_api_key", None)
            if clearer is None:
                raise ValueError(f"{provider} 不使用 API Key")
            clearer()
        return target.runtime_status()

    def generate(
        self,
        query: str,
        evidence: tuple[LLMEvidence, ...],
        primary_record_id: str,
        related_record_ids: tuple[str, ...],
        conversation_context: tuple[str, ...] = (),
    ) -> LLMGenerationResult:
        with self._lock:
            provider = self._providers[self._selected]
        return provider.generate(
            query,
            evidence,
            primary_record_id,
            related_record_ids,
            conversation_context,
        )

    def understand_query(
        self,
        query: str,
        concepts: tuple[LLMQueryConcept, ...],
    ) -> LLMQueryUnderstandingResult:
        with self._lock:
            provider = self._providers[self._selected]
        resolver = getattr(provider, "understand_query", None)
        if resolver is None:
            status = provider.runtime_status()
            return LLMQueryUnderstandingResult(
                used=False,
                provider=provider.name,
                model=str(status.get("model", "")),
                status="unsupported",
                note="当前 Provider 不支持低置信度查询解析",
            )
        return resolver(query, concepts)

    def interpret(
        self,
        query: str,
        conversation_context: tuple[str, ...],
        candidates: tuple[LLMIntentCandidate, ...],
    ) -> LLMIntentResult:
        with self._lock:
            provider = self._providers[self._selected]
        interpreter = getattr(provider, "interpret", None)
        if interpreter is None:
            status = provider.runtime_status()
            return LLMIntentResult(
                used=False,
                provider=provider.name,
                model=str(status.get("model", "")),
                status="unsupported",
                note="当前 Provider 不支持对话意图解析",
            )
        return interpreter(query, conversation_context, candidates)

    def runtime_status(self) -> dict[str, Any]:
        with self._lock:
            selected = self._selected
            providers = dict(self._providers)
        statuses = {name: provider.runtime_status() for name, provider in providers.items()}
        active = dict(statuses[selected])
        active["selected_provider"] = selected
        active["providers"] = {
            name: {
                "provider": status.get("provider", name),
                "model": status.get("model", ""),
                "state": status.get("state", "unknown"),
                "available": status.get("available", False),
                "display_name": status.get("display_name", name),
                "note": status.get("note", ""),
                "cloud": status.get("cloud", False),
                "api_key_env": status.get("api_key_env", ""),
                "credential_configurable": status.get("credential_configurable", False),
                "credential_source": status.get("credential_source", "none"),
                "credential_loaded": status.get("credential_loaded", False),
                "model_options": status.get("model_options", [status.get("model", "")]),
            }
            for name, status in statuses.items()
        }
        return active
