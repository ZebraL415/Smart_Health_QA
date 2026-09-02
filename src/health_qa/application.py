from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import copy
from datetime import datetime, timezone
import xml.etree.ElementTree as ET
from pathlib import Path
import threading
import time
from typing import Any
from uuid import uuid4

from .audit import AuditLogger
from .answer_service import AnswerService
from .data_loader import load_evidence_links, load_json, load_knowledge, load_ontology, load_safety_rules, validate_data, verify_manifest
from .llm import LLMProvider, SwitchableLLMProvider, create_llm_provider
from .retrieval import HybridRetriever
from .storage import InteractionStore


class HealthQAApplication:
    def __init__(
        self,
        project_root: Path,
        enable_ontology: bool = True,
        enable_llm: bool | None = None,
        llm_provider: LLMProvider | None = None,
    ) -> None:
        self.project_root = project_root.resolve()
        self.settings = load_json(self.project_root / "config" / "settings.json")
        self.sources = load_json(self.project_root / "config" / "sources.json")
        self.aliases = load_json(self.project_root / "config" / "aliases.json")
        self.concept_labels = load_json(self.project_root / "config" / "concepts.json")
        self.query_lexicon = load_json(self.project_root / "config" / "query_lexicon.json")
        semantic_routes_path = self.project_root / "config" / "semantic_routes.json"
        self.semantic_routes = load_json(semantic_routes_path) if semantic_routes_path.exists() else {}
        self.data_manifest = load_json(self.project_root / "data" / "manifest.json")
        self.manifest_verification = verify_manifest(self.project_root, self.data_manifest)
        self.records = load_knowledge(self.project_root / "data" / "knowledge.csv")
        self.evidence_links = load_evidence_links(self.project_root / "data" / "evidence_links.csv")
        self.safety_rules = load_safety_rules(self.project_root / "data" / "safety_rules.csv")
        self.store = InteractionStore(self.project_root / "runtime" / "health_qa.sqlite3")
        self.ontology_error = ""
        self.ontology = None
        if enable_ontology:
            try:
                self.ontology = load_ontology(self.project_root / "data" / "health_ontology.owl")
            except (OSError, ValueError, ET.ParseError) as exc:
                self.ontology_error = str(exc)

        self.validation = validate_data(self.records, self.ontology, self.sources)
        if not self.manifest_verification["ok"]:
            self.validation["ok"] = False
            self.validation["errors"].extend(self.manifest_verification["errors"])
        missing_evidence_rows = sorted(set(self.records) - set(self.evidence_links))
        if missing_evidence_rows:
            self.validation["ok"] = False
            self.validation["errors"].append("运行证据表缺少记录：" + ",".join(missing_evidence_rows))
        self.retriever = HybridRetriever(
            records=self.records,
            ontology=self.ontology,
            aliases=self.aliases,
            settings=self.settings["retrieval"],
            query_lexicon=self.query_lexicon,
            safety_rules=self.safety_rules,
            semantic_routes=self.semantic_routes,
        )
        self.llm_provider = llm_provider or create_llm_provider(
            self.settings.get("llm", {}),
            enabled_override=enable_llm,
        )
        self.answer_service = AnswerService(
            retriever=self.retriever,
            sources=self.sources,
            concept_labels=self.concept_labels,
            evidence_links=self.evidence_links,
            llm_provider=self.llm_provider,
            generation_cache=self.settings.get("llm", {}).get("generation_cache", {}),
        )
        self.audit = AuditLogger(self.project_root / "logs" / "audit.jsonl")
        progressive = self.settings.get("llm", {}).get("progressive", {})
        self._progressive_enabled = bool(progressive.get("enabled", True))
        self._enhancement_ttl = min(
            max(float(progressive.get("task_ttl_seconds", 900)), 60.0), 86400.0
        )
        self._enhancement_workers = min(
            max(int(progressive.get("max_workers", 2)), 1), 4
        )
        self._enhancement_max_pending = min(
            max(int(progressive.get("max_pending_tasks", 8)), self._enhancement_workers),
            32,
        )
        self._enhancement_executor = ThreadPoolExecutor(
            max_workers=self._enhancement_workers,
            thread_name_prefix="healthqa-llm",
        )
        self._enhancement_lock = threading.RLock()
        self._enhancements: dict[str, dict[str, Any]] = {}
        self._feature_lock = threading.RLock()
        llm_provider_preference = self.store.get_setting("llm_provider")
        if (
            isinstance(self.llm_provider, SwitchableLLMProvider)
            and isinstance(llm_provider_preference, str)
            and llm_provider_preference in self.llm_provider.provider_names()
        ):
            self.llm_provider.select(llm_provider_preference)
        if isinstance(self.llm_provider, SwitchableLLMProvider):
            for provider_name in self.llm_provider.provider_names():
                model_preference = self.store.get_setting(f"llm_model_{provider_name}")
                if isinstance(model_preference, str):
                    try:
                        self.llm_provider.configure_provider(provider_name, model=model_preference)
                    except ValueError:
                        pass
        provider_status = self.llm_provider.runtime_status()
        ontology_preference = self.store.get_setting("ontology_enabled")
        llm_preference = self.store.get_setting("llm_enabled")
        ontology_default = bool(self.ontology)
        llm_default = bool(provider_status.get("configured") or provider_status.get("enabled"))
        selected_provider = str(
            provider_status.get("selected_provider") or provider_status.get("provider") or self.llm_provider.name
        )
        self._features = {
            "ontology_enabled": bool(self.ontology) and (
                False
                if not enable_ontology
                else bool(ontology_preference)
                if isinstance(ontology_preference, bool)
                else ontology_default
            ),
            "llm_enabled": llm_default and (
                False
                if enable_llm is False
                else True
                if enable_llm is True and llm_default
                else bool(llm_preference)
                if isinstance(llm_preference, bool)
                else llm_default
            ),
            "llm_provider": selected_provider,
        }

    def feature_settings(self) -> dict[str, Any]:
        with self._feature_lock:
            features = dict(self._features)
        provider_status = self.llm_provider.runtime_status()
        selected_provider = str(
            provider_status.get("selected_provider") or provider_status.get("provider") or ""
        )
        provider_names = list(provider_status.get("providers", {}).keys())
        if not provider_names and selected_provider:
            provider_names = [selected_provider]
        return {
            **features,
            "ontology_available": self.ontology is not None,
            "llm_available": bool(provider_status.get("configured") or provider_status.get("enabled")),
            "llm_providers": provider_names,
        }

    def update_features(self, changes: dict[str, Any]) -> dict[str, Any]:
        allowed = {"ontology_enabled", "llm_enabled", "llm_provider"}
        if not changes or any(key not in allowed for key in changes):
            raise ValueError("仅支持 ontology_enabled、llm_enabled 与 llm_provider")
        boolean_changes = {
            key: value for key, value in changes.items() if key != "llm_provider"
        }
        if any(not isinstance(value, bool) for value in boolean_changes.values()):
            raise ValueError("增强开关必须是布尔值")
        provider_change = changes.get("llm_provider")
        if provider_change is not None and not isinstance(provider_change, str):
            raise ValueError("llm_provider 必须是字符串")
        if provider_change is not None:
            if not isinstance(self.llm_provider, SwitchableLLMProvider):
                raise ValueError("当前运行实例不支持切换 LLM Provider")
            if provider_change not in self.llm_provider.provider_names():
                raise ValueError(f"不支持的 LLM Provider：{provider_change}")
        capabilities = self.feature_settings()
        if changes.get("ontology_enabled") and not capabilities["ontology_available"]:
            raise ValueError("本体文件当前不可用，无法开启本体增强")
        if changes.get("llm_enabled") and not capabilities["llm_available"]:
            raise ValueError("LLM Provider 未配置，无法开启 LLM 增强")
        with self._feature_lock:
            if provider_change is not None:
                self.llm_provider.select(provider_change)
            self._features.update(boolean_changes)
            if provider_change is not None:
                self._features["llm_provider"] = provider_change
            for key, value in changes.items():
                self.store.set_setting(key, value)
        return self.feature_settings()

    def update_llm_configuration(self, changes: dict[str, Any]) -> dict[str, Any]:
        allowed = {"provider", "model", "api_key", "clear_api_key"}
        if not changes or any(key not in allowed for key in changes):
            raise ValueError("仅支持 provider、model、api_key 与 clear_api_key")
        if not isinstance(self.llm_provider, SwitchableLLMProvider):
            raise ValueError("当前运行实例不支持 LLM 配置")
        provider = changes.get("provider", self.llm_provider.name)
        model = changes.get("model")
        api_key = changes.get("api_key")
        clear_api_key = changes.get("clear_api_key", False)
        if not isinstance(provider, str):
            raise ValueError("provider 必须是字符串")
        if model is not None and not isinstance(model, str):
            raise ValueError("model 必须是字符串")
        if api_key is not None and not isinstance(api_key, str):
            raise ValueError("api_key 必须是字符串")
        if not isinstance(clear_api_key, bool):
            raise ValueError("clear_api_key 必须是布尔值")
        with self._feature_lock:
            self.llm_provider.configure_provider(
                provider,
                model=model,
                api_key=api_key,
                clear_api_key=clear_api_key,
            )
            self.llm_provider.select(provider)
            self._features["llm_provider"] = provider
            self.store.set_setting("llm_provider", provider)
            if model is not None:
                self.store.set_setting(f"llm_model_{provider}", model)
        status = self.llm_provider.runtime_status()
        return {"features": self.feature_settings(), "llm": status}

    def _prune_enhancements_locked(self) -> None:
        now = time.monotonic()
        expired = [
            task_id
            for task_id, task in self._enhancements.items()
            if now - float(task["created_monotonic"]) > self._enhancement_ttl
        ]
        for task_id in expired:
            self._enhancements.pop(task_id, None)
        if len(self._enhancements) > 128:
            oldest = sorted(
                self._enhancements,
                key=lambda task_id: float(self._enhancements[task_id]["created_monotonic"]),
            )[: len(self._enhancements) - 128]
            for task_id in oldest:
                self._enhancements.pop(task_id, None)

    def _enhancement_public(self, task: dict[str, Any]) -> dict[str, Any]:
        payload = task.get("payload")
        return {
            "task_id": task["task_id"],
            "state": task["state"],
            "request_id": task["request_id"],
            "conversation_id": task["conversation_id"],
            "created_at": task["created_at"],
            "updated_at": task["updated_at"],
            "payload": copy.deepcopy(payload) if isinstance(payload, dict) else None,
        }

    def enhancement(self, task_id: str) -> dict[str, Any]:
        with self._enhancement_lock:
            self._prune_enhancements_locked()
            task = self._enhancements.get(task_id)
            if task is None:
                raise ValueError("增强任务不存在或已过期")
            return self._enhancement_public(task)

    def _run_enhancement(
        self,
        task_id: str,
        base_payload: dict[str, Any],
        query: str,
        conversation_id: str,
        context: tuple[str, ...],
        turn_context: tuple[dict[str, Any], ...],
        ontology_enabled: bool,
    ) -> None:
        try:
            final_payload = self.answer_service.answer(
                query,
                conversation_id=conversation_id,
                conversation_context=context,
                conversation_turns=turn_context,
                enable_ontology=ontology_enabled,
                enable_llm=True,
            )
            final_payload["request_id"] = base_payload["request_id"]
            final_payload["created_at"] = base_payload["created_at"]
            final_payload["conversation_id"] = conversation_id
            llm_used = bool(final_payload.get("llm", {}).get("used"))
            understanding_used = bool(
                final_payload.get("query_understanding", {}).get("used")
                or final_payload.get("dialogue_understanding", {}).get("llm", {}).get("used")
            )
            changed_route = final_payload.get("status") != base_payload.get("status")
            state = "completed" if llm_used or understanding_used or changed_route else "fallback"
            now = datetime.now(timezone.utc).isoformat()
            if llm_used:
                enhancement_note = "AI 整理已通过本地证据校验"
            elif understanding_used or changed_route:
                enhancement_note = (
                    "AI 已完成白名单语义理解；最终回答仍来自本地检索或追问"
                )
            else:
                enhancement_note = "模型不可用或输出未通过校验，已保留本地回答"
            final_payload["enhancement"] = {
                "requested": True,
                "strategy": "progressive_polling",
                "task_id": task_id,
                "state": state,
                "local_response_ms": base_payload.get("enhancement", {}).get("local_response_ms"),
                "cache_hit": final_payload.get("llm", {}).get("status") == "cache_hit",
                "note": enhancement_note,
                "completed_at": now,
            }
            self.store.save_interaction(final_payload, conversation_id)
            self.audit.record(final_payload)
        except Exception as exc:  # pragma: no cover - 后台线程最外层保护
            state = "failed"
            now = datetime.now(timezone.utc).isoformat()
            final_payload = copy.deepcopy(base_payload)
            final_payload["enhancement"] = {
                **final_payload.get("enhancement", {}),
                "state": state,
                "note": "后台增强失败，已保留完整本地回答",
                "completed_at": now,
            }
            final_payload["llm"] = {
                **final_payload.get("llm", {}),
                "used": False,
                "status": "background_error",
                "fallback_reason": type(exc).__name__,
                "note": "后台增强失败，已保留完整本地回答",
            }
            self.store.save_interaction(final_payload, conversation_id)
            self.audit.record(final_payload)
        with self._enhancement_lock:
            task = self._enhancements.get(task_id)
            if task is not None:
                task.update(
                    state=state,
                    updated_at=now,
                    payload=final_payload,
                )

    def ask(
        self,
        query: str,
        conversation_id: str = "",
        *,
        progressive_llm: bool = False,
    ) -> dict[str, Any]:
        if conversation_id:
            if not self.store.conversation_exists(conversation_id):
                raise ValueError("conversation_id 不存在")
        else:
            conversation_id = self.store.create_conversation()["conversation_id"]
        context = self.store.conversation_context(conversation_id, limit=3)
        turn_context = self.store.conversation_turn_context(conversation_id, limit=3)
        with self._feature_lock:
            features = dict(self._features)
        progressive_active = bool(
            progressive_llm and self._progressive_enabled and features["llm_enabled"]
        )
        started = time.perf_counter()
        payload = self.answer_service.answer(
            query[:500],
            conversation_id=conversation_id,
            conversation_context=context,
            conversation_turns=turn_context,
            enable_ontology=features["ontology_enabled"],
            enable_llm=False if progressive_active else features["llm_enabled"],
        )
        task_id = ""
        eligible = progressive_active and payload["status"] in {
            "ok", "needs_clarification", "out_of_scope"
        }
        queue_saturated = False
        if eligible:
            with self._enhancement_lock:
                self._prune_enhancements_locked()
                pending_count = sum(
                    task["state"] == "pending" for task in self._enhancements.values()
                )
                queue_saturated = pending_count >= self._enhancement_max_pending
                if not queue_saturated:
                    task_id = f"e_{uuid4().hex[:20]}"
                    now = datetime.now(timezone.utc).isoformat()
                    self._enhancements[task_id] = {
                        "task_id": task_id,
                        "state": "pending",
                        "request_id": payload["request_id"],
                        "conversation_id": conversation_id,
                        "created_at": now,
                        "updated_at": now,
                        "created_monotonic": time.monotonic(),
                        "payload": None,
                    }
        if task_id:
            local_response_ms = max(0, int((time.perf_counter() - started) * 1000))
            provider_status = self.llm_provider.runtime_status()
            payload["features"]["llm_enabled"] = True
            payload["llm"].update(
                used=False,
                provider=str(provider_status.get("selected_provider") or provider_status.get("provider") or self.llm_provider.name),
                model=str(provider_status.get("model", "")),
                status="pending",
                note="本地答案已先返回，AI 正在后台进行语义理解与证据整理",
                fallback_reason="",
            )
            payload["enhancement"] = {
                "requested": True,
                "strategy": "progressive_polling",
                "task_id": task_id,
                "poll_url": f"/api/enhancements/{task_id}",
                "poll_after_ms": 350,
                "state": "pending",
                "local_response_ms": local_response_ms,
                "cache_hit": False,
                "note": "本地结果已完成；AI 增强不会阻塞继续提问",
            }
        elif queue_saturated:
            payload["llm"].update(
                status="queue_saturated",
                note="AI 后台任务已达当前上限，本轮保留完整本地回答",
                fallback_reason="queue_saturated",
            )
            payload["enhancement"] = {
                "requested": True,
                "strategy": "progressive_polling",
                "state": "fallback",
                "note": "AI 后台正在处理其他问题；当前本地证据回答仍然有效",
            }
        else:
            payload["enhancement"] = {
                "requested": False,
                "strategy": "synchronous" if features["llm_enabled"] else "local_only",
                "state": "not_requested",
            }
        try:
            self.store.save_interaction(payload, conversation_id)
            self.audit.record(payload)
        except Exception:
            if task_id:
                with self._enhancement_lock:
                    self._enhancements.pop(task_id, None)
            raise
        if task_id:
            self._enhancement_executor.submit(
                self._run_enhancement,
                task_id,
                copy.deepcopy(payload),
                query[:500],
                conversation_id,
                context,
                turn_context,
                features["ontology_enabled"],
            )
        return payload

    def close(self) -> None:
        self._enhancement_executor.shutdown(wait=False, cancel_futures=True)

    def create_conversation(self) -> dict[str, Any]:
        return self.store.create_conversation()

    def conversations(self, limit: int = 50) -> list[dict[str, Any]]:
        return self.store.conversations(limit)

    def conversation(self, conversation_id: str) -> dict[str, Any]:
        conversation = self.store.conversation(conversation_id)
        if conversation is None:
            raise ValueError("conversation_id 不存在")
        return conversation

    def delete_conversation(self, conversation_id: str) -> dict[str, Any]:
        return self.store.delete_conversation(conversation_id)

    def feedback(self, request_id: str, rating: str, comment: str = "") -> dict[str, Any]:
        feedback_id = self.store.save_feedback(request_id, rating, comment)
        return {"ok": True, "feedback_id": feedback_id}

    def stats(self) -> dict[str, Any]:
        metrics = dict(self.validation["metrics"])
        metrics.update(self.store.counts())
        llm_status = self.llm_provider.runtime_status()
        features = self.feature_settings()
        if not features["llm_enabled"] and llm_status.get("state") != "disabled":
            llm_status = {
                **llm_status,
                "state": "manual_disabled",
                "available": False,
                "display_name": "LLM 增强已关闭",
                "note": "可在系统状态中手动开启；关闭时使用确定性本地知识回答",
            }
        llm_status["user_enabled"] = features["llm_enabled"]
        with self._enhancement_lock:
            self._prune_enhancements_locked()
            enhancement_counts = {
                state: sum(task["state"] == state for task in self._enhancements.values())
                for state in ("pending", "completed", "fallback", "failed")
            }
        return {
            "app_name": self.settings["app_name"],
            "version": self.settings["version"],
            "mode": "本体增强" if features["ontology_enabled"] and self.ontology else "基线检索",
            "ontology_available": self.ontology is not None,
            "ontology_error": self.ontology_error,
            "llm_enabled": llm_status["enabled"],
            "llm": llm_status,
            "progressive_llm": {
                "enabled": self._progressive_enabled,
                "max_workers": self._enhancement_workers,
                "max_pending_tasks": self._enhancement_max_pending,
                "tasks": enhancement_counts,
            },
            "llm_cache": self.answer_service.generation_cache_stats(),
            "features": features,
            "validation_ok": self.validation["ok"],
            "data_version": self.data_manifest["data_version"],
            "schema_version": self.data_manifest.get("schema_version", ""),
            "ontology_version": self.data_manifest.get("ontology_version", ""),
            "source_snapshot_date": self.data_manifest.get("source_snapshot_date", ""),
            "build_timestamp": self.data_manifest.get("build_timestamp", ""),
            "manifest_verification": self.manifest_verification,
            "data_review": self.data_manifest.get("review_disclosure", ""),
            "data_statistics": self.data_manifest.get("statistics", {}),
            "metrics": metrics,
        }

    def knowledge_items(
        self,
        search: str = "",
        concept_id: str = "",
        source_id: str = "",
        limit: int = 30,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        query = search.strip().lower()
        items: list[dict[str, Any]] = []
        for record in sorted(self.records.values(), key=lambda item: item.record_id):
            haystack = " ".join([*record.keywords, record.answer_summary, record.record_id]).lower()
            if query and query not in haystack:
                continue
            if concept_id and record.concept_id != concept_id:
                continue
            if source_id and source_id not in (record.source_ids or (record.source_id,)):
                continue
            evidence_items = [
                {
                    "evidence_id": link.evidence_id,
                    "source_id": link.source_id,
                    "locator": link.locator,
                    "support_scope": link.support_scope,
                    "evidence_note": link.evidence_note,
                    "evidence_level": link.evidence_level,
                    "directness": link.directness,
                    "applicability": link.applicability,
                    "boundary_note": link.boundary_note,
                    "review_status": link.review_status,
                    "review_date": link.review_date,
                    "source": self.sources.get(link.source_id, {}),
                }
                for link in self.evidence_links.get(record.record_id, ())
            ]
            items.append(
                {
                    "record_id": record.record_id,
                    "keywords": list(record.keywords),
                    "answer": record.answer_summary,
                    "concept_id": record.concept_id,
                    "concept_label": self.concept_labels.get(record.concept_id, record.concept_id),
                    "source_id": record.source_id,
                    "source": self.sources.get(record.source_id, {}),
                    "relieved_by_ids": list(record.relieved_by_ids),
                    "boundary_ids": list(record.boundary_ids),
                    "title": record.title,
                    "record_kind": record.record_kind,
                    "boundary_level": record.boundary_level,
                    "review_status": record.review_status,
                    "updated_at": record.updated_at,
                    "evidence_ids": list(record.evidence_ids),
                    "source_ids": list(record.source_ids),
                    "evidence": evidence_items,
                    "evidence_count": len(evidence_items),
                }
            )
        safe_offset = max(offset, 0)
        return items[safe_offset : safe_offset + max(limit, 1)]

    def knowledge_page(
        self,
        search: str = "",
        concept_id: str = "",
        source_id: str = "",
        page: int = 1,
        page_size: int = 24,
    ) -> dict[str, Any]:
        all_items = self.knowledge_items(search=search, concept_id=concept_id, source_id=source_id, limit=100000)
        total = len(all_items)
        safe_size = min(max(page_size, 1), 100)
        total_pages = max(1, (total + safe_size - 1) // safe_size)
        safe_page = min(max(page, 1), total_pages)
        start = (safe_page - 1) * safe_size
        return {
            "items": all_items[start : start + safe_size], "total": total, "page": safe_page,
            "page_size": safe_size, "total_pages": total_pages,
            "range_start": start + 1 if total else 0, "range_end": min(start + safe_size, total),
        }

    def source_items(self) -> list[dict[str, Any]]:
        coverage: dict[str, list[str]] = {source_id: [] for source_id in self.sources}
        evidence_counts: dict[str, int] = {source_id: 0 for source_id in self.sources}
        for record in self.records.values():
            for source_id in record.source_ids or (record.source_id,):
                coverage.setdefault(source_id, []).append(record.record_id)
        for links in self.evidence_links.values():
            for link in links:
                evidence_counts[link.source_id] = evidence_counts.get(link.source_id, 0) + 1
        return [
            {
                "source_id": source_id,
                **source,
                "record_count": len(coverage.get(source_id, [])),
                "record_ids": coverage.get(source_id, []),
                "evidence_count": evidence_counts.get(source_id, 0),
            }
            for source_id, source in sorted(self.sources.items())
        ]

    def ontology_overview(self) -> dict[str, Any]:
        if not self.ontology:
            return {"available": False, "nodes": [], "relations": [], "boundaries": []}
        child_counts: dict[str, int] = {}
        for parent in self.ontology.class_hierarchy.values():
            if parent:
                child_counts[parent] = child_counts.get(parent, 0) + 1
        nodes = [
            {
                "id": class_id,
                "label": self.concept_labels.get(class_id, class_id),
                "parent": parent,
                "children": child_counts.get(class_id, 0),
            }
            for class_id, parent in sorted(self.ontology.class_hierarchy.items())
        ]
        relations = [
            {"source": source, "target": target, "type": "relieved_by"}
            for source, targets in sorted(self.ontology.relieved_by.items())
            for target in targets
        ]
        relations.extend(
            {"source": source, "target": target, "type": "has_boundary"}
            for source, targets in sorted(self.ontology.has_boundary.items())
            for target in targets
        )
        individual_counts: dict[str, int] = {}
        for individual in self.ontology.individuals.values():
            individual_counts[individual.concept_id] = individual_counts.get(individual.concept_id, 0) + 1
        for node in nodes:
            node["individuals"] = individual_counts.get(node["id"], 0)
        boundary_record_counts: dict[str, int] = {}
        for targets in self.ontology.has_boundary.values():
            for boundary_id in targets:
                boundary_record_counts[boundary_id] = boundary_record_counts.get(boundary_id, 0) + 1
        boundary_rule_order = {"B_SELF": 0, "B_CAUTION": 1, "B_SEEK": 2, "B_EMERGENCY": 3}
        boundaries = []
        for boundary_id, message in self.ontology.boundary_messages.items():
            individual = self.ontology.individuals[boundary_id]
            rules = [
                {
                    "rule_id": rule["rule_id"],
                    "rule_type": rule["rule_type"],
                    "terms": [term.strip() for term in rule["pattern"].split("|") if term.strip()],
                    "source_id": rule["source_id"],
                }
                for rule in self.safety_rules
                if rule.get("boundary_id") == boundary_id
            ]
            boundaries.append(
                {
                    "id": boundary_id,
                    "label": individual.title or boundary_id,
                    "message": message,
                    "linked_records": boundary_record_counts.get(boundary_id, 0),
                    "rules": rules,
                    "trigger_mode": "direct_rule" if rules else "record_classification",
                }
            )
        boundaries.sort(key=lambda item: (boundary_rule_order.get(item["id"], 99), item["id"]))
        return {
            "available": True, "nodes": nodes, "relations": relations, "boundaries": boundaries,
            "summary": {
                "classes": len(nodes), "individuals": len(self.ontology.individuals),
                "relief_relations": sum(1 for item in relations if item["type"] == "relieved_by"),
                "boundary_relations": sum(1 for item in relations if item["type"] == "has_boundary"),
            },
        }
