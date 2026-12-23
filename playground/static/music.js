import {$,$$,button,ico,modal,options,toast} from "./ui.js";

const notes=["C3","D3","E3","F3","G3","C5","D5","E5","F5","G5"];
const keys="ASDFGHJKL;";
const tempo={6:"125 BPM",8:"93.75 BPM",10:"75 BPM",12:"62.5 BPM"};
const pattern=[33,0,128,64,272,0,128,0,68,32,64,128,520,256,161,0];

export function readPhrase(raw){
  const [step,...columns]=(raw||"").split(".").map(Number);
  return Object.hasOwn(tempo,step)&&columns.length===16&&columns.some(Boolean)
      &&columns.every(x=>Number.isInteger(x)&&x>=0&&x<=1023)?{columns,step}:{columns:[...pattern],step:8};
}

export function compose(phrase,commit){
  let song=[...phrase.columns];
  modal("写一段双手乐句",
    '<div class="composer"><p>从左到右，每格是一个八分音符。同一列选多个音可以弹和弦，空列是休止。</p>'+
    '<div class="songHead"><div class="legendKeys"><i></i>左手<i></i>右手</div><select aria-label="乐曲速度" id="beats">'+options(tempo,String(phrase.step))+'</select></div>'+
    '<div class="scoreScroll"><div id="scoreGrid"></div></div>'+
    '<div class="songButtons">'+button("songClear","清空",null,"sm")+button("songDefault","示例",null,"sm")+
    '<span id="countSong" class="mini"></span><span class="push"></span>'+button("songApply","载入乐句","check","green sm")+'</div>'+
    '<p class="mini">载入会重开钢琴场景。乐句保存在当前网址的井号后，可以复制网址再演奏。默认不加故障，播放时可手动施加延迟。</p></div>');
  $("#scoreGrid").innerHTML='<div></div>'+Array.from({length:16},(_,i)=>'<span>'+(i%2===0?(i%8)/2+1:"·")+'</span>').join("")+
    notes.map((_,index)=>{
      const k=9-index;
      return '<b>'+notes[k]+' <em>'+keys[k]+'</em></b>'+song.map((_,i)=>'<button class="cell '+(k>=5?"high ":"low ")+(i===8?"division":"")+
       '" data-col="'+i+'" data-index="'+k+'" title="'+notes[k]+' · '+(i+1)+'" aria-label="'+notes[k]+' 第 '+(i+1)+' 格"></button>').join("");
    }).join("");
  const ctrls=$$("#scoreGrid button");
  function show(){
    let n=0;
    for(const b of ctrls){
      const active=!!(song[Number(b.dataset.col)]&(1<<Number(b.dataset.index)));
      if(active)n++;
      b.setAttribute("aria-pressed",String(active));
    }
    $("#countSong").textContent=n+" 音";
    $("#songApply").disabled=!n;
  }
  for(const b of ctrls)b.onclick=()=>{song[Number(b.dataset.col)]^=1<<Number(b.dataset.index);show()};
  $("#songClear").onclick=()=>{song.fill(0);show()};
  $("#songDefault").onclick=()=>{song=[...pattern];show()};
  $("#songApply").onclick=()=>{
    if(!song.some(Boolean))return;
    const step=Number($("#beats").value);
    $("#modal").close();
    commit({columns:song,step});
  };
  show();
}

function delta(t){
  const bytes=[t&127];
  while((t>>=7)>0)bytes.unshift(128|(t&127));
  return bytes;
}
function u32(v){return [(v>>>24)&255,(v>>>16)&255,(v>>>8)&255,v&255]}
function u16(v){return [v>>8,v&255]}

// A type-0 MIDI track. One tick is 1/15 of a simulation frame. Playback speed
// in the browser is deliberately ignored; only actual physical key edges count.
export function midiBytes(edges,end,step){
  const us=step*2*40000;
  const track=[0,255,81,3,...u32(us).slice(1),0,255,88,4,4,2,24,8,0,192,0];
  const held=new Set();
  let last=0;
  function event(frame,pitch,on){
    if(held.has(pitch)===on)return;
    if(on)held.add(pitch);else held.delete(pitch);
    track.push(...delta((frame-last)*15),on?144:128,pitch,on?85:0);
    last=frame;
  }
  for(const [f,pitch,on] of edges)if(f<=end)event(f,pitch,on);
  for(const pitch of held)event(end+1,pitch,false);
  track.push(...delta(Math.max(0,end-last)*15),255,47,0);
  return new Uint8Array([77,84,104,100,0,0,0,6,0,0,0,1,...u16(step*30),77,84,114,107,...u32(track.length),...track]);
}
export function downloadMidi(edges,end,step,seed){
  if(!edges.some(x=>x[0]<=end&&x[2])){toast("先弹一个音，再导出演奏");return}
  const bytes=midiBytes(edges,end,step);
  const link=document.createElement("a");
  link.href=URL.createObjectURL(new Blob([bytes],{type:"audio/midi"}));
  link.download="embodied-piano-"+seed+"-"+end+".mid";link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),2000);
}
