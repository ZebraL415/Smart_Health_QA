# 双大模型接口与安全约束

## 当前实现

v3.2.0 提供三个实现，并由 `SwitchableLLMProvider` 在运行时路由；红旗、通用诊疗请求和 OWL `has_boundary` 命中均先于模型执行：

- `DisabledLLMProvider`：跳过模型，使用确定性本地模板。
- `OllamaLLMProvider`：调用本机 `qwen3.5:4b`，基于已检索证据生成逐段引用的整理回答。
- `DeepSeekLLMProvider`：调用官方 `https://api.deepseek.com/chat/completions`，支持 `deepseek-v4-flash` 与 `deepseek-v4-pro`。

两个真实 Provider 同时实现 `understand_query`、`interpret` 和 `generate`。`understand_query` 只在本地判定为信息不足或超范围时返回本地概念白名单；`interpret` 只在“这个动作不管用”等本地规则无法唯一解析的反馈中调用，输出 `dialogue_intent_v1`；`generate` 在约束检索完成后输出 `evidence_answer_v1`。模型默认值位于 `config/settings.json`；系统状态页可切换 Provider/DeepSeek 模型，并输入或清除本次运行的临时 Key。默认选中 DeepSeek，未设置 Key 时无损回退。Ollama 端点限制为本机回环 HTTP；DeepSeek 端点限制为官方 HTTPS 主机。`--no-llm` 可强制关闭全部模型。

## 3.2 渐进式调用

图形界面默认请求 `progressive_llm=true`。每轮先使用本地语义、CSV、OWL 和安全规则产生完整结果，然后把可增强轮次放入最多 2 个工作线、最多 8 个待处理任务的后台队列。达到上限时新问题直接保留本地结果，不会无限堆积模型请求。页面轮询随机任务 ID；最终结果使用同一 request_id 替换 SQLite 中的同一轮。用户可在模型工作时继续提问。

生成缓存仅保存 `used=true` 且 `evidence_verified=true` 的结果，默认最多 128 项、有效 15 分钟。缓存键包含 Provider、模型、问题、核心/关联 record_id、证据正文和最近上下文，不会把不同模型或不同证据的结果混用。缓存只在当前 Python 进程存在，重启即清空。

## Provider 配置

| Provider | 模型 | 凭据/环境 | 数据边界 |
|---|---|---|---|
| DeepSeek | `deepseek-v4-flash` / `deepseek-v4-pro` | 页面临时 Key 或 `DEEPSEEK_API_KEY` | 问题、最近三条用户问题、record_id/concept_id/证据正文发送到云端 |
| Ollama | `qwen3.5:4b` | 本机 Ollama | 全部保留在本机 |
| Disabled | 无 | 无 | 不发起任何模型请求 |

优先在【系统状态】的密码框中输入 Key。页面通过同源本机接口交给 Python，请求完成后立即清空输入框；Key 只保存在当前进程内存，不写入配置、浏览器存储、SQLite 或日志。如需自动读取，可选环境变量：

```bash
export DEEPSEEK_API_KEY="sk-你的密钥"   # macOS/Linux
```

```powershell
$env:DEEPSEEK_API_KEY="sk-你的密钥"  # Windows PowerShell
```

官方参考：[API 简介](https://api-docs.deepseek.com/zh-cn/)、[JSON Output](https://api-docs.deepseek.com/guides/json_mode/)、[Thinking Mode](https://api-docs.deepseek.com/guides/thinking_mode)、[计价](https://api-docs.deepseek.com/quick_start/pricing)。

## 两阶段执行链路

```text
安全与范围路由
→ 本地规则识别明确的“已尝试但无效”
→ 信息不足/零召回时，可选 understand_query 只返回概念白名单
→ 仅在代词含糊时调用 interpret，返回 dialogue_intent_v1
→ 按候选白名单排除已尝试方案、提升未尝试方案
→ CSV 约束检索
→ OWL 个体一跳扩展
→ 冻结 record_id / concept_id / source_id / answer
→ 附加最近三轮用户问题（只用于理解承接，不是证据）
→ 所选 Provider 返回 evidence_answer_v1 JSON
→ 本地逐段校验
→ AI 整理回答 + 原始知识依据
```

两个生成 Provider 都接收当前问题、最多三条最近用户问题，以及核心记录与排名最高的 3 条补充证据的 record_id、concept_id 和正文，不接收 source_id、来源标题或 URL。缩小的生成证据包用于减少时延和漏引；其余本地关联记录仍完整显示。上下文被明确标记为非证据；界面根据通过校验的 record_id 在本地重新绑定 source_id。DeepSeek 请求使用 JSON Output，禁用 thinking，再由同一套本地校验器审核。

意图阶段同样不接收 source_id、来源标题或 URL，只接收当前问题、最近问题以及上一轮核心/补充候选的 record_id、concept_id、语义类型、关键词和正文。返回对象只有 `schema_version`、`intent`、`use_previous_topic` 和 `tried_record_ids`。`tried_record_ids` 只能来自上一轮 related 候选；核心背景记录和未知编号由本地校验拒绝。意图模型不输出任何健康建议。

## 对话意图契约

```json
{
  "schema_version": "dialogue_intent_v1",
  "intent": "alternative_after_failed_intervention",
  "use_previous_topic": true,
  "tried_record_ids": ["K014"]
}
```

- 明确写出“扭转拉伸已经做过但还是疼”时，本地规则直接确定 K014，不增加模型延迟。
- 只说“这个动作不管用，换一个”时，模型可根据候选语义把“动作”解析为唯一的动作型 related 记录。
- 模型返回空数组、非法 JSON、背景主记录或未知编号时，不执行排除。
- 红旗和医疗边界请求在该阶段之前返回，不调用 `interpret` 或 `generate`。

## 输出契约

模型必须返回：

```json
{
  "schema_version": "evidence_answer_v1",
  "primary_record_id": "K006",
  "summary": {
    "text": "基于证据整理的概括",
    "evidence_ids": ["K006", "K020"]
  },
  "points": [
    {
      "text": "一个由证据直接支持的建议点",
      "evidence_ids": ["K020"]
    }
  ]
}
```

- `primary_record_id` 必须等于本地核心记录。
- summary 必须引用核心记录。
- 每个 summary/point 必须引用 1—5 个本次检索 record_id。
- 最多生成 2 个补充段落；summary 最长 360 字、每个补充段落最长 220 字，Schema 与本地代码双重限制。其余本地关联方案仍在界面完整显示。
- 模型引用顺序可用于调整下方补充卡片顺序，但未引用证据不会丢失。

## 本地二次校验

Schema 之外，程序还会检查：

1. 字段集合、类型、长度、重复段落和重复编号。
2. 所有 evidence_ids 必须属于本次冻结证据。
3. summary 必须包含核心证据；有补充证据时至少使用一条。
4. 生成段落与所引原文的中文字符二元组重合率不得低于 0.12。
5. 生成内容不得出现 URL、剂量、处方、服药、确诊、手术等高风险表达。
6. 生成文本中的数字必须原样存在于该段所引用的证据正文。
7. 若生成段落出现未引用记录中的独有连续短语，说明模型使用了内容但漏写引用，拒绝该输出。
8. 模型调用前后的原始 answer、record_id、concept_id 和 source_id 必须完全一致。

任一条件失败时，`generated_answer` 置空，页面直接展示完整本地模板和原始证据。该机制显著限制幻觉，但不能证明每个自然语言改写都医学正确，因此界面明确区分“AI 整理”和“原始知识依据”。

## 不会调用模型的请求

- 红旗症状；
- 药物、诊断、手术等医疗边界请求；
- 已被本地规则判定的真正主题外问题不会让模型直接生成回答；可选语义阶段仅能返回概念白名单。
- 空输入或纯符号。

## 可用性与降级

以下情况均自动回退，不影响核心问答：

- Ollama 未启动或模型未下载；
- DeepSeek Key 缺失/无效、余额不足、限流或网络不可用；
- DeepSeek 15 秒 / 本地 Ollama 25 秒超时、连接中断或响应超过 64 KiB；
- 非法 JSON、字段越界、未知证据、文本支持度不足或危险表达；
- 用户使用 `--no-llm`。
- 用户在系统状态页关闭 LLM 增强。
- 意图 JSON 非法、指向非 related 记录或无法确定具体已尝试方案。

失败后会短暂开启熔断，避免每次提问都重复等待。页面和 `/api/stats` 显示真实运行状态；单次回答的 `llm` 字段包含模型、耗时、回退原因、引用编号和证据校验状态。

## 隐私、计费与日志

- Ollama 模式不离开本机。DeepSeek 模式会将问题、上下文问题和最小化证据发往官方 API，因此不应输入姓名、证件号、电话或其他可识别个人信息。
- DeepSeek 是按 token 计费的 API；赠送额度或阶段性优惠不等于永久免费。
- 页面 Key 仅在当前 Python 进程内存保留；返回浏览器的只是 `credential_source` 和布尔状态，不返回 Key 本身，不持久化、不打印。
- 审计不记录完整问题、提示词、模型原始输出或生成正文。
- 审计只记录 provider、model、状态、耗时、回退原因、引用 record_id 和生成段落数量。
- 若需要完全跳过模型，使用 `--no-llm`。

## 验收状态

`qwen3.5:4b` 已在 Apple Silicon 16 GB 机器上完成真实生成与意图解析验收。“这个动作不管用，换一个”被解析为已尝试 K014，随后排除 K014、返回 K018，生成阶段也通过证据校验。DeepSeek Provider 已通过模拟官方 Chat Completions 响应的端点、请求字段、Key 隔离、两类 JSON 契约、证据校验、缺 Key 不请求、Provider/模型切换、临时 Key 载入与清除测试。本次执行环境没有真实 DeepSeek Key，因此不声称已取得真实云端响应；配置 Key 后可直接发起问答验收。
