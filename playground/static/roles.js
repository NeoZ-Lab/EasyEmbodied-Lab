import {ico} from "./ui.js";

// Both the single and paired viewers describe the displayed packet, including
// scrubbing and rewinds. Never infer model involvement from an alarm alone.
export const roleStrip='<section class="roleStrip" aria-label="本帧模型与决策">'+
  '<div class="roleCells">'+["V4.1 Flash","JEPA","Fast-RUA"].map((key,i)=>
    '<div class="roleCell"><b>'+key+'</b>'+(i===1?'<span class="roleRatio"></span>':'')+'<span class="roleUse">连接中</span></div>'
  ).join("")+'</div>'+
  '<div class="roleLine"><span class="roleFrame"></span><strong></strong><span class="roleAction">等待仿真状态</span>'+
    '<a class="roleLink" hidden>看模型联动'+ico("arrow",13)+'</a></div></section>';

const plans={inspect_travel:"复查行程",contact_only:"只接触一次",turn_observe:"转向测距",turn_blind:"转向预选",
  take_prior:"直接选路",protect_progress:"保护进度",single_pass:"单次取放",deadline:"限时补音",ignore:"跳过漏音",insist:"延迟追弹"};
const grips={hold:"停住夹紧 0.72 秒",align:"重新测量再夹",lift:"直接抬手"};
export const cupActions={reuse:"沿用旧杯位",inspect:"复测杯位",fallback:"交给 JEPA 判断"};
const signedMode={gap:"仅看间距",geometry:"间距和杯位",align:"固定重抓",hold:"固定等待",lift:"固定抬手"};
const policyNames={auto:"本地反馈",fixed:"固定转向",direct:"单次执行",once:"仅做一次",source:"Go2 时效策略",
  target:"G1 时效策略",ageguard:"时效阈值",double:"二次确认",reach:"手臂重试",retry:"持续补音",anchor:"固定手位",
  duet:"右手跟弹",repeat:"固定补做",contact:"接触判断",engineering:"行程规则",stroke:"目标行程阈值",relative:"全程阈值",
  sync:"收到信号离板",rush:"开门离板",scaled:"速度计时",aim:"只定位一次",door:"只查柜门",always:"重复两项",
  leave:"直接离场",blind:"固定位置",clearance:"让开把手"};
const cupDecisions=["再次观察","省去一次复查"];
const modelChoice=a=>["cache","model","live-choice","recommended"].includes(a?.source);
const fromLocal=a=>["model","live-choice"].includes(a?.source);

// Kitchen.miss is XY distance to the goal. It is not the fingertip error
// computed by the overhead camera for Fast-RUA's geometry check.
export const metricLabel=name=>name==="杯子偏差"?"距杯垫中心":name;

export function ratioText(p){
  if(p?.score==null||!(p.threshold>0))return "";
  const r=p.score/p.threshold;
  return (r>99?">99":p.alarm&&r<1.005?">1":r.toFixed(2))+"×";
}

function example(id,task,seed){
  // Link to a recorded comparison only. A matching seed does not imply a
  // matching observation after the user intervenes in the live run.
  if(id==="g1"&&task.startsWith("kitchen"))return "g1-"+(task==="kitchen-watch"&&seed<60?seed:6);
  if(id==="home"&&["normal","shift"].includes(task)&&(seed<8||seed>=440&&seed<=455))return task+"-"+seed;
  return "shift-1";
}

// FingerTrial provides the explanation of the *reference* recipe even for
// other policies. Read it only when that recipe was actually selected.
export function gripReview(reason){
  if(reason?.includes("未超限"))return "未触发";
  if(reason?.includes("通过检查"))return "采纳";
  if(reason?.includes("冲突"))return "否决";
  if(reason?.includes("顺序"))return "分歧";
  if(reason?.includes("匹配"))return "未命中";
  return "";
}

function gripDecision(r,s,choice,advice){
  const f=s.finger,method=f.method,pick=grips[f.action];
  if(method!=="flash"&&method!=="coach"&&method!=="jepa"){
    r.owner=signedMode[method]||"本地策略";
    r.action=pick?"闭爪后 → "+pick:"闭爪后按预设规则选择动作";
    return;
  }
  if(method==="coach"&&!modelChoice(choice)){
    if(choice){
      r.jepa="供你参考";
      r.owner="你决定"; r.action="起杯 → "+choice.label;
    }else{
      r.jepa="供你参考";r.owner="起杯前";
      r.action="闭爪结束时暂停，由你决定";
    }
    return;
  }
  if(!pick){
    r.jepa="闭爪时判断";
    r.rua=method==="flash"?"预警后查缓存":"未使用";
    r.owner="起杯前";
    r.action=method==="flash"?"JEPA 超限 → 查建议 → 核对实测间距和杯位":"JEPA 超限就重抓，否则直接抬手";
    return;
  }
  r.jepa=s.forecast?.alarm?"闭爪超限":"闭爪正常";
  if(method==="jepa"){
    r.owner="JEPA 决定";r.action="闭爪后 → "+pick;
    return;
  }
  const local=fromLocal(choice);
  const outcome=gripReview(local?advice?.reason:f.explanation);
  const via=local?"本机":"缓存";
  const accepted=outcome==="采纳",quiet=outcome==="未触发";
  r.rua=quiet?(local?"本机未采用":"未触发"):via+(accepted?"已采纳":outcome==="否决"?"被否决":outcome||"已选");
  r.warn=["否决","未命中","分歧"].includes(outcome);
  r.owner=quiet?"JEPA 放行":accepted?"Fast-RUA 建议":r.warn?"几何规则":"你采用建议";
  const why={"否决":"间距或杯位不符","分歧":"两次建议不一致","未命中":"没有匹配观测","采纳":"正反序一致且通过实测检查","未触发":"沿用计划"}[outcome];
  r.action=(why?why+" → ":"")+pick;
}

function cupDecision(r,s,policy,choice,logs){
  // The simulator logs during update() and increments the frame afterward.
  // The report of a decision at frame f must not show up while scrubbing to f.
  const gate=logs.findLast(e=>e[1]<s.f&&cupDecisions.includes(e[2]));
  const consult=policy==="rua"||modelChoice(choice);
  const a=consult?s.advice:null;
  const voted=a&&a.tool!=="fallback";
  if(policy==="coach"&&!choice){
    r.jepa="供你参考";r.owner="下降前";
    r.action="读两张腕部图和 19 帧预测偏差，由你决定";
    return;
  }
  if(!["rua","flash","coach"].includes(policy))return;
  if(a){
    const via=fromLocal(choice)?"本机":"缓存";
    r.rua=via+(voted?"已采纳":a.matched===false?"未命中":"分歧");
    r.warn=!voted;
    r.owner=voted?"Fast-RUA 决定":"回退到 JEPA";
    r.action=voted?"首次抓取 · 正反序一致 → "+cupActions[a.tool]:
      (a.matched===false?"未找到相同输入":"两次建议不一致")+"，按预测偏差判断";
    r.jepa=voted?"作为输入":"接手判断";
  }else if(choice){
    r.owner="你决定";r.action="首次抓取 → "+choice.label;
    r.jepa=choice.choice==="rule"?"接手判断":"供你参考";
  }else if(!gate){
    r.jepa=consult?"作为输入":"下降前判断";
    if(consult)r.rua=s.result?"未使用":"待查缓存";
    r.owner="下降前";r.action=consult?"腕部图 + JEPA 峰值 → 查缓存，分歧时回退":"最近 19 帧有超限才复测杯位";
  }
  if(gate&&(!choice||gate[1]>=choice.frame)){
    const again=gate[2]===cupDecisions[0];
    r.decision=gate[1];
    r.jepa=again?"触发复测":"省去复测";
    r.owner="JEPA 决定";
    r.action=(voted?"重试时 · ":r.warn?"回退后 · ":"")+(again?"19 帧内超限 → 复测杯位":"19 帧内无超限 → 沿用杯位");
  }
}

function localDecision(id,task,policy,s){
  const fixed=policyNames[["flash","coach","manual","rua"].includes(policy)?s.mode:policy]||"本地控制";
  if(s.hall)return [s.mode==="direct"?"固定地图":"测距更新","A* 规划路线，步态网络执行"];
  if(s.relay)return [s.mode==="source"?"消息时效":s.mode==="auto"?"等待按键":fixed,
    s.relay.latched?"G1 按键已生效，允许 Go2 离板":
    s.relay.rejected?"消息过期，等 G1 按键":"踏板和闸门信号控制双机通行"];
  if(s.cart)return [s.mode==="auto"?"车速反馈":s.mode==="direct"?"固定计时":fixed,
    s.cart.stop!=null?"已发出松手指令，检查停车位置":"本地控制器决定何时松手"];
  if(s.righting)return [policy==="coach"?"扶杯练习":policy==="direct"?"关门转腕":fixed,
    s.righting.blocked?"掌根碰门，停止转腕":"手腕姿态和把手净空由本地技能控制"];
  if(s.restore)return [policy==="coach"?"离场练习":fixed,
    policy==="door"?"只按柜门行程决定是否补关":policy==="once"?"完成一次就走":"本地规则检查杯垫和柜门"];
  if(s.kitchen)return [fixed,s.mode==="direct"?"沿用标称杯位":
    s.kitchen.retried?"关门行程不足 → 补关":s.kitchen.repick?"未夹住 → 重新定位":"测距和接触信号控制抓取"];
  if(id==="arm")return [fixed,task.startsWith("gate-")?"本地策略选择是否补做":
    s.mode==="auto"?"检查接触与行程，必要时重试":"按预设轨迹操作一次"];
  if(id==="home")return [fixed,s.mode==="auto"?"每次抓取都复测杯位":"按预设步骤执行一次"];
  if(id==="piano")return [s.mode==="direct"?"漏音跳过":fixed,
    s.registers&&s.mode!=="anchor"?"按乐谱调度换位和按键":"按节拍和实际键程计分"];
  if(id==="g1"&&(["station","offset","resist"].includes(task)||s.presses)){
    return [s.mode==="reach"?"手臂重试":"按键反馈",s.press?"已达到 9 mm → 撤手":
      s.diagnosis==="hand"?"有接触，行程不足 → 再伸手":
      s.diagnosis==="stance"&&s.mode!=="reach"?"未接触 → 重新测距和调整站位":"按接触和行程检查按钮"];
  }
  if(s.decision)return [fixed,(s.mode==="direct"||s.mode==="fixed"||!s.reading?"原计划":"测距选路")+
    (s.decision>0?" → 左侧":" → 右侧")];
  if(s.probe)return [fixed,"停稳再测一次"];
  return [s.mode==="direct"?"预设路线":fixed,
    s.mode==="direct"||s.mode==="fixed"?"沿计划通道行进":"测距选路，步态网络执行"];
}

function summarize(id,task,info,s,logs,practice){
  const p=s.forecast,policy=info.policy,last=s.answers?.at(-1);
  const choice=s.answers?.find(a=>a.id==="cup"||a.id==="fingers");
  const recipe=info.proposal,planned=["flash","coach","rua"].includes(policy);
  const [owner,action]=localDecision(id,task,policy,s);
  const flash=planned&&recipe?.source==="flash";
  const r={flash:flash?"离线 · "+(plans[recipe.id]||"预案"):planned&&recipe?.source==="local"?"本地回退":"未使用",
    jepa:"仅观察",rua:"未使用",owner,action};
  if(flash&&(s.righting||id==="g1"&&["station","offset","resist"].includes(task)))r.flash="离线 · 仅参考";
  if(s.finger){
    gripDecision(r,s,choice,practice?.recorded?.model);
    if(s.finger.action)r.decision=s.finger.frame;
  }
  else if(id==="home")cupDecision(r,s,policy,choice,logs);
  else if(id==="piano"&&!s.registers&&planned&&(!last||last.choice==="window")){
    const event=logs.findLast(x=>x[1]<s.f&&x[2]==="预测偏差超限");
    r.jepa=event?"曾触发补音":"漏音时判断";
    r.owner=event?"JEPA 已放行":"漏音检查";
    r.action=event?"第 "+event[1]+" 帧超限 → 允许限时补弹":"按键无响应时，超限才允许限时补音";
  }
  if(last?.frame!=null&&last.frame>(r.decision??-1))r.decision=last.frame;
  if(s.advice&&!r.decision){
    const event=logs.findLast(e=>e[1]<s.f&&e[2]==="Fast-RUA · 缓存命中");
    if(event)r.decision=event[1];
  }
  if(last&&last!==choice&&!s.question){
    r.owner="你决定"; r.action=last.label+" · 本地执行";
  }
  if(s.question){
    r.decision=null;
    r.owner="等你判断";
    r.action=s.question.title;
    if(["cup","fingers"].includes(s.question.id)){
      const q=s.question,cache=q.id==="cup"?q.advice?.matched:!!q.advice?.with;
      const asked=practice?.reports?.inquire;
      r.rua=practice?.waiting?.has("inquire")?"本机推理中":asked?.status==="ok"?"本机已返回":
        asked?"本机未完成":cache?"缓存可查":"无匹配缓存";
    }
  }else if(choice?.source==="user"&&practice?.recorded?.answer===choice.frame){
    if(practice.recorded.canceled)r.rua="本机已中止";
    else if(practice.recorded.model?.status==="ok")r.rua="本机未采纳";
    else if(practice.recorded.open)r.rua="未采纳建议";
  }
  if(s.mode==="manual"){
    r.decision=null;r.jepa="仅观察";r.rua="未使用";r.warn=false;
    r.owner="手动接管中";r.action=s.relay?"你驾驶 "+s.relay.pilot.toUpperCase()+"，另一台自动执行":
      s.kitchen?"你控制右手":"动作由你的输入决定";
  }
  if(!p)r.jepa="未启用";
  if(id==="home"&&policy==="coach"&&["off","monitor"].includes(info.prediction)){
    r.jepa=info.prediction==="monitor"?"仅观察":"未启用";
    r.rua="未使用";
    if(!choice&&!s.question&&s.mode!=="manual")r.action="下降前用腕图判断是否复测";
  }
  if(s.result&&!r.decision&&r.rua==="预警后查缓存")r.rua="未使用";
  return r;
}

export class ModelRoles {
  constructor(host){
    this.host=host;
    this.cells=[...host.querySelectorAll(".roleCell")];
    this.outputs=[...host.querySelectorAll(".roleUse")];
    this.ratio=host.querySelector(".roleRatio");
    this.frame=host.querySelector(".roleFrame");
    this.owner=host.querySelector("strong");
    this.action=host.querySelector(".roleAction");
    this.link=host.querySelector(".roleLink");
  }
  reset(id,task,seed){
    this.id=id;this.task=task;
    this.link.href="#/models?case="+example(id,task,seed);
    this.link.title="打开离线对照示例，查看模型输入、建议与分支结果";
    this.link.hidden=false;
    this.prev={};
    this.frame.textContent=this.owner.textContent=this.ratio.textContent="";
    this.action.textContent="等待仿真状态";
    this.outputs.forEach((el,j)=>{
      el.textContent="连接中";this.cells[j].dataset.tone="off";
      this.cells[j].removeAttribute("title");
    });
  }
  paint(info,s,logs,practice){
    const r=summarize(this.id,this.task,info,s,logs,practice);
    const p=s.forecast;
    const frozen=!!s.finger?.frame;
    r.ratio=ratioText(p)||(p&&!s.finger?"预热":"");
    r.frame="#"+s.f;
    if(r.decision!=null&&r.decision<s.f)r.action="第 "+r.decision+" 帧决定 · "+r.action;
    r.tip=p?(s.finger?"手指 JEPA":"State-JEPA")+" · "+p.horizon*40+" ms · 预测误差 ÷ 阈值"+(frozen?" · 闭爪后冻结":""):"未启用";
    const prev=this.prev;
    if(info.prediction==="monitor"&&!p)r.tip="仅监控 · 选择后显示";
    if(prev.tip!==r.tip)this.cells[1].title=r.tip;
    r.tones=[r.flash.startsWith("离线")?"plan":"off",p?.alarm?"alert":r.jepa==="仅观察"?"watch":p?"on":"off",
      r.warn?"alert":["未使用","未触发"].includes(r.rua)?"off":"on"];
    ["flash","jepa","rua"].forEach((k,j)=>{
      if(prev[k]!==r[k])this.outputs[j].textContent=r[k];
      if(prev.tones?.[j]!==r.tones[j])this.cells[j].dataset.tone=r.tones[j];
    });
    for(const k of ["frame","ratio","owner","action"])if(prev[k]!==r[k])this[k].textContent=r[k];
    this.prev=r;
    return r.jepa;
  }
}

// The server stores the segmentation image in one byte per pixel (RGB332).
export function paintRaster(canvas,obs){
  const ctx=canvas.getContext("2d"),raster=atob(obs.rgb),pixels=ctx.createImageData(obs.size,obs.size);
  for(let i=0;i<raster.length;i++){
    const q=raster.charCodeAt(i);
    pixels.data[4*i]=(q>>5)*255/7;
    pixels.data[4*i+1]=((q>>2)&7)*255/7;
    pixels.data[4*i+2]=(q&3)*85;
    pixels.data[4*i+3]=255;
  }
  ctx.putImageData(pixels,0,0);
}
