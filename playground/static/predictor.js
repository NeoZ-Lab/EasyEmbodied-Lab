/* Browser implementation of playground.predict.Model. This is only the two
   small state predictors. The language and vision-language votes are records.
   A forecast takes three past observations and the issued set point, never
   the actual future sample. Reference vectors are used only for verification. */
function decodeLearnedLayers(source){
  const result=Object.create(null);
  for(const [key,{shape,data}] of Object.entries(source)){
    const bytes=Uint8Array.from(atob(data),c=>c.charCodeAt(0));
    const count=shape.reduce((a,b)=>a*b,1);
    if(count*4!==bytes.length)throw new Error("JEPA 权重长度错误");
    const view=new DataView(bytes.buffer);
    result[key]=Float32Array.from({length:count},(_,i)=>view.getFloat32(i*4,true));
  }
  return result;
}
function mlForecastModel(coefficients){
  const W=decodeLearnedLayers(coefficients);
  const norm=(x,k)=>{
    const mean=W[k+"_mean"],std=W[k+"_std"];
    if(mean.length!==x.length)throw new Error("JEPA 输入维度错误");
    return Float32Array.from(x,(v,i)=>Math.min(7,Math.max(-7,Math.fround(v-mean[i])/std[i])));
  };
  function linear(key,x){
    const w=W[key+".weight"],b=W[key+".bias"];
    if(x.length*b.length!==w.length)throw new Error("JEPA 权重维度错误");
    const arr=new Float32Array(b.length);
    for(let k=0;k<b.length;k++){
      let sum=0;
      for(let i=0,offset=k*x.length;i<x.length;i++)sum+=x[i]*w[offset+i];
      arr[k]=Math.fround(sum)+b[k];
    }
    return arr;
  }
  function net(name,x){
    const z=linear(name+".0",x);
    for(let j=0;j<z.length;j++)z[j]/=1+Math.exp(-Math.min(40,Math.max(-40,z[j])));
    return linear(name+".2",z);
  }
  function forecast(old,prev,last,u){
    const [a,b,c]=[old,prev,last].map(s=>net("online",norm(s,"x")));
    const d=net("pred",Float32Array.from([...c,...c.map((v,i)=>v-b[i]),...b.map((v,i)=>v-a[i]),...norm(u,"u")]));
    return c.map((v,i)=>v+d[i]);
  }
  return {forecast,encode:x=>net("target",norm(x,"x"))};
}

function recomputeJEPA(model,packets,hand){
  const rows=[],window=[];
  const byFrame=new Map(packets.map(s=>[s.f,s]));
  for(let tick=packets[0].f+5;tick<=packets.at(-1).f;tick++){
    const t=tick-3;
    const prediction=model.forecast(byFrame.get(t-2).x,byFrame.get(t-1).x,byFrame.get(t).x,byFrame.get(t+1).u);
    const encoding=model.encode(byFrame.get(tick).x);
    const rmse=Math.sqrt(encoding.reduce((s,v,i)=>s+(prediction[i]-v)**2,0)/encoding.length);
    window.push(rmse);
    if(window.length>4)window.shift();
    if(hand&&window.length<4)continue;
    const score=hand?window.reduce((a,b)=>a+b)/4:rmse;
    rows.push({f:tick,issued:t,observed:Array.from(encoding),predicted:Array.from(prediction),rmse,score});
  }
  return rows;
}

function verifyJEPA(model,samples,hand,reference,signal){
  const computed=recomputeJEPA(model,samples,hand);
  if(reference.length!==computed.length||!computed.length)throw new Error("JEPA 观测长度不符");
  let delta=0,point=0;
  for(let i=0;i<computed.length;i++){
    const r=computed[i],b=reference[i];
    if(r.f!==b.f||r.issued!==b.issued||!(b.threshold>0))throw new Error("JEPA 时间未对齐");
    r.threshold=b.threshold;
    r.ratio=r.score/r.threshold;
    delta=Math.max(delta,Math.abs(r.score-b.score),Math.abs(r.rmse-b.rmse));
    for(const k of ["predicted","observed"]){
      if(b[k].length!==r[k].length)throw new Error("JEPA 观测维度错误");
      for(let j=0;j<r[k].length;j++)point=Math.max(point,Math.abs(b[k][j]-r[k][j]));
    }
  }
  const metric=hand?computed.at(-1).ratio:Math.min(6,Math.max(...computed.slice(-19).map(r=>r.ratio)));
  // Scalar in the saved record is rounded (3 digits for the arm, 5 for the hand).
  if(!(point<.00015&&delta<.00015&&Math.abs(metric-signal)<.00055)||
    ((hand?metric:Math.round(metric*1000)/1000)>1)!==(signal>1))throw new Error("JEPA 复算与实录不符");
  return {computed,metric,delta,point};
}
export {mlForecastModel,recomputeJEPA,verifyJEPA};
