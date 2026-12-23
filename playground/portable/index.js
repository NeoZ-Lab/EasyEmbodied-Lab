const personal=!!menu.mine;
const groups={go2:"四足",g1:"人形",arm:"机械臂",home:"家务",piano:"钢琴",fork:"抓取"};
const soundFile=$("#movie").textContent;
$("#movie").remove();
const fmt=k=>{
  const cent=k*4;
  const pad=t=>String(Math.floor(t)).padStart(2,"0");
  return pad(cent/6000)+":"+pad(cent%6000/100)+"."+pad(cent%100);
};
const btn=(label,click,cls)=>{
  const b=document.createElement("button");
  b.textContent=label;b.onclick=click;b.className=cls||"";
  return b;
};
let Stage,Sketch,audio,replay,views=[],side="ab",angle="wide",playing=false,cursor=0;
let current="",loading=0,lite=false,stamp=0,units=0,speed=1,raf=0,listen=1;
const elements=["a","b"].map((key,j)=>{
  const el=$("#"+key);
  el.innerHTML='<header><strong>'+key.toUpperCase()+'</strong><h2></h2><time></time></header>'+
    '<div class="method" hidden><span></span><b></b></div><div class="port"><div class="surface"></div><span class="stamp"></span></div>'+
    '<div class="data">'+Array.from({length:4},()=>'<div><span></span><b></b></div>').join("")+'</div><footer></footer>';
  return {el,host:el.querySelector(".surface"),title:el.querySelector("h2"),t:el.querySelector("time"),stamp:el.querySelector(".stamp"),
          method:el.querySelector(".method"),value:el.querySelector(".method b"),
          foot:el.querySelector("footer"),items:[...el.querySelectorAll(".data>div")]};
});
const decisions={
  turn:"测距决定是否改道，控制器执行转向。",
  route:"控制器先按测距选路，抵达后再检查按钮行程。",
  steps:"站位修正由接触情况决定，Flash 只预选了导航方案。",
  button:"控制器根据接触和行程决定是否再按，Flash 只预选了导航方案。",
  stale:"A 采用最后一次测距，B 使用 Go2 数据学到的时效阈值。",
  ware:"局部测距更新地图后，A* 重新计算路线。",
  aisle:"局部测距更新地图后，A* 重新计算路线。",
  dock:"松手时机取决于预计时间或实测车速。",
  dash:"控制器根据闸门高度或锁存开关决定何时离开踏板。",
  signal:"控制器判断过门信号是否仍然有效。",
  handover:"控制器根据开关状态或及时的过门信号放行。",
  supper:"夹具读数和门的行程决定是否补做。",
  restore:"控制器分别检查杯子和柜门，决定需要修复的目标。",
  right:"两路均由本地技能执行，差别是是否先为转腕腾出空间。",
  cups:"复查后的杯位由测距确定。这里没有使用模型投票。",
  pinch:"夹持接触决定是否需要重新定位和夹取。",
  latch:"柜门行程决定是否需要补关。",
  spring:"控制器读取撤手后行程，决定是否再次接触。",
  layout:"本地视觉定位机构，控制器检查撤手后行程。",
  stroke:"B 将实际行程与目标比较，使用从抽屉数据学到的阈值。",
  keycap:"两路都使用抽屉阈值，区别是按全行程还是触发目标归一化。",
  cabinet:"B 用近期预测偏差复测杯位，关门后按行程复查。",
  reopen:"B 取杯前参考预测误差，决定是否补关门的是门的行程。",
  advice:"A 采纳 Fast-RUA 两种顺序的一致建议。B 仅用 JEPA 阈值决定是否复测。",
  octaves:"换位和击键由本地乐谱控制器执行。",
  tempo:"本地控制器按拍点判断是否跳过迟到的音。",
  keys:"B 检查预测报警和节拍窗口，两者都满足才允许补弹。",
  notes:"B 检查预测报警和节拍窗口，两者都满足才允许补弹。"
};
function displayVotes(m){
  const host=$("#votes");
  const names={hold:"交还",long:"再闭爪",retry:"重抓",reuse:"沿用",inspect:"复测"};
  const table=document.createElement("table");
  const head=table.createTHead().insertRow();
  for(const title of ["Fast-RUA",...m.actions.map(k=>names[k]),"建议"]){
    const th=document.createElement("th");th.textContent=title;th.scope="col";head.append(th);
  }
  const body=table.createTBody();
  for(const r of m.original?[m.original,...m.rows]:m.rows){
    const tr=body.insertRow();
    const th=document.createElement("th");th.textContent=r.label;th.scope="row";tr.append(th);
    for(const action of m.actions){
      const cell=tr.insertCell();
      if(action===r.choice)cell.className="best";
      cell.textContent=(r.scores[action]*100).toFixed(1)+"%";
    }
    tr.insertCell().textContent=names[r.choice];
  }
  const about=document.createElement("p"),goTo=document.createElement("button");
  about.textContent=m.original?"原始反馈使用新画面和指间距。P2、P3 使用另一套固定菜单，P3 额外加入五步预测误差。重抓分支可在离线闯关中播放。":
    "这里的分数表示对动作的偏好。19 帧内预测偏差峰值达到显示上限，A 沿用旧杯位，B 重新测量。";
  const meta=document.createElement("p");meta.className="proof";
  meta.textContent=m.id+" · "+m.digest.slice(0,12)+" · "+(m.original?"JEPA RMSE "+m.rmse.toFixed(4):"JEPA ≥ "+m.ratio.toFixed(2)+" × 阈值");
  goTo.className="btn sm tinted";
  goTo.textContent=m.original?"重看第 85 步":"对照两种建议";
  goTo.onclick=()=>{
    if(m.original){const video=$("#fork video");video.pause();video.currentTime=m.frame/20}
    else{channels("ab");seek(m.frame)}
    $(m.original?"#fork":"#views").scrollIntoView({block:"nearest"});
  };
  host.append(table,about,meta,goTo);
}
function showModels(key){
  const panel=$("#modelInfo"), m=menu.advice?.models?.[key];
  panel.hidden=$("#seeModels").hidden=personal;
  if(personal)return;
  panel.open=false;
  $("#votes").replaceChildren();
  if(key==="fork"){
    $("#modelTitle").textContent="Flash 预案 · Fast-RUA 选技能 · π₀.₅-JEPA 继续";
    $("#plan").textContent="Flash 离线选中先闭爪、再看反馈。三路分别在第 80、85、90 步交还。";
    $("#roles").textContent="第 85 步，Fast-RUA 在原始菜单中建议再闭爪 5 步。随后由 π₀.₅-JEPA 继续操作。";
  }else{
    const policies=replay.config.modes;
    const used=policies.map((p,i)=>["flash","rua"].includes(p)&&replay.detail[i]?.proposal?.source==="flash");
    const selected=used.indexOf(true);
    const plan=replay.detail[selected]?.proposal;
    const gate=["advice","cabinet","reopen","keys","notes"].includes(key);
    elements.forEach((e,j)=>{
      e.method.hidden=false;
      const p=policies[j];
      e.method.querySelector("span").textContent=p==="rua"?"Flash 预案 · JEPA + Fast-RUA":
        !used[j]?"本地控制 · JEPA 仅监测":
        gate?"Flash 预案 · JEPA 参与决策":"Flash 预案 · JEPA 仅监测";
    });
    $("#modelTitle").textContent=key==="advice"?"JEPA × Fast-RUA · 对照两种建议":gate?
      "本地控制器执行 · Fast-RUA 未参与":"本地控制器决定动作 · Fast-RUA 未参与";
    $("#plan").textContent=plan?"Flash 离线预案 · "+plan.probe+" · "+plan.id:"两路均未使用 Flash 预案。JEPA 仅记录偏差。";
    $("#roles").textContent=decisions[key]||"";
  }
  $("#modelHint").textContent=m?"查看实测分数":"展开看依据";
  if(m)displayVotes(m);
}
function dispose(){
  for(const v of views)v.dispose();
  views=[];
}
function setAngle(key,animate=true){
  angle=key;
  for(const v of views)v.view(angle,animate);
  for(const b of $$("#camera button"))b.classList.toggle("active",b.dataset.angle===angle);
}
function channels(choice){
  side=choice;
  for(const b of $$("[data-side]"))b.classList.toggle("active",b.dataset.side===side);
  $("#views").classList.toggle("single",side!=="ab");
  $("#a").hidden=side==="b";$("#b").hidden=side==="a";
  if(replay&&listen>=0&&side!=="ab"){$("#ear").value=side==="a"?"0":"1";listen=Number($("#ear").value);audio?.off()}
  if(replay)requestAnimationFrame(()=>{if(replay){paint(cursor,true);setAngle(angle,false)}});
}
function tick(t){
  if(!playing)return;
  const dt=Math.min(200,t-stamp);
  stamp=t;
  units+=dt*speed;
  const step=Math.floor(units/40);
  if(step>0){
    units-=step*40;
    const f=Math.min(cursor+step,replay.last);
    if(listen>=0&&replay.config.scene==="piano"){
      for(let i=cursor+1;i<=f;i++){
        const s=replay.frames[listen][i];
        for(const [note,on] of s?.events||[])audio.hit(note,on);
      }
    }
    paint(f);
  }
  if(cursor>=replay.last)stop();else raf=requestAnimationFrame(tick);
}
function stop(){
  playing=false;
  cancelAnimationFrame(raf);
  audio?.off();
  if(replay)$("#play").textContent=cursor===replay.last?"重新播放":cursor?"继续":"开始";
  $("#fork video").pause();
}
function start(){
  if(playing||!replay)return;
  if(cursor>=replay.last)paint(0,true);
  if(listen>=0&&replay.config.scene==="piano")audio.unlock();
  $("#play").textContent="暂停";
  playing=true;
  stamp=performance.now();units=0;
  raf=requestAnimationFrame(tick);
}
function paint(frame,reset=false){
  if(!replay)return;
  cursor=Math.max(0,Math.min(replay.last,frame));
  $("#current").textContent=fmt(cursor+(replay.offset||0));
  const seek=$("#seek");
  seek.value=cursor;
  seek.style.setProperty("--val",100*cursor/replay.last+"%");
  $("#prev").disabled=cursor===0;
  $("#next").disabled=cursor===replay.last;
  elements.forEach((e,j)=>{
    const stream=replay.frames[j];
    if(!stream)return;
    const s=stream[Math.min(cursor,stream.length-1)];
    if(!e.el.hidden){
      views[j]?.draw(s,reset);
      if(reset)views[j]?.view(angle,false);
    }
    e.t.textContent=fmt(s.f);
    if(!personal){
      const f=s.forecast;
      const ratio=f?.score!=null&&f.threshold>0?f.score/f.threshold:null;
      e.value.textContent=ratio==null?"等待预测":ratio.toFixed(2)+" × 阈值";
      e.value.classList.toggle("high",ratio>1);
      e.value.title=ratio==null?"等待预测":"偏差 "+f.score+" / 阈值 "+f.threshold;
    }
    e.stamp.className="stamp "+s.result;
    e.stamp.textContent=s.label;
    const note=personal?s.note:s.note.includes("接管")?"对照回放，点下方时间标签查看关键动作":s.note.replace("路线已封闭，切换到反馈策略再试","路线封闭，机器人在隔离栏前停下");
    e.foot.textContent=s.result||!s.event?note:note?s.event+"　·　"+note:s.event;
    e.foot.title=e.foot.textContent;
    e.items.forEach((el,i)=>{
      const [k,value,u]=s.metrics[i];
      el.firstChild.textContent=k;
      el.lastChild.textContent=value+(value==="—"||!u?"":" "+u);
    });
  });
  if(!playing)$("#play").textContent=cursor===replay.last?"重新播放":cursor?"继续":"开始";
}
function seek(f){
  if(!replay)return;
  stop();
  paint(f,true);
}
async function build(useLite=false){
  const epoch=loading,info=replay.detail;
  stop();dispose();
  lite=useLite;
  $("#lite").disabled=true;
  if(!lite){
    try{
      for(const el of elements.slice(0,info.length))views.push(new Stage(el.host,{view:angle,packReader:id=>uncompress(id+"/pack")}));
      await Promise.all(views.map((v,j)=>v.open(info[j],info[j].geometry||info[j].id)));
    }catch(e){
      if(epoch!==loading)return;
      console.warn("WebGL unavailable",e);
      $("#status").textContent="当前浏览器无法打开三维画面，已使用二维俯视图。";
      return build(true);
    }
  }else views=elements.slice(0,info.length).map((e,j)=>new Sketch(e.host,info[j]));
  if(epoch!==loading)return;
  $("#lite").disabled=false;
  $("#lite").textContent=lite?"三维":"二维";
  $("#camera").hidden=lite;
  $("#guide").textContent=(lite?"":"拖动旋转 · 滚轮缩放 · ")+"空格播放 · 左右逐帧";
  paint(cursor,true);setAngle(angle,false);
}

async function load(key){
  const epoch=++loading;
  stop();dispose();replay=null;
  $("#fork video").pause();
  $("#status").textContent="";
  $("#desk").hidden=true;$("#fork").hidden=key!=="fork";$("#modelInfo").hidden=true;
  const scene=key==="fork"?"fork":menu[key].scene;
  current=key;cursor=0;
  $("#cases").value=key;
  for(const b of $$("#tabs button"))b.classList.toggle("active",b.dataset.scene===scene);
  if(scene==="fork"){
    $("#title").textContent="LIBERO · 抓取分叉";
    $("#hint").textContent="初态 37。三路同步录像，第 80 步和第 85 步是两个决策点。";
    const video=$("#fork video");
    if(!video.src)video.src=$("#save").href=file(unpack(soundFile),"video/mp4");
    video.currentTime=0;
    showModels(key);
    return;
  }
  const data=await uncompress(key).json();
  if(epoch!==loading)return;
  replay=data;
  const c=data.config,walk=scene==="g1"||scene==="go2";
  $("#title").textContent=c.title;
  const offlinePrompt={
    advice:"同一杯位，观察两种顺序的模型建议与 JEPA 阈值如何改变选择。",
    aisle:"人形沿同一条仓库路线前进。比较沿用旧地图和加入新测距的结果。",
    keycap:"按键总行程是 22 mm，触发只需 13 mm。比较两种归一化方式。"
  };
  $("#hint").textContent=offlinePrompt[key]||c.prompt;
  const angles=walk?{follow:"跟随",wide:"全景",top:"俯视"}:scene==="piano"?{wide:"双手",top:"俯视",fullbody:"全身"}:{wide:"全景",follow:"跟随",close:"近景",top:"俯视"};
  if(walk)angles.driver="第一视角";
  if(data.detail[0].geometry==="kitchen")angles.close="手部";
  angle=Object.hasOwn(angles,data.angle)?data.angle:data.detail[0].geometry==="relay"?"wide":Object.keys(angles)[0];
  if(personal){
    document.title=c.title+" · EasyEmbodied Lab 回放";
    if(data.detail.length===1){
      $("#channels").hidden=true;
      $("#a header strong").hidden=true;
      $("#ear option[value='1']").remove();
      $("#ear option[value='0']").textContent="听演奏";
      channels("a");
    }
  }
  $("#camera").replaceChildren();
  for(const [k,label] of Object.entries(angles)){
    const b=btn(label,()=>setAngle(k));b.dataset.angle=k;$("#camera").append(b);
  }
  $("#ear").hidden=scene!=="piano";
  elements.forEach((e,j)=>e.title.textContent=c.labels[j]);
  $("#end").textContent=fmt(replay.last+(replay.offset||0));
  $("#seek").max=replay.last;
  $("#cue").replaceChildren();
  for(const [i,tag] of [...replay.anchors,[replay.last,personal?"片尾":"结果"]]){
    const b=btn(tag,()=>{seek(i);if(!lite&&data.detail[0].geometry==="kitchen")setAngle(i<1294?"close":"follow",false)},"btn sm"+(i===replay.last?" tinted":""));
    b.title=fmt(i+(replay.offset||0));
    $("#cue").append(b);
  }
  $("#sync").textContent="初态 "+c.seed+"　·　"+(replay.diff!=null?"显示姿态从第 "+replay.diff+" 帧开始不同":"两侧显示姿态始终相同")+"　·　25 帧 / 秒";
  if(personal){
    $("#sync").textContent="初态 "+c.seed+"　·　25 帧 / 秒　·　"+(data.detail.length===1?
      "本地回放，保留运行时的物理动作":replay.diff!=null?"保留片段从第 "+replay.diff+" 帧开始姿态不同":"两侧显示姿态始终相同");
  }
  showModels(key);
  $("#desk").hidden=false;
  await build(lite);
}
function fail(e){
  $("#status").textContent=e.message||"无法读取该组轨迹";
  console.error(e);
}
function go(key){load(key).catch(fail)}
if(personal){
  $("#cases").hidden=true;
  $("#tabs").hidden=true;
  $(".logo span").textContent="我的回放";
  $("#modalBody").querySelectorAll(":scope > h3, :scope > p").forEach(el=>el.remove());
  const explanation=document.createElement("p");
  explanation.textContent="这份文件来自你运行的仿真。拖动画面可以旋转视角，滚轮缩放。空格播放或暂停，左右键逐帧。时间沿用原回合，拖动下方时间线可跳到保留的任意一帧。钢琴会按真实触键事件合成声音。这个文件完全离线，要从存档接管或运行新任务，请打开服务器上的实验室。";
  $("#modalBody").prepend(explanation);
}
for(const [scene,title] of Object.entries(personal?{}:groups)){
  const name=Object.keys(menu).find(k=>menu[k].scene===scene)||"fork";
  const b=btn(title,()=>go(name));
  b.dataset.scene=scene;
  $("#tabs").append(b);
}
for(const [k,v] of Object.entries({...menu,fork:{title:"LIBERO · 抓取分叉"}})){
  const op=document.createElement("option");op.value=k;op.textContent=v.title;$("#cases").append(op);
}
$("#cases").onchange=e=>go(e.target.value);
$("#help").onclick=()=>{stop();$("dialog").showModal()};
$("#modelInfo").ontoggle=()=>$("#seeModels").setAttribute("aria-expanded",$("#modelInfo").open);
$("#seeModels").onclick=()=>{
  stop();
  const panel=$("#modelInfo");
  panel.open=!panel.open;
  if(panel.open){
    panel.querySelector("summary").focus({preventScroll:true});
    panel.scrollIntoView({block:"nearest"});
  }
};
$("#close").onclick=()=>$("dialog").close();
$("#ear").onchange=e=>{listen=Number(e.target.value);audio.off();audio.set(listen>=0)};
$("#play").onclick=()=>playing?stop():start();
$("#prev").onclick=()=>seek(cursor-1);
$("#next").onclick=()=>seek(cursor+1);
$("#speed").onchange=e=>speed=parseFloat(e.target.value);
$("#seek").oninput=e=>seek(Number(e.target.value));
$("#seek").onchange=()=>$("#seek").blur();
$("#lite").onclick=()=>build(!lite).catch(fail);
for(const b of $$("[data-side]"))b.onclick=()=>channels(b.dataset.side);
for(const b of $$("[data-t]"))b.onclick=()=>{const v=$("video");v.pause();v.currentTime=Number(b.dataset.t)};
window.onkeydown=e=>{
  if(!replay||e.altKey||e.ctrlKey||e.metaKey||$("dialog").open||/SELECT|INPUT/.test(e.target.tagName)||
     e.key===" "&&/BUTTON|SUMMARY/.test(e.target.tagName))return;
  if(e.key===" "&&!e.repeat)playing?stop():start();
  else if(e.key==="ArrowRight")seek(cursor+1);
  else if(e.key==="ArrowLeft")seek(cursor-1);
  else return;
  e.preventDefault();
};
document.addEventListener("visibilitychange",()=>{if(document.hidden)stop()});
try{
  const m=await modules();
  Stage=m.Stage;Sketch=m.Schematic;audio=new m.Audio();
  if(!audio.enabled)$("#ear").value=String(listen=-1);
  await load(personal?"mine":"turn");
}catch(e){fail(e)}
