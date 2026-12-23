/* Interpret the saved decisions, never run a selector in the browser. A row at
 * t shows the observation AFTER command t and BEFORE the decision at t.
 * Keep the command badges and decision markers separate at these boundaries. */
import {$,safe,ico} from "./ui.js";

const VLA="π₀.₅-JEPA";
const actions={close:"原地闭爪",retry_grasp:"松爪上撤",handback:"交还控制",inspect:"微抬复查",regrip:"返回抓取点"};
const lateActions={handback:"保留原动作",retry_grasp:"上撤 65 mm",inspect:"微抬 25 mm"};
const alarm={C:"建议继续",R:"建议恢复",S:"建议重采样"};
const signal={e31:"视觉均值",p90:"视觉 P90",motion:"位置误差",grip:"爪宽误差",e5:"短时偏差 e5"};
const num=(v,precision=3)=>Number.isFinite(v)?v.toFixed(precision):"—";
const part=text=>'<span>'+safe(text)+'</span>';
const row=(...items)=>items.filter(v=>v!==undefined&&v!==null&&v!=="").map(part).join("");
const chip=(tone,text)=>'<b class="grTag gr-'+tone+'">'+safe(text)+'</b>';
const gap=(v)=>num(v,2)+" mm";
const step=t=>"第 "+t+" 步";
const e5=v=>"e5 "+num(v);
const flashLink='<a href="#/models?case=shift-1">看模型联动'+ico("arrow",14)+'</a>';
const trail=(v)=>row(e5(v.e5),"e31 "+num(v.e31),"P90 "+num(v.p90),
  Number.isFinite(v.grip)?"爪宽误差 "+gap(v.grip*1000):"");

// The three replay panes remain usable when measurements are unavailable.
export const roleGuide=()=>'<section class="panel grGuide" aria-label="模型决策时间轴"><div id="grSteps"></div>'+
  '<div class="grNow"><div id="grMoment"></div><div id="grQuick"></div></div></section>';
export const roleReview=()=>'<section class="panel grReview" id="grReview" hidden></section>';
export const roleActor=()=>'<span class="grActor" hidden></span>';
export const roleLive=()=>'<section class="grLive" id="grLive" aria-label="当前控制来源" hidden></section>';

function markers(view,chapters,links){
  const rail=$("#grSteps");
  rail.innerHTML=chapters.map(([t,color,model,verb])=>
    '<button class="gr-'+color+'" data-gr-step="'+t+'" title="跳到第 '+t+' 步">'+
    '<i>'+String(t).padStart(2,"0")+'</i><b>'+safe(model)+'</b><span>'+safe(verb)+'</span></button>').join("");
  rail.onclick=event=>{
    const b=event.target.closest("[data-gr-step]");
    if(b)view.seek(Number(b.dataset.grStep));
  };
  $("#grQuick").innerHTML=links;
  const buttons=[...rail.querySelectorAll("button")];
  const moment=$("#grMoment");
  const actors=view.panes.map(p=>$(".grActor",p));
  let prev=-1,text="";
  return (t,lines,badges)=>{
    const active=chapters.findLastIndex(([at])=>at<=t);
    if(prev!==active){
      buttons.forEach((b,i)=>b.setAttribute("aria-current",i===active?"step":"false"));
      prev=active;
    }
    if(text!==lines){
      moment.innerHTML='<strong>实录</strong>'+lines;
      text=lines;
    }
    badges.forEach(([tone,title],i)=>{
      const el=actors[i];
      el.hidden=false;
      if(el.dataset.role===title)return;
      el.dataset.role=title;
      el.className="grActor gr-"+tone;
      el.textContent=title;
    });
  };
}

function score(label,input,vote,late=false){
  const chosen=vote.tool||vote.choice;
  const names=late?lateActions:actions;
  // Keep the original menu order, including ties, and use the recorded choice.
  const bars=Object.entries(vote.scores).map(([key,value],i)=>
    '<div class="grScore'+(chosen===key?" grPick":"")+'"><small>'+"ABC"[i]+'</small>'+part(names[key])+
    '<i><i style="width:'+num(value*100,2)+'%"></i></i><b>'+num(value*100,1)+'%</b></div>').join("");
  return '<div class="grVote"><div class="grTitle">'+chip("rua",label)+part(input)+'</div>'+
    '<div class="grBars">'+bars+'</div><div class="grTitle">'+row("模型选择",names[chosen])+
    (vote.guarded?chip("gate","保护拦截 → 交还"):"")+
    '<small>'+num(vote.ms/1000,2)+' s</small></div></div>';
}

function review(title,info,votes,extra=""){
  const el=$("#grReview");
  el.hidden=false;
  el.innerHTML='<div class="grRead"><div class="grTitle"><h3>'+safe(title)+'</h3>'+flashLink+'</div>'+info+
    (votes.length?'<p class="grNote">条形显示候选字母的相对分数。它不能预测任务成功率。</p>':"")+
    extra+'</div>'+votes.join("");
}

function compare(a,b,name){
  if(!a?.scores||!b?.scores)return "";
  return '<div class="grFind">'+chip("observe",name)+row(
    (a.tool||a.choice)===(b.tool||b.choice)?"选择相同":"选择改变",
    a.path===b.path?"执行轨迹相同":"执行轨迹不同")+'</div>';
}

// Mirrors fork_observe.proposal and dev_vote.packet. The new cameras, the
// updated proprioception and the predictive readout are independent inputs.
function input(mode,err,allowed){
  return ({
    D:"试探前双图和状态，立即选",
    P0:"试探前双图和状态，预先选",
    mask:allowed?"旧观测 + 允许退抓":"旧观测 + 禁止退抓",
    P1:"旧双图 + 新状态",
    P2:"新双图 + 新状态",
    P3:"新双图 + 新状态 + "+e5(err),
    swap:"新观测 + 其他回合的 e5",
    reverse:"反序候选 + 新观测 + "+e5(err)
  })[mode]||"";
}

function monitorLine(signals){
  return '<div class="grNumbers">'+trail(signals)+'</div>';
}

function forkReview(view,trigger){
  const {b,c,row:r,meta:m,manualPick}=view;
  const cards=[];
  if(m?.votes?.[b])cards.push(score("B · "+b+" · "+step(b==="P0"?80:85),input(b,m.e5),m.votes[b]));
  const dynamic=c==="feedback";
  if(!manualPick){
    if(dynamic){
      cards.push(score("C · Fast-RUA · "+step(85),"双图 + 状态 + 试探前后爪宽",
        {tool:r.variants[r.real_rua].tool,scores:r.scores,ms:r.rua_ms}));
    }else if(m?.votes?.[c]){
      cards.push(score("C · "+c+" · "+step(85),input(c,m.e5),m.votes[c]));
    }
  }
  const plan=view.conf.plans?.fork;
  const source=plan?.source==="flash"?"V4.1 Flash · 离线预案":"本地预案";
  const first='<p>第 60 步，短时偏差和爪宽误差同时超限。监控器把异常项和预测误差随双图、状态、历史交给 Fast-RUA，选中回抓 20 步。</p>'+
    monitorLine(trigger);
  const second=manualPick?'<p>第三路改为手选实录，跳过第 85 步的模型选择。</p>':
    dynamic?'<p>第 85 步，动态菜单按照夹爪开度筛选动作。Fast-RUA 看新图和开度变化，这次没有收到 e5。</p>':
    '<p>P2 看试探后的双图和状态。P3 多收到一个 e5，表示五步后实际特征和预期特征的偏差。两者使用同一份动作菜单。</p>';
  const pair=!manualPick&&m?.votes?.[b]&&m.votes[c]?compare(m.votes[b],m.votes[c],b+" / "+c):"";
  const footer='<div class="grFind">'+chip("observe",source)+row(plan?.probe,"回放不调用模型")+'</div>'+
    '<p class="grNote">V-JEPA 2.1 用相隔 31 步的前视图核验视觉预测。e5 来自冻结的策略特征预测器。</p>';
  review("两次决定用的信号一样吗",first+second+pair,cards,footer);
}

const vlaBadge=()=>["vla",VLA+" · 控制"];
const stopBadge=()=>["idle","停在末帧"];

export function forkRoles(view){
  const {paths,meta:m,row:r,keys,b,c,manualPick}=view;
  const first=paths[0].rows[60];
  const strict=view.hasMatched;
  const dynamic=!manualPick&&c==="feedback";
  const chapter=manualPick?"手选实录":dynamic?"动态菜单":"Fast-RUA · "+c;
  const show=markers(view,[
    [0,"vla","VLA · "+VLA,"双图与状态 → 动作"],
    [60,"observe","JEPA 监控","偏差超限 → 请求接管"],
    [61,"rua","Fast-RUA","开始执行 20 步回抓"],
    [80,"gate","分支试验","A 交还，B / C 闭爪"],
    [85,"rua",chapter,manualPick?"替换第三路":dynamic?"按开度更新菜单":"核对守护条件"]
  ],(strict?'<button id="grIsolate">只加 e5 · P2 / P3</button>':"")+
    (view.conf.development?'<a href="#/study">开发集对照'+ico("arrow",14)+'</a>':""));
  if(strict)$("#grIsolate").onclick=()=>view.preset("P2","P3",85);
  forkReview(view,first);
  const second=manualPick?"第三路由你选择":dynamic?"动态菜单未输入 e5":
    c==="swap"?"输入其他初态的 e5":c==="P3"||c==="reverse"?"已输入 "+e5(m.e5):"未输入 e5";
  const selected=manualPick?null:dynamic?r.variants[r.real_rua].tool:m?.votes?.[c].tool;
  const blocked=!manualPick&&m?.votes?.[c]?.guarded;
  const vote=row("C 路",second,selected?actions[selected]:"",blocked?"保护拦截 → 交还":"");
  const resume=Math.max(...paths.map(p=>p.start));
  return t=>{
    let message;
    if(t<60){
      const f=paths[0].rows[t];
      message=row("π₀.₅-JEPA 每 5 步读图",f.e5!=null?e5(f.e5):"等待五步观测",
        f.e31!=null?"V-JEPA 2.1 · e31 "+num(f.e31):"等待 31 步视觉核验");
    }else if(t<80){
      message=row("JEPA + 夹爪 → Fast-RUA",e5(first.e5),"爪宽误差 "+gap(first.grip*1000),
        t===60?"建议恢复":"回抓 "+(t-60)+" / 20");
    }else if(t<85){
      message=row("Fast-RUA 回抓结束","A 交还 VLA","B / C 闭爪 "+(t-80)+" / 5",
        b==="P0"?"B 已预选":"等待反馈");
    }else if(t<resume+5){
      message=vote;
    }else{
      const now=paths[2].rows[t];
      message=t>=view.max?row("各路已停在末帧","回放不调用模型"):
        row("π₀.₅-JEPA 恢复控制","监控只记录，未再次接管",now?.e5!=null?"C 路 · "+e5(now.e5):"",
          now?.e31!=null?"V-JEPA 2.1 · e31 "+num(now.e31):"");
    }
    const badges=paths.map((p,i)=>{
      if(t>=p.steps)return stopBadge();
      if(t>60&&t<=80)return ["rua","Fast-RUA · 回抓"];
      if(t>80&&t<=85&&i>0)return ["gate","固定闭爪试探"];
      if(t>85&&t<=p.start){
        const who=i===2&&manualPick?"手选":"Fast-RUA";
        return ["rua",who+" · "+actions[r.variants[keys[i]].tool]];
      }
      return vlaBadge();
    });
    show(t,message,badges);
  };
}

function studyReview(view){
  const {row:r,labels,delayed}=view;
  const cards=[],v=r.selections;
  let info="",pair="";
  if(delayed){
    info='<p>规则先检查夹爪指令和开度。复查仍张开时，Fast-RUA 才读取双图、状态、指令历史和五步偏差。重新采样是独立对照。</p>';
    for(const k of ["normal","reverse"]){
      if(v[k]?.scores)cards.push(score(k==="normal"?"正序":"反序",e5(r.e5),v[k],true));
    }
    pair=compare(v.normal,v.reverse,"Fast-RUA");
    if(v.consensus?.fallback)info+='<p>两次选择不一致，一致策略保留原动作。</p>';
  }else{
    if(r.signals){
      info='<div class="grFind">'+chip("observe",step(r.first))+
        row(alarm[r.alarm],...(r.flags||[]).map(k=>signal[k]||k))+'</div>'+monitorLine(r.signals);
    }
    if(!r.available){
      info+='<p>这局没有可比较的二次决策，Fast-RUA 没有投票。可对比继续原动作和重新采样。</p>';
    }else{
      info+='<p>开发集固定首次技能。监控建议仅供对照。试探后，P3 给 Fast-RUA 多看一个五步偏差 e5，可与 P2 逐项比较。</p>';
      for(const [i,k] of labels.entries()){
        const decision=["D","P0"].includes(k)?r.second:r.probe;
        if(v[k]?.scores)cards.push(score("AB"[i]+" · "+k+" · "+step(decision),input(k,r.e5,r.guard.retry_after),v[k]));
      }
      if(!cards.length)info+='<p>两侧直接播放物理分支，未采用 Fast-RUA 投票。</p>';
      const [a,b]=labels;
      if(v[a]?.scores&&v[b]?.scores)pair=compare(v[a],v[b],a+" / "+b);
      else pair=compare(v.P2,v.P3,"P2 / P3");
    }
  }
  review(delayed?"晚复查时，顺序影响选择吗":"监控建议与实际动作",info+pair,cards,
    '<p class="grNote">V-JEPA 2.1 用相隔 31 步的前视图核验视觉预测。e5 来自冻结的策略特征预测器。</p>');
}

export function studyRoles(view){
  const {row:r,labels,tracks,delayed,paths,ends}=view;
  const {first,second,probe}=r;
  const votes=r.selections;
  const chosen=labels.filter(k=>votes[k]?.scores||k==="consensus");
  const chapters=[[0,"vla","VLA · "+VLA,"双图与状态 → 动作"]];
  if(delayed){
    chapters.push([r.check.loss,"gate","夹爪检测","指距增大，继续观察"],
      [first,"observe","五步偏差 "+e5(r.e5),"30 步后复查"],
      [first+1,chosen.length?"rua":"gate",chosen.length?"Fast-RUA":"物理分支",chosen.length?"执行所选动作":"仅显示对照动作"]);
  }else{
    if(first!=null)chapters.push([first,"observe","JEPA 监控",alarm[r.alarm]]);
    if(second!=null)chapters.push([second,"gate","固定技能",actions[r.selected]+"结束"]);
    if(probe!=null)chapters.push([probe,chosen.length?"rua":"gate",chosen.length?"Fast-RUA":"物理分支",chosen.length?"核对选择与执行":"可比较模型投票"]);
    else if(first!=null)chapters.push([first+1,"gate","物理分支","无二次投票"]);
  }
  const pair=delayed?["normal","reverse"]:["P2","P3"];
  const link=pair.every(k=>votes[k]?.scores)?'<button id="grPair">'+(delayed?"对比正反序":"只加 e5 · P2 / P3")+'</button>':"";
  const show=markers(view,chapters,link);
  if(link)$("#grPair").onclick=()=>view.preset(...pair,delayed?first:probe);
  studyReview(view);
  const names=delayed?lateActions:actions;
  const raw=chosen.map(k=>k==="consensus"?(votes[k].fallback?"分歧 · 保留 C":"正反序一致"):k+" · "+names[votes[k].choice]);
  const reported=chosen.length?row("Fast-RUA",...raw):row("直接对照物理分支","未采用模型投票");
  const readers=chosen.filter(k=>k==="P3"||k==="reverse");
  const badges=(t,i)=>{
    if(t>=ends[i])return stopBadge();
    if(t<=first||tracks[i]==="C"||tracks[i]==="H"||tracks[i]==="redraw")return vlaBadge();
    const action=actions[paths[i][t].stage];
    if(!action)return vlaBadge();
    if(!delayed){
      if(t<=second)return ["gate","固定技能 · "+action];
      if(t<=probe&&tracks[i]!=="D_retry"&&labels[i]!=="D")return ["gate","固定闭爪试探"];
    }
    return votes[labels[i]]?.scores||labels[i]==="consensus"?["rua","Fast-RUA · "+action]:["gate","对照动作 · "+action];
  };
  return t=>{
    let message;
    if(t>=view.max){
      message=row("各路已停在末帧","回放不调用模型");
    }else if(delayed&&t>=r.check.loss&&t<first){
      message=row("闭爪时指距反增","保留 VLA 动作","观察 "+(t-r.check.loss)+" / 30");
    }else if(first==null||t<first){
      message=row("VLA 每 5 步重读双图和状态",delayed?"夹爪规则等待复查":"JEPA 记录预测误差");
    }else if(delayed){
      message=row("复查开度 "+gap(r.check.gap),e5(r.e5))+reported;
    }else if(!r.available||t<second){
      message=row("监控建议",alarm[r.alarm],e5(r.signals?.e5),r.available?"首个技能由规则指定":"本局无二次投票");
    }else if(t<probe){
      message=row("试探前",chosen.includes("P0")?"P0 已预选":chosen.includes("D")?"D 立即选择":"可用旧观测",
        tracks.some(k=>["hold","P_more","P_retry"].includes(k))?"闭爪 "+(t-second)+" / 5":"未选择试探");
    }else{
      message=reported+row(readers.length?[...new Set(readers)].join(" / ")+" 输入 "+e5(r.e5):"未输入本局 e5",
        chosen.includes("swap")?"输入其他回合的 e5":"");
    }
    show(t,message,[badges(t,0),badges(t,1)]);
  };
}

// The interactive server returns a sampled step and queue length only when
// a fresh policy command was actually applied. Replayed RUA stages are tape.
export function liveRole(hand){
  const s=hand.state;
  const box=$("#grLive");
  if(!s||!box)return;
  const playing=hand.playing,online=hand.online;
  let tone="gate",label="等待输入",memo=row("手动控制或运行历史动作带");
  if(hand.releasing){
    label="正在释放模型";memo=row("停止后丢弃未执行动作");
  }else if(online){
    label=VLA+" · 现场推理";tone="vla";
    memo=s.vla&&hand.freshSample?row("观测于第 "+s.vla.sampled+" 步","执行 "+(5-s.vla.left)+" / 5","双图 + 八维状态 + 指令"):
      row("前视图 + 腕部图 + 八维状态 + 指令","预测 10 步，执行前 5 步");
  }else if(playing){
    label="历史动作带";memo=row("逐步发送已存指令","不根据新画面规划");
  }else if(hand.keys.size||hand.burst||s.stage?.startsWith("手动控制")){
    label="手动控制";memo=row("键盘或按钮 → 末端控制器","当前开度 "+gap(s.gap));
  }else if(s.vla){
    label="上一步来自 "+VLA;memo=row("观测于第 "+s.vla.sampled+" 步","已停止推理");
  }else if(s.type==="restored"){
    label="物理快照";memo=row(step(s.record),"当前没有模型在线控制");
  }else if(s.stage?.startsWith("动作带")){
    label="上一步来自历史动作带";memo=row("不根据新画面规划");
  }
  const back=hand.study?"#/study?case="+hand.study+"&frame="+hand.anchor:"#/fork?seed="+hand.seed+"&frame=60";
  const text='<div class="grTitle">'+chip(tone,label)+memo+'</div><div class="grRef">'+
    part(hand.conf?.live_vla?"现场重规划只运行 VLA。V-JEPA 教师与 Fast-RUA 未加载。":"本机未启用在线推理，可手控或运行历史动作带。")+
    '<a href="'+back+'">看实录中的模型分工'+ico("arrow",14)+'</a></div>';
  if(hand.roleText!==text){box.innerHTML=text;hand.roleText=text}
  box.hidden=false;
}
