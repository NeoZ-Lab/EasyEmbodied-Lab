import { $, $$, ico, cap } from "./ui.js";
import {compose,downloadMidi} from "./music.js";
import {Registers,pitch} from "./registers.js";
import {askForMidi} from "./midi-reader.js";

export class KeysAudio{
  constructor(){
    this.voices=new Map();
    this.enabled=true;
    try{this.enabled=localStorage.getItem("embodied-muted")!=="1"}catch{}
  }
  unlock(){
    if(!this.enabled||!window.AudioContext)return;
    if(!this.ctx){
      const ctx=this.ctx=new AudioContext({latencyHint:"interactive"});
      this.out=ctx.createGain();
      this.out.gain.value=.68;
      const limit=ctx.createDynamicsCompressor();
      limit.threshold.value=-15;
      limit.ratio.value=3.4;
      limit.attack.value=.002;
      limit.release.value=.22;
      this.out.connect(limit);
      const delay=ctx.createDelay();
      delay.delayTime.value=.16;
      const damp=ctx.createGain();
      damp.gain.value=.104;
      this.out.connect(delay).connect(damp).connect(limit);
      limit.connect(ctx.destination);
    }
    if(this.ctx.state!=="running")this.ctx.resume().catch(()=>{});
  }
  set(on){
    this.enabled=on;
    try{localStorage.setItem("embodied-muted",on?"0":"1")}catch{}
    if(on)this.unlock();
    else this.off();
  }
  hit(midi,on){
    if(!this.enabled||!this.ctx)return;
    const ctx=this.ctx;
    const t=ctx.currentTime+.002;
    this.release(midi,t);
    if(!on)return;
    const amp=ctx.createGain();
    amp.gain.setValueAtTime(.0001,t);
    amp.gain.linearRampToValueAtTime(.24,t+.007);
    amp.gain.exponentialRampToValueAtTime(.112,t+.18);
    amp.gain.exponentialRampToValueAtTime(.001,t+3.1);
    amp.connect(this.out);
    const tones=[];
    const base=440*2**((midi-69)/12);
    for(const [multiple,gain,seconds] of [[1,1,3.7],[1.002,.29,2.2],[2.002,.42,1.2],[3.006,.17,.78],[4.012,.093,.50],[6.03,.048,.31],[8.052,.011,.10]]){
      const osc=ctx.createOscillator(),g=ctx.createGain();
      osc.frequency.setValueAtTime(base*multiple,t);
      g.gain.setValueAtTime(gain,t);
      g.gain.exponentialRampToValueAtTime(.0001,t+seconds);
      osc.connect(g).connect(amp);
      osc.start(t);osc.stop(t+seconds+.04);
      tones.push(osc);
    }
    this.voices.set(midi,amp);
  }
  release(midi,t=this.ctx?.currentTime){
    const tone=this.voices.get(midi);
    if(tone){
      tone.gain.cancelScheduledValues(t);
      tone.gain.setTargetAtTime(0,t,.07);
      this.voices.delete(midi);
    }
  }
  off(){for(const midi of this.voices.keys())this.release(midi)}
  dispose(){this.off();this.ctx?.close().catch(()=>{})}
}

export const keyPanel='<div class="recital" id="recital"><div class="pianoBar"><b id="scoreName">双手十指</b><span id="tempo"></span><div class="pulse" id="pulse"><i></i><i></i><i></i><i></i></div><span id="pianoCount"></span><button id="compose" class="linkBtn" hidden>编曲</button><button id="readMidi" class="linkBtn" title="从本机读取旋律" aria-label="导入 MIDI" hidden>MIDI ↑</button><button id="midi" class="linkBtn" title="导出实际演奏为 MIDI" aria-label="导出演奏 MIDI">MIDI ↓</button><button id="sound" class="icon" aria-label="静音"></button></div><div class="roll"><canvas id="roll"></canvas></div><div class="keyStrip" id="keysP"></div><div id="registerTools" hidden></div></div>';

export class Instrument{
  constructor(parent,info){
    this.info=info.music;
    this.free=info.policy==="manual";
    this.audio=new KeysAudio();
    this.parent=parent;
    this.performance=[];
    $("#readMidi").hidden=!parent.conf.recital;
    $("#readMidi").onclick=()=>askForMidi(parent);
    this.registers=new Registers(parent,this.info);
    $("#compose").hidden=!parent.conf.composer;
    $("#compose").onclick=()=>{
      parent.pause();
      compose(parent.phrase,p=>parent.commitPhrase(p));
    };
    $("#midi").onclick=()=>downloadMidi(this.performance,parent.cursor,this.info.step,parent.opts.seed);
    $("#scoreName").textContent=this.free?"自由演奏":"《"+this.info.title+"》";
    $("#tempo").textContent=this.free?"10 键":this.info.bpm+" BPM";
    $("#keysP").innerHTML=this.info.keyNames.map((name,i)=>'<button data-k="'+this.info.keyCodes[i]+'" class="ivory '+(i<5?"low":"high")+'" aria-label="'+name+'"><b>'+this.info.keyCodes[i].toUpperCase()+'</b><span>'+name+'</span></button>').join("");
    this.buttons=$$(".ivory");
    for(const b of this.buttons)parent.hold(b,b.dataset.k);
    this.canvas=$("#roll");
    this.context=this.canvas.getContext("2d");
    this.markSound();
    $("#sound").onclick=()=>{this.audio.set(!this.audio.enabled);this.markSound()};
    this.resize=new ResizeObserver(()=>this.frame&&this.paint(this.frame));
    this.resize.observe(this.canvas);
  }
  markSound(){
    const b=$("#sound");
    b.innerHTML=ico(this.audio.enabled?"sound":"muted",17);
    b.title=this.audio.enabled?"静音":"启用声音";
    b.setAttribute("aria-label",b.title);
  }
  paint(s){
    this.frame=s;
    if(this.free!==(s.mode==="manual")){
      this.free=s.mode==="manual";
      $("#scoreName").textContent=this.free?"自由演奏":"《"+this.info.title+"》";
      $("#tempo").textContent=this.free?"10 键":this.info.bpm+" BPM";
    }
    this.registers.draw(s,this.buttons);
    if(s.registers&&this.free)$("#tempo").textContent="E2 – E6";
    const dpr=Math.min(devicePixelRatio||1,2),canvas=this.canvas,c=this.context;
    const w=canvas.clientWidth,h=canvas.clientHeight;
    if(w<2||h<2)return;
    if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){
      canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);
    }
    c.setTransform(dpr,0,0,dpr,0,0);
    c.fillStyle="#1d3334";
    c.fillRect(0,0,w,h);
    const cell=w/10, tick=this.info.step, span=5.2*tick;
    for(let j=0;j<=10;j++){
      c.fillStyle=j===5?"#567271":"#2c4545";
      c.fillRect(Math.round(j*cell),0,1,h);
    }
    for(let f=0;f<1+span;f++){
      if((s.f+f-this.info.first)%(2*tick)===0){
        c.fillStyle="#3b5452";
        c.fillRect(0,h-4-f*(h-4)/span,w,1);
      }
    }
    if(!this.free){
      for(const [idx,[f,num,len]] of this.info.score.entries()){
        if(num<0)continue;
        if(f-s.f>span+2||f+len<s.f-2)continue;
        let y=h-3-(f-s.f)/span*(h-4);
        let size=Math.max(5,Math.min(len,2*tick)*(h-4)/span-2);
        c.fillStyle=num<5?"#64dfb9":"#ffb07b";
        c.beginPath();
        c.roundRect(num*cell+cell*.20,y-size,cell*.60,size,3);
        c.fill();
        if(s.registers&&size>=10&&cell>30){
          c.textAlign="center";c.fillStyle="#193434";c.font="600 10px system-ui";
          c.fillText(pitch(this.info.pitches[idx][1]),(num+.5)*cell,y-4);
        }
      }
    }else{
      c.fillStyle="#afc2bf";c.textAlign="center";c.font="12px system-ui";
      c.fillText("按住琴键弹奏，支持多键和弦",w/2,h/2+5);
    }
    c.fillStyle="#51d3ae";
    c.fillRect(0,h-3,w/2,2.5);
    c.fillStyle="#ff9967";
    c.fillRect(w/2,h-3,w/2,2.5);
    for(let j=0;j<10;j++){
      const held=s.keys.includes(j);
      this.buttons[j].classList.toggle("down",held);
      if(held){c.fillStyle=j<5?"#63e4bf38":"#ffac8240";c.fillRect(j*cell,0,cell,h)}
    }
    $("#pianoCount").textContent=this.free?s.musicStats.played+" 音":s.musicStats.tp+" / "+s.musicStats.total+" 命中";
    $$("#pulse i").forEach((el,i)=>el.classList.toggle("on",!this.free&&s.beat>=0&&Math.floor(s.beat)%4===i));
  }
  record(s,branch){
    if(branch)this.performance=this.performance.filter(e=>e[0]<=s.f);
    else for(const [note,on] of s.events||[])this.performance.push([s.f,note,on]);
  }
  play(s){for(const [note,on] of s.events||[])this.audio.hit(note,on)}
  dispose(){this.resize.disconnect();this.audio.dispose()}
}
