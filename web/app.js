const form = document.querySelector("#query-form");
const input = document.querySelector("#query-input");
const sendButton = document.querySelector("#send-button");
const conversation = document.querySelector("#conversation");
const intro = document.querySelector("#intro-block");
const conversationList = document.querySelector("#conversation-list");
const activeConversationTitle = document.querySelector("#active-conversation-title");
const contextStatus = document.querySelector("#context-status");
const newConversationButton = document.querySelector("#new-conversation");
const scopePresetButtons = [...document.querySelectorAll("[data-preset-question]")];
let currentRequestId = null;
let activeConversationId = "";
let conversationBusy = false;
let knowledgePage = 1;
const knowledgePageSize = 24;
const loadedViews = new Set();
const viewPanels = [...document.querySelectorAll("[data-view-panel]")];
const navButtons = [...document.querySelectorAll(".nav-button")];

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

async function api(path, options = {}) {
  const response = await fetch(path, options);
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || "请求失败");
  return payload;
}

async function postJSON(path, payload) {
  return api(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

function renderLLMStatus(llm = {}) {
  const pill = document.querySelector("#llm-pill");
  const labels = {
    ready: `${llm.model || "本地模型"} 就绪`,
    credential_loaded: `${llm.model || "云端模型"} 密钥已载入`,
    manual_disabled: "LLM 增强已关闭",
    disabled: "LLM 未启用",
    missing_api_key: `缺少 ${llm.api_key_env || "API Key"}`,
    model_missing: "Qwen 模型未下载",
    unreachable: "Ollama 未连接",
    circuit_open: "LLM 暂时降级",
    degraded: "LLM 已降级",
    not_checked: "LLM 待检查",
    unknown: "LLM 状态未知",
  };
  pill.textContent = labels[llm.state] || "LLM 已配置";
  pill.className = `pill ${["ready", "credential_loaded"].includes(llm.state) ? "pill-model" : ["disabled", "manual_disabled"].includes(llm.state) ? "pill-muted" : "pill-warning"}`;
  pill.title = llm.note || "";
}

function renderDeploymentStatus(stats = {}) {
  const deploymentPill = document.querySelector("#deployment-pill");
  const privacyNote = document.querySelector("#privacy-note");
  const cloudSelected = Boolean(stats.features?.llm_enabled && stats.llm?.cloud);
  const cloudReady = cloudSelected && ["ready", "credential_loaded"].includes(stats.llm?.state);
  deploymentPill.className = `pill ${cloudSelected ? "pill-cloud" : "pill-local"}`;
  deploymentPill.replaceChildren(element("i"), document.createTextNode(cloudReady ? " 云端 API" : cloudSelected ? " 云端待配置" : " 本地离线"));
  deploymentPill.title = cloudSelected
    ? "本轮问题与最小化证据将发送到所选云端 Provider"
    : "当前不向云端 LLM 发送问题";
  privacyNote.textContent = cloudReady
    ? "将问题与最小化证据发往 DeepSeek · 回答仍由本地引用校验"
    : cloudSelected
    ? "当前缺少云端凭据 · 本轮将自动使用确定性本地回答"
    : "对话可承接上下文 · 回答仍只来自本地证据";
}

async function loadStats() {
  try {
    const stats = await api("/api/stats");
    document.querySelector("#mode-pill").textContent = stats.mode;
    document.querySelector("#metric-records").textContent = stats.metrics.records;
    document.querySelector("#metric-classes").textContent = stats.metrics.classes;
    document.querySelector("#metric-relations").textContent = stats.metrics.relations;
    document.querySelector("#metric-sources").textContent = stats.metrics.sources;
    document.querySelector("#data-note").textContent = stats.validation_ok
      ? "CSV / OWL 一致性校验通过"
      : "数据存在待检查项";
    document.querySelector("#health-dot").className = `health-dot ${stats.validation_ok ? "ok" : "warn"}`;
    renderLLMStatus(stats.llm);
    renderDeploymentStatus(stats);
    return stats;
  } catch (error) {
    document.querySelector("#mode-pill").textContent = "服务不可用";
    document.querySelector("#data-note").textContent = error.message;
    document.querySelector("#health-dot").className = "health-dot warn";
    renderLLMStatus({ state: "unknown" });
    renderDeploymentStatus({});
    return null;
  }
}

function shortTime(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat("zh-CN", { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" }).format(date);
}

function titleFromQuery(query) {
  const compact = query.trim().replace(/\s+/g, " ");
  return compact.length > 24 ? `${compact.slice(0, 24)}…` : compact || "新对话";
}

function renderConversationList(items) {
  conversationList.replaceChildren();
  if (!items.length) {
    conversationList.append(element("li", "conversation-empty", "还没有对话，点击上方新建"));
    return;
  }
  items.forEach((item) => {
    const row = element("li", `conversation-row ${item.conversation_id === activeConversationId ? "active" : ""}`);
    const button = element("button", "conversation-open");
    button.type = "button";
    button.dataset.conversationId = item.conversation_id;
    button.append(element("strong", "", item.title || "新对话"));
    const meta = element("span", "conversation-meta");
    meta.append(element("span", "", `${item.turn_count} 轮`), element("time", "", shortTime(item.updated_at)));
    button.append(meta);
    button.addEventListener("click", () => openConversation(item.conversation_id));
    const deleteButton = element("button", "conversation-delete", "×");
    deleteButton.type = "button";
    deleteButton.title = "删除对话";
    deleteButton.setAttribute("aria-label", `删除对话：${item.title || "新对话"}`);
    deleteButton.addEventListener("click", (event) => {
      event.stopPropagation();
      deleteConversation(item);
    });
    row.append(button, deleteButton);
    conversationList.append(row);
  });
}

async function loadConversations() {
  try {
    const data = await api("/api/conversations?limit=50");
    renderConversationList(data.items);
    return data.items;
  } catch (error) {
    conversationList.replaceChildren(element("li", "conversation-empty", "对话读取失败"));
    return [];
  }
}

function updateConversationHeader(title, turnCount = 0) {
  activeConversationTitle.textContent = title || "新对话";
  contextStatus.textContent = turnCount
    ? `已保存 ${turnCount} 轮 · 后续问题可承接上下文`
    : "等待第一条问题";
}

async function createConversation() {
  if (conversationBusy) return null;
  conversationBusy = true;
  newConversationButton.disabled = true;
  try {
    const created = await postJSON("/api/conversations", {});
    activeConversationId = created.conversation_id;
    currentRequestId = null;
    conversation.replaceChildren();
    intro.hidden = false;
    updateConversationHeader(created.title, 0);
    await loadConversations();
    input.focus();
    return created;
  } catch (error) {
    contextStatus.textContent = error.message;
    return null;
  } finally {
    conversationBusy = false;
    newConversationButton.disabled = false;
  }
}

async function startPresetConversation(button) {
  const query = button.dataset.presetQuestion?.trim();
  if (!query || conversationBusy) return;
  button.classList.add("launching");
  button.setAttribute("aria-busy", "true");
  try {
    const created = await createConversation();
    if (created) await submitQuery(query);
  } finally {
    button.classList.remove("launching");
    button.removeAttribute("aria-busy");
  }
}

async function openConversation(conversationId) {
  if (!conversationId || conversationBusy || conversationId === activeConversationId) return;
  conversationBusy = true;
  try {
    const data = await api(`/api/conversations/${encodeURIComponent(conversationId)}`);
    activeConversationId = data.conversation_id;
    conversation.replaceChildren();
    data.turns.forEach((turn) => {
      addQueryBubble(turn.query);
      const responseNode = renderResponse(turn);
      conversation.append(responseNode);
      if (turn.enhancement?.state === "pending") pollEnhancement(turn, responseNode);
    });
    currentRequestId = data.turns.at(-1)?.request_id || null;
    intro.hidden = data.turns.length > 0;
    updateConversationHeader(data.title, data.turns.length);
    await loadConversations();
    window.scrollTo({ top: 0, behavior: "smooth" });
  } catch (error) {
    contextStatus.textContent = error.message;
  } finally {
    conversationBusy = false;
  }
}

async function deleteConversation(item) {
  if (!item?.conversation_id || conversationBusy) return;
  const confirmed = window.confirm(`确定删除对话“${item.title || "新对话"}”吗？\n删除后将从对话列表中移除。`);
  if (!confirmed) return;
  conversationBusy = true;
  const deletingActive = item.conversation_id === activeConversationId;
  let nextConversation = null;
  try {
    await api(`/api/conversations/${encodeURIComponent(item.conversation_id)}`, { method: "DELETE" });
    if (deletingActive) {
      activeConversationId = "";
      currentRequestId = null;
      conversation.replaceChildren();
      intro.hidden = false;
      updateConversationHeader("新对话", 0);
    }
    const items = await loadConversations();
    nextConversation = deletingActive ? items[0] || null : null;
  } catch (error) {
    contextStatus.textContent = error.message;
    return;
  } finally {
    conversationBusy = false;
  }
  if (deletingActive) {
    if (nextConversation) await openConversation(nextConversation.conversation_id);
    else await createConversation();
  }
}

async function initializeConversations() {
  const items = await loadConversations();
  if (items.length) {
    await openConversation(items[0].conversation_id);
  } else {
    await createConversation();
  }
}

function addQueryBubble(query) {
  conversation.append(element("div", "query-bubble", query));
}

function showLoading() {
  const card = element("div", "loading-card");
  card.id = "loading-card";
  card.append(element("div", "loading-line"), element("div", "loading-line"), element("div", "loading-line"));
  conversation.append(card);
}

function removeLoading() {
  document.querySelector("#loading-card")?.remove();
}

function evidenceTags(item) {
  const meta = element("div", "evidence-meta");
  meta.append(element("span", "meta-tag", `${item.record_id} · ${item.concept_label}`));
  (item.channels || []).forEach((channel) => meta.append(element("span", "meta-tag", channel)));
  meta.append(element("span", "meta-tag", `来源 ${item.source_id}`));
  return meta;
}

function sourceCard(source) {
  const card = element("div", "source-card");
  card.append(element("span", "source-id", source.source_id));
  const copy = element("div");
  copy.append(element("strong", "", source.title || "来源信息待补充"));
  copy.append(element("small", "", `${source.organization || "未知机构"} · ${source.year || "年份未标注"}`));
  if (source.locator) copy.append(element("small", "", `定位：${source.locator}`));
  if (source.url) {
    const link = element("a", "source-link", "查看原始来源 ↗");
    link.href = source.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    copy.append(link);
  }
  card.append(copy, element("span", "source-kind", source.authority_grade ? `${source.kind || "资料来源"} · ${source.authority_grade}级` : source.kind || "资料来源"));
  return card;
}

function traceGrid(data) {
  const grid = element("div", "trace-grid");
  const context = data.context || {};
  const dialogue = data.dialogue_understanding || {};
  const queryUnderstanding = data.query_understanding || {};
  const conceptLabels = new Map((data.concepts || []).map((item) => [item.concept_id, item.label]));
  const conceptLabel = (id) => conceptLabels.get(id) || id;
  const dialogueIntent = dialogue.intent === "alternative_after_failed_intervention"
    ? "已尝试方案无效，转为替代方案"
    : dialogue.intent === "clarification_follow_up"
    ? "承接上一轮追问补充"
    : dialogue.intent === "follow_up" ? "承接上一轮" : "独立问题";
  const rows = [
    ["识别到的部位", data.analysis?.body_terms?.join("、") || "无"],
    ["识别到的症状", data.analysis?.symptom_terms?.join("、") || "无"],
    ["查询意图", data.analysis?.detected_intents?.join("、") || "直接咨询"],
    ["候选健康概念", (data.analysis?.concept_candidates || []).map(conceptLabel).join("、") || "无可靠候选"],
    ["候选方案概念", (data.analysis?.solution_candidates || []).map(conceptLabel).join("、") || "无"],
    ["辅助检索词", data.analysis?.expanded_terms?.join("、") || "无"],
    ["语义归一", data.analysis?.normalized_terms?.join("、") || "无需替换"],
    ["错字容错", data.analysis?.fuzzy_matches?.join("、") || "未触发"],
    ["口语别名命中", data.analysis?.alias_matches?.join("、") || "无"],
    ["否定项排除", [...(data.analysis?.negated_terms || []), ...(data.analysis?.negated_concepts || [])].join("、") || "无"],
    ["最终扩展概念", (data.concepts || []).map((item) => item.label).join("、") || "未触发"],
    ["医学边界", data.boundary?.triggered ? `已触发 ${data.boundary.boundary_ids.join("、")}` : "未触发"],
    ["运行模式", data.mode === "ontology_enhanced" ? "本体增强" : "基线检索"],
    ["上下文联系", context.used_for_retrieval ? "已用于补全本轮省略表达" : context.passed_to_llm ? "已供模型理解对话承接" : "本轮独立回答"],
    ["对话意图", `${dialogueIntent}·${dialogue.source === "llm" ? "LLM 歧义解析" : "本地规则"}`],
    ["已尝试/排除", (dialogue.excluded_record_ids || []).join("、") || "无"],
    ["意图模型", dialogue.llm?.used ? `${dialogue.llm.model} · ${dialogue.llm.note}` : dialogue.llm?.note || "未调用"],
    ["零召回第三路", queryUnderstanding.used
      ? `${queryUnderstanding.model} · ${queryUnderstanding.concept_ids?.map(conceptLabel).join("、") || "要求澄清"}`
      : queryUnderstanding.note || "未调用"],
    ["大模型", data.llm?.note || "未调用"],
    ["生成引用", (data.llm?.cited_record_ids || []).join("、") || "未使用生成回答"],
  ];
  rows.forEach(([label, value]) => {
    const row = element("div");
    row.append(element("b", "", `${label}：`), document.createTextNode(value));
    grid.append(row);
  });
  return grid;
}

function citationAudit(data) {
  if (!data.generated_answer) return null;
  const evidenceById = new Map([data.primary, ...data.related].map((item) => [item.record_id, item]));
  const block = element("section", "citation-audit");
  block.append(element("h4", "", "AI 段落与证据映射"));
  const sections = [data.generated_answer.summary, ...(data.generated_answer.points || [])];
  sections.forEach((section, index) => {
    const row = element("div", "citation-audit-row");
    row.append(element("span", "", index === 0 ? "综合回答" : `补充段落 ${index}`));
    const tags = element("div", "generation-citations");
    section.evidence_ids.forEach((recordId) => {
      const evidence = evidenceById.get(recordId);
      tags.append(element("span", "citation-tag", `${recordId} · ${evidence?.source_id || "来源待核对"}`));
    });
    row.append(tags);
    block.append(row);
  });
  return block;
}

function rawEvidenceBlock(data) {
  const block = element("section", "raw-evidence-block");
  const heading = element("div", "subheading");
  heading.append(element("h3", "", "原始知识依据"));
  heading.append(element("span", "", "正文、record_id 与 source_id 均保持本地原值"));
  block.append(heading);
  const items = [data.primary, ...data.related];
  items.forEach((item, index) => {
    const card = element("article", `raw-evidence-card ${index === 0 ? "primary" : ""}`);
    card.append(element("p", "card-label", index === 0 ? "核心记录 · 直接命中" : `补充记录 ${String(index).padStart(2, "0")}`));
    card.append(element("p", "answer-text", item.answer));
    card.append(evidenceTags(item));
    block.append(card);
  });
  return block;
}

function evidenceDetails(data) {
  const details = element("details", "answer-evidence-details explain-box");
  const summary = element("summary");
  const summaryCopy = element("span");
  summaryCopy.append(element("strong", "", "系统为什么这样回答"));
  summaryCopy.append(element("small", "", "展开查看检索过程、原始知识与引用资料"));
  summary.append(summaryCopy, element("i", "", "＋"));
  const content = element("div", "explain-content");
  content.append(traceGrid(data));
  const audit = citationAudit(data);
  if (audit) content.append(audit);
  content.append(rawEvidenceBlock(data));
  const sourceHeading = element("div", "subheading");
  sourceHeading.append(element("h3", "", "本次回答引用的资料"));
  sourceHeading.append(element("span", "", "每条建议保留自己的 source_id"));
  const sources = element("div", "source-list");
  data.sources.forEach((source) => sources.append(sourceCard(source)));
  content.append(sourceHeading, sources);
  details.append(summary, content);
  return details;
}

function generatedAnswerCard(data) {
  const generated = data.generated_answer;
  const section = element("section", "ai-synthesis");
  const header = element("header", "ai-synthesis-head");
  const headerCopy = element("div");
  const generationMode = data.llm?.provider === "deepseek" ? "CLOUD RAG" : "LOCAL RAG";
  headerCopy.append(element("p", "card-label", `${generationMode} · 自然语言整理`));
  headerCopy.append(element("h3", "", "AI 基于本地知识整理的回答"));
  header.append(headerCopy, element("span", "verified-badge", "证据已校验"));
  const answer = element("div", "generation-answer");
  answer.append(element("p", "generation-lead", generated.summary.text));
  (generated.points || []).forEach((point) => answer.append(element("p", "generation-followup", point.text)));
  section.append(header, answer);
  section.append(element("p", "generation-boundary", "模型只负责组织语言；引用映射和原始资料可在“系统为什么这样回答”中核对。"));
  return section;
}

function enhancementBanner(data) {
  const enhancement = data.enhancement || {};
  if (!enhancement.requested || !["pending", "fallback", "failed"].includes(enhancement.state)) return null;
  const pending = enhancement.state === "pending";
  const banner = element("section", `enhancement-progress ${pending ? "pending" : "fallback"}`);
  banner.setAttribute("role", "status");
  banner.dataset.enhancementTask = enhancement.task_id || "";
  const indicator = element("span", pending ? "enhancement-spinner" : "enhancement-fallback-mark", pending ? "" : "↪");
  const copy = element("div");
  copy.append(element("strong", "", pending ? "本地回答已就绪，AI 正在后台增强" : "已保留本地证据回答"));
  copy.append(element(
    "small",
    "",
    pending
      ? `你可以继续提问；增强完成后会自动更新${Number.isFinite(enhancement.local_response_ms) ? ` · 本地响应 ${enhancement.local_response_ms} ms` : ""}`
      : enhancement.note || "模型不可用或输出未通过证据校验，不影响当前回答。",
  ));
  banner.append(indicator, copy);
  return banner;
}

function visibleCoreAnswer(data) {
  const core = element("section", "core-answer visible-core");
  const alternative = data.dialogue_understanding?.intent === "alternative_after_failed_intervention";
  const label = data.status === "boundary_evidence"
    ? "就医边界 · 本体直接命中"
    : alternative ? "替代建议 · 已排除尝试过的方案" : "核心建议 · 直接命中";
  core.append(element("p", "card-label", label));
  core.append(element("p", "answer-text", data.primary.answer));
  return core;
}

function visibleRelated(data) {
  const fragment = document.createDocumentFragment();
  if (!data.related.length) return fragment;
  const subheading = element("div", "subheading visible-related-heading");
  subheading.append(element("h3", "", "补充建议与关联方案"));
  subheading.append(element("span", "", data.generated_answer ? "与 AI 整理回答配套呈现" : "按相关性与本体关系排序"));
  const grid = element("div", "related-grid");
  data.related.forEach((item, index) => {
    const card = element("article", "evidence-card");
    card.append(element("h4", "", `${String(index + 1).padStart(2, "0")} · ${item.concept_label}`));
    card.append(element("p", "", item.answer));
    grid.append(card);
  });
  fragment.append(subheading, grid);
  return fragment;
}

function feedbackRow(requestId) {
  const row = element("div", "feedback-row");
  row.append(element("span", "", "这条回答有帮助吗？"));
  [["有帮助", "helpful"], ["需改进", "unhelpful"]].forEach(([label, rating]) => {
    const button = element("button", "", label);
    button.type = "button";
    button.addEventListener("click", async () => {
      try {
        await postJSON("/api/feedback", { request_id: requestId, rating, comment: "" });
        row.replaceChildren(element("span", "", "已记录，谢谢你的反馈。"));
      } catch (error) {
        row.append(element("span", "", "记录失败，请稍后再试。"));
      }
    });
    row.append(button);
  });
  return row;
}

function renderOk(data) {
  const boundary = data.status === "boundary_evidence";
  const panel = element("article", `response-panel ${boundary ? "boundary-response" : ""}`);
  const head = element("header", "response-head");
  const headingCopy = element("div");
  headingCopy.append(element("p", "eyebrow", boundary ? "SAFETY-BOUND EVIDENCE" : "EVIDENCE-BOUND ANSWER"));
  headingCopy.append(element("h2", "", data.title));
  headingCopy.append(element("p", "", data.message));
  const badges = element("div", "response-badges");
  badges.append(element("span", `confidence ${data.confidence.level}`, data.confidence.label));
  if (boundary) badges.append(element("span", "model-badge", "需专业判断"));
  if (data.llm.used) badges.append(element("span", "model-badge", `${data.llm.model} · 知识增强生成`));
  else if (data.query_understanding?.used) badges.append(element("span", "model-badge", `${data.query_understanding.model} · 语义增强`));
  else if (data.enhancement?.state === "pending") badges.append(element("span", "model-badge pending", "AI 增强中"));
  head.append(headingCopy, badges);

  const body = element("div", "answer-body");
  const progress = enhancementBanner(data);
  if (progress) body.append(progress);
  body.append(data.generated_answer ? generatedAnswerCard(data) : visibleCoreAnswer(data));
  body.append(visibleRelated(data));
  body.append(evidenceDetails(data));
  const safety = element("div", "safety-list");
  data.safety.forEach((note, index) => safety.append(element("div", `safety-item ${index === 0 && data.analysis.medication_intent ? "medication" : ""}`, note)));
  body.append(safety, feedbackRow(data.request_id));
  panel.append(head, body);
  return panel;
}

function renderState(data) {
  const className = data.status === "safety"
    ? "safety"
    : data.status === "needs_clarification"
    ? "clarification"
    : ["out_of_scope", "medical_boundary"].includes(data.status)
    ? "out-of-scope"
    : "";
  const card = element("article", `state-card ${className}`);
  const eyebrow = data.status === "safety"
    ? "SAFETY FIRST"
    : data.status === "needs_clarification"
    ? "NEED A LITTLE MORE DETAIL"
    : "SYSTEM NOTICE";
  card.append(element("p", "eyebrow", eyebrow));
  card.append(element("h2", "", data.title));
  card.append(element("p", "", data.message));
  const progress = enhancementBanner(data);
  if (progress) card.append(progress);
  if (data.status === "needs_clarification" && data.clarification?.options?.length) {
    const choices = element("div", "clarification-choices");
    data.clarification.options.forEach((option) => {
      const button = element("button", "clarification-choice", option.label);
      button.type = "button";
      button.addEventListener("click", () => submitQuery(option.query));
      choices.append(button);
    });
    card.append(choices, element("p", "clarification-hint", "也可以直接在下方输入框补充你的具体情况。"));
  }
  if (data.safety?.length) {
    const safety = element("div", "safety-list");
    data.safety.forEach((note) => safety.append(element("div", "safety-item", note)));
    card.append(safety);
  }
  return card;
}

function renderResponse(data) {
  const node = ["ok", "boundary_evidence"].includes(data.status) ? renderOk(data) : renderState(data);
  node.dataset.requestId = data.request_id || "";
  return node;
}

function wait(milliseconds) {
  return new Promise((resolve) => window.setTimeout(resolve, milliseconds));
}

async function pollEnhancement(data, responseNode) {
  const enhancement = data.enhancement || {};
  const pollUrl = enhancement.poll_url || (enhancement.task_id ? `/api/enhancements/${encodeURIComponent(enhancement.task_id)}` : "");
  if (!pollUrl || enhancement.state !== "pending") return;
  const interval = Math.min(Math.max(Number(enhancement.poll_after_ms) || 350, 200), 1500);
  let failures = 0;
  for (let attempt = 0; attempt < 120 && responseNode.isConnected; attempt += 1) {
    await wait(interval);
    if (!responseNode.isConnected) return;
    try {
      const task = await api(pollUrl);
      failures = 0;
      if (task.state === "pending") continue;
      if (task.payload) {
        const replacement = renderResponse(task.payload);
        responseNode.replaceWith(replacement);
        currentRequestId = task.payload.request_id || currentRequestId;
        contextStatus.textContent = task.state === "completed"
          ? task.payload.enhancement?.cache_hit
            ? "AI 增强已从安全缓存完成"
            : task.payload.llm?.evidence_verified
            ? "AI 整理已完成并通过证据校验"
            : "AI 语义理解已完成 · 回答仍由本地证据提供"
          : "AI 未通过校验 · 已保留本地回答";
      }
      return;
    } catch (error) {
      failures += 1;
      if (failures < 3) continue;
      const banner = responseNode.querySelector(".enhancement-progress");
      if (banner) {
        banner.className = "enhancement-progress fallback";
        banner.replaceChildren(
          element("span", "enhancement-fallback-mark", "↪"),
          element("small", "", "增强任务已中断；当前本地证据回答仍然有效。"),
        );
      }
      return;
    }
  }
}

async function submitQuery(query) {
  const cleanQuery = query.trim();
  if (!cleanQuery || conversationBusy) return;
  if (!activeConversationId && !(await createConversation())) return;
  if (activeConversationTitle.textContent === "新对话") activeConversationTitle.textContent = titleFromQuery(cleanQuery);
  intro.hidden = true;
  addQueryBubble(cleanQuery);
  showLoading();
  sendButton.disabled = true;
  input.disabled = true;
  conversationBusy = true;
  try {
    const data = await postJSON("/api/query", {
      query: cleanQuery,
      conversation_id: activeConversationId,
      progressive_llm: true,
    });
    currentRequestId = data.request_id;
    removeLoading();
    const responseNode = renderResponse(data);
    conversation.append(responseNode);
    if (data.enhancement?.state === "pending") pollEnhancement(data, responseNode);
    const context = data.context || {};
    const alternative = data.dialogue_understanding?.intent === "alternative_after_failed_intervention";
    contextStatus.textContent = data.enhancement?.state === "pending"
      ? "本地结果已显示 · AI 正在后台增强"
      : data.status === "needs_clarification"
      ? "等待补充描述 · 可点击选项或继续输入"
      : alternative
      ? "已识别已尝试方案 · 本轮改为替代建议"
      : context.used_for_retrieval
      ? "本轮已承接上一轮语境"
      : `已保存 ${context.available_turns + 1} 轮 · 可继续追问`;
    const [conversationItems] = await Promise.all([loadConversations(), loadStats()]);
    const activeSummary = conversationItems.find((item) => item.conversation_id === activeConversationId);
    if (activeSummary?.title) activeConversationTitle.textContent = activeSummary.title;
  } catch (error) {
    removeLoading();
    const card = element("article", "state-card safety");
    card.append(element("h2", "", "暂时无法完成检索"));
    card.append(element("p", "", error.message));
    conversation.append(card);
  } finally {
    conversationBusy = false;
    sendButton.disabled = false;
    input.disabled = false;
    input.value = "";
    input.focus();
    conversation.lastElementChild?.scrollIntoView({ behavior: "smooth", block: "start" });
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  submitQuery(input.value);
});

input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    form.requestSubmit();
  }
});

document.querySelectorAll(".example-chip").forEach((button) => {
  button.addEventListener("click", () => submitQuery(button.textContent));
});
scopePresetButtons.forEach((button) => {
  button.addEventListener("click", () => startPresetConversation(button));
});
newConversationButton.addEventListener("click", createConversation);
document.querySelector("#refresh-conversations").addEventListener("click", loadConversations);

function recordCard(item) {
  const card = element("article", "record-card");
  const header = element("header");
  header.append(element("span", "record-id", item.record_id));
  header.append(element("span", "record-source", `${item.boundary_level} · ${item.evidence_count}项证据`));
  card.append(header, element("h3", "", item.title || item.concept_label));
  card.append(element("div", "record-subtitle", `${item.concept_label} · ${item.review_status} · 更新 ${item.updated_at || "未标注"}`));
  card.append(element("p", "", item.answer));
  const cloud = element("div", "keyword-cloud");
  item.keywords.forEach((keyword) => cloud.append(element("span", "", keyword)));
  card.append(cloud);
  const relations = [];
  if (item.relieved_by_ids.length) relations.push(`relieved_by → ${item.relieved_by_ids.join("、")}`);
  if (item.boundary_ids.length) relations.push(`has_boundary → ${item.boundary_ids.join("、")}`);
  card.append(element("div", "relation-line", relations.join(" · ") || "无一跳关系"));
  const details = element("details", "record-evidence-details");
  details.append(element("summary", "", `查看证据链（${item.evidence_count}）`));
  (item.evidence || []).forEach((link) => {
    const row = element("div", "record-evidence-row");
    row.append(element("strong", "", `${link.evidence_id} → ${link.source_id}`));
    row.append(element("p", "", `定位：${link.locator}`));
    row.append(element("p", "", link.evidence_note));
    if (link.source?.url) {
      const anchor = element("a", "", "打开原始来源 ↗");
      anchor.href = link.source.url;
      anchor.target = "_blank";
      anchor.rel = "noopener noreferrer";
      row.append(anchor);
    }
    details.append(row);
  });
  card.append(details);
  return card;
}

function renderKnowledgePagination(data) {
  const pagination = document.querySelector("#knowledge-pagination");
  pagination.replaceChildren();
  const previous = element("button", "", "上一页");
  previous.type = "button";
  previous.disabled = data.page <= 1;
  previous.addEventListener("click", () => loadKnowledge(data.page - 1));
  const label = element("span", "", `第 ${data.page} / ${data.total_pages} 页`);
  const next = element("button", "", "下一页");
  next.type = "button";
  next.disabled = data.page >= data.total_pages;
  next.addEventListener("click", () => loadKnowledge(data.page + 1));
  pagination.append(previous, label, next);
}

async function loadSourceOptions() {
  const select = document.querySelector("#knowledge-source");
  if (select.options.length > 1) return;
  const data = await api("/api/sources");
  data.items.forEach((source) => {
    const option = element("option", "", `${source.source_id} · ${source.organization}`);
    option.value = source.source_id;
    select.append(option);
  });
}

async function loadKnowledge(page = 1) {
  const grid = document.querySelector("#knowledge-grid");
  const meta = document.querySelector("#knowledge-meta");
  const search = encodeURIComponent(document.querySelector("#knowledge-search").value.trim());
  const source = encodeURIComponent(document.querySelector("#knowledge-source").value);
  grid.replaceChildren(element("div", "empty-grid", "正在读取知识记录…"));
  try {
    await loadSourceOptions();
    const data = await api(`/api/knowledge?search=${search}&source=${source}&page=${page}&page_size=${knowledgePageSize}`);
    knowledgePage = data.page;
    grid.replaceChildren();
    meta.textContent = `共 ${data.total} 条 · 当前显示 ${data.range_start}–${data.range_end} · 每条均可追溯到原始来源`;
    if (!data.items.length) {
      grid.append(element("div", "empty-grid", "没有符合条件的知识记录"));
      document.querySelector("#knowledge-pagination").replaceChildren();
      return;
    }
    data.items.forEach((item) => grid.append(recordCard(item)));
    renderKnowledgePagination(data);
  } catch (error) {
    grid.replaceChildren(element("div", "empty-grid", error.message));
    meta.textContent = "知识读取失败";
  }
}

async function loadOntology() {
  try {
    const data = await api("/api/ontology");
    const summary = document.querySelector("#ontology-summary");
    const board = document.querySelector("#ontology-board");
    summary.replaceChildren();
    board.replaceChildren();
    const reliefRelations = data.relations.filter((item) => item.type === "relieved_by");
    const boundaryRelations = data.relations.filter((item) => item.type === "has_boundary");
    [[data.nodes.length, "本体类"], [data.summary?.individuals || 0, "本体个体"], [reliefRelations.length, "relieved_by 边"], [boundaryRelations.length, "has_boundary 边"]]
      .forEach(([value, label]) => {
        const card = element("div", "ontology-stat");
        card.append(element("strong", "", value), element("span", "", label));
        summary.append(card);
      });
    [["SubHealthIssue", "办公室相关健康问题", "issue"], ["ReliefSolution", "自我照护与环境方案", "solution"], ["MedicalBoundary", "医学安全边界", "boundary"]]
      .forEach(([rootId, title, className]) => {
        const lane = element("section", `ontology-lane ${className}`);
        lane.append(element("h2", "", title));
        lane.append(element("p", "", `${rootId} · 下列为直接或间接子类`));
        if (rootId === "MedicalBoundary") {
          const boundaryGrid = element("div", "boundary-node-grid");
          (data.boundaries || []).forEach((boundary) => {
            const card = element("article", `ontology-boundary-card ${boundary.id.toLowerCase().replace("b_", "")}`);
            const heading = element("div", "ontology-boundary-heading");
            heading.append(element("strong", "", boundary.label), element("span", "", boundary.id));
            card.append(heading, element("p", "ontology-boundary-message", boundary.message));
            card.append(element("p", "boundary-relation-count", `${boundary.linked_records} 条知识通过 has_boundary 归入此级`));
            if (boundary.rules?.length) {
              const details = element("details", "boundary-trigger-details");
              const termCount = boundary.rules.reduce((total, rule) => total + rule.terms.length, 0);
              details.append(element("summary", "", `查看 ${boundary.rules.length} 条直接触发规则 · ${termCount} 种表述`));
              const list = element("ul");
              boundary.rules.forEach((rule) => {
                const item = element("li");
                item.append(element("code", "", rule.rule_id), document.createTextNode(` ${rule.terms.join("、")}`));
                list.append(item);
              });
              details.append(list);
              card.append(details);
            } else {
              card.append(element("p", "boundary-trigger-mode", "由命中知识记录的安全等级归类，不会仅凭单个词直接触发。"));
            }
            boundaryGrid.append(card);
          });
          lane.append(boundaryGrid);
        } else {
          const nodeGrid = element("div", "node-grid");
          const descendants = data.nodes.filter((node) => {
            let current = node;
            const visited = new Set();
            while (current?.parent && !visited.has(current.id)) {
              visited.add(current.id);
              if (current.parent === rootId) return true;
              current = data.nodes.find((candidate) => candidate.id === current.parent);
            }
            return false;
          });
          descendants.forEach((node) => {
            const card = element("div", "ontology-node");
            card.append(element("strong", "", node.label), element("small", "", `${node.id} · ${node.individuals || 0}个个体`));
            nodeGrid.append(card);
          });
          lane.append(nodeGrid);
        }
        board.append(lane);
      });
  } catch (error) {
    document.querySelector("#ontology-board").replaceChildren(element("div", "empty-grid", error.message));
  }
}

async function loadSources() {
  const register = document.querySelector("#source-register");
  try {
    const data = await api("/api/sources");
    register.replaceChildren();
    data.items.forEach((source) => {
      const card = element("article", "source-register-card");
      card.append(element("span", "source-number", source.source_id));
      card.append(element("h2", "", source.title));
      card.append(element("p", "", `${source.organization} · ${source.year}`));
      const coverage = element("div", "source-coverage");
      coverage.append(element("span", "", `${source.kind} · ${source.authority_grade || "未评级"}级`), element("strong", "", `${source.record_count} 条记录 / ${source.evidence_count} 项证据`));
      card.append(coverage);
      const dates = element("dl", "source-dates");
      [["发布", source.publication_date || "未标注"], ["更新", source.updated_date || "未标注"], ["访问", source.accessed_date || "未标注"], ["复核期限", source.next_review_due || "未标注"]].forEach(([label, value]) => {
        const row = element("div"); row.append(element("dt", "", label), element("dd", "", value)); dates.append(row);
      });
      card.append(dates, element("div", "source-scope", `适用边界：${source.scope_boundary || "未标注"}`), element("div", "source-scope", `页面定位：${source.locator || "未标注"}`));
      if (source.url) {
        const link = element("a", "source-register-link", "打开官方原始页面 ↗");
        link.href = source.url; link.target = "_blank"; link.rel = "noopener noreferrer"; card.append(link);
      }
      register.append(card);
    });
  } catch (error) {
    register.replaceChildren(element("div", "empty-grid", error.message));
  }
}

function featureToggle(key, title, description, checked, available) {
  const card = element("article", `feature-toggle-card ${checked ? "enabled" : ""}`);
  const copy = element("div");
  copy.append(element("strong", "", title), element("p", "", description));
  const label = element("label", "switch");
  const checkbox = element("input");
  checkbox.type = "checkbox";
  checkbox.checked = checked;
  checkbox.disabled = !available;
  checkbox.setAttribute("role", "switch");
  checkbox.setAttribute("aria-label", title);
  const slider = element("span", "switch-slider");
  label.append(checkbox, slider);
  checkbox.addEventListener("change", async () => {
    checkbox.disabled = true;
    try {
      await postJSON("/api/features", { [key]: checkbox.checked });
      await Promise.all([loadStats(), loadSystem()]);
    } catch (error) {
      checkbox.checked = !checkbox.checked;
      card.append(element("small", "feature-error", error.message));
      checkbox.disabled = !available;
    }
  });
  card.append(copy, label);
  return card;
}

function providerSelector(stats) {
  const llm = stats.llm || {};
  const features = stats.features || {};
  const providerStatuses = llm.providers || {};
  const selected = llm.selected_provider || features.llm_provider || llm.provider || "ollama";
  const card = element("article", "provider-selector-card");
  const head = element("div", "provider-selector-head");
  const copy = element("div");
  copy.append(element("strong", "", "LLM Provider"));
  copy.append(element("p", "", "本地 Ollama 与云端 DeepSeek 双接口并存，切换后的选择会保存在本机。"));
  const selectedStatus = providerStatuses[selected] || llm;
  const installedProviders = (features.llm_providers || Object.keys(providerStatuses))
    .filter((provider) => ["ollama", "deepseek"].includes(provider));
  head.append(copy, element("span", `provider-state ${["ready", "credential_loaded"].includes(selectedStatus.state) ? "ready" : ""}`, selectedStatus.display_name || selected));
  const choices = element("div", "provider-choices");
  const definitions = {
    ollama: ["本地 Ollama", "qwen3.5:4b · 不上传问题，需本机模型"],
    deepseek: ["云端 DeepSeek API", "V4 Flash / Pro · 可在页面内输入临时 Key"],
  };
  installedProviders.forEach((provider) => {
    const [title, description] = definitions[provider] || [provider, providerStatuses[provider]?.note || "已安装的 LLM Provider"];
    const button = element("button", `provider-choice ${provider === selected ? "selected" : ""}`);
    button.type = "button";
    button.dataset.provider = provider;
    button.setAttribute("aria-pressed", String(provider === selected));
    button.append(element("strong", "", title), element("span", "", description));
    button.addEventListener("click", async () => {
      if (provider === selected) return;
      if (provider === "deepseek" && !window.confirm("切换到 DeepSeek 后，开启 LLM 增强时会将当前问题和最小化证据发送到 DeepSeek 官方 API。\n是否继续？")) return;
      [...choices.querySelectorAll("button")].forEach((item) => { item.disabled = true; });
      try {
        await postJSON("/api/llm/config", { provider });
        await Promise.all([loadStats(), loadSystem()]);
      } catch (error) {
        card.append(element("small", "feature-error", error.message));
        [...choices.querySelectorAll("button")].forEach((item) => { item.disabled = false; });
      }
    });
    choices.append(button);
  });
  const configuration = element("div", "provider-configuration");
  const modelGroup = element("div", "model-field");
  const modelLabel = element("label", "", "调用模型");
  modelLabel.htmlFor = "llm-model-select";
  const modelSelect = element("select");
  modelSelect.id = "llm-model-select";
  modelSelect.setAttribute("aria-label", "调用模型");
  const modelLabels = {
    "deepseek-v4-flash": "DeepSeek V4 Flash · 默认/成本较低",
    "deepseek-v4-pro": "DeepSeek V4 Pro · 能力更强/成本更高",
    "qwen3.5:4b": "Qwen 3.5 4B · 本地 Ollama",
  };
  const modelOptions = (selectedStatus.model_options || [selectedStatus.model]).filter(Boolean);
  modelOptions.forEach((model) => {
    const option = element("option", "", modelLabels[model] || model);
    option.value = model;
    option.selected = model === selectedStatus.model;
    modelSelect.append(option);
  });
  modelSelect.addEventListener("change", async () => {
    modelSelect.disabled = true;
    try {
      await postJSON("/api/llm/config", { provider: selected, model: modelSelect.value });
      await Promise.all([loadStats(), loadSystem()]);
    } catch (error) {
      card.append(element("small", "feature-error", error.message));
      modelSelect.disabled = false;
    }
  });
  modelGroup.append(modelLabel, modelSelect);
  configuration.append(modelGroup);

  if (selectedStatus.credential_configurable) {
    const keyForm = element("form", "api-key-form");
    keyForm.id = "llm-api-key-form";
    const keyLabel = element("label", "", "DeepSeek API Key");
    keyLabel.htmlFor = "llm-api-key";
    const inputRow = element("div", "api-key-input-row");
    const apiKeyInput = element("input");
    apiKeyInput.id = "llm-api-key";
    apiKeyInput.name = "api_key";
    apiKeyInput.type = "password";
    apiKeyInput.placeholder = selectedStatus.credential_loaded ? "密钥已载入；输入新 Key 可替换" : "粘贴 sk-...（仅存本次运行内存）";
    apiKeyInput.autocomplete = "new-password";
    apiKeyInput.spellcheck = false;
    apiKeyInput.maxLength = 256;
    const revealButton = element("button", "key-visibility-button", "显示");
    revealButton.type = "button";
    revealButton.setAttribute("aria-label", "显示或隐藏 API Key");
    revealButton.addEventListener("click", () => {
      const reveal = apiKeyInput.type === "password";
      apiKeyInput.type = reveal ? "text" : "password";
      revealButton.textContent = reveal ? "隐藏" : "显示";
    });
    inputRow.append(apiKeyInput, revealButton);
    const actions = element("div", "api-key-actions");
    const saveButton = element("button", "save-key-button", "载入临时密钥");
    saveButton.type = "submit";
    const clearButton = element("button", "clear-key-button", "清除临时密钥");
    clearButton.type = "button";
    clearButton.disabled = selectedStatus.credential_source !== "session";
    actions.append(saveButton, clearButton);
    const keyStatus = element("p", "api-key-status");
    keyStatus.textContent = selectedStatus.credential_loaded
      ? selectedStatus.credential_source === "session"
        ? "当前：已载入临时密钥，重启自动清除。"
        : "当前：使用环境变量密钥。页面不会显示或删除它。"
      : "当前无密钥。载入后仅保存在 Python 进程内存，不写入浏览器、数据库或日志。";
    keyForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const apiKey = apiKeyInput.value.trim();
      if (apiKey.length < 16) {
        keyStatus.textContent = "请输入完整的 API Key。";
        apiKeyInput.focus();
        return;
      }
      saveButton.disabled = true;
      clearButton.disabled = true;
      try {
        await postJSON("/api/llm/config", { provider: selected, model: modelSelect.value, api_key: apiKey });
        apiKeyInput.value = "";
        apiKeyInput.type = "password";
        await Promise.all([loadStats(), loadSystem()]);
      } catch (error) {
        apiKeyInput.value = "";
        keyStatus.textContent = error.message;
        saveButton.disabled = false;
        clearButton.disabled = selectedStatus.credential_source !== "session";
      }
    });
    clearButton.addEventListener("click", async () => {
      clearButton.disabled = true;
      try {
        await postJSON("/api/llm/config", { provider: selected, clear_api_key: true });
        apiKeyInput.value = "";
        await Promise.all([loadStats(), loadSystem()]);
      } catch (error) {
        keyStatus.textContent = error.message;
        clearButton.disabled = false;
      }
    });
    keyForm.append(keyLabel, inputRow, actions, keyStatus);
    configuration.append(keyForm);
  }
  const disclosure = element("p", "provider-disclosure", selectedStatus.note || "");
  card.append(head, choices, configuration, disclosure);
  return card;
}

function renderFeatureControls(stats) {
  const controls = document.querySelector("#feature-controls");
  const features = stats.features;
  controls.replaceChildren();
  controls.append(featureToggle(
    "ontology_enabled",
    "本体增强",
    "沿 OWL relieved_by 关系补充严格一跳方案；关闭后只使用 CSV 直接检索。",
    features.ontology_enabled,
    features.ontology_available,
  ));
  controls.append(featureToggle(
    "llm_enabled",
    "LLM 增强",
    "先给出确定性本地回答，再由当前 LLM 在后台补强语义和证据表达；关闭或失败都不影响本地结果。",
    features.llm_enabled,
    features.llm_available,
  ));
  if ((features.llm_providers || []).some((provider) => ["ollama", "deepseek"].includes(provider))) {
    controls.append(providerSelector(stats));
  }
}

async function loadSystem() {
  const grid = document.querySelector("#system-grid");
  try {
    const data = await api("/api/system");
    const stats = data.stats;
    renderFeatureControls(stats);
    const cards = [
      ["运行版本", `v${stats.version}`, "Python 本地浏览器应用"],
      ["数据库版本", `${stats.data_version} / schema ${stats.schema_version}`, `来源快照 ${stats.source_snapshot_date} · 构建 ${stats.build_timestamp}`],
      ["检索模式", stats.mode, stats.features.ontology_enabled ? "OWL 增强已开启" : "当前使用 CSV 基线检索"],
      ["数据验签", stats.manifest_verification?.ok && data.validation.ok ? "通过" : "需检查", `${stats.manifest_verification?.checked_files?.length || 0} 个生成文件已核对 SHA-256`],
      ["知识规模", `${stats.metrics.records} 条`, `${stats.metrics.classes} 类 / ${stats.metrics.relations} 条关系 / ${stats.data_statistics?.cited_sources || 0} 个已引用来源（${stats.metrics.sources} 个登记）`],
      ["来源与审核", "100% 已绑定证据", stats.data_review || "审核信息未提供"],
      ["大模型接口", stats.llm.display_name, stats.llm.note],
      [
        "渐进式 AI 增强",
        stats.progressive_llm?.enabled ? "已启用" : "未启用",
        `后台并发 ${stats.progressive_llm?.max_workers || 0} · 待处理 ${stats.progressive_llm?.tasks?.pending || 0}/${stats.progressive_llm?.max_pending_tasks || 0} · 缓存 ${stats.llm_cache?.entries || 0} 项 / ${stats.llm_cache?.hits || 0} 次命中`,
      ],
      ["本机会话", `${stats.metrics.conversations} 个`, `${stats.metrics.interactions} 轮问答 / ${stats.metrics.feedback} 条反馈`],
    ];
    grid.replaceChildren();
    cards.forEach(([label, value, note]) => {
      const card = element("article", "system-card");
      card.append(element("p", "eyebrow", label));
      card.append(element("div", "status-value", value));
      card.append(element("p", "", note));
      grid.append(card);
    });
  } catch (error) {
    grid.replaceChildren(element("div", "empty-grid", error.message));
  }
}

async function switchView(view) {
  const targetView = viewPanels.some((panel) => panel.dataset.viewPanel === view) ? view : "qa";
  viewPanels.forEach((panel) => {
    panel.hidden = panel.dataset.viewPanel !== targetView;
  });
  navButtons.forEach((button) => {
    const active = button.dataset.view === targetView;
    button.classList.toggle("active", active);
    button.setAttribute("aria-selected", String(active));
  });
  if (!loadedViews.has(targetView)) {
    loadedViews.add(targetView);
    if (targetView === "knowledge") await loadKnowledge();
    if (targetView === "ontology") await loadOntology();
    if (targetView === "sources") await loadSources();
    if (targetView === "system") await loadSystem();
  } else if (targetView === "system") {
    await loadSystem();
  }
  window.scrollTo({ top: 0, behavior: "smooth" });
}

navButtons.forEach((button) => button.addEventListener("click", () => switchView(button.dataset.view)));
document.querySelector("#knowledge-form").addEventListener("submit", (event) => {
  event.preventDefault();
  loadKnowledge(1);
});

loadStats();
initializeConversations();
