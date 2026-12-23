import {$,$$,app,ico,button,iconBtn,options,cap,safe,grabFile,toast,modal,ftime} from "./ui.js";

import {variants,filters,explainLate,lateSummary,lateFilter,lateExplain} from "./late.js";
import {roleGuide,roleActor,roleReview,studyRoles} from "./graspRoles.js";

const FPS=20;
const branches={
  redraw:"晚重采样",inspect:"微抬 25 mm",back:"上撤 65 mm",
  C:"继续原候选",H:"仅重新采样",B:"首个技能后交还",D_retry:"试探前退抓",
  hold:"闭爪 5 步后交还",P_retry:"闭爪后退开重抓",P_more:"闭爪后再保持 5 步"
};
const modes={D:"立即选择",P0:"预先选择",P1:"加本体感知",P2:"再加新画面",P3:"再加预测偏差",
  mask:"只加可用性",swap:"错配偏差",reverse:"反转候选顺序"};
const tools={inspect:"微抬复查",regrip:"返回抓取点",close:"原地闭爪",retry_grasp:"退开重抓",handback:"交还控制"};
const places={3:"饼干盒上",5:"小烤盅上",8:"盘子旁"};
const anchors={late:"晚复查",first:"选择动作",second:"技能结束",probe:"试探结束"};
const conditions={clean:"无干扰",slip_short:"短滑脱",slip_long:"长滑脱"};
const reasons={no_candidate:"窗口内没有合法动作",no_safe_primary:"没有适用的闭爪或回抓动作",probe_unavailable:"无法继续做原地闭爪试探",primary_terminal:"首个技能期间回合已结束",probe_terminal:"闭爪试探期间回合已结束"};
const result=p=>p.success?'<b class="succ">成功 · '+p.steps+' 步</b>':'<b class="fail">未完成 · '+p.steps+' 步</b>';
const abortMsg="没有可用的实录。";
const lookup=(row,p)=>row.paths[p]?p:row.selections[p].path;
const pull=async(path,signal)=>{
  const r=await fetch("/studydata/"+path,{cache:"no-store",signal});
  if(!r.ok)throw Error("记录读取失败，请刷新。");
  return r.json();
};

function pane(i){
  return '<section class="forkPane panel"><div class="clipHead"><b><span>'+"AB"[i]+'</span></b><select class="studyChoice" aria-label="'+"AB"[i]+' 侧策略"></select><i class="clipResult"></i></div>'+
    '<div class="clip"><video playsinline muted preload="auto" disablepictureinpicture></video>'+roleActor()+'<span class="frontTag">前视</span><span class="wristTag">腕部</span><div class="vidErr" hidden></div></div>'+
    '<div class="clipText"><div class="clipMeta"></div><div class="clipStats"></div></div></section>';
}

function page(report,link){
  const c=report.counts,late=!!report.late;
  const title=late?"晚复查对照":"抓取决策对照";
  const intro=late?"先让原策略再走 30 步。"+c.n+" 局中有 "+c.compared+" 局触发晚复查，选择一局试试。":c.n+" 个预先指定的回合，"+c.compared+" 个有二次选择。挑一局，比较同一状态下的不同动作。";
  const extra=late?'<a class="btn sm" href="#/study">'+ico("back",14)+'早期分叉</a>':link?'<a class="btn sm" href="#/study?case=l15&frame=105">'+ico("fork",14)+'晚复查</a>':"";
  return '<div class="taskHead"><div class="taskStart"><a href="#/fork" class="icon square" aria-label="回到历史案例">'+ico("back")+'</a>'+
    '<div><div class="titleRow"><h1>'+title+'</h1><span class="ver">'+(report.preview?"调试预览":"开发集")+'</span><i class="divider"></i><span class="robot">LIBERO · 三个任务</span></div>'+
    '<p>'+intro+'</p></div></div>'+
    '<div class="studyLinks">'+extra+'<a href="#/decide" class="btn sm">'+ico("fork",14)+'抓取练习</a><button class="linkBtn" id="studyAbout">'+ico("info",15)+'怎么看</button></div></div>'+
    '<section class="panel cases">'+
    '<div class="studyFilt" id="studyFilt"'+(c.n<=12?" hidden":"")+'>'+
    '<select id="pool" aria-label="筛选回合">'+options(late?filters:{all:"全部回合",pilot:"先导 12 例",more:"后续 60 例",second:"有二次选择",flip:"成败会变",loss:"P3 误伤",win:"P3 挽回"},"all")+'</select>'+
    '<select id="taskFilter" aria-label="筛选抓取位置">'+options({any:"所有位置",t3:"饼干盒上",t5:"小烤盅上",t8:"盘子旁"},"any")+'</select>'+
    '<select id="slip" aria-label="筛选干扰">'+options({any:"全部干扰",...conditions},"any")+'</select>'+
    '<select id="studyJump" aria-label="跳转回合"></select><span id="studyTotal"></span></div>'+
    '<div class="seedPicker"><b>回合</b><div class="studyPages"><button id="lessCases" class="icon" title="上一页" aria-label="上一页">'+ico("back",15)+'</button><div id="seeds"></div><button id="moreCases" class="icon" aria-label="下一页" title="下一页">'+ico("arrow",15)+'</button></div></div>'+
    '<div class="segment">'+["双视角","前视","腕部"].map((name,i)=>'<button data-lens="'+["both","front","wrist"][i]+'" class="'+(i===0?"active":"")+'">'+name+'</button>').join("")+'</div></section>'+
    '<div class="studyLead"><h2 id="caseTitle"></h2><div class="segment" id="studyPresets"></div></div>'+
    roleGuide()+
    '<div class="studyClips" id="studyClips">'+pane(0)+pane(1)+'</div>'+
    '<section class="panel replayBar"><div class="rangeRow"><span class="frameNo">第 <b id="studyStep">0</b><span class="grStepUnit"> 步</span></span>'+
    '<div class="filmRange"><input id="studyTime" type="range" min="0" max="220" value="0" step="1" aria-label="两路同步步数"></div><span id="studyClock">0 / 220</span></div>'+
    '<div class="studyTools">'+button("studyRun","播放","play","green sm")+iconBtn("studyZero","回到开头","repeat","square")+iconBtn("studyNext","下一步","step","square")+
    '<select id="studyRate" aria-label="回放速度">'+options({"0.25":"0.25×","0.5":"0.5×",1:"1×",2:"2×"},1)+'</select>'+
    '<div class="studyMarks"></div><span class="push"></span>'+iconBtn("studyDownload","导出本次对照","export","square")+'</div></section>'+
    roleReview()+
    '<div class="pairGrid"><section class="panel observation" id="studyMessage"></section><section class="panel observation" id="studyJoin"></section></div>'+
    '<section class="panel summary" id="studyStats"></section><section class="panel summary" id="costPanel" hidden></section><section class="panel summary" id="studyTable"></section>';
}

function summary(report){
  const labels={C:"继续原候选",H:"仅重采样",B:"第一项技能后交还",...modes,alarm:"仅 R 报警时允许 P3"};
  const c=report.counts;
  const columns=Object.keys(labels).filter(k=>c.modes[k]);
  const focus=columns.filter(k=>!["reverse","alarm","mask","swap"].includes(k));
  const matrix=report.cases.map(r=>'<tr data-study-row="'+r.key+'"><td><button class="linkBtn">'+r.key.toUpperCase()+'</button></td><td>'+r.task+' / '+r.seed+'</td>'+
    '<td>'+conditions[r.condition]+'</td><td>'+(r.alarm||"—")+'</td><td>'+(tools[r.selected]||"—")+'</td>'+focus.map(k=>{
      const sel=r.selections[k],v=r.paths[sel.path];
      return '<td><span class="'+(sel.fallback?"muted":v.success?"succ":"fail")+'" title="'+safe(branches[sel.path])+'">'+
         (v.success?"成功":"失败")+(sel.guarded?" *":sel.fallback?" ·":"")+'</span></td>';
    }).join("")+'</tr>').join("");
  $("#studyTable").innerHTML='<div class="panelHead"><h2>所有预定回合</h2><a class="linkBtn" href="/studydata/index.json" download="grasp-development.json">'+ico("export",15)+'实验记录</a></div>'+
    '<p>回合编号可以切换上方实录。R 表示原监控建议恢复，S 表示重采样，C 表示继续。灰色圆点表示没有相应选择点，沿用可执行的前缀。星号表示工具被保护规则拦下，改为交还。</p>'+
    '<div class="tableWrap"><table><thead><tr><th>回合</th><th>任务 / 初态</th><th>干扰</th><th>建议</th><th>第一项</th>'+focus.map(k=>'<th>'+k+'</th>').join("")+'</tr></thead><tbody>'+matrix+'</tbody></table></div>';
  const rows=columns.map(k=>{
    const r=c.modes[k];
    return '<tr><td><b>'+k+'</b>　'+labels[k]+'</td><td>'+r.ok+' / '+c.n+'</td><td>'+r.paired+' / '+c.compared+'</td><td>'+r.wins+'</td><td>'+r.losses+'</td><td>'+r.guarded+'</td></tr>';
  }).join("");
  $("#studyStats").innerHTML='<h2>额外观察改变了选择吗</h2><p>'+c.aa+' 个首次分叉通过了相同动作的重复运行，'+c.alarm+' 个首次分叉触发 R 报警。'+
    c.compared+' 个可比较的二次决策里，'+c.mixed+' 个按不同后续动作会得到不同成败。所有回合限 220 步。</p>'+
    '<div class="tableWrap"><table><thead><tr><th>方法</th><th>全部成功</th><th>可比较子集成功</th><th>较 C 挽回</th><th>较 C 变差</th><th>保护交还</th></tr></thead><tbody>'+rows+'</tbody></table></div>'+
    (c.modes.P3?'<p>P3 与 P2 有 '+c.changes.P2_P3.choice+' 次选择不同，实际执行的后续路径有 '+c.changes.P2_P3.path+' 次不同。反过来排列 P3 的候选，会改变 '+c.changes.P3_reverse.choice+' 次选择。菜单顺序也可能影响结果。</p>':"")+
    '<p>分叉窗口由开发计划预先给定。即使首次监控没有请求接管，也可能做离线干预试验。动作相同的选择器复用同一条轨迹。这里不能估计开放场景成功率，也没有使用锁定验证集。</p>';
}

class Study{
  constructor(conf){
    this.conf=conf;
    this.alive=true;
    this.epoch=0;
    this.videos=[];
    this.speed=1;
    this.f=0;
    this.abort=new AbortController();
    app.className="frame study";
    document.title="抓取决策对照 · EasyEmbodied Lab";
    this.read().catch(e=>{
      if(this.alive)app.innerHTML='<div class="opening">'+safe(e.message)+'</div>';
    });
  }
  async read(){
    const focus=new URLSearchParams(location.hash.split("?")[1]||"").get("case");
    const delayed=this.delayed=!!this.conf.late&&/^l\d\d$/.test(focus);
    const info=this.info=await pull(delayed?"late.json":"index.json",this.abort.signal);
    if(!this.alive)return;
    if(!info.cases.length)throw Error(abortMsg);
    app.innerHTML=page(info,this.conf.late);
    if(delayed){lateSummary(info,conditions);document.title="晚复查对照 · EasyEmbodied Lab"}
    else summary(info);
    if(!delayed&&(!info.preview||info.counts.n===12||info.counts.n===72)){
      Promise.all([import("./ledger.js"),pull("policies.json",this.abort.signal)]).then(([ui,data])=>{
        if(this.alive)ui.ledger(this,data);
      }).catch(e=>{if(this.alive)console.warn("没有对应的接管账本",e.message)});
    }
    this.videos=$$("video",app);
    this.panes=$$(".forkPane",app);
    this.select=$$(".studyChoice",app);
    this.videos.forEach(v=>v.muted=true);
    this.select.forEach((el,i)=>el.onchange=()=>{el.blur();this.labels[i]=el.value;this.load(this.f)});
    $("#studyAbout").onclick=()=>{
      this.pause();
      if(delayed)return explainLate();
      modal("同一帧，换一个决定",'<h3>两个选择点</h3><p>先比较继续 C、只重采样 H 与执行首个恢复技能后交还 B。若有安全的动作，再用相同的 5 步闭爪作为试探。播放时，两列都显示前视和腕部相机，可单独放大其中一种视角。</p>'+
        '<h3>逐项增加信息</h3><p>D 在试探前立刻行动。P0 先选好后续动作，再闭爪。P1 能用更新后的夹爪与腕部位置，P2 还能看新图像，P3 再加入短时预测偏差。正反序、错配和可用性对照用来检查选择器受什么影响。退抓要求空爪且目标在工作空间内。</p>'+
        '<h3>试一次自己的动作</h3><p>这里的画面是已执行的分支录像。在“从快照接管”里选择一项，启动独立的 LIBERO 物理环境。新的手动轨迹不会改变这批结果。</p>');
    };
    $("#seeds").onclick=e=>{const key=e.target.closest("button")?.dataset.case;if(key)this.choose(key)};
    for(const el of $$("#studyFilt select:not(#studyJump)"))el.onchange=()=>this.filter(el);
    $("#studyJump").onchange=e=>this.choose(e.target.value);
    $("#lessCases").onclick=()=>this.choose(this.pool[Math.max(0,this.start-12)].key);
    $("#moreCases").onclick=()=>this.choose(this.pool[Math.min(this.pool.length-1,this.start+12)].key);
    $$("[data-study-row]").forEach(tr=>tr.onclick=()=>{this.resetPool();this.choose(tr.dataset.studyRow);window.scrollTo({top:0,behavior:"instant"})});
    $$("[data-lens]").forEach(b=>b.onclick=()=>{
      $$("[data-lens]").forEach(k=>k.classList.toggle("active",k===b));
      $("#studyClips").className="studyClips "+b.dataset.lens;
    });
    $("#studyRun").onclick=()=>this.toggle();
    $("#studyZero").onclick=()=>this.seek(0);
    $("#studyNext").onclick=()=>this.seek(this.f+1);
    $("#studyTime").oninput=e=>this.seek(Number(e.target.value));
    $("#studyRate").onchange=e=>{
      this.speed=Number(e.target.value);e.target.blur();
      this.videos.forEach(v=>v.playbackRate=this.speed);
    };
    $("#studyDownload").onclick=()=>{if(this.paths)grabFile({case:this.row,policies:this.labels,rate:FPS,tracks:this.paths},this.row.key+"-pair.json")};
    const q=new URLSearchParams(location.hash.split("?")[1]||"");
    this.resetPool();
    this.choose(q.get("case"),q);
  }
  resetPool(){
    $("#pool").value="all";$("#slip").value=$("#taskFilter").value="any";
    this.pool=this.info.cases;
  }
  filter(el){
    el.blur();
    const set=$("#pool").value,t=$("#taskFilter").value,k=$("#slip").value;
    const filtered=this.info.cases.filter(r=>{
      if(t!=="any"&&"t"+r.task!==t||k!=="any"&&k!==r.condition)return false;
      if(this.delayed)return lateFilter(r,set);
      if(set==="second")return r.available;
      if(set==="pilot"||set==="more")return (Number(r.key.slice(1))<=12)===(set==="pilot");
      if(set==="flip")return new Set(["hold","P_more","P_retry"].filter(n=>r.paths[n]).map(n=>r.paths[n].success)).size>1;
      if(set==="win"||set==="loss")return r.selections.P3&&r.paths.C.success!==r.paths[lookup(r,"P3")].success&&r.paths.C.success===(set==="loss");
      return true;
    });
    if(!filtered.length){this.resetPool();toast("这组条件没有匹配的回合，已显示全部")}
    else this.pool=filtered;
    this.choose(this.pool.includes(this.row)?this.row.key:this.pool[0].key);
  }
  choose(key,q){
    const row=this.row=this.info.cases.find(r=>r.key===key)||this.info.cases[0];
    if(!this.pool.includes(row))this.resetPool();
    const i=this.pool.indexOf(row);
    this.start=Math.floor(i/12)*12;
    $("#seeds").innerHTML=this.pool.slice(this.start,this.start+12).map(r=>'<button data-case="'+r.key+'">'+r.key.toUpperCase()+'</button>').join("");
    $("#studyJump").innerHTML=this.pool.map(r=>'<option value="'+r.key+'"'+(r===row?' selected':'')+'>'+r.key.toUpperCase()+' · '+r.task+' / '+r.seed+' · '+conditions[r.condition]+'</option>').join("");
    $("#studyTotal").textContent=(i+1)+" / "+this.pool.length;
    $("#lessCases").hidden=$("#moreCases").hidden=this.pool.length<=12;
    $("#lessCases").disabled=i<12;
    $("#moreCases").disabled=this.start+12>=this.pool.length;
    $$("#seeds button").forEach(b=>{
      b.classList.toggle("active",b.dataset.case===row.key);
      b.setAttribute("aria-pressed",String(b.dataset.case===row.key));
    });
    $$("[data-study-row]").forEach(el=>el.classList.toggle("active",el.dataset.studyRow===row.key));
    const choices=this.choices={};
    for(const [tag,label] of Object.entries(branches)){
      if(row.paths[tag])choices[tag]=(tag.length===1?tag+" · ":"")+label;
    }
    for(const [tag,label] of Object.entries(this.delayed?variants:modes)){
      if(this.delayed?row.selections[tag]:row.choices[tag])choices[tag]=tag+" · "+label;
    }
    const fallback=this.delayed?"redraw":choices.P3?"P3":choices.B?"B":choices.H?"H":"C";
    this.labels=["a","b"].map((k,i)=>Object.hasOwn(choices,q?.get(k))?q.get(k):i?fallback:"C");
    this.select.forEach((el,i)=>el.innerHTML=options(choices,this.labels[i]));
    $("#caseTitle").innerHTML=row.key.toUpperCase()+' <span class="muted">·</span> '+places[row.task]+'的黑碗 <span class="ver">'+conditions[row.condition]+'</span>';
    const pairs=this.delayed?[["C","redraw","只换采样"],["C","back","上撤重抓"],["inspect","back","抬多高"],["normal","reverse","换顺序"]]:[["C","H","只换采样"],["B","hold","多闭一次"],["P0","P3","读反馈"],["P2","P3","加预测"],["P3","reverse","换顺序"]];
    $("#studyPresets").innerHTML=pairs.filter(([a,b])=>choices[a]&&choices[b]).map(([a,b,title])=>
      '<button data-a="'+a+'" data-b="'+b+'">'+title+'</button>').join("");
    $$("[data-a]",$("#studyPresets")).forEach(b=>b.onclick=()=>this.preset(b.dataset.a,b.dataset.b,this.f));
    $(".studyMarks").innerHTML=(this.delayed?'<button data-step="'+row.check.loss+'" class="linkBtn">疑似滑脱 '+row.check.loss+'</button>':"")+row.anchors.map(r=>'<button data-step="'+r.frame+'" class="linkBtn">'+anchors[r.kind]+' '+r.frame+'</button>').join("");
    $$(".studyMarks [data-step]").forEach(b=>b.onclick=()=>this.seek(Number(b.dataset.step)));
    const frame=q?.has("frame")?Number(q.get("frame")):Math.max(0,(row.first||15)-15);
    this.load(Number.isFinite(frame)?Math.round(frame):0);
  }
  preset(a,b,frame){
    if(!(a in this.choices&&b in this.choices))return;
    this.labels=[a,b];
    this.select.forEach((el,i)=>el.value=this.labels[i]);
    this.load(frame);
  }
  explain(){
    const r=this.row,proposal=r.alarm==="R"?"恢复":r.alarm==="S"?"重采样":"继续";
    const same=this.tracks[0]===this.tracks[1];
    const picked=tools[r.selected];
    const description=r.duration?"从第 "+r.onset+" 步开始，夹爪被强制打开 "+r.duration+" 步。":"这一局没有施加滑脱干扰。";
    const prefix=r.first?"第 "+r.first+" 步监控建议"+proposal+"。":"指定窗口内没有可分叉的动作。";
    const detail=r.available?(picked+"后到第 "+r.second+" 步，再闭爪至第 "+r.probe+" 步。"+(r.guard.retry_after?"试探后可以退抓。":"此时禁止退抓。")):reasons[r.coverage];
    $("#studyMessage").innerHTML=this.delayed?lateExplain(r,same):'<div class="panelHead"><h3>观察什么</h3><span class="ver">任务 '+r.task+' · 初态 '+r.seed+'</span></div>'+
      '<p>'+[description,prefix,detail].map(s=>'<span>'+safe(s)+'</span>').join(" ")+'</p><p>'+(same?"两种选择最终对应同一段动作和录像。":"上方的每个选项都对应实际执行过的动作。较早结束的一侧停在末帧。")+'</p>';
    const group=this.info.cases.filter(c=>r.task===c.task&&r.seed===c.seed);
    if(group.length>1){
      $("#studyMessage").insertAdjacentHTML("beforeend",'<div class="studyVariants">同一初态 '+group.sort((a,b)=>a.duration-b.duration).map(c=>'<button data-variant="'+c.key+'" class="linkBtn"'+(c===r?" disabled":"")+'>'+conditions[c.condition]+' · '+c.key.toUpperCase()+'</button>').join("")+'</div>');
      $$("[data-variant]").forEach(b=>b.onclick=()=>{this.choose(b.dataset.variant);window.scrollTo(0,0)});
    }
    const buttons=r.anchors.map(a=>{
      const right=this.tracks[1];
      const track=a.tracks.includes(right)?right:a.tracks[0];
      const query=new URLSearchParams({study:r.key,seed:r.seed,frame:a.frame,track});
      return '<a class="btn sm" href="#/hand?'+query+'">第 '+a.frame+' 步 '+ico("diagonal",13)+'</a>';
    }).join("");
    $("#studyJoin").innerHTML='<div class="panelHead"><h3>从快照接管</h3><span class="ver">LIBERO</span></div>'+
      (this.conf.handroom&&buttons?'<p>进入实时仿真，首选 B 侧对应的合法动作带。可以自己移动、松爪或让策略根据新画面重规划。</p><div class="studyTake">'+buttons+'</div>':'<p>这里提供双路实录。此环境没有相应的实时快照。</p>');
  }

  async load(f){
    this.pause();
    this.paths=null;
    $("#grReview").hidden=true;
    $(".grGuide").hidden=true;
    $$(".grActor").forEach(el=>el.hidden=true);
    const token=++this.epoch;
    const r=this.row;
    this.tracks=this.labels.map(x=>lookup(r,x));
    this.ends=this.tracks.map(k=>r.paths[k].steps);
    this.max=Math.max(...this.ends);
    this.master=this.ends.indexOf(this.max);
    $("#studyTime").max=this.max;
    $("#studyRun").disabled=$("#studyDownload").disabled=true;
    $$("[data-a]",$("#studyPresets")).forEach(el=>el.classList.toggle("active",el.dataset.a===this.labels[0]&&el.dataset.b===this.labels[1]));
    this.videos.forEach((v,i)=>{
      const path=this.tracks[i],pane=this.panes[i],label=this.labels[i];
      const vote=r.selections[label]||{};
      $(".clipResult",pane).innerHTML=result(r.paths[path]);
      $(".clipMeta",pane).innerHTML='<b>'+branches[path]+'</b><span>'+(this.delayed&&label==="consensus"?(vote.fallback?"分歧 · 保留 C":"一致决定"):vote.guarded?"保护 · 改为交还":vote.choice?"模型选 "+tools[vote.choice]:"物理分支")+'</span>';
      $(".clipStats",pane).textContent="读取实录…";
      $(".vidErr",pane).hidden=true;
      v.onerror=()=>{
        if(token!==this.epoch||!this.alive)return;
        this.pause();
        $(".vidErr",pane).hidden=false;
        $(".vidErr",pane).innerHTML='<a href="/studydata/'+r.key+'/'+path+'.mp4" download>下载 MP4</a>';
      };
      v.src="/studydata/"+r.key+"/"+path+".mp4";
      v.load();v.playbackRate=this.speed;
    });
    this.explain();
    try{
      const data=await Promise.all(this.tracks.map(k=>pull(r.key+"/"+k+".json",this.abort.signal)));
      if(token!==this.epoch||!this.alive)return;
      this.paths=data.map(d=>d.rows);
      this.roles=studyRoles(this);
      $(".grGuide").hidden=false;
      $("#studyRun").disabled=$("#studyDownload").disabled=false;
      this.seek(f);
    }catch(e){if(token===this.epoch&&this.alive)toast(e.message)}
  }
  at(n){return (n+.18)/FPS}
  render(f){
    if(!this.paths)return;
    this.f=f=cap(f,0,this.max);
    $("#studyStep").textContent=f;
    $("#studyTime").value=f;
    $("#studyTime").style.setProperty("--val",100*f/this.max+"%");
    $("#studyClock").textContent=ftime(f/FPS)+" / "+ftime(this.max/FPS);
    this.roles(f);
    this.panes.forEach((pane,i)=>{
      const state=this.paths[i][Math.min(this.ends[i],f)];
      const where=tools[state.stage]||state.stage;
      $(".clipStats",pane).innerHTML='<b>'+safe(where)+'</b><span>爪宽 '+state.gap.toFixed(1)+' mm　高度 '+Math.round(state.xyz_mm[2])+' mm</span>';
    });
  }
  address(){
    if(!this.alive||!this.paths)return;
    const q=new URLSearchParams({case:this.row.key,a:this.labels[0],b:this.labels[1],frame:this.f});
    history.replaceState(null,"","#/study?"+q);
  }
  seek(f){
    if(!this.paths)return;
    this.pause();
    this.render(f);
    this.videos.forEach((v,i)=>{v.currentTime=this.at(Math.min(this.ends[i],this.f))});
    this.address();
  }
  paint(){
    const b=$("#studyRun");
    if(!b)return;
    const label=this.playing?"暂停":this.f===this.max?"重播":"播放";
    b.innerHTML=ico(this.playing?"pause":"play",15)+label;
    b.title=label;b.setAttribute("aria-label",label);
  }
  pause(){
    this.playing=false;
    cancelAnimationFrame(this.raf);
    this.videos.forEach(v=>v.pause());
    if(this.alive){this.paint();this.address()}
  }
  toggle(){
    if(!this.paths)return;
    if(this.playing){this.pause();return}
    if(this.f>=this.max)this.seek(0);
    this.playing=true;
    this.paint();
    const token=this.epoch;
    this.videos.forEach((v,i)=>{
      if(this.f>=this.ends[i])return;
      v.playbackRate=this.speed;
      v.play().catch(e=>{
        if(this.alive&&this.playing&&this.epoch===token&&e.name!=="AbortError"){
          this.pause();toast("当前浏览器无法播放，请检查 H.264 支持。");
        }
      });
    });
    const tick=()=>{
      if(!this.playing||!this.alive||this.epoch!==token)return;
      const driver=this.videos[this.master],s=driver.currentTime;
      this.render(Math.floor(s*FPS+.001));
      if(driver.ended||this.f>=this.max){this.seek(this.max);return}
      const side=1-this.master,viewer=this.videos[side];
      if(this.f>=this.ends[side]){
        if(!viewer.paused)viewer.pause();
        if(Math.abs(viewer.currentTime-this.at(this.ends[side]))>.018)viewer.currentTime=this.at(this.ends[side]);
      }else if(!viewer.seeking&&Math.abs(viewer.currentTime-s)>.08)viewer.currentTime=s;
      this.raf=requestAnimationFrame(tick);
    };
    this.raf=requestAnimationFrame(tick);
  }
  key(e,on){
    if(!on||!this.paths)return false;
    const k=e.key.toLowerCase();
    if(k===" "&&!e.repeat)this.toggle();
    else if(k==="."||k==="arrowright")this.seek(this.f+1);
    else if(k==="arrowleft")this.seek(this.f-1);
    else if(k==="r")this.seek(0);
    else return false;
    return true;
  }
  dispose(){
    this.alive=false;this.abort.abort();
    this.pause();
    for(const v of this.videos){v.onerror=null;v.removeAttribute("src");v.load()}
  }
}

export function show(conf){return new Study(conf)}
