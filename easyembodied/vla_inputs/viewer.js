"use strict";
const byId=id=>document.getElementById(id);
const data=JSON.parse(byId("records").textContent);
const params=new URLSearchParams(location.search);
let zh=(params.get("lang")||"").startsWith("zh");
const tr=(en,cn)=>zh?cn:en;
const text=value=>Array.isArray(value)?tr(...value):String(value);
const fmt=x=>x.toFixed(4);
const names={libero_spatial:"Spatial",libero_object:"Object",libero_goal:"Goal",libero_10:"LIBERO-10"};
const axes=["X","Y","Z",["Rotation X","旋转 X"],["Rotation Y","旋转 Y"],["Rotation Z","旋转 Z"],["Gripper","夹爪"]];
const starts=[...new Set(data.shots.map(s=>s.case))];
let start=starts.includes(params.get("case"))?params.get("case"):starts[0];
let tick=Number(params.get("t"));
let variant=data.variants.includes(params.get("v"))?params.get("v"):"swap_text";
let axis=Number(params.get("axis"))-1;
if(!Number.isInteger(axis)||axis<0||axis>6)axis=0;
let step=Number(params.get("step"));
if(!Number.isInteger(step)||step<1||step>50)step=1;
let current;
function options(id,rows,value){
  const el=byId(id);
  el.replaceChildren(...rows.map(([key,label])=>new Option(text(label),String(key))));
  el.value=String(value);
}
function table(node,cols,rows){
  const table=document.createElement("table");
  const head=table.createTHead().insertRow();
  for(const label of cols){
    const el=document.createElement("th");
    el.scope="col";el.textContent=text(label);head.append(el);
  }
  const body=table.createTBody();
  for(const dataRow of rows){
    const row=body.insertRow();
    for(const value of dataRow)row.insertCell().textContent=text(value);
  }
  node.replaceChildren(table);
}
function tables(){
  byId("tables").replaceChildren();
  for(const card of data.cards){
    const panel=document.createElement("article");
    for(const [tag,key] of [["h2","title"],["p","note"],["div","rows"],["p","caption"]]){
      const el=document.createElement(tag);
      if(key==="rows"){el.className="scroll";table(el,card.columns,card.rows);}
      else el.textContent=text(card[key]);
      panel.append(el);
    }
    byId("tables").append(panel);
  }
}
function statistics(){
  const a=current.commands.replay,b=current.commands[variant];
  const values=data.bands.map(([from,to],i)=>{
    let total=0,arm=0,flip=0;
    for(let j=from;j<to;j++){
      for(let k=0;k<7;k++){
        const error=Math.abs(a[j][k]-b[j][k]);
        total+=error;
        if(k<6)arm+=error;
      }
      if((a[j][6]>0)!==(b[j][6]>0))flip++;
    }
    const n=to-from;
    return [data.windows[i],fmt(total/(n*7)),fmt(arm/(n*6)),(100*flip/n).toFixed(1)+"%"];
  });
  table(byId("windows"),[["Window","范围"],["7D MAE","七维 MAE"],["Arm MAE","机械臂 MAE"],["Flip","翻转"]],values);
}
function plot(){
  const canvas=byId("plot"),ctx=canvas.getContext("2d");
  const w=canvas.clientWidth,h=canvas.clientHeight,dpr=Math.min(devicePixelRatio||1,2);
  if(!w||!h)return;
  canvas.width=w*dpr;canvas.height=h*dpr;ctx.scale(dpr,dpr);
  const a=current.commands.replay.map(row=>row[axis]),b=current.commands[variant].map(row=>row[axis]);
  const max=Math.max(.02,...a,...b),min=Math.min(-.02,...a,...b),span=max-min;
  const x=i=>43+(w-56)*i/49,y=v=>13+(h-38)*(max-v)/span;
  ctx.fillStyle="#e3f2eb";ctx.fillRect(x(0),y(max),x(9.5)-x(0),y(min)-y(max));
  ctx.font="12px system-ui";ctx.fillStyle="#4e6669";ctx.textAlign="right";ctx.textBaseline="middle";
  for(let n=0;n<=4;n++){
    const v=min+span*n/4;
    ctx.strokeStyle="#d8e0d8";ctx.lineWidth=1;
    ctx.beginPath();ctx.moveTo(x(0),y(v));ctx.lineTo(x(49),y(v));ctx.stroke();
    ctx.fillText(v.toFixed(2),38,y(v));
  }
  ctx.textAlign="center";
  for(const n of [1,10,20,30,40,50])ctx.fillText(n,x(n-1),h-9);
  ctx.strokeStyle="#607173";
  ctx.beginPath();ctx.moveTo(x(step-1),y(max));ctx.lineTo(x(step-1),y(min));ctx.stroke();
  for(const [values,color,dash] of [[a,"#006857",[]],[b,"#4754ae",[6,4]]]){
    ctx.strokeStyle=color;ctx.fillStyle=color;ctx.lineWidth=2.2;ctx.setLineDash(dash);ctx.beginPath();
    values.forEach((v,i)=>ctx.lineTo(x(i),y(v)));ctx.stroke();
    ctx.beginPath();ctx.arc(x(step-1),y(values[step-1]),3.6,0,2*Math.PI);ctx.fill();
  }
  const left=fmt(a[step-1]),right=fmt(b[step-1]),diff=fmt(Math.abs(a[step-1]-b[step-1]));
  byId("current").textContent=tr("Step "+step,"第 "+step+" 步");
  byId("step").value=String(step);
  const line=text(axes[axis])+"  ·  "+tr("original\u00a0","原始\u00a0")+left+"   ·  "+tr("comparison\u00a0","对照\u00a0")+right+"   ·  |Δ|\u00a0"+diff;
  byId("point").textContent=line;
  canvas.setAttribute("aria-label",byId("current").textContent+" · "+line);
}
function show(){
  byId("original").checked=false;
  const visible=data.shots.filter(s=>s.case===start);
  current=visible.find(s=>s.tick===tick)||visible[0];tick=current.tick;
  options("tick",visible.map(s=>[s.tick,s.tick+" · "+(s.tick/20).toFixed(1)+" s"]),tick);
  const masked=[];
  ["front","wrist"].forEach((key,i)=>{
    const img=byId(key),black=variant===key+"_black"||variant==="both_black";
    const label=i===0?tr("Front","前视"):tr("Wrist","腕视");
    img.src="data:image/png;base64,"+current.png[i];
    img.classList.toggle("off",black);img.alt=label;
    if(black)masked.push(label);
  });
  byId("peek").hidden=!masked.length;
  byId("mask").textContent=masked.length?
    masked.join(" + ")+tr(" · black RGB, camera retained"," · RGB 全零，保留相机位置"):
    tr("Both RGB views unchanged","两路相机均保留原图");
  byId("baseText").textContent=current.prompts.replay;
  byId("altText").lang=zh?"zh-CN":"en";
  byId("altText").textContent=variant==="no_text"?tr("Empty · one newline token","空文本 · 仍保留换行标记"):
    variant==="swap_text"?current.prompts[variant]:tr("Same instruction","与原指令相同");
  if(variant==="swap_text")byId("altText").lang="en";
  byId("noise").textContent=tr("Noise seed ","噪声种子 ")+current.seeds.replay+" → "+current.seeds[variant];
  statistics();plot();
}
function render(){
  document.documentElement.lang=zh?"zh-CN":"en";
  document.title=tr("SmolVLA · Input study","SmolVLA · 输入消融");
  byId("lang").textContent=zh?"English":"中文";
  document.querySelectorAll("[data-t]").forEach(el=>el.textContent=text(el.dataset.t.split("|")));
  options("case",starts.map(key=>{
    const s=data.shots.find(row=>row.case===key);
    return [key,names[s.suite]+tr(" · row "," · 初态 ")+s.reset];
  }),start);
  options("variant",data.variants.map(v=>[v,data.labels[v]]),variant);
  options("axis",axes.map((label,i)=>[i,(i+1)+" · "+text(label)]),axis);
  byId("hash").textContent="SHA-256  "+data.hash;
  tables();show();
}
byId("original").onchange=e=>{
  for(const key of ["front","wrist"]){
    const covered=variant==="both_black"||variant===key+"_black";
    byId(key).classList.toggle("off",covered&&!e.target.checked);
  }
};
byId("lang").onclick=()=>{zh=!zh;render();};
byId("case").onchange=e=>{start=e.target.value;show();};
byId("tick").onchange=e=>{tick=Number(e.target.value);show();};
byId("variant").onchange=e=>{variant=e.target.value;show();};
byId("axis").onchange=e=>{axis=Number(e.target.value);plot();};
byId("step").oninput=e=>{step=Number(e.target.value);plot();};
byId("plot").onclick=e=>{
  const box=byId("plot").getBoundingClientRect();
  step=1+Math.min(49,Math.max(0,Math.round((e.clientX-box.left-43)*49/(box.width-56))));plot();
};
window.addEventListener("resize",plot);
render();
