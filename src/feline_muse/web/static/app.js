const state = {
  methods: [],
  methodNames: new Map(),
  recipes: [],
  previewUrl: null,
};

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function shortId(value) {
  return value ? value.slice(0, 8) : "—";
}

function formatConfidence(value) {
  return typeof value === "number" ? value.toFixed(2) : "—";
}

function methodName(methodId) {
  return state.methodNames.get(methodId) || shortId(methodId);
}

function colorForMethod(methodId) {
  const hue = parseInt((methodId || "0").slice(0, 4), 16) % 360;
  return `hsl(${hue} 52% 42%)`;
}

async function fetchJson(url, options) {
  const response = await fetch(url, { cache: "no-store", ...options });
  const text = await response.text();
  let data = {};
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { error: text };
    }
  }
  if (!response.ok) {
    throw new Error(data.error || `${response.status} ${response.statusText}`);
  }
  return data;
}

function setStatus(message, kind) {
  const status = document.getElementById("status");
  status.textContent = message;
  status.className = `status ${kind || ""}`.trim();
}

function fillSelect(select, items, valueKey, label) {
  select.replaceChildren();
  if (!items.length) {
    select.append(new Option("无可选项", ""));
    select.disabled = true;
    return;
  }
  for (const item of items) {
    select.append(new Option(label(item), item[valueKey]));
  }
  select.disabled = false;
  select.dispatchEvent(new Event("change"));
}

async function loadMethods() {
  const data = await fetchJson("/api/methods");
  state.methods = data.methods || [];
  state.methodNames = new Map(state.methods.map((method) => [method.method_id, method.name]));
  fillSelect(
    document.getElementById("method"),
    state.methods,
    "method_id",
    (method) => `${method.name} · ${method.source_type}`
  );
}

async function loadRecipes() {
  const data = await fetchJson("/api/recipes");
  state.recipes = data.recipes || [];
  fillSelect(
    document.getElementById("recipe"),
    state.recipes,
    "file",
    (recipe) => `${recipe.name} · ${recipe.model}`
  );
  if (data.errors && data.errors.length) {
    setStatus(`有 ${data.errors.length} 个 recipe 无法加载`, "error");
  }
}

function syncSliderOutputs() {
  const temperature = document.getElementById("temperature");
  const maxTokens = document.getElementById("max_tokens");
  document.getElementById("temperature-value").textContent = temperature.value;
  document.getElementById("max_tokens-value").textContent = maxTokens.value;
}

function applyRecipeDefaults() {
  const select = document.getElementById("recipe");
  const recipe = state.recipes.find((item) => item.file === select.value);
  if (!recipe) return;
  const temperature = document.getElementById("temperature");
  const maxTokens = document.getElementById("max_tokens");
  if (recipe.parameters && recipe.parameters.temperature !== undefined) {
    temperature.value = recipe.parameters.temperature;
  }
  if (recipe.parameters && recipe.parameters.max_tokens !== undefined) {
    maxTokens.value = recipe.parameters.max_tokens;
  }
  syncSliderOutputs();
}

function showPreview(file) {
  if (!file) return;
  if (state.previewUrl) {
    URL.revokeObjectURL(state.previewUrl);
  }
  state.previewUrl = URL.createObjectURL(file);
  const image = document.getElementById("image-preview");
  image.src = state.previewUrl;
  image.alt = `当前分析图片：${file.name}`;
  document.getElementById("image-panel").hidden = false;
}

function clearView() {
  if (state.previewUrl) {
    URL.revokeObjectURL(state.previewUrl);
    state.previewUrl = null;
  }
  document.getElementById("image-preview").removeAttribute("src");
  document.getElementById("image-panel").hidden = true;
  document.getElementById("summary-panel").hidden = true;
  document.getElementById("summary-content").replaceChildren(
    el("p", "empty", "还没有结果。")
  );
  document.getElementById("warnings").textContent = "";
  document.getElementById("claims-list").replaceChildren(el("li", "empty", "还没有结果。"));
  document.getElementById("coverage-chart").replaceChildren(
    el("p", "empty", "还没有结果。")
  );
  document.getElementById("confidence-chart").replaceChildren(
    el("p", "empty", "还没有结果。")
  );
  document.getElementById("image").value = "";
  setStatus("已清空当前分析视图。", "");
}

function renderSummary(view) {
  const panel = document.getElementById("summary-panel");
  const container = document.getElementById("summary-content");
  container.replaceChildren();
  panel.hidden = false;
  const summary = view.summary;
  if (!summary || summary.claim_count === 0) {
    container.append(el("p", "empty", "这次没有可汇总的 claims。"));
    return;
  }
  const range =
    summary.confidence_min === null
      ? "—"
      : `${formatConfidence(summary.confidence_min)}–${formatConfidence(summary.confidence_max)}`;
  container.append(
    el(
      "p",
      "summary-line",
      `共 ${summary.claim_count} 条 claims · ${summary.method_count} 种方法 · 置信度 ${range} · 高置信（≥0.8）${summary.high_confidence_count} 条`
    )
  );
  if (summary.methods.length) {
    container.append(
      el(
        "p",
        "summary-line",
        `方法覆盖：${summary.methods
          .map((item) => `${methodName(item.method_id)}（${item.claim_count} 条）`)
          .join("、")}`
      )
    );
  }
  const top = el("div", "summary-top");
  top.append(el("h3", "summary-subtitle", "置信度 top 3（原文 + 依据）"));
  for (const claim of summary.top_claims) {
    const item = el("div", "summary-claim");
    item.append(
      el("p", "summary-original", `原文：${claim.text}`),
      el("p", "summary-evidence", `依据：${claim.evidence}`),
      el("span", "confidence-badge", `置信度 ${formatConfidence(claim.confidence)}`)
    );
    top.append(item);
  }
  container.append(top);
}

function renderClaims(view) {
  const list = document.getElementById("claims-list");
  list.replaceChildren();
  if (!view.claims.length) {
    list.append(el("li", "empty", "这次没有产生 claims（可能是失败记录）。"));
    return;
  }
  for (const claim of view.claims) {
    const item = el("li", "claim");
    const header = el("div", "claim-header");
    header.append(
      el("p", "claim-text", claim.text),
      el("span", "confidence-badge", `置信度 ${formatConfidence(claim.confidence)}`)
    );
    item.append(
      header,
      el("p", "claim-evidence", `依据：${claim.evidence}`),
      el(
        "p",
        "claim-meta",
        `方法 ${methodName(claim.method_id)} · claim ${claim.claim_index}`
      )
    );
    list.append(item);
  }
}

function renderCoverage(view) {
  const container = document.getElementById("coverage-chart");
  container.replaceChildren();
  if (!view.method_coverage.length) {
    container.append(el("p", "empty", "没有方法覆盖数据。"));
    return;
  }
  const max = Math.max(...view.method_coverage.map((item) => item.claim_count), 1);
  for (const item of view.method_coverage) {
    const row = el("div", "bar-row");
    const label = el(
      "div",
      "bar-label",
      `${methodName(item.method_id)}（${item.observation_count} 条记录）`
    );
    const track = el("div", "bar-track");
    const fill = el("div", "bar-fill");
    fill.style.width = `${(item.claim_count / max) * 100}%`;
    fill.style.background = colorForMethod(item.method_id);
    track.append(fill);
    row.append(label, track, el("div", "bar-value", `${item.claim_count} 条线索`));
    container.append(row);
  }
}

function renderConfidence(view) {
  const container = document.getElementById("confidence-chart");
  container.replaceChildren();
  if (!view.claims.length) {
    container.append(el("p", "empty", "没有 claims，无法画置信度分布。"));
    return;
  }
  const buckets = [
    { label: "0.0–0.2", min: 0.0, max: 0.2, count: 0 },
    { label: "0.2–0.4", min: 0.2, max: 0.4, count: 0 },
    { label: "0.4–0.6", min: 0.4, max: 0.6, count: 0 },
    { label: "0.6–0.8", min: 0.6, max: 0.8, count: 0 },
    { label: "0.8–1.0", min: 0.8, max: 1.01, count: 0 },
  ];
  for (const claim of view.claims) {
    const confidence = Number(claim.confidence);
    const bucket = buckets.find((item) => confidence >= item.min && confidence < item.max);
    if (bucket) bucket.count += 1;
  }
  const max = Math.max(...buckets.map((bucket) => bucket.count), 1);
  for (const bucket of buckets) {
    const row = el("div", "bar-row");
    const track = el("div", "bar-track");
    const fill = el("div", "bar-fill confidence-fill");
    fill.style.width = `${(bucket.count / max) * 100}%`;
    track.append(fill);
    row.append(
      el("div", "bar-label", bucket.label),
      track,
      el("div", "bar-value", `${bucket.count} 条`)
    );
    container.append(row);
  }
  container.append(el("p", "fine-print", `共 ${view.claims.length} 条 claims`));
}

function renderView(view, record, warnings) {
  renderSummary(view);
  renderClaims(view);
  renderCoverage(view);
  renderConfidence(view);
  document.getElementById("warnings").textContent = (warnings || []).join(" ");
  const status = record.status === "success" ? "完成" : "失败";
  setStatus(
    `${status} · ${record.claims.length} 条 claims`,
    record.status === "success" ? "ok" : "error"
  );
  if (record.status !== "success" && record.error) {
    setStatus(`${status}：${record.error}`, "error");
  }
}

async function handleSubmit(event) {
  event.preventDefault();
  const imageInput = document.getElementById("image");
  const methodSelect = document.getElementById("method");
  const recipeSelect = document.getElementById("recipe");
  const button = document.getElementById("analyze-button");

  if (!imageInput.files.length) {
    setStatus("请选择一张 PNG 或 JPEG 图片。", "error");
    return;
  }
  if (!methodSelect.value || !recipeSelect.value) {
    setStatus("请选择方法和 recipe。", "error");
    return;
  }

  showPreview(imageInput.files[0]);
  const form = new FormData();
  form.append("image", imageInput.files[0]);
  form.append("method_id", methodSelect.value);
  form.append("recipe", recipeSelect.value);
  const temperature = document.getElementById("temperature").value.trim();
  const maxTokens = document.getElementById("max_tokens").value.trim();
  if (temperature) form.append("temperature", temperature);
  if (maxTokens) form.append("max_tokens", maxTokens);

  button.disabled = true;
  setStatus("分析中…", "working");
  try {
    const data = await fetchJson("/api/analyze", { method: "POST", body: form });
    renderView(data.view, data.record, data.warnings);
  } catch (error) {
    setStatus(error.message, "error");
  } finally {
    button.disabled = false;
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  document.getElementById("analyze-form").addEventListener("submit", handleSubmit);
  document.getElementById("recipe").addEventListener("change", applyRecipeDefaults);
  document.getElementById("clear-button").addEventListener("click", clearView);
  document.getElementById("image").addEventListener("change", (event) => {
    const file = event.target.files[0];
    if (file) showPreview(file);
  });
  document.getElementById("temperature").addEventListener("input", syncSliderOutputs);
  document.getElementById("max_tokens").addEventListener("input", syncSliderOutputs);
  syncSliderOutputs();

  try {
    await loadMethods();
  } catch (error) {
    setStatus(`方法加载失败：${error.message}`, "error");
  }
  try {
    await loadRecipes();
  } catch (error) {
    setStatus(`recipe 加载失败：${error.message}`, "error");
  }
});
