from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from health_qa.server import create_server, existing_health_qa_url  # noqa: E402


class ApiAndUiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = create_server(PROJECT_ROOT, "127.0.0.1", 0, enable_llm=False)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)

    def get_json(self, path: str) -> dict:
        with urlopen(self.base_url + path, timeout=5) as response:
            self.assertEqual(response.status, 200)
            return json.loads(response.read().decode("utf-8"))

    def post_json(self, path: str, payload: dict, expected_status: int = 200) -> dict:
        request = Request(
            self.base_url + path,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=5) as response:
            self.assertEqual(response.status, expected_status)
            return json.loads(response.read().decode("utf-8"))

    def delete_json(self, path: str) -> dict:
        request = Request(self.base_url + path, method="DELETE")
        with urlopen(request, timeout=5) as response:
            self.assertEqual(response.status, 200)
            return json.loads(response.read().decode("utf-8"))

    def test_home_page_and_local_assets(self) -> None:
        with urlopen(self.base_url + "/", timeout=5) as response:
            html = response.read().decode("utf-8")
            self.assertIn("坐得健康", html)
            self.assertIn("知识浏览", html)
            self.assertIn("本体图谱", html)
            self.assertIn("llm-pill", html)
            self.assertIn("deployment-pill", html)
            self.assertIn("new-conversation", html)
            self.assertIn("feature-controls", html)
            self.assertEqual(html.count("data-view-panel="), 5)
            self.assertIn("default-src 'self'", response.headers["Content-Security-Policy"])
        for path in ("/styles.css", "/app.js", "/favicon.svg"):
            with urlopen(self.base_url + path, timeout=5) as response:
                minimum_size = 100 if path.endswith(".svg") else 1000
                self.assertGreater(len(response.read()), minimum_size)

    def test_navigation_panels_have_strict_hidden_rule(self) -> None:
        with urlopen(self.base_url + "/styles.css", timeout=5) as response:
            css = response.read().decode("utf-8")
        with urlopen(self.base_url + "/app.js", timeout=5) as response:
            javascript = response.read().decode("utf-8")
        self.assertIn("[hidden] { display: none !important; }", css)
        self.assertIn("panel.hidden = panel.dataset.viewPanel !== targetView", javascript)
        self.assertIn('button.setAttribute("aria-selected", String(active))', javascript)
        self.assertIn("generatedAnswerCard", javascript)
        self.assertIn("AI 基于本地知识整理的回答", javascript)
        self.assertIn("替代建议 · 已排除尝试过的方案", javascript)
        self.assertIn("对话意图", javascript)
        self.assertIn("系统为什么这样回答", javascript)
        self.assertIn("deleteConversation", javascript)
        self.assertIn("window.confirm", javascript)
        self.assertIn("position: sticky", css)
        self.assertIn("feature-toggle-card", css)
        self.assertIn("provider-selector-card", css)
        self.assertIn("providerSelector", javascript)
        self.assertIn('postJSON("/api/llm/config"', javascript)
        self.assertIn('apiKeyInput.autocomplete = "new-password"', javascript)
        self.assertIn('apiKeyInput.type = "password"', javascript)
        self.assertIn('apiKeyInput.value = ""', javascript)
        self.assertIn("provider-configuration", css)
        self.assertIn("boundary_evidence", javascript)
        self.assertIn("SAFETY-BOUND EVIDENCE", javascript)
        self.assertIn("progressive_llm: true", javascript)
        self.assertIn("pollEnhancement", javascript)
        self.assertIn("enhancement-progress", css)

    def test_status_knowledge_ontology_and_sources_apis(self) -> None:
        health = self.get_json("/api/health")
        self.assertTrue(health["ok"])
        self.assertEqual(health["metrics"]["records"], 280)
        self.assertEqual(health["llm"]["state"], "disabled")
        knowledge = self.get_json("/api/knowledge?search=" + quote("鼠标手"))
        self.assertTrue(any(item["record_id"] == "K241" for item in knowledge["items"]))
        last_page = self.get_json("/api/knowledge?page=12&page_size=24")
        self.assertEqual(last_page["range_end"], 280)
        ontology = self.get_json("/api/ontology")
        self.assertEqual(len(ontology["nodes"]), 57)
        self.assertEqual(len(ontology["relations"]), 360)
        self.assertEqual(
            sum(item["type"] == "has_boundary" for item in ontology["relations"]), 180
        )
        self.assertEqual([item["id"] for item in ontology["boundaries"]], ["B_SELF", "B_CAUTION", "B_SEEK", "B_EMERGENCY"])
        self.assertEqual(sum(item["linked_records"] for item in ontology["boundaries"]), 180)
        self.assertEqual(ontology["boundaries"][0]["label"], "可先自我照护")
        emergency = ontology["boundaries"][-1]
        self.assertTrue(any("胸痛" in rule["terms"] for rule in emergency["rules"]))
        sources = self.get_json("/api/sources")
        self.assertEqual(sum(item["record_count"] for item in sources["items"]), 280)

    def test_running_instance_can_be_detected_before_repeated_launch(self) -> None:
        detected = existing_health_qa_url("127.0.0.1", self.server.server_address[1])
        self.assertEqual(detected, self.base_url)

    def test_query_feedback_and_history_contract(self) -> None:
        created = self.post_json("/api/conversations", {}, expected_status=201)
        answer = self.post_json(
            "/api/query",
            {"query": "鼠标手怎么缓解", "conversation_id": created["conversation_id"]},
        )
        self.assertEqual(answer["status"], "ok")
        self.assertEqual(answer["primary"]["record_id"], "K241")
        self.assertIsNone(answer["generated_answer"])
        feedback = self.post_json(
            "/api/feedback",
            {"request_id": answer["request_id"], "rating": "helpful", "comment": "测试反馈"},
        )
        self.assertTrue(feedback["ok"])
        history = self.get_json("/api/history?limit=5")
        self.assertTrue(any(item["request_id"] == answer["request_id"] for item in history["items"]))
        conversations = self.get_json("/api/conversations?limit=10")
        self.assertTrue(any(item["conversation_id"] == created["conversation_id"] for item in conversations["items"]))
        detail = self.get_json(f"/api/conversations/{created['conversation_id']}")
        self.assertEqual(detail["turns"][0]["request_id"], answer["request_id"])

    def test_failed_intervention_follow_up_returns_untried_alternative_without_llm(self) -> None:
        created = self.post_json("/api/conversations", {}, expected_status=201)
        conversation_id = created["conversation_id"]
        self.post_json(
            "/api/query",
            {"query": "久坐腰疼直不起来怎么办", "conversation_id": conversation_id},
        )
        follow_up = self.post_json(
            "/api/query",
            {
                "query": "已经进行了扭转拉伸但是还是疼怎么办",
                "conversation_id": conversation_id,
            },
        )
        self.assertEqual(follow_up["status"], "ok")
        self.assertEqual(follow_up["primary"]["record_id"], "K157")
        self.assertEqual(
            follow_up["dialogue_understanding"]["intent"],
            "alternative_after_failed_intervention",
        )
        self.assertEqual(follow_up["dialogue_understanding"]["source"], "deterministic")
        self.assertEqual(follow_up["dialogue_understanding"]["tried_record_ids"], [])
        visible_ids = [follow_up["primary"]["record_id"]] + [
            item["record_id"] for item in follow_up["related"]
        ]
        self.assertNotIn("K159", visible_ids)

    def test_feature_switch_api(self) -> None:
        original = self.get_json("/api/stats")["features"]["ontology_enabled"]
        changed = self.post_json("/api/features", {"ontology_enabled": not original})
        self.assertEqual(changed["features"]["ontology_enabled"], not original)
        restored = self.post_json("/api/features", {"ontology_enabled": original})
        self.assertEqual(restored["features"]["ontology_enabled"], original)

    def test_conversation_delete_is_confirmed_by_api_and_hidden_from_normal_views(self) -> None:
        created = self.post_json("/api/conversations", {}, expected_status=201)
        conversation_id = created["conversation_id"]
        deleted = self.delete_json(f"/api/conversations/{conversation_id}")
        self.assertTrue(deleted["deleted"])
        self.assertTrue(deleted["recoverable"])
        conversations = self.get_json("/api/conversations?limit=100")
        self.assertFalse(any(item["conversation_id"] == conversation_id for item in conversations["items"]))
        with self.assertRaises(HTTPError) as error:
            urlopen(self.base_url + f"/api/conversations/{conversation_id}", timeout=5)
        self.assertEqual(error.exception.code, 404)


class LLMConfigurationApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.environment = patch.dict(os.environ, {"DEEPSEEK_API_KEY": ""})
        cls.environment.start()
        cls.temporary = tempfile.TemporaryDirectory(prefix="healthqa_llm_config_api_")
        cls.root = Path(cls.temporary.name)
        shutil.copytree(PROJECT_ROOT / "config", cls.root / "config")
        shutil.copytree(PROJECT_ROOT / "data", cls.root / "data")
        cls.server = create_server(cls.root, "127.0.0.1", 0, enable_llm=True)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)
        cls.temporary.cleanup()
        cls.environment.stop()

    def request(self, payload: dict) -> dict:
        request = Request(
            self.base_url + "/api/llm/config",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=5) as response:
            self.assertEqual(response.status, 200)
            return json.loads(response.read().decode("utf-8"))

    def test_model_and_temporary_key_can_be_configured_without_key_disclosure(self) -> None:
        secret = "api-route-temporary-key-123"
        configured = self.request(
            {
                "provider": "deepseek",
                "model": "deepseek-v4-pro",
                "api_key": secret,
            }
        )
        self.assertTrue(configured["ok"])
        self.assertEqual(configured["llm"]["model"], "deepseek-v4-pro")
        self.assertEqual(configured["llm"]["state"], "credential_loaded")
        self.assertEqual(configured["llm"]["credential_source"], "session")
        self.assertNotIn(secret, json.dumps(configured, ensure_ascii=False))
        database = (self.root / "runtime" / "health_qa.sqlite3").read_bytes()
        self.assertIn(b"deepseek-v4-pro", database)
        self.assertNotIn(secret.encode(), database)

        cleared = self.request({"provider": "deepseek", "clear_api_key": True})
        self.assertEqual(cleared["llm"]["state"], "missing_api_key")
        self.assertFalse(cleared["llm"]["credential_loaded"])


if __name__ == "__main__":
    unittest.main()
