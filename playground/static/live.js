import {$,$$,app,cap,ftime,safe,ico,toast,modal,network,title,narrative,inventory,options,button,iconBtn,grabFile} from "./ui.js";
import {Instrument,keyPanel} from "./instrument.js";
import {readPhrase} from "./music.js";
import {accept} from "./relay.js";
import {remember,take,drop} from "./saves.js";
import {installReel,reelButton} from "./reel.js";
import {drawTeam} from "./schematic.js";
import {ModelRoles,roleStrip,ratioText,paintRaster,metricLabel} from "./roles.js";
import {Practice} from "./practice.js";
import {Editor,panel as editPanel,hallTask,readGrid,drawFloor} from "./field.js";

import * as counter from "./counter.js";
import * as registers from "./registers.js";

const setups={
  go2:{normal:"途中封路",clear:"空场驾驶",late:"岔路测距中断",far:"未见布局 · 测距中断"},
  g1:{normal:"绕行后按键",station:"从面板前出发",offset:"面板位置偏远",resist:"按键卡住一次",clear:"直达面板",late:"岔路测距中断",far:"未见布局 · 测距中断"},
  arm:{normal:"连续三项",jam:"抽屉回弹",layout:"家具换位置",drawer:"只拉抽屉",door:"只关门",switch:"只按按钮"},
  home:{normal:"连续取放",routine:"全流程 · 两次意外",closed:"先开门再取杯",shift:"托盘突然滑动",jam:"柜门回弹",regress:"撤手后柜门重开"},
  piano:{normal:"远岸 · 两次延迟",pulse:"跳格 · 快速",slow:"留白 · 慢速",clean:"远岸 · 无延迟"}
};
const controls={
  arm:[["disturb","干扰机构","bolt"],["grip","开合夹爪","hand"]],
  home:[["tray","滑动托盘","bolt"],["nudge","碰杯子","bolt"],["reopen","弹开柜门","rewind"],["grip","开合夹爪","hand"]],
  go2:[["block_left","封左路"],["block_right","封右路"],["bump","推一下","bolt"],["scan","再看一次","lens"]],
  g1:[["block_left","封左路"],["block_right","封右路"],["bump","推一下","bolt"],["scan","再看一次","lens"],["lock","卡住按键","bolt"],["press","伸手","hand"],["disturb","卡住夹具","bolt"],["reopen","弹开柜门","rewind"],["grip","夹起 / 松开","hand"]],
  piano:[["lag","延迟 80 ms","seek"],["miss","延迟 240 ms","bolt"]]
};
const describe={
  go2:"预设中路与一侧封闭。进入路口前可以改变封路方向，途中可施加横向力。",
  g1:"接触不足时重新伸手，碰不到时先调整站位。手动靠近面板后可按“伸手”。",
  arm:"干扰会短暂推回滑轨，或增加按键阻力。看机械臂是否会补做。",
  home:"找杯后滑动托盘，观察机械臂会不会重新瞄准。关门后也能弹开柜门。",
  piano:"绿色为左手，橙色为右手。按键行程达标才发声，可跟着下落的音符弹奏。"
};
const SPEED=[.25,.5,1,1.5,2];
const cupPrediction={control:"提供建议与阈值选项",monitor:"仅监控 · 选择后显示",off:"关闭 · 不运行预测"};
const badges={auto:"反馈",manual:"手动",direct:"直行",fixed:"预选",retry:"追弹",duet:"跟弹"};

function modes(id,conf,challenge){
  if(id==="g1"&&conf.relay&&challenge?.startsWith("relay"))return {
    source:"按消息时效接力",auto:"等待 G1 按键",sync:"收到信号就走",rush:"一开门就走",manual:"我来驾驶 Go2"
  };
  if(id==="piano"&&conf.recital&&registers.available(challenge))return registers.optionsMoving;
  if(id==="g1"&&conf.righting&&challenge==="kitchen-right")return {
    coach:"转腕前由我判断",clearance:"先让开把手",direct:"保持柜门关闭",blind:"让开后按固定位置抓",leave:"结束本局"
  };
  if(id==="g1"&&conf.restore&&challenge==="kitchen-restore")return {
    coach:"离场前由我判断",flash:"复查杯子和柜门",door:"仅复查柜门",once:"完成一次就走",always:"两项都重做",aim:"复查 · 夹回后不再定位"
  };
  if(id==="g1"&&conf.finger&&challenge==="kitchen-watch")return {
    coach:"抬手前由我判断",flash:"Flash + 手指 JEPA + Fast-RUA",gap:"只看指间距",geometry:"间距与俯视测距",
    jepa:"JEPA 超限就重抓",lift:"始终直接抬起",hold:"始终原地等待",align:"始终重抓"
  };
  if(id==="g1"&&conf.kitchen&&counter.kitchen(challenge))return counter.strategies;
  if(conf.halls&&hallTask(challenge))return {auto:"测距更新地图",direct:"不更新货箱位置",manual:"手动驾驶"};
  if(id==="g1"&&conf.cart&&challenge?.startsWith("cart"))return {
    auto:"看车速停车",scaled:"按指令速度计时",direct:"沿用标称时间",manual:"手动推车"
  };
  if(id==="arm"&&conf.strokes&&challenge?.startsWith("gate-"))return {
    stroke:"抽屉迁移 · 按目标",relative:"抽屉迁移 · 按全程",contact:"碰到就交还",repeat:"总是补做",engineering:"按要求行程"
  };
  let result={flash:conf.plans[id].source==="flash"?"Flash 离线预案":"本地反馈预案"};
  if(conf.practice)result.coach="决策练习 · 我来选";
  if(id==="piano")Object.assign(result,{duet:"跟弹右手",manual:"自由演奏",direct:"漏音就跳过",retry:"总是补弹",auto:"按节拍补音 · 无预测"});
  else if(["go2","g1"].includes(id))Object.assign(result,{direct:"直接绕行",fixed:"等时转向 · 忽略测距",manual:"手动驾驶"});
  else if(id==="home")Object.assign(result,{auto:"每次都复查杯位",direct:"仅跑一遍",manual:"手动控制"});
  else Object.assign(result,{direct:"仅跑一遍",manual:"手动控制"});
  if(["go2","g1"].includes(id)){
    if(conf.transfer)Object.assign(result,{source:"Go2 学习策略",target:"G1 学习策略"});
    Object.assign(result,{ageguard:"超过 160 ms 再看",double:"总是再看一次"});
  }
  if(conf.cup_advice&&id==="home")result.rua="Flash + JEPA + Fast-RUA";
  if(id==="g1")result.reach="只重试手臂 · 不修站位";
  return result;
}

function padHTML(walk){
  const dirs=walk?["左移","前进","右移","左转","后退","右转"]:["上升","前移","下降","左移","后移","右移"];
  return '<div class="keyPad" id="pad">'+Array.from("qweasd").map((v,j)=>'<button data-k="'+v+'"><kbd>'+v.toUpperCase()+'</kbd>'+dirs[j]+'</button>').join("")+'</div>';
}

function template(conf,id,opts){
  const piano=id==="piano",walk=["go2","g1"].includes(id);
  const views=piano?{wide:"斜视",fullbody:"全身",close:"侧面",follow:"琴键",top:"俯视"}:{wide:"全景",follow:"跟随",close:"近景",top:"俯视"};
  if(walk)views.driver="第一视角";
  return title(id)+
    '<div id="studio" class="workspace '+(piano?"performance":"")+'"><div class="leftStack"><section class="panel viewport" id="viewport">'+roleStrip+
    '<div id="surface"><div id="stage"></div><div class="centerMessage" id="splash"><i class="spinner"></i><b>正在准备仿真</b></div>'+
    '<div class="floats"><div id="stateChip" class="stateChip"><i></i>待机</div><div id="cameraGroup" class="viewTools">'+
    Object.entries(views).map(([key,label])=>'<button data-view="'+key+'">'+label+'</button>').join("")+
    '<i class="divider"></i>'+(piano?"":iconBtn("trail","切换轨迹","trail","active"))+iconBtn("full","放大视图","full")+'</div></div>'+
    '<div class="floatNote" id="beacon" hidden></div>'+
    (walk?'<canvas width="350" height="166" id="map" aria-label="俯视小地图"></canvas>':"")+
    (piano||walk?"":'<div id="sense" hidden><canvas width="47" height="47"></canvas><div><strong></strong><span></span></div></div>')+
    '<div id="heroLabel"><span id="zStage"></span><strong id="zTitle"></strong><span id="zNote"></span></div>'+
    '</div>'+(piano?keyPanel:walk?counter.jumpPanel+'<div id="relayLine" hidden><span></span><span></span><span></span><span></span></div>':"")+
    '<div class="timebar"><div class="barTop"><span id="elapsed" class="mono">00:00.00</span><input id="seek" type="range" aria-label="已模拟时间" title="拖动回看已运行的时间" min="0" max="1" value="0"><span id="endTime" class="mono">00:00.00</span></div>'+
    '<div class="barBottom">'+button("run","开始","play","green")+iconBtn("reset","重新开始 · R","repeat")+iconBtn("single","向前一步 · .","step")+
    '<select id="speed" title="播放速度" aria-label="播放速度">'+SPEED.map(x=>'<option value="'+x+'"'+(opts.speed===x?" selected":"")+'>'+x+'×</option>').join("")+'</select>'+
    '<div class="push"></div>'+button("return","回到当前",null,"sm")+button("branch","从此刻重试","fork","sm tinted")+
    '<span class="dragTip" id="dragTip">拖动旋转 · 滚轮缩放</span><button class="btn sm" id="lite" title="切换二维或三维画面，保留本局进度">二维</button>'+iconBtn("save","保存轨迹 JSON","export")+'</div></div></section>'+
    '<section class="panel stats" id="stats"></section></div>'+
    '<aside class="rightStack"><section class="panel" id="lesson" hidden aria-live="polite"></section><section class="panel setup"><div class="panelHead"><h3>任务设置</h3>'+(conf.saves?'<button class="linkBtn" id="pin" title="保存当前进度 · P">'+ico("fork",14)+'存档</button>':'')+'<button id="strategy" class="linkBtn">'+ico("info",15)+'策略说明</button></div>'+
    '<div class="fields"><label><span>'+(piano?"曲目":"情境")+'</span><select id="challenge">'+options(setups[id],opts.challenge)+'</select></label>'+
    '<label><span>策略</span><select id="policy">'+options(modes(id,conf,opts.challenge),opts.mode)+'</select></label>'+
    '<label class="seedRow"><span>初态</span><div class="seedField"><input id="seed" aria-label="初态编号" type="number" min="0" max="9999" step="1" value="'+opts.seed+'">'+
    iconBtn("nextSeed","下一初态","shuffle")+'</div></label>'+
    (id==="home"?'<label id="cupMode" hidden><span>State-JEPA</span><select id="cupPrediction" aria-describedby="cupModeHint">'+
      options(cupPrediction,opts.prediction)+'</select><small id="cupModeHint">切换后用相同初态重新运行至决策点。</small></label>':"")+'</div>'+
    '<div class="steps" id="steps"></div></section>'+
    (walk?editPanel:"")+
    '<section class="panel intervene"><div class="panelHead"><h3>'+(piano?"演奏控制":"现场干预")+'</h3>'+button("hand","手动接管","hand","sm")+'</div>'+
    '<div id="tools" class="tools">'+controls[id].map(([key,label,icon])=>button(key,label,icon,(key==="grip"||key==="press")?"":"orange")).join("")+'</div>'+
    '<p id="controlHint">'+describe[id]+'</p>'+(piano?"":padHTML(walk))+'</section>'+
    '<section class="panel records"><div class="panelHead"><h3>决策记录</h3><span class="mini" id="logTotal"></span>'+reelButton(conf)+'</div>'+
    '<div id="telemetry" hidden></div><div class="logList" id="log"></div></section></aside></div>';
}

class Live {
  constructor(conf,id) {
    this.conf=conf;
    this.id=id;
    this.entry=conf.saves?take(id):null;
    this.walk=["go2","g1"].includes(id);
    this.piano=id==="piano";
    const q=new URLSearchParams(location.hash.split("?")[1]||"");
    if(this.piano&&conf.composer)setups.piano.custom="我的乐句 · 自编";
    this.phrase=this.piano?readPhrase(q.get("phrase")):null;
    if(this.piano&&conf.recital){
      Object.assign(setups.piano,registers.pieces);
      delete setups.piano.midi;
      try{
        const saved=this.entry?.score||JSON.parse(sessionStorage.getItem("localPiano")||"null");
        if(saved?.ticks?.length){this.score=saved;setups.piano.midi="移手 · 导入的乐谱"}
      }catch{}
    }
    if(this.walk&&conf.halls?.["hall-"+id])Object.assign(setups[id],{hall:"仓库 · 途中加货箱",search:"仓库 · 找色标",studio:"仓库 · 自定义路线"});
    if(id==="g1"&&conf.relay)Object.assign(setups.g1,{relay:"双机 · 踩板开闸","relay-slip":"双机 · 中途离板","relay-lock":"双机 · 按钮卡住","relay-lag":"双机 · 信号延迟"});
    if(id==="g1"&&conf.kitchen)Object.assign(setups.g1,counter.tasks);
    if(id==="g1"&&conf.righting)setups.g1["kitchen-right"]="家务 · 扶起倒杯";
    if(id==="g1"&&conf.restore)setups.g1["kitchen-restore"]="家务 · 离场复查";
    if(id==="g1"&&conf.finger)setups.g1["kitchen-watch"]="家务 · 夹稳了吗";
    if(id==="g1"&&conf.cart)Object.assign(setups.g1,{cart:"双手推车入库","cart-fast":"推车 · 快速","cart-drag":"推车 · 阻力突增"});
    if(id==="arm"&&conf.strokes)Object.assign(setups.arm,{"gate-drawer":"行程迁移 · 抽屉","gate-door":"行程迁移 · 关门","gate-switch":"行程迁移 · 按键"});
    const challenge=Object.hasOwn(setups[id],q.get("task"))?q.get("task"):"normal";
    let seed=cap(parseInt(q.get("seed"),10)||0,0,9999);

    const allowed=modes(id,conf,challenge);
    this.opts={seed,challenge,mode:Object.hasOwn(allowed,q.get("mode"))?q.get("mode"):Object.keys(allowed)[0],speed:1};
    this.opts.challenge=(this.opts.mode==="coach"&&!q.has("task"))?conf.practice[id].task:challenge;
    if(id==="home"&&this.opts.mode==="coach"){
      this.opts.prediction=Object.hasOwn(cupPrediction,q.get("prediction"))?q.get("prediction"):"control";
    }
    this.playToChoice=id==="home"&&q.get("at")==="choice"&&!this.entry&&this.opts.mode==="coach";
    this.skipAtStart=q.get("at")==="choice"&&!this.entry&&this.opts.mode==="coach"&&id==="g1"?
      counter.featured(conf).find(x=>x.task===challenge)?.at:null;
    this.opts.grid=challenge==="studio"?readGrid(q.get("grid")):undefined;
    this.view=this.hall||this.team?"wide":this.walk?"follow":"wide";
    this.lite=q.get("view")==="lite";
    if(this.entry){
      if(SPEED.includes(this.entry.speed))this.opts.speed=this.entry.speed;
      if(["wide","top","close","follow","driver","fullbody"].includes(this.entry.view))this.view=this.entry.view;
    }
    this.keys=new Set();
    this.logs=[];
    this.history=[];
    this.counter=0;
    this.disposed=false;
    this.epoch=0;
    this.paused=true;
    this.browsing=false;
    this.quiet=false;
    this.starting=false;
    this.pointers=new Map();
    this.hint="";
    this.handlers=new AbortController();
    app.innerHTML=template(conf,id,this.opts);
    if(this.walk)this.editor=new Editor(this);
    this.roles=new ModelRoles($(".roleStrip"));
    this.practice=new Practice(this);
    this.bind();
    counter.install(this);
    this.connect(false,this.entry?.token);
    this.entry=null;
    this.idle=setInterval(()=>this.send("ping"),55000);
  }
  attach(target,type,fn){
    target.addEventListener(type,fn,{signal:this.handlers.signal});
  }
  bind(){
    $("#run").onclick=()=>this.toggle();
    $("#lite").onclick=async()=>{
      if(!this.viewer||!this.ready||this.switching)return;
      this.switching=true;
      this.pause();
      $("#lite").disabled=true;
      try{
        const prev=this.viewer;
        this.lite=!prev.lite;
        await this.makeView();
        if(prev!==this.viewer)prev.dispose();
        if(this.disposed)return;
        this.setView(this.view,false);
        if(this.shown)this.paint(this.shown,true);
      }finally{this.switching=false;if(!this.disposed)$("#lite").disabled=false}
    };
    $("#reset").onclick=()=>this.connect(!this.paused);
    $("#single").onclick=()=>this.step();
    $("#branch").onclick=()=>this.branch();
    $("#return").onclick=()=>this.resume();
    $("#save").onclick=()=>this.save();
    installReel(this);
    if($("#pin"))$("#pin").onclick=()=>{
      if(!this.ready||this.skipping||this.latest?.result||this.browsing)return;
      this.pause();
      this.send("bookmark");
    };
    $("#hand").onclick=()=>this.interact(this.latest?.mode==="manual"?"auto":"manual");
    $("#strategy").onclick=()=>{
      this.pause();
      modal("当前任务的控制策略",this.strategyNotes()+
        '<h3>当前实现</h3><p>'+this.physicalNotes()+'</p>'+
        '<h3>做一次对照</h3><p>'+this.idea()+'</p><h3>怎么看预测曲线</h3><p>JEPA 根据过去三帧和控制指令预测后续状态的表示。曲线是预测误差与校准阈值的比值。橙色表示超过 1 倍，仅观察时不会改变动作。该比值不代表失败概率。</p>');
    };
    $("#seek").oninput=()=>this.review(Number($("#seek").value));
    $("#policy").onchange=()=>{
      this.opts.mode=$("#policy").value;
      if(this.opts.mode==="coach"&&this.opts.challenge==="normal")this.opts.challenge=$("#challenge").value=this.conf.practice[this.id].task;
      this.connect(false);
      $("#policy").blur();
    };
    if($("#cupPrediction"))$("#cupPrediction").onchange=()=>{
      $("#cupPrediction").blur();
      this.connect(true);
    };
    $("#challenge").onchange=()=>{
      const was=this.hall||this.team;
      this.opts.challenge=$("#challenge").value;
      if(!this.hall||this.opts.challenge!=="studio")this.opts.grid=undefined;
      if((this.hall||this.team)!==was)this.view=this.hall||this.team?"wide":"follow";
      if(this.id==="arm"||this.walk||this.piano){
        const allowed=modes(this.id,this.conf,this.opts.challenge);
        if(!Object.hasOwn(allowed,this.opts.mode))this.opts.mode=Object.keys(allowed)[0];
        $("#policy").innerHTML=options(allowed,this.opts.mode);
      }
      this.connect(false);
      $("#challenge").blur();
    };
    $("#seed").onchange=()=>{
      const val=cap(Math.floor(Number($("#seed").value)||0),0,9999);
      if(val!==this.opts.seed){this.opts.seed=val;this.connect(false)}
      $("#seed").value=val;
      $("#seed").blur();
    };
    $("#seed").onkeydown=e=>{if(e.key==="Enter")e.target.blur()};
    $("#nextSeed").onclick=()=>{this.opts.seed=(this.opts.seed+1)%10000;this.connect(false)};
    $("#speed").onchange=()=>{
      this.opts.speed=Number($("#speed").value);
      this.send("speed",this.opts.speed);
      $("#speed").blur();
    };
    $("#full").onclick=async()=>{
      const el=$("#viewport");
      try{
        if(document.fullscreenElement)await document.exitFullscreen();
        else if(el.requestFullscreen)await el.requestFullscreen();
        else el.classList.toggle("expanded");
      }catch{el.classList.toggle("expanded")}
    };
    if($("#trail"))$("#trail").onclick=()=>{
      if(!this.viewer)return;
      this.viewer.path=!this.viewer.path;
      $("#trail").classList.toggle("active",this.viewer.path);
      this.viewer.draw(this.shown);
    };
    $$("[data-view]").forEach(b=>b.onclick=()=>this.setView(b.dataset.view));
    for(const [name] of controls[this.id])$("#"+name).onclick=()=>this.interact(name);
    $$(".keyPad button").forEach(btn=>this.hold(btn,btn.dataset.k));
    this.attach(window,"pointercancel",()=>this.clearKeys());
    this.attach(window,"pointerup",e=>this.pointerRelease(e.pointerId));
    this.attach(window,"keydown",e=>{if(e.key==="Escape")$("#viewport")?.classList.remove("expanded")});
  }
  get team(){return this.id==="g1"&&this.opts?.challenge?.startsWith("relay")}
  get righting(){return this.id==="g1"&&this.opts?.challenge==="kitchen-right"}
  get leaving(){return this.id==="g1"&&this.opts?.challenge==="kitchen-restore"}
  get fingers(){return this.id==="g1"&&this.opts?.challenge==="kitchen-watch"}
  get kitchen(){return this.id==="g1"&&counter.kitchen(this.opts?.challenge)}
  get cart(){return this.id==="g1"&&this.opts.challenge.startsWith("cart")}
  get hall(){return this.walk&&hallTask(this.opts?.challenge)}
  pack(){return this.team?this.conf.relay:this.kitchen?this.conf.kitchen:this.info.geometry==="cart"?this.conf.cart:this.conf.halls?.[this.info.geometry]||this.conf.packs[this.id]}
  strategyNotes(){
    const mode=this.opts.mode,manual=this.shown?.mode==="manual";
    const plan=["flash","coach","rua"].includes(mode);
    const local=this.team?"踏板和闸门信号触发双机协作，两台机器人各有一套步态网络。":
      this.hall?"仓库用 A* 搜索四邻接路线，位置由仿真里程计提供。":
      this.cart?"推车由本地技能完成，步态预测器只观察运动偏差。":
      this.righting?"侧夹扶杯由本地技能完成，掌根碰门会主动停止。":
      this.leaving?"复查杯垫和把手信号，决定是否重新夹杯或补关门。":
      this.fingers?mode==="flash"?"闭爪时用手指 JEPA 判断是否采纳恢复建议。":
        mode==="coach"?"你决定起杯动作。可展开离线建议，也可请求本机推理。":
        mode==="jepa"?"只用手指 JEPA 判断。超限就重抓。":"本局用间距、几何或固定动作策略，手指 JEPA 只观察。":
      this.kitchen?"G1 复用桌面家务任务，抓取与滑门复查依赖测距与接触信号。":
      mode==="rua"?"首次抓取时先查 Fast-RUA 缓存，未匹配或正反序分歧才由 JEPA 阈值决定。":
      mode==="coach"?"练习会在关键时刻暂停。最终动作由你选择。":"实时执行使用本地控制器。切换策略会保留初态编号并重新开局。";
    const header=plan?narrative(this.conf,this.kitchen?"home":this.id):"";
    const idle=!this.fingers&&this.id!=="home"&&!(this.piano&&!registers.available(this.opts.challenge));
    return header+'<p>'+safe(local)+'</p>'+
      (plan?'<p>预案在开局时读取，运行中不会请求 Flash。</p>':'<p>当前策略没有采用 Flash 预案。</p>')+
      (idle?'<p>本任务的 JEPA 只观察，不使用 Fast-RUA。</p>':"")+
      (manual?'<p>当前已手动接管，交还自动后才会继续执行策略。</p>':"");
  }
  idea(){
    if(this.team)return "在信号延迟情境选初态 0。比较“收到信号就走”和“按消息时效接力”，或者按 X 改为驾驶另一台。用 W S 前进后退、A D 转向、Q E 平移，按 G 让 G1 伸手。点击交还自动恢复当前策略。";
    if(this.piano&&registers.available(this.opts.challenge))return "自由演奏时用每只手的箭头移动一个白键，点白键切换到里侧的黑键。也可以选择 MIDI ↑ 试弹自己的旋律。下方有短横线的位置没有黑键。";
    if(this.righting)return '快进到“做判断”，先试保持柜门关闭。观察掌根和把手的接触，再回到上次决定。也可以看<a href="#/pair?case=right">两种动作的同步对照</a>。';
    if(this.leaving)return '先快进到“做判断”。第 949 帧读取杯垫相机和把手位置。试试初态 0、1、2、3、4、5，再看<a href="#/pair?case=restore">两项同时失效时的处理</a>。';
    if(this.fingers)return "点击“做判断”快进，观察闭爪前后两张合成俯视图。橙色是杯子，蓝色是两指。先自行选择动作，或试算三个分支，再看完整结局。初态 0 和 3 的间距相同，查看杯子相对两指的位置。";
    if(this.kitchen)return "先点“夹杯”或“复查”快进，计算会逐帧进行，仍能回退。用 W S 前后、A D 左右、Q E 上下移动右手。空格继续，G 开合。只做一次会保留测量，但没有重夹与补关门。";
    if(this.hall)return "点地图改目的地、放置或移走货箱。换成另一台机器人会从起点重跑当前布局。找色标时，机器人会先靠近最近的未知标记，识别后更新搜索路线。";
    if(this.cart)return "在快速和阻力突增两种情境下比较“按指令速度计时”和“看车速停车”。后一种用车道测距器估算松手后的滑行距离。"+(this.conf.cart_study?'<a href="/api/cart-study" download="g1-docking.json">下载 360 局记录</a>':"");
    if(this.id==="arm"&&this.opts.challenge.startsWith("gate-"))return "在 256 个抽屉布局上，分别用观测除以目标行程和物理全程学习两个复查阈值。把两者直接用在按钮上，看看哪些已经达标的按压会被多做一遍。三个新布局任务都只允许补做一次。";
    if(this.id==="g1"&&["resist","offset","station"].includes(this.opts.challenge))return "将面板挪远，试试只重试手臂。再用离线方案，看它如何测距、靠近和重新按下。换成“按键卡住一次”，它会根据首次碰触的行程选择只重试手臂。";
    if(this.walk&&["far","late"].includes(this.opts.challenge))return "初态 4 的“岔路测距中断”可以试试等待的价值。默认转向后使用最新可见读数。切到 Go2 学习策略，读数太旧时它会多停留 0.84 秒再确认。用“未见布局”检验共享阈值。";
    if(this.walk)return "先用初态 0 运行途中封路，再选“等时转向”。两次转向时长相同，后者不会根据实测结果改道。换为奇数初态，预选左路也可能成功。";
    if(this.id==="home"&&this.opts.mode==="rua")return "可切换“连续取放”和“托盘突然滑动”。预计算覆盖初态 0–7、440–455。Fast-RUA 看两张旧的腕部图和状态预测器最近的峰值，从复测与沿用杯位中选一项。两次候选顺序不一致或输入不在库中时，退回本地预测门控。";
    if(this.id==="home")return "试试“全流程 · 两次意外”。柜门从关闭开始，托盘会在找杯后移位，撤手时门又回弹。看反馈策略会不会只修复失败的子目标。";
    if(this.id==="arm")return "选择“抽屉回弹”，比较撤手后复查和只做一遍的差别。初态 1 起会改变滑轨的初始位置。";
    return "比较“漏音就跳过”和“总是补弹”。默认曲有两次指令阻塞，分别为 80 和 240 ms。按对音高但超过匹配窗口，既漏掉原音又多一个起音。";
  }
  physicalNotes(){
    if(this.team)return "Go2 必须实际压下弹簧踏板超过 2.9 mm。G1 进入门下时，模拟光幕暂时阻止关门并传出信号，收到信号的 Go2 可以提前出发。时效策略沿用导航训练的 160 ms 阈值，消息过旧就等 G1 右手按到 9 mm 再出发。最后要求两台都在各自的终点内站稳，全程无碰撞或跌倒。";
    if(this.piano&&registers.available(this.opts.challenge))return "双臂各五个关节由逆运动学控制，每根手指有两处关节。88 个琴键全部独立计分。左右手一起能覆盖 E2 到 E6。谱面按换位时间选择指法，当前无法弹奏同一只手同时压黑键和白键的组合。未覆盖的目标保留在分母中。旧版钢琴 JEPA 只做观察。";
    if(this.fingers)return "手指 JEPA 根据三帧手指位置、速度和目标宽度，预测 120 ms 后的表示。闭爪结束后分数冻结。联动策略只在超限时检查 Fast-RUA 两个候选顺序的建议。分歧、缺记录或实测不符时改用几何规则。";
    if(this.kitchen)return "G1 的右腕加装双轴转接和双指平行夹具。脚踝与身体都没有固定。杯体是带平侧面的自由刚体，夹持靠接触力。杯位由模拟分割与深度读出，手臂跟踪手写的分段轨迹。离场时检查杯底和杯垫中心误差小于 41 mm、门已推过 260 mm 且 G1 后退超过 435 mm。";
    if(this.hall)return "机器人拿到出发地图和候选地点。前方约 99°、2.86 米内的射线测量用来了解货箱变化。色标只有在 2.34 米内、朝向合适且未遮挡时，才能通过仿真分割编号辨认。编辑地图可以看到真实货箱，淡橙色的是机器人尚未发现的。";
    if(this.cart)return "G1 用步态网络和双臂位置控制推动四个无动力车轮。双手都要触碰推杆。停车后要求车台四角在绿线内，速度低于 3.7 cm/s，双手离开且人站稳。默认计时 6.96 秒，速度修正方案从启动延迟后按指令速度等比例缩短推进时间。";
    if(this.walk)return "低层步态由"+(this.id==="go2"?" Safe Robotics Lab 的 Go2 PPO 策略":" Unitree 的 G1 循环策略和上肢位置控制")+"驱动，导航使用仿真位姿和局部测距。封路试验确定中路与一侧被挡，转身检查左侧。路障可能在读数中断时换侧。Go2 和 G1 学习策略只依赖最近有效读数的时间，训练时比较成对回合结局与代价。没有训练通用视觉导航。";
    if(this.piano)return "G1 在重力下站立，十指作用于带弹簧的键体。真实按键行程触发起音，网页用合成音色发声。当前十指各对应一个白键，尚无跨手位指法。Flash 方案在首帧漏音后用预测偏差决定是否继续尝试。";
    return "七自由度 Panda 使用逆运动学与位置伺服，成功判定来自接触和实际行程。"+(this.id==="home"?"腕部 47 × 47 射线图通过合成分割和深度估计杯心。杯子是自由刚体，依靠摩擦抓持。柜体上方敞开。JEPA 阈值策略在下降前查看最近 19 帧，只有超限才复测。":"反馈策略通过固定视角的合成分割和深度定位拉手与按钮。接近轨迹和任务顺序由程序给定。用“家具换位置”检验依赖标称位置的单次轨迹。");
  }
  send(op,value){
    if(this.socket?.readyState===WebSocket.OPEN)this.socket.send(JSON.stringify({op,value}));
  }
  updateURL(){
    const url=new URLSearchParams({seed:this.opts.seed,mode:this.opts.mode,task:this.opts.challenge});
    if(this.opts.prediction)url.set("prediction",this.opts.prediction);
    if(this.lite)url.set("view","lite");
    if(this.hall&&this.opts.grid)url.set("grid",this.opts.grid.join("."));
    if(this.piano&&this.opts.challenge==="custom")url.set("phrase",[this.phrase.step,...this.phrase.columns].join("."));
    history.replaceState(null,"","#/"+this.id+"?"+url.toString());
  }
  commitMidi(score){
    this.score=score;
    try{sessionStorage.setItem("localPiano",JSON.stringify(score))}catch{}
    setups.piano.midi="移手 · 导入的乐谱";
    this.opts.challenge="midi";
    this.opts.mode="flash";
    $("#challenge").innerHTML=options(setups.piano,"midi");
    $("#policy").innerHTML=options(modes(this.id,this.conf,"midi"),"flash");
    this.connect(false);
  }
  commitPhrase(phrase){
    this.phrase=phrase;
    this.opts.challenge=$("#challenge").value="custom";
    const allowed=modes(this.id,this.conf,"custom");
    if(this.opts.mode==="manual"||!Object.hasOwn(allowed,this.opts.mode))this.opts.mode="flash";
    $("#policy").innerHTML=options(allowed,this.opts.mode);
    this.connect(false);
  }
  enable(on) {
    this.ready=on;
    for(const id of ["run","single","save","hand","branch","return",...controls[this.id].map(x=>x[0])])$("#"+id).disabled=!on;
    $("#seek").disabled=!on;
    if($("#pin"))$("#pin").disabled=!on;
    if(this.piano)for(const b of [$("#compose"),$("#sound"),$("#midi"),$("#readMidi")])b.disabled=!on;
  }
  async connect(autostart,resume=null){
    this.rescue=resume||null;
    this.lastRescue=this.rescue?this.lastRescue:null;
    this.requestAt=null;
    const epoch=++this.epoch;
    this.clearKeys();
    if(this.id==="home"){
      const coach=this.opts.mode==="coach";
      $("#cupMode").hidden=!coach;
      if(coach)this.opts.prediction=$("#cupPrediction").value;
      else delete this.opts.prediction;
    }
    this.practice.reset();
    this.roles.reset(this.id,this.opts.challenge,this.opts.seed);
    $("#telemetry").hidden=true;
    if($("#sense"))$("#sense").hidden=true;
    this.history=[];
    this.logs=[];
    this.prevLog="";
    this.browsing=false;
    this.starting=false;
    this.latest=null;
    this.skipping=false;
    this.shown=null;
    this.paused=true;
    this.cursor=0;
    this.socket?.close();
    this.instrument?.audio.off();
    this.enable(false);
    $("#seed").value=this.opts.seed;
    this.updateURL();
    $("#splash").hidden=false;
    $("#splash").innerHTML='<i class="spinner"></i><b>正在准备仿真</b>';
    $("#log").replaceChildren();
    $("#zTitle").textContent="";
    $("#zNote").textContent="";
    $("#return").hidden=$("#branch").hidden=true;
    $("#beacon").hidden=true;
    $("#stateChip").textContent="连接中";
    this.runButton();
    const transfer=epoch===1?accept(this.id):null;
    const ws=this.socket=transfer?.socket||new WebSocket((location.protocol==="https:"?"wss://":"ws://")+location.host+"/live");
    ws.onopen=()=>ws.send(JSON.stringify(resume?{scene:this.id,resume}:{scene:this.id,...this.opts,score:this.piano&&this.opts.challenge==="midi"?this.score:undefined,
      phrase:this.piano&&this.opts.challenge==="custom"?this.phrase:undefined}));
    ws.onmessage=async event=>{
      if(epoch!==this.epoch||this.disposed)return;
      try{
        const msg=JSON.parse(event.data);
        if(msg.type==="pong")return;
        if(msg.type==="backup"){this.rescue=msg.save.token;this.lastRescue=msg.save.frame;return}
        if(msg.type==="expired"){
          drop(resume);
          this.rescue=null;
          toast("存档已过期或服务已重启。将从相同初态开新局。");
          this.connect(false);return
        }
        if(msg.save)remember(this,msg.save);
        if(counter.burst(this,msg))return;
        if(msg.type==="practice"){this.practice.report(msg);return}
        if(msg.type==="warning"){toast(msg.text);return}
        if(msg.type==="ready"){
          this.info=msg.info;
          if(this.info.prediction && this.opts.prediction!==this.info.prediction){
            this.opts.prediction=$("#cupPrediction").value=this.info.prediction;
            this.updateURL();
            toast("预测器不可用，已关闭 JEPA。仍可选择沿用或复测。");
          }
          if(this.rendering)await this.rendering;
          if(epoch!==this.epoch||this.disposed)return;
          if(this.viewer&&this.geometry!==this.info.geometry){
            this.viewer.dispose();this.viewer=null;
          }
          if(!this.viewer){
            this.geometry=this.info.geometry;
            this.rendering=this.makeView().finally(()=>{this.rendering=null});
            await this.rendering;
          }
          if(epoch!==this.epoch||this.disposed)return;
          if(this.piano){
            const previous=this.instrument;
            previous?.dispose();
            this.instrument=new Instrument(this,this.info);
          }
          this.ready=true;
          this.enable(true);
          this.buildSteps();
          this.setView(this.view,false);
          $("#splash").hidden=true;
          network(true);
          if(transfer){
            this.history=transfer.history.filter(s=>s.f<msg.state.f);
            for(const state of this.history)this.instrument?.record(state,false);
            toast("已带入第 "+msg.state.f+" 帧，按空格继续或点击手动接管");
          }
          this.receive(msg);
          if(msg.resumed)toast("从第 "+msg.state.f+" 帧续玩。按键已松开，按空格继续。");
          if(this.opts.speed!==1)this.send("speed",this.opts.speed);
          if(epoch===1&&this.skipAtStart&&!msg.resumed&&!transfer){
            const mark=$('[data-skip="'+this.skipAtStart+'"]');
            if(mark){mark.click();return}
          }
          if(autostart||epoch===1&&this.playToChoice&&!msg.resumed&&!transfer)this.play();
          return;
        }
        this.receive(msg);
      }catch(e){
        console.error(e);
        this.problem("当前场景加载失败。"+e.message);
      }
    };
    ws.onclose=()=>{
      if(epoch!==this.epoch||this.disposed)return;
      const frame=this.lastRescue==null?"最近的自动存档":"第 "+this.lastRescue+" 帧";
      this.problem(this.rescue?"连接已断开。恢复 SSH 转发后，可从"+frame+"续玩。":"仿真连接已断开。重新连接会创建新回合。",this.rescue);
    };
    if(transfer)this.send("join");
  }
  async makeView(){
    let renderer;
    const info=this.info,pack=this.pack();
    try{
      if(this.lite)throw new Error("2D");
      const {Stage}=await import("./viewer.js");
      if(this.disposed)return;
      renderer=new Stage($("#stage"),{view:this.view});
      await renderer.open(info,pack.sha);
    }catch(e){
      renderer?.dispose();
      if(this.disposed)return;
      if(!this.lite)console.warn("使用二维视图",e.message);
      const {Schematic}=await import("./schematic.js");
      if(this.disposed)return;
      renderer=new Schematic($("#stage"),info);
      if(!this.lite)toast("三维渲染暂不可用，已切换至实时二维视图");
    }
    if(this.disposed){renderer?.dispose();return}
    this.viewer=renderer;
    this.lite=!!renderer.lite;
    this.updateURL();
    $$("[data-view]").forEach(b=>b.hidden=this.lite);
    $("#dragTip").textContent=this.lite?"二维观察视图":this.view==="driver"?"视角跟随朝向":"拖动旋转 · 滚轮缩放";
    $("#lite").textContent=this.lite?"三维":"二维";
  }
  problem(text,rescue=null){
    if(this.disposed)return;
    this.enable(false);
    this.instrument?.audio.off();
    network(false);
    $("#splash").hidden=false;
    $("#splash").innerHTML='<p>'+safe(text)+'</p>'+button("recover","重新连接","repeat");
    if(rescue){
      $("#splash").insertAdjacentHTML("beforeend",button("restore","恢复进度","play","green"));
      $("#restore").onclick=()=>this.connect(false,rescue);
      $("#recover span").textContent="重新开局";
    }
    $("#recover").onclick=()=>this.connect(false);
  }
  receive(msg){
    if(!this.ready)return;
    const s=msg.state,prev=this.latest;
    if(!s)return;
    if(msg.type==="branch"){
      this.browsing=false;
      this.logs=[];
      this.history=this.history.filter(x=>x.f<s.f);
      this.viewer.trace=[];
      this.prevLog="";
      toast("已恢复到 "+ftime(s.t)+"，可以换个操作");
    }
    this.latest=s;
    if(this.conf.saves&&!s.result&&(s.f>0&&(msg.type==="branch"||msg.type==="landing"||s.question||s.f%50===0||msg.paused&&msg.type==="status"))){
      if(this.requestAt!==s.f||s.question||msg.type==="branch"){
        this.requestAt=s.f;this.send("backup")
      }
    }
    this.paused=msg.paused;
    this.starting=false;
    this.earliest=msg.oldest;
    if(!this.history.length||this.history.at(-1).f<s.f)this.history.push(s);
    else this.history[this.history.length-1]=s;
    if(this.history.length>2075)this.history.splice(0,75);
    if(s.log?.length)this.logs.push(...s.log);
    if(this.logs.length>420)this.logs.splice(0,this.logs.length-420);
    this.practice.track(msg);
    if(!this.browsing)this.paint(s,msg.type==="branch"||msg.type==="landing"||!prev);
    else this.timebar();
    if(this.piano&&prev?.f!==s.f)this.instrument?.record(s,msg.type==="branch");
    if(this.piano&&prev?.f!==s.f&&!this.browsing&&msg.type==="frame")this.instrument?.play(s);
    if(msg.type==="branch"||s.result||s.question||msg.paused&&msg.type==="status")this.instrument?.audio.off();
    if(s.result)this.clearKeys();
    this.runButton();
  }
  buildSteps(){
    if(this.walk){
      this.editor.start();
      const meta=inventory[this.id];
      $("#kitchenSteps").hidden=!this.kitchen;
      $("#relayLine").hidden=!this.team;
      $("#tools").classList.toggle("tandem",!!this.team);
      if(this.kitchen)counter.bookmarks(this.info);
      $(".taskHead .ver").textContent=this.team?"协作":this.kitchen?"V1.0":meta.v;
      $(".taskHead .robot").textContent=this.team?"Go2 + G1":this.kitchen?"G1 · 双指夹具":meta.body;
      $$("#pad [data-k]").forEach((btn,i)=>{btn.lastChild.textContent=(this.kitchen?["上升","前移","下降","左移","后移","右移"]:["左移","前进","右移","左转","后退","右转"])[i]});
      $(".taskHead h1").textContent=this.team||this.kitchen||this.hall?this.info.title:this.cart?"双手推车入库":meta.name;
      $(".taskStart p").textContent=this.team?"Go2 踩住踏板，G1 过闸按键。尝试让 Go2 提早离开，按 X 切换驾驶，再把两台都送到各自的终点。":this.righting?"杯子横倒后，夹具需要从侧面抓住杯身。点击“做判断”观察门把手，再决定怎么转腕。":this.leaving?"先取杯，再合门。点击“做判断”快进到离场前，根据桌面与把手的读数决定要不要重做。":this.fingers?"点下方“做判断”跳到第 546 帧。看橙色杯子与两根蓝色夹指的位置，选择起杯动作。":this.kitchen?(this.info.entry?(this.opts.challenge==="kitchen-full"?"第一次夹杯会卡住，放杯后门会弹开。快进到开门、重夹或复查，接管右手。":"走到柜前拨开滑门，取杯放稳再关好门。可快进并接管右手。"):"从过道走到杯柜，夹杯、关门、复查后退场。快进到任一步，接管右手。"):this.hall?this.info.objective+"。可随时接管、推机器人或加入新货箱。":this.cart?"双手接触横杆，松手后让四轮车稳稳停入绿色库位。":meta.mission;
      for(const [name,label] of controls[this.id]){
        const b=$("#"+name);
        if(this.team){
          const caption={scan:"切换至 G1",bump:"推一下",disturb:"离开踏板",reopen:"延迟信号",press:"G1 按键",lock:"卡住按键"}[name];
          b.hidden=!caption;
          if(caption){$("span",b).textContent=caption;b.title=caption;b.setAttribute("aria-label",caption)}
          continue;
        }
        const extra=["disturb","reopen","grip"].includes(name);
        b.hidden=this.kitchen?!(extra||name==="bump"||this.leaving&&name==="press"):extra||(this.hall?!["bump","scan"].includes(name):this.cart&&["block_left","block_right","scan"].includes(name));
        const text=this.leaving&&name==="press"?"碰杯底":this.hall&&name==="scan"?"扫描周围":this.cart?({press:"伸手 / 收手",lock:"增加阻力",bump:"推一下 G1"}[name]||label):label;
        $("span",b).textContent=text;b.title=text;b.setAttribute("aria-label",text);
      }
    }
    $("#steps").innerHTML=this.info.steps.map((x,i)=>'<div class="step"><i>'+(i+1)+'</i><span>'+safe(x)+'</span></div>').join("");
    this.stepEls=$$("#steps .step");
    this.lastSteps="";
    this.lastStats="";
    this.lastBadge="";
    this.lastPad=null;
  }
  setView(mode,animate=true){
    this.view=mode;
    this.viewer?.view(mode,animate);
    if(this.walk&&this.shown)this.map(this.shown);
    $("#dragTip").textContent=this.lite?"二维观察视图":mode==="driver"?"视角跟随朝向":"拖动旋转 · 滚轮缩放";
    $$("[data-view]").forEach(b=>b.classList.toggle("active",b.dataset.view===mode));
  }
  paint(s,reset){
    this.shown=s;
    this.cursor=s.f;
    this.viewer.draw(s,reset);
    this.evidence(s,this.roles.paint(this.info,s,this.logs,this.practice));
    const stage=Math.min(this.info.steps.length-1,s.stage);
    const flags=this.stepEls.map((_,i)=>{
      if(s.result==="success")return "ok";
      if(s.checks?.[i])return "ok";
      if(i===stage)return s.result?"failed":"active";
      return i<stage?(s.checks?"failed":"ok"):"";
    });
    const sig=flags.join("/");
    if(sig!==this.lastSteps){
      this.stepEls.forEach((el,i)=>{
        el.className="step "+flags[i];
        el.firstChild.innerHTML=flags[i]==="ok"?ico("check",12):flags[i]==="failed"?ico("cross",12):i+1;
      });
      this.lastSteps=sig;
    }
    $("#zStage").textContent=s.result==="success"?"✓":s.result?"!":String(stage+1).padStart(2,"0");
    $("#zTitle").textContent=s.label;
    $("#zNote").textContent=s.note;
    $("#heroLabel").className=s.result;
    const alert=$("#beacon");
    alert.hidden=!s.alert||this.browsing;
    alert.textContent=s.alert;
    const chip=$("#stateChip");
    const kind=this.browsing?"history":s.result||(this.paused?"paused":"live");
    const badge={history:"历史回看",miss:"未完成",success:"已完成",paused:s.f?"已暂停":"准备就绪",live:s.mode==="manual"?"手动控制":"运行中"}[kind];
    if(this.lastBadge!==badge){
      chip.className="stateChip "+kind;
      chip.innerHTML="<i></i>"+badge;
      this.lastBadge=badge;
    }
    if(s.metrics){
      const key=JSON.stringify(s.metrics);
      if(this.lastStats!==key){
        $("#stats").innerHTML=s.metrics.map(([k,v,unit,ratio])=>'<div><span>'+safe(metricLabel(k))+'</span><b>'+safe(v)+'<em>'+safe(unit)+'</em></b>'+(ratio==null?"":'<i><i style="width:'+100*ratio+'%"></i></i>')+'</div>').join("");
        this.lastStats=key;
      }
    }
    this.timebar();
    const records=this.logs.filter(x=>x[1]<=s.f).reverse();
    const lid=String(records[0]?.[0])+"/"+records.length;
    if(lid!==this.prevLog){
      $("#logTotal").textContent=records.length+" 条";
      $("#log").innerHTML=records.slice(0,40).map(([serial,frame,h,d,type])=>'<button class="entry '+type+'" data-jump="'+frame+'" title="回看此刻"><i></i><div><b>'+safe(h)+'</b><p>'+safe(d)+'</p></div><time>'+ftime(.04*frame).slice(0,5)+'</time></button>').join("");
      $$("#log button").forEach(b=>b.onclick=()=>this.review(Number(b.dataset.jump)));
      this.prevLog=lid;
    }
    this.tools(s);
    if(this.walk)this.map(s);
    this.instrument?.paint(s);
  }

  evidence(s,jepa){
    const view=$("#sense"), obs=s.optic;
    if(view){
      view.hidden=!obs;
      if(obs&&obs.rgb!==this.lastRaster){
        this.lastRaster=obs.rgb;
        paintRaster($("#sense canvas"),obs);
      }
      if(obs){
        $("#sense strong").textContent=(obs.kind==="cup"?"腕部":"顶视")+" · "+obs.label;
        $("#sense span").textContent=((obs.capture_tick??obs.tick)*.04).toFixed(2)+" s   ·   "+obs.pixels+" 点";
        view.title="最近一次采样，目标表面位置 (m) "+obs.at.join(", ")+"。合成分割已遮罩机械臂。";
      }
    }
    const widget=$("#telemetry"), pred=s.forecast;
    widget.hidden=!pred;
    if(!pred)return;
    if(!widget.firstChild){
      widget.innerHTML='<div><b>State-JEPA</b><small></small></div><canvas width="286" height="50" aria-label="最近的预测残差与标定阈值之比"></canvas><output></output>';
      widget.title="线条表示最近 2.4 秒的预测误差与校准阈值之比。超过 1 时亮橙色，训练分布之外也可能出现。";
    }
    $("#telemetry b").textContent=s.finger?"手指 JEPA":"State-JEPA";
    $("#telemetry small").textContent=pred.horizon*40+" ms · "+(s.finger?.frame?"闭爪后冻结":jepa);
    $("#telemetry output").textContent=ratioText(pred)||(s.finger?"等待闭爪":"预热");
    widget.classList.toggle("hot",pred.alarm);
    const c=$("#telemetry canvas").getContext("2d"),a=pred.raw_recent??pred.recent;
    const ceiling=pred.raw_recent?Math.max(2.15,...a):2.15;
    const x=i=>284-(a.length-1-i)*4.76,y=v=>46-43*Math.min(1,v/ceiling);
    c.clearRect(0,0,286,50);
    c.save();c.setLineDash([6,5]);c.strokeStyle="#9eaea4";c.beginPath();c.moveTo(0,y(1));c.lineTo(286,y(1));c.stroke();c.restore();
    c.lineWidth=2.8;c.lineCap="round";
    for(let i=1;i<a.length;i++){
      c.beginPath();c.moveTo(x(i-1),y(a[i-1]));c.lineTo(x(i),y(a[i]));
      c.strokeStyle=a[i]>1?"#df7736":"#10916f";c.stroke();
    }
  }
  map(s){
    const canvas=$("#map");
    canvas.hidden=this.lite||this.view==="wide"||this.view==="top";
    if(canvas.hidden)return;
    const c=canvas.getContext("2d");
    c.clearRect(0,0,350,166);
    if(s.kitchen){
      if((this.view==="close"&&!s.kitchen.can)||this.view==="driver"){canvas.hidden=true;return}
      counter.mapKitchen(c,350,166,s);return
    }
    if(s.relay){drawTeam(c,350,166,s);return}
    if(s.hall){drawFloor(c,350,166,s);return}
    const x=u=>58+u*41,y=v=>83-v*31;
    c.fillStyle="#afc7bd";
    if(s.cart){
      c.fillRect(x(s.cart.goal)-21,y(0)-15,42,30);
      c.fillStyle="#bf713b";
      c.save();c.translate(x(s.cart.p[0]),y(s.cart.p[1]));c.rotate(-s.cart.yaw);c.fillRect(-14,-8,28,16);c.restore();
    }else{c.beginPath();c.arc(x(5.58),y(0),15,0,2*Math.PI);c.fill()}
    if(s.gate){
      c.fillStyle="#df8444";
      for(const name of ["middle","side"]){
        const at=this.viewer.wire?.roots?.find(b=>b.name===name)?.position;
        if(at){c.fillRect(x(at.x)-10,y(at.y)-23,20,46)}
      }
    }
    if(s.route?.length&&s.mode!=="manual"){
      c.lineWidth=2.3;
      c.strokeStyle="#3c9883";c.setLineDash([5,4]);
      c.beginPath();c.moveTo(x(s.tip[0]),y(s.tip[1]));
      for(const p of s.route)c.lineTo(x(p[0]),y(p[1]));
      c.stroke();c.setLineDash([]);
    }
    c.save();
    c.translate(x(s.tip[0]),y(s.tip[1]));c.rotate(-s.yaw);
    c.fillStyle="#083f3c";c.beginPath();
    c.moveTo(16,0);c.lineTo(-9,-9);c.lineTo(-6,0);c.lineTo(-9,9);c.closePath();c.fill();
    c.restore();
  }
  timebar(){
    if(!this.latest||!this.shown)return;
    const seek=$("#seek");
    $("#elapsed").textContent=ftime(this.shown.t);
    $("#endTime").textContent=ftime(this.latest.t);
    const first=Math.max(this.earliest||0,this.history[0]?.f||0);
    seek.min=first;
    seek.max=Math.max(first+1,this.latest.f);
    seek.disabled=this.latest.f<=first;
    seek.value=this.cursor;
    seek.style.setProperty("--val",100*(this.cursor-first)/Math.max(1,this.latest.f-first)+"%");
    $("#return").hidden=$("#branch").hidden=!this.browsing;
    $("#lite").hidden=this.browsing;
    $("#dragTip").hidden=this.browsing;
    $("#branch").disabled=this.cursor>=this.latest.f;
  }
  tools(s){
    const manual=s.mode==="manual";
    const disable=!!s.result||this.browsing||!!this.practice.due;
    if($("#pin"))$("#pin").disabled=!!s.result||this.browsing||!!this.skipping;
    if(s.kitchen)counter.updateSkipping(this);
    if(s.hall)this.editor.draw(s,disable);
    $("#hand").disabled=disable||(s.kitchen&&!s.kitchen.can)||(this.piano&&manual&&s.f>=this.info.music.frames-13);
    if(this.lastPad!==manual){
      this.lastPad=manual;
      $("#hand").innerHTML=ico(manual?"play":"hand",15)+(manual?"交还自动":this.piano?"自由弹奏":"手动接管");
      $("#hand").classList.toggle("active",manual);
      if($("#pad"))$("#pad").classList.toggle("lit",manual);
      $("#controlHint").textContent=s.registers?"左右手各有五个落点。自由演奏时可以换手位。MIDI ↑ 可读入本机乐谱。":this.kitchen?"站稳后，W S 前后，A D 左右，Q E 上下，G 夹放。接管时可单步，交还后按原任务继续。":this.hall?"按 W / S 前进后退，A / D 转向。按空格暂停，可以编辑布局。":this.cart?(manual?"按 W 推车，接近绿色区时提前松开，按 G 伸手或收手。交还自动会继续推进或收手。":"试试在行进中增加阻力，或按 W 接管。G 键切换手臂。"):manual?(this.piano?"左手 A S D F G，右手 H J K L 和分号键。可以同时按住多个键。":this.walk?"按住方向键位驾驶。点击“交还自动”从当前位置重新规划。":"按住键位移动，G 键开合。可以从当前位置把控制交还给自动策略。"):this.walk&&["late","far"].includes(this.opts.challenge)?"测距可能缺帧，路障可能换侧。按“再看一次”多观察 0.84 秒，或试试 Go2 学习策略。":describe[this.id];
    }
    if(s.relay){
      const r=s.relay,robot=r.pilot==="go2"?"Go2":"G1",other=robot==="Go2"?"G1":"Go2";
      const tags=[
        [r.pad?"踏板受压":r.waiting?"正在离板":"踏板松开",r.pad],
        [r.latched?"闸门常开":r.beam?"光幕占用":r.high?"允许通行":r.opening?"闸门升起":"闸门关闭",r.high],
        [r.rejected?"已拒绝 "+r.age*40+" ms":r.age!=null?"收到 "+r.age*40+" ms":r.sent!=null?"信号传输中":"等待信号",r.rejected?-1:r.age!=null],
        [r.latched?"按键成功":r.pressing?"正在伸手":"等待按键",r.latched]
      ];
      $$("#relayLine span").forEach((el,i)=>{
        el.textContent=tags[i][0];el.className=tags[i][1]===-1?"old":tags[i][1]?"on":"";
      });
      const swap=$("#scan"),text="切换至 "+other;
      $("span",swap).textContent=text;swap.title=text+" · X";swap.setAttribute("aria-label",text);
      $("#bump span").textContent="推一下 "+robot;
      $("#controlHint").textContent=(manual?"正在驾驶 ":"按方向键接管 ")+robot+"。X 切换驾驶，G 让 G1 伸手。另一台继续自动执行。";
    }
    for(const [name] of controls[this.id]){
      const off=this.team?(name==="disturb"&&(s.relay?.waiting>0||s.press)||name==="reopen"&&s.relay?.sent!=null||["lock","press"].includes(name)&&s.press||name==="press"&&s.relay?.pressing):this.kitchen?(name==="press"&&!s.restore?.can_nudge)||(["grip","disturb"].includes(name)&&!s.kitchen.can)||(name==="reopen"&&s.kitchen.fraction<.27):name==="scan"&&!s.canScan||name.startsWith("block")&&!s.canBlock||this.piano&&manual||name==="lock"&&s.press&&!s.cart;
      $("#"+name).disabled=disable||off;
    }
    $$(".ivory,#pad button").forEach(b=>b.disabled=disable||(s.kitchen&&!s.kitchen.can));
  }
  runButton(){
    const review=this.browsing;
    const end=this.latest?.result;
    this.practice.render();
    const label=this.practice.due?"选择动作":review?"回到当前播放":end?"再来一局":!this.paused?"暂停":this.latest?.f?"继续":"开始";
    if(label!==this.lastRun){
      $("#run").innerHTML=ico(review||this.paused?"play":"pause",16)+"<span>"+label+"</span>";
      $("#run").title=label+" · 空格";
      $("#run").setAttribute("aria-label",label);
      this.lastRun=label;
    }
    $("#single").disabled=!this.ready||!!this.practice.due||!!end&&!review;
  }
  review(f){
    if(!this.ready||!this.history.length)return;
    if(!this.paused&&!this.browsing)this.pause();
    let i=cap(f-this.history[0].f,0,this.history.length-1);
    const s=this.history[i];
    this.browsing=s.f!==this.latest.f;
    this.instrument?.audio.off();
    this.paint(s,true);
    this.runButton();
  }
  resume(){
    if(!this.latest)return;
    this.browsing=false;
    this.paint(this.latest,true);
    this.runButton();
  }
  branch(){
    if(this.browsing&&this.cursor<this.latest.f)this.send("rewind",this.cursor);
  }
  toggle(){
    if(!this.ready)return;
    if(this.browsing){this.resume();if(!this.latest.result&&!this.practice.due)this.play();return}
    if(this.practice.focus())return;
    if(this.latest?.result){this.connect(true);return}
    if(this.paused)this.play();else this.pause();
  }
  play(){
    if(this.ready&&!this.starting&&!this.latest?.result&&!this.practice.due){
      this.starting=true;
      this.instrument?.audio.unlock();
      this.send("play");
    }
  }
  pause(){
    if(!this.ready)return;
    this.clearKeys();
    this.instrument?.audio.off();
    if(!this.paused||this.starting)this.send("pause");
    this.starting=false;
  }
  step(){
    if(!this.ready)return;
    if(this.browsing){this.review(this.cursor+1);return}
    if(this.practice.focus())return;
    this.instrument?.audio.unlock();
    if(!this.latest.result)this.send("step");
  }
  interact(name){
    if(!this.ready||this.browsing||this.latest?.result||this.practice.due)return;
    if(this.team)name={scan:"switch",disturb:"release",reopen:"delay"}[name]||name;
    if(name==="switch")this.clearKeys();
    this.send(name);
    if(name==="auto"||name==="manual")this.clearKeys();
    if(this.paused&&name!=="manual")this.play();
  }
  press(k,on){
    if(!this.ready||this.browsing||this.latest?.result||this.practice.due)return;
    if(on&&this.kitchen&&!this.latest?.kitchen?.can)return;
    if(on&&this.latest?.registers&&this.instrument?.buttons["asdfghjkl;".indexOf(k)]?.disabled)return;
    if(this.keys.has(k)===on)return;
    if(on)this.keys.add(k);
    else this.keys.delete(k);
    this.send("keys",[...this.keys]);
    const el=$('#pad button[data-k="'+k+'"]');
    el?.classList.toggle("pressed",on);
    if(on&&this.paused)this.play();
  }
  key(e,on){
    const k=e.key.toLowerCase();
    if(!this.ready)return false;
    if(!on&&this.keys.has(k)){this.press(k,false);return true}
    if(!on)return false;
    if(!e.repeat&&this.practice.due&&["1","2","3"].includes(k))return this.practice.press(Number(k)-1);
    if(k==="u"&&$("#reel")){if(!e.repeat)$("#reel").click();return true}
    if(k==="p"&&$("#pin")){if(!e.repeat)$("#pin").click();return true}
    if(k===" "){if(!e.repeat)this.toggle();return true}
    if(k==="r"){if(!e.repeat)this.connect(!this.paused);return true}
    if(k==="."){this.step();return true}
    if(k==="arrowleft"||k==="arrowright"){
      if(k==="arrowleft")this.review(Math.max(this.earliest,this.cursor-5));
      else if(this.browsing)this.review(this.cursor+5);
      else this.step();
      return true;
    }
    if(this.team&&(k==="x"||k==="g")){if(!e.repeat)this.interact(k==="x"?"scan":"press");return true}
    if(this.kitchen&&k==="g"){if(!e.repeat&&this.latest?.kitchen?.can)this.interact("grip");return true}
    if(this.cart&&k==="g"){if(!e.repeat)this.interact("press");return true}
    if(!this.piano&&!this.walk&&k==="g"){
      if(!e.repeat)this.interact("grip");
      return true;
    }
    if(k.length===1&&(this.piano?"asdfghjkl;":"wasdqe").includes(k)){
      this.press(k,true);
      return true;
    }
    return false;
  }
  hold(b,k){
    b.onpointerdown=e=>{
      if(e.button!==0)return;
      e.preventDefault();
      b.setPointerCapture(e.pointerId);
      this.pointers.set(e.pointerId,k);
      this.press(k,true);
    };
    b.onlostpointercapture=e=>this.pointerRelease(e.pointerId);
    b.oncontextmenu=e=>e.preventDefault();
  }
  pointerRelease(id){
    const key=this.pointers.get(id);
    this.pointers.delete(id);
    if(key&&![...this.pointers.values()].includes(key))this.press(key,false);
  }
  clearKeys(){
    this.pointers.clear();
    if(this.keys.size)this.send("keys",[]);
    this.keys.clear();
    $$(".keyPad .pressed").forEach(b=>b.classList.remove("pressed"));
  }
  save(){
    if(!this.ready)return;
    const payload={schema:"embodied-trajectory/1",config:this.opts,scene:this.id,dt:this.info.dt,
                   pack:this.pack().sha,progress:this.logs,frames:this.history,
                   phrase:this.piano&&this.opts.challenge==="custom"?this.phrase:undefined,score:this.opts.challenge==="midi"?this.score:undefined,events:this.instrument?.performance};
    grabFile(payload,"embodied-"+this.id+"-"+this.opts.seed+".json");
  }
  dispose(){
    this.disposed=true;
    this.epoch++;
    this.handlers.abort();
    clearInterval(this.idle);
    this.socket?.close();
    this.viewer?.dispose();
    this.instrument?.dispose();
  }
}
export function show(conf,id){return new Live(conf,id)}
