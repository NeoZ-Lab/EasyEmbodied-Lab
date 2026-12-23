import {$,$$,app,ico,toast,cap,ftime,safe,network,options,button,iconBtn,grabFile} from "./ui.js";
import {ModelRoles,roleStrip,metricLabel} from "./roles.js";
import * as counter from "./counter.js";
import {relay} from "./relay.js";
import {installReel,reelButton} from "./reel.js";
import {KeysAudio} from "./instrument.js";
import {Schematic} from "./schematic.js";

function page(conf,key,seed){
  const cases=conf.pair,set=cases[key];
  const menus=Object.fromEntries(Object.entries(cases).map(([k,x])=>[k,x.title]));
  const piano=set.scene==="piano",walk=["go2","g1"].includes(set.scene);
  const views=walk?{follow:"跟随",wide:"全景",top:"俯视"}:piano?{wide:"侧面",fullbody:"全身",top:"手部"}:{wide:"全景",close:"近景",top:"俯视"};
  if(counter.kitchen(set.challenge))views.close="手部";
  const panel=(j,label)=>'<section class="side panel" id="side'+j+'">'+
    '<header><b class="sideID">'+"AB"[j]+'</b><h2>'+safe(label)+'</h2><span class="pairFlag">准备中</span></header>'+roleStrip+
    '<div class="glass"><div class="surface"></div><div class="capPair"><span></span><time class="mono"></time></div></div>'+
    '<div class="pairData">'+Array.from({length:4},()=>'<div><span></span><b></b></div>').join("")+'</div>'+
    '<footer><span class="lastEvent"></span>'+button("join"+j,"从这里继续","fork","sm")+'</footer></section>';
  return '<div class="duelTop"><div><h1>双路对照</h1><p>同一初态，两套策略。暂停后可任选一边，接着操作。</p></div>'+
    '<div class="selectPair"><label>对照组<select id="pairSet">'+options(menus,key)+'</select></label>'+
    '<label>初态<input type="number" id="pairSeed" min="0" max="9999" step="1" value="'+seed+'"></label>'+iconBtn("pairRoll","下一初态","shuffle","square")+
    '</div></div><div class="duelNote"><p>'+ico("lens",16)+safe(set.prompt)+'</p><div id="pairViews" class="segment">'+Object.entries(views).map(([k,v])=>'<button data-v="'+k+'">'+v+'</button>').join("")+'</div></div>'+
    (counter.kitchen(set.challenge)?counter.jumpPanel.replace(" hidden",""):"")+'<div id="duelBoth">'+panel(0,set.labels[0])+panel(1,set.labels[1])+'</div>'+
    '<section id="joint" class="panel timebar"><div class="barTop"><span id="elapsed" class="mono">00:00.00</span><input type="range" id="seek" min="0" max="1" value="0" aria-label="两条轨迹的共同时间轴"><span id="endTime" class="mono">00:00.00</span></div>'+
    '<div class="barBottom">'+button("run","开始","play","green")+iconBtn("reset","重新开始 · R","repeat")+iconBtn("single","向前一步 · .","step")+
    '<select id="speed" aria-label="播放速度">'+[.25,.5,1,1.5,2].map(x=>'<option value="'+x+'"'+(x===1?" selected":"")+'>'+x+'×</option>').join("")+'</select>'+
    (piano?'<select id="listen" aria-label="听哪一侧"><option value="0">听 A</option><option value="1" selected>听 B</option><option value="-1">静音</option></select>':'')+
    '<span class="push"></span><div id="sharedEvent"><span>同时干预</span>'+Object.entries(set.controls).map(([id,label])=>'<button class="btn sm orange" data-ev="'+id+'">'+safe(label)+'</button>').join("")+'</div>'+
    button("branch","从此刻重试","fork","sm tinted")+button("return","回到当前",null,"sm")+
    '<button class="btn sm" id="lite">二维</button>'+iconBtn("save","保存两路轨迹","export")+'</div>'+
    '<div id="duelTrouble" hidden></div></section>'+
    '<div class="proofLine"><span id="proof"></span>'+reelButton(conf)+'<span>一边先结束时，画面停在该侧的最后一帧。每格 40 ms。</span></div>';
}

class Arena {
  constructor(conf){
    const q=new URLSearchParams(location.hash.split("?")[1]||"");
    this.conf=conf;
    this.keyName=Object.hasOwn(conf.pair,q.get("case"))?q.get("case"):"turn";
    const setup=this.setup=conf.pair[this.keyName];
    this.id=setup.scene;
    this.view=setup.challenge.startsWith("relay")?"wide":["go2","g1"].includes(this.id)?"follow":"wide";
    this.lite=q.get("view")==="lite";
    this.seed=cap(parseInt(q.get("seed"),10)>=0?parseInt(q.get("seed"),10):setup.seed,0,9999);
    this.views=[];
    this.generation=0;
    this.paused=true;
    this.speed=1;
    this.history=[];
    this.listen=1;
    app.className="frame duel";
    document.title=setup.title+" · 双路对照";
    app.innerHTML=page(conf,this.keyName,this.seed);
    this.sides=[0,1].map(i=>{
      const b=$("#side"+i);
      return {roles:new ModelRoles($(".roleStrip",b)),host:$(".surface",b),flag:$(".pairFlag",b),event:$(".lastEvent",b),
        line:$(".capPair span",b),time:$("time",b),join:$("#join"+i),cells:$$(".pairData div",b)};
    });
    if(this.id==="piano"){
      this.audio=new KeysAudio();
      if(!this.audio.enabled){this.listen=-1;$("#listen").value="-1"}
      $("#listen").onchange=e=>{
        this.listen=Number(e.target.value);
        this.audio.off();this.audio.set(this.listen>=0);
      };
    }
    this.bind();
    counter.install(this);
    this.connect(false);
    this.idle=setInterval(()=>this.send("ping"),60e3);
  }
  url(key=this.keyName,seed=this.seed){
    const q=new URLSearchParams({case:key,seed});
    if(this.lite)q.set("view","lite");
    return "#/pair?"+q.toString();
  }
  bind(){
    $("#pairSet").onchange=e=>{
      const key=e.target.value;
      location.hash=this.url(key,this.conf.pair[key].seed);
    };
    $("#pairSeed").onchange=e=>{this.seed=cap(Math.trunc(Number(e.target.value))||0,0,9999);this.connect(false)};
    $("#pairRoll").onclick=()=>{this.seed=(this.seed+1)%10000;this.connect(false)};
    $("#speed").onchange=e=>{this.speed=Number(e.target.value);this.send("speed",this.speed)};
    $("#seek").oninput=e=>this.review(Number(e.target.value));
    $("#seek").onchange=()=>$("#seek").blur();
    $("#reset").onclick=()=>this.connect(false);
    $("#run").onclick=()=>this.toggle();
    $("#return").onclick=()=>this.review(this.latest.f);
    $("#single").onclick=()=>this.step();
    $("#branch").onclick=()=>{if(this.reviewing)this.send("rewind",this.current.f)};
    $("#save").onclick=()=>this.save();
    installReel(this,true);
    $("#lite").onclick=async()=>{
      if(!this.ready||this.switching)return;
      this.pause();
      this.switching=true;
      $("#lite").disabled=true;
      try{await this.makeViews(!this.lite);if(!this.dead)this.present(this.current,true)}
      finally{this.switching=false;$("#lite").disabled=false}
    };
    for(const b of $$("[data-v]"))b.onclick=()=>this.setView(b.dataset.v);
    for(const b of $$("[data-ev]"))b.onclick=()=>this.send(b.dataset.ev);
    this.sides.forEach((s,j)=>s.join.onclick=()=>this.take(j));
  }
  setView(mode,animate=true){
    this.view=mode;
    for(const v of this.views)v.view(mode,animate);
    for(const b of $$("[data-v]"))b.classList.toggle("active",b.dataset.v===mode);
  }
  async makeViews(lite){
    const group=this.info.options;
    for(const v of this.views)v.dispose();
    this.views=[];
    if(!lite){
      try{
        const {Stage}=await import("./viewer.js");
        if(this.dead)return;
        for(const s of this.sides)this.views.push(new Stage(s.host,{view:this.view}));
        await Promise.all(this.views.map((v,j)=>v.open(group[j],(group[j].geometry==="relay"?this.conf.relay:group[j].geometry==="kitchen"?this.conf.kitchen:group[j].geometry==="cart"?this.conf.cart:this.conf.halls?.[group[j].geometry]||this.conf.packs[this.id]).sha)));
      }catch(e){
        if(this.dead)return;
        console.warn("无法初始化双画面",e.message);
        toast("三维窗口忙，已切换实时二维视图");
        return this.makeViews(true);
      }
    }else this.views=this.sides.map((s,i)=>new Schematic(s.host,group[i]));
    if(this.dead)return;
    this.lite=lite;
    $("#pairViews").hidden=lite;
    $("#lite").textContent=lite?"三维":"二维";
    history.replaceState(null,"",this.url());
    this.setView(this.view,false);
  }
  send(op,value,other={}){
    if(!this.moving&&this.socket?.readyState===WebSocket.OPEN)this.socket.send(JSON.stringify({op,value,...other}));
  }
  take(side){
    if(!this.ready||this.moving||!this.current)return;
    this.audio?.off();
    const s=this.current.sides[side];
    const frame=s.result?Math.max(this.oldest,s.f-25):s.f;
    this.send("select",null,{side,frame});
    this.moving={side,frame};
    this.enable(false);
  }
  release(packet){
    if(!this.moving||packet.frame!==this.moving.frame)return this.error("未能保留指定帧");
    const {side,frame}=this.moving;
    const frames=[];
    for(const s of this.history){
      const tick=s.sides[side];
      if(tick.f>=frame)break;
      frames.push(tick);
    }
    relay(this.socket,this.id,frames);
    this.socket=null;
    clearInterval(this.idle);
    const q=new URLSearchParams({mode:this.setup.modes[side],seed:this.seed,task:this.setup.challenge});
    if(this.lite)q.set("view","lite");
    location.hash="#/"+this.id+"?"+q.toString();
  }
  enable(on){
    this.ready=on;
    for(const el of $$("#joint button,#joint select,#seek,.side button,#pairViews button"))el.disabled=!on;
    $("#reset").disabled=!!this.moving;
  }
  error(message){
    if(this.dead)return;
    this.moving=null;
    this.enable(false);
    this.audio?.off();
    network(false);
    $("#duelTrouble").hidden=false;
    $("#duelTrouble").textContent=message+"。点重新开始，新建一组仿真。";
    for(const side of this.sides)side.flag.textContent="断开";
  }
  connect(autoplay){
    if(this.moving||this.dead)return;
    const epoch=++this.generation;
    const closed=()=>this.dead||epoch!==this.generation;
    this.socket?.close();
    this.audio?.off();
    this.paused=true;this.playing=false;
    this.skipping=false;
    this.latest=this.current=null;this.history=[];this.reviewing=false;
    this.log=[[],[]];
    for(const side of this.sides)side.roles.reset(this.id,this.setup.challenge,this.seed);
    this.enable(false);
    $("#duelTrouble").hidden=$("#return").hidden=$("#branch").hidden=true;
    $("#pairSeed").value=this.seed;
    $("#proof").textContent="校验两侧的物理初态…";
    history.replaceState(null,"",this.url());
    const ws=this.socket=new WebSocket((location.protocol==="https:"?"wss://":"ws://")+location.host+"/pair");
    ws.onopen=()=>ws.send(JSON.stringify({pair:this.keyName,seed:this.seed}));
    ws.onmessage=async e=>{
      if(closed())return;
      try{
        const msg=JSON.parse(e.data);
        if(msg.type==="pong")return;
        if(counter.burst(this,msg,true))return;
        if(msg.type==="selected"){this.release(msg);return}
        if(msg.type==="warning"){toast(msg.text);return}
        if(this.moving)return;
        if(msg.type==="ready"){
          this.info=msg.info;
          counter.bookmarks(this.info.options[1]);
          if(!this.views.length||this.rendering){
            if(!this.rendering)this.rendering=this.makeViews(this.lite);
            await this.rendering;
            if(closed())return;
            this.rendering=null;
          }
          this.setView(this.view,false);
          this.enable(true);
          network(true,"双路在线");
          this.receive(msg);
          if(this.speed!==1)this.send("speed",this.speed);
          if(autoplay)this.play();
        }else if(this.ready)this.receive(msg);
      }catch(e){console.error(e);this.error("对照初始化失败")}
    };
    ws.onclose=()=>{if(!closed())this.error("仿真连接断开")};
  }
  receive(msg){
    const s=msg.state,prev=this.latest;
    this.paused=msg.paused;
    this.playing=false;
    this.oldest=msg.oldest;
    if(msg.type==="branch"){
      this.history=this.history.filter(x=>x.f<s.f);
      this.log=[[],[]];
      this.reviewing=false;
      for(const v of this.views)v.trace=[];
      toast("两边都已返回 "+ftime(.04*s.f));
    }
    this.latest=s;
    if(this.history.at(-1)?.f===s.f)this.history[this.history.length-1]=s;
    else this.history.push(s);
    while(this.history[0].f<this.oldest)this.history.shift();
    for(let j=0;j<2;j++)this.log[j].push(...s.sides[j].log);
    if(!this.reviewing)this.present(s,msg.type==="branch"||!prev);
    else this.buttons();
    if(this.paused||this.reviewing)this.audio?.off();
    else if(this.audio&&this.listen>=0&&msg.type==="frame"){
      const a=s.sides[this.listen];
      if(!prev||a.f!==prev.sides[this.listen].f)for(const [k,on] of a.events)this.audio.hit(k,on);
    }
  }
  present(s,reset=false){
    this.current=s;
    this.sides.forEach((el,j)=>{
      const a=s.sides[j],v=this.views[j];
      el.roles.paint(this.info.options[j],a,this.log[j]);
      v?.draw(a,reset);
      if(reset)v?.view(this.view,false);
      const done=a.result;
      el.flag.textContent=done?done==="success"?"通过":"未完成":this.reviewing?"回看":this.paused?a.f?"已暂停":"已就绪":"运行中";
      el.flag.className="pairFlag "+(done||(!this.paused?"running":""));
      el.line.textContent=a.label;
      el.time.textContent=ftime(a.t);
      const last=this.log[j].findLast(r=>r[1]<=a.f);
      const desc=done?a.note:a.alert||last?.[2]||a.note;
      el.event.textContent=desc;
      el.event.title=done?a.note:last?.[3]||a.note;
      el.join.querySelector("span").textContent=done?"退回 1 秒继续":"从这里继续";
      el.join.title=done?"结束前一秒，带到单独的仿真窗口":"带入当前物理状态和控制历史，单独操作";
      el.join.setAttribute("aria-label","AB"[j]+" 侧"+el.join.querySelector("span").textContent);
      el.cells.forEach((item,i)=>{
        const [name,val,unit]=a.metrics[i];
        item.firstChild.textContent=metricLabel(name);
        item.lastChild.textContent=val+(unit&&val!=="—"?" "+unit:"");
      });
    });
    this.buttons();
  }
  buttons(){
    const s=this.current,e=this.latest,hide=this.reviewing,finish=e.result,seek=$("#seek");
    $("#elapsed").textContent=ftime(s.f*.04);
    $("#endTime").textContent=ftime(e.f*.04);
    seek.min=this.oldest;seek.max=Math.max(this.oldest+1,e.f);seek.value=s.f;seek.disabled=e.f<=this.oldest;
    seek.style.setProperty("--val",100*(s.f-this.oldest)/Math.max(1,e.f-this.oldest)+"%");
    $("#return").hidden=$("#branch").hidden=!hide;
    $("#branch").disabled=s.f>=e.f;
    $("#sharedEvent").hidden=hide;
    counter.updateSkipping(this);
    $("#single").disabled=finish&&!hide;
    for(const b of $$("[data-ev]")){
      const k=b.dataset.ev;
      b.disabled=e.sides.some(a=>!!a.result||(k==="disturb"&&a.kitchen&&!a.kitchen.can)||(k==="press"&&a.restore&&!a.restore.can_nudge)||(k==="reopen"&&a.kitchen&&a.kitchen.fraction<.27)||(k.startsWith("block")&&!a.canBlock)||(k==="release"&&(a.press||a.relay?.waiting>0))||(k==="delay"&&a.relay?.sent!=null)||(k==="lock"&&a.press));
    }
    const label=hide?"回到当前":finish?"再来一局":!this.paused?"暂停":e.f?"继续":"开始";
    const go=$("#run");
    if(go.dataset.label!==label){
      go.innerHTML=ico(!hide&&!this.paused?"pause":"play",16)+"<span>"+label+"</span>";
      go.title=label+" · 空格";go.setAttribute("aria-label",label);go.dataset.label=label;
    }
    const tag="初态一致  "+this.info.initial.slice(0,12)+"　·　干预 "+s.n+" 次";
    if($("#proof").textContent!==tag)$("#proof").textContent=tag;
  }
  play(){
    if(!this.ready||this.playing||this.latest?.result)return;
    this.playing=true;
    this.audio?.unlock();
    this.send("play");
  }
  pause(){
    this.audio?.off();
    if(this.ready&&(this.playing||!this.paused))this.send("pause");
    this.playing=false;
  }
  toggle(){
    if(!this.ready)return;
    if(this.reviewing){this.review(this.latest.f);return}
    if(this.latest.result){this.connect(true);return}
    if(this.paused)this.play();else this.pause();
  }
  step(){
    if(!this.ready)return;
    if(this.reviewing)this.review(this.current.f+1);
    else if(!this.latest.result)this.send("step");
  }
  review(f){
    if(!this.ready)return;
    if(!this.reviewing)this.pause();
    const s=this.history[cap(f-this.history[0].f,0,this.history.length-1)];
    this.reviewing=s!==this.latest;
    this.present(s,true);
  }
  key(e,down){
    if(!down||e.repeat||!this.ready)return false;
    switch(e.key.toLowerCase()){
      case " ":this.toggle();break;
      case ".":this.step();break;
      case "r":this.connect(false);break;
      case "u":$("#reel")?.click();break;
      case "arrowleft":this.review(this.current.f-1);break;
      case "arrowright":this.step();break;
      default:return false;
    }
    return true;
  }
  save(){
    if(!this.ready)return;
    grabFile({schema:"embodied-pair/1",setup:this.setup,seed:this.seed,hash:this.info.initial,dt:.04,
      pack:(this.info.options[0].geometry==="relay"?this.conf.relay:this.info.options[0].geometry==="kitchen"?this.conf.kitchen:this.info.options[0].geometry==="cart"?this.conf.cart:this.conf.halls?.[this.info.options[0].geometry]||this.conf.packs[this.id]).sha,case:this.keyName,events:this.log,frames:this.history},
      "compare-"+this.keyName+"-"+this.seed+".json");
  }
  dispose(){
    this.dead=true;
    clearInterval(this.idle);
    this.socket?.close();
    this.audio?.dispose();
    for(const v of this.views)v.dispose();
  }
}

export function show(conf){return new Arena(conf)}
