// 叙事合理性验证器 —— 前端逻辑（原生 JS）
const $ = (id) => document.getElementById(id);

const LS_KEY = "fran_webapp_cfg";

function collectConfig() {
  return {
    base_url: $("base_url").value.trim(),
    model: $("model").value.trim(),
    api_key: $("api_key").value.trim(),
    reasoning_effort: $("reasoning_effort").value || null,
    extra: $("extra").value.trim() || null,
  };
}

function saveConfig() {
  const cfg = collectConfig();
  const remember = $("remember").checked;
  const toStore = {
    base_url: cfg.base_url, model: cfg.model,
    reasoning_effort: $("reasoning_effort").value,
    extra: $("extra").value,
    title: $("title").value, mode: $("mode").value, max_chars: $("max_chars").value,
    remember,
  };
  if (remember) toStore.api_key = cfg.api_key; // 仅用户勾选时存本机
  localStorage.setItem(LS_KEY, JSON.stringify(toStore));
}

function loadConfig() {
  let s = {};
  try { s = JSON.parse(localStorage.getItem(LS_KEY) || "{}"); } catch (e) {}
  if (s.base_url) $("base_url").value = s.base_url;
  if (s.model) $("model").value = s.model;
  if (s.api_key) { $("api_key").value = s.api_key; $("remember").checked = true; }
  if (s.reasoning_effort !== undefined) $("reasoning_effort").value = s.reasoning_effort;
  if (s.extra) $("extra").value = s.extra;
  if (s.title) $("title").value = s.title;
  if (s.mode) $("mode").value = s.mode;
  if (s.max_chars) $("max_chars").value = s.max_chars;
  if (!s.base_url) {
    $("base_url").value = "https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1";
  }
  if (!s.model) $("model").value = "deepseek-v4.1-flash";
}

function setStatus(el, text, cls) {
  el.textContent = text;
  el.className = "status " + (cls || "");
}

// ---------------------------------------------------------------------------
// 测试连接
// ---------------------------------------------------------------------------
async function testConnection() {
  const btn = $("btn-test"), st = $("test-status");
  btn.disabled = true;
  setStatus(st, "测试中…", "");
  try {
    const res = await fetch("/api/test", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ llm: collectConfig() }),
    });
    const data = await res.json();
    if (data.ok) setStatus(st, `✓ 连接成功：${(data.reply || "").slice(0, 20)}`, "ok");
    else setStatus(st, `✗ ${data.error}`, "err");
  } catch (e) {
    setStatus(st, `✗ ${e}`, "err");
  } finally {
    btn.disabled = false;
  }
}

// ---------------------------------------------------------------------------
// 分析
// ---------------------------------------------------------------------------
let pollTimer = null;

function setProgress(done, total) {
  const wrap = $("progress-wrap"), bar = $("progress-bar"), txt = $("progress-text");
  wrap.classList.remove("hidden");
  if (total > 0) {
    bar.style.width = Math.round((done / total) * 100) + "%";
    txt.textContent = `抽取进度 ${done}/${total}`;
  } else {
    bar.style.width = "15%";
    txt.textContent = "正在抽取…";
  }
}

async function runAnalysis() {
  saveConfig();
  const text = $("text").value.trim();
  if (!text) { alert("请输入待分析文本"); return; }
  const cfg = collectConfig();
  if (!cfg.base_url || !cfg.model || !cfg.api_key) { alert("请填写 LLM 的 Base URL / Model / API Key"); return; }

  const btn = $("btn-run");
  btn.disabled = true;
  clearResult();
  setProgress(1, 0);

  try {
    const res = await fetch("/api/analyze", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        llm: cfg, text,
        title: $("title").value.trim() || "未命名",
        mode: $("mode").value,
        max_chars: parseInt($("max_chars").value || "8000", 10),
      }),
    });
    const data = await res.json();
    if (!data.ok) { showError(data.error || "启动失败"); btn.disabled = false; return; }
    pollJob(data.job_id);
  } catch (e) {
    showError(String(e));
    btn.disabled = false;
  }
}

function pollJob(jobId) {
  clearInterval(pollTimer);
  pollTimer = setInterval(async () => {
    try {
      const res = await fetch(`/api/job/${jobId}`);
      const data = await res.json();
      if (!data.ok) { clearInterval(pollTimer); showError(data.error); return; }
      if (data.status === "done") {
        clearInterval(pollTimer);
        $("progress-wrap").classList.add("hidden");
        renderResult(data.result);
        $("btn-run").disabled = false;
      } else if (data.status === "error") {
        clearInterval(pollTimer);
        showError(data.error || "分析失败");
        $("btn-run").disabled = false;
      } else {
        setProgress(data.progress || 0, data.total || 0);
      }
    } catch (e) {
      clearInterval(pollTimer);
      showError(String(e));
      $("btn-run").disabled = false;
    }
  }, 1200);
}

// ---------------------------------------------------------------------------
// 渲染
// ---------------------------------------------------------------------------
function clearResult() {
  ["conclusion", "stats", "categories-wrap", "review-wrap", "violations-wrap"]
    .forEach((id) => $(id).classList.add("hidden"));
  $("empty").classList.remove("hidden");
  $("empty").textContent = "正在分析…";
}

function showError(msg) {
  clearResult();
  const c = $("conclusion");
  c.classList.remove("hidden");
  c.className = "conclusion err";
  c.textContent = "分析出错：" + msg;
  $("empty").classList.add("hidden");
}

function renderResult(r) {
  $("empty").classList.add("hidden");

  const c = $("conclusion");
  c.classList.remove("hidden");
  let cls = "ok";
  if (r.stats.errors > 0) cls = "err";
  else if (r.needs_review.length > 0) cls = "warn";
  c.className = "conclusion " + cls;
  c.textContent = r.conclusion;

  $("stats").classList.remove("hidden");
  $("st-char").textContent = r.stats.characters;
  $("st-event").textContent = r.stats.events;
  $("st-error").textContent = r.stats.errors;
  $("st-warn").textContent = r.stats.warnings;

  const cats = r.residuals || {};
  const keys = Object.keys(cats);
  if (keys.length) {
    $("categories-wrap").classList.remove("hidden");
    $("categories").innerHTML = keys
      .map((k) => `<span class="chip">${k} <b>${cats[k]}</b></span>`)
      .join("");
  }

  if (r.needs_review && r.needs_review.length) {
    $("review-wrap").classList.remove("hidden");
    $("review-table").querySelector("tbody").innerHTML = r.needs_review
      .map((x) => `<tr><td>${x.event_id || "-"}</td><td>${x.code}</td><td>${escapeHtml(x.message)}</td></tr>`)
      .join("");
  }

  const vs = (r.violations || []).filter((v) => v.severity !== "info");
  if (vs.length) {
    $("violations-wrap").classList.remove("hidden");
    $("violations").innerHTML = vs
      .map((v) => `<li><span class="sev ${v.severity}">${v.severity}</span>
        <b>${v.code}</b> ${escapeHtml(v.message)}</li>`)
      .join("");
  }
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (m) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m]));
}

// ---------------------------------------------------------------------------
// 绑定
// ---------------------------------------------------------------------------
document.addEventListener("DOMContentLoaded", () => {
  loadConfig();
  $("btn-test").addEventListener("click", testConnection);
  $("btn-run").addEventListener("click", runAnalysis);
  $("btn-clear").addEventListener("click", clearResult);
  ["base_url", "model", "reasoning_effort", "extra", "title", "mode", "max_chars", "remember"]
    .forEach((id) => $(id).addEventListener("change", saveConfig));
});