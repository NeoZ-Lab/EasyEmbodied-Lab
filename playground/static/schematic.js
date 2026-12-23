import {mapKitchen} from "./counter.js";
import {drawFloor} from "./field.js";
// The light view draws the same server state, including poses and contacts.
// Screen conventions match the manual keys: forward is up on the worktable.
const INK="#263e43",GREEN="#168469",TEAL="#28af99",ORANGE="#e77a39",BLUE="#668c9b",BG="#e4ebe6";
const WHITE="#fafaf5";
const names=["C","C♯","D","D♯","E","F","F♯","G","G♯","A","A♯","B"];
const xy=(x,y)=>[x,y];
export class Schematic {
  constructor(host,info,{comparison=false}={}){
    this.host=host;this.info=info;this.lite=true;
    this.comparison=comparison;
    this.id=info.id;
    this.loc=new Map((info.bodies||[]).map((x,i)=>[x,7*(i-1)]));
    this.canvas=document.createElement("canvas");
    this.canvas.className="stageCanvas";
    this.canvas.style.cursor="default";
    this.canvas.setAttribute("role","img");
    this.canvas.setAttribute("aria-label",comparison?"模型对照俯视图":"实时仿真俯视图");
    this.ctx=this.canvas.getContext("2d");
    host.replaceChildren(this.canvas);
    this.trace=[];this.path=true;
    this.size=new ResizeObserver(()=>this.fit());
    this.localize=()=>this.render();
    document.addEventListener("lab-language",this.localize);
    this.size.observe(host);this.fit();
  }
  fit(){
    const dpi=Math.min(2,window.devicePixelRatio||1);
    this.w=this.host.clientWidth;this.h=this.host.clientHeight;
    this.canvas.width=this.w*dpi;this.canvas.height=this.h*dpi;
    this.ctx.setTransform(dpi,0,0,dpi,0,0);
    this.ctx.lineJoin=this.ctx.lineCap="round";
    this.render();
  }
  body(k){
    const i=this.loc.get(k);
    if(i==null||i<0)return [0,0,0];
    return this.state.pose.slice(i,i+3);
  }
  view(){}
  draw(s,reset=false){
    if(this.info.trail&&s.tip&&this.state?.f!==s.f){
      if(reset||s.f<this.state?.f)this.trace=[];
      this.trace.push(s.tip);
      if(this.trace.length>560)this.trace.shift();
    }
    this.state=s;this.render();
  }
  rect([x,y],w,h,bg,r=3){
    const c=this.ctx;
    c.fillStyle=bg;c.beginPath();
    if(c.roundRect)c.roundRect(x-w/2,y-h/2,w,h,r);else c.rect(x-w/2,y-h/2,w,h);
    c.fill();
  }
  line(pts,col,w=2,dash=[]){
    if(pts.length<2)return;
    const c=this.ctx;
    c.strokeStyle=col;c.lineWidth=w;c.setLineDash(dash);c.beginPath();c.moveTo(...pts[0]);
    for(let i=1;i<pts.length;i++)c.lineTo(...pts[i]);
    c.stroke();c.setLineDash([]);
  }
  dot([x,y],d,bg){
    const c=this.ctx;
    c.fillStyle=bg;c.beginPath();c.arc(x,y,d,0,Math.PI*2);c.fill();
  }
  text([x,y],t,size=12,fg=INK){
    const c=this.ctx;
    c.font="600 "+size+"px system-ui, sans-serif";
    c.textAlign="center";c.textBaseline="middle";c.fillStyle=fg;c.fillText(document.labText?.(t)??t,x,y);
  }
  render(){
    const c=this.ctx,w=this.w,h=this.h;
    if(!this.state||!w||!h)return;
    c.fillStyle=BG;c.fillRect(0,0,w,h);
    if(this.comparison){this.compareView(w,h);return}
    if(this.state.relay){c.save();c.translate(0,43);drawTeam(c,w,h-93,this.state,true);c.restore();return}
    if(this.state.kitchen){mapKitchen(c,w,h,this.state,true);return}
    if(this.state.hall){c.save();c.translate(0,51);drawFloor(c,w,h-108,this.state,true);c.restore();return}
    c.save();c.translate(w/2,h/2-2);
    if(this.id==="piano")this.instrument();
    else if(this.state.cart)this.trolley();
    else if(this.id==="go2"||this.id==="g1")this.route();
    else this.table();
    c.restore();
  }
  // Reserve the clock and stage badges outside the drawing. On a phone each
  // side can be just 140 px wide. Both lanes use the same world coordinates.
  compareView(w,h){
    const c=this.ctx,k=this.state.kitchen;
    const margin=w<255?29:43,room=Math.max(1,h-2*margin);
    const cup=k?k.cup:this.body("cup");
    c.save();
    if(k){c.fillStyle="#f6f7f2";c.fillRect(0,0,w,h)}
    const label="杯高 "+Math.round(cup[2]*100)+" cm";
    c.textAlign="left";c.textBaseline="middle";c.fillStyle=INK;
    c.font="600 "+(w<255?10:12)+"px system-ui, sans-serif";
    c.fillText(document.labText?.(label)??label,w<255?8:14,w<255?16:24,Math.max(1,w-77));
    c.translate(0,margin);
    c.beginPath();c.rect(0,0,w,room);c.clip();
    if(k)mapKitchen(c,w,room,this.state,false);
    else{
      c.translate(w/2,room/2);
      this.table(Math.min((w-6)/.90,room/.64));
    }
    c.restore();
  }
  tracks(P){
    const s=this.state;
    if(this.path)this.line(this.trace.map(P),"#249b91ad",2.2);
    if(s.ray){
      const pts=s.ray.slice(0,2).map(P);
      const col=s.ray[2]?ORANGE:TEAL;
      this.line(pts,col,2,[3,3]);this.dot(pts[1],4,col);
    }
  }
  trolley(){
    const s=this.state,c=this.ctx,r=s.cart;
    const u=Math.min((this.w-32)/5.55,(this.h-105)/3);
    const P=([x,y])=>[(x-2.03)*u,-y*u];
    this.rect([0,0],5.48*u,2.88*u,WHITE,10);
    for(const sign of [-1,1])this.line([P([-.44,sign*.54]),P([4.51,sign*.54])],"#b5cbc5",2,[7,6]);
    this.rect(P([r.goal,0]),1.018*u,.981*u,"#a8dfcd",1);
    this.text(P([r.goal,-.77]),"库位",11,GREEN);
    this.text(P([2.03,1.03]),r.front==null?"测距不可用":"车道测距　车心 "+r.front.toFixed(2)+" m",12,INK);
    if(r.front!=null)this.line([P([4.66,0]),P([r.front+.34,0])],ORANGE,1.6,[3,3]);
    this.rect(P([4.65,0]),.09*u,.19*u,INK);
    c.save();c.translate(...P(r.p));c.rotate(-r.yaw);
    this.rect([0,0],.682*u,.511*u,TEAL);
    this.rect([-.074*u,0],.36*u,.398*u,"#bc8962",1);
    this.rect([-.377*u,0],.052*u,.59*u,ORANGE);
    c.restore();
    this.tracks(P);
    ["left","right"].forEach((side,i)=>{
      const parts=["shoulder_pitch_link","elbow_link","wrist_roll_rubber_hand"].map(a=>P(this.body(side+"_"+a)));
      this.line(parts,BLUE,5);
      this.dot(parts.at(-1),5,r.contact[i]?ORANGE:INK);
    });
    c.save();c.translate(...P(s.tip));c.rotate(-s.yaw);
    this.rect([0,0],u*.25,u*.4,BLUE,6);
    this.dot([0,0],u*.118,INK);
    this.line([[.065*u,-.054*u],[.147*u,0],[.065*u,.054*u]],WHITE,2);
    c.restore();
  }
  route(){
    const s=this.state,c=this.ctx;
    const u=Math.min((this.w-37)/7.18,(this.h-113)/4.7);
    const P=([x,y])=>[(x-2.71)*u,-y*u];
    this.rect([0,0],7.14*u,4.57*u,WHITE,11);
    for(let i=-2;i<=2;i++)this.line([P([-.68,i]),P([6.08,i])],"#e6ece6",1);
    for(let i=0;i<=6;i++)this.line([P([i,-2.12]),P([i,2.12])],"#e6ece6",1);
    this.rect(P([0,0]),.7*u,1.02*u,"#dcf0eb");
    this.dot(P([5.58,0]),u*.35,"#94d5c2");this.dot(P([5.58,0]),u*.27,WHITE);
    this.text(P([5.58,-.57]),"终点",11,GREEN);
    if(s.gate){
      for(const name of ["middle","side"]){
        const p=this.body(name);
        if(p[2]<-.8)continue;
        this.rect(P(p),.49*u,1.43*u,ORANGE);
        for(let i=-2;i<3;i++)this.line([P([p[0]-.135,p[1]+.234*i-.069]),P([p[0]+.135,p[1]+.234*i+.069])],"#ffefda",2);
      }
    }
    if(this.id==="g1"){
      const a=this.body("plunger");
      this.rect(P(a),.14*u,.72*u,INK);
      this.dot(P(a),.084*u,s.press?TEAL:ORANGE);
      this.line([P(this.body("right_shoulder_pitch_link")),P(this.body("right_elbow_link")),P(this.body("right_wrist_roll_rubber_hand"))],BLUE,5);
    }
    if(s.mode!=="manual")this.line([P(s.tip),...s.route.map(P)],TEAL,1.7,[6,6]);
    this.tracks(P);
    c.save();
    c.translate(...P(s.tip));c.rotate(-s.yaw);
    if(this.id==="go2"){
      for(const side of [-1,1])for(const end of [-1,1])
        this.rect([end*.168*u,side*.174*u],.12*u,.11*u,INK);
      this.rect([0,0],u*.51,u*.27,BLUE,6);
    }else this.rect([0,0],u*.25,u*.4,BLUE,6);
    this.dot([0,0],u*.118,INK);
    this.line([[.065*u,-.054*u],[.147*u,0],[.065*u,.054*u]],WHITE,2);
    c.restore();
    this.text(P([2.74,1.99]),s.decision?(s.decision>0?"走左侧":"走右侧"):s.gate?"局部测距":"途中导航",11);
  }
  table(detailScale=0){
    const s=this.state,home=this.id==="home";
    const u=detailScale||Math.min((this.w-30)/1.29,(this.h-100)/.967);
    const P=detailScale?([x,y])=>[(.03-y)*u,(.508-x)*u]:([x,y])=>[-y*u,(.374-x)*u];
    this.rect([0,0],1.16*u,.943*u,"#d4b18a",12);
    this.rect([0,0],1.123*u,.911*u,"#f2dec1",10);
    const shift=this.body("cabinet_base"), door=this.body("door_block");
    const a=home?[.61,.10]:[.7+shift[0],-.23];
    this.rect(P(a),.46*u,.318*u,"#a1785a",6);
    this.rect(P(a),.413*u,.297*u,"#ead1ab",5);
    this.rect(P([door[0]+.06,door[1]]),.183*u,.035*u,GREEN);
    this.rect(P(door),.03*u,.064*u,ORANGE);
    if(home){
      const cup=this.body("cup"),tray=this.body("tray");
      this.rect(P(tray),u*.171,u*.159,"#fff8e6");
      this.dot(P([.39,-.217]),.084*u,"#b27d55");this.dot(P([.39,-.217]),.07*u,"#ffecc6");
      this.dot(P(cup),.037*u,GREEN);this.dot(P(cup),.026*u,"#c4e7db");
      if(!detailScale){
        this.text(P([.24,-.217]),"杯垫",11);
        this.text(P([.74,.292]),"杯高 "+Math.round(cup[2]*100)+" cm",11);
      }
    }else{
      const drawer=this.body("drawer_block"),sw=this.body("button_body");
      this.rect(P([.644,drawer[1]]),.255*u,.272*u,"#517587");
      this.rect(P([drawer[0]+.126,drawer[1]]),.217*u,.203*u,"#deecec");
      this.rect(P([drawer[0]+.132,drawer[1]]),.184*u,.17*u,"#c6ab8b");
      this.rect(P(drawer),.109*u,.033*u,GREEN);
      this.rect(P(sw),.13*u,.121*u,INK);
      this.dot(P(sw),.047*u,s.checks?.[2]?GREEN:ORANGE);
    }
    this.tracks(P);
    const chain=["link0","link2","link4","link6","hand"].map(k=>P(this.body(k)));
    if(!detailScale){
      this.line(chain,"#52686d76",.09*u);this.line(chain,WHITE,.068*u);
      chain.forEach(p=>{this.dot(p,.036*u,BLUE);this.dot(p,.023*u,WHITE)});
    }
    const tip=P(s.tip);
    if(detailScale){
      const palm=[tip[0],tip[1]+.06*u],side=((s.gap||0)/2+.019)*u;
      this.line([chain[3],palm],BLUE,.035*u);
      this.line([[palm[0]-side,palm[1]],[palm[0]+side,palm[1]]],INK,.021*u);
      this.dot(tip,.011*u,s.contact?ORANGE:INK);
    }else this.dot(tip,.024*u,s.contact?ORANGE:GREEN);
    for(const sign of [-1,1]){
      this.rect([tip[0]+sign*u*((s.gap||0)/2+.011),tip[1]+(detailScale?.014*u:0)],.019*u,(detailScale?.095:.067)*u,INK,2);
    }
    if(!detailScale)this.text(P([.031,-.273]),"夹爪高 "+Math.round(s.tip[2]*100)+" cm",11);
  }
  instrument(){
    const s=this.state,ids=s.registers?.mapping||this.info.music.notes;
    const lit=n=>s.registers?s.registers.active.includes(n):s.keys.includes(ids.indexOf(n));
    const white=Array.from({length:88},(_,i)=>21+i).filter(i=>!names[i%12].includes("♯"));
    const u=Math.min((this.w-34)/54,(this.h-104)/10),top=-3*u;
    this.rect([0,0],u*53.2,u*9.6,INK,9);
    white.forEach((note,i)=>{
      const x=(i-25.5)*u,j=ids.indexOf(note);
      const hit=lit(note);
      const col=j<5?TEAL:ORANGE;
      this.rect([x,top+3.55*u],u*.949,u*7,hit?col:WHITE,1.4);
      if(j>=0)this.dot([x,top+6*u],u*.234,hit?WHITE:col);
      if(white[i+1]===note+2){
        const k=ids.indexOf(note+1);
        this.rect([x+u*.5,top+1.83*u],u*.53,u*3.86,lit(note+1)?(k<5?TEAL:ORANGE):INK,1.5);
        if(k>=0)this.dot([x+.5*u,top+2.8*u],u*.17,k<5?TEAL:ORANGE);
      }
    });
    for(const j of [2,7]){
      const x=(s.registers?white.indexOf(j===2?52:76)-25.5+s.registers.current[j===2?0:1][0]+(s.registers.current[j===2?0:1][1]?.5:0):white.indexOf(ids[j])-25.5)*u;
      this.text([x,top-1.04*u],j===2?"左手":"右手",Math.min(12,1.23*u),WHITE);
    }
    const playing=s.registers?s.registers.active.map(n=>names[n%12]+(Math.floor(n/12)-1)).join("  "):s.keys.map(j=>this.info.music.keyNames[j]).join("   ");
    if(playing)this.text([0,top-2.79*u],playing,13,GREEN);
  }
  dispose(){document.removeEventListener("lab-language",this.localize);this.size.disconnect();this.canvas.remove()}
}

export function drawTeam(c,w,h,s,big=false){
  const r=s.relay,scale=Math.min(w/7.85,h/3.91), x=u=>w/2+(u-2.88)*scale, y=v=>h/2+(.84-v)*scale;
  const green="#168568",blue="#356eaa",ink="#274447",orange="#da7030";
  c.save();
  c.lineWidth=1.5;
  c.textBaseline="middle";c.textAlign="center";
  c.font="600 "+Math.min(big?15:13,Math.max(11,scale*.24))+"px system-ui,sans-serif";
  function rect(a,b,u,v,hue){c.fillStyle=hue;c.fillRect(x(a-u*.5),y(b+v*.5),u*scale,v*scale)}
  function word(str,a,b,hue=ink){c.fillStyle=hue;c.fillText(document.labText?.(str)??str,x(a),y(b))}
  function disc(a,b,rad,hue){c.fillStyle=hue;c.beginPath();c.arc(x(a),y(b),rad*scale,0,Math.PI*2);c.fill()}
  for(const [to,color] of [[r.dogGoal,green],[r.g1Goal,blue]]){
    rect(2.87,to[1],7.49,1.25,"#f4faf9");
    c.strokeStyle="#a4c3be";c.setLineDash([6,5]);
    c.beginPath();c.moveTo(x(-.38),y(to[1]));c.lineTo(x(to[0]),y(to[1]));c.stroke();c.setLineDash([]);
    disc(...to.slice(0,2),.365,color);disc(...to.slice(0,2),.312,"#d1e3de");
  }
  rect(r.treadle[0],r.treadle[1],1,.98,r.pad?"#77cbb3":"#c6ded3");
  rect(6.04,-.21,.21,.68,r.latched?green:orange);
  rect(r.gate,.84,.23,3.11,r.high?"#a5d7c3":r.opening?"#f3b178":orange);
  for(const v of [-.79,2.47])rect(r.gate,v,.27,.27,ink);
  word(r.latched?"锁定":r.high?"放行":"等候",r.gate,.84,r.high?green:ink);
  word(r.pad?"已踩下":"踏板",r.treadle[0],2.52);
  word(r.latched?"已按下":"按键",6,-.77);
  for(const [at,ang,tag,col] of [[r.go2,r.heading,"Go2",green],[r.g1,s.yaw,"G1",blue]]){
    c.save();c.translate(x(at[0]),y(at[1]));c.rotate(-(ang||0));c.scale(scale,scale);
    c.fillStyle=col;c.beginPath();c.moveTo(.45,0);c.lineTo(-.22,-.22);c.lineTo(-.16,0);c.lineTo(-.22,.22);c.closePath();c.fill();
    c.restore();
    word(tag,at[0],at[1]+(tag==="G1"?-.46:.46),col);
  }
  c.restore();
}
