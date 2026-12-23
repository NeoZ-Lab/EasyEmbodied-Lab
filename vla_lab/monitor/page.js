"use strict";
const $ = id => document.getElementById(id);
const {traces, p90Limit} = JSON.parse($("records").textContent);
$("records").remove();
const params = new URLSearchParams(location.search);
const languageKey = "easyembodied.lang.v1";
let zh = false;
try { zh = localStorage.getItem(languageKey) === "zh"; } catch {}
if (["en", "zh"].includes(params.get("lang"))) zh = params.get("lang") === "zh";
const tr = (en, cn) => zh ? cn : en;
const put = (id, str) => $(id).textContent = str;
const attr = (id, str) => $(id).setAttribute("aria-label", str);
const tool = name => ({
  inspect: tr("Inspect","复查"), move: tr("Move","移动"), handback: tr("Hand back","交还"),
})[name];
const condition = code => ({
  shift: tr("Sideways shift", "横向偏移"), slip: tr("Forced opening", "强制张爪"),
  none: tr("No disturbance", "无扰动"),
})[code];
const shortcuts = [1, 4, 5, 7];
let current = 4, cursor = 0;
const focusIndex = i => i === 7 ? 7 : traces[i].checks.length - 1;
function choose(index) {
  current = index;
  cursor = focusIndex(index);
  renderCases();
  renderStep();
}
function step(index) {
  cursor = Math.max(0, Math.min(traces[current].checks.length - 1, index));
  renderStep();
}

function intro() {
  document.documentElement.lang = zh ? "zh-CN" : "en";
  put("author", tr("Author ZZH","作者ZZH"));
  put("lang", tr("中文","English"));
  put("context", tr("LIBERO Spatial   /   Task 05   /   Recorded runs", "LIBERO Spatial   /   任务 05   /   仿真实录"));
  put("title", tr("When should the robot ask for help?", "机器人什么时候该求助？"));
  document.title = $("title").textContent + " · EasyEmbodied Lab";
  put("lead", tr("Move a black bowl onto a plate. Drag the timeline to see why control changed hands.",
    "把黑碗从小烤碗上移到盘子里。拖动时间轴，追踪控制权如何交接。"));
  put("leftCount", tr("Continue VLA","继续执行 VLA"));
  put("rightCount", tr("With recovery","允许接管"));
  attr("cases", tr("Recorded comparisons", "配对实录"));
  attr("pair", tr("All nine pairs", "全部九组对照"));
  attr("prev", tr("Previous check","上一次检查"));
  attr("next", tr("Next check","下一次检查"));
  attr("cursor", tr("Decision step","决策步"));
  put("mapTitle", tr("Visual error","视觉误差"));
  put("units", tr("Distance","距离"));
  put("mapNote", tr("24 × 24 image patches. Amber marks larger prediction errors. This is not an attention map.",
    "画面分成 24 × 24 块。橙色表示预测误差较大，颜色不代表注意力。"));
  put("signalTitle", tr("JEPA threshold check","JEPA 阈值检查"));
  put("voteTitle", tr("Fast-RUA votes", "Fast-RUA 投票"));
  put("without", tr("VLA final result","VLA 最终结果"));
  put("with", tr("With recovery enabled","允许接管的最终结果"));
  put("explain", tr("How did the monitor decide? See all five signals", "监控器怎样决定？查看全部五个信号"));
  put("guide", tr("π₀.₅-JEPA predicts visual features 31 steps ahead. V-JEPA 2.1 encodes the observed target. Each cell shows the cosine distance between them. The chart divides the 90th percentile of those 576 distances by the calibrated limit of " + p90Limit.toFixed(4) + ". The gate uses full precision. The grid uses rounded values and caps the color at 0.5.",
    "π₀.₅-JEPA 预测 31 步之后的视觉特征。V-JEPA 2.1 编码实际看到的目标。每个格子表示两者的余弦距离。折线把 576 个距离的第 90 百分位除以校准阈值 " + p90Limit.toFixed(4) + "。决策使用完整精度，色块用取整后的数值，颜色在 0.5 封顶。"));
  put("details", tr("Each value is divided by its own limit. In these nine pairs, every request followed two consecutive p90 readings above 1. The full hybrid rule also checks unusually large errors and simultaneous alerts from different signal families. The timeline stops at the first request or the last available check.",
    "每个信号都除以自己的阈值。这里的接管请求都来自 p90 连续两次大于 1。完整的混合规则还会检查特别大的误差，以及不同类别同时越线的情况。时间轴止于首次请求或最后一次可用检查。"));
  put("limits", tr("What can these nine pairs tell us?", "这九组对照能说明什么？"));
  put("source", tr("Three starts × three conditions on one simulated task. These starts were excluded from fitting and calibration. Each recovery run has an uninterrupted control with the same history up to the decision. A vote score is a relative preference among menu choices, not the chance of success.",
    "同一个仿真任务，3 个初态分别跑 3 种条件。这些初态没有参与拟合和阈值校准。每个恢复回合都有一条继续执行的对照轨迹，已核对决策前的历史。投票分数表示候选项间的相对偏好，不能当作成功率。"));
  put("scope", tr("Three requests, six model calls, two inspections. Neither rescues nor lost successes occurred. Added cost was 13 control steps plus inference time. This small comparison cannot establish how recovery performs on a new task.",
    "3 次请求，6 次调用，2 次复查。没有救回或误伤，合计多走了 13 个控制步，另有推理时间。样本太少，无法推断在其他任务上是否有益。"));
  put("footer", tr("EasyEmbodied Lab · Author ZZH · Offline measurements, no live inference · Data in docs/libero-task5.csv",
    "EasyEmbodied Lab · 作者ZZH · 离线实录，无在线推理 · 明细见 docs/libero-task5.csv"));
}

function renderCases() {
  const labels = [tr("Votes agree","两票一致"), tr("Votes split","意见分歧"),
    tr("Both fail","两路失败"), tr("One spike","短暂越线")];
  $("shortcuts").replaceChildren(...shortcuts.map((n, i) => {
    const el = document.createElement("button");
    el.textContent = labels[i];
    el.setAttribute("aria-pressed", n === current);
    el.addEventListener("click", () => {choose(n); $("shortcuts").children[i].focus({preventScroll:true});});
    return el;
  }));
  $("pair").replaceChildren(...traces.map((item, i) => new Option(
    tr("Start ","初态 ") + item.seed + " · " + condition(item.condition), String(i))));
  $("pair").value = current;
  const {seed, condition: mode} = traces[current];
  put("sample", tr("Start ","初态 ") + seed + " · " + condition(mode));
  put("fault", mode === "none" ? tr("Commands passed through unchanged.", "原样执行动作指令。") :
      mode === "shift" ? tr("Steps 40–47 added a lateral offset to the command.", "第 40–47 步给动作指令增加横向偏移。") :
      tr("Steps 40–47 forced the gripper open.", "第 40–47 步强制执行张爪指令。"));
  $("cursor").max = traces[current].checks.length - 1;
  const info = traces[current].pair;
  const finish = (success, count) => (success === "1" ? tr("Success · ", "成功 · ") : tr("Failed · ", "失败 · "))
      + count + tr(" steps"," 步");
  put("controlFinish",finish(info.baseline_success, info.baseline_steps));
  put("adaptiveFinish",finish(info.adaptive_success, info.adaptive_steps));
  const added = info.adaptive_steps - info.baseline_steps;
  put("difference", added ? tr("Same outcome, " + added + " extra steps", "结局相同，多用 " + added + " 步")
    : tr("Same outcome and step count", "结局和步数一致"));
  let lesson = tr("No tool request. The VLA finished on its own.", "没有请求工具，VLA 自己完成任务。");
  if (current === 1) lesson = tr("Inspection took 10 steps. The complete run needed 13 more than its control.", "复查执行 10 步，整个回合比对照多走 13 步。");
  if (current === 4) lesson = tr("Reversing the menu changed the winning tool. Two calls, no tool executed.", "颠倒菜单后获选工具变了。调用两次，没有执行工具。");
  if (current === 5) lesson = tr("Both votes favored inspection. Neither run finished within 220 steps.", "两次均选择复查。两路都未能在 220 步内完成。");
  if (current === 7) lesson = tr("Compare steps 70 and 75. The ratio briefly exceeded 1, then fell below the limit.", "第 70 步比值短暂超过 1。比较第 75 步，就会看到它回到阈值以下。");
  put("lesson", lesson);
}

function drawGrid(point) {
  const ctx = $("grid").getContext("2d");
  const values = atob(point.patches);
  const stops = [[16,44,67],[19,130,119],[109,214,168],[255,230,150],[246,135,64]];
  ctx.fillStyle = "#102c43";
  ctx.fillRect(0,0,384,384);
  for (let i=0; i<values.length; i++) {
    const v = Math.min(4, values.charCodeAt(i) / 127.5 * 8);
    const n = Math.min(Math.floor(v),3);
    const rgb = stops[n].map((c,j) => Math.round(c + (v-n)*(stops[n+1][j]-c)));
    ctx.fillStyle = "rgb(" + rgb.join(",") + ")";
    ctx.fillRect((i%24)*16, Math.floor(i/24)*16,15,15);
  }
  attr("grid", tr("JEPA error grid, 90th percentile ", "JEPA 误差图，第 90 百分位 ") + point.p90.toFixed(4));
}

function drawChart(checks) {
  const count = checks.length;
  const x = i => 42 + i * 362 / (count - 1);
  const y = r => 118 - (r - 0.8) * 400;
  const coords = checks.map((p,i) => x(i) + "," + y(p.ratios.p90)).join(" ");
  const markup = [
    '<svg viewBox="0 0 420 144" role="img" aria-labelledby="graphName">',
    '<title id="graphName">' + tr("p90 divided by threshold, steps ", "p90 与阈值之比，控制步 ") +
      checks[0].step + "–" + checks.at(-1).step + '</title>',
    '<rect x="42" y="5" width="362" height="33" fill="#fcf3e9" rx="3"/>'
  ];
  for (let value of [0.8,0.9,1]) {
    const at = y(value), color = value === 1 ? "#ab531b" : "#d9e3dd";
    markup.push(`<path d="M42 ${at}H404" stroke="${color}" stroke-dasharray="4 3"/>
      <text x="1" y="${at+4}" fill="#526762" font-size="12">${value.toFixed(2)}</text>`);
  }
  markup.push(`<line x1="${x(cursor)}" x2="${x(cursor)}" y1="6" y2="118" stroke="#688a81"/>
    <polyline fill="none" stroke="#178577" stroke-width="2.6" stroke-linejoin="round" points="${coords}"/>`);
  checks.forEach((check,i) => {
    const value = check.ratios.p90;
    const fill = value>1 ? "#ad4c11" : "#096a5e";
    if (i === cursor) markup.push(`<circle cx="${x(i)}" cy="${y(value)}" r="9" fill="${fill}" opacity=".24"/>`);
    markup.push(`<circle cx="${x(i)}" cy="${y(value)}" r="${i===cursor?5.5:3.8}" fill="${fill}" stroke="white" stroke-width="1.4"/>`);
    if (count<=10 || (i%2===0 && i<count-2) || i===count-1)
      markup.push(`<text x="${x(i)}" y="137" fill="#516666" text-anchor="middle" font-size="12">${check.step}</text>`);
  });
  $("chart").innerHTML = markup.join("") + "</svg>";
}

function voteRows(menu, index) {
  const section = document.createElement("div");
  section.innerHTML = '<div class="menuHead"></div>';
  section.firstChild.textContent = index ? tr("Reversed order","反序投票") : tr("Original order","正序投票");
  const best = Math.max(...menu.map(v=>v.score));
  for (const item of menu) {
    const row = document.createElement("div");
    row.className = item.score === best ? "vote top" : "vote";
    row.innerHTML = "<span></span><span></span><div class='track'><i></i></div><span></span>";
    row.children[0].textContent = item.letter;
    row.children[1].textContent = tool(item.tool);
    row.children[2].firstChild.style.width = item.score * 100 + "%";
    row.children[3].textContent = item.score.toFixed(4);
    if (item.score === best) row.children[0].textContent += " ✓";
    section.append(row);
  }
  return section;
}

function showDecision(point) {
  const {pair,votes} = traces[current];
  const requested = point.route === "R";
  const above = point.ratios.p90>1;
  const noAction = requested && !pair.executed_tool;
  let headline, detail;
  if (requested) {
    $("menus").replaceChildren(...votes.map(voteRows));
    headline = noAction ? tr("Split vote · Return control","两票分歧 · 交还控制权") :
      tr("Agreement · Inspect for 10 steps","两票一致 · 复查 10 步");
    detail = noAction ? tr("The first vote chose Move, the second chose Inspect. No tool ran.",
      "正序 A 选移动，反序 B 选复查。未执行工具。") :
      tr("Both menus selected Inspect. The VLA resumed at step " + pair.handback_step + ".",
        "两个字母都表示复查。第 " + pair.handback_step + " 步交还 VLA。");
  } else {
    $("menus").innerHTML = '<div class="empty"><b></b><p></p></div>';
    $("menus").querySelector("b").textContent = tr("No request at this step","这一步未请求工具");
    $("menus").querySelector("p").textContent = above ?
      tr("The ratio just crossed 1. Check what happens five steps later.",
        "比值刚越过 1。往后走 5 步，观察下一次检查。") :
      tr("Only a recovery request sends the tool menu to Fast-RUA.",
        "监控器请求接管时，Fast-RUA 才会收到工具菜单。");
    headline = tr("Continue with the VLA","继续执行 VLA");
    detail = tr("No Fast-RUA calls at this check.","这次检查没有调用 Fast-RUA。");
  }
  $("choice").className = noAction ? "warn" : "";
  $("choice").innerHTML = "<b></b><p></p>";
  $("choice").children[0].textContent = headline;
  $("choice").children[1].textContent = detail;
}

function renderStep() {
  const {checks} = traces[current];
  const point = checks[cursor];
  const ratio = point.ratios.p90;
  drawGrid(point);
  drawChart(checks);
  $("cursor").value = cursor;
  $("prev").disabled = cursor === 0;
  $("next").disabled = cursor === checks.length-1;
  put("step", tr("Step " + point.step, "第 " + point.step + " 步"));
  put("ratio", ratio.toFixed(4) + "×");
  $("ratio").classList.toggle("above", ratio > 1);
  $("cursor").setAttribute("aria-valuetext", $("step").textContent + " · " + $("ratio").textContent);
  put("signal", point.route === "R" ? tr("Two high readings · Ask RUA","连续两次越线 · 请求 RUA") :
    ratio > 1 ? tr("First crossing · Wait","第一次越线 · 等待") : tr("Below threshold","低于阈值"));
  put("jump", current===7 ? tr("Spike","看越线") :
    traces[current].votes.length ? tr("Go to decision","看决策") : tr("Last check","看最后一步"));
  put("clock", tr("Predicted at " + point.issued + " · Observed at " + point.due + " · Checked at " + point.step,
    "第 " + point.issued + " 步预测 · 第 " + point.due + " 步观测 · 第 " + point.step + " 步检查"));
  const names = {p90:"p90",e31:tr("Mean","均值"),e5:tr("Short forecast","短期预测"),
      motion:tr("Motion","运动"),grip:tr("Gripper","夹爪")};
  $("ratios").replaceChildren(...Object.keys(names).map(name => {
    const tag = document.createElement("span"), value = point.ratios[name];
    tag.textContent = names[name] + "  " + value.toFixed(4) + "×";
    tag.className = value>1 ? "over" : "";
    return tag;
  }));
  showDecision(point);
}
$("chart").onclick = e => {
  const box = $("chart").getBoundingClientRect();
  const fraction = ((e.clientX-box.left)*420/box.width-42)/362;
  step(Math.round(fraction*(traces[current].checks.length-1)));
};
$("prev").onclick = () => step(cursor-1);
$("next").onclick = () => step(cursor+1);
$("jump").onclick = () => step(focusIndex(current));
$("cursor").oninput = e => step(Number(e.target.value));
$("pair").onchange = e => choose(Number(e.target.value));
$("lang").onclick = () => {
  zh = !zh;
  try { localStorage.setItem(languageKey, zh ? "zh" : "en"); } catch {}
  intro(); renderCases(); renderStep();
};
intro();
choose(current);
