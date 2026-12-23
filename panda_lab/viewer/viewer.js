"use strict";
const mlClamp = t => Math.min(1, Math.max(0, t));
const mlEase = t => mlClamp(t)**2 * (3 - 2*mlClamp(t));
const mlMix = (p,q,a) => p.map((v,i) => v + (q[i]-v)*a);
const $ = id => document.getElementById(id);
const report = JSON.parse($("measurement").textContent);
const cases = report.cases;
$("threshold").max = Math.max(20, Math.ceil(Math.max(...cases.map(c=>c.peak))) + 1);
const actions = ["reuse","inspect"];
const views = actions.map(key => new ToolView($(key).querySelector(".tool"), {id:"home"}));
const words = {
  en:{
    credit:"Author ZZH", seed:"Seed", title:"When is a second look worth it?",
    lead:"Choose a tray force. Each pair starts from one shared snapshot. Drag to rotate or scroll over a view to zoom.",
    forceLabel:"Tray force", reuse:"Old position", inspect:"Rescan cup", choice:"Your rule",
    play:"Play", pause:"Pause", reset:"Decision", split:"Grasp", finish:"Outcome", camera:"Reset view",
    ruleTitle:"Try a JEPA rule", default:"Reset to 1×",
    instruction:"Rescan when the peak error exceeds your threshold. Move it to change the choice across all forces.",
    thresholdLabel:"Threshold", peak:"Peak", frames:"Frames", legend:"— Threshold", force:"Force",
    tableTitle:"Results at each force", time:"Simulation time", slider:"Shared simulation timeline",
    tip:"Gripper and cup", ok:"Success", miss:"Failed", aim:"Aim Y", start:"Decision", chart:"Prediction error relative to calibration",
    delta:"Aiming change", seconds:"s",
    role:"The Python run used a recorded Flash plan and computed JEPA errors on CPU. ",
    noRUA:"No matching Fast-RUA votes. The simulation used its JEPA fallback.",
    rua:"Recorded Fast-RUA choices with error shown, forward and reversed",
    original:"Original selection", input:"Model input", selected:"Threshold rule",
    footer:"Local MuJoCo run · Measured poses · 25 Hz",
    caveat:"Each force uses one run from the same seed. Your rule uses the unclipped peak of 19 errors. Its choices select measured outcomes. The original controller used a rounded input capped at 6×. No model calls occur in this page. Failure can end a trial early.",
    help:"Same outcome for both actions. The sensor alert alone cannot tell you whether rescanning improves success.",
    rescue:"A rescan saves this trial. Raise the threshold above the peak to see the cost of missing it.",
    harm:"Only the old position succeeds. Rescanning costs a success in this trial.",
    both:"Both actions fail. A different recovery action would be needed to succeed."
  },
  zh:{
    credit:"作者ZZH", seed:"初态种子", title:"什么时候值得再看一眼？",
    lead:"选择施加在托盘上的推力。同一档推力下，两条分支从同一快照出发。拖动可旋转，滚轮可缩放。",
    forceLabel:"托盘推力", reuse:"沿用旧杯位", inspect:"复测杯位", choice:"规则选中",
    play:"播放", pause:"暂停", reset:"回到决定", split:"看抓取", finish:"看结局", camera:"重置视角",
    ruleTitle:"试一条 JEPA 规则", default:"恢复 1×",
    instruction:"预测误差峰值超过阈值就复测。拖动阈值，观察各档推力下的选择如何改变。",
    thresholdLabel:"报警阈值", peak:"峰值", frames:"帧", legend:"— 报警阈值", force:"推力",
    tableTitle:"各档推力下的结果", time:"仿真时长", slider:"两路仿真时间线",
    tip:"仿真夹爪与杯子", ok:"成功", miss:"失败", aim:"目标 Y", start:"决定时刻", chart:"预测误差相对校准阈值的倍数",
    delta:"瞄准点改变量", seconds:"秒",
    role:"Python 仿真沿用 Flash 预案，在 CPU 计算 JEPA 误差。",
    noRUA:"未匹配到 Fast-RUA 实录。原控制器使用 JEPA 回退规则。",
    rua:"加入误差后，Fast-RUA 正序和倒序的实录选择",
    original:"原控制器选择", input:"模型输入", selected:"阈值规则",
    footer:"本地 MuJoCo 仿真 · 按实测位姿绘制 · 25 Hz",
    caveat:"每档推力使用同一个种子各跑一次。你调整的规则用最近 19 帧未截断的误差峰值，在两种已实测的结局之间选择。原控制器使用四舍五入且上限为 6× 的输入。此页不会调用模型。失败可能令回合提前结束。",
    help:"两条分支都成功。单靠报警不能判断复测能否提高成功率。",
    rescue:"这一局复测救回了抓取。把阈值调到峰值以上，观察漏报的代价。",
    harm:"这一局只有沿用旧杯位成功，复测会损失一次成功。",
    both:"两种动作均失败，需要尝试其它纠错方式。"
  }
};
let lang = "en", current=0, at=0, playing=false, animation=0;
const pref="easyembodied.lang.v1";
try{if(localStorage.getItem(pref)==="zh")lang="zh"}catch{}
const wish=new URLSearchParams(location.search).get("lang");
if(["en","zh"].includes(wish))lang=wish;
let w=words[lang];
const fmt = n => n.toFixed(2);
const seconds = f => fmt(f/25)+" "+w.seconds;
const force = c => c.force+" N";
const rule = c => c.peak>Number($("threshold").value) ? "inspect" : "reuse";
const end = c => Math.max(...actions.map(a=>c.paths[a].end));
const outcome = p => p.ok?w.ok:w.miss;
function button(c,i){
  const b=document.createElement("button");
  b.textContent=force(c);
  b.setAttribute("aria-label",w.force+" "+force(c)+" · "+(i+1));
  b.setAttribute("aria-pressed",i===current);
  b.onclick=()=>{
    const id=b.closest("#forces") ? "forces" : "data";
    select(i);
    $(id).querySelectorAll("button")[i].focus({preventScroll:true});
  };
  return b;
}
function controls(){
  $("play").textContent=playing?w.pause:w.play;
  $("play").setAttribute("aria-pressed",playing);
}
function pause(){
  cancelAnimationFrame(animation);
  playing=false;
  controls();
}
function draw(f){
  const c=cases[current];
  at=Math.max(c.frame,Math.min(end(c),f));
  $("seek").value=at;
  $("clock").textContent=seconds(at);
  actions.forEach((key,i)=>{
    const p=c.paths[key], frame=Math.min(p.end,at);
    const area=$(key), text=area.querySelector(".result");
    views[i].draw(p.frames[frame-c.frame]);
    area.querySelector("time").textContent=seconds(frame);
    text.className="result";
    text.textContent=frame===c.frame?w.start:"";
    if(frame===p.end){
      text.textContent=outcome(p);
      text.classList.add(p.ok?"ok":"miss");
    }
  });
}
function jump(f){pause();draw(f)}
function play(){
  if(playing){pause();return}
  const c=cases[current];
  if(at===end(c))draw(c.frame);
  const start=at, now=performance.now();
  playing=true;controls();
  function step(t){
    draw(start+Math.floor((t-now)*.05));
    if(at>=end(c))pause();
    else animation=requestAnimationFrame(step);
  }
  animation=requestAnimationFrame(step);
}
function plot(c){
  const threshold=Number($("threshold").value), max=Math.max(.5,c.peak,threshold)*1.1;
  const y=x=>84-80*x/max, points=c.history.map((v,i)=>[4+i*312/(c.history.length-1),y(v)]);
  const line=points.map(p=>p.join(",")).join(" ");
  const dots=points.map(([x,v])=>'<circle cx="'+x+'" cy="'+v+'" r="2.7" fill="#086d58"/>').join("");
  $("chart").innerHTML='<polygon points="4,84 '+line+' 316,84" fill="#dbf3e8"/>'+
    '<polyline points="'+line+'" stroke="#086d58" stroke-linejoin="round" fill="none" stroke-width="2"/>'+dots+
    '<path d="M0 '+y(threshold)+'h320" stroke="#b14617" stroke-width="1.6" stroke-dasharray="5 4"/>';
  $("chart").setAttribute("aria-label",w.chart+" · "+w.peak+" "+fmt(c.peak)+"×");
  $("frames").textContent=w.frames+" "+(c.frame-c.history.length+1)+"–"+c.frame;
}
function table(){
  let passes=0,checks=0,saved=0,hurt=0;
  const html=cases.map((c,i)=>{
    const tr=document.createElement("tr");
    if(i===current)tr.className="current";
    const cell=(text,css="")=>{
      const td=document.createElement("td");td.textContent=text;td.className=css;tr.append(td);return td;
    };
    cell("").append(button(c,i));
    cell(fmt(c.peak)+"×");
    for(const key of actions){
      const p=c.paths[key];
      cell(outcome(p)+" · "+seconds(p.end),p.ok?"ok":"miss");
    }
    const k=rule(c), p=c.paths[k], base=c.paths.reuse;
    cell(w[k]);cell(outcome(p),p.ok?"ok":"miss");
    checks+=Number(k==="inspect");passes+=Number(p.ok);
    saved+=Number(p.ok&&!base.ok);hurt+=Number(!p.ok&&base.ok);
    return tr;
  });
  $("data").replaceChildren(...html);
  const n=cases.length;
  $("ruleResult").textContent=lang==="en"
    ? passes+"/"+n+" successful · "+checks+(checks===1?" rescan":" rescans")
    : "成功 "+passes+"/"+n+" · 复测 "+checks+" 次";
  $("rescued").textContent=lang==="en"
    ? "Compared with A, "+saved+" rescued and "+hurt+" harmed."
    : "相对 A 路，救回 "+saved+" 局，误伤 "+hurt+" 局。";
}
function score(){
  const c=cases[current], pick=rule(c);
  $("ratio").textContent=Number($("threshold").value).toFixed(1)+"×";
  $("peak").textContent=w.peak+" "+fmt(c.peak)+"×";
  $("picked").textContent=w[pick];
  for(const key of actions){
    $(key).classList.toggle("picked",key===pick);
    $(key).querySelector("small").textContent=key===pick?w.choice:"";
  }
  table();plot(c);
}
function details(){
  const c=cases[current], a=c.paths.reuse, b=c.paths.inspect;
  $("forces").replaceChildren(...cases.map(button));
  $("forces").setAttribute("aria-label",w.forceLabel);
  $("end").textContent=seconds(end(c));
  const delta=Math.hypot(...a.target_mm.map((x,i)=>x-b.target_mm[i]));
  const answer=a.ok?(b.ok?w.help:w.harm):(b.ok?w.rescue:w.both);
  $("explain").textContent=w.delta+" "+delta.toFixed(1)+" mm · "+answer;
  $("role").textContent=w.role+(c.matched
    ? w.rua+" · "+c.votes.with.map(a=>w[a]).join(" / ")+" · "+w.input+" "+c.prompt_peak+"× · "+w.original+" "+w[c.mixed]
    : w.noRUA);
  actions.forEach((a,i)=>{
    const node=$(a);
    node.querySelector("b").textContent=w[a];
    node.querySelector(".measure").textContent=w.aim+" "+c.paths[a].target_mm[1].toFixed(1)+" mm";
    views[i].canvas.setAttribute("aria-label",w[a]+" · "+w.tip);
  });
  score();
}
function select(i){
  current=i;
  const c=cases[i];
  $("seek").min=c.frame;$("seek").max=end(c);
  details();jump(c.frame+32);
}
function translate(){
  w=words[lang];
  document.documentElement.lang=lang==="en"?"en":"zh-CN";
  document.title=w.title+" · EasyEmbodied Lab";
  $("language").lang=lang==="en"?"zh-CN":"en";
  $("language").textContent=lang==="en"?"中文":"EN";
  for(const key of ["title","credit","lead","forceLabel","reset","split","finish","camera","ruleTitle",
    "default","instruction","thresholdLabel","legend","tableTitle","caveat","footer"])$(key).textContent=w[key];
  $("author").textContent=w.credit;
  if(report.runtime){
    const env=report.runtime;
    $("footer").textContent += " · Python "+env.python+" · MuJoCo "+env.mujoco+" · NumPy "+env.numpy;
  }
  $("label").textContent="Panda Lab · MuJoCo · "+w.seed+" "+report.seed;
  $("seek").setAttribute("aria-label",w.slider);
  const tr=document.createElement("tr");
  for(const heading of [w.force,"JEPA", "A · "+w.reuse,"B · "+w.inspect,w.selected,w.finish]){
    const th=document.createElement("th");th.textContent=heading;th.scope="col";tr.append(th);
  }
  $("heading").replaceChildren(tr);
  controls();details();draw(at);
}
$("play").onclick=play;
$("reset").onclick=()=>jump(cases[current].frame);
$("split").onclick=()=>jump(cases[current].frame+32);
$("finish").onclick=()=>jump(end(cases[current]));
$("camera").onclick=()=>views.forEach(v=>v.view("close"));
$("seek").oninput=e=>jump(Number(e.target.value));
$("threshold").oninput=score;
$("default").onclick=()=>{$("threshold").value=1;score()};
$("language").onclick=()=>{
  lang=lang==="en"?"zh":"en";
  try{localStorage.setItem(pref,lang)}catch{}
  translate();
};
document.addEventListener("visibilitychange",()=>{if(document.hidden)pause()});
window.addEventListener("pagehide",pause);
current=cases.findIndex(c=>c.force===Math.max(...cases.map(c=>c.force)));
at=cases[current].frame+32;
$("seek").min=cases[current].frame;$("seek").max=end(cases[current]);
translate();
