# 目标—实现—测试追踪

## 3.0 发布追踪

| 目标 | 实现 | 精简验收 |
|---|---|---|
| 单一主数据 | `database/master` → `build_database.py` | `build_database.py --check` |
| 逐条来源 | `record_sources.csv` / `evidence_links.csv` | 280/280 启用记录有 evidence_id |
| CSV/OWL 同步 | 统一生成 + manifest SHA-256 | `test_database_manifest_and_metrics` |
| 安全先行 | safety rules + OWL `has_boundary` | 三类急症与用药边界测试 |
| 上下文纠错 | deterministic dialogue plan | 失败拉伸转为未尝试方案 |
| 完整展示 | `/api/knowledge` 分页 | 第 12 页显示 265—280 |

以下表格保留 v2.x 实现追踪，测试名称和记录编号可能属于历史版本。

| 路线/目标 | 实现模块 | 验收证据 |
|---|---|---|
| CSV/OWL 加载与一致性 | `data_loader.py` | `test_data_validation_and_metrics` |
| 普通检索独立运行 | `retrieval.py` | `test_baseline_mode_survives_without_ontology` |
| 本体一跳增强 | `retrieval._ontology_hits` | `test_ontology_expands_only_from_selected_issue_individual` |
| 口语同义表达 | `aliases.json`、`text.py` | `test_aliases_handle_short_colloquial_queries` |
| 多概念问题 | 概念分组阈值 | `test_multi_concept_query_keeps_two_issue_concepts` |
| 否定表达 | `QueryAnalysis.negated_terms` | `test_negation_excludes_lumbar_results` |
| 超范围拒答 | `HybridRetriever.search` | `test_invalid_and_out_of_scope` |
| 药物/诊断/手术边界 | 临床意图规则 | `test_medical_boundary_refuses_drugs_diagnosis_and_surgery` |
| 红旗优先 | `RED_FLAG_PHRASES` | `test_red_flags_preempt_retrieval` |
| 逐条来源 | `SearchHit.to_dict` | `test_each_answer_item_has_its_own_source` |
| GUI 与五板块 | `web/`、API | `test_home_page_and_local_assets`、`test_navigation_panels_have_strict_hidden_rule` |
| CLI 保底 | `app.py --cli` | 交互冒烟测试 |
| 跨平台与相对路径 | `scripts/`、`Path` | `test_portability.py` |
| 大模型可选关闭 | `DisabledLLMProvider` | `test_llm_can_be_explicitly_disabled_and_is_not_a_runtime_dependency` |
| 本地 Qwen 约束生成 | `OllamaLLMProvider.generate` | `test_successful_generation_is_schema_bound_and_evidence_cited`、实机 API |
| DeepSeek 云端约束生成 | `DeepSeekLLMProvider.generate` | `test_cloud_generation_uses_official_json_contract_and_local_evidence_validation` |
| Provider/模型切换与持久化 | `SwitchableLLMProvider`、`application.update_llm_configuration` | `test_router_switches_provider_and_exposes_sanitized_statuses`、`test_application_persists_provider_and_model_without_storing_runtime_key` |
| 云端 Key 与端点安全 | `DeepSeekLLMProvider`、`POST /api/llm/config` | 缺 Key 不请求、非官方 HTTPS 端点拒绝、临时 Key 载入/清除、响应/SQLite 脱敏测试 |
| 逐段引用和核心证据 | `evidence_answer_v1` | `test_summary_must_cite_primary_evidence`、未知编号测试 |
| 模型不改写原始证据 | 冻结 `LLMEvidence` + 双层呈现 | `test_model_generates_cited_answer_without_changing_raw_evidence` |
| 危险或无支持生成拒绝 | 本地措辞、二元组和数字校验 | unsafe、ungrounded、number 三项测试 |
| 模型故障无损回退 | 探测、超时、熔断 | `test_missing_model_is_reported_without_chat_call`、`test_timeout_opens_circuit_and_second_call_does_not_retry` |
| 稳定排序 | score + record_id | `test_ranking_is_deterministic_across_fifty_runs` |
| 整串对话持久化 | `storage.conversations`、conversation_id API | `test_query_feedback_and_history_contract` |
| 省略式上下文追问 | `AnswerService._should_use_context` | `test_conversation_context_resolves_follow_up_without_becoming_evidence` |
| 明确失败干预替代 | `AnswerService._deterministic_dialogue_plan`、约束检索 | core/API 精确截图场景测试 |
| 含糊代词意图解析 | `LLMProvider.interpret`、`dialogue_intent_v1` | Ollama/DeepSeek 契约测试、真实 qwen3.5:4b |
| 已尝试方案/跨话题记录排除 | `HybridRetriever.search` candidate/excluded/preferred | K014/K012/K013 排除断言 |
| 医疗边界先于对话模型 | `AnswerService.answer` | `test_medical_boundary_preempts_context_intent_model` |
| 本体/LLM 手动开关 | `application.update_features` | `test_feature_switch_api`、两个 manual switch 测试 |
| 未引用证据内容拒绝 | `OllamaLLMProvider._validate_section` | `test_phrase_from_uncited_evidence_is_rejected` |
| 首层/审计层分离 | `web/app.js` | UI 静态测试 + 浏览器 DOM 验收 |
