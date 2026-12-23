import {$,$$,ico,safe,toast,ftime} from "./ui.js";

import {challengeTitle} from "./reel.js";

// IDs never enter links, query strings, trajectory downloads or other tabs' storage.
const name="embodied.checkpoints.v1";
let memory=[],pending=null;
function list(){
  let rows=memory;
  try{rows=JSON.parse(sessionStorage.getItem(name)||"[]")}catch{}
  if(!Array.isArray(rows))return [];
  return rows.filter(r=>r&&typeof r.token==="string"&&r.expires>Date.now()&&
    ["go2","g1","piano","arm","home"].includes(r.id)&&typeof r.hash==="string"&&r.hash.startsWith("#/"+r.id+"?")).slice(0,4);
}
function keep(rows){
  memory=rows;
  try{sessionStorage.setItem(name,JSON.stringify(rows));return true}catch{return false}
}
export function remember(room,save){
  const own=room.opts;
  const entry={token:save.token,frame:save.frame,id:room.id,hash:location.hash,speed:own.speed,
    view:room.view,expires:Date.now()+save.seconds*1000,
    label:challengeTitle(),
    seed:own.seed,score:own.challenge==="midi"?room.score:null};
  const records=list().filter(s=>s.hash!==entry.hash||s.frame!==entry.frame);
  const persisted=keep([entry,...records].slice(0,4));
  toast(persisted?"已保存第 "+save.frame+" 帧。在任务库顶部续玩，最长保留 6 小时。":"已暂存，浏览器不支持会话存储，请勿刷新页面");
}
export function take(id){
  const r=pending;
  pending=null;
  return r?.id===id&&r.hash===location.hash?r:null;
}
export function drop(token){
  keep(list().filter(r=>r.token!==token));
}
export function showSlots(){
  const box=$("#shelf");
  if(!box)return;
  const records=list();
  box.hidden=records.length===0;
  if(box.hidden){box.replaceChildren();return}
  box.innerHTML='<div class="shelfTitle"><h2>继续上次的任务</h2><small>本标签页最近 4 处 · 最长 6 小时 · 服务重启后失效</small></div>'+
    '<div class="shelfItems">'+records.map((r,i)=>'<div><button data-continue="'+i+'">'+ico("play",16)+'<span><b>'+
      safe(r.label)+'</b><small>初态 '+safe(r.seed)+'　'+ftime(r.frame*.04)+'　·　第 '+safe(r.frame)+' 帧</small></span></button>'+
      '<button data-drop="'+i+'" aria-label="移除这个存档入口" title="移除这个存档入口">×</button></div>').join("")+'</div>';
  $$("[data-continue]",box).forEach(b=>b.onclick=()=>{
    pending=records[+b.dataset.continue];location.hash=pending.hash;
  });
  $$("[data-drop]",box).forEach(b=>b.onclick=()=>{drop(records[+b.dataset.drop].token);showSlots()});
}
