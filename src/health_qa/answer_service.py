from __future__ import annotations

from collections import OrderedDict
from dataclasses import replace
from datetime import datetime, timezone
import re
import threading
import time
from typing import Any
from uuid import uuid4

from .llm import DisabledLLMProvider, LLMProvider
from .models import (
    EvidenceLink,
    LLMEvidence,
    LLMGenerationResult,
    LLMIntentCandidate,
    LLMIntentResult,
    LLMQueryConcept,
    LLMQueryUnderstandingResult,
)
from .retrieval import HybridRetriever, QueryAnalysis


GENERAL_DISCLAIMER = "本系统仅提供久坐亚健康科普信息，不能替代医生诊断或治疗。症状持续、加重或影响日常生活时，请及时就医。"
MEDICATION_DISCLAIMER = "检测到用药相关表达：本系统不推荐具体药物或剂量，仅展示非诊疗性的健康科普信息。"
CONTEXT_REFERENCE_PATTERN = re.compile(
    r"这个|那个|这种|上述|刚才|前面|它|继续|还有|再说说|那要|那么|具体怎么|怎么做|多久|几次|频率"
)
FAILED_INTERVENTION_PATTERN = re.compile(
    r"还是|仍然|仍旧|依旧|没效果|没用|不管用|未缓解|越来越疼|更疼|加重"
)
TRIED_ACTION_PATTERN = re.compile(r"已经|已做|做过|试过|用过|进行了|尝试过|练过")
ALTERNATIVE_REQUEST_PATTERN = re.compile(r"换一个|换种|其他|别的|另外|还能怎么|那怎么办|怎么办")
AMBIGUOUS_METHOD_PATTERN = re.compile(r"这个方法|那个方法|这个动作|那个动作|上述方法|它")
PERSISTENT_SYMPTOM_NOTE = (
    "你提到已尝试方案但症状仍在。本轮已不再优先重复该方案；"
    "如疼痛持续、加重或影响日常活动，请及时就医。"
)
MAX_LLM_EVIDENCE_RECORDS = 4


class AnswerService:
    def __init__(
        self,
        retriever: HybridRetriever,
        sources: dict[str, dict[str, Any]],
        concept_labels: dict[str, str],
        evidence_links: dict[str, tuple[EvidenceLink, ...]] | None = None,
        llm_provider: LLMProvider | None = None,
        generation_cache: dict[str, Any] | None = None,
    ) -> None:
        self.retriever = retriever
        self.sources = sources
        self.concept_labels = concept_labels
        self.evidence_links = evidence_links or {}
        self.llm_provider = llm_provider or DisabledLLMProvider()
        cache_settings = generation_cache or {}
        self._generation_cache_enabled = bool(cache_settings.get("enabled", True))
        self._generation_cache_max = min(
            max(int(cache_settings.get("max_entries", 128)), 1), 512
        )
        self._generation_cache_ttl = min(
            max(float(cache_settings.get("ttl_seconds", 900)), 10.0), 86400.0
        )
        self._generation_cache: OrderedDict[
            tuple[Any, ...], tuple[float, LLMGenerationResult]
        ] = OrderedDict()
        self._generation_cache_lock = threading.RLock()
        self._generation_cache_hits = 0
        self._generation_cache_misses = 0

    @staticmethod
    def _compact_context_key(context: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(" ".join(item.strip().split()).lower() for item in context[-3:])

    def _generation_key(
        self,
        query: str,
        evidence: tuple[LLMEvidence, ...],
        primary_record_id: str,
        related_record_ids: tuple[str, ...],
        conversation_context: tuple[str, ...],
    ) -> tuple[Any, ...]:
        provider_status = self.llm_provider.runtime_status()
        return (
            str(provider_status.get("selected_provider") or provider_status.get("provider") or self.llm_provider.name),
            str(provider_status.get("model", "")),
            " ".join(query.strip().split()).lower(),
            primary_record_id,
            tuple(related_record_ids),
            tuple((item.record_id, item.concept_id, item.answer) for item in evidence),
            self._compact_context_key(conversation_context),
        )

    def _generate_with_cache(
        self,
        query: str,
        evidence: tuple[LLMEvidence, ...],
        primary_record_id: str,
        related_record_ids: tuple[str, ...],
        conversation_context: tuple[str, ...],
    ) -> LLMGenerationResult:
        key = self._generation_key(
            query,
            evidence,
            primary_record_id,
            related_record_ids,
            conversation_context,
        )
        now = time.monotonic()
        if self._generation_cache_enabled:
            with self._generation_cache_lock:
                cached = self._generation_cache.get(key)
                if cached is not None and now - cached[0] <= self._generation_cache_ttl:
                    self._generation_cache.move_to_end(key)
                    self._generation_cache_hits += 1
                    return replace(
                        cached[1],
                        status="cache_hit",
                        latency_ms=0,
                        note="复用本次运行中已经通过证据校验的 AI 整理结果",
                    )
                if cached is not None:
                    self._generation_cache.pop(key, None)
                self._generation_cache_misses += 1
        generation = self.llm_provider.generate(
            query,
            evidence,
            primary_record_id,
            related_record_ids,
            conversation_context,
        )
        if self._generation_cache_enabled and generation.used and generation.evidence_verified:
            with self._generation_cache_lock:
                self._generation_cache[key] = (now, generation)
                self._generation_cache.move_to_end(key)
                while len(self._generation_cache) > self._generation_cache_max:
                    self._generation_cache.popitem(last=False)
        return generation

    def generation_cache_stats(self) -> dict[str, Any]:
        with self._generation_cache_lock:
            return {
                "enabled": self._generation_cache_enabled,
                "entries": len(self._generation_cache),
                "hits": self._generation_cache_hits,
                "misses": self._generation_cache_misses,
                "ttl_seconds": int(self._generation_cache_ttl),
            }

    def _enrich_evidence(self, item: dict[str, Any]) -> dict[str, Any]:
        links = self.evidence_links.get(item["record_id"], ())
        item["evidence"] = [
            {
                "evidence_id": link.evidence_id,
                "source_id": link.source_id,
                "locator": link.locator,
                "support_scope": link.support_scope,
                "evidence_note": link.evidence_note,
                "evidence_level": link.evidence_level,
                "directness": link.directness,
                "review_status": link.review_status,
                "review_date": link.review_date,
            }
            for link in links
        ]
        return item

    @staticmethod
    def _analysis_dict(analysis: QueryAnalysis) -> dict[str, Any]:
        return {
            "normalized": analysis.normalized,
            "tokens": list(analysis.tokens),
            "expanded_terms": list(analysis.expanded_terms),
            "alias_matches": list(analysis.alias_matches),
            "negated_terms": list(analysis.negated_terms),
            "medication_intent": analysis.medication_intent,
            "clinical_intents": list(analysis.clinical_intents),
            "red_flags": list(analysis.red_flags),
            "concept_candidates": list(analysis.concept_candidates),
            "solution_candidates": list(analysis.solution_candidates),
            "negated_concepts": list(analysis.negated_concepts),
            "partial_concepts": list(analysis.partial_concepts),
            "body_terms": list(analysis.body_terms),
            "symptom_terms": list(analysis.symptom_terms),
            "domain_terms": list(analysis.domain_terms),
            "ambiguous_terms": list(analysis.ambiguous_terms),
            "normalized_terms": list(analysis.normalized_terms),
            "fuzzy_matches": list(analysis.fuzzy_matches),
            "clinical_matches": list(analysis.clinical_matches),
            "clauses": list(analysis.clauses),
            "detected_intents": list(analysis.detected_intents),
            "semantic_anchor": analysis.semantic_anchor,
            "in_domain_hint": analysis.in_domain_hint,
            "needs_clarification": analysis.needs_clarification,
            "clarification_reason": analysis.clarification_reason,
            "understanding_source": analysis.understanding_source,
        }

    @staticmethod
    def _compact_terms(terms: tuple[str, ...]) -> list[str]:
        compact: list[str] = []
        for term in sorted(dict.fromkeys(terms), key=lambda value: (-len(value), value)):
            if any(term in existing for existing in compact):
                continue
            compact.append(term)
        return compact[:3]

    def _clarification_payload(self, analysis: QueryAnalysis) -> dict[str, Any]:
        concept_ids = set(analysis.partial_concepts)
        body_terms = self._compact_terms(analysis.body_terms)
        recognized = body_terms or self._compact_terms(analysis.domain_terms)
        normalized_focus = ""

        if concept_ids & {"C_Wrist", "C_Thumb_Hand"}:
            normalized_focus = "手腕/手部"
            options = [
                ("疼痛或酸痛", "手腕疼痛或酸痛怎么办"),
                ("发麻或刺痛", "手腕发麻或刺痛怎么办"),
                ("僵硬、转动不灵活", "手腕僵硬或转动不灵活怎么办"),
                ("明显无力、影响抓握", "手腕明显无力或影响抓握"),
            ]
        elif concept_ids & {"C_Leg_Swelling", "C_Leg_Cramp", "C_DVT_Concern"}:
            normalized_focus = "下肢"
            options = [
                ("酸痛、发紧或抽筋", "腿酸痛发紧或抽筋怎么办"),
                ("肿胀或沉重", "腿肿胀沉重怎么办"),
                ("突然一侧肿、热、痛", "一条腿突然肿热痛"),
                ("无力或走不稳", "下肢无力或走不稳怎么办"),
            ]
        elif concept_ids & {"C_Eye_Dry", "C_Eye_Blur"}:
            normalized_focus = "眼部"
            options = [
                ("干涩、刺痛或流泪", "眼睛干涩刺痛或流泪怎么办"),
                ("看不清或视物模糊", "看屏幕后视物模糊怎么办"),
                ("突然视力下降", "视力突然下降"),
            ]
        elif concept_ids & {"C_Headache", "C_Dizziness"}:
            normalized_focus = "头部"
            options = [
                ("头痛或发紧", "久坐工作后头痛发紧怎么办"),
                ("头晕或站不稳", "工作时头晕或站不稳怎么办"),
                ("突然剧烈头痛", "突然剧烈头痛"),
            ]
        elif concept_ids & {"C_Bloating", "C_Constipation"}:
            normalized_focus = "腹部/消化相关"
            options = [
                ("胀气、腹胀或饭后胀", "肚子胀、腹胀或饭后胀怎么办"),
                ("便秘或排便困难", "便秘或排便困难怎么办"),
                ("肚子变大、腰围或体重变化", "肚子大或腰围增加怎么调整"),
                ("持续或明显腹痛、呕吐", "持续腹痛或呕吐，需要就医吗"),
            ]
        else:
            options = [
                ("肩颈或腰背", "肩颈或腰背疼痛僵硬怎么办"),
                ("眼睛", "眼睛干涩或看不清怎么办"),
                ("手腕或手部", "手腕疼痛或发麻怎么办"),
                ("腿或脚", "腿酸痛、抽筋或肿胀怎么办"),
                ("疲劳、犯困", "工作时经常犯困没精神怎么办"),
            ]

        if recognized:
            target = "、".join(recognized)
            option_text = "、".join(f"“{label}”" for label, _query in options)
            normalization_note = (
                f"（归入“{normalized_focus}”）" if normalized_focus else ""
            )
            question = (
                f"我识别到你在说“{target}”{normalization_note}，"
                "但现在还不能确定具体是哪种不适。"
                f"请补充更接近{option_text}中的哪一种。"
            )
        else:
            question = (
                "我知道你在描述身体不舒服，但还不知道具体部位和感觉。"
                "请补充哪里不舒服，以及更接近疼、麻、酸胀、僵硬、无力还是其他感觉。"
            )
        return {
            "reason": analysis.clarification_reason or "insufficient_domain_detail",
            "recognized_terms": recognized,
            "normalized_focus": normalized_focus,
            "concept_ids": list(analysis.partial_concepts),
            "question": question,
            "options": [
                {"label": label, "query": query} for label, query in options
            ],
        }

    def _base_payload(
        self,
        query: str,
        mode: str,
        conversation_id: str,
        conversation_context: tuple[str, ...],
        enable_llm: bool,
    ) -> dict[str, Any]:
        provider_status = self.llm_provider.runtime_status()
        return {
            "request_id": uuid4().hex[:12],
            "created_at": datetime.now(timezone.utc).isoformat(),
            "query": query,
            "conversation_id": conversation_id,
            "mode": mode,
            "features": {
                "ontology_enabled": mode == "ontology_enhanced",
                "llm_enabled": enable_llm,
            },
            "context": {
                "available_turns": len(conversation_context),
                "used_for_retrieval": False,
                "passed_to_llm": False,
                "reference_queries": list(conversation_context[-3:]),
            },
            "dialogue_understanding": {
                "intent": "standalone",
                "source": "deterministic",
                "used_previous_topic": False,
                "tried_record_ids": [],
                "excluded_record_ids": [],
                "preferred_record_ids": [],
                "llm": {
                    "used": False,
                    "status": "not_invoked",
                    "note": "本轮无需模型意图解析",
                },
            },
            "generated_answer": None,
            "boundary": None,
            "clarification": None,
            "query_understanding": {
                "used": False,
                "provider": self.llm_provider.name,
                "model": provider_status.get("model", ""),
                "status": "not_invoked",
                "concept_ids": [],
                "intent": "direct",
                "confidence": "low",
                "needs_clarification": False,
                "latency_ms": None,
                "note": "本地语义框架已先行处理，本轮无需模型补充解析",
            },
            "llm": {
                "used": False,
                "provider": self.llm_provider.name,
                "model": provider_status.get("model", ""),
                "status": "not_invoked",
                "note": "本请求未进入模型证据约束生成阶段",
            },
        }

    @staticmethod
    def _should_use_context(query: str, context: tuple[str, ...]) -> bool:
        return bool(context and len(query.strip()) <= 40 and CONTEXT_REFERENCE_PATTERN.search(query))

    @staticmethod
    def _previous_turn_candidates(
        conversation_turns: tuple[dict[str, Any], ...],
    ) -> tuple[dict[str, Any], ...]:
        if not conversation_turns:
            return ()
        previous = conversation_turns[-1]
        candidates: list[dict[str, Any]] = []
        primary = previous.get("primary")
        if isinstance(primary, dict) and primary.get("record_id"):
            candidates.append({**primary, "dialogue_role": "primary"})
        for item in previous.get("related", []):
            if isinstance(item, dict) and item.get("record_id"):
                candidates.append({**item, "dialogue_role": "related"})
        return tuple(candidates)

    @classmethod
    def _deterministic_dialogue_plan(
        cls,
        query: str,
        current_result: dict[str, Any],
        conversation_turns: tuple[dict[str, Any], ...],
    ) -> dict[str, Any]:
        candidates = cls._previous_turn_candidates(conversation_turns)
        failure_cue = bool(FAILED_INTERVENTION_PATTERN.search(query))
        tried_cue = bool(TRIED_ACTION_PATTERN.search(query))
        alternative_cue = bool(ALTERNATIVE_REQUEST_PATTERN.search(query))
        ambiguous_reference = bool(AMBIGUOUS_METHOD_PATTERN.search(query))
        plan: dict[str, Any] = {
            "intent": "standalone",
            "apply": False,
            "ambiguous": False,
            "candidate_record_ids": (),
            "tried_record_ids": (),
            "preferred_record_ids": (),
            "background_record_ids": (),
            "resolved_query": query,
        }
        if not candidates or not failure_cue:
            return plan
        candidate_ids = tuple(dict.fromkeys(str(item["record_id"]) for item in candidates))
        solution_ids = tuple(
            str(item["record_id"])
            for item in candidates
            if item.get("dialogue_role") == "related"
            and item.get("record_kind") == "solution"
        )
        # 用户明确说某个动作无效时，优先给出“停止加码/保持耐受活动”类方案，
        # 再给工位与节奏方案；不能简单沿用上一轮展示顺序。
        if tried_cue and any(cue in query for cue in ("动作", "拉伸", "扭转", "训练", "练")):
            by_id = {str(item["record_id"]): item for item in candidates}

            def alternative_priority(record_id: str) -> tuple[int, int]:
                item = by_id.get(record_id, {})
                content = f"{item.get('title', '')}{item.get('answer', '')}"
                preferred = any(
                    cue in content
                    for cue in ("保持日常活动", "停止", "暂时减少", "不要继续", "避免加大")
                )
                repeated_action = any(cue in content for cue in ("扭转", "拉伸动作", "加大幅度"))
                return (0 if preferred else 2 if repeated_action else 1, solution_ids.index(record_id))

            solution_ids = tuple(sorted(solution_ids, key=alternative_priority))
        current_direct_ids = {
            hit.record.record_id for hit in current_result.get("direct", [])
        }
        tried_ids = tuple(record_id for record_id in solution_ids if record_id in current_direct_ids)
        previous_query = str(conversation_turns[-1].get("query", "")).strip()
        plan.update(
            intent="alternative_after_failed_intervention",
            ambiguous=bool(
                not tried_ids and (ambiguous_reference or tried_cue or alternative_cue)
            ),
            candidate_record_ids=candidate_ids,
            tried_record_ids=tried_ids,
            preferred_record_ids=tuple(
                record_id for record_id in solution_ids if record_id not in tried_ids
            ),
            background_record_ids=tuple(
                str(item["record_id"])
                for item in candidates
                if item.get("dialogue_role") == "primary"
            ),
            resolved_query=f"{previous_query}；用户补充：{query}" if previous_query else query,
        )
        # 用户明确说“已经做过……还是疼”时，即使其动作不是上一轮展示的
        # 某个 record_id，也应沿用上一轮症状语境并优先给出尚未尝试的方案。
        # record_id 只用于可验证的排除；无法精确映射的动作不会被伪造为某条记录。
        plan["apply"] = bool(
            solution_ids
            and (tried_cue or alternative_cue)
            and (tried_ids or tried_cue)
        )
        return plan

    @staticmethod
    def _immutable_evidence(items: list[dict[str, Any]]) -> tuple[LLMEvidence, ...]:
        return tuple(
            LLMEvidence(
                record_id=item["record_id"],
                source_id=item["source_id"],
                concept_id=item["concept_id"],
                answer=item["answer"],
            )
            for item in items
        )

    @staticmethod
    def _apply_evidence_order(
        items: list[dict[str, Any]],
        generation: LLMGenerationResult,
    ) -> list[dict[str, Any]]:
        if not generation.used:
            return items
        by_id = {item["record_id"]: item for item in items}
        prioritized = [by_id[record_id] for record_id in generation.ordered_related_ids]
        prioritized_ids = set(generation.ordered_related_ids)
        return [*prioritized, *[item for item in items if item["record_id"] not in prioritized_ids]]

    def answer(
        self,
        query: str,
        *,
        conversation_id: str = "",
        conversation_context: tuple[str, ...] = (),
        conversation_turns: tuple[dict[str, Any], ...] = (),
        enable_ontology: bool = True,
        enable_llm: bool = True,
    ) -> dict[str, Any]:
        ontology_active = bool(enable_ontology and self.retriever.ontology)
        mode = "ontology_enhanced" if ontology_active else "baseline"
        payload = self._base_payload(
            query,
            mode,
            conversation_id,
            conversation_context,
            enable_llm,
        )
        result = self.retriever.search(query, enable_ontology=ontology_active)
        dialogue_plan = self._deterministic_dialogue_plan(
            query, result, conversation_turns
        )
        intent_result = LLMIntentResult(
            used=False,
            provider=self.llm_provider.name,
            model=str(self.llm_provider.runtime_status().get("model", "")),
            status="not_invoked",
            note="本地规则已足够或本轮不需要歧义解析",
        )
        if (
            enable_llm
            and result["status"] in {"ok", "out_of_scope"}
            and dialogue_plan["ambiguous"]
        ):
            previous_candidates = self._previous_turn_candidates(conversation_turns)
            intent_candidates = tuple(
                LLMIntentCandidate(
                    record_id=str(item["record_id"]),
                    concept_id=str(item.get("concept_id", "")),
                    role=str(item.get("dialogue_role", "related")),
                    keywords=tuple(str(value) for value in item.get("keywords", [])),
                    answer=str(item.get("answer", "")),
                )
                for item in previous_candidates
            )
            interpreter = getattr(self.llm_provider, "interpret", None)
            if interpreter is not None:
                intent_result = interpreter(
                    query, conversation_context, intent_candidates
                )
            else:
                intent_result = LLMIntentResult(
                    used=False,
                    provider=self.llm_provider.name,
                    model=str(self.llm_provider.runtime_status().get("model", "")),
                    status="unsupported",
                    note="当前 Provider 不支持对话意图解析",
                )
            payload["dialogue_understanding"]["llm"] = intent_result.to_payload()
            if (
                intent_result.used
                and intent_result.intent == "alternative_after_failed_intervention"
                and intent_result.use_previous_topic
                and intent_result.tried_record_ids
            ):
                tried_ids = tuple(intent_result.tried_record_ids)
                solution_ids = tuple(
                    str(item["record_id"])
                    for item in previous_candidates
                    if item.get("dialogue_role") == "related"
                )
                dialogue_plan.update(
                    apply=True,
                    intent=intent_result.intent,
                    tried_record_ids=tried_ids,
                    preferred_record_ids=tuple(
                        record_id for record_id in solution_ids if record_id not in tried_ids
                    ),
                )
        if dialogue_plan["apply"]:
            result = self.retriever.search(
                dialogue_plan["resolved_query"],
                enable_ontology=ontology_active,
                candidate_record_ids=dialogue_plan["candidate_record_ids"],
                excluded_record_ids=dialogue_plan["tried_record_ids"],
                preferred_record_ids=dialogue_plan["preferred_record_ids"],
            )
            payload["context"]["used_for_retrieval"] = True
            payload["dialogue_understanding"].update(
                intent=dialogue_plan["intent"],
                source="llm" if intent_result.used else "deterministic",
                used_previous_topic=True,
                tried_record_ids=list(dialogue_plan["tried_record_ids"]),
                excluded_record_ids=list(dialogue_plan["tried_record_ids"]),
                preferred_record_ids=list(dialogue_plan["preferred_record_ids"]),
            )
        if (
            result["status"] in {"needs_clarification", "out_of_scope"}
            and conversation_turns
            and conversation_turns[-1].get("status") == "needs_clarification"
        ):
            previous_query = str(
                conversation_turns[-1].get("query")
                or (conversation_context[-1] if conversation_context else "")
            ).strip()
            if previous_query:
                clarified_result = self.retriever.search(
                    f"{previous_query}主要是{query}",
                    enable_ontology=ontology_active,
                )
                if clarified_result["status"] not in {
                    "needs_clarification", "out_of_scope", "invalid"
                }:
                    result = clarified_result
                    payload["context"]["used_for_retrieval"] = True
                    payload["dialogue_understanding"].update(
                        intent="clarification_follow_up",
                        source="deterministic",
                        used_previous_topic=True,
                    )
        if (
            result["status"] == "out_of_scope"
            and self._should_use_context(query, conversation_context)
        ):
            contextual_query = f"{conversation_context[-1]}；接着问：{query}"
            contextual_result = self.retriever.search(
                contextual_query,
                enable_ontology=ontology_active,
            )
            if contextual_result["status"] == "ok":
                result = contextual_result
                payload["context"]["used_for_retrieval"] = True
        if result["status"] in {"out_of_scope", "needs_clarification"} and enable_llm:
            resolver = getattr(self.llm_provider, "understand_query", None)
            if resolver is None:
                query_understanding = LLMQueryUnderstandingResult(
                    used=False,
                    provider=self.llm_provider.name,
                    model=str(self.llm_provider.runtime_status().get("model", "")),
                    status="unsupported",
                    note="当前 Provider 不支持低置信度查询解析",
                )
            else:
                query_concepts = tuple(
                    LLMQueryConcept(
                        concept_id=concept_id,
                        label=self.concept_labels.get(concept_id, concept_id),
                        examples=self.retriever.query_lexicon.issue_patterns[concept_id].direct[:4],
                    )
                    for concept_id in self.retriever.query_concept_ids()
                )
                query_understanding = resolver(query, query_concepts)
            payload["query_understanding"] = query_understanding.to_payload()
            if (
                query_understanding.used
                and query_understanding.confidence == "high"
                and not query_understanding.needs_clarification
                and query_understanding.concept_ids
            ):
                llm_result = self.retriever.search(
                    query,
                    enable_ontology=ontology_active,
                    supplemental_concept_ids=query_understanding.concept_ids,
                    supplemental_intents=(query_understanding.intent,),
                    understanding_source="llm",
                )
                if llm_result["status"] != "out_of_scope":
                    result = llm_result
        analysis: QueryAnalysis = result["analysis"]
        payload["analysis"] = self._analysis_dict(analysis)

        if result["status"] == "invalid":
            payload.update(
                status="invalid",
                title="请输入一个具体问题",
                message="例如：久坐腰疼怎么办、鼠标手怎么缓解、眼睛干涩如何改善。",
                primary=None,
                related=[],
                sources=[],
                safety=[GENERAL_DISCLAIMER],
            )
            return payload

        if result["status"] == "safety":
            payload.update(
                status="safety",
                title="建议优先寻求专业医疗帮助",
                message=(
                    "你的描述包含需要谨慎处理的信号。本系统不能判断严重程度；如症状突然出现、明显加重，"
                    "或伴随意识、呼吸、活动能力异常，请立即联系当地急救服务或尽快就医。"
                ),
                primary=None,
                related=[],
                sources=[],
                safety=[GENERAL_DISCLAIMER],
            )
            return payload

        if result["status"] == "needs_clarification":
            clarification = self._clarification_payload(analysis)
            if payload["query_understanding"].get("status") == "not_invoked":
                payload["query_understanding"].update(
                    status="deterministic_clarification",
                    needs_clarification=True,
                    note="本地规则识别到领域内表达，但信息不足；本轮未调用 LLM",
                )
                payload["llm"].update(
                    status="not_invoked_clarification",
                    note="本地已决定先追问补充信息，本轮未调用大模型",
                )
            else:
                payload["llm"].update(
                    status="query_understanding_only",
                    note="AI 已尝试语义归类，但信息仍不足；为避免猜测，先请用户补充",
                )
            payload.update(
                status="needs_clarification",
                title="先确认一下你的具体感觉",
                message=clarification["question"],
                clarification=clarification,
                primary=None,
                related=[],
                sources=[],
                safety=[GENERAL_DISCLAIMER],
            )
            return payload

        if result["status"] == "out_of_scope":
            payload.update(
                status="out_of_scope",
                title="这个问题超出了当前知识范围",
                message=(
                    "我目前只覆盖办公室久坐相关的肩颈、腰背、眼疲劳、手腕、下肢循环、便秘、疲劳等科普内容。"
                    "我不会根据不相关关键词编造答案。"
                ),
                primary=None,
                related=[],
                sources=[],
                safety=[GENERAL_DISCLAIMER],
            )
            return payload

        if result["status"] == "medical_boundary":
            payload.update(
                status="medical_boundary",
                title="这个问题需要由医疗专业人员判断",
                message=(
                    "你询问了药物、诊断、手术或治疗方案。为避免误导，本系统不会推荐具体药物、剂量、"
                    "诊断结论或临床治疗，请咨询正规医疗机构。"
                ),
                primary=None,
                related=[],
                sources=[],
                safety=[GENERAL_DISCLAIMER],
            )
            return payload

        if result["status"] == "boundary_evidence":
            primary_hit = result["direct"][0]
            primary = self._enrich_evidence(primary_hit.to_dict(
                self.sources.get(primary_hit.record.source_id, {}),
                self.concept_labels.get(
                    primary_hit.record.concept_id, primary_hit.record.concept_id
                ),
            ))
            boundary_ids = list(result.get("boundary_ids", []))
            boundary_messages = [
                self.retriever.ontology.boundary_messages.get(boundary_id, "")
                for boundary_id in boundary_ids
                if self.retriever.ontology
            ]
            boundary_messages = [message for message in boundary_messages if message]
            safety = [*boundary_messages, GENERAL_DISCLAIMER]
            if analysis.medication_intent:
                safety.insert(0, MEDICATION_DISCLAIMER)
            source = {
                "source_id": primary["source_id"],
                **self.sources.get(primary["source_id"], {}),
            }
            payload["llm"].update(
                status="not_invoked_boundary",
                note="本体触发医学边界；为避免扩写诊疗内容，本轮不调用 LLM",
            )
            payload.update(
                status="boundary_evidence",
                title="已匹配到需要谨慎处理的情况",
                message=(
                    "本体把这条知识标记为需要专业判断。下面仅展示原始科普记录和来源，"
                    "不据此作出诊断、处方或治疗结论。"
                ),
                confidence=self.retriever.confidence(primary_hit.score),
                concepts=[
                    {
                        "concept_id": primary_hit.record.concept_id,
                        "label": self.concept_labels.get(
                            primary_hit.record.concept_id,
                            primary_hit.record.concept_id,
                        ),
                    }
                ],
                primary=primary,
                related=[],
                sources=[source],
                safety=safety,
                boundary={
                    "triggered": True,
                    "boundary_ids": boundary_ids,
                    "messages": boundary_messages,
                },
            )
            return payload

        direct = result["direct"]
        related = result["related"]
        primary_hit = direct[0]
        supplements = [*direct[1:], *related] if len(result["concepts"]) > 1 else [*related, *direct[1:]]
        if dialogue_plan["apply"]:
            hidden_context_ids = set(dialogue_plan["background_record_ids"])
            excluded_ids = set(dialogue_plan["tried_record_ids"])
            supplements = [
                hit
                for hit in supplements
                if hit.record.record_id not in hidden_context_ids | excluded_ids
            ]
        primary = self._enrich_evidence(primary_hit.to_dict(
            self.sources.get(primary_hit.record.source_id, {}),
            self.concept_labels.get(primary_hit.record.concept_id, primary_hit.record.concept_id),
        ))
        supplement_dicts = [
            self._enrich_evidence(hit.to_dict(
                self.sources.get(hit.record.source_id, {}),
                self.concept_labels.get(hit.record.concept_id, hit.record.concept_id),
            ))
            for hit in supplements
        ]
        evidence = [primary, *supplement_dicts]
        immutable_evidence = self._immutable_evidence(evidence)
        llm_evidence = immutable_evidence[:MAX_LLM_EVIDENCE_RECORDS]
        llm_evidence_ids = {item.record_id for item in llm_evidence}
        llm_related_ids = tuple(
            item["record_id"]
            for item in supplement_dicts
            if item["record_id"] in llm_evidence_ids
        )
        evidence_snapshot = tuple(
            (item.record_id, item.source_id, item.concept_id, item.answer)
            for item in immutable_evidence
        )
        if enable_llm:
            generation = self._generate_with_cache(
                query,
                llm_evidence,
                primary["record_id"],
                llm_related_ids,
                conversation_context,
            )
            payload["context"]["passed_to_llm"] = bool(conversation_context)
        else:
            provider_status = self.llm_provider.runtime_status()
            generation = LLMGenerationResult(
                used=False,
                provider=self.llm_provider.name,
                model=str(provider_status.get("model", "")),
                status="disabled_by_user",
                note="LLM 增强已由用户手动关闭，本次使用确定性本地知识回答",
                fallback_reason="disabled_by_user",
                evidence_record_ids=tuple(item.record_id for item in immutable_evidence),
            )
        supplement_dicts = self._apply_evidence_order(supplement_dicts, generation)
        if evidence_snapshot != tuple(
            (item.record_id, item.source_id, item.concept_id, item.answer)
            for item in immutable_evidence
        ):
            generation = LLMGenerationResult(
                used=False,
                provider=generation.provider,
                model=generation.model,
                status="evidence_rejected",
                note="证据不变性校验失败，已回退本地模板",
                fallback_reason="evidence_rejected",
                evidence_record_ids=tuple(item[0] for item in evidence_snapshot),
            )
            supplement_dicts = evidence[1:]
        evidence = [primary, *supplement_dicts]
        source_ids = list(dict.fromkeys(
            source_id
            for item in evidence
            for source_id in (item.get("source_ids") or [item["source_id"]])
        ))
        source_list = [
            {
                "source_id": source_id,
                **self.sources.get(source_id, {}),
                "evidence_ids": sorted({
                    link["evidence_id"]
                    for item in evidence
                    for link in item.get("evidence", [])
                    if link["source_id"] == source_id
                }),
                "record_ids": sorted({
                    item["record_id"]
                    for item in evidence
                    if source_id in (item.get("source_ids") or [item["source_id"]])
                }),
            }
            for source_id in source_ids
        ]
        safety = [GENERAL_DISCLAIMER]
        if dialogue_plan["apply"]:
            safety.insert(0, PERSISTENT_SYMPTOM_NOTE)
        if analysis.medication_intent:
            safety.insert(0, MEDICATION_DISCLAIMER)

        concept_list = [
            {
                "concept_id": concept_id,
                "label": self.concept_labels.get(concept_id, concept_id),
            }
            for concept_id in result["concepts"]
        ]
        payload.update(
            status="ok",
            title="已找到与问题相关的科普建议",
            message=(
                f"{generation.model} 已基于检索证据生成带逐段引用的整理回答；原始知识与来源保留在证据折叠区。"
                if generation.used
                else "回答内容严格来自本地知识记录；每条建议均单独标注来源。"
            ),
            confidence=self.retriever.confidence(primary_hit.score),
            concepts=concept_list,
            primary=primary,
            related=supplement_dicts,
            sources=source_list,
            safety=safety,
            generated_answer=generation.generated_answer_payload(),
            llm=generation.to_payload(),
        )
        return payload
