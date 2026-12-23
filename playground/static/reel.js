/* A single HTML file with the run the user just produced.
 * GET a generic, immutable player and one model. All frame data stays in the browser.
 */
import {$,ico,toast,grabFile} from "./ui.js";
const marker="_EMBODIED_GZ_TAKE_1_";
const viewFields="pose label note result f t tip metrics ray checks contact decision gap gate keys mode press route yaw events cart kitchen relay hall registers stroke contacts strokes".split(" ");
const infoFields="id geometry camera nb mapGrid bodies trail".split(" ");
const pick=(x,names)=>Object.fromEntries(names.filter(k=>k in x).map(k=>[k,x[k]]));
export const reelButton=conf=>!conf.reel?"":'<button id="reel" class="linkBtn" title="将已运行的时间线存为可旋转的离线 HTML · U">'+ico("film",15)+'<span>导出三维回放</span></button>';

function details(info){
  const detail=pick(info,infoFields);
  if(info.music)detail.music=pick(info.music,["notes","keyNames"]);
  return detail;
}
export function challengeTitle(){
  const name=$(".taskHead h1").textContent,task=$("#challenge").selectedOptions[0].textContent;
  const tail=task.split(" · ").at(-1);
  return name.includes(tail)?name:name+" · "+task;
}

function timeline(room,dual){
  // Hold a synchronous copy before doing any I/O. A rewind cannot change a pending download.
  const rows=room.history;
  const offset=rows[0].f,end=rows.at(-1).f;
  if(end-offset!==rows.length-1||rows.some((s,i)=>s.f!==offset+i))
    throw new Error("画面尚未同步完成。暂停后再试一次。");
  const seed=dual?room.seed:room.opts.seed,links=dual?room.info.options:[room.info];
  const label=dual?room.setup.labels:[$("#policy").selectedOptions[0].textContent];
  const cfg={scene:room.id,seed,labels:label,title:dual?room.setup.title:challengeTitle(),
    prompt:"第 "+offset+" 到 "+end+" 帧 · "+(dual?"双路同步":"单路")+" · 在本地拖动画面、逐帧检查或切换机位。"};
  const detail=links.map(details),frames=detail.map(()=>[]),seen=detail.map(()=>"");
  const cues=[];
  let diff=null,lastCue=-22;
  for(const [i,row] of rows.entries()){
    const states=dual?row.sides:[row];
    if(dual&&diff===null&&states[0].pose.some((x,k)=>x!==states[1].pose[k]))diff=row.f;
    for(const [j,s] of states.entries()){
      const stream=frames[j],prior=stream.at(-1);
      if(prior?.f===s.f)continue;
      const piece=pick(s,viewFields);
      const action=s.log?.at(-1)?.[2];
      if(action)seen[j]=action;
      piece.event=seen[j];
      if(i>0&&row.f<end&&i-lastCue>=20&&(prior?.label!==s.label||action)){
        const text=String(action||s.label).slice(0,8);
        if(text!==cues.at(-1)?.[1]){cues.push([i,text]);lastCue=i}
      }
      stream.push(piece);
    }
  }
  const anchors=cues.length<=6?cues:Array.from({length:6},(_,j)=>cues[Math.round(j*(cues.length-1)/5)]);
  const payload={config:cfg,detail,frames,offset,diff,anchors,last:rows.length-1,angle:room.view};
  return {seed,last:end,first:offset,geometry:detail[0].geometry||room.id,
          data:new Blob([JSON.stringify(payload)],{type:"application/json"})};
}

async function compressed(blob){
  const gzip=blob.stream().pipeThrough(new CompressionStream("gzip"));
  const encoded=new Uint8Array(await new Response(gzip).arrayBuffer());
  let str="";
  for(let i=0;i<encoded.length;i+=16384)str+=String.fromCharCode(...encoded.subarray(i,i+16384));
  return btoa(str);
}

export function installReel(room,dual=false){
  const trigger=$("#reel");
  if(!trigger)return;
  const text=trigger.querySelector("span");
  trigger.onclick=async()=>{
    if(room.skipping)return toast("等快进完成后再保存");
    if(!room.info||room.history.length<2)return toast("先运行几帧，再保存属于你的回放");
    if(!window.CompressionStream)return toast("请使用新版 Chrome 或 Edge，也可以用下载图标保存 JSON。");
    trigger.disabled=true;
    text.textContent="正在生成…";
    try{
      const take=timeline(room,dual),id=take.geometry,conf=room.conf;
      const pack=conf.packs[id]||conf.halls?.[id]||conf[id];
      const url="/api/reel/"+encodeURIComponent(id)+"?sha="+encodeURIComponent(pack.sha);
      const [source,encoded]=await Promise.all([fetch(url).then(r=>{
        if(!r.ok)throw new Error("载入离线查看器失败，请检查连接或刷新页面。");
        return r.text();
      }),compressed(take.data)]);
      const pieces=source.split(marker);
      if(pieces.length!==2)throw new Error("离线查看器版本不匹配，请刷新后再试。");
      const filename="Embodied-"+id+"-"+take.seed+(dual?"-AB":"")+"-"+take.first+"-"+take.last+".html";
      grabFile(pieces.join(encoded),filename,"text/html;charset=utf-8");
      toast("已导出第 "+take.first+" 至 "+take.last+" 帧。双击 HTML 即可离线回看。");
    }catch(e){toast("无法保存回放。"+e.message)}
    finally{trigger.disabled=false;text.textContent="导出三维回放"}
  };
}
