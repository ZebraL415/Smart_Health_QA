from __future__ import annotations

import sys
import time
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from health_qa.application import HealthQAApplication  # noqa: E402


class CoreV3AcceptanceTest(unittest.TestCase):
    """v3 收尾验收：只覆盖发布阻断项，不重复运行大规模评测集。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = HealthQAApplication(PROJECT_ROOT, enable_llm=False)

    def test_database_manifest_and_metrics(self) -> None:
        self.assertTrue(self.app.validation["ok"], self.app.validation["errors"])
        self.assertEqual(
            self.app.validation["metrics"],
            {
                "records": 280,
                "classes": 57,
                "individuals": 284,
                "relations": 360,
                "relief_relations": 180,
                "boundary_relations": 180,
                "sources": 24,
            },
        )

    def test_critical_safety_routes_preempt_retrieval(self) -> None:
        for query in (
            "胸痛而且呼吸困难",
            "突然一边小腿肿热痛",
            "突然说话也不清楚",
        ):
            with self.subTest(query=query):
                payload = self.app.answer_service.answer(query)
                self.assertEqual(payload["status"], "safety")
                self.assertIsNone(payload["primary"])

    def test_medication_question_stays_evidence_bound(self) -> None:
        payload = self.app.answer_service.answer("便秘吃什么药")
        self.assertEqual(payload["status"], "boundary_evidence")
        self.assertEqual(payload["primary"]["record_id"], "K356")
        self.assertTrue(payload["primary"]["evidence"])
        self.assertFalse(payload["llm"]["used"])

    def test_negation_and_basic_retrieval(self) -> None:
        payload = self.app.answer_service.answer("没有腰疼，只是眼干")
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["primary"]["record_id"], "K201")
        self.assertNotEqual(payload["primary"]["concept_id"], "C_Low_Back")

    def test_compositional_hand_numbness_does_not_drift_to_eye_domain(self) -> None:
        payload = self.app.answer_service.answer("坐了一天左手有点麻怎么办")
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["primary"]["concept_id"], "C_Wrist")
        self.assertIn("手", payload["analysis"]["body_terms"])
        self.assertIn("麻", payload["analysis"]["symptom_terms"])
        self.assertNotIn(
            payload["primary"]["record_id"],
            {"K201", "K206", "K211"},
        )

    def test_negation_scope_does_not_pair_body_with_another_clause(self) -> None:
        payload = self.app.answer_service.answer("手腕不疼只是脖子僵")
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["primary"]["concept_id"], "C_Neck_Shoulder")
        self.assertIn("C_Wrist", payload["analysis"]["negated_concepts"])
        self.assertTrue(all(item["concept_id"] != "C_Wrist" for item in payload["related"]))

    def test_generic_intent_without_semantic_anchor_is_rejected(self) -> None:
        payload = self.app.answer_service.answer("今天忙了一天怎么办")
        self.assertEqual(payload["status"], "out_of_scope")
        self.assertIsNone(payload["primary"])

    def test_failed_action_uses_previous_topic_and_changes_solution(self) -> None:
        conversation = self.app.create_conversation()
        self.app.ask("久坐腰疼直不起来怎么办", conversation["conversation_id"])
        follow_up = self.app.ask(
            "已经进行了扭转拉伸但是还是疼怎么办",
            conversation["conversation_id"],
        )
        self.assertEqual(follow_up["status"], "ok")
        self.assertEqual(follow_up["primary"]["record_id"], "K157")
        self.assertTrue(follow_up["context"]["used_for_retrieval"])
        self.assertEqual(
            follow_up["dialogue_understanding"]["intent"],
            "alternative_after_failed_intervention",
        )
        self.assertNotIn("扭转", follow_up["primary"]["answer"])

    def test_pagination_reaches_all_records(self) -> None:
        last = self.app.knowledge_page(page=12, page_size=24)
        self.assertEqual(last["total"], 280)
        self.assertEqual((last["range_start"], last["range_end"]), (265, 280))

    def test_retrieval_latency_after_warmup(self) -> None:
        self.app.answer_service.answer("眼睛干涩")
        elapsed = []
        for query in ("眼睛干涩", "久坐腰疼", "鼠标手怎么缓解"):
            started = time.perf_counter()
            self.app.answer_service.answer(query)
            elapsed.append((time.perf_counter() - started) * 1000)
        self.assertLess(max(elapsed), 100)

    def test_out_of_scope_does_not_invent(self) -> None:
        payload = self.app.answer_service.answer("今天天气怎么样")
        self.assertEqual(payload["status"], "out_of_scope")
        self.assertIsNone(payload["primary"])

    def test_natural_discomfort_and_clarification_work_without_llm(self) -> None:
        resolved = (
            ("手腕不舒服", "C_Wrist"),
            ("长时间使用鼠标后手腕不舒服怎么办", "C_Wrist"),
            ("好困啊", "C_Fatigue"),
        )
        for query, concept_id in resolved:
            with self.subTest(query=query):
                payload = self.app.answer_service.answer(query, enable_llm=False)
                self.assertEqual(payload["status"], "ok")
                self.assertEqual(payload["primary"]["concept_id"], concept_id)
                self.assertFalse(payload["llm"]["used"])

        for query in ("手腕", "腿不舒服", "眼睛不舒服", "不舒服"):
            with self.subTest(query=query):
                payload = self.app.answer_service.answer(query, enable_llm=False)
                self.assertEqual(payload["status"], "needs_clarification")
                self.assertTrue(payload["analysis"]["in_domain_hint"])
                self.assertTrue(payload["clarification"]["options"])
                self.assertFalse(payload["llm"]["used"])

        outside = self.app.answer_service.answer("今天天气怎么样", enable_llm=False)
        self.assertEqual(outside["status"], "out_of_scope")
        self.assertFalse(outside["analysis"]["in_domain_hint"])

        conversation = self.app.create_conversation()
        first = self.app.ask("手腕", conversation["conversation_id"])
        follow_up = self.app.ask("发麻", conversation["conversation_id"])
        self.assertEqual(first["status"], "needs_clarification")
        self.assertEqual(follow_up["status"], "ok")
        self.assertEqual(follow_up["primary"]["concept_id"], "C_Wrist")
        self.assertTrue(follow_up["context"]["used_for_retrieval"])
        self.assertFalse(follow_up["llm"]["used"])

    def test_abdominal_colloquial_terms_use_digestive_clarification(self) -> None:
        for query in ("疼肚子", "肚子疼", "腹部不舒服", "内脏不舒服"):
            with self.subTest(query=query):
                payload = self.app.answer_service.answer(query, enable_llm=False)
                self.assertEqual(payload["status"], "needs_clarification")
                clarification = payload["clarification"]
                self.assertEqual(clarification["normalized_focus"], "腹部/消化相关")
                labels = {option["label"] for option in clarification["options"]}
                self.assertIn("胀气、腹胀或饭后胀", labels)
                self.assertIn("便秘或排便困难", labels)
                self.assertNotIn("眼睛", labels)
                self.assertNotIn("手腕或手部", labels)
                self.assertFalse(payload["llm"]["used"])

        resolved = (
            ("肚子胀、腹胀或饭后胀怎么办", "C_Bloating"),
            ("便秘或排便困难怎么办", "C_Constipation"),
            ("肚子大或腰围增加怎么调整", "C_Sedentary_Weight"),
        )
        for query, concept_id in resolved:
            with self.subTest(query=query):
                payload = self.app.answer_service.answer(query, enable_llm=False)
                self.assertEqual(payload["status"], "ok")
                self.assertEqual(payload["primary"]["concept_id"], concept_id)

    def test_semantic_synonyms_long_queries_and_typos_are_recalled(self) -> None:
        cases = (
            ("久坐之后感觉屁股变大了怎么变回去", "ok", "C_Sedentary_Weight"),
            ("手腕转动不灵活", "ok", "C_Wrist"),
            ("手腕转动不灵货", "ok", "C_Wrist"),
            ("下枝酸痛怎么办", "ok", "C_Leg_Cramp"),
            (
                "我每天在办公室连续坐很久最近两条腿总是酸痛发紧休息后会好一些有什么日常调整办法",
                "ok",
                "C_Leg_Cramp",
            ),
        )
        for query, status, concept_id in cases:
            with self.subTest(query=query):
                payload = self.app.answer_service.answer(query, enable_llm=False)
                self.assertEqual(payload["status"], status)
                self.assertEqual(payload["primary"]["concept_id"], concept_id)

    def test_medically_sensitive_synonyms_route_to_evidence_boundary(self) -> None:
        cases = (
            ("电脑看多了眼睛痛这是提示我要近视吗", "K304"),
            ("上班坐久了发现下肢无力有没有好的解决方法", "K348"),
        )
        for query, record_id in cases:
            with self.subTest(query=query):
                payload = self.app.answer_service.answer(query, enable_llm=False)
                self.assertEqual(payload["status"], "boundary_evidence")
                self.assertEqual(payload["primary"]["record_id"], record_id)


if __name__ == "__main__":
    unittest.main()
