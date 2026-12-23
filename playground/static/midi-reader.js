// Local SMF reader. The server receives only a bounded, quantized note list.
import {$,button,modal,options,safe} from "./ui.js";

const invalid=()=>{throw Error("MIDI 结构不完整，检查文件或重新导出。")};

export function parseSMF(buffer){
  if(buffer.byteLength>4*1024*1024)throw Error("请选择 4 MB 以内的 MIDI。");
  const d=new DataView(buffer);
  let pos=0,bound=buffer.byteLength,total=0;
  const take=n=>{
    const i=pos;
    if(n<0||pos+n>bound)invalid();
    pos+=n;return i;
  };
  const byte=()=>d.getUint8(take(1)),short=()=>d.getUint16(take(2)),word=()=>d.getUint32(take(4));
  const variable=()=>{
    let v=0;
    for(let i=0;i<4;i++){const b=byte();v=v*128+(b&127);if(b<128)return v}
    invalid();
  };
  if(word()!==0x4d546864)throw Error("需要标准 .mid 或 .midi 文件。");
  const headerLen=word();
  if(headerLen<6)invalid();
  const type=short(),tracks=short(),division=short();
  if(type>1||tracks>128||!tracks||type===0&&tracks!==1)throw Error("支持格式 0 和 1，最多 128 轨。");
  if(division===0||division&32768)throw Error("请导出使用每拍脉冲数的 MIDI，暂不支持 SMPTE 时间码。");
  take(headerLen-6);
  const events=[];
  let percussion=0;
  for(let track=0;track<tracks;track++){
    if(word()!==0x4d54726b)invalid();
    const len=word();
    if(pos+len>buffer.byteLength)invalid();
    bound=pos+len;
    let tick=0,running=0;
    while(pos<bound){
      if(++total>200000)throw Error("文件事件过多，请只导出需要的片段。");
      tick+=variable();
      let status=byte();
      if(status<128){if(!running)invalid();status=running;pos--}
      if(status===255){
        running=0;
        const meta=byte(),n=variable();
        if(meta===81&&n===3){
          const tempo=(byte()<<16)+(byte()<<8)+byte();
          if(!tempo)invalid();
          events.push({tick,tempo});
        }else take(n);
        if(meta===47)break;
      }else if(status===240||status===247){
        running=0;
        take(variable());
      }else{
        if(status>239)invalid();
        running=status;
        const code=status>>4,ch=status&15;
        const key=byte(),vel=code===12||code===13?0:byte();
        if(key>127||vel>127)invalid();
        if(code===8||code===9){
          const on=code===9&&vel>0;
          if(ch===9){if(on)percussion++;continue}
          events.push({tick,track,ch,key,on});
        }
      }
    }
    pos=bound;bound=buffer.byteLength;
  }
  events.sort((a,b)=>a.tick-b.tick);
  let previous=0,tempo=500000,micros=0,firstTempo=0;
  const notes=[],held=new Map();
  for(const event of events){
    micros+=(event.tick-previous)*tempo/division;
    previous=event.tick;
    if(event.tempo){tempo=event.tempo;continue}
    const id=event.track*2048+event.ch*128+event.key;
    const prior=held.get(id);
    if(prior){
      prior.end=micros/1e6;held.delete(id);
    }
    if(event.on){
      if(!firstTempo)firstTempo=tempo;
      const note={pitch:event.key,track:event.track,start:micros/1e6,end:micros/1e6+.25};
      notes.push(note);held.set(id,note);
    }
  }
  if(!notes.length)throw Error("没有可用的旋律音轨。鼓声通道会被忽略。");
  return {notes,tempo:firstTempo,percussion};
}

export function quantize(source,{rate=1,transpose=0,track=-1,offset=0}={}){
  const raw=source.notes.filter(n=>track<0||n.track===track);
  if(!raw.length||!(rate>=.25&&rate<=2))throw Error("没有选中合适的音符。");
  const start=raw[0].start+Math.max(0,offset);
  const seen=new Set(),ticks=[];
  let cropped=0,outside=0,merged=0,unreachable=0,prior=0;
  for(const r of raw){
    if(r.start+1e-6<start){prior++;continue}
    const f=Math.round((r.start-start)*25/rate),pitch=r.pitch+transpose;
    if(pitch<21||pitch>108){outside++;continue}
    if(f>1660||ticks.length>=220){cropped++;continue}
    const key=f+"-"+pitch;
    if(seen.has(key)){merged++;continue}
    seen.add(key);
    if(pitch<40||pitch>88)unreachable++;
    const hold=Math.min(110,Math.max(1,Math.round((r.end-r.start)*25/rate)));
    ticks.push([f,pitch,hold]);
  }
  const step=Math.max(3,Math.min(24,Math.round(25*source.tempo/2e6/rate)));
  return {score:{ticks,step},cropped,outside,merged,unreachable,prior};
}

export function askForMidi(player){
  player.pause();
  modal("让 G1 试弹一段 MIDI",'<div class="midiReader"><p>选一段旋律或双手小品。浏览器在本地读取文件，载入后只把选段的音高、起始帧与长度交给仿真服务。</p>'+
    '<label class="filePick">选择 .mid / .midi 文件<input id="midiFile" type="file" accept=".mid,.midi,audio/midi"></label>'+
    '<div id="midiInfo" aria-live="polite"></div>'+
    '<div id="midiOptions" hidden><div class="midiForm">'+
    '<label>音轨<select id="midiTrack"></select></label>'+
    '<label>速度<select id="midiRate">'+options({1:"原速",.75:"四分之三速",.5:"半速",.25:"四分之一速"},"1")+'</select></label>'+
    '<label>移调 · 半音<input id="transpose" type="number" min="-24" max="24" step="1" value="0"></label>'+
    '<label>从第几秒开始<input id="midiOffset" type="number" min="0" max="86400" value="0" step="1"></label></div>'+
    '<canvas id="songPreview" width="1080" height="164"></canvas><p id="midiSummary"></p>'+
    '<p class="mini">白色竖线表示 1 秒，橙色音符超出手臂音域。每次最多载入 220 个音，最长约 66 秒，按 40 ms 量化，长音最多持续 4.4 秒。保留变速时刻，忽略力度、踏板和打击乐。复杂和弦、密集换位可能漏音，无法安排的音符仍计入分母。</p></div>'+
    '<div class="songButtons"><span class="push"></span>'+button("loadMidi","移手试弹","play","green sm")+'</div></div>');
  const field=$("#midiFile"),track=$("#midiTrack"),apply=$("#loadMidi"),panel=$("#midiOptions"),summary=$("#midiSummary");
  let input,data,epoch=0;
  apply.disabled=true;
  function update(){
    const v=quantize(input,{track:Number(track.value),rate:Number($("#midiRate").value),
      offset:Math.max(0,Number($("#midiOffset").value)||0),
      transpose:Math.min(24,Math.max(-24,Math.round(Number($("#transpose").value)||0)))});
    data=v.score;
    const ticks=data.ticks;
    apply.disabled=!ticks.length;
    const last=Math.max(25,...ticks.map(([t,n,d])=>t+d));
    const c=$("#songPreview").getContext("2d");
    c.fillStyle="#1d3334";c.fillRect(0,0,1080,164);
    c.fillStyle="#314a49";
    for(let i=25;i<last;i+=25)c.fillRect(1080*i/last,0,2,164);
    for(const [t,n,d] of ticks){
      c.fillStyle=n<40||n>88?"#ff965d":"#64dfb9";
      c.fillRect(t*1080/last,155-(n-21)*1.73,Math.max(5,d*1080/last-1),4);
    }
    summary.textContent=ticks.length?("选中 "+ticks.length+" 音 · "+(last*.04).toFixed(1)+" 秒 · 超出 E2–E6 共 "+v.unreachable+" 音。"
      +(v.prior?"跳过前 "+v.prior+" 音。":"")+(v.outside?"超出钢琴范围 "+v.outside+" 音。":"")+
      (v.cropped?"截去结尾 "+v.cropped+" 音。":"")+(v.merged?"合并 "+v.merged+" 个相同时刻的同音。":"")):"此选段没有可载入的音。";
  }
  field.onchange=async()=>{
    const file=field.files[0],token=++epoch;
    apply.disabled=true;panel.hidden=true;
    if(!file)return;
    try{
      if(file.size>4*1024*1024)throw Error("文件过大，请选 4 MB 以内的文件。");
      const buf=await file.arrayBuffer();
      if(token!==epoch||!field.isConnected)return;
      input=parseSMF(buf);
      const counts={};
      for(const r of input.notes)counts[r.track]=(counts[r.track]||0)+1;
      track.innerHTML='<option value="-1">全部旋律轨</option>'+Object.entries(counts).map(([k,n])=>'<option value="'+k+'">轨 '+(Number(k)+1)+'　·　'+n+' 音</option>').join("");
      $("#midiInfo").textContent="共 "+input.notes.length+" 音 · "+Object.keys(counts).length+" 轨 · 起始速度 "+(6e7/input.tempo).toFixed(1)+" BPM";
      panel.hidden=false;update();
    }catch(e){if(field.isConnected)$("#midiInfo").textContent=e.message}
  };
  for(const n of panel.querySelectorAll("select,input"))n.oninput=update;
  apply.onclick=()=>{if(data?.ticks.length){$("#modal").close();player.commitMidi(data)}};
}
