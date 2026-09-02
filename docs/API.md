# 本地 API 合约

默认基址：`http://127.0.0.1:8765`。接口仅服务本地图形界面，不提供跨域访问。

## 问答

`POST /api/query`

```json
{"query": "鼠标手怎么缓解", "conversation_id": "c_xxxxxxxxxxxxxxxx", "progressive_llm": true}
```

返回状态：`ok`、`invalid`、`needs_clarification`、`out_of_scope`、`medical_boundary`、`boundary_evidence`、`safety`。正常回答包含 analysis、confidence、concepts、primary、related、sources、safety、dialogue_understanding、generated_answer 与 llm；每个原始答案项均有 record_id 和 source_id。

`needs_clarification` 表示已识别到领域内部位或不适，但信息不足以安全选定知识记录。此时 `clarification` 包含 reason、recognized_terms、concept_ids、question 和可点击的 `options[{label, query}]`。LLM 关闭时始终使用本地追问；LLM 开启且请求渐进式增强时，后台可先在本地概念白名单内尝试消歧，仍不能确定时保留追问。`out_of_scope` 只用于没有可信领域锚点的请求。

模型通过校验时，`generated_answer.summary` 和每个 `generated_answer.points[]` 均包含 text 与 evidence_ids。`llm` 提供 used、provider、model、status、latency_ms、fallback_reason、evidence_verified、cited_record_ids 和引用对应的展示顺序。`context` 标识可用历史轮数、是否用于补全检索以及是否传给模型。模型关闭或输出被拒绝时，`generated_answer=null`，primary/related/sources 仍完整返回。

conversation_id 可省略；省略时服务器会自动创建新对话。图形界面总是显式传递当前对话 ID。

`progressive_llm=true` 时，接口先返回本地结果。如果本轮可增强，`enhancement.state` 为 `pending`，并提供 `task_id`、`poll_url`、`poll_after_ms` 和 `local_response_ms`。客户端轮询：

`GET /api/enhancements/{task_id}`

返回 `pending`、`completed`、`fallback` 或 `failed`。完成后 `payload` 是最终问答，其 request_id 与首次本地回答一致，SQLite 中也替换同一轮而不新增重复轮次。`fallback`/`failed` 的 `payload` 保留完整本地回答。不传或传 `false` 时保持同步旧契约。

`dialogue_understanding` 包含 `intent`、`source`、`used_previous_topic`、`tried_record_ids`、`excluded_record_ids`、`preferred_record_ids` 和本次意图模型状态。`source` 为 `deterministic` 或 `llm`。当 intent 为 `alternative_after_failed_intervention` 时，已尝试编号不会再出现在 primary/related 中；模型关闭时明确表达仍可由本地规则处理。

## 对话

- `POST /api/conversations`，请求体 `{}`：新建对话。
- `GET /api/conversations?limit=50`：按最近更新时间列出本机对话、标题和轮数。
- `GET /api/conversations/{conversation_id}`：恢复该对话的全部结构化问答。
- `DELETE /api/conversations/{conversation_id}`：软删除对话；正常列表和详情接口不再返回，响应包含 `recoverable=true`。

已有 v2.2 单次问答在数据库迁移时会各自转换为一条历史对话，不丢失 response_json。

## 增强开关

`POST /api/features`

```json
{"ontology_enabled": false}
```

或：

```json
{"llm_enabled": true}
```

增强开关值必须为布尔值，保存在本机 SQLite。OWL 不可用时不能强行开启本体增强；启动时使用 `--no-llm` 的进程不能在运行中开启 LLM。

## LLM 配置

`POST /api/llm/config`

切换 Provider：

```json
{"provider": "deepseek"}
```

选择 DeepSeek 模型并载入临时 Key：

```json
{
  "provider": "deepseek",
  "model": "deepseek-v4-flash",
  "api_key": "sk-..."
}
```

清除当前进程内的临时 Key：

```json
{"provider": "deepseek", "clear_api_key": true}
```

该接口只接受本机回环连接。`provider` 允许 `deepseek` 或 `ollama`；DeepSeek 模型允许 `deepseek-v4-flash` 或 `deepseek-v4-pro`。Provider 和模型写入本机 SQLite；`api_key` 只放入当前 Python 进程内存，不写入 SQLite、配置或日志，也不随响应返回。`clear_api_key` 只清除临时 Key，不能修改进程启动时的 `DEEPSEEK_API_KEY` 环境变量。

`GET /api/stats` 的 `llm.providers` 给出两个 Provider 的脱敏状态，`selected_provider` 表示当前路由，`model_options` 表示允许的模型，`credential_source` 只会是 `session`/`environment`/`none`。未设置 Key 时仍可选中 DeepSeek，但单次问答会返回 `missing_api_key` 并使用确定性本地结果。

## 反馈

`POST /api/feedback`

```json
{"request_id": "请求编号", "rating": "helpful", "comment": "可选短评"}
```

rating 仅允许 `helpful` 或 `unhelpful`。

## 浏览与状态

- `GET /api/health`：健康检查、核心指标与 Ollama / DeepSeek 运行状态。
- `GET /api/system`：数据校验和系统状态。
- `GET /api/knowledge?search=鼠标手&source=S002&limit=30`：知识浏览。
- `GET /api/ontology`：本体类、180 条 `relieved_by` 与 180 条 `has_boundary` 关系。
- `GET /api/sources`：来源及覆盖记录数。
- `GET /api/history?limit=20`：兼容旧界面的本机最近单轮交互；新版界面使用 conversations 接口。

POST 请求要求 `application/json` 且不超过 16 KB；问题最长处理 500 字符。
