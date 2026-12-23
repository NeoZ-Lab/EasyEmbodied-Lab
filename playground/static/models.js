import {app,safe} from "./ui.js";
import {mlForecastModel,verifyJEPA} from "./predictor.js";
import {ModelRoom} from "./modelroom.js";

const base="/showcase/models/";
async function readPacket(key,meta,signal){
  const response=await fetch(base+key+".bin.gz?sha="+meta.sha.slice(0,16),{signal});
  if(!response.ok)throw new Error("轨迹读取失败");
  const bytes=await response.arrayBuffer();
  if(bytes.byteLength!==meta.bytes)throw new Error("文件长度与清单不符");
  if(globalThis.crypto?.subtle){
    const digest=await crypto.subtle.digest("SHA-256",bytes);
    const hex=Array.from(new Uint8Array(digest),n=>n.toString(16).padStart(2,"0")).join("");
    if(hex!==meta.sha)throw new Error("文件摘要与清单不符");
  }
  if(!window.DecompressionStream)throw new Error("请用支持 gzip 解压的新版浏览器打开");
  const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
  return new Response(stream).json();
}
async function readCase(key,config,signal){
  if(!Object.hasOwn(config.cases,key)||!/^(shift|normal|g1)-[0-9]+$/.test(key))throw new Error("没有这个回合");
  const meta=config.cases[key];
  const data=await readPacket(key,meta,signal);
  if(data.id!==key||data.start!==meta.start||data.digest!==meta.digest)throw new Error("起点或观测不一致");
  return data;
}

function show(conf,root=app){
  const compact=root!==app;
  const ctl=new AbortController(),signal=ctl.signal;
  let room;
  const current=new URLSearchParams(location.hash.split("?")[1]||"");
  const lite=current.get("lite")==="1"||new URLSearchParams(location.search).get("lite")==="1";
  function url(id,method){
    const link="#/models?case="+encodeURIComponent(id)+"&a="+encodeURIComponent(method)+(room?.lite??lite?"&lite=1":"");
    if(compact){
      root.querySelector("#mlFull").href=link;
      document.querySelector("#researchLink").href=link+"&view=data";
    }else{
      history.replaceState(history.state,"",link);
    }
  }
  const load=async()=>{
    try{
      const [res,{Stage},{Schematic}]=await Promise.all([
        fetch(base+"index.json",{cache:"no-store",signal}),import("./viewer.js"),import("./schematic.js")
      ]);
      if(!res.ok)throw new Error("模型对照包尚未安装");
      const config=await res.json();
      if(signal.aborted)return;
      if(config.schema!==1||!config.featured?.length)throw new Error("模型对照包版本不匹配");
      const detectors=new Map();
      async function predict(c,signal){
        const type=c.hand?"g1":"home";
        if(!detectors.has(type)){
          const params=await readPacket("predictors/"+type,config.weights[type],signal);
          detectors.set(type,mlForecastModel(params));
        }
        return verifyJEPA(detectors.get(type),c.samples,c.hand,c.latent,c.hand?c.evidence.ratio:c.evidence.peak);
      }
      room=new ModelRoom({predict,root,config,online:true,compact,Stage,Sketch:Schematic,url,
        lite,chapter:current.get("case"),compare:current.get("a"),
        mesh:g=>g==="kitchen"?conf.kitchen.sha:conf.packs[g].sha,
        read:(k,s)=>readCase(k,config,s)});
      if(!compact&&["data","stats"].includes(current.get("view"))){
        await room.loaded;
        if(!signal.aborted&&room.ready){
          const stats=current.get("view")==="stats";
          const target=root.querySelector(stats?"#mlStats":"#mlDetails");
          if(stats)target.open=true;
          target.scrollIntoView({block:"start"});
        }
      }
    }catch(e){
      if(signal.aborted)return;
      root.innerHTML='<div class="panel mlUnavailable"><b>JEPA × Fast-RUA</b><span>'+safe(e.message)+'</span><a class="btn sm" href="#/fork?seed=37&frame=60">看抓取接管 ↗</a></div>';
    }
  };
  load();
  return {key:(...a)=>room?.key(...a),dispose(){ctl.abort();room?.dispose()},pause:()=>room?.pause()};
}
export {show,readCase};
