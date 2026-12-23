import {$,$$,app,title,ico,button,iconBtn,ftime,options,cap,safe,toast,modal,narrative,grabFile} from "./ui.js";
import {roleGuide,roleActor,roleReview,forkRoles} from "./graspRoles.js";

const RATE=20;
const names={direct:"立即交还",hold:"闭爪 5 步后交还",long:"再闭爪 5 步",retry:"松爪上撤后重抓"};
const votes={direct:"立即交还",grip:"固定交还",feedback:"Fast-RUA · 动态菜单",
             D:"D · 当场选动作",P0:"P0 · 看试探前信息",P1:"P1 · 加夹爪反馈",
             P2:"P2 · 加新画面",P3:"P3 · 加预测偏差",swap:"错配预测偏差",reverse:"反序候选"};
const valuePath=(row,meta,key)=>{
  if(key==="direct")return "direct";
  if(key==="grip")return "hold";
  if(key==="feedback")return row.real_rua;
  return meta?.votes?.[key]?.path||key;
};
const link=(seed,kind)=>"/forkdata/"+seed+"/"+kind;
const pull=async (url)=>{
  const r=await fetch(url);
  if(!r.ok)throw new Error("无法读取分支文件");
  return await r.json();
};

function pane(i){
  const x=["立即交还","闭爪后预选","闭爪后看反馈"];
  return '<section class="forkPane panel"><div class="clipHead"><b><span>'+["A","B","C"][i]+'</span>'+x[i]+'</b><i class="clipResult"></i></div>'+
         '<div class="clip"><video preload="auto" playsinline muted disablepictureinpicture></video>'+roleActor()+'<span class="frontTag">前视</span><span class="wristTag">腕部</span><div class="vidErr" hidden></div></div>'+
         '<div class="clipText"><div class="clipMeta"></div><div class="clipStats"></div></div></section>';
}
function mark(v){return v.success?'<span class="succ">成功 · '+v.steps+' 步</span>':'<span class="fail">未完成 · '+v.steps+' 步</span>'}
function compare(runs){
  return runs.filter(Boolean).length+" / "+runs.length;
}

class Replay{
  constructor(conf){
    this.conf=conf;
    this.stale=false;
    this.cycle=0;
    this.speed=1;
    this.clock=80;
    this.playing=false;
    this.paired=false;
    this.revealed=true;
    this.safeTime=0;
    this.focused=false;
    app.innerHTML=title("fork")+
      '<section class="panel cases"><div class="seedPicker"><b>初态</b><div id="seeds"></div></div><div class="segment" id="viewMode"><button class="active" data-lens="both">双视角</button><button data-lens="front">前视</button><button data-lens="wrist">腕部</button></div></section>'+
      roleGuide()+
      '<div class="forkGrid both" id="grid">'+[0,1,2].map(pane).join("")+'</div>'+
      '<section class="panel replayBar"><div class="rangeRow"><span class="frameNo"><b id="frameNo">80</b> / <span id="total">220</span> 步</span><div class="filmRange"><div class="interval"></div><input id="filmTime" type="range" aria-label="视频步数" min="0" max="220" value="80"></div><span class="mono" id="filmClock">00:04.00</span></div>'+
      '<div class="barBottom">'+button("rollFilm","播放","play","green")+iconBtn("fromStart","从头看","repeat")+iconBtn("oneFrame","向前一步","step")+
      '<select aria-label="回放倍速" id="filmSpeed"><option value=".25">0.25×</option><option value=".5">0.5×</option><option value="1" selected>1×</option><option value="2">2×</option></select>'+
      '<i class="divider"></i>'+button("at80","80 · 首次分叉",null,"sm")+button("at85","85 · 读取反馈",null,"sm")+
      '<div class="push"></div><a id="enterHand" hidden class="btn tinted sm">'+ico("hand",15)+'我来接管</a><button class="linkBtn" id="outcomes">隐藏结局</button>'+iconBtn("download","保存逐帧记录","export")+'</div></section>'+
      roleReview()+
      '<div class="pairGrid"><section class="panel observation"><div class="panelHead"><h3>分叉对照</h3><button class="linkBtn" id="notes">'+ico("info",15)+'如何比较</button></div>'+
      '<div class="segment" id="compareMode" hidden><button id="asPlanned">原始演示</button><button id="matched">固定菜单 · P0 对 P3</button><button id="isolated">仅加 e5 · P2 对 P3</button></div><div id="caseText"></div><div class="forkOptions"><label>第二路<select id="choiceB" aria-label="第二路策略"></select></label><label>第三路<select id="choiceC" aria-label="反馈策略"></select></label></div>'+
      '<div class="gapBox" id="gapBox"></div><div class="mini" id="explain"></div></section>'+
      '<section class="panel observation"><div class="panelHead"><h3>试试另一种动作</h3><span class="mini">第 85 步 · 同一快照</span></div>'+
      '<p>替换第三路，其他两路保持不变。只能选择这次快照实际运行过的分支。</p><div id="choices"></div><div id="compareResult"></div></section></div>'+
      '<section class="panel summary" id="overview"></section>';
    this.videos=$$("#grid video");
    this.panes=$$(".forkPane");
    this.read().catch(e=>{if(!this.stale)toast(e.message)});
  }
  async read(){
    const [rows,extra]=await Promise.all([pull("/forkdata/index.json"),fetch("/forkdata/measures.json").then(r=>r.ok?r.json():{}).catch(()=>({}))]);
    if(this.stale)return;
    this.rows=rows;
    this.extra=extra;
    this.hasMatched=Object.keys(extra).length===rows.length;
    const q=new URLSearchParams(location.hash.split("?")[1]||"");
    const first=rows.find(r=>r.seed===Number(q.get("seed")))||rows[0];
    this.seeds=rows.map(r=>r.seed);
    $("#seeds").innerHTML=rows.map(r=>'<button data-seed="'+r.seed+'">'+r.seed+'</button>').join("");
    $$("#seeds button").forEach(b=>b.onclick=()=>this.choose(Number(b.dataset.seed)));
    const strict=this.hasMatched&&q.get("compare")==="matched";
    const isolated=this.hasMatched&&q.get("compare")==="signal";
    this.b=isolated?"P2":strict?"P0":"grip";
    this.c=(strict||isolated)?"P3":"feedback";
    $("#compareMode").hidden=!this.hasMatched;
    this.preset=(b,c,frame=80)=>{
      this.b=$("#choiceB").value=b;
      this.c=$("#choiceC").value=c;
      this.manualPick=null;
      this.load(frame);
    };
    $("#asPlanned").onclick=()=>this.preset("grip","feedback");
    $("#matched").onclick=()=>this.preset("P0","P3");
    $("#isolated").onclick=()=>this.preset("P2","P3",85);
    $("#choiceB").innerHTML=options(this.hasMatched?{P0:votes.P0,P2:votes.P2,grip:"固定交还"}:{grip:"固定交还"},this.b);
    $("#choiceC").innerHTML=options(this.hasMatched?{P3:votes.P3,P2:votes.P2,P1:votes.P1,swap:votes.swap,reverse:votes.reverse,feedback:votes.feedback}:{feedback:votes.feedback},this.c);
    $("#choiceB").onchange=e=>{this.b=e.target.value;e.target.blur();this.load(this.clock)};
    $("#choiceC").onchange=e=>{this.c=e.target.value;this.manualPick=null;e.target.blur();this.load(this.clock)};
    $("#rollFilm").onclick=()=>this.toggle();
    $("#fromStart").onclick=()=>{this.seek(0)};
    $("#oneFrame").onclick=()=>this.seek(this.clock+1);
    $("#at80").onclick=()=>this.seek(80);
    $("#at85").onclick=()=>this.seek(85);
    $("#filmTime").oninput=e=>this.seek(Number(e.target.value));
    $("#filmSpeed").onchange=e=>{
      this.pause();this.speed=Number(e.target.value);e.target.blur();
      this.videos.forEach(v=>v.playbackRate=this.speed);
    };
    $("#notes").onclick=()=>this.about();
    $("#outcomes").onclick=()=>{
      this.revealed=!this.revealed;
      $("#outcomes").textContent=this.revealed?"隐藏结局":"揭晓结局";
      this.summary();this.compare();
    };
    $("#download").onclick=()=>{
      if(this.paths)grabFile({rate:RATE,summary:this.row,choices:this.keys,matched:this.meta,trajectories:this.paths},"fork-"+this.row.seed+".json");
    };
    $$("#viewMode button").forEach(b=>b.onclick=()=>{
      $("#grid").className="forkGrid "+b.dataset.lens;
      $$("#viewMode button").forEach(el=>el.classList.toggle("active",el===b));
    });
    const frame=Number(q.get("frame"));
    this.choose(first.seed,q.has("frame")&&Number.isInteger(frame)?frame:isolated?85:80);
  }
  choose(s,frame=80){
    this.row=this.rows.find(r=>r.seed===s);
    this.meta=this.extra[s];
    $("#enterHand").hidden=!this.conf.handroom;
    $("#enterHand").href="#/hand?seed="+s+"&frame=85";
    this.manualPick=null;
    $$("#seeds button").forEach(b=>b.classList.toggle("active",Number(b.dataset.seed)===s));

    this.load(frame);
  }
  async load(t){
    this.pause();
    const counter=++this.cycle;
    const r=this.row;
    const strict=!this.manualPick&&this.b==="P0"&&this.c==="P3";
    const isolated=!this.manualPick&&this.b==="P2"&&this.c==="P3";
    $("#asPlanned").classList.toggle("active",!this.manualPick&&this.b==="grip"&&this.c==="feedback");
    $("#matched").classList.toggle("active",strict);
    $("#isolated").classList.toggle("active",isolated);
    this.route="#/fork?seed="+r.seed+(strict?"&compare=matched":isolated?"&compare=signal":"");
    history.replaceState(null,"",this.route);
    this.max=220;
    this.keys=["direct",valuePath(r,this.meta,this.b),this.manualPick||valuePath(r,this.meta,this.c)];
    this.max=Math.max(...this.keys.map(k=>r.variants[k].steps));
    $("#total").textContent=this.max;
    $("#filmTime").max=this.max;
    $(".filmRange").style.setProperty("--s",80/this.max*100+"%");
    $(".filmRange").style.setProperty("--w",5/this.max*100+"%");
    this.ready=false;
    $("#rollFilm").disabled=true;
    $("#filmTime").disabled=true;
    this.paths=null;
    $("#grReview").hidden=true;
    $(".grGuide").hidden=true;
    $$(".grActor").forEach(el=>el.hidden=true);
    this.compare();
    this.summary();
    const jobs=this.keys.map(async(k,i)=>{
      const v=this.videos[i];
      const source=link(r.seed,k)+".mp4";
      v.muted=true;
      v.playbackRate=this.speed;
      const err=$(".vidErr",this.panes[i]);
      err.hidden=true;
      if(v.getAttribute("src")!==source){
        v.src=source;
        v.load();
      }
      const loaded=v.readyState>=1?Promise.resolve():new Promise((resolve,reject)=>{
        const success=()=>{clean();resolve()};
        const fail=()=>{clean();reject(new Error("视频暂时无法解码"))};
        const clean=()=>{v.removeEventListener("loadedmetadata",success);v.removeEventListener("error",fail)};
        v.addEventListener("loadedmetadata",success);
        v.addEventListener("error",fail);
      });
      const data=pull(link(r.seed,k)+".json");
      try{await loaded}catch(e){
        if(counter===this.cycle){err.hidden=false;err.innerHTML='<a href="'+source+'" download>下载原始视频</a>'}
      }
      return await data;
    });
    try{
      const paths=await Promise.all(jobs);
      if(this.stale||this.cycle!==counter)return;
      this.paths=paths;
      this.roles=forkRoles(this);
      $(".grGuide").hidden=false;
      this.ready=true;
      $("#rollFilm").disabled=$("#filmTime").disabled=false;
      this.seek(t);
    }catch(e){if(!this.stale&&this.cycle===counter)toast("读取视频记录失败，请切换初态重试")}
  }
  compare(){
    const r=this.row,o=this.meta,visible=this.revealed;
    const opts=["direct",this.b,this.c];
    this.keys.forEach((k,i)=>{
      const pane=this.panes[i];
      const value=r.variants[k];
      const guard=i>0&&!(i===2&&this.manualPick)&&o?.votes?.[opts[i]]?.guarded;
      const caption=i===2&&this.manualPick?"手选实录":i===0?"不做试探":votes[opts[i]];
      $(".clipResult",pane).innerHTML=visible?mark(value):"已隐藏";
      $(".clipMeta",pane).innerHTML='<b>'+safe(names[k])+'</b><span>'+safe(caption)+(guard?"<span> · </span><span>守护回退</span>":"")+'</span>';
      if(i===1)$(".clipHead b",pane).innerHTML='<span>B</span>'+(this.b==="P2"?"更新双图和状态":this.b==="P0"?"试探前预选":"闭爪后固定交还");
      if(i===2)$(".clipHead b",pane).innerHTML='<span>C</span>'+(this.manualPick?"手选对照":"闭爪后看反馈");
    });
    const equal=this.keys[1]===this.keys[2];
    $("#caseText").innerHTML='<p>初态 <b>'+r.seed+'</b> 的三路共享前 80 步。第二、三路还共享一次 5 步的闭爪试探。'+
      (equal?'<strong>两路选择相同，复用同一段实录。</strong>':"从第 86 步开始，第二、三路的动作不同。")+'</p>';
    $("#gapBox").innerHTML='<div><span>80 步开度</span><b>'+r.gap80.toFixed(2)+' <small>mm</small></b></div>'+
      '<div><span>85 步开度</span><b>'+r.gap85.toFixed(2)+' <small>mm</small></b></div>'+
      '<div><span>'+(o?"五步潜变量误差":"Fast-RUA 耗时")+'</span><b>'+(o?o.e5.toFixed(3):(r.rua_ms/1000).toFixed(2)+' <small>s</small>')+'</b></div>';
    $("#explain").textContent=this.manualPick?"手选动作会替换第三路，点“恢复模型选择”还原。":this.c==="feedback"?"动态菜单会根据夹爪开度改变候选，不能据此判断 JEPA 的独立贡献。切到固定菜单，查看新增观测能否改变选择。":"P0 仅用试探前的信息。P3 还看新状态、新图和五步预测偏差。要单独看预测偏差，请对照 P2 和 P3。";
    const alts=["hold","long","retry"].filter(key=>r.variants[key]);
    $("#choices").innerHTML=alts.map(key=>'<button data-pick="'+key+'" class="'+(this.manualPick===key?"active":"")+'"><span>'+names[key]+'</span><b>'+(visible?mark(r.variants[key]):"查看")+'</b>'+ico("chevron",15)+'</button>').join("");
    $$("#choices button").forEach(b=>b.onclick=()=>{
      this.manualPick=b.dataset.pick;
      this.load(85);
    });
    $("#compareResult").innerHTML=this.manualPick?button("restorePick","恢复模型选择","rewind","sm"):
      '<p class="mini">'+(alts.length<3?"闭爪后开度未低于 2.5 mm，重抓被守护条件禁用。":"模拟时限为 220 步。提前结束的分支会停在最后一帧。")+'</p>';
    if(this.manualPick)$("#restorePick").onclick=()=>{this.manualPick=null;this.load(85)};
  }
  paint(step){
    if(!this.paths)return;
    this.clock=cap(Math.floor(step),0,this.max);
    $("#filmTime").value=this.clock;
    $("#frameNo").textContent=this.clock;
    $("#filmClock").textContent=ftime(this.clock/RATE);
    $("#filmTime").style.setProperty("--val",this.clock/this.max*100+"%");
    this.roles(this.clock);
    this.paths.forEach((p,i)=>{
      const frame=p.rows[Math.min(p.steps,this.clock)];
      $(".clipStats",this.panes[i]).innerHTML='<span>'+(this.clock>=p.steps?"结束 · "+p.steps+" 步":safe(frame.stage))+'</span><b>开度 '+frame.gap.toFixed(1)+' mm</b>';
    });
  }
  seek(f){
    if(!this.ready)return;
    this.pause();
    this.paint(f);
    if(this.route)history.replaceState(null,"",this.route+"&frame="+this.clock);
    this.videos.forEach((v,i)=>{
      if(v.readyState>0)v.currentTime=(Math.min(this.clock,this.paths[i].steps)+.14)/RATE;
    });
  }
  pause(){
    this.playing=false;
    cancelAnimationFrame(this.raf);
    this.videos?.forEach(v=>v.pause());
    if(!this.stale&&$("#rollFilm"))$("#rollFilm").innerHTML=ico("play",16)+"播放";
  }
  toggle(){
    if(this.playing){this.pause();return}
    if(!this.ready)return;
    if(this.clock>=this.max)this.seek(80);
    this.master=this.paths.findIndex(p=>p.steps===this.max);
    this.playing=true;
    this.videos.forEach((v,i)=>{
      if(v.error||this.paths[i].steps<=this.clock)return;
      v.playbackRate=this.speed;
      v.play().catch(()=>{});
    });
    $("#rollFilm").innerHTML=ico("pause",16)+"暂停";
    this.tick();
  }
  tick(){
    if(!this.playing||this.stale)return;
    const master=this.videos[this.master],position=master.currentTime;
    const step=Math.floor(position*RATE+.001);
    if(step!==this.clock)this.paint(step);
    this.videos.forEach((v,i)=>{
      if(i===this.master||v.error||this.paths[i].steps<=step)return;
      if(!v.seeking&&Math.abs(v.currentTime-position)>.076)v.currentTime=position;
    });
    if(master.ended||step>=this.max){this.seek(this.max);return}
    if(master.error){this.pause();toast("浏览器无法播放该视频，可下载实录查看");return}
    this.raf=requestAnimationFrame(()=>this.tick());
  }
  summary(){
    const cols=this.hasMatched?["direct","grip","feedback","D","P0","P1","P2","P3","swap","reverse"]:["direct","grip","feedback"];
    const all=this.rows;
    const win=(row,col)=>row.variants[valuePath(row,this.extra[row.seed],col)].success;
    const label=key=>({direct:"立即交还",grip:"固定交还",feedback:"动态反馈",swap:"错配",reverse:"反序"}[key]||key);
    $("#overview").innerHTML='<div class="panelHead"><h3>八个初态的完整回合</h3><span class="mini">LIBERO Spatial · 任务 5</span></div>'+
       '<p>选中行可切换实录。每一格按任务完成判定，样本来自已知回抓案例，不能外推到全部任务。</p>'+
       (this.revealed?'<div class="tableWrap"><table><thead><tr><th>初态</th>'+cols.map(k=>'<th title="'+safe(votes[k])+'">'+label(k)+'</th>').join("")+'<th>85 步开度</th></tr></thead><tbody>'+
       all.map(row=>'<tr data-case="'+row.seed+'" class="'+(row.seed===this.row.seed?"selected":"")+'"><td><button class="pickRow">'+row.seed+ico("chevron",12)+'</button></td>'+
        cols.map(key=>'<td>'+(win(row,key)?'<span class="succ">成功</span>':'<span class="muted">失败</span>')+'</td>').join("")+'<td>'+row.gap85.toFixed(3)+' mm</td></tr>').join("")+
       '<tr class="sum"><td>成功</td>'+cols.map(col=>'<td>'+compare(all.map(r=>win(r,col)))+'</td>').join("")+'<td></td></tr></tbody></table></div>':'<p>已隐藏统计，点击“揭晓结局”恢复。</p>')+
       '<p class="mini">'+(this.hasMatched?"D 当场选，P0 试探前预选，P1 读新状态，P2 再加新画面，P3 再加五步预测误差。反序只改变 P3 候选顺序。在这 8 例中，P0 至 P3 原始选择均为重抓，其中两次因开度过大改成交还。未使用分支结局选动作。":"固定交还不使用新增观测。动态反馈还会改变菜单可用项，不能归因于某一个信号。")+'</p>';
    $$("#overview [data-case]").forEach(tr=>tr.onclick=()=>{this.choose(Number(tr.dataset.case));window.scrollTo({top:0,behavior:"smooth"})});
  }
  about(){
    this.pause();
    modal("同一快照如何分叉",narrative(this.conf,"fork")+
      '<p>任务是将碗搬到盘子处。八个案例在第 80 步已完成第一次回抓。每个初态的立即交还路径都从相同快照重复运行，检查每步状态签名。闭爪试探后，用同一个第 85 步快照执行实际可用的后续动作。</p>'+
      '<h3>固定菜单对照</h3><p>预选只能看到试探前的状态和画面。固定菜单包含交还、继续闭爪和受限重抓。执行前开度未低于 2.5 mm 时，重抓回退为交还。P1 更新本体状态，P2 更新画面，P3 再附加冻结预测器的短时残差。错配和反序分别更换残差来源和候选排列。</p>'+
      '<h3>理解实录</h3><p>Fast-RUA 从菜单中选择，一次选择最多增加一个有界动作。其余时间由 π₀.₅-JEPA 继续执行。所有片段在 MuJoCo 中完整跑过，以 20 帧每秒编码。三路可以指向相同视频。回放可以随意换分支，但不会在服务器上重新训练或发起推理。</p>'+
      '<p>这批初态已知且样本很小。动作选择分数不能解释为最终成功概率。五步误差使用策略表征的冻结读出，不等同于长时视觉教师误差。</p>');
  }
  key(e,on){
    if(!on||!this.ready)return false;
    if(e.key===" "&&!e.repeat){this.toggle();return true}
    if(e.key==="ArrowLeft"||e.key==="ArrowRight"||e.key==="."){this.seek(this.clock+(e.key==="ArrowLeft"?-1:1));return true}
    if(e.key.toLowerCase()==="r"){this.seek(0);return true}
    return false;
  }
  dispose(){
    this.stale=true;
    this.pause();
    this.videos.forEach(v=>{v.removeAttribute("src");v.load()});
  }
}
export function show(conf){return new Replay(conf)}
