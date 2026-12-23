/* Re-render the recorded poses in the same Three.js scenes as the model room.
   This file is used only by the optional local movie export, never during play. */
import {Stage} from "./viewer.js";
import {readCase} from "./models.js";
import {mlPose,mlImages,mlShort,mlMethod,mlAction} from "./modelroom.js";

const green="#08775f",dark="#132f31",grey="#4f6768",rust="#ad4923",blue="#365f97";
const white="#ffffff",mint="#e4f5ed",paleBlue="#e9f0fa",ochre="#ff8a4c";
const enAct={lift:"Lift",hold:"Hold for 0.72 s",align:"Realign and grasp",inspect:"Rescan cup",reuse:"Use old position"};
const enMethod={no_jepa:"JEPA off",jepa:"JEPA only",raw:"RUA forward only",mixed:"Combined policy"};
const scripts={
  "shift-1":{
    title:["杯子滑动，旧照片还能信吗？","A shifted cup and two old wrist views"],
    start:["Flash 预选保住已有进度。两路在机械臂下爪前共享同一快照。","Flash chose to protect progress. Both paths start from the same pre-grasp snapshot."],
    jepa:["JEPA 预测 120 毫秒后的状态。最近 19 帧的误差峰值超过了阈值。","JEPA predicts the state 120 ms ahead. The peak error over 19 frames exceeds the limit."],
    vote:["只增加预测误差，倒序建议从沿用变成复测。两次建议开始分歧。","Adding the JEPA value flips the reverse vote from reuse to rescan. The two orders now disagree."],
    act:["正反序不一致，B 回到 JEPA 阈值，选择重新测量。","With no consensus, B falls back to the JEPA threshold and requests a fresh measurement."],
    end:["A 的杯子掉了，B 完成。这次起决定作用的是 JEPA 回退规则。","A loses the cup. B finishes because of the JEPA fallback."],
    rule:["JEPA 回退","JEPA fallback"]
  },
  "g1-6":{
    title:["夹具卡住，需要重抓吗？","A brief jam before G1 lifts"],
    start:["G1 复用家务预案。两指仍相距 114 毫米，杯子基本居中。","G1 reuses the household plan. The fingers are 114 mm apart and the cup is centered."],
    jepa:["手指 JEPA 在闭爪结束时超限。A 会直接重抓，B 还会问 Fast-RUA。","Finger JEPA flags the final grip. A repositions. B also consults Fast-RUA."],
    vote:["提供误差后，两个顺序都建议暂时保持夹紧。","With the prediction error, both orders select a brief hold."],
    act:["杯位和指距检查通过。B 再夹紧 0.72 秒，A 退回重新测量。","Geometry permits the hold. B squeezes for another 0.72 s while A pulls back and remeasures."],
    end:["两路都完成。B 节省 2.92 秒仿真时间，纯几何规则也会这样选。","Both succeed. B saves 2.92 simulated seconds. A geometry-only rule makes the same choice."],
    rule:["采纳 RUA","RUA accepted"]
  },
  "g1-3":{
    title:["模型同意，为什么仍要重抓？","When geometry vetoes both votes"],
    start:["这一次，杯子明显偏离两指。A 只采纳正序首选，B 还检查几何。","The jaws are off center. A follows the forward vote. B checks the geometry as well."],
    jepa:["同样是闭爪超限，单看这个数值不能分清卡住和抓偏。","Another closure alert. Error alone does not distinguish a jam from a misaligned grip."],
    vote:["Fast-RUA 两次都建议等夹紧。模型没有收到杯位偏差的数值。","Both votes prefer holding. The prompt does not supply a numeric cup offset."],
    act:["几何测量偏差 106.78 毫米，超过 42 毫米。B 拒绝建议并重抓。","The measured offset is 106.78 mm, above the 42 mm limit. B overrides RUA and regrips."],
    end:["A 夹空，B 完成。拒绝错误建议有时比接受建议更重要。","A grasps empty space. B succeeds by rejecting the recommendation."],
    rule:["几何否决","Geometry veto"]
  },
  "shift-447":{
    title:["两次同意，也会出错","When consensus fails"],
    start:["回到机械臂。换一个初态，让只看 JEPA 的 A 与联动的 B 对照。","A new starting state. Compare JEPA alone on A with the combined policy on B."],
    jepa:["预测再次超限，A 选择复测。","The prediction error again exceeds the limit. A chooses a fresh scan."],
    vote:["这次有无预测误差，两个顺序都选沿用旧杯位。","Both orders choose the old cup position, with or without the JEPA value."],
    act:["B 采纳一致的 Fast-RUA 建议，覆盖了 JEPA 的复测信号。","B accepts the matching Fast-RUA votes, overriding JEPA’s rescan signal."],
    end:["这次 A 成功，B 失败。24 局滑动测试里，仅 JEPA 比联动多完成一局。","A succeeds and B fails. In 24 shifted-cup trials, JEPA alone wins one more episode."],
    rule:["采纳 RUA","RUA accepted"]
  }
};

export class ModelFilm {
  constructor(){
    this.cv=document.createElement("canvas");this.cv.width=1600;this.cv.height=900;
    this.c=this.cv.getContext("2d",{alpha:false});
    this.host=document.getElementById("stage");
    this.count=Object.keys(scripts).length;
  }
  box(x,y,w,h,color,r=0,stroke=""){
    const c=this.c;
    c.beginPath();c.roundRect(x,y,w,h,r);c.fillStyle=color;c.fill();
    if(stroke){c.strokeStyle=stroke;c.lineWidth=1.5;c.stroke()}
  }
  label(s,x,y,size,weight=500,color=dark,align="left",max=1590){
    const c=this.c;
    c.font=weight+" "+size+'px "DejaVu Sans","Droid Sans Fallback",sans-serif';
    c.fillStyle=color;c.textBaseline="middle";c.textAlign=align;c.fillText(s,x,y,max);
  }
  async open(index,config,meta){
    this.index=index;
    const id=Object.keys(scripts)[index];
    this.id=id;
    this.guide=scripts[id];
    const data=this.data=await readCase(id,config);
    this.methods=[data.compare,"mixed"];
    this.paths=this.methods.map(k=>data.paths[data.methods[k].action]);
    this.limit=Math.max(...this.paths.map(x=>x.end));
    const hand=data.hand;
    if(this.v&&this.hand!==hand){this.v.dispose();this.v=null}
    this.hand=hand;
    if(!this.v){
      const v=this.v=new Stage(this.host,{snapshot:true});
      await v.open(data.info,hand?meta.kitchen.sha:meta.packs.home.sha);
      cancelAnimationFrame(v.raf);
      v.mark=v.path=false;
    }
    const pics=document.createElement("section");
    pics.innerHTML=mlImages(data);
    this.images=Array.from(pics.querySelectorAll("img"));
    await Promise.all(this.images.map(im=>im.decode()));
    this.views=[0,1].map(()=>{const a=document.createElement("canvas");a.width=510;a.height=367;return a});
    this.previous=[null,null];
    return {origin:data.frame,end:this.limit,hand,id};
  }
  lane(i,x,frame,phase){
    const d=this.data,v=this.v,c=this.c,raw=this.paths[i],mode=this.methods[i],color=i?green:blue;
    const f=Math.min(frame,raw.end);
    const s=f<=d.frame?d.prefix[f-d.prefix[0].f]:raw.tail[f-d.frame-1];
    const action=d.methods[mode].action,finished=f===raw.end;
    this.box(x,177,510,533,white,19,"#d8e3db");
    this.box(x+18,194,38,38,i?mint:paleBlue,11);
    this.label(i?"B":"A",x+37,214,21,700,color,"center");
    this.label(mlMethod(d,mode),x+70,213,24,700,dark,"left",246);
    this.label(enMethod[mode],x+492,213,16,520,color,"right",165);
    if(this.previous[i]!==f){
      this.previous[i]=f;
      v.draw(s,true);
      v.custom(...mlPose(this.hand,f));
      v.renderer.render(v.scene,v.camera);
      this.views[i].getContext("2d").drawImage(v.renderer.domElement,0,0,510,367);
    }
    c.drawImage(this.views[i],x,249);
    this.box(x+389,263,105,33,"#ffffffed",9);
    this.label((f/25).toFixed(2)+" s",x+441,281,17,650,dark,"center");
    const tag=finished?(raw.ok?"完成  ✓":"未完成"):(f===d.frame?"决定点":s.label);
    const tint=finished?(raw.ok?green:rust):"#142f32e6";
    this.box(x+15,561,161,40,tint,10);
    this.label(tag,x+95,582,19,600,white,"center",142);
    if(phase>=3){
      this.label(mlAction[action],x+20,648,25,720,color,"left",235);
      this.label(enAct[action],x+20,683,17,530,grey);
    }else{
      this.label("同一快照",x+20,649,23,650,grey);
      this.label("Shared snapshot",x+20,681,17,500,grey);
    }
    const readout=s.gap==null?"":(this.hand?"指距  ":"开度  ")+(1000*s.gap).toFixed(1)+" mm";
    this.label(finished?raw.headline:readout,x+490,651,20,600,finished?tint:grey,"right",225);
    this.label(finished?(raw.ok?"Success":"Failed"):"Frame "+f,x+490,682,16,550,grey,"right");
  }
  panel(phase){
    const d=this.data,e=d.evidence;
    this.box(1100,177,454,533,white,19,"#d8e3db");
    this.label("V4.1 Flash",1121,209,22,700);
    this.label(d.hand?"复用任务预案":"离线选择预案",1533,209,18,580,green,"right");
    this.label("protect_progress   /   "+(d.hand?"reused task plan":"offline plan"),1122,240,17,520,grey);
    this.box(1120,264,414,1,"#deebe4");
    if(phase===0){
      this.label("JEPA",1121,303,22,700);
      this.label("等待决策帧   /   Frame "+d.frame,1121,347,19,500,grey);
      this.box(1120,391,414,1,"#deebe4");
      this.label("Fast-RUA",1121,428,22,700);
      this.label("相同的两张图，两种输入",1121,475,19,500,grey);
      this.label("Same images, with and without JEPA",1121,508,17,530,grey);
      this.label("交换选项顺序，检查答案是否稳定",1121,561,19,500,grey);
      this.label("Reverse the menu to test consistency",1121,594,17,530,grey);
      this.box(1110,616,434,83,mint,12);
      this.label("A / B    共享物理状态",1128,643,21,630,green);
      this.label("Shared snapshot    "+d.start.slice(0,15),1128,678,16,550,grey);
      return;
    }
    const take=phase===1;
    if(take)this.box(1110,272,434,133,"#fff6e9",12);
    this.label(d.hand?"手指 JEPA":"状态 JEPA",1121,296,22,700);
    this.label((d.hand?e.ratio:e.peak).toFixed(3)+"×",1533,296,24,700,rust,"right");
    const series=d.hand?d.latent:d.latent.slice(-19);
    const top=Math.max(1.25,...series.map(x=>x.ratio)),c=this.c;
    const Py=v=>366-45*v/top;
    c.strokeStyle="#c07545";c.lineWidth=1.4;c.setLineDash([5,4]);c.beginPath();c.moveTo(1125,Py(1));c.lineTo(1486,Py(1));c.stroke();c.setLineDash([]);
    this.label("1×",1528,Py(1),15,550,rust,"right");
    c.lineWidth=3;c.lineJoin="round";c.strokeStyle=green;c.beginPath();
    series.forEach((r,i)=>c.lineTo(1125+360*i/(series.length-1),Py(r.ratio)));c.stroke();
    this.label(d.hand?"4 帧均值  /  4-frame mean at closure":"19 帧峰值封顶 6×  /  Capped peak over 19 frames",1122,389,16,520,grey,"left",412);
    this.box(1120,414,414,1,"#deebe4");
    if(phase===2)this.box(1110,421,434,186,mint,12);
    this.label("Fast-RUA",1121,447,22,700);
    this.label("模型实录   /   Recorded",1531,447,16,500,grey,"right");
    const p=["正序","倒序"];
    this.label("顺序",1284,488,16,500,grey,"center");
    this.label("隐藏误差",1381,488,16,500,grey,"center");
    this.label("加入误差",1485,488,16,500,grey,"center");
    for(let j=0;j<2;j++){
      c.imageSmoothingEnabled=false;
      c.drawImage(this.images[j],1120+j*65,499,61,61);
      c.imageSmoothingEnabled=true;
      const y=523+34*j,a=d.ballots.without[j].choice,b=d.ballots.with[j].choice;
      this.label(p[j],1284,y,17,550,grey,"center");
      this.label(phase>=2?mlShort[a]:"—",1381,y,19,600,dark,"center");
      if(a!==b&&phase>=2)this.box(1442,y-16,86,31,"#bce8d7",8);
      this.label(phase>=2?mlShort[b]:"—",1485,y,19,700,a!==b?green:dark,"center");
    }
    this.label("Input images",1183,588,14,510,grey,"center");
    this.label("Order",1284,588,14,510,grey,"center");
    this.label("Without",1381,588,14,510,grey,"center");
    this.label("With JEPA",1485,588,14,510,grey,"center");
    this.box(1110,616,434,83,phase>=3?mint:"#f5f6f2",12);
    this.label("B",1125,647,22,700,green);
    this.label(phase<3?"待决定":this.guide.rule[0],1162,647,21,650,green);
    this.label(phase<3?"Pending":this.guide.rule[1],1162,678,16,550,grey);
    this.label(phase<3?"…":mlAction[d.methods.mixed.action],1534,647,22,650,green,"right",188);
  }
  paint(frame,phase,speed,ratio){
    const d=this.data;
    this.box(0,0,1600,900,"#f4f7f3");
    this.box(0,0,1600,70,white);
    this.box(46,16,38,38,"#0c614e",11);
    for(const [j,shade] of ["#e0fff5","#a0e0ce","#74cdb1"].entries()){
      const c=this.c,y=25+8*j;c.beginPath();c.moveTo(54,y);c.lineTo(65,y+6);c.lineTo(76,y);c.strokeStyle=shade;c.lineWidth=3;c.stroke();
    }
    this.label("EasyEmbodied Lab",98,36,25,730);
    this.label("作者ZZH",388,36,18,520,grey);
    this.label("V4.1 Flash   /   JEPA   /   Fast-RUA",1554,36,19,650,green,"right");
    this.label("0"+(this.index+1)+" / 04",46,124,21,680,green);
    this.label(this.guide.title[0],165,121,34,720,dark,"left",524);
    this.label(this.guide.title[1],705,123,20,530,grey,"left",464);
    this.label((d.hand?"G1":"Panda")+"   /   "+this.id,1554,122,21,630,grey,"right");
    this.lane(0,46,frame,phase);
    this.lane(1,572,frame,phase);
    this.panel(phase);
    this.box(46,735,1508,129,dark,18);
    const [cn,en]=this.guide[["start","jepa","vote","act","end"][phase]];
    this.label(cn,76,777,28,650,white,"left",1290);
    this.label(en,76,824,20,530,"#c3ded5","left",1320);
    this.label(speed?speed+"×":"Ⅱ",1509,781,24,720,"#86dec8","right");
    this.label("仿真  /  SIM",1510,825,17,550,"#b3d5ca","right");
    this.box(48,880,1504,4,"#dbe6df",2);
    this.box(48,880,1504*ratio,4,green,2);
    return this.cv.toDataURL("image/jpeg",.96).split(",")[1];
  }
}
