import {$,$$,ico,toast} from "./ui.js";

export const pieces={spectrum:"移手 · 四个八度",nocturne:"移手 · 夜航",crossfade:"移手 · 折光 · 卡键"};
export const optionsMoving={flash:"Flash 预案 · 保节拍",manual:"自由换手位",duet:"跟弹右手",direct:"漏音就跳过",retry:"一直追弹",anchor:"保持初始手位",auto:"按节拍补弹"};
export const pitch=n=>n==null?"—":["C","C♯","D","D♯","E","F","F♯","G","G♯","A","A♯","B"][n%12]+(Math.floor(n/12)-1);
export const available=(task)=>Object.hasOwn(pieces,task)||task==="midi";

const tools=(side)=>'<div class="moveWrist" data-part="'+side+'"><b>'+["左","右"][side]+'手</b>'+
  '<button data-lever="-1" aria-label="'+["左","右"][side]+'手向低音区移动" title="低一个白键">'+ico("back",15)+'</button>'+
  '<span class="zone">原位</span><button data-lever="1" aria-label="'+["左","右"][side]+'手向高音区移动" title="高一个白键">'+ico("arrow",15)+'</button>'+
  '<button data-lever="0" aria-pressed="false" title="切换黑白键">白键</button></div>';

export class Registers{
  constructor(parent,info){
    this.parent=parent;
    this.info=info;
    this.container=$("#registerTools");
    this.container.hidden=!info.moving;
    this.container.replaceChildren();
    if(!info.moving)return;
    this.container.innerHTML=tools(0)+tools(1)+'<div class="registerHint"></div>';
    this.groups=$$(".moveWrist");
    this.hint=$(".registerHint",this.container);
    for(const [i,el] of this.groups.entries())el.onclick=e=>{
      const button=e.target.closest("button");
      if(!button||button.disabled||parent.browsing)return;
      this.shift(i,Number(button.dataset.lever));button.blur();
    };
  }

  shift(side,direction){
    const player=this.parent,s=player.latest;
    if(!s||s.result||player.browsing||!s.registers||s.mode!=="manual")return;
    const [k,black]=s.registers.wanted[side];
    const [lo,hi]=this.info.limits[side];
    if(k+direction>hi||k+direction<lo||s.registers.moving[side])return;
    player.clearKeys();
    player.send("position",[side,k+direction,direction?black:!black]);
    if(player.paused)player.play();
  }

  draw(s,buttons){
    if(!s.registers||!this.groups)return;
    const r=s.registers,free=s.mode==="manual";
    for(const [side,el] of this.groups.entries()){
      const [index,black]=r.current[side];
      const [lo,hi]=this.info.limits[side],moving=r.moving[side];
      $(".zone",el).textContent=moving?"换位…":index===0?"原位":(index>0?"+":"")+index;
      for(const button of $$("[data-lever]",el)){
        const k=Number(button.dataset.lever);
        button.disabled=!free||this.parent.browsing||!!s.result||moving||(k<0&&index<=lo)||(k>0&&index>=hi);
        if(!k){
          button.textContent=black?"黑键":"白键";
          button.setAttribute("aria-pressed",String(black));
        }
      }
    }
    for(let i=0;i<10;i++){
      const n=r.mapping[i],btn=buttons[i],name=pitch(n);
      btn.classList.toggle("blackKey",name.includes("♯"));
      btn.disabled=this.parent.browsing||!!s.result||n==null||r.moving[Math.floor(i/5)];
      if(btn.dataset.pitch!==name){
        btn.dataset.pitch=name;
        btn.setAttribute("aria-label",name);
        $("span",btn).textContent=name;
      }
    }
    this.hint.textContent=free?"箭头移动手位，点白键或黑键切换。横线表示指下没有黑键。":
      "双臂换位 "+r.changes+" 次　·　实弹黑键 "+r.black+" 音"+(r.skipped?"　·　指法未覆盖 "+r.skipped+" 音，计入漏音":"　·　切到自由演奏可移动两手");
  }
}
