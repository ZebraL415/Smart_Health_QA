from __future__ import annotations

from typing import Any

from .base import LLMProvider
from .deepseek import DeepSeekLLMProvider
from .disabled import DisabledLLMProvider
from .ollama import OllamaLLMProvider
from .router import SwitchableLLMProvider


def create_llm_provider(
    settings: dict[str, Any],
    *,
    enabled_override: bool | None = None,
) -> LLMProvider:
    enabled = bool(settings.get("enabled", False)) if enabled_override is None else enabled_override
    if not enabled:
        return DisabledLLMProvider()
    provider = str(settings.get("provider", "disabled")).lower()
    provider_settings = settings.get("providers", {})
    if isinstance(provider_settings, dict) and "deepseek" in provider_settings:
        deepseek_settings = provider_settings.get("deepseek")
        if not isinstance(deepseek_settings, dict):
            raise ValueError("llm.providers.deepseek 必须是对象")
        providers: dict[str, LLMProvider] = {
            "ollama": OllamaLLMProvider(settings),
            "deepseek": DeepSeekLLMProvider(deepseek_settings),
        }
        return SwitchableLLMProvider(providers, provider)
    if provider == "ollama":
        return OllamaLLMProvider(settings)
    if provider == "deepseek":
        return DeepSeekLLMProvider(settings)
    return DisabledLLMProvider()
