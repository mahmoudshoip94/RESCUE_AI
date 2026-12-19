const API_BASE = "http://127.0.0.1:8101";
const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const paths = {
  grid: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  chip: "M5 5h14v14H5z M9 9h6v6H9z M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3",
  bars: "M3 21h18M5 17v-6m6 6V3m6 14V7",
  settings: "M3 6h5m4 0h9M3 12h11m4 0h3M3 18h3m4 0h11M8 4h4v4H8zM14 10h4v4h-4zM6 16h4v4H6z",
  reset: "M3 4v6h6M3 10a9 9 0 119 11 9 9 0 01-8-5",
  box: "M12 2l9 5v10l-9 5-9-5V7z M3 7l9 5 9-5m-9 5v10M8 5l9 5",
  expand: "M3 9V3h6m6 0h6v6M3 15v6h6m6 0h6v-6",
  pulse: "M2 12h5l3-9 4 18 3-9h5",
  bot: "M5 7h14q2 0 2 2v9q0 2-2 2H5q-2 0-2-2V9q0-2 2-2ZM12 7V3H9m-1 9v2m8-2v2M1 12v4m22-4v4",
  log: "M3 5l6 6-6 6m9 1h9",
  play: "M6 4l13 8-13 8z",
  pause: "M7 5h3v14H7zM14 5h3v14h-3z",
  book: "M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14",
  arrow: "M3 12h18m-7-7 7 7-7 7",
  hazard: "M12 3L2 21h20zM12 10v4m0 3v.2",
  star: "M12 2l3 6 7 1-5 5 1 7-6-3-6 3 1-7-5-5 7-1z",
  steps: "M3 20v-5h6v-5h6V5h6",
  energy: "M14 2L4 14h7l-1 8 10-12h-7z",
  person: "M8 7a4 4 0 108 0 4 4 0 10-8 0M4 21q0-7 8-7t8 7",
  check: "M3 12l6 6L21 5",
  wall: "M4 4h16v16H4zM8 14l4-4m0 4 4-4",
  clock: "M12 2a10 10 0 100 20 10 10 0 100-20M12 6v6l4 2",
};
function icon(name, color = "currentColor") {
  const fill = ["play", "pause"].includes(name) ? "currentColor" : "none";
  return `<svg aria-hidden="true" style="color:${colors[color] || color}" viewBox="0 0 24 24" fill="${fill}" stroke="currentColor" stroke-width="1.9" stroke-linejoin="round" stroke-linecap="round"><path d="${paths[name]}"/></svg>`;
}
$$("[data-i]").forEach((el) => (el.outerHTML = icon(el.dataset.i)));
let scenarios = [];
const levels = [],
  modes = ["fixed", "random", "dynamic"];
const title = (s) => s[0].toUpperCase() + s.slice(1);
const policyLabel = (name) => (name === "all" ? "Train All" : name === "Ensemble" ? "Ensemble · vote" : name);
const number = (n) => n.toLocaleString("en-US", { maximumFractionDigits: 2 });
function options(el, items, label = title, chosen = el.value) {
  el.replaceChildren(...items.map((v) => new Option(label(v), v)));
  if (items.includes(chosen)) el.value = chosen;
}
function metric(label, value, symbol, color) {
  return `<div class="metric"><span>${icon(symbol, color)}${label}</span><b>${value}</b></div>`;
}
function badge(id, text, kind = "") {
  $(id).className = "badge " + kind;
  $(id).textContent = text;
}

let statusData,
  mission,
  online = false,
  running = false,
  busy = false,
  syncing = false;
let speed = 1,
  timer,
  page,
  changing = false;
const training = () => ["running", "cancelling"].includes(statusData?.job.status);
function error(message = "") {
  $("#error").textContent = message;
  $("#error").hidden = !message;
}
async function api(route, payload) {
  let response;
  try {
    response = await fetch(API_BASE + "/api/" + route, {
      method: payload ? "POST" : "GET",
      cache: "no-store",
      headers: payload ? { "Content-Type": "application/json" } : {},
      body: JSON.stringify(payload),
      signal: AbortSignal.timeout(route === "comparison" ? 120000 : 20000),
    });
  } catch (e) {
    online = false;
    pause();
    throw Error("Backend unavailable. Retrying the connection…");
  }
  const result = await response.json();
  if (result.error === "no_active_mission" && !payload) return {};
  if (!response.ok) throw Error(result.message || "Request failed");
  return result;
}
async function attempt(task) {
  error();
  try {
    await task();
  } catch (e) {
    error(e.message);
  }
}
function navigate() {
  page = ["training", "analytics"].includes(location.hash.slice(1)) ? location.hash.slice(1) : "simulation";
  if (page !== "simulation") {
    pause();
    $("#arena").classList.remove("big");
  }
  $$("main section").forEach((s) => (s.hidden = s.id !== page));
  $$("nav a").forEach((a) => a.classList.toggle("active", a.hash === "#" + page));
  if (page === "simulation" && mission) { drawGrid(mission); updateScene(mission); }
  if (statusData) attempt(sync);
}
window.onhashchange = navigate;
$$(".close").forEach((el) => (el.onclick = () => el.closest("dialog").close()));
function levelLabel(name) {
  const spec = scenarios.find((s) => s.name === name);
  return spec ? name + " (" + spec.dimensions.join(" x ") + ")" : name;
}
options($("#map"), modes);
for (const rate of [0.5, 1, 2, 4]) {
  const button = document.createElement("button");
  button.textContent = rate + "×";
  button.setAttribute("aria-pressed", rate === 1);
  button.onclick = () => {
    speed = rate;
    $$("#speed button").forEach((b) => b.setAttribute("aria-pressed", b === button));
  };
  $("#speed").append(button);
}
function controls() {
  $("#connection").textContent = online ? "System online" : "Disconnected";
  $("#connection").className = online ? "online" : "warn";
  const blocked = !online || changing || training();
  for (const el of $$(".controls select")) el.disabled = blocked || running || busy || !el.options.length;
  $("#reset").disabled = blocked || busy;
  const ready = mission?.algorithm && mission.model_id === statusData?.model_id;
  $("#run").disabled = !running && (blocked || busy || !ready || mission.done);
  $("#run").innerHTML =
    icon(running ? "pause" : "play") +
    (running ? "Pause" : mission?.steps && !mission.done ? "Resume" : "Start mission");
  const state = !mission
    ? "Standby"
    : mission.done
      ? mission.outcome
      : running
        ? "Running"
        : mission.steps
          ? "Paused"
          : "Ready";
  badge("#state", state, ["Ready", "Running", "Full success"].includes(state) ? "good" : "warn");
  const notice = training()
    ? "Training in progress. Simulation paused."
    : !ready
      ? "Train or load a model to start."
      : mission.done
        ? "Reset to start a new mission."
        : "";
  $("#notice").hidden = !notice;
  $("#notice").textContent = notice;
  if (statusData) reportControls();
  else $$("#settings button,#evaluation button,#load").forEach((b) => (b.disabled = true));
}
function log(message) {
  const entry = document.createElement("div"),
    time = document.createElement("time");
  time.textContent = new Date().toTimeString().slice(0, 8);
  entry.append(time, message);
  $("#log").prepend(entry);
  if ($("#log").childElementCount > 60) $("#log").lastChild.remove();
}
function display(m, action) {
  const previous = mission;
  mission = m;
  if (!action) {
    $("#log").replaceChildren();
    log(m.difficulty + " · " + title(m.map_type) + " map");
    if (m.algorithm) log(policyLabel(m.algorithm) + " loaded");
    log(m.steps ? "Restored mission" : m.last_event);
  } else {
    if (m.change_count > previous.change_count) log("Map changed · step " + m.steps);
    const robot = m.robots?.findIndex((r, i) => r.path.length > previous.robots[i].path.length) ?? 0;
    log(
      "R" +
        (robot + 1) +
        " · " +
        (m.last_event === title(action.toLowerCase()) ? m.last_event : action + " · " + m.last_event),
    );
  }
  $("#size").textContent = m.dimensions.join(" × ");
  $("#metrics").innerHTML = [
    metric("Total reward", number(m.total_reward), "star", "amber"),
    metric("Steps", m.steps + " <em>/ " + m.step_limit + "</em>", "steps", "blue"),
    metric("Energy used", number(m.energy_used), "energy", "purple"),
    metric("Hazard visits", m.hazards_encountered, "hazard", "orange"),
    metric("Rescued", m.rescued_count + " <em>/ " + m.victims.length + "</em>", "check", "mint"),
    metric("Remaining", m.remaining_victims, "person", "blue"),
  ].join("");
  $("#victims").innerHTML = m.victims.map((v) =>
    `<div><b>V${v.id} &middot; ${v.severity}</b> &middot; ${v.status}<br>
     <meter aria-label="Victim ${v.id} health" min="0" max="100" value="${v.health}"></meter>
     ${number(v.health)}% &middot; ${v.remaining_time} ticks left</div>`
  ).join("");
  const bots = m.robots || [{ energy_used: m.energy_used, decisions: m.steps, reward: m.total_reward }];
  $("#fleet").innerHTML = bots
    .map(
      (r, i) =>
        `<div class="robot">${icon("bot", i ? "purple" : "blue")}<div><b>Robot R${i + 1}</b><span class="sub">${r.path ? r.path.length - 1 : r.decisions} steps · ${number(r.energy_used)} energy${r.rescues == null ? "" : " | " + r.rescues + " rescued | " + r.collisions + " collisions"}</span></div><code>${number(r.reward)} pts</code></div>`,
    )
    .join("");
  $("#key").innerHTML = [
    ["bot", "blue", "Robot"],
    ["wall", "#94a4bb", "Wall"],
    ["hazard", "amber", "Hazard"],
    ["person", "mint", "Victim"],
    ["check", "mint", "Rescued"],
  ]
    .map(([i, c, l]) => "<span>" + icon(i, c) + l + "</span>")
    .join("");
  if (m.map_type === "dynamic") $("#key").innerHTML += '<span class="warn">Dashed · moving</span>';
  const config = statusData.config;
  $("#model").innerHTML =
    (config
      ? `<b>${policyLabel(m.algorithm)} · ${number(config.episodes)} episodes</b><code>#${m.model_id}</code>`
      : "<b>No trained model</b>") +
    `<p>${m.adaptation?.events.length || 0} adaptation events · ${m.adaptation?.updates || 0} updates</p><a href="#training">Manage models ${icon("arrow")}</a>`;
  drawGrid(m);
  updateScene(m);
  controls();
}
function pause() {
  if (running) log("Mission paused");
  running = false;
  clearTimeout(timer);
  controls();
}
async function resetMission() {
  if (busy || training() || !online) throw Error("Mission unavailable");
  pause();
  busy = true;
  controls();
  try {
    const result = await api("mission/reset", {
      online: ({online: true, fixed: false})[$("#deploymentMode").value],
      scenario: $("#level").value,
      map_type: $("#map").value,
      algorithm: $("#policy").value,
      model_id: statusData.model_id,
    });
    display(result.mission);
  } catch (e) {
    mission = null;
    throw e;
  } finally {
    busy = false;
    controls();
  }
}
async function tick() {
  if (!running) return;
  busy = true;
  try {
    const result = await api("mission/agent-step", {
      algorithm: mission.algorithm,
      model_id: mission.model_id,
      steps: mission.steps,
    });
    if (result.mission.done) running = false;
    display(result.mission, result.action);
  } catch (e) {
    pause();
    error(e.message);
  } finally {
    busy = false;
    controls();
  }
  if (running) timer = setTimeout(tick, 460 / speed);
}
function start() {
  if (running) return;
  if ($("#run").disabled || page !== "simulation")
    throw Error("Start unavailable. Check the model and mission state.");
  running = true;
  controls();
  log(mission.steps ? "Mission resumed" : "Mission started");
  void tick();
}
$("#run").onclick = () => attempt(running ? pause : start);
$("#reset").onclick = () => attempt(resetMission);
$$(".controls select").forEach((el) => (el.onchange = () => attempt(resetMission)));
$("#expand").onclick = () => $("#arena").classList.toggle("big");
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") $("#arena").classList.remove("big");
});
new ResizeObserver(() => {
  if (mission) { drawGrid(mission); resizeScene(); }
}).observe($("#field"));

async function sync() {
  if (syncing || changing) return;
  syncing = true;
  try {
    const data = await api("training");
    const reconnect = !online || data.instance_id !== statusData?.instance_id;
    if (reconnect) {
      scenarios = (await api("scenarios")).scenarios;
      levels.splice(0, levels.length, ...scenarios.map((s) => s.name));
      options($("#level"), levels, levelLabel, $("#level").value || "Hard");
      options($("#difficulty"), levels, levelLabel);
      options($('[name="difficulty"]'), levels, levelLabel);
      error();
    }
    online = true;
    const changed = data.model_id !== statusData?.model_id;
    const finished = training() && !["running", "cancelling"].includes(data.job.status);
    if ((changed && busy) || changing) return;
    statusData = data;
    if (training() || changed || reconnect) pause();
    if (changed || reconnect || finished) await updateLibrary();
    if ((changed || reconnect || !mission) && !busy) {
      const saved = (await api("mission")).mission;
      const restore =
        saved &&
        (saved.model_id ?? null) === data.model_id &&
        (!saved.algorithm || data.available.includes(saved.algorithm));
      options($("#policy"), data.available, policyLabel, restore ? saved.algorithm : data.agent.algorithm);
      $("#policy").setAttribute("aria-description", data.model_id || "No model loaded");
      if (restore) {
        $("#level").value = saved.difficulty;
        $("#map").value = saved.map_type;
        if (saved.algorithm) $("#deploymentMode").value = saved.online ? "online" : "fixed";
        display(saved);
      } else if (!training()) await resetMission();
    }
    if (page !== "simulation") await updateReports();
    if (data.job.status === "failed") error(data.job.error);
  } finally {
    syncing = false;
    controls();
  }
}
window.addEventListener("DOMContentLoaded", () => {
  navigate();
  controls();
  const poll = async () => {
    try {
      await sync();
    } catch (e) {
      error(e.message);
    }
    setTimeout(poll, training() ? 600 : 2500);
  };
  void poll();
});
