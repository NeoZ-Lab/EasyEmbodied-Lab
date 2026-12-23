import {$,$$,ico,toast} from "./ui.js";

export const kitchen=(name)=>typeof name==="string"&&name.startsWith("kitchen");
export const tasks={kitchen:"家务 · 端杯关柜","kitchen-shift":"家务 · 杯子换位","kitchen-slip":"家务 · 夹具卡住","kitchen-return":"家务 · 柜门回弹","kitchen-closed":"家务 · 开柜取杯","kitchen-full":"家务 · 开柜、重夹、补关门"};
export const strategies={flash:"Flash 家务预案 · 复查",once:"测量后只做一次",direct:"沿用标称杯位",manual:"对准后由我夹取"};
export const jumpPanel='<div class="kitchenSteps" id="kitchenSteps" hidden><b>'+ico("seek",14)+'快进到</b>'+
  [[272,"伸手"],[304,"夹杯"],[450,"放杯"],[612,"推门"],[704,"复查"]].map(([t,n])=>'<button class="linkBtn" data-skip="'+t+'">'+n+'</button>').join("")+
  '<span id="fastNote" aria-live="polite"></span></div>';

export function bookmarks(info){
  const box=$("#kitchenSteps");
  if(!box||!info?.bookmarks)return;
  box.querySelectorAll("button").forEach(el=>el.remove());
  for(const [tick,name] of info.bookmarks){
    const b=document.createElement("button");
    b.dataset.skip=String(tick);
    b.className="linkBtn";
    b.textContent=name;
    b.title="在第 "+tick+" 帧暂停。手动干预后，事件的发生时间可能改变。";
    box.insertBefore(b,$("#fastNote"));
  }
}

export function install(player){
  const panel=$("#kitchenSteps");
  if(!panel)return;
  panel.onclick=e=>{
    const t=Number(e.target.closest("button")?.dataset.skip);
    if(!t||player.skipping||!player.ready||!player.latest)return;
    player.skipping=true;
    player.pause();
    player.send("kitchen_skip",t);
    updateSkipping(player);
  };
}

export function updateSkipping(player){
  const box=$("#kitchenSteps"),s=player.latest;
  if(!box||box.hidden||!s)return;
  for(const b of $$("[data-skip]",box))b.disabled=!!(player.skipping||s.f>=Number(b.dataset.skip)||s.result||
    player.browsing||player.reviewing||s.mode==="manual"||s.question);
  const k=s.kitchen||s.sides?.[1]?.kitchen;
  $("#fastNote").textContent=player.skipping?"仿真推进中…":s.question?.id==="upright"?"先做扶杯决定":s.question?.id==="exit"?"先做离场决定":s.question?"先选起杯动作":k?.stuck?"夹具卡住":k?.fingers?"双指接触":
      k?.placed?(k.closed?"已放杯 · 门已关":"已放杯"):k?.can?"可接管右手":"";
}

export function burst(player,msg,paired=false){
  if(msg.type==="landing"){
    player.skipping=false;
    if(!player.lite&&msg.state.f>=200)player.setView("close",false);
    toast("已运行至第 "+msg.state.f+" 帧"+(msg.state.question?.id==="upright"?"，请先决定如何转腕":msg.state.question?.id==="exit"?"，请先检查杯子与柜门":msg.state.question?"，请先选择起杯动作":msg.state.result?"，本局结束":"，按空格继续"));
  }
  if(msg.type!=="burst")return false;
  for(const s of msg.records){
    player.history.push(s);
    if(paired)s.sides.forEach((item,i)=>player.log[i].push(...item.log));
    else player.logs.push(...s.log);
  }
  const state=msg.records.at(-1);
  if(state)$("#fastNote").textContent="推进至 "+state.f+" 帧";
  return true;
}

export function mapKitchen(c,w,h,s,large=false){
  const k=s.kitchen;
  const work=k.stage!=="walk"&&k.stage!=="leave";
  const factor=work?Math.min(w/1.04,h/.624):Math.min(w/1.25,h/2.65);
  const px=a=>w*.5-(a[1]+(work?.13:.12))*factor;
  const py=a=>h*.5-(a[0]-(work?1.782:1.001))*factor;
  function rect(pt,dx,dy,color){c.fillStyle=color;c.fillRect(px(pt)-dy*factor/2,py(pt)-dx*factor/2,dy*factor,dx*factor)}
  function spot(pt,r,color){
    c.fillStyle=color;c.beginPath();c.arc(px(pt),py(pt),r*factor,0,2*Math.PI);c.fill();
  }
  c.save();c.fillStyle="#f6f7f2";c.fillRect(0,0,w,h);
  rect([2.04,-.021],.321,.6,"#d3c3aa");
  rect([1.94,-.63],.35,.64,"#e0c7a4");
  rect(k.door,.021,.275,"#418677");
  rect([1.799,k.door[1]-.213],.024,.029,"#284549");
  spot(k.target,.077,"#2ea986");
  spot(k.target,.063,"#88d1b2");
  if(work&&k.plan)spot(k.plan,.019,"#ffe1cd");
  spot(s.tip,.168,"#395252");
  rect(k.cup,.064,.068,"#ed673e");
  spot(k.cup,.025,"#864531");
  if(work){
    const hand=k.hand,gap=Number(s.metrics[0][1])*.0005+.008;
    rect([hand[0]-.083,hand[1]],.033,.150,"#475d66");
    for(const i of [-1,1])rect([hand[0]-.017,hand[1]+i*gap],.115,.017,k.fingers?"#00a78b":"#31454e");
  }
  if(large){
    c.fillStyle="#244140";c.font="600 13px system-ui";c.textAlign="left";
    const caption=work?"操作台俯视　·　杯底高 "+Math.round((k.cup[2]-.058)*1000)+" mm":"走到操作台，完成后退回过道";
    c.fillText(document.labText?.(caption)??caption,14,h-17,Math.max(1,w-28));
  }
  c.restore();
}

export const challenges=[
  {id:"fingers",feature:"finger",task:"kitchen-watch",title:"夹稳了吗",text:"看夹爪和杯身，决定抬手、等一等还是重新对准。",body:"G1 · 手指 JEPA",at:546},
  {id:"fixcup",feature:"restore",task:"kitchen-restore",title:"离场复查",text:"杯子和柜门都处理过了，看看哪一步需要重做。",body:"G1 · 放杯",at:949},
  {id:"upright",feature:"righting",task:"kitchen-right",title:"扶起倒杯",text:"杯子横倒在桌上。先让开把手，还是直接转腕？",body:"G1 · 侧夹",at:949}
];
export const featured=conf=>challenges.filter(k=>conf[k.feature]&&conf.thumbs?.includes(k.id));
