const learners = ["Q-Learning", "SARSA", "Expected SARSA"];
const palette = {
  "Q-Learning": colors.blue,
  SARSA: colors.mint,
  "Expected SARSA": colors.purple,
  Ensemble: colors.orange,
};
const fields = [
  ["algorithm", "Algorithm", ["all", "Responders", ...learners, "Hierarchical", "Cooperative", "Transfer Q", "Route Q"]],
  ["difficulty_mode", "Difficulty mode", ["balanced", "fixed", "adaptive"]],
  ["difficulty", "Difficulty / starting level", levels],
  ["map_type", "Map type", [...modes, "mixed"]],
  ["episodes", "Episodes", 4000, 1, 20000, 1],
  ["seed", "Random seed", 11, 0, 4294967295, 1],
  ["alpha", "Learning rate", 0.25],
  ["gamma", "Discount factor", 0.96],
  ["epsilon", "Initial epsilon", 1],
  ["decay", "Epsilon decay", 0.999],
  ["minimum", "Minimum epsilon", 0.05],
];
for (const [name, label, value, min = 0, max = 1, step = "any"] of fields) {
  const row = document.createElement("label");
  row.textContent = label;
  const el = document.createElement(Array.isArray(value) ? "select" : "input");
  if (Array.isArray(value))
    options(el, value, (v) =>
      name === "algorithm" ? policyLabel(v) : v === "all" ? "All · balanced" : title(v),
    );
  else Object.assign(el, { type: "number", min, max, step, defaultValue: value, required: true });
  el.name = name;
  row.append(el);
  $(".fields").append(row);
}

options($("#mode"), modes);
let evaluating = false,
  historyId,
  historyRows = [],
  comparisons = [],
  archive = [];
function reportControls() {
  const blocked = training() || changing || !online || evaluating || busy;
  $$(
    "#settings input,#settings select,#settings [type=reset],#train,#saved,#evaluation input,#evaluation select",
  ).forEach((el) => (el.disabled = blocked));
  $('[name="difficulty"]').disabled = blocked || $('[name="difficulty_mode"]').value === "balanced";
  $("#train").hidden = training();
  $("#cancel").hidden = !training();
  $("#cancel").disabled = changing || !online || statusData.job.status !== "running";
  $("#load").disabled = blocked || !$("#saved").value;
  $("#evaluate").disabled = blocked || !statusData.model_id;
  $("#csv").disabled = $("#json").disabled = evaluating || !comparisons.length;
  $("#evaluate").innerHTML = evaluating ? "Evaluating…" : icon("play") + "Run evaluation";
  const state = statusData.job.status;
  badge(
    "#job",
    state === "idle" && statusData.model_id ? "Loaded" : title(state),
    ["running", "completed"].includes(state) ? "good" : "",
  );
}
async function change(task) {
  if (changing) return;
  changing = true;
  pause();
  controls();
  try {
    while (syncing) await wait(20);
    await task();
  } finally {
    changing = false;
    await sync();
  }
}
$('[name="difficulty_mode"]').onchange = () => { if (statusData) reportControls(); };
$("#settings").addEventListener("reset", () => queueMicrotask(() => { if (statusData) reportControls(); }));
$("#settings").onsubmit = (e) => {
  e.preventDefault();
  const config = Object.fromEntries(new FormData(e.target));
  if (config.difficulty_mode === "balanced") config.difficulty = "all";
  for (const [name, , value] of fields) if (typeof value === "number") config[name] = Number(config[name]);
  if (!config.alpha || !config.decay) return error("Learning rate and epsilon decay must be positive.");
  if (config.minimum > config.epsilon) return error("Minimum epsilon exceeds initial epsilon.");
  attempt(() =>
    change(async () => {
      const result = await api("agent/train", config);
      statusData.job = result.job;
    }),
  );
};
$("#cancel").onclick = () => attempt(() => change(() => api("training/cancel", { id: statusData.job.id })));
$("#load").onclick = () => attempt(() => change(() => api("models/load", { id: $("#saved").value })));
async function updateLibrary() {
  const { models } = await api("models");
  options($("#saved"), models, (id) => "#" + id, statusData.model_id);
  const active = statusData.config;
  const summary = active
    ? `${policyLabel(active.algorithm)} · #${statusData.model_id} · ${active.difficulty === "all" ? "Balanced" : title(active.difficulty_mode) + " " + active.difficulty} · ${title(active.map_type)}`
    : "No saved model. Train a policy first.";
  $("#loaded").textContent = summary;
  $("#evalSource").textContent = summary;
  comparisons = [];
  renderResults();
}
const measures = {
  rolling_reward: "Average reward",
  rolling_success: "Success rate",
  average_steps: "Average steps",
  energy_used: "Energy used",
  epsilon: "Exploration rate",
  hazards_encountered: "Hazard visits",
  seconds: "Training time (s)",
};
const percent = (n) => number(n * 100) + "%";
const seconds = (n) => number(n) + " s";
const formats = { rolling_success: percent, epsilon: percent, seconds };
for (const panel of [$("#learning"), $("#curves")]) {
  panel.innerHTML = `<h2>${icon("pulse")}Learning curves<select aria-label="Curve metric"></select></h2><div class="pad"><div class="curveFilter"><span></span><select aria-label="Curve difficulty"></select></div><div class="plot"></div><div class="legend"></div><p style="margin-top:12px">Reward, success and steps use the last 100 episodes at each difficulty. Other curves show recorded episode values.</p></div>`;
  options(panel.querySelector("select"), Object.keys(measures), (key) => measures[key]);
  panel.querySelectorAll("select").forEach((el) => (el.onchange = () => plot(panel)));
  new ResizeObserver(() => plot(panel)).observe(panel);
}
function grouped(data = historyRows) {
  const groups = new Map();
  for (const row of data) {
    if (!groups.has(row.algorithm)) groups.set(row.algorithm, []);
    groups.get(row.algorithm).push(row);
  }
  return groups;
}
function plot(panel) {
  if (!panel.clientWidth) return;
  const area = panel.querySelector(".plot"),
    legend = panel.querySelector(".legend");
  legend.replaceChildren();
  panel.querySelector(".curveFilter").hidden = !historyRows.length;
  if (!historyRows.length) {
    area.textContent = "No episodes recorded yet.";
    return;
  }
  const key = panel.querySelector("select").value;
  const filter = panel.querySelector(".curveFilter select");
  const available = new Set(historyRows.map((r) => r.difficulty));
  const difficulties = levels.filter((v) => available.has(v));
  if (filter.length !== difficulties.length || !available.has(filter.value)) options(filter, difficulties);
  const filtered = historyRows.filter((r) => r.difficulty === filter.value);
  panel.querySelector(".curveFilter span").textContent = measures[key] + " by " + filter.value + " episode";
  const series = grouped(filtered);
  const width = area.clientWidth,
    height = width < 500 ? 190 : 225;
  const end = Math.max(...[...series.values()].map((rows) => rows.length));
  let low = 0,
    high = 0;
  for (const row of filtered) {
    low = Math.min(low, row[key]);
    high = Math.max(high, row[key]);
  }
  if (["rolling_success", "epsilon"].includes(key)) high = 1;
  if (high === low) high = low + 1;
  const range = high - low;
  const x = (n) => 54 + ((width - 81) * (n - 1)) / Math.max(1, end - 1);
  const y = (n) => 10 + ((height - 42) * (high - n)) / range;
  let svg = `<svg class="chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="${measures[key]} by episode" font-size="11" fill="#96a6ba">`;
  for (let i = 0; i <= 4; i++) {
    const n = high - (i * range) / 4;
    const value = ["rolling_success", "epsilon"].includes(key) ? percent(n) : number(+n.toFixed(2));
    svg += `<text x="44" y="${y(n) + 4}" text-anchor="end">${value}</text><path stroke="#2a3441" d="M54 ${y(n)}H${width - 27}"/>`;
  }
  const ticks = Math.min(width < 500 ? 3 : 6, end - 1);
  for (let i = 0; i <= ticks; i++) {
    const n = 1 + Math.round((i * (end - 1)) / (ticks || 1));
    svg += `<text x="${x(n)}" y="${height - 8}" text-anchor="middle">${number(n)}</text>`;
  }
  for (const [name, rows] of series) {
    const color = palette[name] || colors.orange;
    const stride = Math.ceil(rows.length / width);
    const points = [];
    rows.forEach((r, i) => {
      if (i % stride === 0 || i === rows.length - 1)
        points.push(x(i + 1).toFixed(1) + "," + y(r[key]).toFixed(1));
    });
    svg += `<polyline points="${points.join(" ")}" stroke="${color}" stroke-width="1.8" fill="none"/><circle cx="${x(rows.length)}" cy="${y(rows.at(-1)[key])}" r="3" fill="${color}"/>`;
    legend.innerHTML += `<span><i class="dot" style="color:${color}"></i>${name}</span>`;
  }
  area.innerHTML = svg + "</svg>";
}
async function updateReports() {
  const job = statusData.job;
  const live = training();
  const id = live ? job.id : statusData.model_id;
  const config = live ? job.config : statusData.config;
  if (historyId !== id) {
    historyId = id;
    historyRows = [];
  }
  const total = config ? config.episodes * (config.algorithm === "all" ? 3 : config.algorithm === "Responders" ? 2 : 1) : 0;
  if (id && historyRows.length < total) {
    const data = await api("training/metrics?compact=1&offset=" + historyRows.length);
    if (data.model_id !== id) return;
    historyRows = historyRows.concat(data.history);
  }
  if (job.status === "failed") error(job.error);
  const row = historyRows.at(-1);
  $("#source").textContent = id ? "#" + id : "No run";
  $("#progress").textContent = config
    ? `${policyLabel(config.algorithm)} · ${number(historyRows.length)} / ${number(total)} episodes · ${percent(historyRows.length / total)}`
    : "Start training or load a saved model.";
  if (live && job.current) {
    const current = job.current;
    $("#progress").textContent += " | " + current.algorithm + " episode " + current.episode +
      " | " + current.difficulty + " (" + current.dimensions.join(" x ") + ")";
  }
  $("progress").value = historyRows.length / (total || 1);
  $("#readings").replaceChildren();
  $("#transitions").replaceChildren();
  if (row) {
    const duration = [...grouped().values()].reduce((s, rows) => s + rows.at(-1).seconds, 0);
    $("#readings").innerHTML =
      Object.entries(measures)
        .map(([key, label], i) =>
          metric(
            key === "seconds" ? "Total duration" : label,
            (formats[key] || number)(key === "seconds" ? duration : row[key]),
            ["star", "check", "steps", "energy", "pulse", "hazard", "clock"][i],
            ["amber", "mint", "blue", "purple", "blue", "orange", "mint"][i],
          ),
        )
        .join("") + metric("Completed episode", levelLabel(row.difficulty), "bars", "orange");
    const transitions = historyRows
      .filter((r) => r.transition)
      .map(
        (r) => r.algorithm + " " + r.episode + " · " + r.transition.previous + " → " + r.transition.following,
      );
    $("#transitions").textContent =
      "Latest episode · " +
      row.algorithm +
      " · " +
      (config.difficulty === "all"
        ? "Balanced schedule"
        : config.difficulty_mode === "fixed" ? "Fixed difficulty"
        : transitions.reverse().join(" / ") || "No difficulty transitions yet");
  }
  plot($("#learning"));
  plot($("#curves"));
}
function table(rows, columns) {
  return (
    '<div class="scroll"><table><thead><tr>' +
    columns.map(([label]) => "<th>" + label + "</th>").join("") +
    "</tr></thead><tbody>" +
    rows
      .map(
        (row) =>
          "<tr>" +
          columns
            .map(
              ([, key, format]) =>
                "<td>" +
                (row[key] == null || row[key] === "" ? "—" : format ? format(Number(row[key])) : row[key]) +
                "</td>",
            )
            .join("") +
          "</tr>",
      )
      .join("") +
    "</tbody></table></div>"
  );
}
const stats = [
  ["Success", "success_rate", percent],
  ["Avg reward", "average_reward", number],
  ["Avg steps", "average_steps", number],
  ["Energy", "average_energy_used", number],
  ["Hazards", "average_hazards", number],
];
function renderResults() {
  $("#csv").disabled = $("#json").disabled = !comparisons.length;
  $("#results").textContent = comparisons.length ? "" : "Run an evaluation to compare the loaded policies.";
  const key = (r) => [r.group, r.scenario, r.map_type].join("-");
  for (const group of new Set(comparisons.map(key))) {
    const rows = comparisons.filter((r) => key(r) === group);
    const first = rows[0];
    $("#results").innerHTML +=
      `<b>${first.group} maps · ${first.scenario} · ${title(first.map_type)} · ${first.episodes} episodes per policy</b>` +
      rows
        .map(
          (r) =>
            `<div class="bar"><span>${r.algorithm} ${r.evaluation}</span><div><i style="width:${percent(r.success_rate)};background:${palette[r.algorithm] || colors.orange}"></i></div><b>${percent(r.success_rate)}</b></div>`,
        )
        .join("") +
      table(rows, [["Policy", "algorithm"], ["Mode", "evaluation"], ["Epsilon", "epsilon"], ...stats, ["Partial", "partial_rate", percent],
        ["Failure", "failure_rate", percent], ["Victims rescued", "victim_rescue_rate", percent],
        ...["Stable", "Serious", "Critical"].map(s => [s, s.toLowerCase() + "_rescue_rate", percent]),
        ["Avg rescue tick", "average_rescue_time", number], ["Avg expired", "average_expired", number],
        ["Updates/episode", "updates_per_episode", number], ["Change events", "events"],
        ["Recovered", "recovered"], ["Ticks to next rescue", "recovery_steps", number],
        ["Training time", "training_seconds", seconds]]);
  }
  if (comparisons.length)
    $("#results").innerHTML +=
      "<p>Bars show success rate. Held-out layouts exclude training maps. Ensemble time sums its three learners.</p>";
}
$("#evaluation").onsubmit = (e) => {
  e.preventDefault();
  attempt(async () => {
    evaluating = true;
    controls();
    const model_id = statusData.model_id;
    try {
      const { rows } = await api("comparison", {
        model_id, mode: $("#evalMode").value,
        scenario: $("#difficulty").value,
        map_type: $("#mode").value,
        episodes: Number($("#budget").value),
      });
      if (model_id !== statusData.model_id) throw Error("Loaded model changed. Run again.");
      if (!rows.length) throw Error("No evaluation results returned");
      const curve = $("#curves .curveFilter select");
      if ([...curve.options].some((o) => o.value === rows[0].scenario)) {
        curve.value = rows[0].scenario;
        plot($("#curves"));
      }
      comparisons = [
        ...rows,
        ...comparisons.filter((r) => r.map_type !== rows[0].map_type || r.scenario !== rows[0].scenario),
      ];
      renderResults();
    } finally {
      evaluating = false;
      controls();
    }
  });
};
function download(type) {
  if (!comparisons.length) return;
  const keys = Object.keys(comparisons[0]);
  const data =
    type === "json"
      ? JSON.stringify(comparisons, null, 2)
      : [
          keys.join(","),
          ...comparisons.map((r) => keys.map((k) => JSON.stringify(r[k] ?? "")).join(",")),
        ].join("\r\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(
    new Blob([data], { type: type === "json" ? "application/json" : "text/csv" }),
  );
  link.download = "rescue-" + comparisons[0].model_id + "." + type;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 3000);
}
for (const type of ["csv", "json"]) $("#" + type).onclick = () => download(type);
function showStudy() {
  const rows = archive.filter(
    (r) => r.mode === $("#studyMode").value && r.difficulty === $("#studyLevel").value,
  );
  $("#studyData").innerHTML = table(rows, [
    ["Arm", "arm"],
    ["Episodes", "episodes"],
    ...stats,
    ["Recovered", "recovered"],
    ["Recovery steps", "recovery_steps", number],
  ]);
}
$("#studies").onclick = () =>
  attempt(async () => {
    archive = (await api("studies")).rows;
    options($("#studyMode"), ["intervention", ...modes]);
    options($("#studyLevel"), levels);
    showStudy();
    $("#archive").showModal();
  });
$("#studyMode").onchange = $("#studyLevel").onchange = showStudy;
