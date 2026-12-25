import {$,$$,app,ico,modal,network,order,inventory,safe,focusInput} from "./ui.js";

import {showSlots} from "./saves.js";
import {featured} from "./counter.js";
import {role,landing,helpModels} from "./landing.js";
import {show as showModels} from "./models.js";
import {initI18n} from "./i18n.js";
import {siteEn} from "./siteEn.js";
import {modelEn} from "./modelEn.js";
import {graspEn} from "./graspEn.js";
import {sceneEn} from "./sceneEn.js";
import {replayEn} from "./replayEn.js";
document.addEventListener("lab-language",event=>{
  $('#nav [data-page="games"]').href="/games/?lang="+event.detail;
});
initI18n(replayEn,graspEn,sceneEn,siteEn,modelEn);
let conf,active=null,cycle=0,filter="全部";
const start=async()=>{
  const reply=await fetch("/api/index",{cache:"no-store"});
  if(!reply.ok)throw new Error("连接仿真服务失败");
  return await reply.json();
};

function help(){
  active?.pause?.();
  modal("操作说明",helpModels+
    '<h3>先看，再试一次</h3><p>选中实时任务后按“开始”。默认用离线方案执行，拖动视角、滚轮缩放。播放中可以施加扰动。想回到失误前，拖动时间轴后点“从此刻重试”，仿真会恢复到选中帧，之后的历史会替换成新分支。</p>'+
    '<div class="keyHelp"><div><kbd>空格</kbd><kbd>R</kbd><kbd>.</kbd></div><p>播放或暂停、重来、向前一步</p>'+
    '<div><kbd>W</kbd><kbd>A</kbd><kbd>S</kbd><kbd>D</kbd></div><p>机械臂前后左右移动。导航时 W / S 前进后退，A / D 转向。</p>'+
    '<div><kbd>Q</kbd><kbd>E</kbd><kbd>G</kbd></div><p>机械臂升降和夹爪开合。导航时 Q / E 横移，G1 在面板旁可按界面按钮伸手。</p>'+
    '<div><kbd>A</kbd> … <kbd>G</kbd>　<kbd>H</kbd> … <kbd>;</kbd></div><p>钢琴左手和右手各五个白键。可用鼠标、触屏和键盘，支持和弦。选择“跟弹右手”练习。</p></div>'+
    (conf.saves?'<h3>保存进度</h3><p>单路实时任务按 P 或点“存档”，会暂停并保存当前状态。回任务库可重新进入，进度只在本标签页提供入口。续玩时按键已松开，可回退和导出的时间线从存档处开始。SSH 意外断开时，恢复转发后可在原页选择最近的自动恢复点。</p>':'')+
    (conf.reel?'<h3>导出本局回放</h3><p>单路实时和双路对照可按 U，或点击“导出三维回放”。用浏览器打开生成的 HTML，断开 SSH 后也能切换视角、逐帧看动作和听钢琴。只包含当前时间线上已经运行的部分。如需重新操作物理场景，请用存档。</p>':'')+
    '<h3>可以直接试的进阶动作</h3><p>双机过闸按 X 切换 Go2 与 G1，按 G 让 G1 伸手。开柜取杯时点击“快进到”旁的节点，站稳后可接管右手。仓库里可以编辑目的地和障碍物。移手演奏时，MIDI ↑ 读入本机乐谱，MIDI ↓ 保存实际触键。乐谱文件会先在浏览器内解析。</p>'+
    '<h3>策略和初态</h3><p>更换选项会重新开局。相同初态可以比较不同策略。键盘方向键位可以随时接管，点击“交还自动”从当前位置继续。手动操作也受物理约束，接触过猛可能导致任务失败。</p>'+
    (conf?.practice?'<h3>决策练习</h3><p>在任务库里选择“决策练习”。看到问题时按数字键 1、2、3，或点选操作。试算功能会在仿真副本里跑到回合结束，练习结果单独保存。家务练习还可以用本机显卡请求一次双顺序 Fast-RUA 推理。</p>':'')+
    (conf?.pair?'<h3>双路对照</h3><p>两边共享同一个仿真时钟，可以同时施加干扰。拖时间条回看后可以从该帧重试，或选择其中一边带到单独的实验室继续操作。已经结束的一侧会停在最后一帧。</p>':'')+
    '<h3>抓取分叉是实录</h3><p>三条视频使用同一时钟，点击步数跳到分叉点，切换上方初态和第三列技能，比较完整回合成功与否。点击“我来接管”进入独立的 LIBERO 仿真，可从第 80 或 85 步手动操作。默认回放与手控不需要显卡。主动点“现场重规划”会临时在本机显卡上加载 π₀.₅-JEPA。</p>'+
    '<h3>连接方式</h3><p>通过 SSH 转发服务器端口 7861，在本机浏览器打开 <code>http://127.0.0.1:7861</code>。实时三维画面建议使用支持 WebGL 2 的浏览器。不同标签页的实时仿真彼此独立。关闭页面前请先保存需要的轨迹。</p>');
}
$("#how").onclick=help;
$("#dismiss").onclick=()=>$("#modal").close();
$("#modal").addEventListener("click",e=>{if(e.target===$("#modal"))$("#modal").close()});

// Each shortcut maps to an existing simulation with its own initial controls.
function extraTasks(){
  const rows=[
    ["relay","relay","双机过闸","Go2 + G1","移动","让 Go2 踩板，换成 G1 过闸，再按键放行。","g1?task=relay-slip&mode=source"],
    ["supper","kitchen","开柜取杯","G1 · 双指夹具","操作","走到柜前取杯，处理空夹和柜门回弹，再退回过道。","g1?task=kitchen-full"],
    ["octaves","recital","四个八度","G1 · 移手演奏","演奏","两手横移，换到黑键。还可以导入自己的 MIDI。","piano?task=spectrum"],
    ["store","halls","仓库路线","Unitree Go2","移动","在地图上加货箱、改终点，再换 G1 跑同一路线。","go2?task=hall"],
    ["pallet","cart","推车入库","Unitree G1","操作","双手推动平板车。遇到额外阻力时，何时松手？","g1?task=cart-drag"],
    ["search","halls","寻找色标","Unitree G1","移动","在三个候选点之间搜索，找到青色地标并停稳。","g1?task=search"]
  ];
  for(const v of featured(conf))rows.push([v.id,v.feature,v.title,v.body,"操作",v.text,"g1?task="+v.task+"&mode=coach&seed=0"]);
  return rows.filter(([id,feature])=>conf[feature]&&conf.thumbs?.includes(id)).map(([id,_,name,body,house,brief,url])=>[id,{name,body,house,brief,url,v:"进阶"}]);
}

function gallery(tasksOnly=false){
  document.title=(tasksOnly?"任务库":"从仿真入门到前沿实验")+" · EasyEmbodied Lab";
  app.className="frame library";
  const more=extraTasks();
  app.innerHTML=(tasksOnly?'':landing())+'<div class="intro"><div><div class="libTitle"><h1>仿真任务</h1>'+(conf.practice?'<a class="practiceLaunch" href="#/practice">'+ico("fork",14)+'决策练习</a>':'')+(conf.movies?.includes("highlights")?'<a href="#/films?show=highlights" class="trailer">'+ico("play",14)+'看演示 · 66 秒</a>':'')+'</div><p>挑一个任务，试着改变机器人的下一步。'+(more.length?'点「进阶」试双机协作、扶起倒杯或移手演奏。':'播放中可干预，也可回退后接管。')+'</p></div>'+
  '<div class="segment" id="filters" aria-label="按任务筛选">'+["全部",...(more.length?["进阶"]:[]),"移动","操作","演奏"].map(f=>'<button data-filter="'+f+'">'+f+'</button>').join("")+'</div></div>'+
  (conf.saves?'<section id="shelf" hidden></section>':'')+
  '<div class="taskList">'+[...order.map(id=>[id,inventory[id]]),...more].map(([id,task])=>{
    const real=id!=="fork";
    return '<a class="taskCard" data-kind="'+task.house+'" data-task="'+id+'" data-extra="'+!!task.url+'" href="#/'+(task.url||id)+'">'+
      '<div class="thumb"><img src="/gallery/'+id+'.webp" alt="'+task.name+'" fetchpriority="'+(task.url?'auto':'high')+'">'+
      '<span class="badge '+(real?"":"replay")+'">'+(real?'<i class="spark"></i>实时仿真':ico("film",14)+'同步回放')+'</span><span>'+task.v+'</span></div>'+
      '<div class="cardText"><div><h2>'+task.name+'<small>'+task.body+'</small></h2><p>'+task.brief+'</p><small class="taskRole">'+role(id)+'</small></div><span class="launch">'+ico("diagonal",19)+'</span></div></a>';
  }).join("")+'</div>'+
  (conf.development||conf.cart||conf.halls?'<div class="quickLab">'+
    (conf.development?'<a href="#/decide">'+ico("fork",15)+'抓取练习</a><a href="#/study?case=d01&a=C&b=P_retry&frame=95">'+ico("film",15)+'开发回合对照</a>':'')+
    (conf.audit?'<a href="/evidence">'+ico("sliders",15)+'干预预算试算</a>':'')+
    (conf.halls?'<a href="#/go2?task=studio&grid=1.8">'+ico("sliders",15)+'自建路线</a>':'')+
    (conf.relay?'<a href="#/pair?case=signal">'+ico("fork",15)+'延迟两秒的信号</a>':'')+
    (conf.righting?'<a href="#/pair?case=right">'+ico("fork",15)+'转腕与把手</a>':'')+
    (conf.kitchen?'<a href="#/pair?case=pinch">'+ico("fork",15)+'空夹恢复</a>':'')+
    (conf.recital?'<a href="#/piano?task=nocturne&mode=manual">'+ico("hand",15)+'自由移手</a>':'')+
    (conf.cart?'<a href="#/pair?case=dock">'+ico("sliders",15)+'推车对照</a>':'')+'</div>':'')+
  '<footer class="colophon"><span>MuJoCo '+conf.physics+'　·　仿真专用　·　控制和回放在本地执行</span><div>'+(conf.challenge?'<a download href="/download/challenge" class="getFilm" title="十关，27 条分支。下载后打开 HTML，无需持续连接。">'+ico("export",15)+'离线试玩</a>':'')+(conf.offline?'<a download href="/download/replay" class="getFilm" title="单文件 HTML，离线看 28 组三维对照，含双机协作">'+ico("export",15)+'离线回放</a>':'')+'<button id="stack">'+ico("info",15)+'模型各做了什么</button></div></footer>';
  showSlots();
  function apply(){
    $$("#filters button").forEach(b=>{b.classList.toggle("active",b.dataset.filter===filter);b.setAttribute("aria-pressed",b.dataset.filter===filter)});
    $$(".taskCard").forEach(b=>b.hidden=filter==="进阶"?b.dataset.extra!=="true":filter!=="全部"&&b.dataset.kind!==filter);
  }
  $$("#filters button").forEach(b=>b.onclick=()=>{filter=b.dataset.filter;apply()});
  $("#stack").onclick=()=>modal("这些模型各做了什么",
    '<h3>V4.1 Flash 选择恢复方案</h3><p>开局前，模型为六类任务从受限候选中选取方案。正反顺序各请求一次。本批有效回复 '+conf.flash.valid+' / '+conf.flash.attempts+'。方案经本地校验后冻结，网页不持有密钥。候选来自人工编写的技能库。</p>'+
    '<h3>JEPA 观察预测偏差</h3><p>抓取实录使用 π₀.₅-JEPA 与 V-JEPA 教师模型。其余五项分别训练了轻量状态预测器。桌面家务和固定手位的钢琴会参考预测偏差决定是否复查杯位或补弹。G1「夹稳了吗」另有手指 JEPA，检查闭爪响应，并把预测误差提供给 Fast-RUA。普通端杯关柜、导航、推车和换位弹奏中的原预测器仅用于观测。偏差大也可能是正常接触或手动干预。</p>'+
    '<h3>Fast-RUA 与局部技能</h3><p>抓取分叉实际调用 Fast-RUA 选择技能。家务场景还可以选用 Fast-RUA 预计算的复查决策，输入不匹配会回退到预测门控。家务决策练习可以手动请求本地双顺序 Fast-RUA 推理，抓取接管也可按需启动 π₀.₅-JEPA。实时场景沿用有限技能、验证与交还的结构，分别由物理控制器、步态网络和反馈规则执行。四足和人形复用同一选路函数。</p>'+
    '<p><a href="#/results">查看实验设置和实测结果</a></p>');
  apply();
  if(!tasksOnly)active=showModels(conf,$("#firstExperiment"));
}

async function route(){
  const epoch=++cycle;
  if($("#modal").open)$("#modal").close();
  active?.dispose?.();
  active=null;
  const id=location.hash.replace(/^#\/?/,"").split("?")[0];
  const current=id==="study"?"results":["results","pair","models","tasks"].includes(id)?id:id?"tasks":"gallery";
  $$("#nav a").forEach(el=>el.classList.toggle("on",el.dataset.page===current));
  app.className="frame";
  app.innerHTML='<div class="opening"><i class="spinner"></i>读取场景</div>';
  window.scrollTo(0,0);
  try{
    if(!conf)conf=await start();
    if(epoch!==cycle)return;
    network(true);
    $("#nav a[data-page=pair]").hidden=!conf.pair;
    if(id==="models"){
      active=showModels(conf);
    }else if(id==="practice"&&conf.practice){
      const file=await import("./practice.js");
      if(epoch===cycle)active=file.school(conf);
    }else if(id==="decide"&&conf.development){
      const file=await import("./decide.js");
      if(epoch===cycle)active=file.show(conf);
    }else if(id==="films"&&conf.movies?.length){
      const file=await import("./films.js");
      if(epoch===cycle)active=file.show(conf);
    }else if(id==="pair"&&conf.pair){
      const file=await import("./arena.js");
      if(epoch===cycle)active=file.show(conf);
    }else if(id==="results"){
      const result=await import("./results.js");
      if(epoch===cycle)active=result.show(conf);
    }else if(id==="study"&&conf.development){
      const file=await import("./study.js");
      if(epoch===cycle)active=file.show(conf);
    }else if(id==="hand"){
      const file=await import("./hand.js");
      if(epoch===cycle)active=file.show(conf);
    }else if(order.includes(id)){
      document.title=inventory[id].name+" · EasyEmbodied Lab";
      const file=id==="fork"?await import("./fork.js"):await import("./live.js");
      if(epoch===cycle)active=file.show(conf,id);
    }else gallery(id==="tasks");
  }catch(e){
    network(false);
    app.innerHTML='<div class="opening"><p>暂时无法载入。'+safe(e.message)+'</p><button class="btn" id="refresh">重新加载</button></div>';
    $("#refresh").onclick=()=>location.reload();
    console.error(e);
  }
}

window.addEventListener("hashchange",route);
window.addEventListener("keydown",e=>{
  if(e.altKey||e.ctrlKey||e.metaKey||focusInput())return;
  if(e.key==="?"){help();return}
  if(active?.key?.(e,true))e.preventDefault();
});
window.addEventListener("keyup",e=>{if(active?.key?.(e,false))e.preventDefault()});
window.addEventListener("blur",()=>active?.clearKeys?.());
document.addEventListener("visibilitychange",()=>{if(document.hidden)active?.pause?.()});
window.addEventListener("pagehide",()=>active?.dispose?.());
window.addEventListener("pageshow",e=>{if(e.persisted)route()});
route();
