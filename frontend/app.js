const serviceForm = document.getElementById("service-form");
const serviceList = document.getElementById("services");
const benchmarkForm = document.getElementById("benchmark-form");
const benchmarkRows = document.getElementById("benchmark-rows");
const benchmarkServicesSelect = document.getElementById("benchmark-services");
const benchmarkDetail = document.getElementById("benchmark-detail");
const benchmarkDetailTitle = document.getElementById("detail-title");
const benchmarkDetailContent = document.getElementById("detail-content");
const promptPreviewEl = document.getElementById("prompt-preview");
const previewPromptBtn = document.getElementById("preview-prompt");

const state = {
  services: [],
  benchmarks: [],
  pollingHandles: {},
};

async function fetchJSON(url, options = {}) {
  const response = await fetch(url, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || `Request failed: ${response.status}`);
  }
  return response.json();
}

function safeParseJSON(value, fallback = {}) {
  if (!value) return fallback;
  try {
    return JSON.parse(value);
  } catch (err) {
    alert("Unable to parse JSON field. Please verify the syntax.");
    throw err;
  }
}

function formatDate(isoString) {
  const date = new Date(isoString);
  return `${date.toLocaleDateString()} ${date.toLocaleTimeString()}`;
}

function renderServices() {
  serviceList.innerHTML = "";
  benchmarkServicesSelect.innerHTML = "";

  if (!state.services.length) {
    const empty = document.createElement("li");
    empty.textContent = "No services configured yet.";
    serviceList.appendChild(empty);
    return;
  }

  state.services.forEach((service) => {
    const item = document.createElement("li");
    const meta = document.createElement("div");
    meta.className = "service-meta";
    meta.innerHTML = `<strong>${service.name}</strong><span>${service.endpoint}</span>`;

    const deleteBtn = document.createElement("button");
    deleteBtn.textContent = "Remove";
    deleteBtn.className = "delete-button";
    deleteBtn.addEventListener("click", async () => {
      if (!confirm(`Delete service ${service.name}?`)) return;
      await fetch(`/api/services/${service.id}`, { method: "DELETE" });
      await loadServices();
    });

    item.append(meta, deleteBtn);
    serviceList.appendChild(item);

    const option = document.createElement("option");
    option.value = service.id;
    option.textContent = service.name;
    benchmarkServicesSelect.appendChild(option);
  });
}

function badge(status) {
  const span = document.createElement("span");
  span.className = `badge ${status}`;
  span.textContent = status.toUpperCase();
  return span;
}

function renderBenchmarks() {
  benchmarkRows.innerHTML = "";
  state.benchmarks.forEach((benchmark) => {
    const row = document.createElement("tr");
    row.innerHTML = `
      <td>${benchmark.name}</td>
      <td>${formatDate(benchmark.created_at)}</td>
      <td></td>
      <td>${benchmark.service_count}</td>
      <td>${benchmark.total_duration_ms ? benchmark.total_duration_ms.toFixed(1) : "-"}</td>
    `;
    const statusCell = row.querySelector("td:nth-child(3)");
    statusCell.appendChild(badge(benchmark.status));
    row.addEventListener("click", () => showBenchmarkDetail(benchmark.id));
    benchmarkRows.appendChild(row);
  });
}

function renderMetricCards(metric) {
  return `
    <div class="metric-card">
      <h4>Latency</h4>
      <span>avg ${metric.avg_latency_ms.toFixed(2)} ms · p95 ${metric.p95_latency_ms.toFixed(2)} ms</span>
    </div>
    <div class="metric-card">
      <h4>Throughput</h4>
      <span>${metric.throughput_rps.toFixed(2)} requests/sec</span>
    </div>
    <div class="metric-card">
      <h4>Token Stats</h4>
      <span>${metric.prompt_tokens} prompt / ${metric.completion_tokens} completion tokens</span>
    </div>
    <div class="metric-card">
      <h4>Decoding TPS</h4>
      <span>${metric.decoding_tps ? metric.decoding_tps.toFixed(2) : "-"}</span>
    </div>
    <div class="metric-card">
      <h4>Prefill TPS</h4>
      <span>${metric.prefill_tps ? metric.prefill_tps.toFixed(2) : "-"}</span>
    </div>
    <div class="metric-card">
      <h4>TPOT (ms/token)</h4>
      <span>${metric.tpot_ms_per_token ? metric.tpot_ms_per_token.toFixed(2) : "-"}</span>
    </div>
  `;
}

async function showBenchmarkDetail(id) {
  try {
    const detail = await fetchJSON(`/api/benchmarks/${id}`);
    benchmarkDetailTitle.textContent = `${detail.name} · ${detail.status.toUpperCase()}`;
    benchmarkDetailContent.innerHTML = detail.metrics
      .map((metric) => `
        <div class="metric-grid">
          <div class="metric-card">
            <h4>${metric.service_name}</h4>
            <span>${metric.successful_requests}/${metric.total_requests} successful</span>
          </div>
          ${renderMetricCards(metric)}
        </div>
      `)
      .join("");
    benchmarkDetail.hidden = false;
    if (detail.status === "running") {
      if (!state.pollingHandles[id]) {
        state.pollingHandles[id] = setInterval(() => showBenchmarkDetail(id), 2500);
      }
    } else if (state.pollingHandles[id]) {
      clearInterval(state.pollingHandles[id]);
      delete state.pollingHandles[id];
      await loadBenchmarks();
    }
  } catch (error) {
    console.error(error);
    alert("Failed to load benchmark details.");
  }
}

async function loadServices() {
  state.services = await fetchJSON("/api/services");
  renderServices();
}

async function loadBenchmarks() {
  state.benchmarks = await fetchJSON("/api/benchmarks");
  renderBenchmarks();
}

serviceForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const formData = new FormData(serviceForm);
  const headers = safeParseJSON(formData.get("headers"));
  const bodyTemplate = safeParseJSON(formData.get("body"), {
    prompt: "{{prompt}}",
    max_tokens: "{{max_output_tokens}}",
  });

  const payload = {
    name: formData.get("name"),
    endpoint: formData.get("endpoint"),
    method: formData.get("method"),
    headers,
    body_template: bodyTemplate,
    description: formData.get("description") || undefined,
    timeout_seconds: Number(formData.get("timeout")) || 30,
  };

  try {
    await fetchJSON("/api/services", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    serviceForm.reset();
    await loadServices();
  } catch (error) {
    alert(error.message);
  }
});

benchmarkForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const formData = new FormData(benchmarkForm);
  const serviceIds = Array.from(benchmarkServicesSelect.selectedOptions).map((option) => option.value);
  if (!serviceIds.length) {
    alert("Select at least one service.");
    return;
  }

  const workload = {
    prompt_tokens: Number(formData.get("prompt-tokens")),
    completion_tokens: Number(formData.get("completion-tokens")),
    concurrency: Number(formData.get("concurrency")),
    total_requests: Number(formData.get("total-requests")),
    prompt_template: formData.get("prompt-template") || undefined,
  };

  const payload = {
    name: formData.get("benchmark-name"),
    service_ids: serviceIds,
    workload,
  };

  try {
    const benchmark = await fetchJSON("/api/benchmarks", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    await loadBenchmarks();
    showBenchmarkDetail(benchmark.id);
  } catch (error) {
    alert(error.message);
  }
});

previewPromptBtn.addEventListener("click", async () => {
  const promptTokens = Number(document.getElementById("prompt-tokens").value || 0);
  const promptTemplate = document.getElementById("prompt-template").value || "";
  try {
    const preview = await fetchJSON("/api/prompts/preview", {
      method: "POST",
      body: JSON.stringify({
        prompt_tokens: promptTokens,
        prompt_template: promptTemplate,
      }),
    });
    promptPreviewEl.textContent = preview.preview;
    promptPreviewEl.hidden = false;
  } catch (error) {
    alert("Unable to generate preview");
  }
});

async function init() {
  await loadServices();
  await loadBenchmarks();
}

init();
