"use strict";
const byId=id=>document.getElementById(id);
const data=JSON.parse(byId("records").textContent);
const query=new URLSearchParams(location.search);
let zh=(query.get("lang")||"").startsWith("zh");
const tr=(en,cn)=>zh?cn:en;
const text=x=>Array.isArray(x)?tr(...x):String(x);
const fmt=x=>x.toFixed(4);
const sec=x=>(x/1000).toFixed(2)+" s";
const suites={libero_spatial:"Spatial",libero_object:"Object",libero_goal:"Goal",libero_10:"LIBERO-10"};
const masks={none:["Both views unchanged","保留两路原图"],front:["Front camera masked","遮住前视相机"],wrist:["Wrist camera masked","遮住腕部相机"],both:["Both cameras masked","遮住两台相机"]};
const axes=["X","Y","Z",["Rotation X","旋转 X"],["Rotation Y","旋转 Y"],["Rotation Z","旋转 Z"],["Gripper","夹爪"]];
const bands={first:["First","首步"],tenth:["10th only","仅第 10 步"],prefix10:["First 10","前 10 步"],full50:["All 50","全 50 步"]};
let frame=query.has("frame")?Number(query.get("frame")):1;
if(!Number.isInteger(frame)||frame<0||frame>=data.frames.length)frame=1;
let mask="wrist",axis=6,step=1,result=null,busy=false,error="",started=0;
const current=()=>data.frames[frame];
function options(id,rows,value){
  const el=byId(id);
  el.replaceChildren(...rows.map(([key,label])=>new Option(text(label),String(key))));
  el.value=String(value);
}
function state(){
  byId("counter").textContent=byId("prompt").value.length+" / 160";
  const prompt=byId("prompt").value.trim();
  const words=!prompt?tr("Empty text","空指令"):prompt===current().instruction?tr("Original text","原指令"):tr("New text","新指令");
  byId("change").textContent=text(masks[mask])+" + "+words;
  byId("seed").textContent=tr("CPU noise seed ","CPU 噪声种子 ")+current().seed+" · "+tr("shared by A and B","A、B 共用");
  byId("intro").hidden=Boolean(result);byId("result").hidden=!result;
  byId("inputs").disabled=busy;byId("runNow").disabled=busy;
  byId("combined").hidden=mask==="none"||prompt===current().instruction;
  byId("intro").classList.toggle("busy",busy);
  byId("status").classList.toggle("error",Boolean(error));
  byId("badge").textContent=busy?tr("Running on CPU…","CPU 推理中…"):tr("Waiting for a prediction","等待推理");
  if(busy){
    byId("status").textContent=tr("Running locally · ","正在本地计算 · ")+sec(performance.now()-started)+tr(" · First use loads the model."," · 首次使用需要加载模型。");
  }else if(error){
    byId("status").textContent=error==="text"?
      tr("Use a single line of plain text, at most 160 characters, with simple punctuation.","请输入 160 字符以内的单行纯文本，使用常见标点。"):
      tr("Local inference unavailable. Check the CPU service and try again.","本地推理暂不可用。请检查 CPU 服务后重试。");
  }else{
    byId("status").textContent=result?tr("Two fresh CPU predictions complete.","两次 CPU 推理已完成。"):
      tr("One line of text. The checkpoint reads at most 48 tokens.","请使用单行文字。模型最多读取 48 个词元。");
  }
  byId("upperStatus").textContent=busy||error?byId("status").textContent:"";
  byId("upperStatus").classList.toggle("error",Boolean(error));
}
function invalidate(){
  result=null;error="";step=1;state();
}
function frameView(){
  const row=current();
  options("case",data.frames.filter(x=>x.tick===0).map(x=>[x.case,suites[x.suite]+tr(" · row "," · 初态 ")+x.reset]),row.case);
  options("tick",data.frames.filter(x=>x.case===row.case).map(x=>[x.frame,x.tick+" · "+(x.tick/20).toFixed(1)+" s"]),frame);
  options("mask",Object.entries(masks),mask);
  options("axis",axes.map((x,i)=>[i,(i+1)+" · "+text(x)]),axis);
  ["front","wrist"].forEach((id,i)=>{
    byId(id).src="data:image/png;base64,"+row.images[i];
    byId(id).alt=i===0?tr("Original front view","原始前视图"):tr("Original wrist view","原始腕视图");
  });
  byId("original").textContent=row.instruction;
  byId("stateValues").replaceChildren(...row.state.map((v,i)=>{
    const box=document.createElement("div"),label=document.createElement("small");
    label.textContent=tr("State ","状态 ")+(i+1);box.append(label,fmt(v));return box;
  }));
}
function plot(){
  if(!result)return;
  const canvas=byId("plot"),ctx=canvas.getContext("2d");
  const w=canvas.clientWidth,h=canvas.clientHeight,dpr=Math.min(devicePixelRatio||1,2);
  if(!w||!h)return;
  canvas.width=w*dpr;canvas.height=h*dpr;ctx.scale(dpr,dpr);
  const a=result.a.actions.map(row=>row[axis]),b=result.b.actions.map(row=>row[axis]);
  const max=Math.max(.02,...a,...b),min=Math.min(-.02,...a,...b),span=max-min;
  const x=i=>43+(w-56)*i/49,y=v=>13+(h-38)*(max-v)/span;
  ctx.fillStyle="#e3f2eb";ctx.fillRect(x(0),y(max),x(9.5)-x(0),y(min)-y(max));
  ctx.font="12px system-ui";ctx.fillStyle="#496466";ctx.textAlign="right";ctx.textBaseline="middle";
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
  byId("current").textContent=tr("Step "+step,"第 "+step+" 步");
  byId("step").value=String(step);
  const line=text(axes[axis])+"  ·  A "+fmt(a[step-1])+"   ·  B "+fmt(b[step-1])+"   ·  |Δ| "+fmt(Math.abs(a[step-1]-b[step-1]));
  byId("values").textContent=line;
  canvas.setAttribute("aria-label",byId("current").textContent+" · "+line);
}
function results(){
  const r=result,p=r.metrics.prefix10;
  byId("mae").textContent=fmt(p.mae);
  byId("flip").textContent=p.flips+" / "+p.count;
  byId("elapsed").textContent=sec(r.elapsed_ms);
  const table=document.createElement("table");
  const header=table.createTHead().insertRow();
  for(const title of [["Window","范围"],["7D MAE","七维 MAE"],["Arm MAE","机械臂 MAE"],["Flip rate","变号比例"]]){
    const th=document.createElement("th");th.scope="col";th.textContent=text(title);header.append(th);
  }
  const body=table.createTBody();
  for(const [key,label] of Object.entries(bands)){
    const value=r.metrics[key],row=body.insertRow();
    for(const cell of [text(label),fmt(value.mae),fmt(value.arm_mae),(100*value.flip).toFixed(1)+"%"])row.insertCell().textContent=cell;
  }
  byId("table").replaceChildren(table);
  byId("timing").textContent=(r.load_ms>0?tr("Model setup ","首次加载 ")+sec(r.load_ms):tr("Model already loaded","沿用已加载的模型"))+
    tr(" · generation A "," · A 生成 ")+sec(r.a.generate_ms)+" · B "+sec(r.b.generate_ms);
  byId("tokens").textContent=tr("CPU noise seed ","CPU 噪声种子 ")+r.seed+tr(" · tokens A "," · A 词元数 ")+r.a.tokens+" · B "+r.b.tokens;
  const capped=Math.max(r.a.tokens,r.b.tokens)===48;
  byId("caution").textContent=capped?tr("The input reached 48 tokens. The end may be truncated.","输入达到 48 个词元，上限之后的内容可能被截断。"):
    r.b.instruction===""?tr("An empty string keeps one newline token.","空字符串仍保留一个换行标记。"):
    r.a.token_sha256===r.b.token_sha256?tr("The model received identical text tokens.","两组文本词元完全相同。"):tr("The model received different text tokens.","两组文本词元不同。");
  const details=byId("details");details.replaceChildren();
  for(const item of [r.case+" · t="+r.tick,r.model+" · "+r.revision,"torch "+r.torch+" · "+r.threads+tr(" CPU threads"," 个 CPU 线程"),
    "B · "+text(masks[r.b.mask])+" · "+(r.b.instruction||"∅"),"Noise SHA-256 · "+r.noise_sha256,
    "RGB 1 · "+r.image_sha256[0],"RGB 2 · "+r.image_sha256[1]]){
    const node=document.createElement("code");node.textContent=item;details.append(node);
  }
  plot();
}
function render(){
  document.documentElement.lang=zh?"zh-CN":"en";document.title=tr("SmolVLA · CPU predictions","SmolVLA · CPU 实时推理");
  byId("lang").textContent=zh?"English":"中文";
  document.querySelectorAll("[data-t]").forEach(el=>el.textContent=text(el.dataset.t.split("|")));
  byId("source").textContent="LIBERO · SHA-256  "+data.panel;
  frameView();state();if(result)results();
}
function changeFrame(value){
  const keep=byId("prompt").value===current().instruction;
  frame=value;if(keep)byId("prompt").value=current().instruction;
  frameView();invalidate();
}
async function run(){
  if(busy)return;
  busy=true;started=performance.now();invalidate();
  const request={frame,mask,instruction:byId("prompt").value};
  const timer=setInterval(state,500),abort=new AbortController(),end=setTimeout(()=>abort.abort(),180000);
  try{
    const response=await fetch("/api/vla",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(request),
      credentials:"omit",cache:"no-store",redirect:"error",signal:abort.signal});
    if(!response.ok){error=response.status===400?"text":"service";return;}
    const body=await response.json(),r=body.result||body;
    if(r.scope!=="live_cpu_open_loop"||r.frame!==frame||r.panel_sha256!==data.panel||r.b.mask!==mask)throw Error();
    result=r;
  }catch{error="service";}
  finally{
    clearInterval(timer);clearTimeout(end);busy=false;state();
    if(result){results();if(innerWidth<=930)byId("result").scrollIntoView({block:"start"});}
  }
}
byId("lang").onclick=()=>{zh=!zh;render();};
byId("case").onchange=e=>changeFrame(data.frames.find(x=>x.case===e.target.value&&x.tick===current().tick).frame);
byId("tick").onchange=e=>changeFrame(Number(e.target.value));
byId("mask").onchange=e=>{mask=e.target.value;invalidate();};
function editText(){
  mask="none";byId("mask").value=mask;invalidate();
}
byId("prompt").oninput=editText;
byId("restore").onclick=()=>{byId("prompt").value=current().instruction;invalidate();};
byId("swap").onclick=()=>{byId("prompt").value=data.frames[(frame+6)%24].instruction;editText();};
byId("clear").onclick=()=>{byId("prompt").value="";editText();};
byId("run").onclick=run;byId("runNow").onclick=run;
byId("axis").onchange=e=>{axis=Number(e.target.value);plot();};
byId("step").oninput=e=>{step=Number(e.target.value);plot();};
byId("plot").onclick=e=>{
  const box=byId("plot").getBoundingClientRect();
  step=1+Math.min(49,Math.max(0,Math.round((e.clientX-box.left-43)*49/(box.width-56))));plot();
};
window.addEventListener("resize",plot);
byId("prompt").value=current().instruction;render();
