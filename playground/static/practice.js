import {$,$$,app,ico,inventory,ftime,safe} from "./ui.js";

import {cupActions,gripReview,paintRaster} from "./roles.js";
import {featured} from "./counter.js";

const allLessons=conf=>({...conf.practice,...Object.fromEntries(featured(conf).map(v=>[v.id,v]))});
export const drill=(conf,k)=>{
  const extra=featured(conf).find(x=>x.id===k);
  if(extra)return "#/g1?task="+extra.task+"&mode=coach&seed=0&at=choice";
  const v=conf.practice[k];
  return "#/"+k+"?mode=coach&task="+v.task+"&seed="+v.seed;
};
const record=id=>{
  try{return JSON.parse(localStorage.getItem("embodied.practice.1."+id)||"null")}catch{return null}
};
export function school(conf){
  document.title="决策练习 · EasyEmbodied Lab";
  app.className="frame library practiceMap";
  const tasks=allLessons(conf),keys=Object.keys(tasks),n=keys.filter(k=>record(k)?.ok).length;
  app.innerHTML='<div class="intro"><div><h1>决策练习</h1><p>根据证据选动作，或先点「试算各选项」。最后三道人形家务会自动快进到做决定的时刻。</p></div>'+
    '<a class="btn sm" href="#/tasks">'+ico("back",15)+'返回任务库</a></div>'+
    '<div class="practiceProgress"><b>'+n+' / '+keys.length+' 项通过</b><div><i style="width:'+100*n/keys.length+'%"></i></div><span>练习进度只保存在此浏览器</span></div>'+
    '<div class="taskList">'+keys.map((k,j)=>{
      const v=tasks[k],mark=record(k);
      return '<a class="taskCard" href="'+drill(conf,k)+'" data-lesson="'+k+'"><div class="thumb"><img src="/gallery/'+k+'.webp" alt="">'+
        '<span class="badge">'+(mark?.ok?ico("check",14)+"已通过":mark?"再试一次":"练习 0"+(j+1))+'</span><span>'+(v.body||inventory[k].body)+'</span></div>'+
        '<div class="cardText"><div><h2>'+v.title+'</h2><p>'+v.text+'</p></div><span class="launch">'+ico("diagonal")+'</span></div></a>';
    }).join("")+
    '<a class="taskCard" href="'+(conf.development?"#/decide":"#/fork?seed=37")+'"><div class="thumb"><img src="/gallery/fork.webp" alt=""><span class="badge replay">附加挑战</span><span>LIBERO</span></div>'+
    '<div class="cardText"><div><h2>'+(conf.development?"这一爪，救不救":"你来交还")+'</h2><p>'+(conf.development?"只看当前证据，选好动作再揭晓结果。":"选一个交还时机，或回到第 85 步亲手操作。")+'</p></div><span class="launch">'+ico("diagonal")+'</span></div></a></div>'+
    '<footer class="colophon"><span>允许暂停、预演和回退，练习不计入实验结果。</span>'+(conf.challenge?'<a href="/download/challenge" download>'+ico("export",14)+' 下载十关离线试玩</a>':'')+'<a href="#/pair">打开双路对照 '+ico("arrow",14)+'</a></footer>';
  return {dispose(){}};
}
const errors={busy:"当前没有足够空闲的显存，或有另一条请求正在运行。",failed:"这次未能完成计算。",timeout:"本次推理超时，已释放资源。",invalid:"回复没有通过校验。",unavailable:"本机未启用推理。"};

export class Practice {
  constructor(live){
    this.parent=live;
    this.conf=live.conf;
    this.id=live.id;
    this.node=$("#lesson");
    this.defaultNext=$(".nextScene")?.outerHTML;
  }
  reset(){
    this.active=this.parent.opts.mode==="coach";
    this.recorded=null;
    this.resetReports();
    this.node.hidden=!this.active;
    this.node.innerHTML="";
    this.node.classList.remove("due","won");
    this.committed=false;this.mark="";
    const next=$(".nextScene");
    if(this.active){
      const lessons=allLessons(this.conf),keys=Object.keys(lessons);
      this.bonus=featured(this.conf).find(x=>x.task===this.parent.opts.challenge&&this.id==="g1");
      this.index=keys.indexOf(this.bonus?.id||this.id);
      this.total=keys.length;
      const key=keys[this.index+1];
      this.another=key&&this.bonus?'<a class="linkBtn nextLesson" href="'+drill(this.conf,key)+'">下一项 · '+lessons[key].title+ico("arrow",13)+'</a>':"";
      const follow=(this.parent.opts.seed+1)%60;
      const extra=this.parent.fingers||this.parent.leaving||this.parent.righting;
      const link=extra?"#/g1?task="+this.parent.opts.challenge+"&mode=coach&seed="+follow:key?drill(this.conf,key):"#/practice";
      this.next=link;
      this.nextTitle=extra?"下一局 · 初态 "+follow:key?"下一项 · "+lessons[key].title:"回到练习列表";
      if(next){
        next.href=link;
        next.innerHTML="<span>"+(key?"下一项":"查看")+"</span><b>"+(key?lessons[key].title:"练习进度")+"</b>"+ico("arrow",15);
      }
      if(next&&extra)next.innerHTML="<span>下一局</span><b>"+(this.parent.righting?"扶起倒杯":this.parent.leaving?"离场复查":"夹稳了吗")+" · "+follow+"</b>"+ico("arrow",15);
      $(".taskStart>a").href="#/practice";
      this.node.innerHTML='<p>准备练习…</p>';
    }else{
      if(next&&this.defaultNext)next.outerHTML=this.defaultNext;
      $(".taskStart>a").href="#/tasks";
    }
  }
  resetReports(){
    this.revealed=false;this.reports={};this.waiting=new Set();this.pending=false;this.last="";
  }
  get due(){return this.active&&!this.parent.browsing&&this.parent.latest?.question}
  request(op,value){
    const q=this.due;
    if(!q||this.pending||this.waiting.has(op))return;
    if(op==="answer"){
      this.parent.instrument?.audio.unlock();
      this.pending=true;
      if(["cup","fingers"].includes(q.id)){
        this.recorded={answer:q.frame,q,model:this.reports.inquire,canceled:this.waiting.has("inquire"),
          open:!!this.node.querySelector(".fingerSuggestion[open]")};
      }
    }else this.waiting.add(op);
    this.parent.socket.send(JSON.stringify({op,frame:q.frame,question:q.id,value}));
    this.render(true);
  }
  report(msg){
    const q=this.parent.latest?.question;
    if(!q||q.frame!==msg.frame||q.id!==msg.question)return;
    this.waiting.delete(msg.action);
    this.reports[msg.action]=msg.report;
    this.render(true);
    if(this.due&&innerWidth<1010)this.node.scrollIntoView({block:"nearest",behavior:"smooth"});
  }
  press(n){
    const q=this.due;
    if(!q)return false;
    const value=Object.keys(q.choices)[n];
    if(!value)return false;
    this.request("answer",value);return true;
  }
  focus(){
    if(!this.due)return false;
    this.node.scrollIntoView({block:"nearest",behavior:"smooth"});
    this.node.querySelector("[data-answer]")?.focus({preventScroll:true});
    return true;
  }
  track(msg){
    if(!this.active)return;
    if(msg.type==="branch"){
      this.resetReports();
      if(this.recorded&&this.recorded.answer>=msg.state.f)this.recorded=null;
    }
    const key=msg.state.question?.id+"-"+msg.state.question?.frame;
    if(this.last!==key){this.resetReports();this.last=key}
    if(this.due){
      this.parent.instrument?.audio.off();
      this.parent.clearKeys();
    }
    if(msg.state.result&&!this.committed){
      const s=msg.state,task=this.conf.practice[this.id],opts=this.parent.opts;
      const progressId=this.bonus?.id||this.id;
      if((this.bonus?opts.seed===0:opts.challenge===task.task&&task.seed===opts.seed)&&s.answers.length){
        const ok=s.result==="success";
        if(ok||!record(progressId)?.ok){
          try{localStorage.setItem("embodied.practice.1."+progressId,JSON.stringify({ok,t:s.t}))}catch{}
        }
      }
      this.committed=true;
    }
    if(msg.type==="branch")this.committed=false;
    this.render();
  }
  wristViews(q){
    // The snapshot includes both captured rasters when resuming mid-episode.
    // Older servers only supply ticks, so match those exactly in local history.
    const frames=q.wrist??q.age.map(age=>this.parent.history.find(s=>s.f<=q.frame&&
      s.optic?.kind==="cup"&&s.optic.tick===q.frame-age)?.optic);
    this.wrist=frames;
    return '<div class="fingerViews roleWrist">'+frames.map((v,i)=>
      '<figure>'+(v?'<canvas width="47" height="47" aria-label="腕部历史分割图"></canvas>':'<span>无历史图</span>')+
      '<figcaption>'+(i?"最后":"首次")+' · '+(q.capture_age||q.age)[i]*40+' ms 前</figcaption></figure>').join("")+
      '</div><p class="fingerLegend">绿色为杯口，两张图都拍于下降前。</p>';
  }
  advice(q,model,answer=null){
    if(q.id==="cup"&&!q.advice)return "";
    const finger=q.id==="fingers";
    const live=model?.status==="ok";
    const votes=live?model:finger?q.advice?.with:q.advice;
    const hit=live||(finger?!!votes:!!votes?.matched);
    const labels=finger?q.choices:cupActions;
    const recommendation=finger?(live?model.recommendation:q.recommendation):votes?.tool;
    const reason=finger?(live?model.reason:q.reason):hit?
      recommendation==="fallback"?"候选换序后意见不同，回退到 JEPA 阈值。":"两次选择一致。":
      "没有匹配的缓存。自动策略会回退到 JEPA 阈值。";
    const outcome=finger?gripReview(reason):"";
    const pick=finger?(live?"live-choice":"recommended"):(live?"model":"cache");
    const error=model&&!live?'<p class="coachErr">'+(errors[model.status]||errors.failed)+'</p>':"";
    const source=live?"Fast-RUA · 本机推理":hit?"Fast-RUA · 离线缓存":"Fast-RUA · 未命中缓存";
    const title=live?source+" · "+(model.ms/1000).toFixed(1)+" s":source;
    const pair=hit?'<div class="roleVotes"><span>正序</span><b>'+safe(labels[votes.normal])+
      '</b><span>反序</span><b>'+safe(labels[votes.reverse])+'</b></div>':"";
    const why=outcome==="未触发"&&hit?"JEPA 未超限，以上两票仅供对照，未参与决定。":reason;
    const choice=answer?'<p class="rolePicked"><b>'+(answer.source==="user"?"你自行选择":"你采用方案")+'</b> · <span>'+safe(answer.label)+'</span></p>':
      hit||finger?'<button class="linkBtn" data-answer="'+pick+'">采用 · '+safe(labels[recommendation])+ico("arrow",13)+'</button>':"";
    const display=live?'<p>本机峰值显存 '+(model.peak_mib/1024).toFixed(1)+' GiB</p>':"";
    const shown=!!answer||live||this.revealed;
    const summary=answer?"本次判断":live?"查看本机推理结果":"看 Fast-RUA 建议与检查";
    return error+'<details class="fingerSuggestion"'+(shown?' open':'')+'><summary>'+summary+'</summary>'+
      '<p class="roleVoteSource">'+safe(title)+'</p>'+pair+display+
      '<p class="roleReason">'+safe(why)+'</p>'+
      (finger?'<p>检查后建议 · '+safe(labels[recommendation])+'</p>':"")+choice+'</details>';
  }
  question(q){
    const lab=this.reports.preview,model=this.reports.inquire;
    const gpu=this.waiting.has("inquire"),cpu=this.waiting.has("preview");
    const isCup=q.id==="cup",finger=q.id==="fingers",inquire=(isCup&&!!q.advice)||finger;
    const photos=finger?'<div class="fingerViews">'+q.views.map((image,i)=>
      '<figure><img width="128" height="128" src="data:image/png;base64,'+safe(image)+'" alt="夹指和杯子俯视分割"><figcaption>'+(i?"闭爪后":"闭爪前")+'</figcaption></figure>'
    ).join("")+'</div><p class="fingerLegend"><i></i>杯子<i></i>两指　图上方为柜内深处</p>':"";
    const proof=q.id==="exit"?exitReadings(q):isCup?this.wristViews(q):
      finger?'<p class="roleOffset">'+(q.offset==null?"俯视图未能同时定位杯子和两指":"杯心相对两指偏移 "+Math.abs(q.offset).toFixed(1)+" mm")+'</p>':"";
    const choices=Object.entries(q.choices).map(([k,s],i)=>'<button data-answer="'+k+'"><kbd>'+(i+1)+'</kbd>'+s+ico("arrow",14)+'</button>').join("");
    let extra="";
    if(inquire&&this.conf.live_advice&&model?.status!=="ok"){
      extra+='<button class="linkBtn" id="askRUA"'+(gpu?" disabled":"")+'>'+ico("bolt",15)+(gpu?"本机推理中…":"现场问 Fast-RUA")+'</button>';
    }
    if(!lab?.options)extra+='<button class="linkBtn" id="trialRun"'+(cpu?" disabled":"")+'>'+ico("fork",15)+(cpu?"试算中…":"试算各选项")+'</button>';
    let estimate="";
    if(lab?.options){
      estimate='<div class="practiceTrial"><b>同一快照的试算结果</b><p>计算到本局结束，之后的决定交给默认策略。试算会使用当前模拟器的完整状态。</p>'+
        Object.entries(lab.options).map(([k,r])=>'<div><span>'+safe(q.choices[k])+'</span><em class="'+(r.ok?"greenText":"badText")+'">'+safe(this.id==="piano"?r.outcome:(r.ok?"通过":"未完成"))+'</em><time>'+r.seconds.toFixed(2)+' s</time></div>').join("")+'</div>';
    }else if(lab)estimate='<p class="coachErr">本次试算失败，可直接作答。</p>';
    const clipped=isCup&&q.advice?.peak>=6?'<p class="practiceTip">模型收到的偏差最高记为 6×。上方显示当前实测比值。</p>':"";
    return '<h3>'+safe(q.title)+'</h3><p>'+safe(q.info)+'</p>'+clipped+photos+proof+'<div class="answerChoices">'+choices+'</div>'+
      (inquire?this.advice(q,model):"")+
      (extra?'<div class="coachChoices">'+extra+'</div>':"")+
      (inquire&&this.conf.live_advice&&model?.status!=="ok"?'<p class="practiceTip">'+(gpu?"暂停在当前快照。直接选动作会停止本次推理。":"仅使用本机显卡，约 20 秒。点击后才加载，不调用外部 API。")+'</p>':"")+
      estimate;
  }
  render(force=false){
    if(!this.active||!this.parent.latest)return;
    const p=this.parent,s=p.latest,q=this.due,prior=s.answers?.at(-1),lesson=this.conf.practice[this.id];
    const canRetry=prior&&prior.frame>=p.earliest&&prior.frame<s.f;
    const identity=[p.browsing,q?.id,q?.frame,s.result,prior?.frame,canRetry,s.mode,p.paused,this.pending].join(".");
    if(!force&&this.mark===identity)return;
    const changed=identity!==this.mark;
    this.mark=identity;
    this.node.classList.toggle("due",!!q);
    this.node.classList.toggle("won",s.result==="success");
    const selected=this.conf.practice[this.id].task===p.opts.challenge&&p.opts.seed===lesson.seed;
    const recommended=selected||p.fingers||p.leaving||p.righting?"":'<a href="'+drill(this.conf,this.id)+'" class="linkBtn presetBtn">使用推荐初态 '+ico("arrow",14)+'</a>';
    let content="";
    if(q)content=this.question(q);
    else if(p.browsing)content='<p>正在回看。点击“从此刻重试”可回到当时的决定。</p>';
    else if(s.result){
      content='<h3>'+(s.result==="success"?"任务通过":"本次未完成")+'</h3><p>'+safe(s.note)+'</p>'+
        '<a class="linkBtn nextPractice" href="'+this.next+'">'+this.nextTitle+ico("arrow",14)+'</a>';
    }else{
      const first=prior?"已选 · "+prior.label:p.righting?"先看看杯子怎么倒的":p.leaving?"准备离开了吗？":p.fingers?"抬手前做一次判断":lesson.title;
      let text=s.mode==="manual"?"手动控制已接管。交还自动后可继续。":prior?"继续观察选择带来的影响。":lesson.text+" 仿真会在需要你判断时自动暂停。";
      if(this.id==="home"&&!selected&&!prior)text="下降前会暂停。可自行选择，或展开 Fast-RUA 建议。";
      else if(!selected&&!prior)text="自选情境，可能没有提问。试试推荐初态，或使用现场干预。";
      if(p.righting)text=prior?"点击“夹杯”“转腕”“放正”或“补关”查看实际动作。":"点击“做判断”快进到第 949 帧。点击“碰倒前”则会停在外力生效前一刻。";
      if(p.leaving)text=prior?"剩余任务由反馈控制器完成。点“结局”查看完成情况与用时。":"点击“做判断”快进到第 949 帧，复查杯垫与柜门。也可以提前在放杯后碰一下杯底。";
      if(p.fingers)text=prior?(s.finger?.case?"本局是「"+s.finger.case+"」。点击“结局”运行到最终状态。":"继续观察执行结果。"):"点击“做判断”，逐帧推进到闭爪结束。再选动作，尽量不浪费时间。";
      content='<h3>'+safe(first)+'</h3><p>'+safe(text)+'</p>';
    }
    if(!q&&!p.browsing&&this.recorded&&prior?.frame===this.recorded.answer){
      content+=this.advice(this.recorded.q,this.recorded.model,prior);
    }
    if(this.another&&s.result==="success")content+=this.another;
    if(p.righting&&s.result&&s.righting)content+='<p>侧夹接触 '+s.righting.contacts+' 帧 · 杯身中心离台峰值 '+s.righting.height+' mm<br>仿真 '+Number(s.t).toFixed(2)+' 秒</p>';
    if(p.leaving&&s.result&&s.restore?.case)content+='<p>干扰揭晓 · '+safe(s.restore.case)+'　'+Number(s.t).toFixed(2)+' 秒<br>放回 '+s.restore.repick+' 次，补关 '+s.restore.door+' 次'+(s.restore.tilt?"。夹具不能可靠扶起或够到该杯子。":"")+'</p>';
    if(p.fingers&&s.result&&s.finger?.case)content+='<p>干扰揭晓 · '+safe(s.finger.case)+'　仿真 '+Number(s.t).toFixed(2)+' 秒</p>';
    if(p.leaving&&s.result&&s.restore?.tilt&&this.conf.righting)content+='<a class="linkBtn" href="#/g1?task=kitchen-right&mode=coach&seed=0">试试新的侧夹扶杯动作 '+ico("arrow",13)+'</a>';
    const retry=!p.browsing&&canRetry?
      '<button class="linkBtn" id="again">'+ico("rewind",14)+'回到上次决定 · '+ftime(prior.frame*.04)+'</button>':"";
    this.node.innerHTML='<div class="coachHead"><a href="#/practice">决策练习　'+(p.righting?"G1 · 扶杯":p.leaving?"G1 · 离场":p.fingers?"G1 · 起杯":(this.index+1)+" / "+this.total)+'</a><span>'+(q?"轮到你了":s.result?"本局结束":"可回退")+'</span></div>'+content+
      (retry||recommended?'<div class="practiceLast">'+retry+recommended+'</div>':"");
    if(q?.id==="cup")$$(".roleWrist figure",this.node).forEach((el,i)=>{
      if(this.wrist[i])paintRaster(el.querySelector("canvas"),this.wrist[i]);
    });
    const reveal=this.node.querySelector(".fingerSuggestion");
    if(q&&reveal)reveal.ontoggle=()=>{if(reveal.isConnected)this.revealed=reveal.open};
    if(force&&q)p.roles.paint(p.info,s,p.logs,this);
    for(const b of $$("[data-answer]",this.node)){
      b.disabled=this.pending;
      b.onclick=()=>this.request("answer",b.dataset.answer);
    }
    if($("#trialRun"))$("#trialRun").onclick=()=>this.request("preview");
    if($("#askRUA"))$("#askRUA").onclick=()=>this.request("inquire");
    if($("#again"))$("#again").onclick=()=>p.send("rewind",prior.frame);
    if(q&&changed&&!force){
      if(document.fullscreenElement)document.exitFullscreen().catch(()=>{});
      $("#viewport").classList.remove("expanded");
      if(innerWidth<1010)this.node.scrollIntoView({block:"nearest",behavior:"smooth"});
    }
  }
}

function exitReadings(q){
  const v=q.reading,door=q.door;
  const x=v.valid?64-v.xy[0]*358:0,y=v.valid?50-v.xy[1]*358:0;
  const a=Math.min(96,Math.max(0,(door||0)*352));
  return '<div class="exitSight">'+
    '<figure><svg viewBox="0 0 128 110" role="img" aria-label="俯视杯垫与杯心位置">'+
    '<circle cx="64" cy="50" r="29" fill="#a0d7bb"/><circle cx="64" cy="50" r="14.7" stroke="#087650" stroke-width="1.3" stroke-dasharray="3,2" fill="#c7ecdb"/>'+
    (v.valid?'<path d="M64 50 L'+x+' '+y+'" stroke="#925424"/><rect x="'+(x-11.2)+'" y="'+(y-12.2)+'" width="22.4" height="24.4" rx="4" fill="#e86f31"/><circle cx="'+x+'" cy="'+y+'" r="3" fill="white"/>':'')+
    '</svg><figcaption>橙色为杯子</figcaption></figure>'+
    '<figure><svg viewBox="0 0 128 110" role="img" aria-label="滑门读数">'+
    '<rect x="16" y="23" width="96" height="54" rx="4" fill="#d4c5a6"/><path d="M16 42 H112 M16 59 H112" stroke="#b1a583" stroke-width="2"/>'+
    '<rect x="16" y="20" width="'+a+'" height="60" rx="3" fill="#57938b"/>'+
    '<rect x="'+Math.max(16,a+5)+'" y="35" width="5" height="29" rx="2" fill="#163737"/>'+
    '<path d="M107.5 15 V87" stroke="#e86933" stroke-width="1.5" stroke-dasharray="3,2"/>'+
    '</svg><figcaption>虚线为关门目标</figcaption></figure></div>'+
    '<p class="exitHelp">根据本次测距绘制。先选一项，选择修补后系统会再复查一次。</p>';
}
