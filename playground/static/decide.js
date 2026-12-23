import {$,$$,app,safe,ico,button,grabFile,modal,toast} from "./ui.js";

const place={3:"饼干盒上",5:"小烤盅上",8:"盘子旁"};
const marks=["first","second","probe"];
const labels={C:"继续原动作",H:"重新采样",B:"立刻交还",D_retry:"直接退抓",hold:"交还控制",P_retry:"退开重抓",P_more:"再保持 5 步"};
const showName={close:"保持闭爪",retry_grasp:"退开重抓",handback:"交还"};
const phases={first:"是否接管",second:"是否试探",probe:"如何交还"};
const mask={first:"监控建议",second:"Fast-RUA · D",probe:"Fast-RUA · P3"};
const signed=n=>n>0?"+"+n:String(n);
const finish=(p)=>p.success?"成功":"未完成";
const score=(r,a)=>Number(r.paths[a].success)-Number(r.paths.C.success);
const at=(frame)=>(frame+.12)/20;
const detail=(r)=>r.condition==="clean"?"无干扰":"夹爪从第 "+r.onset+" 步起被强制打开 "+r.duration+" 步";

function deck(cases,query){
  // A lesson samples cases with a legal hold, never on the basis of success or on the voter's choice.
  const rows=cases.filter(r=>r.available&&r.cues&&r.choices.P3);
  const seed=Number(query.get("seed"))||0;
  if(seed){
    let x=seed>>>0;
    for(let i=rows.length-1;i>0;i--){
      x=(Math.imul(x,1664525)+1013904223)>>>0;
      const j=x%(i+1);
      [rows[i],rows[j]]=[rows[j],rows[i]];
    }
  }
  const start=rows.findIndex(r=>r.key===query.get("case"));
  if(start>0)rows.unshift(rows.splice(start,1)[0]);
  const used=new Set();
  return rows.filter(r=>{
    const id=r.task+"-"+r.seed;
    if(used.has(id))return false;
    used.add(id);return true;
  }).slice(0,6);
}

function options(r,m){
  if(m==="first")return [
    ["C","继续原动作","执行 π₀.₅-JEPA 在这一帧的候选，不再干预"],
    ["H","只换一次采样","从这一帧重新规划，不操作夹爪"],
    ["second",r.selected==="regrip"?"先回到抓取点":"先闭合夹爪","执行 "+(r.second-r.first)+" 步后，再决定如何交还"]
  ];
  const pre=m==="second";
  const can=pre?r.guard.retry_before:r.guard.retry_after;
  return [
    [pre?"B":"hold","交还给 π₀.₅-JEPA","从当前画面和夹爪位置续接策略"],
    [pre?"D_retry":"P_retry","退开重抓",can?"张爪并向上退开，15 步后重新规划":"夹爪或工作空间条件不满足，保护规则已锁定",!can],
    [pre?"probe":"P_more",pre?"再闭爪看反馈":"再保持一次","原地闭爪 5 步，"+(pre?"看完新证据再选":"然后交还策略"),!pre&&!r.paths.P_more]
  ];
}

function hint(r,m){
  // Advice is opt-in. Never inspect branch outcomes or future observations.
  if(m==="first")return [
    "第 "+r.first+" 步的监控建议"+({C:"继续",R:"恢复",S:"重采样"}[r.alarm]||"未记录")+"。",
    "e5 "+(r.signals?.e5?.toFixed(3)??"—")+" · e31 "+(r.signals?.e31?.toFixed(3)??"—"),
    "监控结合五步特征偏差、V-JEPA 视觉误差和机械臂状态。首次技能由实验规则指定。"
  ];
  const key=m==="second"?"D":"P3",a=r.selections[key],rev=r.selections.reverse;
  return [
    "离线建议"+showName[a.choice]+"。",
    a.guarded?"当前不允许该动作，执行时交还。":"",
    key==="P3"?"试探后给出新双图、状态和五步偏差 e5 "+r.e5.toFixed(3)+"。":"使用试探前的双图和状态，未输入试探后的 e5。",
    key==="P3"&&r.selections.P2?.choice===a.choice?"P2 不含 e5，这一局选了相同动作。":"",
    key==="P3"&&rev&&rev.choice!==a.choice?"候选反序后改选"+showName[rev.choice]+"。":""
  ].filter(Boolean);
}

function page(rounds){
  return '<div class="taskHead"><div class="taskStart"><a class="icon square" href="#/practice" aria-label="返回练习">'+ico("back",18)+'</a>'+
    '<div><div class="titleRow"><h1>这一爪，救不救</h1><span class="ver">抓取练习</span></div>'+
    '<p>让黑碗落在目标盘子上。每局最多做三个决定，再揭晓分叉结果。</p></div></div>'+
    '<button class="linkBtn" id="quizRules">'+ico("info",16)+'玩法</button></div>'+
    '<section class="panel quizTop"><div><b id="quizRound"></b><span class="quizDots">'+rounds.map((r,i)=>'<i data-round="'+i+'"></i>').join("")+'</span></div>'+
    '<div class="quizTotals" aria-live="polite"></div></section>'+
    '<div class="quizGrid"><section class="panel quizStage">'+
    '<header><h2 id="quizTitle"></h2><span id="quizStep"></span></header>'+
    '<div id="quizClip"><video playsinline muted preload="auto" disablepictureinpicture aria-label="同一时间的前视及腕部画面"></video>'+
    '<i>前视</i><i>腕部</i><div id="quizWait">正在读取画面</div></div>'+
    '<div class="quizBar"><button id="quizPlay" aria-label="播放这段观察">'+ico("play",14)+'</button>'+
    '<input type="range" min="0" value="0" id="quizTime" aria-label="回看已获得的画面">'+
    '<select id="quizSpeed" aria-label="回看倍速"><option value=".25">0.25×</option><option value=".5">0.5×</option><option selected value="1">1×</option><option value="2">2×</option></select></div>'+
    '<div id="quizSensors"></div></section><section class="panel quizActions" id="quizActions"></section></div>'+
    '<footer class="colophon"><span>本地练习 · 每一条结果都来自已跑完的 LIBERO 实录，实时手控可在结算后进入。</span>'+
    '<button class="linkBtn" id="quizExport">'+ico("export",15)+'导出选择</button></footer>';
}

class Quiz{
  constructor(conf){
    this.conf=conf;
    this.ctrl=new AbortController();
    this.events=[];
    this.answers=[];
    this.turn=0;
    this.revealed=false;
    this.version=0;
    app.className="frame quiz";
    document.title="抓取练习 · EasyEmbodied Lab";
    this.init().catch(e=>{
      if(!this.ctrl.signal.aborted)app.innerHTML='<div class="opening">'+safe(e.message)+'　<a href="#/study">查看开发回合</a></div>';
    });
  }
  async init(){
    const resp=await fetch("/studydata/index.json",{cache:"no-store",signal:this.ctrl.signal});
    if(!resp.ok)throw Error("无法读取开发集。");
    const info=await resp.json();
    if(this.ctrl.signal.aborted)return;
    const q=new URLSearchParams(location.hash.split("?")[1]||"");
    this.rounds=deck(info.cases,q);
    this.digest=info.plan;
    if(!this.rounds.length)throw Error("暂时没有可选的题目。");
    app.innerHTML=page(this.rounds);
    $("#quizRules").onclick=()=>{
      this.pause();
      modal("这局怎么算",'<h3>先看证据，随后揭晓</h3><p>只从能进行二次判断的开发回合中取题，同一任务和初态不重复。先播放截至选择点的实录。可拖动时间条、重看最近一段，或点击查看当时的模型建议。选择后再看对应实录，不可改答案。</p>'+
       '<h3>相对继续原动作计分</h3><p>原来会失败、经你干预成功，记一次救回。原来能成功、干预后失败，记一次误伤。两边成败相同就持平。净收益为救回减去误伤。不要求每局都干预。</p>'+
       '<h3>对照边界</h3><p>P3 先执行恢复，再短暂闭爪并让 Fast-RUA 看更新后的状态、画面与 JEPA 预测偏差。模型建议都已计算好。练习数据和结局文件公开在本机，此练习仅供体验，不是独立盲测。</p>');
    };
    $("#quizExport").onclick=()=>grabFile({plan:this.digest,answers:this.answers,decisions:this.events},"grasp-decisions.json","application/json");
    $("#quizTime").oninput=e=>{this.pause();this.seek(Number(e.target.value))};
    $("#quizTime").onchange=e=>e.target.blur();
    $("#quizPlay").onclick=()=>this.toggle();
    $("#quizSpeed").onchange=e=>{this.video.playbackRate=Number(e.target.value);e.target.blur()};
    this.video=$("#quizClip video");
    this.video.muted=true;
    this.video.ontimeupdate=()=>this.position();
    this.video.onplay=()=>this.updatePlay();
    this.video.onpause=()=>this.updatePlay();
    this.video.onended=()=>this.position();
    this.next();
  }
  next(){
    this.row=this.rounds[this.turn];
    this.path=[];
    this.revealed=false;
    this.mark="first";
    this.render();
  }
  totals(){
    const rows=this.answers,win=rows.filter(r=>r.delta===1).length,harm=rows.filter(r=>r.delta===-1).length;
    $("#quizRound").textContent="第 "+(this.turn+1)+" / "+this.rounds.length+" 局";
    $$(".quizDots i").forEach((el,j)=>{
       el.className=rows[j]?(rows[j].ok?"quizHit":"quizMiss"):j===this.turn?"quizNow":"";
    });
    $(".quizTotals").innerHTML='<span>救回 <b>'+win+'</b></span><span>误伤 <b>'+harm+'</b></span><span>净收益 <b>'+signed(win-harm)+'</b></span>';
  }

  render(){
    this.totals();
    const r=this.row,m=this.mark,seen=this.path.length>0;
    $("#quizTitle").textContent=place[r.task]+"的黑碗";
    if(this.revealed)return this.outcome();
    this.opts=options(r,m);
    this.asked=false;
    const total=r.cues[m].frame-r.first,adv=mask[m];
    const help={first:"现在要打断原来的抓取动作吗？",second:"第一项技能已经结束。是否花 5 步再看一次？",probe:"已短暂闭爪。指间距和画面支持哪种决定？"};
    const step=marks.indexOf(m);
    $("#quizActions").innerHTML='<div class="quizSteps">'+marks.map((k,i)=>'<span class="'+(i<step?"was":i===step?"now":"")+'">'+(i+1)+' '+phases[k]+'</span>').join("")+'</div>'+
      '<h2>'+help[m]+'</h2>'+
      '<p class="quizFine">'+(seen?"已经使用 "+total+" / 40 步工具预算":"可用工具预算 40 步")+' · 快捷键 1 / 2 / 3</p>'+
      '<div id="quizChoices">'+this.opts.map(([key,text,note,disabled],i)=>
        '<button data-quiz="'+key+'" '+(disabled?'disabled':'')+'><kbd>'+(i+1)+'</kbd><span><b>'+text+'</b><small>'+note+'</small></span>'+ico("arrow",15)+'</button>').join("")+'</div>'+
      '<button class="linkBtn" id="quizHint">'+ico("lens",15)+' 看看'+adv+'</button><p id="quizExplain" aria-live="polite"></p>';
    $$("#quizChoices button").forEach((el,i)=>el.onclick=()=>this.choose(i));
    $("#quizHint").onclick=()=>{
      this.asked=true;$("#quizHint").hidden=true;
      $("#quizExplain").innerHTML='<b>'+safe(adv)+'</b> '+hint(r,m).map(s=>'<span>'+safe(s)+'</span>').join(" ");
    };
    this.showClip("cue-"+m,r.cues[m].start,r.cues[m].frame);
  }
  choose(i){
    if(!this.ready||this.revealed||!this.opts[i]||this.opts[i][3])return;
    const r=this.row,[tag,title]=this.opts[i];
    const item={id:r.key,frame:r[this.mark],stage:this.mark,tag,title,hint:this.asked};
    this.path.push(item);this.events.push(item);
    if(marks.includes(tag))this.mark=tag;
    else{
      const path=r.paths[tag];
      const p3=r.selections.P3.path;
      this.answers.push({id:r.key,task:r.task,seed:r.seed,condition:r.condition,tag,ok:path.success,steps:path.steps,
        baseline:r.paths.C.success,delta:score(r,tag),P3:p3,P3success:r.paths[p3].success,choices:this.path});
      this.revealed=true;
    }
    this.render();
  }
  outcome(){
    const r=this.row,a=this.answers.at(-1),final=this.turn===this.rounds.length-1;
    const title=a.delta===1?"救回一局":a.delta===-1?"这次干预带来误伤":a.ok?"两条路都能完成":"两条路都没完成";
    const baseline=a.baseline,tag=a.tag;
    const counts=[["你的决定",tag],["继续原动作","C"],["Fast-RUA · P3",a.P3]];
    const hand=new URLSearchParams({study:r.key,frame:r[this.mark],seed:r.seed,track:a.tag});
    const replay=new URLSearchParams({case:r.key,a:"C",b:a.tag,frame:r[this.mark]});
    const rows=this.answers;
    const n=k=>rows.filter(r=>r[k]).length;
    $("#quizActions").innerHTML='<div class="quizResult '+(a.delta<0?"cost":"")+'">'+ico(a.ok?"check":"rewind",17)+'<b>'+title+'</b><span>'+signed(a.delta)+'</span></div>'+
      '<p class="quizFine">'+r.key.toUpperCase()+" · "+detail(r)+'</p><p class="quizPath">'+a.choices.map(c=>'<span>'+safe(c.title)+'</span>').join(" → ")+'</p>'+
      '<div class="quizCompare">'+counts.map(([label,t])=>{
        const p=r.paths[t];
        return '<div><span>'+label+'<small>'+labels[t]+'</small></span><b class="'+(p.success?"succ":"fail")+'">'+finish(p)+'</b><i>'+p.steps+' 步</i></div>';
      }).join("")+'</div>'+
      (final?'<p class="quizFinal">共 '+rows.length+' 局，你成功 '+n("ok")+' 局，原动作 '+n("baseline")+' 局，P3 成功 '+n("P3success")+' 局。</p>':"")+
      button("quizNext",final?"换一组练习":"下一局",final?"repeat":"arrow","green")+
      '<div class="quizLinks"><a href="#/study?'+replay+'">对照回放 '+ico("diagonal",13)+'</a>'+
      (this.conf.handroom?'<a href="#/hand?'+hand+'">现场接管 '+ico("diagonal",13)+'</a>':"")+'</div>';
    $("#quizNext").onclick=()=>{
      if(final)location.hash="#/decide?seed="+(1+Math.floor(Math.random()*1e7));
      else {this.turn++;this.next()}
    };
    this.showClip(tag,0,r.paths[tag].steps,r[this.mark]);
  }
  showClip(tag,start,end,origin=null){
    this.pause();
    this.ready=false;
    const clip=this.video,j=++this.version,cue=!this.revealed;
    this.start=start;this.end=end;
    $("#quizWait").hidden=false;
    $("#quizWait").textContent="正在读取画面";
    $("#quizTime").max=end-start;
    $("#quizTime").value=0;
    $("#quizPlay").disabled=cue&&!this.ready;
    $("#quizSpeed").value=cue?(this.mark==="probe"?".25":"1"):"2";
    $("#quizStep").textContent="第 "+end+" 步";
    $("#quizSensors").innerHTML="";
    $$("#quizChoices button").forEach(b=>b.disabled=true);
    const proceed=()=>{
      if(j!==this.version||this.ctrl.signal.aborted)return;
      this.ready=true;
      $("#quizPlay").disabled=false;
      if(cue)$$("#quizChoices button").forEach((el,i)=>el.disabled=Boolean(this.opts[i][3]));
      this.position();
    };
    clip.onerror=()=>{
      if(j!==this.version||this.ctrl.signal.aborted)return;
      $("#quizWait").hidden=false;
      $("#quizWait").textContent="当前浏览器无法解码此段，可查看指间距后作答。";
      proceed();
      $("#quizPlay").disabled=true;
      $("#quizTime").value=end-start;
      this.sensors(end-start);
    };
    clip.onloadeddata=()=>{
      if(j!==this.version||this.ctrl.signal.aborted)return;
      $("#quizWait").hidden=true;
      clip.playbackRate=Number($("#quizSpeed").value);
      if(origin!=null)clip.currentTime=at(origin);
      proceed();
      clip.play().catch(()=>{if(j===this.version)this.updatePlay()});
    };
    clip.src="/studydata/"+this.row.key+"/"+tag+".mp4";
    clip.load();
  }
  position(){
    if(!this.ready||this.ctrl.signal.aborted||!this.video)return;
    const frame=Math.min(this.end-this.start,Math.max(0,Math.floor(this.video.currentTime*20+.001)));
    $("#quizTime").value=frame;
    this.sensors(frame);
  }
  sensors(frame){
    const m=this.mark,r=this.row;
    $("#quizStep").textContent="第 "+(frame+this.start)+" 步";
    if(this.revealed){
      const a=this.answers.at(-1);
      $("#quizSensors").innerHTML='<span>实录 <b>'+r.key.toUpperCase()+'</b></span><span>终点 <b>'+a.steps+' 步</b></span><span>相对原动作 <b>'+signed(a.delta)+'</b></span>';
      return;
    }
    const cue=r.cues[m],last=cue.traces[frame]||cue.traces.at(-1);
    const delta=last.gap-cue.traces[0].gap;
    $("#quizSensors").innerHTML='<span>指间距 <b>'+last.gap.toFixed(1)+' mm</b></span>'+
      '<span>本段变化 <b>'+(delta>0?"+":"")+delta.toFixed(1)+' mm</b></span><span>腕部高度 <b>'+Math.round(last.z)+' mm</b></span>';
  }
  updatePlay(){
    if(!this.video||this.ctrl.signal.aborted)return;
    const active=!this.video.paused;
    $("#quizPlay").innerHTML=ico(active?"pause":"play",15);
    $("#quizPlay").setAttribute("aria-label",active?"暂停":"重新播放");
    if(!active){this.position();return}
    const draw=()=>{
      if(this.ctrl.signal.aborted||this.video.paused)return;
      this.position();this.loop=requestAnimationFrame(draw);
    };
    cancelAnimationFrame(this.loop);draw();
  }
  toggle(){
    if(!this.ready)return;
    if(!this.video.paused)this.pause();
    else{
      if(this.video.ended||this.video.currentTime>=this.video.duration-.04)this.seek(0);
      this.video.play().catch(()=>toast("此段无法播放"));
    }
  }
  seek(f){if(this.ready)this.video.currentTime=at(Math.max(0,Math.min(this.end-this.start,f)))}
  key(e,down){
    if(!down||!this.ready||e.repeat)return false;
    if(e.key===" ")this.toggle();
    else if(this.revealed&&e.key==="Enter")$("#quizNext").click();
    else if(!this.revealed&&["1","2","3"].includes(e.key))this.choose(Number(e.key)-1);
    else return false;
    return true;
  }
  pause(){this.video?.pause();cancelAnimationFrame(this.loop)}
  dispose(){
    this.ctrl.abort();
    this.pause();
    if(this.video){this.video.removeAttribute("src");this.video.load()}
  }
}

export const show=conf=>new Quiz(conf);
