import {$,$$,app,button,iconBtn,ico,toast,network,options,grabFile,safe,modal} from "./ui.js";
import {roleLive,liveRole} from "./graspRoles.js";

const moves={a:"左移",w:"向前",d:"右移",q:"向上",s:"向后",e:"向下",z:"左旋",x:"右旋"};
const names={direct:"立即交还",hold:"闭爪后交还",long:"再闭爪 5 步",retry:"松爪上撤后重抓"};
const studyTracks={redraw:"晚重采样",inspect:"微抬 25 mm",back:"上撤 65 mm",C:"继续未提交的候选",H:"仅重新采样",B:"首个技能后交还",D_retry:"立即退抓",hold:"闭爪 5 步后交还",P_retry:"闭爪后退开重抓",P_more:"闭爪后再保持 5 步"};
const anchorLabels={late:"晚复查",first:"选择前",second:"交还前",probe:"试探后"};
const choices=(tapes,f)=>Object.fromEntries(Object.entries(names).filter(([k])=>k in tapes&&(f===80||k!=="direct")));
const messages={busy:"显存余量不足或模型正在使用，仍可手控或执行原动作。",failed:"这次加载或推理失败，当前物理状态已保留。",idle:"等待已超过 25 秒，模型已释放。",timeout:"这次推理超时，模型已释放。",unavailable:"本机的在线模型未启用。",stopped:"已停止重规划并释放模型。可撤销或继续手动操作。",done:"已到终点，可重置快照后再试。"};
function template(seed,frame,online,study){
  const replan=online?'<section class="panel modelDock"><div><h3>π₀.₅-JEPA <span class="ver">闭环</span></h3><p class="mini" id="vlaNote" aria-live="polite">每 5 步重读两路画面。按需使用本机 GPU，初次约 20–40 秒。</p></div><div class="modelActions">'+button("closeFive","先闭爪 5 步","step","sm")+button("replan","现场重规划","lens","soft")+'</div></section>':"";
  const back=study?"#/study?case="+study:"#/fork?seed="+seed;
  return '<div class="taskHead"><div class="taskStart"><a href="'+back+'" class="icon square" aria-label="返回三路回放">'+ico("back")+'</a><div><div class="titleRow"><h1>抓取接管</h1><span class="ver">V0.6</span><i class="divider"></i><span class="robot">LIBERO · Panda</span></div><p>在第 220 步之前，把黑碗放到盘子上。按住键位移动，松开后仿真停在当前步。</p></div></div>'+
   '<a href="'+back+'" class="nextScene"><b>'+(study?"开发回合":"三路对照")+'</b>'+ico("arrow",15)+'</a></div>'+
   '<div class="workspace branchLab"><div class="leftStack"><section class="panel viewport">'+
   '<div id="handScreen"><img id="pair" alt="机械臂前方与腕部的实时相机" hidden><div class="handTags" hidden><span>前视</span><span>腕部</span></div>'+
   '<div id="gripCover" class="centerMessage"><i class="spinner"></i><b id="prepareMsg">正在启动 LIBERO</b><p>第一次创建物理环境约需 8 秒</p></div></div>'+
   '<div class="handLine"><span class="stateChip" id="handChip"><i></i>正在恢复</span><b id="handText">校验第 '+frame+' 步的物理状态</b><span class="push"></span><span id="handStep" class="mono">— / 220 步</span></div>'+
   '<div class="handRuler"><i></i></div><div class="handLine" id="handMenu">'+button("backOne","撤销一步","rewind","sm")+button("again","重置快照","repeat","sm")+button("tick","原地一步","step","sm")+
   '<span class="push"></span>'+iconBtn("saveBranch","导出本次动作与状态签名","export")+'</div>'+roleLive()+'</section>'+replan+'<section class="panel stats" id="handStats"></section>'+
   '<section class="panel helpBranch"><div class="panelHead"><h3>接管后试试</h3><button id="explainHand" class="linkBtn">'+ico("info",14)+'运行方式</button></div>'+
   '<p>先用“运行原动作”走几步，再按空格暂停。按住 Q 提起夹爪或按 G 松开，看腕部图像里的碗是否还在。点“撤销一步”可逐步撤销最近 30 步。</p>'+
   '<p>这里每步推进 50 ms 的物理时间。相机由服务器 CPU 渲染，播放速度会随负载变化。切回三路对照可按原速看实录。</p></section></div>'+
   '<aside class="rightStack"><section class="panel"><div class="panelHead"><h3>分叉起点</h3><span class="mini">初态 '+seed+'</span></div>'+
   '<div class="segment handOrigins"><button data-origin="80">80 · 交还前</button><button data-origin="85">85 · 闭爪后</button></div>'+
   '<p id="handProof" class="mini">读取末端与求解器状态</p></section>'+
   '<section class="panel"><div class="panelHead"><h3>手动控制</h3><select id="stride" aria-label="移动幅度">'+options({"1":"精细","2":"标准","3":"快速"},"2")+'</select></div>'+
   '<div id="dirPad">'+Object.entries(moves).map(([k,name])=>'<button data-motion="'+k+'"><kbd>'+k.toUpperCase()+'</kbd>'+name+'</button>').join("")+
   '<button id="steady"><kbd>.</kbd>保持</button></div>'+button("toggleGrip","开合夹爪 · G","hand","tinted")+
   '<div class="fingerRead"><span>夹爪开度</span><i><i id="gapRead"></i></i><b id="aperture">—</b></div></section>'+
   '<section class="panel"><div class="panelHead"><h3>原模型的动作带</h3><span class="mini">开环</span></div>'+
   '<select id="track" aria-label="原始动作带"><option>载入中</option></select>'+button("playTrack","运行原动作","play","green")+
   '<p class="mini" id="sourceNote">将同一初态的历史控制量逐步输入当前物理环境。接管后继续播放，模型不会根据新画面重新规划。</p></section></aside></div>';
}

class Hand {
  constructor(conf){
    this.conf=conf;
    const args=new URLSearchParams(location.hash.split("?")[1]||"");
    const seed=Number(args.get("seed"));
    this.seed=Number.isInteger(seed)&&seed>=0&&seed<50&&args.has("seed")?seed:37;
    this.study=conf.development&&/^[dl](0[1-9]|[1-6][0-9]|7[0-2])$/.test(args.get("study"))?args.get("study"):null;
    this.preferred=args.get("track");
    this.anchor=this.study?Number(args.get("frame")):(Number(args.get('frame'))===80?80:85);
    this.keys=new Set();
    this.pointers=new Map();
    this.alive=true;
    this.pending=false;
    this.grip=1;
    this.frames=[];
    document.title="抓取接管 · EasyEmbodied Lab";
    app.innerHTML=template(this.seed,this.anchor,conf.live_vla,this.study);
    this.online=false;this.releasing=false;
    if(this.study){
      $(".handOrigins").innerHTML="";
      $(".taskStart p").textContent="从开发回合恢复。选择一条同起点的动作带，或直接接管。";
    }
    this.bind();this.open();
  }
  bind(){
    $$("[data-origin]").forEach(b=>b.onclick=()=>this.reset(Number(b.dataset.origin)));
    $("#again").onclick=()=>this.reset(this.anchor);
    $("#tick").onclick=()=>this.single();
    $("#steady").onclick=()=>this.single();
    $("#backOne").onclick=()=>this.undo();
    $("#toggleGrip").onclick=()=>this.toggleGrip();
    $("#playTrack").onclick=()=>this.toggle();
    if($("#replan")){
      $("#replan").onclick=()=>this.replan();
      $("#closeFive").onclick=()=>this.probe();
    }
    for(const id of ["stride","track"])$("#"+id).onchange=e=>{this.pause();e.target.blur();this.paint()};
    $("#explainHand").onclick=()=>{
      this.pause();
      modal("抓取接管如何运行",'<h3>相同的物理起点</h3><p>使用原来的 LIBERO、MuJoCo 3.2.3 与末端位姿控制器。按保存的动作重建到选中的决策点，逐一核对积分状态的 SHA-256 签名。相机和分叉实录均使用 256 像素，重建时保留传感器采样时钟。页面另行检查图像、状态与动作的联合签名。</p><h3>接管与原动作</h3><p>手动平移、绕竖轴旋转或切换夹爪。移动幅度是控制器的目标增量，实际位移受惯性和接触影响。手动输入会暂停原动作。按空格可从当前步接着发送记录下来的控制量，输入已经改变时可能失败。</p><h3>复现实录举例 · 历史三路</h3><p>重置到第 85 步，初态 37 选择“再闭爪 5 步”，直接运行到结束。第 85 步起点只显示经过同一闭爪试探的动作带。“先闭爪 5 步”只执行原闭爪段，在第 85 或 90 步自动暂停。</p><h3>现场重规划</h3><p>如果服务器启用了推理，可手动调整后点击“现场重规划”。π₀.₅-JEPA 用最新前视图、腕部图和八维机器人状态预测 10 步，执行前 5 步后重新观察。启动后按空格或手动操作会停止推理并丢弃未执行动作。关闭页面也会释放模型。当前不加载视觉教师和 Fast-RUA。</p>');
    };
    $("#saveBranch").onclick=()=>grabFile({schema:"libero-hand/1",seed:this.seed,study:this.study,checkpoint:this.anchor,dt:.05,states:this.frames},"libero-hand-"+this.seed+"-"+this.anchor+".json");
    $$("[data-motion]").forEach(b=>{
      b.onpointerdown=e=>{
        if(e.button!==0||!this.ready)return;
        e.preventDefault();b.setPointerCapture(e.pointerId);
        this.pointers.set(e.pointerId,b.dataset.motion);
        this.press(b.dataset.motion,true);
      };
      b.onlostpointercapture=e=>{
        const key=this.pointers.get(e.pointerId);
        this.pointers.delete(e.pointerId);
        if(key&&![...this.pointers.values()].includes(key))this.press(key,false);
      };
      b.oncontextmenu=e=>e.preventDefault();
    });
  }

  block(on){
    this.ready=!on;
    $$(".branchLab button,.branchLab select").forEach(b=>b.disabled=on);
    $$("[data-origin]").forEach(b=>b.classList.toggle("active",Number(b.dataset.origin)===this.anchor));
  }
  async open(){
    this.block(true);
    if(!this.conf.handroom){this.error("本机没有安装 LIBERO 实时环境，三路实录仍可使用。");return}
    try{
      const data=await (await fetch(this.study?(this.study.startsWith("l")?"/studydata/late.json":"/studydata/index.json"):"/forkdata/index.json")).json();
      if(!this.alive)return;
      if(this.study){
        const rec=data.cases.find(r=>r.key===this.study);
        if(!rec?.anchors.length){this.error("该回合没有可恢复的抓取起点。");return}
        this.seed=rec.seed;
        if(!rec.anchors.some(r=>r.frame===this.anchor))this.anchor=rec.anchors.at(-1).frame;
        $(".handOrigins").innerHTML=rec.anchors.map(r=>'<button data-origin="'+r.frame+'">'+r.frame+' · '+anchorLabels[r.kind]+'</button>').join("");
        $$("[data-origin]").forEach(b=>{b.disabled=true;b.onclick=()=>this.reset(Number(b.dataset.origin))});
        $(".branchLab aside .mini").textContent=rec.key.toUpperCase()+" · 初态 "+this.seed;
        $(".taskStart p").textContent="把"+({3:"饼干盒上",5:"小烤盅上",8:"盘子旁"}[rec.task])+"的黑碗放在盘子上。"+(rec.duration?"第 "+rec.onset+" 至 "+(rec.onset+rec.duration-1)+" 步强制开爪，此后恢复正常。":"这一局无外加干扰。");
        $(".helpBranch p").textContent="原动作的下拉框只显示与当前起点共享物理前缀的分支。滑脱期间即使请求闭爪，执行器仍被强制打开。用撤销回到上一步。";
        $("#handText").textContent="校验第 "+this.anchor+" 步的物理状态";
      }else if(!data.some(r=>r.seed===this.seed)){this.error("没有这个初态，请从三路对照中选择。");return}
    }catch{if(this.alive)this.error("找不到实录索引");return}
    let t=0;
    this.timer=setInterval(()=>{
      const el=$("#prepareMsg");t++;
      if(el)el.textContent=(t<4?"正在启动 LIBERO":"重建动作历史并校验物理状态")+" · "+t+" 秒";
    },1000);
    const ws=this.ws=new WebSocket((location.protocol==="https:"?"wss://":"ws://")+location.host+"/libero");
    ws.onopen=()=>ws.send(JSON.stringify({seed:this.seed,frame:this.anchor,study:this.study}));
    ws.onmessage=e=>{
      if(!this.alive)return;
      const s=JSON.parse(e.data);
      if(s.type==="vla_state"){this.modelStatus(s);return}
      this.pending=false;
      if(s.vla){
        const v=s.vla;
        this.freshSample=true;
        this.endTimer();
        if(s.done)this.online=false;
        const msg="第 "+v.sampled+" 步观测 · 已规划 "+v.calls+" 次 · "+Math.round(v.infer_ms)+" ms";
        this.note(msg+(s.done?" · 已释放":" · GPU "+v.gpu));
      }
      this.state=s;
      if(s.type==="restored"){
        if(this.ready)this.note("手控后可把最新观测交给模型。初次加载约 20–40 秒。");
        clearInterval(this.timer);
        this.pendingControl=null;
        this.grip=s.grip;
        this.anchor=s.record;
        this.tapes=s.tapes;
        this.frames=[];
        const menu=this.study?Object.fromEntries(Object.keys(this.tapes).map(k=>[k,studyTracks[k]])):choices(this.tapes,this.anchor);
        const path=this.study?(Object.hasOwn(menu,this.preferred)?this.preferred:Object.keys(menu)[0]):this.anchor===80?"direct":"long";
        history.replaceState(null,"","#/hand?seed="+this.seed+"&frame="+this.anchor+(this.study?"&study="+this.study+"&track="+path:""));
        $("#track").innerHTML=options(menu,path);
        $("#gripCover").hidden=true;
        $("#pair").hidden=$(".handTags").hidden=false;
        $("#handProof").textContent=(s.visual_matches?.length?"物理和图像均已校验":"物理状态已校验")+" · "+s.anchor.slice(0,10);
        $("#handProof").title="物理状态 "+s.anchor+(s.signature?"\n图像与状态 "+s.signature:"");
        this.block(false);network(true);
      }else if(s.type==="undo")this.frames.pop();
      if(!this.burst)this.grip=s.grip;
      if(s.type==="frame"||s.type==="restored"){
        const {rgb,...small}=s;
        this.frames.push(small);
      }
      $("#pair").src="data:image/jpeg;base64,"+s.rgb;
      if(s.done||s.type==="unchanged"||(this.playing&&this.tapes[$("#track").value]<=s.f))this.stop();
      if(this.stopAt&&s.f>=this.stopAt){
        this.stop();
        this.note("已停在第 "+s.f+" 步。可重规划或手动接管。");
      }
      this.paint();
      this.pump();
    };
    ws.onclose=e=>{
      if(this.alive)this.error(e.code===1008?"当前模拟席位已满或已超时，请稍后重连。":"实时接管会话已断开。");
    };
  }
  error(label){
    this.endTimer();
    this.stop();clearInterval(this.timer);
    this.block(true);network(false,"接管离线");
    $("#grLive").hidden=true;
    const box=$("#gripCover");box.hidden=false;
    box.innerHTML='<p>'+safe(label)+'</p><div>'+button("retryHand","重连","repeat","sm")+' <a class="btn sm" href="#/fork">返回实录</a></div>';
    $("#retryHand").onclick=()=>location.reload();
  }
  note(message){
    const label=$("#vlaNote");
    if(label)label.textContent=message;
  }
  endTimer(){clearInterval(this.modelTimer)}
  modelStatus(s){
    if(s.status==="loading"){
      this.endTimer();
      let seconds=0;
      const show=()=>this.note("正在载入并计算首个动作 · "+seconds+++" 秒。仿真已暂停，可随时停止。");
      show();
      this.modelTimer=setInterval(show,1000);
      return;
    }
    this.endTimer();
    if(s.status==="stopped")this.releasing=false;
    this.online=false;
    this.pending=false;
    this.note(messages[s.status]||"已结束本次重规划。");
    this.paint();this.pump();
  }
  probe(){
    if(!this.ready||this.pending||this.playing||this.online||this.releasing||this.state.done)return;
    if(![80,85].includes(this.state.f)||!this.state.matches.includes("long"))return;
    this.stop();
    $("#track").value="long";
    this.stopAt=this.state.f+5;
    this.playing=true;
    this.paint();this.pump();
  }
  replan(){
    if(!this.ready||this.releasing||this.state.done)return;
    if(this.online){this.pause();return}
    this.stop();
    this.online=true;
    this.freshSample=false;
    this.note("等待当前动作完成，准备观测。");
    this.paint();this.pump();
  }
  stopPolicy(){
    if(!this.online)return;
    this.online=false;this.endTimer();
    if(this.alive&&this.ws?.readyState===1){
      this.releasing=true;
      this.note("正在停止并释放模型…");
      this.ws.send(JSON.stringify({op:"release"}));
    }
  }
  stop(){
    this.stopPolicy();
    this.keys.clear();this.pointers.clear();
    this.burst=0;this.playing=false;this.stopAt=null;
    $$("[data-motion]").forEach(x=>x.classList.remove("active"));
  }
  pause(){this.stop();if(this.ready)this.paint()}
  clearKeys(){this.pause()}
  pump(){
    if(!this.alive||this.pending||this.releasing||!this.ready||this.ws?.readyState!==1)return;
    let request=this.pendingControl;
    this.pendingControl=null;
    if(!request){
      if(this.state.done)return;
      if(this.keys.size||this.burst>0){
        const keys=[...this.keys];
        if(this.burst>0)this.burst--;
        request={op:"move",keys,grip:this.grip,speed:Number($("#stride").value)};
      }else if(this.online){
        request={op:"vla"};
      }else if(this.playing){
        const track=$("#track").value;
        if(this.state.f>=this.tapes[track]){this.pause();return}
        request={op:"tape",track};
      }
    }
    if(!request)return;
    this.pending=true;
    this.ws.send(JSON.stringify(request));
  }
  press(key,on){
    if(!this.ready||this.state.done)return;
    if(on){
      if(this.keys.has(key))return;
      this.stopPolicy();
      this.stopAt=null;
      this.keys.add(key);
      this.burst=0;this.playing=false;this.stopAt=null;
    }else this.keys.delete(key);
    $('[data-motion="'+key+'"]').classList.toggle("active",on);
    this.paint();this.pump();
  }
  single(){
    if(!this.ready||this.state.done)return;
    this.stop();this.burst=1;
    this.paint();this.pump();
  }
  toggleGrip(){
    if(!this.ready||this.state.done)return;
    this.stop();this.burst=5;this.grip*=-1;
    this.paint();this.pump();
  }
  reset(frame){
    if(!this.ready)return;
    this.stop();
    this.pendingControl={op:"reset",frame};this.pump();
  }
  undo(){
    if(!this.ready||this.state.undone<1)return;
    this.stop();this.pendingControl={op:"undo"};this.pump();
  }
  toggle(){
    if(!this.ready||this.state.done)return;
    if(this.playing||this.online){this.pause();return}
    this.stop();this.playing=true;
    this.paint();this.pump();
  }

  paint(){
    const s=this.state;
    if(!s||!this.ready)return;
    liveRole(this);
    const chip=$("#handChip");
    chip.className="stateChip "+(s.done?(s.success?"success":"miss"):(this.online||this.playing||this.keys.size||this.burst)?"live":"");
    chip.innerHTML="<i></i>"+(s.done?s.success?"任务成功":"回合结束":this.online?"模型接管":this.playing?"执行动作带":this.keys.size||this.burst?"手动接管":"等待输入");
    $("#handStep").textContent=s.f+" / "+s.horizon+" 步";
    $("#handText").textContent=s.done?(s.success?"黑碗已放上盘子":"未能在时限内完成"):s.type==="restored"?"物理快照已恢复":s.stage;
    $(".handRuler i").style.width=100*s.f/s.horizon+"%";
    $("#playTrack").innerHTML=ico(this.playing?"pause":"play",16)+(this.playing?"暂停动作":"运行原动作");
    $("#playTrack").disabled=s.done||this.tapes[$("#track").value]<=s.f;
    if($("#replan")){
      $("#replan").innerHTML=ico(this.online?"pause":"lens",16)+(this.online?"停止并释放":"现场重规划");
      $("#replan").disabled=!!s.done||this.releasing;
      $("#closeFive").hidden=s.f>85||!s.matches.includes("long");
      $("#closeFive").disabled=!([80,85].includes(s.f))||this.online||this.playing||this.releasing;
      $(".modelDock").classList.toggle("active",this.online);
    }
    $("#backOne").disabled=!s.undone;
    $("#gapRead").style.width=Math.min(100,s.gap/.8)+"%";
    $("#aperture").textContent=s.gap.toFixed(1)+" mm";
    $("#toggleGrip").innerHTML=ico("hand",15)+(this.grip>0?"打开夹爪":"闭合夹爪")+" · G";
    $("#sourceNote").textContent=this.online?"模型正在依据当前画面规划。先停止推理，再运行历史动作带。":s.manual?"已手动改动。继续运行会把原动作带的剩余控制量发给当前环境，不会重新规划。":s.matches.includes($("#track").value)?"当前动作与所选实录前缀一致。按空格开始或暂停，可随时手动接管。":"已切换动作带，后续动作将从当前物理状态执行。";
    $$("#dirPad button,#tick,#toggleGrip").forEach(b=>b.disabled=s.done);
    $("#handStats").innerHTML=[...s.xyz_mm,(s.f*.05).toFixed(2)].map((v,i)=>'<div><span>'+["末端 X","末端 Y","末端高度","仿真时间"][i]+'</span><b>'+v+'<small> '+(i===3?"s":"mm")+'</small></b></div>').join("");
  }
  key(e,on){
    const k=e.key.toLowerCase();
    if(!this.ready)return false;
    if(Object.hasOwn(moves,k)){this.press(k,on);return true}
    if(!on||e.repeat)return false;
    if(k===" "){this.toggle();return true}
    if(k==="g"){this.toggleGrip();return true}
    if(k==="r"){this.reset(this.anchor);return true}
    if(k==="arrowleft"){this.undo();return true}
    if(k==="."){this.single();return true}
    return false;
  }
  dispose(){this.alive=false;this.endTimer();this.stop();clearInterval(this.timer);this.ws?.close()}
}
export function show(conf){return new Hand(conf)}
