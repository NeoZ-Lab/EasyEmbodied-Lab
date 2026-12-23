export const $=(selector,ref=document)=>ref.querySelector(selector);
export const $$=(selector,ref=document)=>[...ref.querySelectorAll(selector)];
export const app=$("#app");
export const cap=(v,l,h)=>Math.max(l,Math.min(v,h));
export const ftime=(t)=>{
  const n=Math.max(0,Math.round(t*100));
  return String(Math.floor(n/6000)).padStart(2,"0")+":"+String(Math.floor(n%6000/100)).padStart(2,"0")+"."+String(n%100).padStart(2,"0");
};
export const safe=(val)=>String(val??"").replace(/[&<>'"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;","'":"&#39;",'"':"&quot;"}[c]));
const paths={
  play:'<path d="M7 4.5 20 12 7 19.5Z" fill="currentColor"/>',
  pause:'<path d="M8 5v14m8-14v14" stroke-width="4"/>',
  repeat:'<path d="M4 4v6h6M4 10a8 8 0 1 1 1 6"/>',
  step:'<path d="M5 5v14L16 12 5 5Zm14 0v14"/>',
  seek:'<circle cx="12" cy="12" r="8"/><path d="M12 7v5l4 2"/>',
  back:'<path d="m10 6-6 6 6 6m-5-6h15"/>',
  arrow:'<path d="M4 12h15m-6-6 6 6-6 6"/>',
  diagonal:'<path d="M6 18 18 6M6 6h12v12"/>',
  chevron:'<path d="m9 6 6 6-6 6"/>',
  down:'<path d="m6 9 6 6 6-6"/>',
  check:'<path d="m5 12 5 5 9-10" stroke-width="2.4"/>',
  cross:'<path d="M6 6l12 12M6 18 18 6"/>',
  sound:'<path d="M11 5 6 9H3v6h3l5 4zM15 8q4 4 0 8m3-11q7 7 0 14"/>',
  muted:'<path d="M11 5 6 9H3v6h3l5 4zM16 9l6 6m0-6-6 6"/>',
  full:'<path d="M4 9V4h5M15 4h5v5m0 6v5h-5M9 20H4v-5"/>',
  fork:'<circle cx="6" cy="5" r="2.2"/><circle cx="18" cy="6" r="2.2"/><circle cx="6" cy="19" r="2.2"/><path d="M6 7v10m1-2c1-5 10 0 11-7"/>',
  rewind:'<path d="M9 6 3 12l6 6M4 12h10c8 0 8 9 0 9"/>',
  shuffle:'<path d="M3 6h2c6 0 7 12 13 12h3m-3-3 3 3-3 3M3 18h2q2 0 5-4m4-5q2-3 4-3h3m-3 3 3-3-3-3"/>',
  trail:'<circle cx="5" cy="6" r="2"/><circle cx="19" cy="18" r="2"/><path d="M7 6h9q6 3 0 6H8q-6 3 0 6h9"/>',
  lens:'<circle cx="12" cy="12" r="7"/><path d="M12 2v5m0 10v5M2 12h5m10 0h5"/>',
  film:'<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M10 9v6l5-3Z" fill="currentColor"/>',
  cam:'<path d="M4 7h3l2-3h6l2 3h3q2 0 2 2v9q0 2-2 2H4q-2 0-2-2V9q0-2 2-2Z"/><circle cx="12" cy="13" r="4"/>',
  book:'<path d="M4 19V6q0-3 3-3h12v18H7c-4 0-4-5 0-5h12M8 7h7m-7 4h5"/>',
  key:'<rect x="2" y="5" width="20" height="14" rx="2"/><path d="M7 15h10M6 9h.1m3 0h.1m3 0h.1m3 0h.1m3 0h.1M7 12h.1m3.2 0h.1m3.2 0h.1m3.2 0h.1"/>',
  bolt:'<path d="m13 2-9 12h7l-1 8 10-13h-8Z"/>',
  hand:'<path d="M7 14V7q0-3 3-1v6-8q1.5-3 3 0v8-7q3-2 3 1v7-4q3-2 3 1v5c0 7-9 9-12 3l-4-5q-1-3 2-2Z"/>',
  sliders:'<path d="M3 6h8m4 0h6M3 12h3m4 0h11M3 18h12m4 0h2"/><circle cx="13" cy="6" r="2"/><circle cx="8" cy="12" r="2"/><circle cx="17" cy="18" r="2"/>',
  warning:'<path d="M12 3 2 20h20L12 3Zm0 6v5m0 3v.1"/>',
  info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-9v.1"/>',
  chart:'<path d="M5 19v-7m7 7V5m7 14V9" stroke-width="3.5"/>',
  export:'<path d="M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5"/>',
  expand:'<path d="M4 4h6M4 4v6m16 4v6h-6M4 4l6 6m4 4 6 6"/>',
  grid:'<rect x="4" y="4" width="6" height="6" rx="1"/><rect x="14" y="4" width="6" height="6" rx="1"/><rect x="4" y="14" width="6" height="6" rx="1"/><rect x="14" y="14" width="6" height="6" rx="1"/>',
};
export const ico=(code,size=18)=>'<svg aria-hidden="true" class="ico" viewBox="0 0 24 24" width="'+size+'" height="'+size+'" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'+paths[code]+'</svg>';
let noticeId;
export function toast(text){
  $("#notice").textContent=text;
  $("#notice").classList.add("show");
  clearTimeout(noticeId);
  noticeId=setTimeout(()=>$("#notice").classList.remove("show"),3200);
}
export function modal(title,html){
  const d=$("#modal");
  $("#modalTitle").textContent=title;
  $("#modalBody").innerHTML=html;
  d.showModal();
}
export function network(online,txt) {
  $("#network").classList.toggle("offline",!online);
  $("#network span").textContent=txt||(online?"MuJoCo 在线":"未连接");
}
export const inventory={
  go2:{v:"V0.8",name:"四足绕障",body:"Unitree Go2",house:"移动",brief:"前方突然封路，转身观察后选一条能走的路。",mission:"穿过畅通的一侧，在圆形终点内刹停。",duration:"13 秒",accent:"mint"},
  g1:{v:"V0.9",name:"到站按键",body:"Unitree G1",house:"移动",brief:"沿相同路线行走，到站后伸出右手按下面板。",mission:"绕开路障，右手将按钮压入 9 mm，再撤手站稳。",duration:"17 秒",accent:"blue"},
  piano:{v:"专项",name:"双手弹琴",body:"G1 · 双手十指",house:"演奏",brief:"跟着节拍弹一段，漏键后试试什么时候重新加入。",mission:"在 ±80 ms 内按对音高。漏音和额外按键都会扣分。",duration:"22 秒",accent:"coral"},
  arm:{v:"V0.7",name:"开合与按压",body:"Franka Panda",house:"操作",brief:"拉开抽屉、推合柜门，最后按下橙色按钮。",mission:"拉出 126 mm、推合 173 mm、按入 13 mm，并撤手复查。",duration:"13 秒",accent:"green"},
  home:{v:"V1.0",name:"收好杯子",body:"Franka Panda",house:"操作",brief:"从柜内找出杯子，放上杯垫，关门并复查。",mission:"杯子直立、松爪后留在杯垫上、柜门关好，三者同时成立。",duration:"20 秒",accent:"oat"},
  fork:{v:"V0.6",name:"抓取分叉",body:"LIBERO · π₀.₅",house:"操作",brief:"从同一物理状态出发，对照交还、预选与反馈。",mission:"切换初态，用同一时间轴查看动作把结果带向了哪里。",duration:"8 个初态",accent:"plum"}
};
export const order=Object.keys(inventory);
export const title=(id)=>{
  const s=inventory[id],next=order[(order.indexOf(id)+1)%order.length];
  return '<div class="taskHead"><div class="taskStart"><a class="icon square" aria-label="任务库" href="#/tasks">'+ico("back",19)+'</a><div><div class="titleRow"><h1>'+s.name+'</h1><span class="ver">'+s.v+'</span><i class="divider"></i><span class="robot">'+s.body+'</span></div><p>'+s.mission+'</p></div></div><a href="#/'+next+'" class="nextScene"><span>下一项</span><b>'+inventory[next].name+'</b>'+ico("arrow",15)+'</a></div>';
};
export function narrative(conf,id){
  const p=conf.plans[id];
  return '<div class="contract"><div class="planTitle"><b>'+ (p.source==="flash"?"V4.1 Flash":"本地预案")+'</b><span class="ver">'+(p.source==="flash"?"离线 · 正反序一致":"回退")+'</span></div><dl><dt>观测</dt><dd>'+safe(p.observe)+'</dd><dt>检查</dt><dd>'+safe(p.probe)+'</dd><dt>恢复</dt><dd>'+safe(p.recover)+'</dd><dt>结束</dt><dd>'+safe(p.expire)+'</dd></dl></div>';
}
export const options=(data,sel)=>Object.keys(data).map(key=>'<option value="'+key+'"'+(key===sel?' selected':'')+'>'+safe(data[key])+'</option>').join("");
export const button=(id,label,icon,cls="")=>'<button class="btn '+cls+'" id="'+id+'" title="'+label+'" aria-label="'+label+'">'+(icon?ico(icon):"")+'<span>'+label+'</span></button>';
export const iconBtn=(id,label,icon,cls="")=>'<button id="'+id+'" class="icon '+cls+'" title="'+label+'" aria-label="'+label+'">'+ico(icon)+'</button>';
export function grabFile(data,name,type="application/json"){
  const a=document.createElement("a");
  const url=URL.createObjectURL(new Blob([typeof data==="string"?data:JSON.stringify(data)],{type}));
  a.href=url;
  a.download=name;
  a.click();
  setTimeout(()=>URL.revokeObjectURL(url),2000);
}
export const focusInput=()=>/INPUT|SELECT|TEXTAREA/.test(document.activeElement?.tagName)||$("#modal").open;
