"use strict";
const byId = id => document.getElementById(id);
const {summary: study, traces, cards} = JSON.parse(byId("record").textContent);
const query = new URLSearchParams(location.search);
let zh = query.get("lang") === "zh";
let index = Math.max(0, study.pairs.findIndex(p => p.case === query.get("case")));
let alternative = query.get("k") === "25" ? "25" : "5";
let t = 0;
const choose = (en, cn) => zh ? cn : en;
const local = x => Array.isArray(x) ? choose(...x) : x;
const current = () => study.pairs[index];
const pair = () => ["10", alternative].map(k => current().conditions[k]);
const comparison = () => current().vs_10[alternative];
const limit = () => Math.max(...pair().map(m => m.steps));
const colors = ["#006857", "#4754ae"];
const translatedTasks = {
  libero_spatial: "拿起位于盘子和小烤碗之间的黑碗，放在盘子上。",
  libero_object: "拿起字母汤罐头，放进篮子。",
  libero_goal: "打开柜子中间的抽屉。",
  libero_10: "把字母汤罐头和番茄酱都放进篮子。"
};
function node(tag, text, cls) {
  const e = document.createElement(tag);
  if (text !== undefined) e.textContent = text;
  if (cls) e.className = cls;
  return e;
}
function legend(i, text) {
  const l = node("strong", undefined, i ? "b" : "a");
  l.append(node("span", undefined, "stroke"), document.createTextNode(text));
  return l;
}
function table(target, columns, rows) {
  const head = node("thead"), body = node("tbody"), tr = node("tr");
  for (const name of columns) tr.append(node("th", local(name)));
  head.append(tr);
  for (const values of rows) {
    const row = node("tr");
    for (const item of values) row.append(node("td", local(item)));
    body.append(row);
  }
  target.replaceChildren(head, body);
}
function setup() {
  document.documentElement.lang = zh ? "zh-CN" : "en";
  byId("lang").textContent = choose("简体中文", "English");
  document.querySelectorAll("[data-t]").forEach(e => { e.textContent = local(e.dataset.t.split("|")); });
  for (const [id, text] of Object.entries({
    prev: ["Previous tick", "上一步"], next: ["Next tick", "下一步"],
    tick: ["Simulation tick", "仿真步"], aPlot: ["Sent commands", "发送的命令"],
    pPlot: ["Measured position", "实测位置"]
  })) byId(id).setAttribute("aria-label", local(text));
  byId("intro").textContent = choose(
    "The same model proposes 50 actions each time. Compare executing 5, 10 or 25 of them before using a fresh observation.",
    "同一个模型每次生成 50 个动作。分别执行前 5、10 或 25 步，再根据新观测重新规划。");
  byId("case").replaceChildren(...study.pairs.map((p, i) => {
    const suite = p.suite.replace("libero_", "");
    return new Option(suite[0].toUpperCase() + suite.slice(1) + choose(" · start ", " · 初态 ") + p.reset, i);
  }));
  byId("tables").replaceChildren(...cards.map(c => {
    const box = node("article"), scroll = node("div", undefined, "scroll"), tab = node("table");
    table(tab, c.columns, c.rows);
    scroll.append(tab);
    box.append(node("h3", local(c.title)), node("p", local(c.note)), scroll, node("p", local(c.caption)));
    return box;
  }));
  byId("matrix").replaceChildren(...study.tasks.map(task => {
    const group = node("div");
    const suite = task.suite.replace("libero_", "");
    group.append(node("strong", suite[0].toUpperCase() + suite.slice(1)));
    study.pairs.forEach((p, i) => {
      if (p.suite !== task.suite) return;
      const button = node("button"), outcomes = node("b");
      button.dataset.index = i;
      button.append(node("span", choose("Start ", "初态 ") + p.reset), outcomes);
      for (const k of ["5", "10", "25"]) {
        const m = p.conditions[k];
        if (k !== "5") outcomes.append(document.createTextNode(" / "));
        outcomes.append(node(m.ok ? "span" : "em", m.ok ? m.steps : "—"));
      }
      button.onclick = () => {
        index = i;
        const split = splitOptions().find(x => x.index === i);
        if (split) alternative = split.alt;
        selectCase();
        byId("case").focus({preventScroll:true});
        byId("choose").scrollIntoView({block:"start"});
      };
      group.append(button);
    });
    return group;
  }));
  const m = study.manifest;
  byId("source").textContent = choose(
    "Recorded with LeRobot " + m.versions.lerobot + " on " + m.gpu.name + ". All plots show saved measurements. This page runs no inference or physics.",
    "由 LeRobot " + m.versions.lerobot + " 在 " + m.gpu.name + " 上记录。图中是已保存的测量值，页面不会启动推理或物理仿真。");
  byId("checks").textContent = choose(
    "Paired starts and command queues passed the trace audit. Camera pixels are represented by hashes in the run files.",
    "配对初态和命令队列已通过轨迹审计。原始记录以哈希值标识相机像素。");
  byId("provenance").textContent = JSON.stringify({
    manifest: m, protocol: study.protocol, upstream: study.upstream, episodes_sha256: study.episodes_sha256,
    repeat: study.repeat, changed_runner_files: study.changed_runner_files,
    changed_dependencies: study.changed_dependencies, analysis_sha256: study.analysis_sha256
  }, null, 2);
}
function splitOptions() {
  return study.pairs.flatMap((p, i) => ["5", "25"].filter(k => p.conditions[k].ok !== p.conditions["10"].ok)
    .map(k => ({index:i, alt:k})));
}
function selectCase(at) {
  byId("case").value = index;
  const differences = splitOptions();
  byId("split").disabled = !differences.length;
  if (!differences.length) byId("split").textContent = choose("No split outcomes", "无胜负差异");
  document.querySelectorAll("#matrix button").forEach(b => {
    b.setAttribute("aria-current", Number(b.dataset.index) === index);
  });
  for (const k of ["5", "25"]) byId("k" + k).setAttribute("aria-pressed", k === alternative);
  const group = current(), task = study.tasks.find(x => x.suite === group.suite);
  byId("task").textContent = choose(task.instruction, translatedTasks[group.suite]);
  byId("task").title = task.instruction;
  byId("budget").textContent = choose("Limit ", "上限 ") + task.horizon + choose(" steps", " 步") + " · 20 Hz";
  byId("sides").replaceChildren(...pair().map((m, i) => {
    const side = node("div", undefined, "row");
    side.append(legend(i, "k = " + m.stride),
                node("span", m.ok ? choose("Success", "成功") : choose("Timeout", "超时"),
                     m.ok ? "outcome" : "outcome fail"),
                node("small", m.steps + choose(" steps · ", " 步 · ") + m.calls + choose(" inferences", " 次推理")));
    return side;
  }));
  const cmp = comparison();
  byId("first").disabled = cmp.first_different_tick === null;
  byId("explain").textContent = choose(
    "Both runs share the first " + cmp.common_prefix + " commands and match the sampling noise at " +
    cmp.shared_draws + " common inference ticks. A command at tick t precedes the position at t + 1.",
    "前 " + cmp.common_prefix + " 条命令一致，双方在 " + cmp.shared_draws +
    " 个共同推理时刻使用相同采样噪声。第 t 步发出命令，随后观察第 t + 1 步位置。");
  if (cmp.first_position_difference != null) {
    byId("explain").textContent += choose(
      " Positions first differ at t = " + cmp.first_position_difference + ".",
      "末端位置首次出现差异的时刻为 t = " + cmp.first_position_difference + "。");
  }
  byId("tick").max = limit();
  seek(at ?? cmp.first_different_tick ?? 0);
}
function seek(value) {
  t = Math.max(0, Math.min(limit(), Math.round(value)));
  byId("tick").value = t;
  byId("prev").disabled = t === 0;
  byId("next").disabled = t === limit();
  byId("time").textContent = "t " + t + " / " + limit() + " · " + (t / 20).toFixed(2) + " s";
  const command = byId("command").selectedIndex, position = byId("position").selectedIndex;
  const labels = [...byId("command").options].map(o => o.textContent);
  const values = [];
  byId("details").replaceChildren(...pair().map((m, i) => {
    const trace = traces[m.id], box = node("div"), x = trace.command[t], p = trace.position[t];
    const source = t >= m.steps ? (t === m.steps ? choose("Terminal frame", "终帧") : choose("Ended", "已结束"))
                   : (trace.inferred.includes(t) ? choose("Inference", "新推理") : choose("Queue", "队列"));
    const ms = x ? " · " + trace.ms[t].toFixed(2) + " ms" : "";
    box.append(legend(i, "k = " + m.stride + " · " + source + ms));
    const sent = x ? labels[command] + " " + x[command].toFixed(5) : "—";
    const measured = p ? "XYZ"[position] + " " + p[position].toFixed(2) + " mm" : "—";
    const origin = x ? choose(" · Plan from t = ", " · 生成于 t = ") + trace.inferred.filter(v => v <= t).pop() : "";
    box.append(node("small", choose("Sent ", "发送 ") + sent + choose("  /  Measured ", "  /  实测 ") + measured + origin));
    values.push(["k = " + m.stride, ...(x ? x.map(v => v.toFixed(6)) : Array(7).fill("—"))]);
    return box;
  }));
  table(byId("values"), ["k", ...labels], values);
  for (const cell of byId("values").querySelectorAll("td")) {
    if (Math.abs(Number(cell.textContent)) > 1) cell.className = "excess";
  }
  const cmp = comparison();
  const gap = step => {
    const [one, two] = pair().map(m => traces[m.id].position[step]);
    if (!one || !two) return "—";
    return Math.hypot(...one.map((v, j) => v - two[j])).toFixed(3) + " mm";
  };
  const peak = node("button", choose("Peak at t = ", "最大间距 t = ") + cmp.max_position_gap_tick +
                    " · " + cmp.max_position_gap_mm.toFixed(2) + " mm");
  peak.onclick = () => seek(cmp.max_position_gap_tick);
  byId("gaps").replaceChildren(
    node("strong", choose("Tool separation", "末端间距")), node("span", "t  ·  " + gap(t)),
    node("span", "t + 1  ·  " + gap(t + 1)), peak);
  draw();
}
const margin = {left:52, right:14, top:16, bottom:26};
function draw() {
  if (!current()) return;
  for (const [id, field] of [["aPlot", "command"], ["pPlot", "position"]]) {
    const axis = byId(field).selectedIndex;
    const series = pair().map(m => traces[m.id][field].map(x => x[axis]));
    const canvas = byId(id), ctx = canvas.getContext("2d");
    const width = canvas.clientWidth, height = canvas.clientHeight;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    ctx.scale(dpr, dpr);
    const bottom = height - margin.bottom, right = width - margin.right;
    const lo = Math.min(...series.flat()), hi = Math.max(...series.flat());
    const radius = Math.max((hi - lo) * 0.08, 0.001);
    const y = v => bottom - (bottom - margin.top) * (v - lo + radius) / (hi - lo + 2 * radius);
    const x = step => margin.left + (right - margin.left) * step / limit();
    const line = (x1, y1, x2, y2, color) => {
      ctx.strokeStyle = color;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      ctx.lineTo(x2, y2);
      ctx.stroke();
    };
    ctx.font = "11px system-ui";
    ctx.fillStyle = "#52696c";
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    for (let j = 0; j <= 4; j++) {
      const value = lo - radius + (hi - lo + 2 * radius) * j / 4;
      line(margin.left, y(value), right, y(value), "#e1e9e6");
      ctx.fillText(value.toFixed(field === "command" ? 3 : 1), margin.left - 6, y(value));
    }
    ctx.textAlign = "center";
    for (let j = 0; j <= 4; j++) {
      const step = Math.round(limit() * j / 4);
      ctx.fillText(step, x(step), bottom + 15);
    }
    line(x(t), margin.top - 3, x(t), bottom, "#52696c");
    series.forEach((points, i) => {
      ctx.strokeStyle = colors[i];
      ctx.lineWidth = i ? 2.2 : 2;
      ctx.setLineDash(i ? [6, 4] : []);
      ctx.beginPath();
      points.forEach((v, step) => ctx.lineTo(x(step), y(v)));
      ctx.stroke();
      ctx.setLineDash([]);
      if (t < points.length) {
        ctx.beginPath();
        ctx.fillStyle = colors[i];
        ctx.arc(x(t), y(points[t]), i ? 3.2 : 5.3, 0, 2 * Math.PI);
        ctx.fill();
      }
    });
  }
}
byId("lang").onclick = () => { zh = !zh; setup(); selectCase(t); };
byId("case").onchange = e => { index = Number(e.target.value); selectCase(); };
for (const k of ["5", "25"]) byId("k" + k).onclick = () => { alternative = k; selectCase(); };
for (const el of ["position", "command"]) byId(el).onchange = () => seek(t);
byId("first").onclick = () => seek(comparison().first_different_tick);
byId("end").onclick = () => seek(limit());
byId("prev").onclick = () => seek(t - 1);
byId("next").onclick = () => seek(t + 1);
byId("tick").oninput = e => seek(Number(e.target.value));
byId("split").onclick = () => {
  const options = splitOptions(), n = options.findIndex(x => x.index === index && x.alt === alternative);
  const next = options[(n + 1) % options.length];
  index = next.index;
  alternative = next.alt;
  selectCase();
};
for (const id of ["pPlot", "aPlot"]) byId(id).onclick = e =>
  seek((e.offsetX - margin.left) * limit() / (e.target.clientWidth - margin.left - margin.right));
window.addEventListener("resize", draw);
setup();
selectCase(query.has("t") && Number.isFinite(+query.get("t")) ? +query.get("t") : undefined);
