const API_BASE = "http://127.0.0.1:8000";
const API_TIMEOUT_MS = 120_000;

const refreshButtons = [document.querySelector("#refresh-button"), document.querySelector("#check-again")];
const serviceIndicator = document.querySelector("#service-indicator");
const serviceStatus = document.querySelector("#service-status");
const serviceName = document.querySelector("#service-name");
const responseTime = document.querySelector("#response-time");
const lastChecked = document.querySelector("#last-checked");
const healthStateIcon = document.querySelector("#health-state-icon");
const healthTitle = document.querySelector("#health-title");
const healthDetail = document.querySelector("#health-detail");
const healthPill = document.querySelector("#health-pill");
const apiBadge = document.querySelector("#api-badge");
const checkMessage = document.querySelector("#check-message");

const scenarioSelect = document.querySelector("#scenario-select");
const evaluationScenario = document.querySelector("#evaluation-scenario");
const missionError = document.querySelector("#mission-error");
const trainingError = document.querySelector("#training-error");
const evaluationError = document.querySelector("#evaluation-error");

const policySelect = document.querySelector("#policy");
const cancelTraining = document.querySelector("#cancel-training");
let trainingId = null;
let scenarios = [];
let activeMission = null;
let isAgentTrained = false;
let missionBusy = false;
let agentRunning = false;
let agentRunToken = 0;

async function apiRequest(path, { method = "GET", body, timeout = API_TIMEOUT_MS } = {}) {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeout);
  try {
    const response = await fetch(`${API_BASE}${path}`, {
      method,
      headers: body === undefined ? { Accept: "application/json" } : { Accept: "application/json", "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: "no-store",
      signal: controller.signal,
    });
    let payload;
    try { payload = await response.json(); }
    catch { throw new Error(`The backend returned an invalid response (HTTP ${response.status}).`); }
    if (!response.ok) {
      throw new Error(payload.message || payload.error || `Request failed with HTTP ${response.status}.`);
    }
    return payload;
  } catch (error) {
    if (error.name === "AbortError") throw new Error("The backend request timed out. Try again when the server is responsive.");
    if (error instanceof TypeError) throw new Error("Could not reach the backend at 127.0.0.1:8000.");
    throw error;
  } finally {
    clearTimeout(timeoutId);
  }
}

function setStatusVisual(status) {
  const normalized = status === "online" ? "online" : status === "offline" ? "offline" : "pending";
  serviceIndicator.className = `status-indicator ${normalized}`;
  healthStateIcon.className = `health-state-icon ${normalized}-state`;
  healthPill.className = `state-pill ${normalized}-pill`;
  healthPill.textContent = normalized === "online" ? "OPERATIONAL" : normalized === "offline" ? "UNAVAILABLE" : "CHECKING";
  const badgeIndicator = apiBadge.querySelector(".status-indicator");
  badgeIndicator.className = `status-indicator ${normalized}`;
  apiBadge.lastElementChild.textContent = normalized === "online" ? "Operational" : normalized === "offline" ? "Unavailable" : "Checking";
}

function setHealthLoading(isLoading) {
  for (const button of refreshButtons) {
    button.disabled = isLoading;
    button.classList.toggle("is-loading", isLoading && button.id === "refresh-button");
  }
  if (isLoading) {
    serviceStatus.textContent = "Checking";
    healthTitle.textContent = "Connecting to backend";
    healthDetail.textContent = "Waiting for a response from the health endpoint.";
    setStatusVisual("pending");
  }
}

async function checkBackend() {
  setHealthLoading(true);
  const startedAt = performance.now();
  try {
    const payload = await apiRequest("/api/health", { timeout: 8000 });
    const elapsed = Math.round(performance.now() - startedAt);
    if (typeof payload.status !== "string" || typeof payload.service !== "string") throw new Error("Health response is missing status or service fields.");
    const operational = payload.status.toLowerCase() === "ok";
    serviceStatus.textContent = operational ? "Operational" : payload.status;
    serviceName.textContent = payload.service;
    responseTime.textContent = String(elapsed);
    healthTitle.textContent = operational ? "Backend is responding" : "Backend reported a non-operational status";
    healthDetail.textContent = `Service: ${payload.service} · API status: ${payload.status}`;
    checkMessage.textContent = "Health data received from the live backend.";
    setStatusVisual(operational ? "online" : "offline");
  } catch (error) {
    serviceStatus.textContent = "Unavailable";
    serviceName.textContent = error.message;
    responseTime.textContent = "—";
    healthTitle.textContent = "Backend could not be verified";
    healthDetail.textContent = error.message;
    checkMessage.textContent = "The health check failed. You can retry when the backend is available.";
    setStatusVisual("offline");
  } finally {
    lastChecked.textContent = new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit" }).format(new Date());
    setHealthLoading(false);
  }
}

function showError(element, message) {
  element.textContent = message;
  element.hidden = false;
}

function clearError(element) {
  element.textContent = "";
  element.hidden = true;
}

function setMissionBusy(busy) {
  missionBusy = busy;
  syncMissionControls();
}

function syncMissionControls() {
  const hasMission = Boolean(activeMission);
  const missionOpen = hasMission && !activeMission.done;
  scenarioSelect.disabled = missionBusy || scenarios.length === 0;
  document.querySelector("#start-mission").disabled = missionBusy || scenarios.length === 0;
  document.querySelector("#reset-mission").disabled = missionBusy || !hasMission;
  document.querySelector("#agent-step").disabled = missionBusy || !missionOpen || !isAgentTrained || agentRunning;
  const runButton = document.querySelector("#agent-run");
  runButton.textContent = agentRunning ? "Pause agent" : "Run agent";
  runButton.disabled = !agentRunning && (missionBusy || !missionOpen || !isAgentTrained);
  document.querySelector("#evaluate-button").disabled = missionBusy || !isAgentTrained;
}

function updateScenarioInfo() {
  const scenario = scenarios.find((item) => String(item.id) === scenarioSelect.value);
  if (!scenario) {
    document.querySelector("#scenario-info").textContent = scenarios.length ? "Select a scenario to review its mission limits." : "Scenario information is unavailable.";
    return;
  }
  document.querySelector("#scenario-info").textContent = `${scenario.dimensions[0]} × ${scenario.dimensions[1]} map · ${scenario.victims} victim${scenario.victims === 1 ? "" : "s"} · ${scenario.step_limit} step limit`;
}

async function loadScenarios() {
  const payload = await apiRequest("/api/scenarios");
  if (!Array.isArray(payload.scenarios)) throw new Error("Scenario response is missing the scenarios list.");
  scenarios = payload.scenarios;
  scenarioSelect.replaceChildren();
  evaluationScenario.replaceChildren();
  const allOption = document.createElement("option");
  allOption.value = "";
  allOption.textContent = "All scenarios";
  evaluationScenario.append(allOption);
  for (const scenario of scenarios) {
    const option = document.createElement("option");
    option.value = String(scenario.id);
    option.textContent = `${scenario.name} · ${scenario.dimensions.join(" × ")}`;
    scenarioSelect.append(option);
    const evaluationOption = document.createElement("option");
    evaluationOption.value = String(scenario.id);
    evaluationOption.textContent = scenario.name;
    evaluationScenario.append(evaluationOption);
  }
  scenarioSelect.disabled = scenarios.length === 0;
  evaluationScenario.disabled = scenarios.length === 0;
  if (scenarios.length) scenarioSelect.value = String(scenarios[0].id);
  updateScenarioInfo();
  syncMissionControls();
}

function renderMission(mission) {
  activeMission = mission;
  const empty = document.querySelector("#mission-empty");
  const live = document.querySelector("#mission-live");
  const badge = document.querySelector("#mission-badge");
  if (!mission) {
    empty.hidden = false;
    live.hidden = true;
    badge.textContent = "NO MISSION";
    badge.className = "state-pill pending-pill";
    syncMissionControls();
    return;
  }

  empty.hidden = true;
  live.hidden = false;
  scenarioSelect.value = String(scenarios.find((item) => item.name === mission.scenario)?.id ?? "");
  updateScenarioInfo();
  document.querySelector("#map-scenario").textContent = mission.scenario;
  document.querySelector("#map-dimensions").textContent = `${mission.dimensions[0]} × ${mission.dimensions[1]}`;
  document.querySelector("#mission-victims").textContent = `${mission.rescued_count} / ${mission.victims.length}`;
  document.querySelector("#mission-energy").textContent = `${mission.energy_used} EU`;
  document.querySelector("#mission-steps").textContent = `${mission.remaining_steps} / ${mission.step_limit}`;
  document.querySelector("#mission-reward").textContent = Number(mission.total_reward).toFixed(0);
  document.querySelector("#mission-event").textContent = mission.last_event;
  const missionBadge = mission.done ? (mission.success ? "MISSION COMPLETE" : "MISSION ENDED") : "MISSION ACTIVE";
  badge.textContent = missionBadge;
  badge.className = `state-pill ${mission.done ? (mission.success ? "online-pill" : "offline-pill") : "online-pill"}`;
  const details = (mission.robots || []).map((robot, i) =>
    `R${i + 1}: ${robot.energy_used} EU · reward ${robot.reward} · target ${robot.target === null ? "—" : robot.target + 1}`);
  if (mission.map_type === "dynamic") details.push(`${mission.change_count} changes · ${mission.adaptation?.updates || 0} online steps`);
  document.querySelector("#team-status").textContent = details.join(" | ");
  renderMap(mission);
  syncMissionControls();
}

function renderMap(mission) {
  const map = document.querySelector("#mission-map");
  map.replaceChildren();
  const [rows, columns] = mission.dimensions;
  map.style.gridTemplateColumns = `repeat(${columns}, minmax(0, 1fr))`;
  map.style.gridTemplateRows = `repeat(${rows}, minmax(0, 1fr))`;
  map.style.aspectRatio = `${columns} / ${rows}`;
  map.classList.toggle("compact", columns > 8);
  map.setAttribute("aria-label", `${mission.scenario} rescue map, ${mission.dimensions[0]} by ${mission.dimensions[1]}`);
  const walls = new Set(mission.walls.map((point) => point.join(",")));
  const hazards = new Set(mission.hazards.map((point) => point.join(",")));
  const victims = mission.victims.map((victim) => ({ ...victim, key: victim.position.join(",") }));
  const robots = mission.robots || [{ position: mission.position }];
  const robotKeys = robots.map(robot => robot.position.join(","));
  const baseKey = mission.base.join(",");

  for (let row = 0; row < mission.dimensions[0]; row += 1) {
    for (let column = 0; column < mission.dimensions[1]; column += 1) {
      const key = `${row},${column}`;
      const cell = document.createElement("div");
      cell.className = "map-cell";
      cell.setAttribute("role", "gridcell");
      const contents = [];
      if (walls.has(key)) { cell.classList.add("wall"); contents.push("obstacle"); }
      if (hazards.has(key)) { cell.classList.add("hazard"); contents.push("hazard"); }
      if (key === baseKey) { cell.classList.add("base"); contents.push("base"); }
      const tokens = document.createElement("span");
      tokens.className = "map-tokens";
      if (key === baseKey && !robotKeys.includes(key)) tokens.append(makeToken("B", "base-token"));
      for (const [index, victim] of victims.entries()) {
        if (victim.key === key) {
          if (!robotKeys.includes(key)) tokens.append(makeToken(`V${index + 1}`, victim.rescued ? "victim rescued" : "victim"));
          contents.push(victim.rescued ? `victim ${index + 1} rescued` : `victim ${index + 1}`);
        }
      }
      if (robotKeys.includes(key)) {
        const label = robots.length > 1 ? `R${robotKeys.indexOf(key) + 1}` : "R";
        tokens.append(makeToken(label, "robot"));
        contents.push(label);
      }
      if (tokens.childElementCount) cell.append(tokens);
      cell.setAttribute("aria-label", `Row ${row + 1}, column ${column + 1}${contents.length ? `: ${contents.join(", ")}` : ""}`);
      map.append(cell);
    }
  }
}

function makeToken(label, className) {
  const token = document.createElement("span");
  token.className = `map-token ${className}`;
  token.textContent = label;
  return token;
}

async function loadMission() {
  try {
    const payload = await apiRequest("/api/mission");
    if (!payload.mission) throw new Error("Mission response is missing the mission state.");
    renderMission(payload.mission);
  } catch (error) {
    if (error.message === "Create a mission with POST /api/mission/reset") {
      renderMission(null);
      return;
    }
    if (error.message.includes("no_active_mission")) {
      renderMission(null);
      return;
    }
    showError(missionError, error.message);
    renderMission(null);
  }
}

async function resetMission() {
  clearError(missionError);
  agentRunToken += 1;
  agentRunning = false;
  syncMissionControls();
  setMissionBusy(true);
  try {
    const selected = scenarios.find((item) => String(item.id) === scenarioSelect.value);
    if (!selected) throw new Error("Choose a scenario before starting a mission.");
    const payload = await apiRequest("/api/mission/reset", { method: "POST", body: { scenario: selected.id, map_type: document.querySelector("#mission-map-type").value, algorithm: policySelect.value || undefined } });
    renderMission(payload.mission);
  } catch (error) {
    showError(missionError, error.message);
  } finally {
    setMissionBusy(false);
  }
}

async function performMissionStep(path, body) {
  clearError(missionError);
  setMissionBusy(true);
  try {
    const result = await apiRequest(path, { method: "POST", body: { ...body, algorithm: policySelect.value } });
    renderMission(result.mission);
    const reward = Number(result.reward);
    document.querySelector("#mission-event").textContent = `${result.action} · reward ${reward >= 0 ? "+" : ""}${reward.toFixed(0)} · ${result.mission.last_event}`;
    return result;
  } catch (error) {
    showError(missionError, error.message);
    if (error.message.toLowerCase().includes("mission") && (error.message.toLowerCase().includes("ended") || error.message.toLowerCase().includes("reset"))) await loadMission();
    return null;
  } finally {
    setMissionBusy(false);
  }
}

async function loadAgent() {
  const payload = await apiRequest("/api/agent");
  if (!payload.agent) throw new Error("Agent status response is missing the agent field.");
  policySelect.replaceChildren(...payload.available.map(name => new Option(name, name)));
  if (payload.agent.trained) policySelect.value = payload.agent.algorithm;
  renderAgent(payload.agent);
  if (payload.agent.trained) await loadCurves();
}

async function loadCurves() {
  const { history } = await apiRequest("/api/training/metrics");
  const series = new Map();
  for (const row of history) {
    const name = `${row.algorithm} · ${row.difficulty} · ${row.map_type}`;
    if (!series.has(name)) series.set(name, []);
    series.get(name).push(row);
  }
  if (!series.size) return;
  const select = document.querySelector("#curve-series");
  select.replaceChildren(...Array.from(series.keys(), name => new Option(name, name)));
  select.disabled = false;
  select.onchange = () => {
    const rows = series.get(select.value);
    const last = rows[rows.length - 1];
    const svg = document.querySelector("#curve");
    svg.removeAttribute("hidden");
    svg.querySelector("polyline").setAttribute("points", rows.map((r, i) =>
      `${34 + 310 * i / Math.max(rows.length - 1, 1)},${92 - 84 * r.rolling_success}`).join(" "));
    document.querySelector("#curve-summary").textContent =
      `${rows.length} episodes · latest window ${(100 * last.rolling_success).toFixed(1)}% · mean reward ${last.rolling_reward.toFixed(1)}`;
  };
  select.onchange();
}

function renderAgent(agent) {
  isAgentTrained = Boolean(agent.trained);
  const indicator = document.querySelector("#agent-indicator");
  indicator.className = `status-indicator ${isAgentTrained ? "online" : "pending"}`;
  document.querySelector("#agent-status-title").textContent = isAgentTrained ? `${agent.algorithm} ready` : "Agent has not been trained";
  const successRate = typeof agent.last_training_success_rate === "number" ? ` · latest training-window success ${(agent.last_training_success_rate * 100).toFixed(1)}%` : "";
  document.querySelector("#agent-status-detail").textContent = isAgentTrained
    ? `${agent.training_episodes} training episodes · ${agent.states_learned} states learned${successRate} · saved locally`
    : "Train the policy before running or evaluating the agent.";
  document.querySelector("#agent-ready-label").textContent = isAgentTrained ? `${agent.training_episodes} episodes trained` : "Train the agent first";
  syncMissionControls();
}

async function handleTraining(event) {
  event.preventDefault();
  clearError(trainingError);
  const episodes = Number(document.querySelector("#training-episodes").value);
  const seed = Number(document.querySelector("#training-seed").value);
  if (!Number.isInteger(episodes) || episodes < 1 || episodes > 20_000 || !Number.isInteger(seed)) {
    showError(trainingError, "Episodes must be from 1 to 20,000 and the seed must be an integer.");
    return;
  }
  const field = id => document.getElementById(id).value;
  const config = { episodes, seed, algorithm: field("algorithm"), difficulty: field("difficulty"), map_type: field("training-map") };
  for (const key of ["alpha", "gamma", "epsilon", "decay", "minimum"]) config[key] = Number(field(key));
  const button = document.querySelector("#train-button");
  button.disabled = true;
  button.textContent = "Training…";
  clearResults("Training a new policy. Evaluate it to view updated results.");
  document.querySelector("#agent-status-title").textContent = `Training ${config.algorithm} · ${episodes} episodes`;
  document.querySelector("#agent-status-detail").textContent = "The backend is running the training episodes. This may take a moment.";
  try {
    const { job } = await apiRequest("/api/agent/train", { method: "POST", body: config });
    trainingId = job.id;
    cancelTraining.disabled = false;
    while (true) {
      await wait(400);
      const status = await apiRequest("/api/training");
      if (status.job.id !== job.id) throw new Error("Training job changed. Check agent status.");
      if (status.job.status === "completed") {
        await loadAgent();
        evaluationScenario.value = config.difficulty === "all" ? "" : String(scenarios.find(s => s.name === config.difficulty).id);
        document.querySelector("#evaluation-map").value = config.map_type;
        break;
      }
      if (["cancelled", "failed"].includes(status.job.status)) {
        throw new Error(status.job.error || "Training cancelled.");
      }
      document.querySelector("#agent-status-detail").textContent =
        `${status.job.completed} / ${status.job.total} episodes completed`;
    }
  } catch (error) {
    showError(trainingError, error.message);
    try { await loadAgent(); } catch { /* Preserve the original training error. */ }
  } finally {
    button.disabled = false;
    trainingId = null;
    cancelTraining.disabled = true;
    button.textContent = "Train policy";
  }
}

async function handleEvaluation(event) {
  event.preventDefault();
  clearError(evaluationError);
  clearError(evaluationError);
  const episodes = Number(document.querySelector("#evaluation-episodes").value);
  const seed = Number(document.querySelector("#evaluation-seed").value);
  if (!Number.isInteger(episodes) || episodes < 1 || episodes > 1000 || !Number.isInteger(seed)) {
    showError(evaluationError, "Episodes must be from 1 to 1,000 and the seed must be an integer.");
    return;
  }
  const body = { episodes, seed, scenario: null, algorithm: policySelect.value,
    map_type: document.querySelector("#evaluation-map").value };
  if (evaluationScenario.value !== "") body.scenario = Number(evaluationScenario.value);
  const button = document.querySelector("#evaluate-button");
  button.disabled = true;
  button.textContent = "Evaluating…";
  try {
    const result = await apiRequest("/api/agent/evaluate", { method: "POST", body });
    renderResults(result);
  } catch (error) {
    showError(evaluationError, error.message);
  } finally {
    button.textContent = "Evaluate policy";
    syncMissionControls();
  }
}

function renderResults(result) {
  if (!Array.isArray(result.results)) throw new Error("Evaluation response is missing its results list.");
  const body = document.querySelector("#results-body");
  body.replaceChildren();
  for (const item of result.results) {
    const row = document.createElement("tr");
    const values = [
      item.scenario,
      item.episodes,
      `${(item.success_rate * 100).toFixed(1)}%`,
      Number(item.average_reward).toFixed(1),
      Number(item.average_steps).toFixed(1),
      Number(item.average_energy_used).toFixed(1),
      Number(item.average_hazards).toFixed(2),
      Number(item.average_victims_rescued).toFixed(2),
    ];
    for (const [index, value] of values.entries()) {
      const cell = document.createElement("td");
      cell.textContent = value;
      if (index === 2) cell.className = item.success_rate > 0 ? "result-success" : "result-failure";
      row.append(cell);
    }
    body.append(row);
  }
  document.querySelector("#results-caption").textContent = `${result.algorithm} · seed ${result.seed}`;
  document.querySelector("#results-empty").hidden = true;
  document.querySelector("#results-table-wrap").hidden = false;
  clearError(evaluationError);
}

function clearResults(message = "Train the agent, then evaluate it to populate results from the backend.") {
  document.querySelector("#results-body").replaceChildren();
  document.querySelector("#results-table-wrap").hidden = true;
  const empty = document.querySelector("#results-empty");
  empty.textContent = message;
  empty.hidden = false;
  document.querySelector("#results-caption").textContent = "No evaluation run yet";
}

function wait(milliseconds) {
  return new Promise((resolve) => setTimeout(resolve, milliseconds));
}

async function toggleAgentRun() {
  if (agentRunning) {
    agentRunning = false;
    agentRunToken += 1;
    syncMissionControls();
    return;
  }
  if (!activeMission || activeMission.done || !isAgentTrained) return;
  agentRunning = true;
  const token = ++agentRunToken;
  syncMissionControls();
  while (agentRunning && token === agentRunToken && activeMission && !activeMission.done) {
    const result = await performMissionStep("/api/mission/agent-step", {});
    if (!result || result.terminated || result.truncated) break;
    await wait(300);
  }
  if (token === agentRunToken) agentRunning = false;
  syncMissionControls();
}

function updateNavigation() {
  const target = window.location.hash || "#overview";
  for (const link of document.querySelectorAll(".nav-item")) {
    const active = link.getAttribute("href") === target;
    link.classList.toggle("active", active);
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
}

cancelTraining.addEventListener("click", async () => {
  try {
    await apiRequest("/api/training/cancel", { method: "POST", body: { id: trainingId } });
    cancelTraining.disabled = true;
  } catch (error) { showError(trainingError, error.message); }
});
scenarioSelect.addEventListener("change", updateScenarioInfo);
document.querySelector("#start-mission").addEventListener("click", resetMission);
document.querySelector("#reset-mission").addEventListener("click", resetMission);
document.querySelector("#agent-step").addEventListener("click", () => performMissionStep("/api/mission/agent-step", {}));
document.querySelector("#agent-run").addEventListener("click", toggleAgentRun);
document.querySelector("#training-form").addEventListener("submit", handleTraining);
document.querySelector("#evaluation-form").addEventListener("submit", handleEvaluation);
for (const button of refreshButtons) button.addEventListener("click", checkBackend);
window.addEventListener("hashchange", updateNavigation);

async function initializeDashboard() {
  const results = await Promise.allSettled([loadScenarios(), loadAgent(), loadMission()]);
  if (results[0].status === "rejected") {
    document.querySelector("#scenario-info").textContent = results[0].reason.message;
    showError(missionError, results[0].reason.message);
  }
  if (results[1].status === "rejected") {
    document.querySelector("#agent-status-title").textContent = "Agent status unavailable";
    document.querySelector("#agent-status-detail").textContent = results[1].reason.message;
  }
  syncMissionControls();
}

updateNavigation();
checkBackend();
initializeDashboard();
