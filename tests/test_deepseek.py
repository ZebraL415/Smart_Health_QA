from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from health_qa.llm.deepseek import DeepSeekLLMProvider  # noqa: E402
from health_qa.llm.router import SwitchableLLMProvider  # noqa: E402
from health_qa.models import (  # noqa: E402
    LLMEvidence,
    LLMGenerationResult,
    LLMIntentCandidate,
)
from health_qa.application import HealthQAApplication  # noqa: E402


def deepseek_settings(**overrides: object) -> dict:
    value = {
        "base_url": "https://api.deepseek.com",
        "model": "deepseek-v4-flash",
        "api_key_env": "DEEPSEEK_API_KEY",
        "request_timeout_seconds": 35,
        "max_tokens": 640,
        "temperature": 0,
        "circuit_breaker_seconds": 30,
    }
    value.update(overrides)
    return value


class GeneratedCloudPost:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict, float, str]] = []

    def __call__(self, url: str, payload: dict, timeout: float, api_key: str) -> dict:
        self.calls.append((url, payload, timeout, api_key))
        prompt = json.loads(payload["messages"][1]["content"])
        content = {
            "schema_version": "evidence_answer_v1",
            "primary_record_id": prompt["primary_record_id"],
            "summary": {
                "text": "频繁使用键鼠时，可用腕托支撑并保持手腕平直。",
                "evidence_ids": ["K006", "K020"],
            },
            "points": [
                {
                    "text": "打字和使用鼠标时避免手腕长期悬空，可使用腕托支撑。",
                    "evidence_ids": ["K020"],
                },
                {
                    "text": "手掌向身体方向轻压并保持15秒，随后张开五指再抓握。",
                    "evidence_ids": ["K015"],
                },
            ],
        }
        return {"choices": [{"message": {"role": "assistant", "content": json.dumps(content, ensure_ascii=False)}}]}


class IntentCloudPost:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict, float, str]] = []

    def __call__(self, url: str, payload: dict, timeout: float, api_key: str) -> dict:
        self.calls.append((url, payload, timeout, api_key))
        content = {
            "schema_version": "dialogue_intent_v1",
            "intent": "alternative_after_failed_intervention",
            "use_previous_topic": True,
            "tried_record_ids": ["K014"],
        }
        return {
            "choices": [
                {"message": {"role": "assistant", "content": json.dumps(content, ensure_ascii=False)}}
            ]
        }


class StubProvider:
    def __init__(self, name: str, *, cloud: bool = False) -> None:
        self.name = name
        self.cloud = cloud
        self.calls = 0

    def generate(
        self,
        query: str,
        evidence: tuple[LLMEvidence, ...],
        primary_record_id: str,
        related_record_ids: tuple[str, ...],
        conversation_context: tuple[str, ...] = (),
    ) -> LLMGenerationResult:
        del query, primary_record_id, related_record_ids, conversation_context
        self.calls += 1
        return LLMGenerationResult(
            used=False,
            provider=self.name,
            model=f"{self.name}-model",
            status="stub",
            evidence_record_ids=tuple(item.record_id for item in evidence),
        )

    def runtime_status(self) -> dict:
        return {
            "configured": True,
            "enabled": True,
            "provider": self.name,
            "model": f"{self.name}-model",
            "state": "ready",
            "available": True,
            "display_name": f"{self.name} 就绪",
            "note": "stub",
            "cloud": self.cloud,
        }


class DeepSeekProviderTest(unittest.TestCase):
    def setUp(self) -> None:
        self.evidence = (
            LLMEvidence(
                "K006",
                "S002",
                "C_Wrist_Discomfort",
                "频繁使用键鼠容易出现手腕不适，建议使用腕托保持手腕平直。",
            ),
            LLMEvidence(
                "K015",
                "S003",
                "C_Action_Wrist",
                "手掌向身体方向轻压，保持15秒；随后张开五指再紧紧抓握，重复数次。",
            ),
            LLMEvidence(
                "K020",
                "S002",
                "C_Env_WristRest",
                "打字和使用鼠标时不要让手腕长期悬空，可使用腕托支撑。",
            ),
        )

    def test_cloud_generation_uses_official_json_contract_and_local_evidence_validation(self) -> None:
        post = GeneratedCloudPost()
        provider = DeepSeekLLMProvider(
            deepseek_settings(),
            post_json=post,
            api_key_loader=lambda: "test-secret-key",
        )
        result = provider.generate(
            "鼠标手怎么缓解",
            self.evidence,
            "K006",
            ("K015", "K020"),
            ("刚才问了久坐腰疼",),
        )
        self.assertTrue(result.used)
        self.assertTrue(result.evidence_verified)
        self.assertEqual(result.provider, "deepseek")
        self.assertEqual(result.cited_record_ids, ("K006", "K020", "K015"))
        url, request, timeout, key = post.calls[0]
        self.assertEqual(url, "https://api.deepseek.com/chat/completions")
        self.assertEqual(request["model"], "deepseek-v4-flash")
        self.assertEqual(request["response_format"], {"type": "json_object"})
        self.assertEqual(request["thinking"], {"type": "disabled"})
        self.assertFalse(request["stream"])
        self.assertEqual(timeout, 35)
        self.assertEqual(key, "test-secret-key")
        self.assertNotIn("test-secret-key", json.dumps(request, ensure_ascii=False))
        prompt = json.loads(request["messages"][1]["content"])
        self.assertTrue(all("source_id" not in item for item in prompt["evidence"]))
        self.assertEqual(prompt["conversation_context"], ["刚才问了久坐腰疼"])

    def test_missing_key_never_starts_cloud_request(self) -> None:
        post = GeneratedCloudPost()
        provider = DeepSeekLLMProvider(
            deepseek_settings(),
            post_json=post,
            api_key_loader=lambda: "",
        )
        status = provider.runtime_status()
        result = provider.generate("鼠标手", self.evidence, "K006", ("K015", "K020"))
        self.assertEqual(status["state"], "missing_api_key")
        self.assertEqual(status["api_key_env"], "DEEPSEEK_API_KEY")
        self.assertFalse(result.used)
        self.assertEqual(result.status, "missing_api_key")
        self.assertFalse(post.calls)

    def test_cloud_intent_parser_uses_short_json_request_and_candidate_whitelist(self) -> None:
        post = IntentCloudPost()
        provider = DeepSeekLLMProvider(
            deepseek_settings(),
            post_json=post,
            api_key_loader=lambda: "test-intent-secret-key",
        )
        candidates = (
            LLMIntentCandidate("K003", "C_Muscle_LumbarStiff", "primary", ("腰疼",), "久坐腰疼。"),
            LLMIntentCandidate("K014", "C_Action_Waist", "related", ("腰部扭转",), "腰部扭转拉伸。"),
            LLMIntentCandidate("K018", "C_Env_Chair", "related", ("腰部支撑",), "座椅和腰部支撑。"),
        )
        result = provider.interpret("这个动作不管用，换一个", ("腰疼怎么办",), candidates)
        self.assertTrue(result.used)
        self.assertEqual(result.tried_record_ids, ("K014",))
        url, request, timeout, key = post.calls[0]
        self.assertEqual(url, "https://api.deepseek.com/chat/completions")
        self.assertEqual(request["response_format"], {"type": "json_object"})
        self.assertEqual(request["thinking"], {"type": "disabled"})
        self.assertLessEqual(request["max_tokens"], 180)
        self.assertEqual(timeout, 35)
        self.assertEqual(key, "test-intent-secret-key")
        self.assertNotIn(key, json.dumps(request, ensure_ascii=False))
        prompt = json.loads(request["messages"][1]["content"])
        candidate_ids = [item["record_id"] for item in prompt["previous_answer_candidates"]]
        self.assertEqual(candidate_ids, ["K003", "K014", "K018"])

    def test_temporary_key_and_model_selection_are_runtime_only_and_sanitized(self) -> None:
        post = GeneratedCloudPost()
        provider = DeepSeekLLMProvider(
            deepseek_settings(),
            post_json=post,
            api_key_loader=lambda: "",
        )
        secret = "browser-session-test-key-123"
        loaded = provider.set_api_key(secret)
        self.assertEqual(loaded["state"], "credential_loaded")
        self.assertEqual(loaded["credential_source"], "session")
        self.assertTrue(loaded["credential_loaded"])
        self.assertNotIn(secret, json.dumps(loaded, ensure_ascii=False))

        provider.set_model("deepseek-v4-pro")
        generated = provider.generate(
            "鼠标手怎么缓解", self.evidence, "K006", ("K015", "K020")
        )
        self.assertTrue(generated.used)
        self.assertEqual(generated.model, "deepseek-v4-pro")
        self.assertEqual(post.calls[0][1]["model"], "deepseek-v4-pro")
        self.assertEqual(post.calls[0][3], secret)
        self.assertEqual(provider.runtime_status()["state"], "ready")

        cleared = provider.clear_api_key()
        self.assertEqual(cleared["state"], "missing_api_key")
        self.assertEqual(cleared["credential_source"], "none")

    def test_temporary_key_validation_rejects_short_or_whitespace_values(self) -> None:
        provider = DeepSeekLLMProvider(deepseek_settings(), api_key_loader=lambda: "")
        for value in ("short", "contains whitespace key", "contains\nnewline-key"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                provider.set_api_key(value)
        with self.assertRaises(ValueError):
            provider.set_model("unknown-model")

    def test_non_official_or_non_https_endpoint_is_rejected(self) -> None:
        for base_url in ("http://api.deepseek.com", "https://example.com", "https://api.deepseek.com.evil.test"):
            with self.subTest(base_url=base_url), self.assertRaises(ValueError):
                DeepSeekLLMProvider(deepseek_settings(base_url=base_url))

    def test_router_switches_provider_and_exposes_sanitized_statuses(self) -> None:
        ollama = StubProvider("ollama")
        deepseek = StubProvider("deepseek", cloud=True)
        router = SwitchableLLMProvider({"ollama": ollama, "deepseek": deepseek}, "ollama")
        router.select("deepseek")
        result = router.generate("测试", self.evidence, "K006", ("K015",))
        status = router.runtime_status()
        self.assertEqual(router.name, "deepseek")
        self.assertEqual(result.provider, "deepseek")
        self.assertEqual(deepseek.calls, 1)
        self.assertEqual(ollama.calls, 0)
        self.assertTrue(status["providers"]["deepseek"]["cloud"])
        self.assertEqual(set(status["providers"]), {"ollama", "deepseek"})

    def test_application_persists_provider_and_model_without_storing_runtime_key(self) -> None:
        with tempfile.TemporaryDirectory(prefix="healthqa_provider_switch_") as temporary:
            root = Path(temporary)
            shutil.copytree(PROJECT_ROOT / "config", root / "config")
            shutil.copytree(PROJECT_ROOT / "data", root / "data")
            secret = "application-runtime-key-123"
            first_router = SwitchableLLMProvider(
                {
                    "ollama": StubProvider("ollama"),
                    "deepseek": DeepSeekLLMProvider(
                        deepseek_settings(), api_key_loader=lambda: ""
                    ),
                },
                "ollama",
            )
            first = HealthQAApplication(root, llm_provider=first_router)
            configured = first.update_llm_configuration(
                {
                    "provider": "deepseek",
                    "model": "deepseek-v4-pro",
                    "api_key": secret,
                }
            )
            self.assertEqual(configured["features"]["llm_provider"], "deepseek")
            self.assertEqual(configured["llm"]["model"], "deepseek-v4-pro")
            self.assertEqual(configured["llm"]["credential_source"], "session")
            self.assertNotIn(secret, json.dumps(configured, ensure_ascii=False))
            database_bytes = (root / "runtime" / "health_qa.sqlite3").read_bytes()
            self.assertIn(b"deepseek-v4-pro", database_bytes)
            self.assertNotIn(secret.encode(), database_bytes)

            second_router = SwitchableLLMProvider(
                {
                    "ollama": StubProvider("ollama"),
                    "deepseek": DeepSeekLLMProvider(
                        deepseek_settings(), api_key_loader=lambda: ""
                    ),
                },
                "ollama",
            )
            second = HealthQAApplication(root, llm_provider=second_router)
            self.assertEqual(second.feature_settings()["llm_provider"], "deepseek")
            restored = second.llm_provider.runtime_status()
            self.assertEqual(restored["model"], "deepseek-v4-pro")
            self.assertEqual(restored["state"], "missing_api_key")
            self.assertFalse(restored["credential_loaded"])


if __name__ == "__main__":
    unittest.main()
