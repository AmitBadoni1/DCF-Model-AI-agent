const chatList = document.querySelector("#chat-list");
const newChatButton = document.querySelector("#new-chat-button");
const resetWorkspaceButton = document.querySelector("#reset-workspace-button");
const chatThreadTitle = document.querySelector("#chat-thread-title");
const chatTimeline = document.querySelector("#chat-timeline");
const chatForm = document.querySelector("#chat-form");
const chatInput = document.querySelector("#chat-input");
const statusEl = document.querySelector("#status");
const previewBanner = document.querySelector("#preview-banner");
const exportExcelButton = document.querySelector("#export-excel-button");
const emptyState = document.querySelector("#empty-state");
const dashboardTabs = document.querySelector("#dashboard-tabs");
const tabButtons = document.querySelectorAll(".tab-button");
const tabPanels = document.querySelectorAll(".tab-panel");
const assumptionPolicySection = document.querySelector("#assumption-policy-section");
const assumptionPolicyEl = document.querySelector("#assumption-policy");
const revenueBuildSection = document.querySelector("#revenue-build-section");
const revenueBuildEl = document.querySelector("#revenue-build");
const summarySection = document.querySelector("#summary");
const assumptionsSection = document.querySelector("#assumptions-section");
const assumptionsBody = document.querySelector("#assumptions-body");
const sheetActions = document.querySelector("#sheet-actions");
const applySheetEditsButton = document.querySelector("#apply-sheet-edits");
const resetSheetEditsButton = document.querySelector("#reset-sheet-edits");
const dcfSection = document.querySelector("#dcf-section");
const dcfBody = document.querySelector("#dcf-body");
const detailSection = document.querySelector("#detail-section");
const sensitivitySection = document.querySelector("#sensitivity-section");
const sensitivityEl = document.querySelector("#sensitivity");
const explanationEl = document.querySelector("#explanation");
const qualityIssuesEl = document.querySelector("#quality-issues");
const auditFindingsEl = document.querySelector("#audit-findings");
const rawDataSection = document.querySelector("#raw-data-section");
const rawDataEl = document.querySelector("#raw-data");

const tracePanel = document.querySelector("#trace-panel");
const traceTitle = document.querySelector("#trace-title");
const traceDisplay = document.querySelector("#trace-display");
const traceMethod = document.querySelector("#trace-method");
const traceReasoning = document.querySelector("#trace-reasoning");
const traceConfidence = document.querySelector("#trace-confidence");
const traceSource = document.querySelector("#trace-source");
const traceInputs = document.querySelector("#trace-inputs");
const traceIssues = document.querySelector("#trace-issues");
const closeTraceButton = document.querySelector("#close-trace");

let activeWorkspace = null;
let previewRun = null;
let previewMeta = null;
let pendingSheetOverrides = {};
let pendingClarification = null;
let draftPrompt = "";
let isProcessingMessage = false;
let activeDashboardTab = "summary";

const editableAssumptions = {
  revenue_growth_year_1: { key: "revenue_growth_first_year", scale: 100, step: "0.1" },
  ebit_margin: { key: "ebit_margin", scale: 100, step: "0.1" },
  tax_rate: { key: "tax_rate", scale: 100, step: "0.1" },
  reinvestment_rate: { key: "reinvestment_rate", scale: 100, step: "0.1" },
  wacc: { key: "wacc", scale: 100, step: "0.1" },
  terminal_growth_rate: { key: "terminal_growth_rate", scale: 100, step: "0.1" },
};

function setStatus(message, isError = false) {
  statusEl.textContent = message;
  statusEl.className = isError ? "status error" : "status";
}

async function getJson(url) {
  const response = await fetch(url);
  const payload = await response.json();
  if (!response.ok || payload.ok === false) throw payload;
  return payload;
}

async function postJson(url, body) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const payload = await response.json();
  if (!response.ok || payload.ok === false) throw payload;
  return payload;
}

function filenameFromDisposition(disposition) {
  const match = /filename="?([^"]+)"?/i.exec(disposition || "");
  return match ? match[1] : "valuation-export.xlsx";
}

async function exportCurrentRun() {
  const run = currentRun();
  if (!run?.ui) {
    setStatus("Run a valuation before exporting.", true);
    return;
  }
  setStatus("Building Excel export...");
  const response = await fetch("/api/export/excel", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ui: run.ui }),
  });
  if (!response.ok) {
    let message = "Unable to export Excel.";
    try {
      const payload = await response.json();
      message = payload.error || message;
    } catch (_error) {
      // Keep generic message for non-JSON failures.
    }
    throw new Error(message);
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filenameFromDisposition(response.headers.get("Content-Disposition"));
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
  setStatus("Excel export ready.");
}

function activeChat() {
  return activeWorkspace?.active_chat || null;
}

function currentRun() {
  return previewRun || activeChat()?.current_run || null;
}

function clarificationAnswersFromForm(form) {
  const data = {};
  const formData = new FormData(form);
  for (const [key, value] of formData.entries()) {
    if (String(value).trim()) data[key] = String(value).trim();
  }
  return data;
}

function showTrace(trace) {
  traceTitle.textContent = trace.name || "Value detail";
  traceDisplay.textContent = trace.display || `${trace.value} ${trace.unit || ""}`.trim();
  traceDisplay.className = trace.alert ? "trace-display trace-display-alert" : "trace-display";
  traceMethod.textContent = trace.method || "Not available";
  traceReasoning.textContent = trace.reasoning || "Not available";
  traceConfidence.textContent = trace.confidence || "Not specified";
  traceSource.textContent = trace.source
    ? [trace.source.name, trace.source.period, trace.source.url].filter(Boolean).join(" | ")
    : "No direct source";

  traceInputs.replaceChildren();
  if (!trace.inputs || trace.inputs.length === 0) {
    const item = document.createElement("li");
    item.textContent = "This is a top-level value in the current model.";
    traceInputs.append(item);
  } else {
    for (const input of trace.inputs) {
      const item = document.createElement("li");
      item.textContent = `${input.name}: ${input.display || input.value}`;
      traceInputs.append(item);
    }
  }

  traceIssues.replaceChildren();
  if (!trace.issues || trace.issues.length === 0) {
    const item = document.createElement("li");
    item.textContent = "No active discrepancy or timing warning for this value.";
    traceIssues.append(item);
  } else {
    for (const issue of trace.issues) {
      const item = document.createElement("li");
      item.textContent = `${issue.title}: ${issue.message}`;
      item.className = "issue-text";
      traceIssues.append(item);
    }
  }
  tracePanel.hidden = false;
}

function explainButton(trace) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "explain-button";
  button.textContent = "?";
  button.addEventListener("click", () => showTrace(trace));
  return button;
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll("\"", "&quot;")
    .replaceAll("'", "&#39;");
}

function renderMessageBody(text) {
  const escaped = escapeHtml(text);
  const linked = escaped.replace(/(https?:\/\/[^\s<]+)/g, '<a href="$1" target="_blank" rel="noopener noreferrer">$1</a>');
  return linked.replace(/\n/g, "<br>");
}

function valueWithExplain(trace, className = "") {
  const wrap = document.createElement("div");
  wrap.className = `value-with-explain ${className}`.trim();
  if (trace.alert) wrap.classList.add("value-alert");
  const text = document.createElement("span");
  text.textContent = trace.display || `${trace.value}`;
  wrap.append(text, explainButton(trace));
  return wrap;
}

function setActiveTab(tabName) {
  activeDashboardTab = tabName;
  for (const button of tabButtons) {
    const isActive = button.dataset.tab === tabName;
    button.classList.toggle("tab-button-active", isActive);
    button.setAttribute("aria-selected", isActive ? "true" : "false");
  }
  for (const panel of tabPanels) {
    panel.classList.toggle("tab-panel-active", panel.dataset.tabPanel === tabName);
  }
}

function renderChatList(workspace) {
  chatList.replaceChildren();
  if (!workspace.chats || workspace.chats.length === 0) {
    const empty = document.createElement("p");
    empty.className = "helper";
    empty.textContent = "No chats yet.";
    chatList.append(empty);
    return;
  }

  for (const chat of workspace.chats) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "chat-card";
    if (workspace.active_chat_id === chat.id) button.classList.add("chat-card-active");
    button.innerHTML = `<strong>${chat.title}</strong><span>${chat.latest_value || "No model yet"}</span><small>${chat.checkpoint_count} checkpoints</small>`;
    button.addEventListener("click", async () => {
      const payload = await postJson("/api/chats/select", { chat_id: chat.id });
      activeWorkspace = payload.workspace;
      previewRun = null;
      previewMeta = null;
      pendingSheetOverrides = {};
      pendingClarification = null;
      renderWorkspace(activeWorkspace);
    });
    chatList.append(button);
  }
}

function appendMessageCard(role, content) {
  const card = document.createElement("article");
  card.className = `timeline-card message-card message-${role}`;
  card.innerHTML = `<strong>${role === "user" ? "You" : "Model"}</strong><p>${renderMessageBody(content)}</p>`;
  chatTimeline.append(card);
  chatTimeline.scrollTop = chatTimeline.scrollHeight;
  return card;
}

function showThinkingMessage(text = "Thinking through the model and checking sources. Please wait...") {
  const card = appendMessageCard("assistant", text);
  card.classList.add("message-thinking");
  card.setAttribute("aria-live", "polite");
  return card;
}

function setChatProcessing(isProcessing) {
  isProcessingMessage = isProcessing;
  chatInput.disabled = isProcessing;
  chatForm.querySelector("button[type='submit']").disabled = isProcessing;
}

function appendCheckpointCard(chat, checkpoint) {
  const card = document.createElement("article");
  card.className = "timeline-card checkpoint-card";
  const meta = document.createElement("div");
  meta.className = "checkpoint-meta";
  meta.innerHTML = `<strong>Checkpoint</strong><span>${checkpoint.label}</span><small>${new Date(checkpoint.created_at).toLocaleString()}</small>`;
  const actions = document.createElement("div");
  actions.className = "checkpoint-actions";

  const viewButton = document.createElement("button");
  viewButton.type = "button";
  viewButton.className = "ghost-button";
  viewButton.textContent = "View";
  viewButton.addEventListener("click", () => {
    previewRun = checkpoint.run;
    previewMeta = { label: checkpoint.label, checkpointId: checkpoint.id };
    pendingSheetOverrides = {};
    renderDashboard();
    setStatus(`Previewing checkpoint: ${checkpoint.label}`);
  });

  const restoreButton = document.createElement("button");
  restoreButton.type = "button";
  restoreButton.textContent = "Restore";
  restoreButton.addEventListener("click", async () => {
    setStatus("Restoring checkpoint...");
    const payload = await postJson("/api/chats/restore", {
      chat_id: chat.id,
      checkpoint_id: checkpoint.id,
    });
    activeWorkspace = payload.workspace;
    previewRun = null;
    previewMeta = null;
    pendingSheetOverrides = {};
    pendingClarification = null;
    renderWorkspace(activeWorkspace);
    setStatus(`Restored checkpoint: ${checkpoint.label}`);
  });

  actions.append(viewButton, restoreButton);
  card.append(meta, actions);
  chatTimeline.append(card);
}

function appendClarificationCard() {
  if (!pendingClarification) return;
  const card = document.createElement("article");
  card.className = "timeline-card clarification-card";

  const title = document.createElement("strong");
  title.textContent = "I need one bit of context before I build the model.";
  const summary = document.createElement("p");
  const requiredQuestions = (pendingClarification.questions || []).filter((question) => question.required);
  summary.textContent = requiredQuestions.length > 0
    ? requiredQuestions.map((question) => question.prompt).join(" ")
    : pendingClarification.summary;
  const form = document.createElement("form");
  form.className = "clarification-inline-form";

  const textarea = document.createElement("textarea");
  textarea.name = "freeform";
  textarea.rows = 3;
  textarea.placeholder = requiredQuestions[0]?.placeholder || "Answer in plain English...";
  textarea.required = true;
  form.append(textarea);

  const submit = document.createElement("button");
  submit.type = "submit";
  submit.textContent = "Continue";
  form.append(submit);

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    setStatus("Building model from the chat...");
    try {
      const payload = await postJson("/api/valuation/run", {
        prompt: draftPrompt,
        answers: clarificationAnswersFromForm(form),
      });
      activeWorkspace = payload.workspace;
      previewRun = null;
      previewMeta = null;
      pendingSheetOverrides = {};
      pendingClarification = null;
      renderWorkspace(activeWorkspace);
      setStatus("New valuation chat created.");
    } catch (error) {
      if (error.workflow) {
        pendingClarification = error.workflow;
        renderChatTimeline(activeChat());
      }
      setStatus(error.error || "Unable to build the valuation.", true);
    }
  });

  card.append(title, summary, form);
  chatTimeline.append(card);
}

function renderChatTimeline(chat) {
  chatTimeline.replaceChildren();
  chatThreadTitle.textContent = chat ? chat.title : "Start a valuation chat";

  if (!chat) {
    appendMessageCard("assistant", "Ask for a valuation in plain English. If I need more detail before building the model, I'll ask right here in the conversation.");
    appendClarificationCard();
    return;
  }

  const checkpointIds = new Set((chat.checkpoints || []).map((checkpoint) => checkpoint.id));
  const timeline = [
    ...(chat.messages || []).map((message) => ({ type: "message", created_at: message.created_at, payload: message })),
    ...(chat.checkpoints || []).map((checkpoint) => ({ type: "checkpoint", created_at: checkpoint.created_at, payload: checkpoint })),
  ].sort((a, b) => new Date(a.created_at) - new Date(b.created_at));

  for (const item of timeline) {
    if (item.type === "message") {
      appendMessageCard(item.payload.role, item.payload.content);
    } else if (checkpointIds.has(item.payload.id)) {
      appendCheckpointCard(chat, item.payload);
    }
  }
  appendClarificationCard();
  chatTimeline.scrollTop = chatTimeline.scrollHeight;
}

function renderSummary(run) {
  summarySection.hidden = false;
  summarySection.replaceChildren();
  for (const metric of run.ui.summary_metrics) {
    const card = document.createElement("article");
    card.className = "metric";
    if (metric.trace.alert) card.classList.add("metric-alert");
    const label = document.createElement("span");
    label.textContent = metric.label;
    const value = document.createElement("strong");
    value.append(valueWithExplain(metric.trace));
    card.append(label, value);
    summarySection.append(card);
  }
  const auditCard = document.createElement("article");
  auditCard.className = "metric";
  auditCard.innerHTML = `<span>Audit status</span><strong>${run.report.result.audit_report.status}</strong>`;
  summarySection.append(auditCard);
}

function renderAssumptionPolicy(run) {
  const policy = run.ui.assumption_policy;
  assumptionPolicySection.hidden = !policy;
  assumptionPolicyEl.replaceChildren();
  if (!policy) return;

  const overview = document.createElement("article");
  overview.className = "policy-card policy-card-primary";
  overview.innerHTML = `
    <span>Canonical scenario</span>
    <strong>${escapeHtml(policy.scenario_key)}</strong>
    <p>${escapeHtml(policy.stability_note || "")}</p>
    <small>Matched signals: ${(policy.matched_signals || []).map(escapeHtml).join(", ") || "base_case"}</small>
  `;
  assumptionPolicyEl.append(overview);

  for (const item of policy.policy_adjustments || []) {
    const card = document.createElement("article");
    card.className = "policy-card";
    card.innerHTML = `
      <span>${escapeHtml(item.label)}</span>
      <strong>${escapeHtml(item.value)}</strong>
      <p>${escapeHtml(item.rule)}</p>
      <small>${escapeHtml(item.reasoning)}</small>
    `;
    assumptionPolicyEl.append(card);
  }
}

function pct(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "N/A";
  return `${(Number(value) * 100).toFixed(2)}%`;
}

function compactText(value, maxLength = 180) {
  const text = String(value || "").replace(/\s+/g, " ").trim();
  if (text.length <= maxLength) return text;
  return `${text.slice(0, maxLength - 1).trim()}...`;
}

function analystNumbers(report) {
  const estimates = report.estimates || [];
  if (!estimates.length) return "No revenue-growth numbers parsed";
  return estimates.map((item) => `FY ${escapeHtml(item.year)}: ${pct(item.growth_rate)}`).join("<br>");
}

function analystReasoning(report) {
  const profile = report.profile || {};
  const parts = [];
  if (profile.analyst_cagr !== undefined) {
    parts.push(`Profile CAGR: ${pct(profile.analyst_cagr)} across ${escapeHtml(profile.coverage || 0)} parsed year(s).`);
  }
  if (profile.analyst_revenue !== undefined) {
    parts.push(`Implied period-end revenue: ${formatRawNumber(profile.analyst_revenue)}.`);
  }
  const evidence = (report.estimates || []).map((item) => item.evidence).filter(Boolean).slice(0, 2).join(" ");
  if (evidence) parts.push(compactText(evidence, 220));
  return escapeHtml(parts.join(" "));
}

function renderAnalystAttempts(build) {
  const attempts = (build.analyst_reports || [])[0]?.source_attempts || [];
  if (!attempts.length) return null;
  return renderRawDataTable(
    "Web Sources Attempted",
    ["Source", "Status", "Numbers Parsed"],
    attempts.map((attempt) => [
      `<a href="${escapeHtml(attempt.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(attempt.title)}</a>`,
      escapeHtml(attempt.status || ""),
      escapeHtml(attempt.estimate_count ?? 0),
    ]),
  );
}

function renderRevenueBuild(run) {
  const build = run.ui.assumption_policy?.revenue_build;
  revenueBuildSection.hidden = !build;
  revenueBuildEl.replaceChildren();
  if (!build) return;

  const selectedReport = build.selected_analyst_report || {};
  const selectedCurve = selectedReport.profile?.analyst_curve || [];
  const years = (run.ui.projection_rows || []).map((row) => row.year);

  revenueBuildEl.append(renderRawDataTable(
    "Web Scraping Analyst Reports Analysis",
    ["Source", "Numbers", "Reasoning"],
    (build.analyst_reports || []).map((report) => [
      `<a href="${escapeHtml(report.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(report.title)}</a>`,
      analystNumbers(report),
      analystReasoning(report),
    ]),
  ));

  const attemptsTable = renderAnalystAttempts(build);
  if (attemptsTable) revenueBuildEl.append(attemptsTable);

  revenueBuildEl.append(renderRawDataTable(
    "Self Analysis",
    ["Input", "Numbers", "Reasoning"],
    [
      [
        "Revenue anchor",
        `Historical CAGR ${pct(build.historical_cagr)}<br>Industry ${pct(build.industry_growth_rate)}<br>Segment mix ${pct(build.segment_growth_rate)}<br>Blended anchor ${pct(build.blended_anchor_growth)}`,
        escapeHtml(compactText(build.stability_note || "", 260)),
      ],
      [
        "Segment framework",
        (build.segments || []).map((segment) => `${escapeHtml(segment.name)}: ${pct(segment.growth_rate)} at ${pct(segment.weight)} weight`).join("<br>") || "No segment framework",
        "Self-computed revenue growth starts from historical growth, industry growth, segment mix, and prompt policy, then fades toward terminal growth.",
      ],
      [
        "Source-backed events",
        (build.events || []).slice(0, 4).map((event) => `FY ${escapeHtml(event.year)}: +${escapeHtml(event.uplift_bps)} bps`).join("<br>") || "No event uplifts",
        escapeHtml(compactText((build.events || []).map((event) => event.evidence).join(" "), 260)),
      ],
    ],
  ));

  revenueBuildEl.append(renderRawDataTable(
    "Final Numbers",
    ["Year", "Web Scraping Profile", "Self Analysis", "Final Growth", "Justification"],
    (build.year_growth_rates || []).map((growth, index) => [
      escapeHtml(years[index] || `Year ${index + 1}`),
      selectedCurve[index] === null || selectedCurve[index] === undefined ? "N/A" : pct(selectedCurve[index]),
      pct((build.self_computed_growth_rates || [])[index]),
      pct(growth),
      escapeHtml(compactText((build.reasoning_by_year || [])[index] || "", 360)),
    ]),
  ));
}

function assumptionInput(trace) {
  const config = editableAssumptions[trace.name];
  if (!config || previewRun) return valueWithExplain(trace);

  const wrap = document.createElement("div");
  wrap.className = "sheet-edit-wrap";
  const input = document.createElement("input");
  input.type = "number";
  input.className = "sheet-input";
  input.step = config.step;
  const currentValue = pendingSheetOverrides[config.key] ?? trace.value;
  input.value = String((currentValue * config.scale).toFixed(2));
  input.addEventListener("input", () => {
    const numeric = parseFloat(input.value);
    if (Number.isNaN(numeric)) delete pendingSheetOverrides[config.key];
    else pendingSheetOverrides[config.key] = numeric / config.scale;
    renderSheetActions();
  });
  const suffix = document.createElement("span");
  suffix.className = "sheet-suffix";
  suffix.textContent = config.scale === 100 ? "%" : "";
  wrap.append(input, suffix, explainButton(trace));
  return wrap;
}

function renderSheetActions() {
  const hasPending = Object.keys(pendingSheetOverrides).length > 0 && !previewRun;
  sheetActions.hidden = !hasPending;
}

function renderAssumptions(run) {
  assumptionsSection.hidden = false;
  assumptionsBody.replaceChildren();
  for (const row of run.ui.assumptions) {
    const trace = row.trace;
    const tr = document.createElement("tr");
    if (trace.alert) tr.classList.add("row-alert");

    const name = document.createElement("td");
    name.textContent = trace.name;
    const value = document.createElement("td");
    value.append(assumptionInput(trace));
    const confidence = document.createElement("td");
    confidence.textContent = trace.confidence || "";
    const source = document.createElement("td");
    source.textContent = trace.source ? trace.source.name : "No source";
    const method = document.createElement("td");
    method.textContent = trace.method;
    const reasoning = document.createElement("td");
    reasoning.textContent = trace.reasoning;
    tr.append(name, value, confidence, source, method, reasoning);
    assumptionsBody.append(tr);
  }
  renderSheetActions();
}

function dcfCell(trace) {
  const td = document.createElement("td");
  td.className = "numeric";
  if (trace.alert) td.classList.add("cell-alert");
  td.append(valueWithExplain(trace, "numeric"));
  return td;
}

function renderDcf(run) {
  dcfSection.hidden = false;
  dcfBody.replaceChildren();
  for (const row of run.ui.projection_rows) {
    const tr = document.createElement("tr");
    const year = document.createElement("td");
    year.className = "numeric";
    year.textContent = String(row.year);
    tr.append(
      year,
      dcfCell(row.cells.revenue),
      dcfCell(row.cells.revenue_growth),
      dcfCell(row.cells.ebit),
      dcfCell(row.cells.nopat),
      dcfCell(row.cells.free_cash_flow),
      dcfCell(row.cells.present_value_fcf),
    );
    dcfBody.append(tr);
  }
}

function renderSensitivity(run) {
  sensitivitySection.hidden = false;
  sensitivityEl.replaceChildren();
  for (const row of run.ui.sensitivity_rows) {
    const block = document.createElement("div");
    block.className = "sensitivity-row";
    if (row.values.some((item) => item.alert)) block.classList.add("sensitivity-row-alert");
    const heading = document.createElement("strong");
    heading.textContent = `WACC ${row.wacc}`;
    const list = document.createElement("div");
    list.className = "sensitivity-values";
    for (const item of row.values) {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "sensitivity-chip";
      if (item.alert) chip.classList.add("sensitivity-chip-alert");
      chip.textContent = `TG ${item.growth}: ${item.display}`;
      chip.addEventListener("click", () => showTrace(item));
      list.append(chip);
    }
    block.append(heading, list);
    sensitivityEl.append(block);
  }
}

function renderDiagnostics(run) {
  detailSection.hidden = false;
  explanationEl.textContent = run.report.markdown.split("## Explanation")[1]?.trim() || "";
  qualityIssuesEl.replaceChildren();
  const issues = run.ui.quality_issues || [];
  if (issues.length === 0) {
    const item = document.createElement("li");
    item.textContent = "No source or timing discrepancies were flagged.";
    qualityIssuesEl.append(item);
  } else {
    for (const issue of issues) {
      const item = document.createElement("li");
      item.className = "issue-text";
      item.textContent = `${issue.title}: ${issue.message}`;
      qualityIssuesEl.append(item);
    }
  }
  auditFindingsEl.replaceChildren();
  const findings = run.report.result.audit_report.findings || [];
  if (findings.length === 0) {
    const item = document.createElement("li");
    item.textContent = "No audit warnings.";
    auditFindingsEl.append(item);
  } else {
    for (const finding of findings) {
      const item = document.createElement("li");
      item.textContent = `[${finding.severity}] ${finding.field}: ${finding.message}`;
      auditFindingsEl.append(item);
    }
  }
}

function formatRawNumber(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "N/A";
  return Number(value).toLocaleString(undefined, { maximumFractionDigits: 2 });
}

function sourceLink(source) {
  if (!source) return "No source";
  if (!source.url) return escapeHtml(source.name || "Unknown source");
  return `<a href="${escapeHtml(source.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(source.name || source.url)}</a>`;
}

function renderRawDataTable(title, headers, rows) {
  const article = document.createElement("article");
  article.className = "panel raw-data-panel";
  const heading = document.createElement("h3");
  heading.textContent = title;
  article.append(heading);

  const wrap = document.createElement("div");
  wrap.className = "table-wrap";
  const table = document.createElement("table");
  table.className = "raw-data-table";
  const thead = document.createElement("thead");
  thead.innerHTML = `<tr>${headers.map((header) => `<th>${escapeHtml(header)}</th>`).join("")}</tr>`;
  const tbody = document.createElement("tbody");
  for (const row of rows) {
    const tr = document.createElement("tr");
    tr.innerHTML = row.map((cell) => `<td>${cell}</td>`).join("");
    tbody.append(tr);
  }
  table.append(thead, tbody);
  wrap.append(table);
  article.append(wrap);
  return article;
}

function renderRawData(run) {
  const raw = run.ui.raw_data;
  rawDataSection.hidden = !raw;
  rawDataEl.replaceChildren();
  if (!raw) return;

  const company = document.createElement("article");
  company.className = "panel raw-data-panel";
  company.innerHTML = `
    <h3>Company</h3>
    <p><strong>${escapeHtml(raw.company.company_name)}</strong> (${escapeHtml(raw.company.ticker)})</p>
    <p>Currency: ${escapeHtml(raw.company.currency)}${raw.company.valuation_date ? ` | Valuation date: ${escapeHtml(raw.company.valuation_date)}` : ""}</p>
  `;
  rawDataEl.append(company);

  rawDataEl.append(renderRawDataTable(
    "Historical Financials",
    ["Year", "Revenue", "EBIT", "Free Cash Flow", "Source"],
    (raw.historical_financials || []).map((row) => [
      escapeHtml(row.year),
      formatRawNumber(row.revenue),
      formatRawNumber(row.ebit),
      formatRawNumber(row.free_cash_flow),
      (row.sources || []).map(sourceLink).join("<br>"),
    ]),
  ));

  rawDataEl.append(renderRawDataTable(
    "Market Data",
    ["Field", "Value", "Unit", "Method", "Source"],
    (raw.market_data || []).map((item) => [
      escapeHtml(item.name),
      escapeHtml(item.display || formatRawNumber(item.raw_value)),
      escapeHtml(item.unit || ""),
      escapeHtml(item.method || ""),
      sourceLink(item.source),
    ]),
  ));

  const sources = document.createElement("article");
  sources.className = "panel raw-data-panel";
  sources.innerHTML = "<h3>Sources</h3>";
  const list = document.createElement("ul");
  for (const source of raw.sources || []) {
    const item = document.createElement("li");
    item.innerHTML = `${sourceLink(source)}${source.period ? ` | ${escapeHtml(source.period)}` : ""}${source.retrieved_at ? ` | retrieved ${escapeHtml(source.retrieved_at)}` : ""}`;
    list.append(item);
  }
  if (!list.children.length) {
    const item = document.createElement("li");
    item.textContent = "No source metadata was stored for this run.";
    list.append(item);
  }
  sources.append(list);
  rawDataEl.append(sources);
}

function renderPreviewBanner() {
  if (!previewRun || !previewMeta) {
    previewBanner.hidden = true;
    previewBanner.replaceChildren();
    return;
  }
  previewBanner.hidden = false;
  previewBanner.replaceChildren();
  const text = document.createElement("span");
  text.textContent = `Viewing checkpoint: ${previewMeta.label}`;
  const clearButton = document.createElement("button");
  clearButton.type = "button";
  clearButton.className = "ghost-button";
  clearButton.textContent = "Back to latest";
  clearButton.addEventListener("click", () => {
    previewRun = null;
    previewMeta = null;
    renderDashboard();
  });
  previewBanner.append(text, clearButton);
}

function renderDashboard() {
  const run = currentRun();
  renderPreviewBanner();
  if (!run) {
    emptyState.hidden = true;
    dashboardTabs.hidden = true;
    exportExcelButton.hidden = true;
    summarySection.hidden = true;
    assumptionsSection.hidden = true;
    assumptionPolicySection.hidden = true;
    revenueBuildSection.hidden = true;
    dcfSection.hidden = true;
    detailSection.hidden = true;
    sensitivitySection.hidden = true;
    rawDataSection.hidden = true;
    sheetActions.hidden = true;
    return;
  }
  emptyState.hidden = true;
  dashboardTabs.hidden = false;
  exportExcelButton.hidden = false;
  setActiveTab(activeDashboardTab);
  renderAssumptionPolicy(run);
  renderRevenueBuild(run);
  renderSummary(run);
  renderAssumptions(run);
  renderDcf(run);
  renderSensitivity(run);
  renderDiagnostics(run);
  renderRawData(run);
}

function renderWorkspace(workspace) {
  activeWorkspace = workspace;
  renderChatList(workspace);
  renderChatTimeline(activeChat());
  renderDashboard();
}

async function loadWorkspace() {
  try {
    const payload = await getJson("/api/workspace");
    activeWorkspace = payload.workspace;
    renderWorkspace(activeWorkspace);
  } catch (error) {
    setStatus(error.error || "Unable to load workspace.", true);
  }
}

function resetLocalConversationState() {
  activeWorkspace = { active_chat_id: null, chats: [], active_chat: null };
  previewRun = null;
  previewMeta = null;
  pendingSheetOverrides = {};
  pendingClarification = null;
  draftPrompt = "";
  chatInput.value = "";
  renderWorkspace(activeWorkspace);
}

async function handleChatSubmit(event) {
  event.preventDefault();
  if (isProcessingMessage) return;
  const message = chatInput.value.trim();
  if (!message) return;
  chatInput.value = "";
  setChatProcessing(true);
  setStatus("Working on it...");

  try {
    if (!activeChat()) {
      draftPrompt = message;
      pendingClarification = null;
      renderChatTimeline(null);
      appendMessageCard("user", message);
      showThinkingMessage("Thinking through the request and checking whether enough context exists to build the model...");

      const clarification = await postJson("/api/valuation/clarify", { prompt: message });
      if (clarification.workflow.status === "ready") {
        renderChatTimeline(null);
        appendMessageCard("user", message);
        showThinkingMessage("Fetching financial data and building the DCF. Please wait...");
        const payload = await postJson("/api/valuation/run", { prompt: message, answers: {} });
        activeWorkspace = payload.workspace;
        previewRun = null;
        previewMeta = null;
        pendingSheetOverrides = {};
        pendingClarification = null;
        renderWorkspace(activeWorkspace);
        setStatus("New valuation chat created.");
      } else {
        pendingClarification = clarification.workflow;
        renderChatTimeline(null);
        setStatus("I need a bit more detail before building the model.");
      }
      return;
    }

    appendMessageCard("user", message);
    showThinkingMessage("Thinking through your follow-up and checking whether it changes the model...");
    const payload = await postJson("/api/chats/message", {
      chat_id: activeChat().id,
      message,
    });
    activeWorkspace = payload.workspace;
    previewRun = null;
    previewMeta = null;
    pendingSheetOverrides = {};
    pendingClarification = null;
    renderWorkspace(activeWorkspace);
    setStatus("Follow-up applied.");
  } catch (error) {
    setStatus(error.error || "Unable to process the message.", true);
  } finally {
    setChatProcessing(false);
  }
}

async function applySheetEdits() {
  if (!activeChat()) {
    setStatus("Choose or create a chat first.", true);
    return;
  }
  if (previewRun) {
    setStatus("Return to the latest model before editing values.", true);
    return;
  }
  if (Object.keys(pendingSheetOverrides).length === 0) return;

  setStatus("Applying spreadsheet edits...");
  try {
    const payload = await postJson("/api/chats/model", {
      chat_id: activeChat().id,
      overrides: pendingSheetOverrides,
    });
    activeWorkspace = payload.workspace;
    pendingSheetOverrides = {};
    renderWorkspace(activeWorkspace);
    setStatus("Spreadsheet edits applied.");
  } catch (error) {
    setStatus(error.error || "Unable to apply spreadsheet edits.", true);
  }
}

function resetSheetEdits() {
  pendingSheetOverrides = {};
  renderDashboard();
  setStatus("Spreadsheet edits reset.");
}

function startFreshChat() {
  activeWorkspace = {
    ...(activeWorkspace || { chats: [] }),
    active_chat_id: null,
    active_chat: null,
  };
  previewRun = null;
  previewMeta = null;
  pendingSheetOverrides = {};
  pendingClarification = null;
  draftPrompt = "";
  chatInput.value = "";
  renderChatList(activeWorkspace);
  chatThreadTitle.textContent = "Start a valuation chat";
  chatTimeline.replaceChildren();
  appendMessageCard("assistant", "Ask for a valuation in plain English. If I need more detail before building the model, I'll ask right here in the conversation.");
  renderDashboard();
  setStatus("Ready for a new chat.");
}

async function clearAllWorkspace() {
  setStatus("Clearing saved chats...");
  try {
    const payload = await postJson("/api/workspace/reset", {});
    resetLocalConversationState();
    activeWorkspace = payload.workspace;
    renderWorkspace(activeWorkspace);
    setStatus("All saved chats cleared. Fresh workspace ready.");
  } catch (error) {
    setStatus(error.error || "Unable to clear the workspace.", true);
  }
}

chatForm.addEventListener("submit", handleChatSubmit);
applySheetEditsButton.addEventListener("click", applySheetEdits);
resetSheetEditsButton.addEventListener("click", resetSheetEdits);
newChatButton.addEventListener("click", startFreshChat);
resetWorkspaceButton.addEventListener("click", clearAllWorkspace);
exportExcelButton.addEventListener("click", async () => {
  try {
    await exportCurrentRun();
  } catch (error) {
    setStatus(error.message || "Unable to export Excel.", true);
  }
});
for (const button of tabButtons) {
  button.addEventListener("click", () => setActiveTab(button.dataset.tab));
}
closeTraceButton.addEventListener("click", () => { tracePanel.hidden = true; });
tracePanel.addEventListener("click", (event) => {
  if (event.target === tracePanel) tracePanel.hidden = true;
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !tracePanel.hidden) tracePanel.hidden = true;
});

loadWorkspace();
