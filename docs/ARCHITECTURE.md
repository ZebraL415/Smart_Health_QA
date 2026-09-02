# 系统架构

## 3.2 数据、检索与渐进式增强链路

`database/master` 是唯一主数据；`scripts/build_database.py` 生成运行 CSV、OWL、证据、安全规则和四个 JSON 配置（来源、别名、概念、查询语义词典），同时写入含字节数与 SHA-256 的 manifest。程序启动先验证 manifest，再比较 CSV/OWL/来源/证据/关系；网页通过分页 API 完整读取 280 条记录。旧章节记录早期架构，若与本段冲突，以 3.1 与 `database/README.md` 为准。

## 设计目标

系统以“离线可用、证据可追溯、失败可降级、跨平台可运行”为优先级。图形界面是浏览器页面，但所有业务逻辑和静态资源均由本机 Python 提供，不依赖云端服务器或前端构建链。

## 执行链路

```text
浏览器界面 / CLI
  → Python ThreadingHTTPServer
  → HealthQAApplication
      → ConversationStore（对话、最近三轮结构化回答、增强开关、Provider/模型偏好）
      → 安全与边界识别
      → 对话意图规划
          → 明确失败反馈：本地规则识别已尝试方案
          → 含糊代词：Provider 返回 dialogue_intent_v1 白名单 JSON
          ↘ 失败 / 关闭 → 继续使用本地规则
      → QueryAnalysis（分句语义框架、近义归一、受控错字、否定）
          → 完整语义锚点：进入检索
          → 领域内半命中：needs_clarification 主动追问
          → 无领域锚点：out_of_scope
      → HybridRetriever（概念/词项/别名/字符片段多路召回、约束排序）
          ↘ 信息不足或本地零召回，且 LLM 开启
              → query_understanding_v1（只能选本体概念白名单）
              → 本地证据重新检索
      → OWL 个体 relieved_by 一跳扩展
      → AnswerService（冻结核心/补充/来源/解释）
          → 确定性本地回答立即保存并返回浏览器
          ↘ 有界后台增强队列（最多 2 个工作线）
      → SwitchableLLMProvider
          → DeepSeekLLMProvider（官方 HTTPS API）
          → OllamaLLMProvider（本机回环端点）
          → 本地结构 / 引用 / 数字 / 安全 / 文本支持度校验
          ↘ 失败 / 关闭 → DisabledLLMProvider / 确定性本地模板
      → 证据校验通过：替换同一 request_id，页面轮询更新
          ↘ 超时/失败/越界：保留首屏本地回答
      → 首层回答 + 可折叠证据审计层
  → knowledge.csv / health_ontology.owl / JSON 配置
  → SQLite 交互记录 + JSONL 审计
```

## 模块职责

- `data_loader.py`：读取 CSV/OWL/JSON，动态解析 OWL 默认命名空间，交叉校验 ID、字段和关系。
- `query_understanding.py`：读取查询语义词典，完成分句、语义框架、近义归一、受控错字和局部否定。
- `text.py`：保留分隔边界的分词、全文紧凑规范化、字符二/三元组、领域词注册。
- `retrieval.py`：预构建概念/词项/别名/字符片段索引与 IDF，执行多路候选合并、医学边界、候选约束和确定性排序；查询分析带 512 项 LRU 缓存。
- `answer_service.py`：识别失败方案和受控上下文追问、编排意图/概念白名单解析与约束检索、冻结本地证据，并管理仅对已校验生成结果生效的进程内缓存。
- `application.py`：组合各模块，管理本体/LLM 运行开关、渐进式后台任务和同一轮结果替换，并提供会话、知识、来源、本体和系统状态查询。
- `storage.py`：本地对话、交互、反馈与开关状态；无远端发送。
- `audit.py`：记录 request_id、状态、模式、记录 ID 和分数，不记录完整问题正文。
- `server.py`：本地 API、静态文件、安全响应头、GUI/CLI/校验入口。
- `llm/`：`dialogue_intent_v1` 对话意图白名单、`query_understanding_v1` 零召回概念白名单、Ollama/DeepSeek 双 Provider 路由、本地/HTTPS 端点限制、证据约束生成、逐段支持度校验、熔断及禁用实现。

## 降级策略

- CSV 失败：无法安全回答，启动校验返回错误。
- OWL 失败：记录原因，继续使用 CSV 基线检索；界面显示“基线检索”。
- 浏览器未自动打开：终端保留本地地址，用户可手动访问。
- GUI 不便使用：`python app.py --cli` 进入命令行模式。
- 大模型不可用、Key/模型缺失、超时、限流或输出越界：保留完整本地模板和确定性顺序；核心建议、证据正文及来源从不交给模型修改。
- 对话上下文不可用或不构成省略式追问：按独立问题检索，不强行拼接旧话题。
- 含糊意图模型不可用、超时或返回非白名单编号：不应用模型结论，继续本地规则；明确失败反馈不受影响。
- 低置信理解模型不可用、超时或返回非白名单概念：不扩展知识范围，继续本地追问或超范围；模型分类结果本身不作为回答证据。
- 后台队列满、Provider 失败或生成证据校验未通过：首次本地结果已经完整返回，页面只标记无损回退，不显示未校验文本。
- 本体/LLM 手动关闭：立即走 CSV 基线或确定性回答，状态写入当轮响应和审计。

## 安全边界

默认监听 `127.0.0.1`，无 CORS，无外部脚本/CDN，页面包含 CSP、X-Frame-Options 和 nosniff。POST 请求限定 JSON 和 16 KB，问题截断到 500 字符。安全/医疗边界在意图模型前执行；意图模型只能选择上一轮 related record_id，不能选择背景主记录或新造编号。Ollama 只接受回环地址；DeepSeek 只接受官方 HTTPS 主机。页面凭据配置接口仅允许本机回环客户端，临时 Key 只保存在当前 Python 进程，环境变量作为备用。审计日志不记录问题全文、模型提示词、原始模型输出或 API Key。
