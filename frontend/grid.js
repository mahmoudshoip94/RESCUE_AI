// All coordinates come from the engine. Draw in cell units for every maze size.
const colors = {
  blue: "#59bcff",
  purple: "#b096ff",
  mint: "#4edca7",
  amber: "#ffc05b",
  orange: "#ff833e",
  red: "#ff7178",
};
function drawGrid(m) {
  const canvas = document.querySelector("#grid2d");
  const field = canvas.parentElement;
  const n = m.dimensions[0];
  const side = Math.min(field.clientWidth, field.clientHeight);
  if (!side) return;
  const scale = window.devicePixelRatio || 1;
  canvas.width = canvas.height = Math.round(side * scale);
  canvas.style.width = canvas.style.height = side + "px";
  const c = canvas.getContext("2d");
  const unit = canvas.width / (n + 1.6);
  c.scale(unit, unit);
  c.translate(0.94, 0.94);
  c.lineJoin = c.lineCap = "round";

  function box(x, y, w, h, r, fill, stroke, width = 0.025) {
    c.beginPath();
    c.roundRect(x, y, w, h, r);
    if (fill) {
      c.fillStyle = fill;
      c.fill();
    }
    if (stroke) {
      c.strokeStyle = stroke;
      c.lineWidth = width;
      c.stroke();
    }
  }
  function dot(x, y, r, color) {
    c.fillStyle = color;
    c.beginPath();
    c.arc(x, y, r, 0, Math.PI * 2);
    c.fill();
  }
  function line(points, color, width = 0.04) {
    c.beginPath();
    for (const [x, y] of points) c.lineTo(x, y);
    c.lineWidth = width;
    c.strokeStyle = color;
    c.stroke();
  }
  function label(text, x, y, color, size) {
    c.font = "bold " + size * unit + "px monospace";
    c.save();
    c.scale(1 / unit, 1 / unit);
    c.fillStyle = color;
    c.textAlign = "center";
    c.textBaseline = "middle";
    c.fillText(text, x * unit, y * unit);
    c.restore();
  }
  function at([row, col], paint) {
    c.save();
    c.translate(col + 0.5, row + 0.5);
    paint();
    c.restore();
  }
  box(0, 0, n, n, 0.08, "#111923", "#465364");
  for (let i = 0; i < n; i++) {
    if (i) {
      line(
        [
          [0, i],
          [n, i],
        ],
        "#293342",
        0.022,
      );
      line(
        [
          [i, 0],
          [i, n],
        ],
        "#293342",
        0.022,
      );
    }
    const size = Math.max(0.23, (11 * scale) / unit);
    label(String.fromCharCode(65 + i), i + 0.5, -0.41, "#8292a8", size);
    label(i + 1, -0.47, i + 0.5, "#8292a8", size);
  }
  for (const x of [0, n])
    for (const y of [0, n]) {
      const a = x ? 1 : -1,
        b = y ? 1 : -1;
      line(
        [
          [x + 0.09 * a, y - 0.24 * b],
          [x + 0.09 * a, y + 0.09 * b],
          [x - 0.24 * a, y + 0.09 * b],
        ],
        "#8d9daf",
        0.044,
      );
    }
  for (const p of m.walls)
    at(p, () => {
      const fill = c.createLinearGradient(0, -0.45, 0, 0.45);
      fill.addColorStop(0, "#516076");
      fill.addColorStop(1, "#354153");
      box(-0.46, -0.44, 0.92, 0.94, 0.1, "#080e15");
      box(-0.45, -0.45, 0.9, 0.84, 0.09, fill, "#65748a");
      line(
        [
          [-0.32, -0.4],
          [0.32, -0.4],
        ],
        "#79879a",
        0.025,
      );
      for (let i = -1; i <= 1; i++)
        line(
          [
            [i * 0.15 - 0.065, 0.05],
            [i * 0.15 + 0.065, -0.1],
          ],
          "#293445",
          0.05,
        );
    });
  for (const p of m.hazards)
    at(p, () => {
      box(-0.45, -0.45, 0.9, 0.9, 0.1, "#39281d", "#9d5826");
      c.save();
      c.clip();
      for (let i = -1; i <= 1; i += 0.22)
        line(
          [
            [i - 0.5, 0.5],
            [i + 0.5, -0.5],
          ],
          "#57351e",
          0.085,
        );
      c.restore();
      line(
        [
          [-0.27, 0.2],
          [0, -0.27],
          [0.27, 0.2],
          [-0.27, 0.2],
        ],
        colors.amber,
        0.064,
      );
      c.fillStyle = "#39281d";
      c.fill();
      line(
        [
          [0, -0.09],
          [0, 0.02],
        ],
        colors.amber,
        0.055,
      );
      dot(0, 0.113, 0.03, colors.amber);
    });
  for (const p of Object.values(m.dynamic_entities))
    at(p, () => {
      c.setLineDash([0.12, 0.09]);
      box(-0.47, -0.47, 0.94, 0.94, 0.09, null, colors.red, 0.06);
    });
  for (const v of m.victims)
    at(v.position, () => {
      const color = v.status === "Expired" ? "#88909a" : colors.mint;
      c.shadowBlur = unit * 0.26;
      c.shadowColor = color + "88";
      dot(0, 0, 0.39, "#163d35");
      c.shadowBlur = 0;
      box(-0.38, -0.38, 0.76, 0.76, 0.38, null, color, 0.03);
      if (v.status === "Expired") label("X", 0, 0, color, 0.35);
      else if (v.rescued)
        line(
          [
            [-0.18, 0],
            [-0.04, 0.14],
            [0.2, -0.13],
          ],
          color,
          0.08,
        );
      else {
        dot(0, -0.115, 0.104, color);
        box(-0.19, 0.035, 0.38, 0.17, [0.13, 0.13, 0.04, 0.04], color);
      }
    });
  const robots = m.robots || [m];
  robots.forEach((bot, i) => {
    const color = i ? colors.purple : colors.blue;
    for (const p of bot.path.slice(-18, -1)) at(p, () => dot(0, 0, 0.074, color + "a0"));
    at(bot.position, () => {
      const shared = robots.length > 1 && String(robots[0].position) === String(robots[1].position);
      if (shared) {
        c.translate(i ? 0.24 : -0.24, 0);
        c.scale(0.56, 0.72);
      }
      c.shadowBlur = 0.3 * unit;
      c.shadowColor = color;
      box(-0.39, -0.32, 0.78, 0.58, 0.15, color);
      c.shadowBlur = 0;
      box(-0.31, -0.22, 0.62, 0.3, 0.1, "#0b1722");
      for (const x of [-1, 1]) {
        dot(0.15 * x, -0.07, 0.056, color);
        box(0.42 * x - 0.04, -0.14, 0.08, 0.25, 0.04, color);
      }
      line(
        [
          [0, -0.33],
          [0, -0.45],
        ],
        color,
        0.05,
      );
      dot(0, -0.45, 0.06, color);
      box(-0.29, 0.14, 0.58, 0.35, 0.07, "#0a1320", color);
      label("R" + (i + 1), 0, 0.33, color, 0.29);
      const victim = m.victims.find((v) => String(v.position) === String(bot.position));
      if (victim) {
        dot(0.32, -0.31, 0.19, colors.mint);
        if (victim.rescued)
          line(
            [
              [0.22, -0.31],
              [0.3, -0.24],
              [0.42, -0.39],
            ],
            "#102620",
            0.052,
          );
        else label(victim.status === "Expired" ? "X" : "!", 0.32, -0.31, "#102620", 0.26);
      }
    });
  });
}
