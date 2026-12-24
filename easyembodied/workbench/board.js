// Simulation is executed once per request. The transport only moves through measured states.
const $ = s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
const stored=JSON.parse($("#frozen").textContent);
const params=new URLSearchParams(location.search);
let lang=params.get("lang")==="zh"?"zh":"en";
const t=(a,b)=>lang==="zh"?b:a;
const esc=v=>String(v??"").replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
const ui={
 piano:["G1 piano","G1 钢琴"],panda:["Panda grasp","Panda 抓杯"],study:["Evidence","实测结果"],
 gru:["GRU · 8 frames","GRU · 8 帧"],mlp:["MLP · 1 frame","MLP · 单帧"],score_gru:["GRU · score only","GRU · 仅读谱"],
 clock:["GRU-17 + clock","GRU-17 + 时钟"],rule:["GRU-17 + contact / time","GRU-17 + 触键与时钟"],
 rule_keep:["Contact rule · keep","触键规则 · 保留"],rule_release:["Contact rule · release","触键规则 · 松开"],
 clock_keep:["Clock · keep","时钟规则 · 保留"],clock_release:["Clock · release","时钟规则 · 松开"],
 ppo:["GRU-17 + PPO","GRU-17 + PPO"],gru17:["GRU-17 · fixed","固定 GRU-17"],ppo_keep:["PPO · keep","PPO · 保留"],ppo_release:["PPO · release","PPO · 松开"],
 dropped:["PPO · lost command","PPO · 丢指令"],blocked:["PPO · jam","PPO · 阻塞"],
 guard:["GRU + rearticulation","GRU + 重复音松键"],release_guard:["Release rule","松键规则"],
 dagger:["MLP + DAgger","MLP + DAgger"],chunk:["LeRobot ACT","LeRobot ACT"],act:["ACT inference","ACT 推理"],
 score:["Sheet music rule","按谱按键"],auto:["Expert · timed retry","专家 · 限时补弹"],retry:["Keep retrying","持续追弹"],
 direct:["Skip on miss","漏音就跳过"],warmup:["Warm-up","热身"],queue:["Queued command","队列动作"],
 joint:["Value · depth + JEPA","价值 · 深度 + JEPA"],surface:["Value · depth","价值 · 深度特征"],
 depth:["Value · drift","价值 · 位移"],jepa:["Value · JEPA","价值 · JEPA"],
 pair:["Value · drift + JEPA","价值 · 位移 + JEPA"],visual:["Drift > 8 mm","位移超过 8 mm"],
 threshold:["JEPA > 1×","JEPA 超过 1 倍"],reuse:["Reuse","沿用旧杯位"],inspect:["Rescan","复测杯位"],
 amma:["AMMA · depth","AMMA · 深度"],amma_pair:["AMMA · drift","AMMA · 位移"],
 cut_jepa:["Calibrated JEPA","标定 JEPA"],L:["Local action","本地动作"],J:["JEPA + learned value","JEPA + 价值头"],T:["JEPA + threshold","JEPA + 阈值"],
 failure:["Failure case","看失败例"],gate:["Adaptive call","按需调度"],planned:["Planner call","规划调度"],repeat:["Repeated note","重复音"],other:["Second phrase","另一乐句"],
 agreed:["Use the timely consensus","采纳按时到达的一致票"],conflict:["Split vote","分票"],tie:["Tied ballot","平票"],invalid:["Invalid reply","无效答复"],
 pay:["Gain exceeds price","预计收益超过成本"],save:["Keep local choice","保留本地判断"],expired:["Deadline missed","超时，保留本地判断"],
 wide:["3D overview","三维全景"],close:["Near field","近景"],top:["Overhead","俯视"],diagram:["Sensor view","传感器视图"],
};
function L(k){
  if(typeof k==="string"&&k.startsWith("plan/")){
    const [,base,name]=k.split("/");
    return (name==="empirical"?t("Table","统计表"):name)+" · "+(base==="depth"?t("drift","位移"):t("depth","深度"));
  }
  return ui[k]?t(...ui[k]):String(k);
}
const marks={
 piano:"M3 5h18v14H3z M7 5v14 M12 5v14 M17 5v14 M6 6h2v7H6z M16 6h2v7h-2z",
 panda:"M3 21h13 M6 21l1-7 6-6 M12 5l3 3 3-3-3-3z M15 8l4 4 M18 16l-2-2 4-4 2 2 M5 13l3 3",
 study:"M3 4v16h18 M7 15l4-6 3 3 6-8",play:"M7 4l12 8-12 8z", pause:"M8 5v14 M16 5v14",
 reset:"M4 6v5h5 M5 10a8 8 0 1 1 1 8",prev:"M6 5v14 M18 5L9 12l9 7z",next:"M18 5v14 M6 5l9 7-9 7z",
 cue:"M4 12h16 M12 4v16 M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0",file:"M12 3v12 M7 10l5 5 5-5 M4 16v5h16v-5",
};
const icon=k=>`<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="${marks[k]}"/></svg>`;
const fmt=(n,d=2)=>n==null||!Number.isFinite(n)?"—":n.toFixed(d);
const signed=n=>(n>0?"+":"")+fmt(n,4);
const notes=["C","D","E","F","G"];
const tag=(msg,cl="")=>`<span class="badge ${cl}">${esc(msg)}</span>`;
const opts=(arr,value,label=L)=>arr.map(k=>`<option value="${esc(k)}" ${k===value?"selected":""}>${esc(label(k))}</option>`).join("");
const btn=(id,ic,label,cl="")=>`<button class="${cl}" id="${id}" title="${label}" aria-label="${label}" type="button">${icon(ic)}${cl.includes("withText")?`<span>${label}</span>`:""}</button>`;
const pick=(id,label,items,value,convert=L)=>`<label>${label}<select id="${id}">${opts(items,value,convert)}</select></label>`;
const JSONview=obj=>`<pre>${esc(JSON.stringify(obj,null,2))}</pre>`;
const disabled=stored?"disabled":"";
let catalog,task,cfg,run,tab,selected,frame=0,last=0,speed=1,camera="wide";
let loading=false,version=0,playing=false,raf,players=[];
const rendered={};
const tasks=()=>["piano","panda"].filter(k=>Object.hasOwn(catalog.initial,k));
const isMusic=()=>task==="piano";
const playingSide=(s)=>s.frames[Math.min(frame,s.frames.length-1)];
const section=()=>location.hash.substring(1).split("/")[0];
const deep=(v)=>JSON.parse(JSON.stringify(v));

function clean(){
  stop();version++;
  players.forEach(v=>v?.dispose());
  players=[];
}
function intro(){
  if(task==="study"&&catalog.study.charts){
    $("#intro").innerHTML=`<div><h1>${t("Compare simulation results","仿真实验对照")}</h1>
      <p>${t("Choose a study and a metric. Click a bar to change the reference. These are measured summaries. No model runs in this view.",
      "选择实验和指标，点击任意条形切换比较基准。这里展示实测汇总，不会调用模型。")}</p></div>`+
      tag(t("Recorded · simulation","已记录 · 仅仿真"));
    return;
  }
  const data={
    piano:[t("Can the robot get back on beat?","错过一个音，还能跟上节拍吗？"),
      t("Two policies play the same 16 notes. Trace a late key back to its command.","两条策略弹奏同一段 16 音短曲。找到迟到的琴键，查看触发它的按键指令。")],
    panda:[t("Is a second look worth it?","要为这次抓杯再看一眼吗？"),
      t("One decision just before descent. Compare each choice with the other physical branch from the same snapshot.","下降前只做一次决定。从同一快照运行两个物理分支，比较实际效果和干预代价。")],
    study:[t("What changed in the paired trials?","配对实验里哪些结果发生了变化？"),
      t("Frozen policies, paired starts and measured outcomes. A repeated run is still the same starting condition.","固定策略并按初态配对，保留失败和不确定性。重复运行不重复计数。")]
  }[task];
  const source=task==="study"?t("Recorded study","实测记录"):stored?t("Recorded simulation","仿真实录"):t("New MuJoCo run","现场运行 MuJoCo");
  $("#intro").innerHTML=`<div><h1>${data[0]}</h1><p>${data[1]}</p></div><div class="tags">${tag(source,task==="study"||stored?"":"ok")}${task==="study"?"":tag("25 Hz")}</div>`;
}
const order=["piano","piano_rl","panda","jepa","forecast","rua_lab","rua_cal","vla","vla_inputs","pi","amma","planner","rua"];
function subjects(){
  return {jepa:"V-JEPA 2.1",forecast:t("Forecast","位移预测"),rua_lab:"Fast-RUA",rua_cal:t("Calibration","阈值校准"),
    vla:"SmolVLA",vla_inputs:t("Camera test","遮挡测试"),pi:"π0.5",piano_rl:t("Piano PPO","钢琴 PPO")};
}
function researchLinks(){
  const row=$("#labs"),groups=catalog.study?.groups;
  if(catalog.study?.charts){row.hidden=true;return}
  const keys=Object.keys(subjects()).filter(k=>groups?.[k]);
  row.hidden=!keys.length&&!catalog.live_vla;
  if(row.hidden)return;
  const live=catalog.live_vla?`<a id="live-vla" href="live-vla.html?lang=${lang}">${t("Run SmolVLA live","现场运行 SmolVLA")} ↗</a>`:"";
  row.innerHTML=live+(keys.length?`<strong>${t("GPU studies · recorded","GPU 实验 · 已记录")}</strong>`+
    keys.map(k=>`<a href="#study/${k}">${subjects()[k]}</a>`).join(""):"");
}
function heading(){
  document.documentElement.lang=lang==="zh"?"zh-CN":"en";
  document.title="EasyEmbodied Lab · "+L(task);
  $("#credit").textContent=t("Author ZZH","作者 ZZH");
  $("#lang").textContent=t("中文","English");
  $("#home").href="#"+(tasks()[0]||"study");
  const names=[...tasks(),...(catalog.study?["study"]:[])];
  $("#tabs").hidden=names.length===1&&!!catalog.study?.charts;
  $("#tabs").innerHTML=names.map(k=>`<a href="#${k}" class="${k===task?"active":""}" ${k===task?'aria-current="page"':""}>${icon(k)}${L(k)}</a>`).join("");
  downloads();
  $("#foot").textContent=t("Simulation only · Author ZZH","仅限仿真 · 作者 ZZH");
  researchLinks();
  $("#board").hidden=task==="study";
  $("#study").hidden=task!=="study";
  intro();
}
function score(){
  $("#score").innerHTML=!isMusic()?"":Array.from(cfg.case.melody,(n,i)=>
    `<button type="button" class="tone ${i&&!(i%4)?"group":""} ${i===cfg.case.slot&&(cfg.case.block||cfg.case.drop!=null)?"blocked":""}" data-index="${i}" title="${t("Change note","换音")} ${i+1}" ${disabled}><small>${i+1}</small>${notes[+n]}</button>`).join("");
  $$(".tone").forEach(el=>el.onclick=()=>{
    const a=[...cfg.case.melody],j=+el.dataset.index;
    a[j]=String((+a[j]+1)%5);
    cfg.case.melody=a.join("");$("#melody").value=cfg.case.melody;score();stale();$$(".tone")[j].focus();
  });
}
function fields(){
  const c=cfg.case;
  const form=isMusic()?
    `<label>${t("Notes","琴谱")}<input class="control" id="melody" aria-label="${t("16 keys, 0 to 4","16 个音，数字 0 至 4")}" type="text" inputmode="numeric" minlength="16" maxlength="16" pattern="[0-4]{16}" value="${c.melody}" required></label>
    ${pick("step",t("Beat","节距"),[6,8,10,12],c.step,n=>n*40+" ms")}
    ${pick("slot",t("Target","第几音"),Array.from({length:16},(_,i)=>i),c.slot,n=>"#"+(n+1))}
    ${pick("block",t("Disturbance","扰动"),[...Array.from({length:11},(_,i)=>i),-1,-2,-3,-4],c.drop==null?c.block:-1-c.drop,n=>n<0?t("Drop","丢帧")+" +"+(-1-n):n?t("Jam","阻塞")+" "+n*40+" ms":t("None","无"))}
    ${pick("seed",t("Fit seed","训练种子"),[17,41,83].filter(z=>cfg.methods.every(k=>!catalog.seeds[k]||catalog.seeds[k].includes(z))),cfg.seed)}`:
    `<label>${t("Layout","布局")}<input class="control" id="seed" type="number" min="0" max="9999" step="1" value="${c.seed}" required></label>
    <label>${t("Tray pulse","托盘推力")}<input type="range" min="0" max="1.5" step="0.001" value="${c.force}" id="force"><output id="value">${fmt(c.force,3)} N</output></label>`;
  const labels=isMusic()?[c.melody==="1300443014204304"?"other":"repeat",selected==="dropped"?"blocked":"dropped"]:["failure","gate","planned"];
  const choices=labels.filter(name=>Object.hasOwn(catalog.examples,name));
  const actions=choices.map(name=>{
    const id=name==="failure"?"example":name==="other"?"repeat":name;
    return `<button class="ctrl" type="button" id="${id}" data-case="${name}">${name==="planned"?esc(catalog.winner):L(name)}</button>`;
  }).join("");
  const reset=`<button class="ctrl" type="button" id="example">${t("Next score","换一首")}</button>`;
  const apply=`<button class="primary" id="apply">${icon("reset")}<span></span></button>`;
  const recorded=`<button type="button" data-case="" class="ctrl">${t("First pair","回到首例")}</button>`;
  $("#settings").innerHTML=`<div class="choices">${form}</div><div class="tags">${stored?recorded:isMusic()?reset:""}${actions}${stored?"":apply}</div>`;
  $$("[data-case]").forEach(el=>el.onclick=()=>{
    selected=el.dataset.case||null;
    cfg=deep(selected?catalog.examples[selected]:catalog.initial[task]);
    const url=new URL(location.href);url.hash=task+(selected?"/"+selected:"");history.replaceState({},"",url);
    fields();execute();
  });
  score();
  if(stored){$$(".choices input,.choices select").forEach(e=>e.disabled=true);return}
  $("#design").oninput=()=>{
    if(isMusic()){
      if($("#melody").validity.valid)c.melody=$("#melody").value;
      c.slot=+$("#slot").value;c.step=+$("#step").value;
      const fault=+$("#block").value;c.block=Math.max(0,fault);
      if(fault<0)c.drop=-1-fault;else delete c.drop;
      cfg.seed=+$("#seed").value;
      score();
    }else{
      c.force=+$("#force").value;$("#value").textContent=fmt(c.force,3)+" N";
      c.seed=+$("#seed").value;
    }
    stale();
  };
  $("#design").onsubmit=e=>{e.preventDefault();execute()};
  if(isMusic())$("#example").onclick=()=>{
    const a=catalog.scores;c.melody=a[(a.indexOf(c.melody)+1)%a.length];
    fields();execute();
  };
}
function alertText(text=""){$("#status").textContent=text}
function stale(){
  stop();
  if(!stored)alertText(t("Inputs changed. Run both lanes to update the traces below.","设置已修改。请重新运行两路以更新下方轨迹。"));
}
function busy(yes){
  loading=yes;
  $("main").classList.toggle("pending",yes);
  if(stored)$$("[data-case]").forEach(e=>e.disabled=yes);
  if($("#apply")){
    $("#apply span").textContent=yes?t("Simulating…","仿真中…"):t("Run both","运行两路");
    $$("#settings input,#settings select,#design button").forEach(e=>e.disabled=yes);
  }
}
async function execute(){
  if(loading||!$("#design").reportValidity())return;
  stop();alertText();busy(true);
  const mark=version;
  if(!run)$("#lanes").innerHTML=[1,2].map(()=>`<div class="skeleton">${t("Running matched simulations…","正在运行配对仿真…")}</div>`).join("");
  try{
    let data=stored?.runs[selected||task];
    if(!data){
      const response=await fetch("/api/run",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(cfg)});
      if(!response.ok)throw new Error("HTTP "+response.status);
      data=await response.json();
    }
    if(mark!==version)return;
    rendered[task]=run=data;
    frame=run.focus;busy(false);display();
  }catch(e){
    if(mark===version){
      busy(false);
      alertText(t("Could not run this pair. Check inputs and local model files. ","运行失败，请检查输入和本地模型。")+e.message);
    }
  }
}
function mount(){
  clean();loading=false;alertText();
  task=Object.hasOwn(catalog.initial,section()) || (section()==="study" && catalog.study)?section():(tasks()[0]||"study");
  heading();
  if(task==="study"){tab=location.hash.split("/")[1]||tab;study();return}
  const key=location.hash.split("/")[1];
  selected=Object.hasOwn(catalog.examples,key)&&catalog.examples[key].task===task?key:null;
  run=selected?null:rendered[task];
  cfg=deep(selected?catalog.examples[selected]:run?.settings||catalog.initial[task]);
  frame=run?.focus||0;
  for(const key of ["lanes","controls","transport","compare","trace","explain"])$("#"+key).replaceChildren();
  fields();busy(false);
  if(run)display();else execute();
}

function display(){
  clean();
  last=Math.max(...run.sides.map(s=>s.frames.length-1));
  const webgl=!!catalog.packs[run.info.id];
  $("#controls").innerHTML=`<div class="segments" id="angles">${(webgl?["wide","close","top","diagram"]:["diagram"]).map(v=>`<button type="button" class="ctrl" data-angle="${v}">${L(v)}</button>`).join("")}</div>
    <span class="muted end">${stored?t("Recording","已录制"):t("Run","本次仿真")} · ${fmt(run.elapsed_ms/1000,2)} s</span>
    ${btn("save","file",t("Save JSON","导出 JSON"),"ctrl")}`;
  $("#lanes").innerHTML=run.sides.map((s,i)=>{
    const choices=stored?[s.method]:catalog.methods[task].filter(k=>!isMusic()||!catalog.seeds[k]||catalog.seeds[k].includes(cfg.seed));
    const canMute=isMusic()&&i===0&&catalog.seeds[s.method]&&!["score_gru","ppo","clock","rule"].includes(s.method);
    return `<article class="side ${i?"b":"a"}">
      <div class="picker"><span class="label">${"AB"[i]}</span><select id="pick${i}" aria-label="${t("Method","策略")} ${"AB"[i]}" ${disabled}>${opts(choices,s.method)}</select>
      ${canMute?`<label class="end"><input type="checkbox" id="mute" ${disabled} ${s.muted?"checked":""}>${t("Mute feedback","屏蔽反馈")}</label>`:
        tag(s.decision?.planner?t("Saved plan","已存计划"):s.model?t("Trained","已训练"):t("Rule","规则"))}</div>
      <div class="stage"><canvas class="plane" role="img" aria-label="${t("Measured motion","实测运动")} ${"AB"[i]}"></canvas>
        <div class="render"></div><div class="layer"></div>
        <div class="watermark">${t("Author ZZH","作者ZZH")}</div>
      </div>
      <div class="readout"></div>
    </article>`;
  }).join("");
  $("#trace").innerHTML=run.sides.map((_,i)=>`<section class="trace side ${i?"b":"a"}"></section>`).join("");
  $("#transport").innerHTML=btn("play","play",t("Play","播放"),"primary withText")+
    btn("back","prev",t("Previous frame","上一帧"))+btn("next","next",t("Next frame","下一帧"))+
    `<input type="range" min="0" max="${last}" step="1" value="${frame}" id="seek" aria-label="${t("Frame","帧")}">
     <output id="counter" class="time"></output><select id="speed" aria-label="${t("Speed","速度")}">${opts([.25,.5,1,2],speed,v=>v+"×")}</select>`+
    btn("focus","cue",isMusic()?run.case.drop!=null?t("Drop","丢帧点"):run.case.block?t("Jam","阻塞点"):t("Cue","定位点"):t("Choice","决定点"),"jump withText");
  const [a,b]=run.sides.map(s=>s.frames);
  function jump(label,tick){
    const button=document.createElement("button");button.className="ctrl";
    button.textContent=label+" #"+tick;button.onclick=()=>seek(tick);
    $("#compare").appendChild(button);
  }
  $("#compare").replaceChildren();
  if(isMusic()){
    const first=k=>a.findIndex((f,i)=>i&&i<b.length&&String(f[k])!==String(b[i][k]));
    const cue=first("intent"),contact=first("onsets");
    const amend=a.findIndex((f,i)=>f.source==="release_guard"||b[i]?.source==="release_guard");
    const event=a.findIndex((f,i)=>f.gate||b[i]?.gate);
    if(event>0)jump(run.sides.some(v=>v.method==="ppo")?t("PPO decision","PPO 决定"):t("Retry decision","补按决定"),event);
    if(amend>0)jump(t("Rule override","规则改写"),amend);
    if(cue>0&&cue!==amend)jump(t("First request difference","首次按键分歧"),cue);
    if(contact>0)jump(t("First different onset","首次起音分歧"),contact);
    if(event<0&&cue<0&&a.length===b.length)$("#compare").textContent=t("Both policies requested the same keys on every tick.","两条策略逐帧发出了完全相同的按键请求。");
  }else{
    const first=a.findIndex((f,i)=>i<b.length&&f.checks!==b[i].checks);
    if(first>0)jump(t("First different action","首次动作分歧"),first);
    else $("#compare").textContent=t("Both policies chose the same action.","两条策略选择了同一个动作。");
  }
  if(!stored){
    for(const i of [0,1])$("#pick"+i).onchange=e=>{
      cfg.methods[i]=e.target.value;
      if(isMusic()&&(!catalog.seeds[cfg.methods[0]]||["score_gru","ppo","clock","rule"].includes(cfg.methods[0])))cfg.mute=false;
      execute();
    };
    if($("#mute"))$("#mute").onchange=e=>{cfg.mute=e.target.checked;execute()};
  }
  $("#save").onclick=()=>{
    const a=document.createElement("a");
    a.href=URL.createObjectURL(new Blob([JSON.stringify(run)],{type:"application/json"}));
    a.download="EasyEmbodied-"+task+"-"+run.fingerprint.slice(0,10)+".json";a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),1500);
  };
  $("#seek").oninput=e=>seek(+e.target.value);
  $("#speed").onchange=e=>{stop();speed=+e.target.value};
  $("#focus").onclick=()=>seek(run.focus);
  $("#next").onclick=()=>seek(frame+1);$("#back").onclick=()=>seek(frame-1);
  $("#play").onclick=toggle;
  $$("[data-angle]").forEach(b=>b.onclick=()=>view(b.dataset.angle));
  guidance();showFrame(frame);
  if(webgl){
    view(camera);
  }else view("diagram",false);
}
function view(v,remember=true){
  if(remember)camera=v;
  if(v==="diagram"&&run)run.sides.forEach((s,i)=>diagram($$(".plane")[i],playingSide(s),s,i));
  $$("[data-angle]").forEach(b=>b.classList.toggle("on",b.dataset.angle===v));
  $$(".render").forEach((el,i)=>{
    el.hidden=v==="diagram"||!players[i];
    if(!el.hidden){players[i].resize();players[i].view(v,false);players[i].draw(playingSide(run.sides[i]),true)}
  });
  if(v!=="diagram"&&!players.length&&remember)boot3D(version);
}
let rendering=-1;
async function boot3D(at){
  if(rendering===at)return;
  rendering=at;
  try{
    const {Stage}=await import("/viewer.js");
    if(version!==at)return;
    const stages=$$(".render");
    for(const [i,host] of stages.entries()){
      if(at!==version)return;
      host.hidden=false;
      const v=new Stage(host,{view:camera});
      players[i]=v;
      await v.open(run.info,catalog.packs[run.info.id].sha);
      if(at!==version)return;
      v.draw(playingSide(run.sides[i]),true);
      host.hidden=camera==="diagram";
    }
  }catch(e){
    if(at!==version)return;
    view("diagram",false);
    $$("[data-angle]").forEach(b=>b.hidden=b.dataset.angle!=="diagram");
    players.forEach(x=>x?.dispose());players=[];
  }
}
function stop(){
  playing=false;cancelAnimationFrame(raf);
  if($("#play")){
    $("#play").innerHTML=icon("play")+"<span>"+t("Play","播放")+"</span>";
    $("#play").title=t("Play","播放");$("#play").setAttribute("aria-label",$("#play").title);
  }
}
function toggle(){
  if(!run||loading)return;
  if(playing){stop();return}
  if(frame>=last)seek(0);
  playing=true;
  $("#play").innerHTML=icon("pause")+"<span>"+t("Pause","暂停")+"</span>";
  $("#play").title=t("Pause","暂停");$("#play").setAttribute("aria-label",$("#play").title);
  const begin=performance.now(),previous=frame;
  function advance(now){
    if(!playing)return;
    const next=Math.min(last,previous+Math.floor((now-begin)*speed/40));
    if(next>frame){showFrame(next)}
    if(frame<last)raf=requestAnimationFrame(advance);else stop();
  }
  raf=requestAnimationFrame(advance);
}
function seek(n){stop();showFrame(Math.min(last,Math.max(0,n)))}
function showFrame(n){
  const back=n<frame;
  frame=n;
  $("#seek").value=n;
  $("#counter").textContent=`#${n} / ${last} · ${fmt(n*.04)} s`;
  $("#back").disabled=!n;$("#next").disabled=n>=last;
  if(isMusic())$$(".tone").forEach((b,j)=>b.classList.toggle("here",j===Math.floor((n-32)/run.case.step)));
  const outputs=$$(".readout"),layers=$$(".layer"),planes=$$(".plane"),traces=$$(".trace");
  for(const [i,s] of run.sides.entries()){
    const f=playingSide(s);
    if(players[i]&&camera!=="diagram")players[i].draw(f,back);
    if(!players[i]||camera==="diagram"||$$('.render')[i].hidden)diagram(planes[i],f,s,i);
    const phase=frame>f.f?t("Finished","已结束"):isMusic()?
      f.onsets?.length?t("Onset","触发起音"):f.f<32?t("Warm-up","热身"):t("Playing","演奏"):
      frame<run.focus?t("Approach","接近"):frame===run.focus?t("Decision","决定点"):L(s.decision.action);
    layers[i].innerHTML=`<span>#${f.f} · ${phase}</span>`;
    outputs[i].innerHTML=readout(s,f);
    traces[i].innerHTML=isMusic()?pianoTrace(s,f):cupTrace(s);
  }
  if($("#raw")?.open)raw();
}

const noteSet=a=>a?.flatMap((x,i)=>x?[notes[i]]:[]).join("+")||"—";
const heard=f=>f.onsets?.map(n=>notes[[72,74,76,77,79].indexOf(n)]).join("+")||"—";
function readout(s,f){
  const r=s.result;
  const ok=tag(r.ok?t("Passed","通过"):t("Failed","未通过"),r.ok?"ok":"bad");
  if(isMusic()){
    return `<div class="stats"><strong>F1 ${fmt(r.f1,4)}</strong> ${ok}<span>${t("Hits","命中")} <b>${r.tp}/16</b></span><span>${t("Extra","误音")} <b>${r.fp}</b></span></div>
    <p>${t("Request","请求")} <b>${noteSet(f.intent)}</b>　→　${t("Sent","下发")} <b>${noteSet(f.applied)}</b>　→　${t("Onset","起音")} <b>${heard(f)}</b></p>
    <p>${t("Mean onset error","平均起音误差")} ${fmt(r.timing,1)} ms　·　${t("Re-entry","重新合拍")} ${r.reentry==null?"—":r.reentry+" ms"}</p>`;
  }
  const d=s.decision;
  return `<div class="stats"><strong>${L(d.action)}</strong> ${ok}<span>${t("End","终止")} <b>#${r.end}</b></span><span>U <b>${fmt(r.utility,4)}</b></span></div>
  <p>${t("Wrist checks","复测")} <b>${r.checks}</b>　·　${t("Realignments","重新瞄准")} <b>${r.realigns}</b>　·　${t("Simulated","仿真时长")} <b>${fmt(r.seconds)} s</b></p>
  <p>${d.queried?t("State-JEPA evaluated","已运行 State-JEPA")+" · "+fmt(d.query_ms,3)+" ms":t("State-JEPA skipped","未运行 State-JEPA")}　·　${t("Decision","决策")} ${fmt(d.ms,3)} ms</p>`;
}
function pianoTrace(s,f){
  const k=f.input,src=f.source||"warmup",i=k?.current;
  const signal=k?`#${k.tick} → #${f.f}`:"—";
  const prob=notes.map((n,i)=>{
    const val=f.scores?.[i]??f.intent?.[i]??0;
    return `<div class="prob"><em style="height:${Math.min(100,Math.max(0,val*100))}%"></em><span>${n}5</span>
      <span>${f.scores?fmt(val,3):f.intent?.[i]??"—"}</span></div>`;
  }).join("");
  const ppo=s.method==="ppo",g=f.gate;
  const control=s.method==="clock"||s.method==="rule";
  const rule=control?(s.method==="clock"?t("Cancel at phase 2 or later.","第 2 帧偏移起取消补按。"):
    t("Cancel after a contact or if phase exceeds 2.","本格已触键或帧偏移大于 2 时取消补按。"))+
    (g?" "+t("Phase ","帧偏移 ")+g.phase+" → "+L(src):""):"";
  const choice=g?t(g.seen?"Contact seen":"No contact yet",g.seen?"本格已触键":"尚未触键")+" · "+t("P(release)","取消概率")+" "+fmt(g.release_probability,4)+" → "+L(f.source):
    src==="ppo_release"?t("An earlier PPO decision is still holding this key up.","本格前面的 PPO 决定仍在抑制重复按键。"):
    t("GRU-17 proposes presses. PPO only decides on a possible retry.","固定 GRU-17 提议按键，出现补按机会时 PPO 才会决定。");
  const logit=f.scores?(ppo||control?"GRU-17 · ":"")+t("Press scores","按键分数")+" ≥ "+fmt(s.threshold,2):t("Binary request","二值按键");
  return `<div class="row"><h3>${L(src)}</h3><span class="micro">${signal}　${f.ms==null?"":fmt(f.ms,3)+" ms"}</span></div>
    <p class="micro">${t("Target","目标音")} ${i==null?"—":notes[i]+"5"}　·　${logit}</p>
    <div class="mini">${prob}</div>
    <p class="micro">${control?esc(rule):ppo?esc(choice):src==="release_guard"?t("The GRU held the repeated key. The rule released it for the next beat.","GRU 请求继续按住重复琴键，规则在换拍前将它松开。"):s.muted?t("Physical feedback replaced by its training mean. The previous command is still known.","以训练均值替代物理反馈，保留上一拍的请求。"):src==="queue"?t("Taken from the last ACT chunk. No new network call.","取自上一次 ACT 动作块，本帧未重新推理。"):
      s.method==="score_gru"||s.method==="score"?t("Score and clock only. No physical feedback.","只读谱面和时钟，不读取物理反馈。"):
      s.model?t("The low-level PD controller still moves the fingers.","低层仍由 PD 控制器驱动手指。"):t("The controller selects presses without a learned policy.","规则控制器自行选择要按的键。")}</p>`;
}
function graph(d){
  if(!d.queried)return `<p class="micro">${t("No prediction call. No residuals to display.","没有调用预测器，本路没有误差曲线。")}</p>`;
  const vals=d.signals.map(s=>s.ratio),max=Math.max(1.2,...vals)*1.07,pt=v=>50-46*v/max;
  return `<svg class="signal" viewBox="0 0 380 54" preserveAspectRatio="none" role="img" aria-label="State-JEPA"><path d="M0 ${pt(1)}H380" stroke="#c37136" stroke-dasharray="5 3"/>
  <polyline fill="none" stroke="currentColor" stroke-width="2" points="${vals.map((v,j)=>j*380/(vals.length-1)+","+pt(v)).join(" ")}"/></svg>
  <p class="micro">${t("Frames 54–72 · peak error","第 54–72 帧 · 误差峰值")} <b>${fmt(d.ratio,3)}×</b> · ${t("dashed line at 1×","虚线为 1 倍阈值")}</p>`;
}
function cupTrace(s){
  const d=s.decision,o=d.output;
  return `<div class="row"><h3>${t("Final say","实际决策")} · ${L(d.source)}</h3><span class="micro">#72 → #73</span></div>
    <p class="micro">${o?.delta==null?t("Fixed rule","固定规则"):t("Predicted ΔU","预测 ΔU")+" <b>"+signed(o.delta)+"</b>"}　·　${t("Realized ΔU","实测 ΔU")} <b>${signed(run.label.delta)}</b></p>
    ${d.planner?`<p class="micro"><b>${esc(d.planner)}</b> · ${t("saved table","已存调度表")} #${d.slot+1} → ${L(d.reason)}<br>${t("Local","本地")} ${signed(d.cheap.delta)} · ${L(d.cheap.action)} → ${L(d.action)} · ${t("no API","无 API 调用")}</p>`:""}
    ${d.gain!=null?`<p class="micro">${t("Estimated gain of a JEPA query","调用 JEPA 预计收益")} ${signed(d.gain)}　·　${t("Price","价格")} ${fmt(d.fee,5)}　·　${esc(L(d.reason))}</p>`:""}
    ${graph(d)}`;
}
function diagram(canvas,f,s,i){
  const c=canvas.getContext("2d"),w=canvas.width=720,h=canvas.height=340;
  const hue=i?"#4758ad":"#00725b";
  c.fillStyle=i?"#eef0f7":"#e6f0ea";c.fillRect(0,0,w,h);
  c.strokeStyle="#b2c3bd55";c.lineWidth=1;
  for(let v=0;v<w;v+=30){c.beginPath();c.moveTo(v,0);c.lineTo(v,h);c.stroke()}
  for(let v=0;v<h;v+=30){c.beginPath();c.moveTo(0,v);c.lineTo(w,v);c.stroke()}
  function box(x,y,w,h,r,color){c.fillStyle=color;c.beginPath();c.roundRect(x,y,w,h,r);c.fill()}
  function circle(x,y,r,color){c.fillStyle=color;c.beginPath();c.arc(x,y,r,0,Math.PI*2);c.fill()}
  function label(x,y,msg,color="#28413e",font=18){c.fillStyle=color;c.textAlign="center";c.font="600 "+font+"px system-ui";c.fillText(msg,x,y)}
  if(isMusic()){
    box(85,91,550,200,14,"#223c39");
    for(let j=0;j<5;j++){
      const x=101+j*104,y=106,active=f.keys.includes(j+5);
      box(x,y,101,168,6,active?hue:"#fefef9");
      label(x+50,249,notes[j]+"5",active?"white":"#526965",23);
      if(f.intent?.[j])circle(x+50,69,12,f.applied[j]?hue:"#c85424");
      if(f.applied?.[j])box(x+31,184,38,10,5,active?"white":hue);
    }
    for(const j of [1,2,4])box(101+j*104-25,105,49,97,6,"#213334");
  }else{
    const center=run.observation.estimated_mm;
    const u=([x,y])=>[360-534*y,304-442*x];
    const cup=u(f.cup),hand=u(f.tip),a=u(center.map(v=>v/1000));
    c.setLineDash([6,5]);c.strokeStyle="#6f8282";c.lineWidth=2;
    c.beginPath();c.arc(...a,21,0,2*Math.PI);c.stroke();c.setLineDash([]);
    c.strokeStyle=hue;c.lineWidth=2.6;c.beginPath();
    for(const sample of s.frames.slice(0,f.f+1))c.lineTo(...u(sample.tip));
    c.stroke();
    circle(...cup,19,"#be5e21");circle(...cup,12,"#ffe5ba");
    for(const v of [-1,1])box(hand[0]-20,hand[1]+v*(9+232*f.gap)-4,40,8,4,hue);
    label(360,321,t("Top view   ·   cup height ","俯视图　·　杯高 ")+fmt(f.cup[2]*100,1)+" cm");
  }
}
function wrist(views=run.observation.wrist_rgb332,size=run.observation.size){
  $$(task==="study"?"#calls canvas":"#explain .cams canvas").forEach((canvas,i)=>{
    const raw=atob(views[i]),ctx=canvas.getContext("2d"),n=canvas.width=canvas.height=size;
    const image=ctx.createImageData(n,n);
    for(let j=0;j<raw.length;j++){
      const q=raw.charCodeAt(j);
      image.data.set([(q>>5)*255/7,((q>>2)&7)*255/7,(q&3)*85,255],4*j);
    }
    ctx.putImageData(image,0,0);
  });
}
function raw(){
  const values=run.sides.map(s=>{
    const {pose,...measurement}=playingSide(s);
    return {method:s.method,model:s.model,base:s.base_model,actor_seed:s.actor_seed,measurement,decision:s.decision,result:s.result};
  });
  const {wrist_rgb332,...sensors}=run.observation||{};
  $("#values").innerHTML=JSONview({fingerprint:run.fingerprint,settings:run.settings,
    observation:isMusic()?undefined:sensors,lanes:values});
}
function guidance(){
  const notes=t("Digits 0–4 are C5 through G5. Change a note in the strip or edit all 16 digits. The block affects both controllers equally. The timeline shows physical key contacts.",
    "0–4 对应 C5 到 G5。可以点上方每个格子换音，也可以改整段 16 位曲谱。两路都受相同阻塞。时间轴显示实际琴键触发。");
  const learn=isMusic()&&run.sides.some(s=>s.method==="ppo")?t(" The seed for PPO selects its actor. The GRU-17 base stays fixed. Drop +2 removes one command two control ticks after the scheduled press."," 种子控制 PPO 的权重，底层按键模型固定为 GRU-17。「丢帧 +2」在计划按键后两个控制步移除一次命令。"):"";
  const guide=stored?t("This file replays a completed run. Use the Python workbench for new simulations.","此文件回放一次已完成的实验。如需更改设置重新仿真，请启动 Python 工作台。"):
    t("Changing a policy runs a new pair. Play and scrubbing revisit the completed simulation.","切换策略会重新仿真两路。播放和拖动时间轴查看刚才完成的仿真。");
  const cup=t("The two wrist views predate the decision. An overhead depth sensor measured ","决定前的两张腕图已经有延迟。另一台俯视深度相机测得杯面位移 ")+
      fmt(run.observation?.displacement_mm,2)+t(" mm of cup drift. ΔU is the utility of rescanning minus reusing. A positive value favors a rescan. The Flash prior is recorded. Each scheduler starts with one available call. No network or Fast-RUA request.",
      " 毫米。ΔU 为复测效用减去沿用效用，正值支持复测。Flash 使用已存预案。每次调度从一次可用额度开始。此处不联网，也不调用 Fast-RUA。");
  const cams=isMusic()?"":`<div class="cams">${run.observation.wrist_age.map(age=>`<figure><canvas></canvas><figcaption>−${age*40} ms</figcaption></figure>`).join("")}</div>`;
  $("#explain").innerHTML=`<article class="paper"><div class="row"><h2>${t("Read the experiment","如何读这次实验")}</h2><code>${t("Paired","配对")} · ${run.fingerprint.slice(0,14)}</code></div>
   <div class="explain">${cams}<p>${isMusic()&&!stored?notes:isMusic()?t("One hand, five keys. Inspect the measured key onsets.","单手五键。查看实测起音。"):cup}${learn} ${guide}</p></div>
   <details id="raw"><summary>${t("Inspect model input, action source and outcome","研究模式 · 查看模型输入、动作来源和结局")}</summary><div id="values"></div></details>
   </article>`;
  if(!isMusic())wrist();
  $("#raw").ontoggle=raw;
}

let receiptIndex=-1;
function receipts(records){
  if(receiptIndex<0)receiptIndex=Math.max(0,records.findIndex(x=>x.diagnostic!==x.executed));
  const r=records[receiptIndex],ok=a=>r.actual[a]?t("success","成功"):t("failure","失败");
  const label=x=>"#"+x.layout+" · "+fmt(x.force)+" N";
  const yes=["reuse","inspect"].includes(r.verdict);
  const menu=pick("receipt",t("Trial","试次"),records.map((_,i)=>i),receiptIndex,k=>label(records[k]));
  const max=Math.max(r.deadline,r.received,r.locked)*1.04;
  const percent=n=>(100*n/max).toFixed(3)+"%";
  const answers=t("P(rescan) in each menu","两种菜单的复测偏好");
  const tagTime=n=>fmt(n,1)+" ms";
  const frames=r.ages.map(age=>`<figure><canvas></canvas><figcaption>−${age*40} ms</figcaption></figure>`).join("");
  const act=code=>L(code)+" · "+ok(code);
  const accepted=r.reason==="agreed";
  $("#calls").innerHTML=`<div class="row"><h2>${t("Follow one call","追踪一次咨询")}</h2>${tag(t("Recorded · always ask","实测记录 · 每次咨询"))}${menu}</div>
    <p class="micro">${t("The advisor sees the two wrist captures, their ages, an approach estimate and the peak from arrived JEPA predictions. Force and layout labels belong to the report.","模型只接收两张腕图、图龄、旧目标估计和已到达的 JEPA 误差峰值。布局和推力仅用于报告。")}</p>
    <div class="flight">
      <div class="cams">${frames}</div>
      <div class="rail">
        <div class="row"><strong>${t("JEPA at frame","JEPA 帧")} ${r.tick}　${fmt(r.peak,3)}×</strong>
        <span class="micro">${t("Time from observation","观测后经过")} · ms</span></div>
        <div class="race" style="--lock:${percent(r.deadline)};--sent:${percent(r.sent)};--arrive:${percent(r.received)}"></div>
        <div class="events"><span>${t("Sent","发出")} <b>${tagTime(r.sent)}</b></span><span>${t("Cutoff","截止")} <b>${tagTime(r.deadline)}</b></span><span>${t("Locked","锁定动作")} <b>${tagTime(r.locked)}</b></span><span>${t("Reply","答复")} <b>${tagTime(r.received)}</b></span></div>
      </div>
    </div>
    <div class="ballots"><section><h3>${t("Local value at frame 72","第 72 帧本地价值")}</h3>
      <p>${t("Predicted ΔU","预测 ΔU")} ${signed(r.estimated)} · ${L(r.local)}</p>
      <div class="micro">${t("Measured ΔU across both branches","两条物理分支的实测 ΔU")} ${signed(r.delta)}</div></section>
    <section><h3>${t("Fast-RUA reply","Fast-RUA 答复")} · ${L(r.verdict)}</h3>
      <p>${answers}　${r.votes.map(x=>fmt(100*x,1)+"%").join(" / ")}</p>
      <div class="micro">${t("Menu probabilities do not predict grasp success.","选项偏好不能当成抓取成功率。")}</div></section>
    <section><h3>${t("Executed","实际执行")} · ${act(r.executed)}</h3>
      <p>${accepted?t("RUA agreed in time","双序及时达成一致"):L(r.reason)}</p>
      <div class="micro">${t("Adaptive arm","自适应组")} · ${L(r.adaptive)} · ${t("Expected gain","预计收益")} ${signed(r.adaptive_gain)}</div></section></div>
    <div class="what"><label for="allow">${t("Try another deadline · hypothetical","假设改变截止时间")} <output id="deadline"></output></label>
       <input type="range" id="allow" min="0" max="${Math.ceil(max)}" value="${r.deadline}" step="1">
       <button type="button" class="ctrl" id="late">${t("Wait for reply","等到答复")}</button><button type="button" class="ctrl" id="original">${t("Restore","恢复")}</button>
    </div><p class="micro" id="whatif" aria-live="polite"></p>
    <details><summary>${t("Evidence and model fingerprints","观测与模型摘要")}</summary>${JSONview({evidence:r.input_sha256,model:r.model_sha256})}</details>`;
  wrist(r.views,r.size);
  $("#receipt").onchange=e=>{receiptIndex=+e.target.value;receipts(records)};
  const probe=$("#allow");
  probe.oninput=()=>{
    const due=+probe.value;
    const could=yes&&r.received<=due;
    $("#deadline").textContent=due+" ms";
    $("#whatif").textContent=t("Using the saved reply and the same two physical outcomes, the hypothetical choice is ","只用已存答复与两条实测物理轨迹推算，假设选择为 ")+act(could?r.verdict:r.local)+" · "+
      (could?t("advisor","咨询结果"):t("local action","本地建议"))+" · "+t("No new inference or simulation.","未重新推理或仿真。");
  };
  $("#late").onclick=()=>{probe.value=Math.ceil(r.received);probe.oninput()};
  $("#original").onclick=()=>{probe.value=r.deadline;probe.oninput()};
  probe.oninput();
}

function lessonLink(key){
  const name=catalog.lessons?.[key];
  const map={
    jepa:t("Compare four frames with one repeated frame","比较四帧视频和重复的单帧"),
    forecast:t("Predict the next 480 ms before revealing the outcome","亲手预测 480 毫秒后的杯面位置"),
    vla_inputs:t("Remove a camera or change the instruction","遮住一台相机或换一条指令"),
    rua_lab:t("Reverse the two choices and inspect both ballots","调换选项，查看两轮投票"),
    vla:t("Scrub through the first different command","逐步查看首条不同的指令"),
    piano_rl:t("Trace the retry decision","查看 PPO 是否允许补按"),
    amma:t("Try an adaptive decision","试一例按需调度"),
    planner:t("Compare the selected plan with local control","用入选计划对比本地控制"),
    rua_cal:t("Inspect the threshold and compare rescan decisions","检查阈值与复测决策"),
    pi:t("Compare two checkpoints or mask a camera","对照两套权重，或遮挡相机"),
  };
  let url=name?name+"?lang="+lang:"";
  if(key==="rua_cal"&&!url&&catalog.lessons.rua_lab){
    url=catalog.lessons.rua_lab+"?lang="+lang;
    map.rua_cal=t("Revisit the original ballots","回看首轮投票");
  }
  if(key==="piano_rl"&&catalog.examples.dropped)url="#piano/dropped";
  if(key==="amma"&&catalog.examples.gate)url="#panda/gate";
  if(key==="planner"&&catalog.examples.planned)url="#panda/planned";
  if(!url)return "";
  const link=(to,label)=>`<a href="${esc(to)}">${label} →</a>`;
  let extra="";
  if(key==="vla_inputs")extra=link(url+"&case=libero_spatial-0-r4&t=30&v=wrist_black&axis=7&step=10",t("Hide wrist view","遮住腕部相机"));
  if(key==="vla"){
    extra=link(url+"&case=libero_object-0-r0&k=25&t=10",t("Object · k25 wins","物品 · k25 获胜"))+
          link(url+"&case=libero_goal-0-r1&k=25&t=10",t("Goal · k25 loses","目标 · k25 失败"));
  }
  if(["vla","vla_inputs"].includes(key)&&catalog.live_vla)extra+=link("live-vla.html?lang="+lang,t("Live CPU probe","CPU 现场推理"));
  if(key==="piano_rl"&&name&&url.startsWith("#"))extra+=link(name+"?lang="+lang,t("Explore recorded contacts","查看触键实录"));
  return `<div class="lesson">${link(url,map[key])}${extra}<span>${url.startsWith("#")&&!stored?t("New CPU simulation","现场 CPU 仿真"):t("Interactive replay","交互回放")}</span></div>`;
}
function linkToFile(name,label){
  const item=catalog.packages?.[name];
  if(!item)return "";
  const size=item.bytes<1024**2?Math.ceil(item.bytes/1024)+" KiB":fmt(item.bytes/1024**2,1)+" MiB";
  return `<a href="/packages/${esc(name)}" download title="SHA-256 · ${esc(item.sha256)}">${esc(label)} ↓ <small>${size}</small></a>`;
}
function downloads(){
  const p=catalog.packages,box=$("#downloads");
  box.hidden=!p||!Object.keys(p).length;
  if(box.hidden)return;
  const code=t("Code","源码"),data=t("Evidence","实测证据");
  const sets=order.filter(k=>p[k+"-source.zip"]);
  const groups=catalog.study?.groups||{};
  box.innerHTML=`<h2>${t("Take the lab with you","带走这组实验")}</h2>
   <p>${t("Unpack one evidence ZIP and open OPEN.html to explore the recorded study. For a numerical check, unpack the matching source into the same folder and follow START.md. Fresh runs need separate models and assets.","单独解压一份实测证据，打开 OPEN.html 即可探索实验记录。需要复算时，将配套源码解压到同一目录，按照 START.md 操作。重新运行需另备模型和仿真资产。")}</p>
   <div class="lesson">${linkToFile("EasyEmbodied-Lab-demos.zip",t("Offline demos","离线演示"))}${linkToFile("EasyEmbodied-Lab-policies.zip",t("CPU policies","CPU 策略"))}</div>
   ${sets.map(k=>`<div class="archive"><b>${esc(groups[k]?t(...groups[k].title):k)}</b>${linkToFile(k+"-source.zip",code)}${linkToFile(k+"-evidence.zip",data)}</div>`).join("")}
   <p class="micro">${t("Local evaluation copies. Original code MIT, original lessons and illustrations CC BY 4.0. No separate reuse grant for recorded observations, model outputs or weights. See the package notes for upstream terms.","本地评测副本。原创代码采用 MIT，原创教材和图例采用 CC BY 4.0。观测实录、模型输出和权重不另授复用许可。上游条款见包内说明。")}</p>
   <details><summary>SHA-256</summary><pre>${Object.keys(p).sort().map(k=>esc(p[k].sha256+"  "+k)).join("\n")}</pre></details>`;
}
// Compare only columns explicitly identified as the same metric across rows.
// A pair such as "120 / 58" denotes successes and checks, not a fraction.
const choicesByStudy=new Map();
function plotStudy(card,spec,local){
  const target=$("#study-chart");
  const columns=spec.columns;
  const state=choicesByStudy.get(tab)||{column:columns[0],ref:spec.reference};
  choicesByStudy.set(tab,state);
  const number=v=>{
    if(typeof v==="number")return v;
    if(typeof v!=="string")return null;
    if(/^\d+\/[1-9]\d*$/.test(v)){
      const [n,d]=v.split("/").map(Number);return n/d;
    }
    if(/^\d+(\.\d+)?%$/.test(v))return parseFloat(v)/100;
    return /^\d+(\.\d+)?$/.test(v)?Number(v):null;
  };
  const redraw=()=>{
    const values=card.rows.map(r=>number(r[state.column]));
    const ratio=card.rows.some(r=>/[%/]/.test(String(r[state.column])));
    const extent=ratio?1:Math.max(...values,0)||1;
    if(values[state.ref]==null)state.ref=values.findIndex(x=>x!=null);
    const base=values[state.ref];
    const difference=v=>{
      if(v==null)return "—";
      const n=(v-base)*(ratio?100:1);
      const amount=Number(n.toFixed(ratio?2:6));
      return (amount>0?"+":"")+amount+(ratio?t(" pp"," 个百分点"):"");
    };
    $("#chart-label").textContent=t("Difference from ","与基准的差值 · ")+
      (Array.isArray(card.rows[state.ref][0])?t(...card.rows[state.ref][0]):card.rows[state.ref][0]);
    $("#chart-bars").innerHTML=card.rows.map((row,i)=>{
      const value=values[i],width=100*(value??0)/extent;
      return `<button type="button" class="stat-line" aria-pressed="${state.ref===i}" ${value==null?"disabled":""}>
        <span>${local(row[0])}</span><i aria-hidden="true"><b style="width:${width}%"></b></i>
        <strong>${local(row[state.column])}</strong>
        <small>${state.ref===i?t("Reference","基准"):difference(value)}</small></button>`;
    }).join("");
    $$("#chart-bars button").forEach((b,i)=>b.onclick=()=>{
      state.ref=i;redraw();$$("#chart-bars button")[i].focus({preventScroll:true});
    });
  };
  target.innerHTML=`<div class="row"><h2>${local(card.title)}</h2>
    <label>${t("Metric","指标")} <select id="metric">${opts(columns,state.column,k=>local(card.columns[k]))}</select></label></div>
    <p>${local(card.note)}</p><div class="row chart-legend"><span>${local(card.columns[0])}</span>
    <span id="chart-label" aria-live="polite"></span></div><div id="chart-bars"></div>
    <p class="micro">${local(card.caption)}</p>
    <p class="micro">${t("Differences use the displayed values. Rates are compared in percentage points (pp).",
      "差值用表中显示的数值计算。比例差用百分点表示。")}</p>`;
  $("#metric").onchange=e=>{state.column=Number(e.target.value);redraw()};
  redraw();
}
function study(){
  const groups=catalog.study.groups;
  const local=val=>esc(Array.isArray(val)?t(...val):val);
  const keys=order.filter(k=>Object.hasOwn(groups,k));
  if(!tab||!Object.hasOwn(groups,tab))tab=catalog.study.charts&&keys.includes("vla_inputs")?"vla_inputs":keys[0];
  const group=groups[tab];
  const chart=catalog.study.charts?.[tab];
  $("#study").innerHTML=`<div class="segments">${keys.map(k=>
    `<button data-grp="${esc(k)}" aria-pressed="${k===tab}" class="${k===tab?"on":""}">${k==="rua"?t("AMMA · RUA timing","AMMA · RUA 限时"):local(groups[k].title)}</button>`).join("")}</div>`+
    lessonLink(tab)+
    (chart?'<article class="paper" id="study-chart"></article>':"")+
    (group.records?.length?'<article class="paper" id="calls"></article>':"")+
    group.cards.map(card=>`<article class="paper"><div class="row"><h2>${local(card.title)}</h2>${tag(t("Recorded","实测记录"))}</div>
      <p>${local(card.note)}</p>
      <div class="table" role="region" tabindex="0" aria-label="${local(card.title)}"><table><thead><tr>${card.columns.map(x=>`<th scope="col">${local(x)}</th>`).join("")}</tr></thead>
      <tbody>${card.rows.map(row=>`<tr>${row.map(cell=>`<td>${local(cell)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>
      ${card.caption?`<p class="micro">${local(card.caption)}</p>`:""}</article>`).join("");
  if(chart)plotStudy(group.cards[chart.table],chart,local);
  if(catalog.packages?.[tab+"-source.zip"]){
    const link=document.createElement("button");link.className="ctrl";
    link.textContent=t("Get code & data ↓","源码与证据 ↓");
    link.onclick=()=>$("#downloads").scrollIntoView();
    ($("#study .lesson")||$("#study .segments")).append(link);
  }
  if(group.records?.length)receipts(group.records);
  $$("#study .table").forEach(el=>{
    const info=document.createElement("span");info.className="scrollnote";
    info.textContent=t("Scroll sideways for all columns →","横向滑动查看全部列 →");
    el.after(info);
    info.hidden=el.scrollWidth<=el.clientWidth+1;
  });
  $$("[data-grp]").forEach(b=>b.onclick=()=>{
    tab=b.dataset.grp;
    const url=new URL(location.href);url.hash="study/"+tab;history.replaceState({},"",url);
    study();$("#study [data-grp].on").focus({preventScroll:true});
  });
}
$("#lang").onclick=()=>{
  lang=lang==="zh"?"en":"zh";
  const url=new URL(location.href);
  url.searchParams.set("lang",lang);
  if(location.protocol!=="file:")history.replaceState({},"",url);
  if(!catalog)return;
  if(task==="study"){heading();study();return}
  if(!run||loading){mount();return}
  stop();heading();fields();busy(false);display();
};
window.addEventListener("resize",()=>{
  if(task==="study")$$("#study .table").forEach(el=>{
    if(el.nextElementSibling?.classList.contains("scrollnote"))el.nextElementSibling.hidden=el.scrollWidth<=el.clientWidth+1;
  });
});
window.addEventListener("keydown",e=>{
  if(loading||task==="study"||!run||e.altKey||e.ctrlKey||e.metaKey||e.target.closest("input,select,button,summary,a"))return;
  if(e.key===" "){e.preventDefault();toggle()}
  if(e.key==="ArrowRight"){e.preventDefault();seek(frame+1)}
  if(e.key==="ArrowLeft"){e.preventDefault();seek(frame-1)}
});
try{
  catalog=stored?.catalog||await (await fetch("/api/catalog")).json();
  window.addEventListener("hashchange",mount);mount();
}catch(e){alertText(t("Experiment data is unavailable.","无法读取实验数据。")+" "+e.message)}
