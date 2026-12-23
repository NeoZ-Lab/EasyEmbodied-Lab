// The file contains the complete branches. Each chapter opens at the common decision frame.
const keys=Object.keys(menu), cleared=new Set(), records=new Map(), clips=new Map();
const video=$("video"), slider=$("#seq");
let binding,audio,view,angle,card,entry,name,active,selected,first,pivot,last,cursor;
let lite=false,serial=0,anim=0,playing=false,stamp=0,balance=0,limit=0,ready=false;
const isVideo=()=>entry?.scene==="fork";
const isPiano=()=>entry?.scene==="piano";
const rate=()=>Number($("#speed").value);
function button(text,op,host){
  const b=document.createElement("button");
  b.textContent=text;b.onclick=op;$(host).append(b);return b;
}
function noteIn(host,kind,text){
  const el=document.createElement(kind);
  el.textContent=text;
  host.append(el);
  return el;
}
const modelNames={
  handoff:{hold:"交还",long:"再闭爪",retry:"重抓"},
  locate:{reuse:"沿用",inspect:"复测"},
  fingers:{lift:"抬手",hold:"等夹紧",align:"重夹"}
};
const localRole={
  right:"转腕和柜门由本地技能控制。手腕能否转过把手，由间隙和接触决定。",
  road:"控制器读取转身后的测距。你可以直接选边，也可以多花时间再测。",
  drawer:"本地控制器检查撤手后的行程。接触信号只能说明手指碰到了机构。",
  switch:"面板未触发时，本地控制器根据接触情况判断是否需要挪脚。",
  door:"这一帧由柜门行程触发复查。之前取杯时已经选择复测杯位。",
  beat:"限时补弹会同时检查预测报警和起音窗口。即使报警，超过窗口也要跳过。",
  exit:"杯心偏差和柜门行程分别计分。你选一个动作，控制器检查最终离场状态。"
};
function followVote(key,caption){
  choose(key,caption);
  if(matchMedia("(max-width:875px)").matches)$("#surface").scrollIntoView({block:"start"});
}
function showScores(m){
  const votes=$("#votes"), labels=modelNames[name];
  const table=document.createElement("table");
  const header=table.createTHead().insertRow();
  for(const title of ["Fast-RUA",...m.actions.map(k=>labels[k]),"采用"]){
    noteIn(header,"th",title).scope="col";
  }
  const body=table.createTBody();
  for(const row of m.original?[m.original,...m.rows]:m.rows){
    const tr=body.insertRow();
    noteIn(tr,"th",row.label).scope="row";
    if(row===m.original)tr.className="original";
    for(const k of m.actions){
      const v=row.scores[k]*100, cell=tr.insertCell();
      cell.className=k===row.choice?"best":row.ties.includes(k)?"tie":"";
      cell.style.setProperty("--score",v+"%");
      cell.textContent=v.toFixed(1)+"%";
      cell.title=v.toFixed(5)+"%";
    }
    const play=noteIn(tr.insertCell(),"button",labels[row.choice]);
    play.dataset.action=row.choice;
    play.onclick=()=>followVote(row.choice,row.label);
  }
  votes.append(table);
  noteIn(votes,"p","分数表示模型对候选动作的偏好，不能当作成功率。点最后一列播放对应选择。");
  if(m.original){
    noteIn(votes,"p","原始反馈使用新画面和指间距。另做的 P2、P3 对照固定了菜单，仅 P3 加入五步预测误差。两组菜单不同。");
  }else{
    noteIn(votes,"p",name==="fingers"
      ?"带 JEPA 的逆序投票中，等夹紧与抬手并列。按候选顺序取等夹紧，几何检查允许执行。"
      :"正序和逆序都建议沿用旧杯位。组合策略采纳一致意见，单用 JEPA 阈值则建议复测。");
  }
}
function showMethods(m){
  const choices=m.original?[["原始反馈",m.original.choice],["P2 · 不带 JEPA",m.rows[0].choice],["P3 · 带 JEPA",m.rows[1].choice]]:
    [["仅用 JEPA 阈值",m.methods.jepa.action],["移除 JEPA",m.methods.no_jepa.action],["JEPA × Fast-RUA",m.methods.mixed.action]];
  for(const [title,key] of choices){
    const b=button("",()=>followVote(key,title),"#ways");
    noteIn(b,"span",title);
    noteIn(b,"b",modelNames[name][key]);
    b.dataset.action=key;
  }
}
function modelInfo(){
  const panel=$("#modelInfo"),m=entry.models, plan=card.info?.proposal;
  panel.open=false;
  $("#votes").replaceChildren();$("#ways").replaceChildren();
  $("#modelTitle").textContent=m?"Flash 预案 · JEPA × Fast-RUA · 你决定":
    name==="beat"?"Flash 预案 · JEPA 报警 · 你决定":"Flash 预案 · JEPA 仅监测 · 你决定";
  $("#modelHint").textContent=m?"查看分数并试用":"展开看依据";
  $("#seeModels").textContent=m?"看 JEPA 和 Fast-RUA 怎么选":"看 Flash 和 JEPA 在做什么";
  $("#plan").textContent=isVideo()?"Flash 离线选中了闭爪后读取反馈的方案。第 85 步由你决定何时交还，交还后由 π₀.₅-JEPA 继续。":
    name==="right"||name==="exit"||name==="fingers"?"Flash 的家务预案提供复查思路。当前动作由你从本地技能中选择。":
    "Flash 离线预案 · "+plan.probe;
  const value=card.history.at(-1)?.forecast;
  $("#jepa").textContent=isVideo()?"JEPA · 五步潜状态误差":name==="locate"?"JEPA · 近 19 帧峰值":
    name==="fingers"?"JEPA · 手指预测偏差":"JEPA · 决定帧偏差";
  $("#signal").textContent=isVideo()?m.rmse.toFixed(4):
    (name==="locate"?"≥ ":"")+(m?.ratio??(value.score/value.threshold)).toFixed(3)+" × 阈值";
  $("#trace").textContent=!m?localRole[name]:isVideo()?"Fast-RUA 读取双视角和夹爪反馈，给出一次技能建议。":
    name==="locate"?"Fast-RUA 查看两张旧图。加入预测误差后，再用正反两种顺序询问。峰值显示上限为阈值的 6 倍。":
    "Fast-RUA 读取俯视图和夹爪读数。预测偏差超过阈值时，组合策略会检查两次意见和夹持几何。";
  if(m){showScores(m);showMethods(m)}
  $("#modelSource").textContent=m?
    "离线推理记录 · "+m.id+" · "+m.digest.slice(0,12)+" · "+(plan?.id||m.plan):
    "Fast-RUA 未参与 · 本地控制器执行 · "+plan.id;
}
function report(error){$("#alert").textContent=error?.message||"无法打开这一关，请试试新版 Chrome 或 Edge。"}
function two(n){return String(n).padStart(2,"0")}
function clock(f){
  const t=Math.round(100*f/card.hz);
  return two(Math.floor(t/6000))+":"+two(Math.floor(t/100)%60)+"."+two(t%100);
}
function updateNav(){
  $("#total").textContent=cleared.size===keys.length?"十关全部通过":cleared.size+" / "+keys.length+" 项通过";
  $$("#line button").forEach((b,i)=>{
    const k=keys[i];
    b.classList.toggle("current",k===name);b.classList.toggle("ok",cleared.has(k));
    b.setAttribute("aria-current",k===name?"step":"false");
    b.firstChild.textContent=cleared.has(k)?"✓":two(i+1);
    b.title=menu[k].title+(cleared.has(k)?" · 已通过":"");
  });
}
function results(){
  if(!active)return;
  const row=active;
  const passed=row.ok;
  let attempts=records.get(name);
  if(!attempts){attempts=new Set();records.set(name,attempts)}
  attempts.add(selected);
  if(passed)cleared.add(name);
  updateNav();
  $("#status").textContent="本次结果";
  $("#result").hidden=false;
  $("#result").className=passed?"ok":"";
  $("#result h3").textContent=(passed?"任务通过":"未完成")+" · "+(row.end/card.hz).toFixed(2)+" 秒";
  $("#result p").textContent=row.text;
  $("#why").textContent=entry.why;
  if(cleared.size===keys.length)$("#next").textContent="再玩一关 →";
  renderRecord();
}
function renderRecord(){
  $("#record").replaceChildren();
  for(const k of records.get(name)||[]){
    const r=card.paths[k];
    const b=button(r.label,()=>choose(k),"#record");
    const desc=document.createElement("b");
    desc.textContent=(r.ok?"通过":"未完成")+" · "+(r.end/card.hz).toFixed(2)+" s";
    b.append(desc);b.title="重播此选择　"+r.text;b.className=r.ok?"ok":"";
  }
}
function pose(f){
  return f<=pivot?card.history[f-first]:active.tail[f-pivot-1];
}
function show(f,reset=false){
  cursor=Math.min(last,Math.max(first,f));
  slider.value=cursor;
  slider.style.setProperty("--val",100*(cursor-first)/(last-first)+"%");
  $("#now").textContent=clock(cursor);
  $("#clock").textContent="第 "+cursor+(isVideo()?" 步":" 帧");
  $("#stamp").className="";
  let label="";
  if(isVideo()){
    if(reset)video.currentTime=(cursor+.04)/card.hz;
    label=cursor<pivot?"接近碗口":active?.label||"第 85 步";
  }else{
    const s=pose(cursor);
    view?.draw(s,reset);
    if(reset)view?.view(angle,false);
    label=s.label;
  }
  if(cursor===pivot)label="决定时刻 · "+clock(cursor);
  if(active&&cursor===last){
    label=active.ok?"任务通过":"未完成";
    $("#stamp").className=active.ok?"ok":"no";
    if($("#result").hidden)results();
  }
  $("#stamp").textContent=label;
  playLabel();
}
function playLabel(){
  $("#play").textContent=playing?"暂停":cursor===last?(active?"重播":"看前因"):"继续";
}
function pause(){
  playing=false;cancelAnimationFrame(anim);audio?.off();video.pause();
  if(card)playLabel();
}
function seek(f){
  if(!ready)return;
  pause();show(f,true);
}
function tick(t){
  if(!playing)return;
  let f;
  if(isVideo()){
    f=video.ended?limit:Math.floor(video.currentTime*card.hz+.00001);
  }else{
    balance+=Math.min(t-stamp,220)*card.hz*rate()/1000;
    const n=Math.floor(balance);
    balance-=n;f=cursor+n;
  }
  stamp=t;
  f=Math.min(f,limit);
  if(f>cursor){
    if(isPiano())for(let i=cursor+1;i<=f;i++)for(const [key,on] of pose(i).events||[])audio.hit(key,on);
    show(f);
  }
  if(cursor>=limit){
    pause();
    if(isVideo())video.currentTime=(cursor+.04)/card.hz;
  }else anim=requestAnimationFrame(tick);
}
function play(end=last){
  if(!ready||playing)return;
  if(cursor>=end)seek(active&&end>pivot?pivot:first);
  if(isPiano())audio.unlock();
  playing=true;balance=0;stamp=performance.now();limit=end;
  if(isVideo()){
    video.playbackRate=rate();
    video.play().catch(e=>{if(playing&&e.name!=="AbortError"){pause();report(e)}});
  }
  playLabel();
  anim=requestAnimationFrame(tick);
}
function changeAngle(k,animate=true){
  angle=k;
  view?.view(k,animate);
  for(const b of $$("#camera button"))b.classList.toggle("active",b.dataset.angle===k);
}
function videoSource(k){
  if(!clips.has(k))clips.set(k,file(unpack(assets[k+"/video"]),"video/mp4"));
  if(video.src!==clips.get(k))video.src=clips.get(k);
}
function bookmarks(){
  $("#markers").replaceChildren();
  if(!active||!card.info?.bookmarks)return;
  let marks=card.info.bookmarks;
  if(name==="fingers"||name==="exit"){
    const titles={"夹住杯身":"夹紧","平稳放杯":"放回","推合滑门":"推门","确认杯子和柜门":"复查","退回过道":"退回"};
    marks=active.tail.filter((s,i,ls)=>titles[s.label]&&s.label!==ls[i-1]?.label).map(s=>[s.f,titles[s.label]]);
  }
  for(const [f,label] of marks){
    if(f<=pivot||f>=last||label==="结局"||name==="right"&&selected!=="clearance")continue;
    const b=button(label,()=>{
      if(name==="right")changeAngle(f>=1294?"follow":"close",false);
      seek(f);
    },"#markers");
    b.title=clock(f);b.dataset.frame=f;
  }
}
function choose(k=null,source="自主选择"){
  if(!ready)return;
  pause();selected=k;active=k?card.paths[k]:null;
  last=active?.end||pivot;
  slider.min=first;slider.max=last;$("#end").textContent=clock(last);
  $("#status").textContent=k?source+" · "+active.label:"轮到你了";
  $("#source").textContent=k?source+" · "+active.label:"";
  $("#result").hidden=true;
  $("#redo").disabled=!k;
  $("#ending").disabled=!k;
  $("#before").hidden=!k;
  for(const b of $$("#choices button")){
    b.classList.toggle("chosen",b.dataset.key===k);
    b.setAttribute("aria-pressed",b.dataset.key===k);
  }
  if(isVideo())videoSource(k||"hold");
  if(name==="right")changeAngle(entry.camera,false);
  bookmarks();show(pivot,true);
  if(k)play();
}
function setTools(){
  const kitchen=card.info?.geometry==="kitchen";
  const walk=entry.scene==="go2"||entry.scene==="g1";
  const cams=kitchen?{close:"手部",follow:"跟随",wide:"全景",top:"俯视"}:
    walk?{follow:"跟随",wide:"全景",top:"俯视",driver:"第一视角"}:
    isPiano()?{wide:"双手",top:"俯视",fullbody:"全身"}:
    {wide:"全景",close:"近景",top:"俯视"};
  $("#camera").replaceChildren();
  for(const [k,label] of Object.entries(cams))button(label,()=>changeAngle(k),"#camera").dataset.angle=k;
  $("#stage").hidden=isVideo();
  $("#surface").classList.toggle("schematic",lite&&!isVideo());
  video.hidden=$("#lens").hidden=!isVideo();
  $("#lite").hidden=isVideo();
  $("#camera").hidden=isVideo()||lite;
  $("#sound").hidden=!isPiano();
  $("#sound").textContent=audio.enabled?"静音":"开声音";
  $("#guide").textContent=(isVideo()?"前视与腕部":lite?"二维复盘":"拖动视角")+" · 数字键选择 · 空格暂停 · 左右逐帧 · R 重选";
}
async function render(epoch){
  view?.dispose();view=null;
  const host=$("#stage");
  host.replaceChildren();
  setTools();
  if(!isVideo()){
    if(!lite){
      try{
        view=new binding.Stage(host,{view:angle,packReader:key=>uncompress(key+"/pack")});
        await view.open(card.info,card.info.geometry||card.info.id);
      }catch(e){
        if(serial!==epoch)return;
        lite=true;$("#alert").textContent="当前设备未启用 WebGL，已切到二维。";
        return render(epoch);
      }
    }else view=new binding.Schematic(host,card.info);
  }
  if(serial!==epoch)return;
  $("#lite").textContent=lite?"三维":"二维";
  changeAngle(angle,false);
}
async function enter(k){
  const epoch=++serial;
  pause();ready=false;name=k;entry=menu[k];card=null;active=null;selected=null;
  view?.dispose();view=null;
  $("#alert").textContent="";$("#desk").hidden=true;
  $("#name").textContent=entry.title;$("#robot").textContent=entry.body;$("#index").textContent=two(keys.indexOf(k)+1);
  updateNav();
  const data=await uncompress(k).json();
  if(epoch!==serial)return;
  card=data;angle=entry.camera;pivot=card.q.frame;first=isVideo()?5:pivot-card.history.length+1;
  $("#seed").textContent="初态 "+entry.seed;
  $("#proof").textContent=(isVideo()?"轨迹签名 ":"快照 ")+card.state.slice(0,12)+" · "+card.hz+" 帧 / 秒";
  $("#question").textContent=card.q.title;
  $("#reading").textContent=name==="locate"||name==="fingers"?card.q.info.split("。")[0]+"。":card.q.info;
  modelInfo();
  $("#choices").replaceChildren();$("#result").hidden=true;
  for(const [i,[choice,r]] of Object.entries(data.paths).entries()){
    const b=button(r.label,()=>choose(choice),"#choices");
    const key=document.createElement("kbd");key.textContent=i+1;b.prepend(key);b.dataset.key=choice;
  }
  $("#stamp").textContent="";$("#desk").inert=true;$("#desk").hidden=false;
  await render(epoch);
  if(serial!==epoch)return;
  ready=true;renderRecord();choose();$("#desk").inert=false;
}
function open(k){enter(k).catch(report)}
$("#lite").onclick=async()=>{
  if(!ready||isVideo())return;
  const epoch=++serial;
  ready=false;pause();lite=!lite;
  $("#alert").textContent="";
  try{
    await render(epoch);
    if(serial===epoch){ready=true;show(cursor,true)}
  }catch(e){report(e)}
};
$("#help").onclick=()=>{pause();$("dialog").showModal()};
$("#modelInfo").ontoggle=()=>$("#seeModels").setAttribute("aria-expanded",$("#modelInfo").open);
$("#seeModels").onclick=()=>{
  pause();
  const panel=$("#modelInfo");
  panel.open=!panel.open;
  if(panel.open){
    panel.querySelector("summary").focus({preventScroll:true});
    panel.scrollIntoView({block:"nearest"});
  }
};
$("#close").onclick=()=>$("dialog").close();
$("#play").onclick=()=>playing?pause():play();
$("#before").onclick=()=>{seek(first);play(pivot)};
$("#pivot").onclick=()=>seek(pivot);
$("#ending").onclick=()=>seek(last);
$("#speed").onchange=()=>{if(isVideo())video.playbackRate=rate()};
$("#sound").onclick=()=>{audio.set(!audio.enabled);if(audio.enabled)audio.unlock();$("#sound").textContent=audio.enabled?"静音":"开声音"};
$("#redo").onclick=()=>choose();
$("#next").onclick=()=>{
  const n=keys.indexOf(name)+1;
  const next=keys.slice(n).concat(keys.slice(0,n-1));
  open(next.find(k=>!cleared.has(k))||keys[n%keys.length]);
  window.scrollTo(0,0);
};
slider.oninput=()=>seek(Number(slider.value));
slider.onchange=()=>slider.blur();
video.onerror=()=>{if(isVideo()){pause();$("#alert").textContent="当前浏览器无法播放 H.264 录像，仍可选择动作后跳到结局。"}};
window.onkeydown=e=>{
  if(!ready||e.altKey||e.ctrlKey||e.metaKey||$("dialog").open||/SELECT|INPUT/.test(e.target.tagName)||
     e.key===" "&&/BUTTON|SUMMARY/.test(e.target.tagName))return;
  if(e.key===" "&&!e.repeat)playing?pause():play();
  else if(e.key==="ArrowRight")seek(cursor+1);
  else if(e.key==="ArrowLeft")seek(cursor-1);
  else if(e.key.toLowerCase()==="r"&&!e.repeat)choose();
  else if(/^[1-3]$/.test(e.key)&&!e.repeat)$$("#choices button")[Number(e.key)-1]?.click();
  else return;
  e.preventDefault();
};
document.addEventListener("visibilitychange",()=>{if(document.hidden)pause()});
try{
  binding=await modules();audio=new binding.Audio();
  for(const k of keys){
    const b=button(menu[k].title,()=>open(k),"#line");
    b.prepend(document.createElement("b"));b.dataset.case=k;
  }
  await enter(keys[0]);
}catch(e){report(e)}
