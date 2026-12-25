/* Screen-space race bibs. Geometry stays independent of score and API identity. */
"use strict";
const NamePlates = (() => {
  function overlap(a,b,pad=0){
    return a.x<b.x+b.w+pad&&b.x<a.x+a.w+pad&&a.y<b.y+b.h+pad&&b.y<a.y+a.h+pad;
  }
  const clamp=(v,a,b)=>Math.max(a,Math.min(v,b));
  const rect=(x,y,w,h)=>({x,y,w,h});
  function anchors(r,frame,view,w,h) {
    const g1=r.robot==="g1";
    return r.names.map((name,i)=>{
      const p=frame[i+2],v=p[1]+(i-(r.names.length-1)/2)*r.course.pitch;
      const [x,y,depth]=G.project(view,[p[0],v,p[2]+(g1?.56:.12)],w,h);
      const foot=G.project(view,[p[0],v,0.],w,h);
      const radius=clamp((foot[1]-y)*(g1?.21:.71),7,w*.15);
      return {i,name,x,y,depth,body:rect(x-radius,y-3,radius*2,Math.max(12,foot[1]-y+3))};
    }).filter(p=>p.depth>0&&p.x>0&&p.x<w&&p.y>-30&&p.y<h-12);
  }
  function place(ctx,pts,w,h,style){
    const {size,top,bottom,obstacles,short,focus,compact,only,history}=style;
    const used=[...obstacles], tags=[];
    const height=Math.round(size*1.91);
    ctx.font="700 "+size+"px system-ui, sans-serif";
    const ordered=pts.filter(p=>!only||only.includes(p.i)).sort((a,b)=>b.i-a.i);
    for(const p of ordered){
      const hidden=obstacles.some(b=>overlap(b,rect(p.x-2,p.y,4,6)));
      if(hidden&&ordered.length>1)continue;
      const label=compact&&p.i!==focus?"":short(p.name);
      const width=label?Math.ceil(ctx.measureText(label).width)+height+size*1.55:height+4;
      const previous=history.get(p.i);
      let cost=Infinity,best=null;
      for(const sign of [-1,1]){
        for(let row=0;row<6;row++){
          const base=sign<0?p.y-10-height-row*(height+5):p.body.y+p.body.h+9+row*(height+5);
          const y=clamp(base,top,h-height-bottom);
          for(const slide of [0,-.43,.43,-.89,.89,-1.23,1.23]){
            const x=clamp(p.x+width*(slide-.5),5,w-width-5);
            const q=rect(x,y,width,height);
            if(used.some(b=>overlap(q,b,3)))continue;
            let score=Math.abs(y+height*.5-p.y)+Math.abs(x+width*.5-p.x)*.8+(sign===1?22:0);
            if(score>cost+40)continue;
            for(const target of pts)if(overlap(q,target.body,2))score+=target.i===p.i?150:70;
            if(previous&&row===previous.row&&slide===previous.slide&&sign===previous.sign)score-=36;
            if(score<cost){cost=score;best={...q,p,label,row,slide,sign};}
          }
        }
      }
      if(best){tags.push(best);used.push(best);history.set(p.i,best);}
    }
    return tags;
  }
  function paint(ctx,pts,w,h,options) {
    const style={size:12,top:9,bottom:10,focus:-1,obstacles:[],short:Words.short,history:new Map(),...options};
    const tags=place(ctx,pts,w,h,style), {size}=style;
    ctx.save();
    ctx.lineJoin="round";ctx.lineCap="round";
    for(const {x,y,w:width,h:height,p} of tags){
      const yy=clamp(p.y,style.top,h-style.bottom);
      const start=clamp(p.x,x+7,x+width-7),end=clamp(yy,y,y+height);
      ctx.beginPath();ctx.moveTo(start,end);ctx.lineTo(p.x,yy);
      ctx.lineWidth=3.5;ctx.strokeStyle="#ffffffd9";ctx.stroke();
      ctx.lineWidth=1.7;ctx.strokeStyle=Robots.hex(p.i);ctx.stroke();
      ctx.fillStyle=Robots.hex(p.i);ctx.beginPath();ctx.arc(p.x,yy,Math.max(2.5,size*.22),0,Math.PI*2);
      ctx.fill();ctx.lineWidth=1.2;ctx.strokeStyle="white";ctx.stroke();
    }
    ctx.textBaseline="middle";ctx.textAlign="center";
    for(const {x,y,w:width,h:height,p,label} of tags){
      const mark=label?height+3:width;
      ctx.beginPath();ctx.roundRect(x,y,width,height,5);
      ctx.fillStyle="#0b1b2bf0";ctx.fill();ctx.strokeStyle="#ffffffa0";ctx.lineWidth=.8;ctx.stroke();
      ctx.fillStyle=Robots.hex(p.i);ctx.beginPath();ctx.roundRect(x+1.3,y+1.3,mark-2.6,height-2.6,4);ctx.fill();
      ctx.font="800 "+size+"px system-ui, sans-serif";
      ctx.fillStyle="white";ctx.textAlign="center";
      ctx.fillText(String(p.i+1).padStart(2,"0"),x+mark*.5,y+height*.5);
      ctx.font="700 "+size+"px system-ui, sans-serif";ctx.textAlign="left";
      if(label)ctx.fillText(label,x+mark+size*.51,y+height*.5);
    }
    ctx.restore();
    return tags;
  }
  return {paint,anchors,rect};
})();
