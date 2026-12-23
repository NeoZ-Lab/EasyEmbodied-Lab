import {$,$$,ico,toast,modal,safe} from "./ui.js";

export const hallTask=task=>["hall","search","studio"].includes(task);
const colors=["#078869","#e97131","#3475c1"];
const names=["青色","橙色","蓝色"];
const address=(i)=>String.fromCharCode(65+i%7)+(Math.floor(i/7)+1);
const linked=(walls,start,end)=>{
  const q=[start],seen=new Set(q);
  while(q.length){
    const i=q.shift();
    if(i===end)return true;
    for(const j of [i-7,i+7,i+1,i-1]){
      if(j<0||j>34||Math.abs(j%7-i%7)>1||seen.has(j)||walls.includes(j))continue;
      q.push(j);seen.add(j);
    }
  }
  return false;
};
export function readGrid(raw){
  if(!raw||!/^\d{1,2}(\.\d{1,2}){0,14}$/.test(raw))return;
  const v=raw.split(".").map(Number),slots=v.slice(1);
  if(v.some(i=>i<0||i>34)||slots.includes(14)||new Set(v).size!==v.length||!linked(slots,14,v[0]))return;
  return v;
}

export function drawFloor(c,w,h,s,large=false){
  c.save();const data=s.hall;
  const scale=Math.min((w-12)/7,(h-12)/5),left=(w-7*scale)/2,top=(h-5*scale)/2;
  const P=i=>[left+(i%7+.5)*scale,top+(Math.floor(i/7)+.5)*scale];
  const [x,y]=[left+(.5+s.tip[0]/data.cell)*scale,top+(2.5-s.tip[1]/data.cell)*scale];
  const curve=large?4:2;
  c.textAlign="center";c.textBaseline="middle";
  for(let i=0;i<35;i++){
    const [a,b]=P(i),solid=data.cells.includes(i),known=data.memory.includes(i);
    c.fillStyle=solid?(known?"#cb8545":"#efbe67"):known?"#e5cbaa":data.viewed.includes(i)?"#cae8dc":"#edf2ef";
    c.beginPath();c.roundRect(a-scale*.47,b-scale*.47,scale*.94,scale*.94,curve);c.fill();
    if(data.marks.includes(i)){
      const name=data.known[i];
      c.fillStyle=colors[name]||"#72838f";
      c.beginPath();c.arc(a,b,scale*.31,0,Math.PI*2);c.fill();
      c.fillStyle="white";c.font="600 "+Math.round(scale*.4)+"px sans-serif";c.fillText(name==null?"?":Number(name)+1,a,b);
    }else if(solid){
      c.fillStyle="#f7e3cd";c.fillRect(a-scale*.15,b-1,.3*scale,2);
    }
  }
  if(data.route.length&&s.mode!=="manual"){
    c.strokeStyle="#188c75";c.lineWidth=large?3:1.75;c.setLineDash([5,4]);
    c.beginPath();c.moveTo(x,y);
    for(const i of data.route)c.lineTo(...P(i));
    c.stroke();c.setLineDash([]);
  }
  c.translate(x,y);c.rotate(-s.yaw);
  c.fillStyle="#20333e";
  c.beginPath();c.moveTo(scale*.35,0);c.lineTo(-scale*.22,-scale*.19);c.lineTo(-scale*.13,0);
  c.lineTo(-scale*.22,scale*.19);c.closePath();c.fill();
  c.restore();
}

export const panel='<section id="planEdit" class="panel" hidden></section>';
export class Editor{
  constructor(live){
    this.live=live;
    this.mode="obstacle";
    this.box=$("#planEdit");
    this.box.innerHTML='<div class="panelHead"><h3>路线编辑</h3><div class="segment" id="editMode"><button data-edit="obstacle">货箱</button><button data-edit="target">终点</button></div></div>'+
      '<div id="cellMap" aria-label="点击格子放置货箱或更换终点">'+Array.from({length:35},(_,i)=>'<button data-cell="'+i+'" title="'+address(i)+'"></button>').join("")+'</div>'+
      '<div class="editLegend"><span id="goalLabel"></span><span><i></i>测距范围</span><span><i></i>未发现货箱</span></div>'+
      '<p id="editHint"></p><div id="copyMap"><button class="linkBtn" id="layoutShare">'+ico("arrow",14)+'复制布局</button><a class="linkBtn" id="otherBody"></a></div>';
    this.cells=$$("[data-cell]",this.box);
    $("#editMode").onclick=e=>{
      const edit=e.target.closest("button")?.dataset.edit;
      if(edit){this.mode=edit;this.announce()}
    };
    $("#cellMap").onclick=e=>{
      const key=e.target.closest("[data-cell]")?.dataset.cell;
      if(key==null||!live.ready||live.browsing||live.latest?.result)return;
      live.send(this.mode,Number(key));
    };
    $("#layoutShare").onclick=async()=>{
      const link=location.origin+location.pathname+this.link(live.id);
      try{await navigator.clipboard.writeText(link);toast("已复制。打开链接将从起点使用这张布局。")}
      catch{modal("保存布局",'<p>打开链接会从起点跑这张布局。途中设置的事件不会带入。</p><input readonly value="'+safe(link)+'" style="width:100%" id="layoutURL">');$("#layoutURL").select()}
    };
    this.other=live.id==="g1"?"go2":"g1";
    $("#otherBody").innerHTML="换 "+(this.other==="go2"?"Go2":"G1")+" 走 "+ico("diagonal",13);
  }
  link(id){
    const h=this.latest;
    if(h.search)return "#/"+id+"?task=search&seed="+this.live.opts.seed;
    return "#/"+id+"?task=studio&grid="+[h.goal,...h.cells].join(".");
  }
  start(){
    this.box.hidden=!this.live.hall;
    this.last=null;this.latest=null;
    this.mode="obstacle";
  }
  announce(){
    if(!this.latest)return;
    const h=this.latest;
    $("#editHint").textContent=h.search?"问号是尚未辨认的地标。点击空地放货箱，再点移走。":
      this.mode==="target"?"点击空地换目的地。新路线会立刻生效。":"点格子放置或移走货箱。出发后，机器人要看见变化才会改道。";
    $$("[data-edit]").forEach(el=>{
      el.classList.toggle("active",el.dataset.edit===this.mode);
      el.setAttribute("aria-pressed",el.dataset.edit===this.mode?"true":"false");
      el.hidden=h.search;
    });
    $("#goalLabel").innerHTML='<i style="background:'+colors[h.want]+'"></i>目标 '+names[h.want]+" "+(h.want+1);
    $("#layoutShare").hidden=h.search;
    $("#otherBody").href=this.link(this.other);
  }
  draw(s,disabled){
    const h=this.latest=s.hall;
    if(!h)return;
    const signature=JSON.stringify([h.here,h.cells,h.memory,h.viewed,h.known,h.marks,h.route,disabled,h.aim,h.want]);
    if(this.last!==signature){
      this.last=signature;
      this.announce();
      this.cells.forEach((b,i)=>{
        const token=h.known[i],mark=h.marks.includes(i),current=h.here===i,route=h.route.includes(i);
        const occupied=h.cells.includes(i),seen=h.memory.includes(i);
        b.className=(current?"me ":occupied?(seen?"box ":"unseen "):seen?"old ":mark?"spot ":"")+
          (h.viewed.includes(i)?"viewed ":"")+(route?"way ":"");
        b.innerHTML=current?'<span>➤</span>':mark?'<i style="background:'+(colors[token]||"#74828c")+'">'+(token==null?"?":token+1)+'</i>':
                    occupied?"━":seen?"×":route?"•":"";
        const label=address(i)+" · 第 "+(i+1)+" 格 · "+(current?"当前位置":occupied?(seen?"货箱":"未知货箱"):mark?(token==null?"未知地标":names[token]+"地标"):seen?"记忆中有货箱":"空地");
        b.title=label;b.setAttribute("aria-label",label);b.disabled=disabled;
      });
    }
    const icon=$(".me span",this.box);
    if(icon)icon.style.transform="rotate("+(-s.yaw)+"rad)";
  }
}
