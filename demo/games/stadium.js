/* The two five-course cups. Every moving gate uses the measured lift from the simulation. */
"use strict";
const Stadium = (() => {
  const {at,move,rx,ry,rz,mul,project}=G;
  const dark=0x18354b, white=0xf8faf8, orange=0xff7236, gold=0xffbf3e, mint=0x40e8ad;
  const themes={
    surf:[0x0fa9b6,0x007db6,0xfcb350,0xdef5f4,0x54a789],
    canyon:[0x42a9ae,0xb65331,0xff963e,0xffead0,0xd37b4c],
    signal:[0x117fb7,0x5840bd,0xf84884,0xe6e7fa,0x7174a9],
    locks:[0x168e89,0x076c76,0xf19e1e,0xd4ece4,0x42776b],
    skyway:[0x127793,0x036e82,0xff9235,0xc8d5d9,0x4c7066],
    vortex:[0x09516f,0x512957,0xe54634,0xcdced3,0x53586e],
    cipher:[0x19516f,0x124973,0x00cec3,0xb6cddc,0x39506a],
    freight:[0x1b7074,0x284852,0xe68a27,0xc7ccca,0x896848],
    summit:[0x0e6896,0x144778,0xf86835,0xc2d7dd,0x4b7583],
    final:[0x149ec5,0x075aaa,0xff642d,0xe7f3fa,0x5f9f92]
  };
  const {handed,active}=CourseWorks;
  const lane = (r,i)=>(i-(r.names.length-1)/2)*r.course.pitch;
  function interpolate(f,g,s){
    if(Array.isArray(f)) return f.map((x,i)=>interpolate(x,g[i],s));
    return f+s*(g-f);
  }
  function frameAt(r,t) {
    const frames=r.frames;
    let lo=0,hi=frames.length-1;
    while(hi-lo>1){const mid=(lo+hi)>>1;if(frames[mid][0]<=t)lo=mid;else hi=mid;}
    const a=frames[lo], b=frames[hi];
    const s=Math.min(1,Math.max(0,(t-a[0])/(b[0]-a[0]||1)));
    // Checkpoint restores are discontinuities. Do not interpolate across the pool.
    const out=[t,interpolate(a[1],b[1],s)];
    for(let i=2;i<a.length;i++){
      const p=a[i],q=b[i];
      if(Math.hypot(q[0]-p[0],q[1]-p[1])>.35){out.push(s<1?p:q);continue;}
      const dot=p[3]*q[3]+p[4]*q[4]+p[5]*q[5]+p[6]*q[6];
      out.push(p.map((x,k)=>x+((k>=3&&k<7&&dot<0?-q[k]:q[k])-x)*s));
    }
    return out;
  }
  function landscape(g,r) {
    const course=r.course, len=course.length, width=r.names.length*course.pitch, half=width/2;
    const [water,trim,accent,floor]=themes[course.key];
    const mesh=g.add.bind(g);
    const box=(x,y,z,w,d,h,c,fx=0)=>mesh("cube",at(x,y,z),w,d,h,c,fx);
    const post=(x,y,h,c)=>mesh("tube",at(x,y,h/2),.095,.095,h,c);
    const sign=(x,y,z,style)=>{
      const t=at(x,y,z);
      for (let n=0;n<3;n++) mesh("cube",rz(move(t,-n*.15),-.24),.086,.36,.012,style,1);
    };
    mesh("sea",at(len/2,0,-.48),160,160,1,water,2);
    Coast.shore(g,r,themes[course.key]);
    for(const s of [-1,1]){
      // Buoys, pennants and trackside pit gantries.
      for(let k=-1;k<=len+1;k+=1.08){
        const y=s*(half+.68);
        mesh("ball",at(k,y,-.414),.21,.21,.246,Math.floor(k)%2?white:accent);
      }
      for(let k=-1.4;k<len+2;k+=3.65){
        const y=s*(half+1.21);
        box(k,y,-.33,.78,.63,.55,trim);
        box(k,y,-.076,.81,.67,.10,white);
        post(k,y,2.32,white);
        mesh("round",at(k,y,1.6),.076,.10,1.47,trim);
        box(k+.33,y,2.07,.70,.049,.457,accent);
        for(let j=0;j<3;j++)mesh("cube",ry(at(k+.17+j*.132,y,2.07),.34),.063,.053,.252,white);
      }
    }
    r.names.forEach((_,i)=>{
      const y=lane(r,i), c=Robots.paints[i], w=course.width;
      CourseWorks.deck(g,course,y,floor,trim,c);
      box(-.72,y,.007,1.14,w-.40,.008,c);
      box(0,y,.013,.115,w-.14,.017,white);
      box(len,y,.012,.49,w-.16,.017,dark,3);
      box(len+.82,y,.006,1.08,w-.35,.006,trim);
      for(const x of [1.22,len-1.03]) for(const sign of [-1,1]){
        mesh("cube",rz(at(x,y+.13*sign,.016),-sign*.72),.39,.068,.013,c);
      }
      sign(-.37,y,.021,white);
      for(const stage of course.stages){
        const x=stage.x;
        if(stage.kind==="finish") continue;
        if(active(stage))CourseWorks.frame(g,stage,y,r);
        if(stage.kind==="wave") {
          box(x,y,.011,.54,w-.04,.018,trim);
          for(let k=-5;k<=5;k++) box(x,y+k*.24,.024,.28,.046,.008,white);
        } else if(stage.kind==="fork"){
          const root=at(x,y+stage.side,.405);
          mesh("round",root,.86,.58,.81,accent);
          mesh("round",move(root,0,0,.288),.866,.59,.14,white);
          mesh("round",move(root,0,0,-.28),.866,.59,.098,trim);
          mesh("round",move(root,0,0,.401),.651,.39,.034,dark);
          for(const t of stage.targets) for(let k=-1;k<=1;k++)
            box(x+k*.45,y+t[1],.011,.28,.08,.01,trim);
        } else if(stage.kind==="gate") {
          const pad=stage.targets[0];
          mesh("round",at(pad[0],y+pad[1],.021),1.004,.973,.044,0x17ac84);
          mesh("disc",at(pad[0],y+pad[1],.05),.72,.72,.012,white);
          mesh("disc",at(pad[0],y+pad[1],.056),.59,.59,.012,0x15bf8e);
          for(const a of [0,Math.PI/2])mesh("cube",rz(at(pad[0],y+pad[1],.063),a),.38,.083,.016,white);
        }
        if(handed(stage)||stage.kind==="gate"){
          for(const s of [-1,1]){
            const edge=y+s*(w/2+.016);
            box(x+.13,edge,1.51,.21,.146,3.02,dark);
            box(x+.13,edge,.16,.38,.21,.32,trim);
            for(const z of [.41,1.91,2.86])box(x+.13,edge,z,.225,.153,.116,accent);
          }
          box(x+.14,y,2.97,.25,w+.142,.14,trim);
          box(x+.005,y,2.98,.026,.8,.056,white);
        }
      }
    });
    for(const s of [-1,1]){
      box(len,s*half,1.38,.30,.24,2.76,dark);
      box(len,s*half,1.8,.33,.26,1.27,accent);
      for(const z of [1.3,1.48,1.66])box(len,s*half,z,.35,.28,.072,white);
    }
  }
  function finishBanner(g,r){
    const len=r.course.length,width=r.names.length*r.course.pitch,half=width/2;
    const accent=themes[r.course.key][2];
    const box=(x,y,z,w,d,h,c,fx=0)=>g.add("cube",at(x,y,z),w,d,h,c,fx);
    // Segmented finish banner with small raised block letters facing the start.
    box(len,0,2.76,.23,width+.25,.54,dark);
    for(let y=-half+.11;y<half;y+=.25){
      box(len-.12,y,2.76+.12*(Math.floor((y+half)*4)%2?1:-1),.028,.245,.24,white);
    }
    box(len-.15,0,2.76,.05,Math.min(3.2,width),.58,accent);
    const letters=[["111","100","110","100","100"],["111","010","010","010","111"],
      ["1001","1101","1111","1011","1001"],["111","010","010","010","111"],
      ["111","100","111","001","111"],["101","101","111","101","101"]];
    letters.forEach((glyph,k)=>glyph.forEach((bits,j)=>[...bits].forEach((bit,h)=>{
      if(bit==="1")box(len-.185,1.06-k*.39-h*.084,2.926-j*.084,.02,.085,.085,white,1);
    })));
  }
  function mechanisms(g,r,frame,t) {
    const mesh=g.add.bind(g), gates=r.course.stages.filter(s=>s.kind==="gate").length;
    let gi=0,hi=gates,oi=CourseWorks.start(r);
    r.course.stages.forEach((stage,j)=>{
      const x=stage.x;
      const offset=stage.kind==="wave"?.84*Math.sin(r.phases[j]+Math.PI*2*t/stage.period):0;
      const lift=stage.kind==="gate"?frame[1][gi++]:0;
      r.names.forEach((_,i)=>{
        const y=lane(r,i);
        if(active(stage)){
          const docked=stage.kind==="cargo"&&r.events.some(e=>e.kind==="dock"&&e.lane===i&&e.stage===j&&e.tick<=t*1000);
          CourseWorks.mechanism(g,stage,y,frame[1][oi++],t,r,docked);
        }else if(stage.kind==="wave"){
          const p=at(x,y+offset,.40);
          mesh("round",p,.28,.86,.80,orange);
          mesh("cube",move(p,0,0,.03),.287,.85,.212,dark,4);
          mesh("round",move(p,0,0,.35),.29,.87,.135,gold);
          for(const s of [-1,1])mesh("ball",move(p,0,s*.32,.42),.088,.088,.088,white,1);
        } else if(stage.kind==="gate"){
          const p=at(x,y,lift+.56);
          mesh("round",p,.073,r.course.width,1.12,0x178c87);
          for(const z of [-.42,-.11,.20,.48])mesh("cube",move(p,0,0,z),.099,r.course.width,.056,dark);
          mesh("cube",move(p,0,0,-.48),.109,r.course.width,.153,gold,4);
          mesh("cube",move(p,0,0,.03),.10,.91,.107,lift>1.61?mint:orange,1);
        } else if(handed(stage)){
          const [height,...values]=frame[1][hi++], p=at(x,y,height);
          mesh("round",move(p,.16,0,.72),.095,r.course.width,1.44,0x254a69);
          for(const z of [.16,.39,.62])mesh("cube",move(p,.10,0,z),.045,2.79,.044,0x3b617c);
          mesh("cube",move(p,.104,0,.089),.064,2.83,.14,orange,4);
          mesh("cube",move(p,.105,0,1.317),.042,1.13,.054,height>.08?mint:gold,1);
          if(stage.kind==="code"){
            const error=r.events.some(e=>e.kind==="wrong"&&e.lane===i&&e.stage===j&&e.tick<=t*1000&&t*1000-e.tick<1800);
            for(const [k,off] of stage.handles.entries()){
              const digits=off*stage.side>0?1:2;
              for(let bar=0;bar<digits;bar++)
                mesh("cube",move(p,.089,off+(bar-(digits-1)*.5)*.05,1.17),.02,.028,.105,error?0xff2233:k?orange:0x30f4ff,1);
            }
          }
          for(const [k,side] of stage.handles.entries()){
            const used=r.events.some(e=>e.tick<=t*1000&&e.kind==="hand"&&e.lane===i&&e.stage===j&&e.side===k);
            const color=used?mint:k?orange:0x17cde5;
            if(stage.kind==="lever"){
              const h=ry(move(p,.025,side,.67),values[k]);
              mesh("round",move(h,0,0,.14),.038,.056,.27,white);
              mesh("round",move(h,0,0,.29),.061,.22,.185,color);
              mesh("tube",rx(h,Math.PI/2),.097,.097,.165,0xa2bac6);
            } else {
              const h=ry(move(p,values[k]+.021,side,.952),Math.PI/2);
              mesh("tube",move(h,0,0,.05),.274,.274,.054,white);
              mesh("tube",h,.238,.238,.046,color);
              mesh("tube",move(h,0,0,-.023),.148,.148,.008,used?0xfafffb:gold,1);
            }
          }
        }
      });
    });
  }
  function shot(r,frame,mode,follow,aspect) {
    const isG=r.robot==="g1", ps=frame.slice(2);
    const x=ps.map(p=>p[0]), mid=(Math.min(...x)+Math.max(...x))/2;
    const width=r.names.length*r.course.pitch, spread=Math.max(...x)-Math.min(...x);
    const narrow=Math.max(1,1.58/aspect);
    if(mode==="map"){
      const h=Math.max(width*1.11,(r.course.length+4.5)/aspect)*1.24;
      return [[r.course.length/2,-.012,h],[r.course.length/2,0,0],47];
    }
    if(mode==="chase"||mode==="hand"){
      const p=ps[follow], y=lane(r,follow)+p[1], h=isG?.75:.29;
      const zoom=mode==="hand"?(isG?1:.86):1.48;
      const aim=[p[0]+.26,y,h];
      const d=(isG?2.25:1.67)*zoom*Math.min(narrow,1.3);
      return [[p[0]-d*(mode==="hand"?.48:.91),y-d*(mode==="hand"?.83:.53),h+d*.37],aim,41];
    }
    const n=r.names.length;
    const d=Math.max(5.1,width*.79+spread*.32,(width*.63+spread*.88+1.9)/aspect)*Math.min(narrow,1.16);
    const aim=[mid+.60,0,isG?.73:.38];
    const angle=n>5?-.97:-.60;
    return [[aim[0]+Math.sin(angle)*d,Math.cos(angle)*-d,aim[2]+d*(n>5?.71:.63)],aim,43];
  }
  const font="system-ui, sans-serif";
  function effects(g,r,ms){
    for(const e of r.events){
      if(e.kind!=="reset"&&e.kind!=="finish")continue;
      const age=(ms-e.tick)/1000;
      if(age<0||age>1.4)continue;
      const win=e.kind==="finish";
      if(win&&r.results[e.lane].rank!==1)continue;
      const p=frameAt(r,Math.max(0,e.tick-40))[2+e.lane],y=lane(r,e.lane)+p[1];
      for(let i=0;i<32;i++){
        const a=i*2.4,t=age-(i%5)*.032;
        if(t<0)continue;
        const h=win?2.2+(i%3)*.22+1.7*t-3.6*t*t:(3.1+i%5*.4)*t-4.9*t*t;
        if(h<=0)continue;
        const m=at(p[0]+Math.cos(a)*t,y+Math.sin(a)*(t+.2),h);
        if(win)g.add("cube",rx(rz(m,i+t*3),a+t*6),.07,.11,.01,[mint,orange,gold,white][i%4],1);
        else g.add("ball",m,.066,.066,.09,i%2?white:0x79dbfc);
      }
    }
  }
  function insetFocus(r,frame,ms){
    let active=0;
    // Only use information already visible at the broadcast clock.
    const recent=r.events.findLast(e=>["press","hand","dock","grip","finish","pass"].includes(e.kind)
      &&e.tick<=ms&&ms-e.tick<1400);
    if(recent)active=recent.lane;
    else{
      const poses=frame.slice(2);
      const reaching=poses.findIndex(p=>p.length===30&&Math.min(p[20],p[25])<-.35);
      active=reaching>=0?reaching:poses.reduce((i,p,k)=>p[0]>poses[i][0]+.025?k:i,0);
    }
    return active;
  }
  function closeup(g,ctx,r,frame,active,w,ratio,shortName){
    const [eye,aim,fov]=shot(r,frame,"hand",active,1.62);
    if(frame[active+2][20]<-.35)eye[1]=2*aim[1]-eye[1];
    const width=Math.min(264,Math.round(w*.249)),height=Math.round(width/1.62);
    const x=w-width-16,y=64;
    g.inset(eye,aim,fov,Math.round(x*ratio),g.gl.drawingBufferHeight-Math.round((height+y)*ratio),
            Math.round(width*ratio),Math.round(height*ratio));
    ctx.strokeStyle="#102335";ctx.lineWidth=3;ctx.strokeRect(x,y,width,height);
    ctx.fillStyle="#102335";ctx.fillRect(x-1,y+height,width+2,24);
    ctx.fillStyle=Robots.hex(active);ctx.fillRect(x+5,y+height+4,25,16);
    ctx.fillStyle="#fff";ctx.textAlign="center";ctx.textBaseline="middle";ctx.font="bold 11px "+font;
    ctx.fillText(active+1,x+17.5,y+height+12);
    ctx.textAlign="left";ctx.fillText(shortName(r.names[active]),x+36,y+height+12,width-38);
  }
  function fallback(ctx,w,h,r,frame,t){
    const sx=(w-50)/(r.course.length+1), row=(h-108)/r.names.length;
    const y=(i,dy)=>(h-55)-(i+.5)*row-dy*row/r.course.pitch;
    const X=x=>27+x*sx;
    ctx.fillStyle="#1685a9";ctx.fillRect(0,0,w,h);
    r.names.forEach((_,i)=>{
      const p=frame[i+2], center=y(i,0);
      ctx.fillStyle="#e1f1f4";ctx.fillRect(10,center-row*.465,w-20,row*.93);
      ctx.fillStyle=Robots.hex(i);ctx.fillRect(10,center-row*.466,w-20,3);
      let gates=0,hands=r.course.stages.filter(s=>s.kind==="gate").length,oi=CourseWorks.start(r);
      for (const [j,s] of r.course.stages.entries()){
        const yy=center-row*.46;
        if(s.kind==="finish"){
          ctx.fillStyle="#102c40";
          for(let k=0;k<8;k++)ctx.fillRect(X(s.x)+(k%2)*6,yy+row*.115*k,6,row*.115);
        }else if(active(s)){
          const q=frame[1][oi+i];oi+=r.names.length;
          if(s.kind==="bridge"){
            ctx.fillStyle="#1685a9";ctx.fillRect(X(s.x-1.28),yy,2.56*sx,row*.92);
            for(const [off,width] of s.planks){
              const moving=off*s.side>0;
              ctx.fillStyle=moving?"#fbb442":"#a4dedc";
              ctx.fillRect(X(s.x-1.28),y(i,off+(moving?q:0)+width/2),2.56*sx,row*width/r.course.pitch);
            }
          }else if(s.kind==="rotor"){
            ctx.strokeStyle="#e4502d";ctx.lineWidth=5;ctx.beginPath();ctx.moveTo(X(s.x),center);
            ctx.lineTo(X(s.x+1.20*Math.cos(q)),y(i,1.2*Math.sin(q)));ctx.stroke();
          }else{
            ctx.fillStyle=s.kind==="cargo"?"#b67234":"#bd3f26";
            const px=s.kind==="cargo"?X(s.x+q):X(s.x), py=s.kind==="cargo"?center:y(i,1.42*Math.sin(q));
            ctx.fillRect(px-7,py-7,14,14);
          }
        }else if(s.kind==="wave"||s.kind==="fork"){
          const off=s.kind==="wave"?.84*Math.sin(r.phases[j]+Math.PI*2*t/s.period):s.side;
          ctx.fillStyle="#ff773a";ctx.fillRect(X(s.x)-6,y(i,off)-row*.126,12,row*.252);
        }else{
          const open=s.kind==="gate"?frame[1][gates++]>1.6:frame[1][hands+i][0]>1.6;
          if(handed(s))hands+=r.names.length;
          ctx.fillStyle=open?"#2ad7a5":"#265071";ctx.fillRect(X(s.x)-4,yy,8,row*.92);
          ctx.fillStyle="#1eb88a";
          if(s.kind==="gate")ctx.fillRect(X(s.targets[0][0])-6,y(i,s.side)-6,12,12);
          else for(const off of s.handles)ctx.fillRect(X(s.x)-11,y(i,off)-5,8,10);
        }
      }
      const py=y(i,p[1]),px=X(p[0]);
      ctx.fillStyle=Robots.hex(i);ctx.beginPath();ctx.arc(px,py,Math.min(13,row*.21),0,Math.PI*2);ctx.fill();
      ctx.font="bold 12px "+font;ctx.textBaseline="middle";ctx.textAlign="center";ctx.fillStyle="white";ctx.fillText(i+1,px,py);
    });
  }
  class Viewer {
    constructor(canvas,ink) {
      this.canvas=canvas; this.ink=ink;
      this.ctx=ink.getContext("2d");
      this.g=new G.Renderer(canvas);
      this.reset();
      let drag=null;
      canvas.addEventListener("pointerdown",e=>{
        drag=[e.clientX,e.clientY,this.azimuth,this.elevation];
        canvas.setPointerCapture(e.pointerId);
      });
      canvas.addEventListener("pointermove",e=>{
        if(!drag)return;
        this.azimuth=drag[2]+(e.clientX-drag[0])*.009;
        this.elevation=drag[3]+(e.clientY-drag[1])*.006;
        this.redraw?.();
      });
      canvas.addEventListener("lostpointercapture",()=>{drag=null;});
      canvas.addEventListener("dblclick",()=>{this.reset();this.redraw?.();});
    }
    reset(){this.azimuth=0;this.elevation=0;this.labelSlots=new Map();}
    load(r) {
      this.r=r;
      if(this.g.gl){
        Robots.install(this.g,r.robot);this.g.clear(true);landscape(this.g,r);this.g.freeze();
      }
    }
    show(frame,ms,mode,focus,shortName) {
      const r=this.r,t=ms/1000,g=this.g,ctx=this.ctx;
      const w=this.canvas.clientWidth,h=this.canvas.clientHeight;
      if(!w||!h)return;
      const dpr=Math.min(window.devicePixelRatio||1,1.7);
      for(const canvas of [this.canvas,this.ink]){
        if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){
          canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);
        }
      }
      ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);
      if(!g.gl){fallback(ctx,w,h,r,frame,t);return;}
      g.clear();
      // The decorative banner would hide the exact crossing from above.
      if(mode!=="map"&&frame.slice(2).every(p=>p[0]<r.course.length-1.7))finishBanner(g,r);
      Coast.moving(g,r,t);
      mechanisms(g,r,frame,t);
      effects(g,r,ms);
      const inset=r.names.length>5&&mode==="tv"&&w>=640&&h>330&&!this.azimuth&&!this.elevation;
      const target=inset?insetFocus(r,frame,ms):focus;
      r.names.forEach((_,i)=>{
        const boost=r.events.find(e=>e.lane===i&&e.kind==="boost");
        const sprint=boost&&ms>=boost.tick&&ms<boost.tick+4000;
        Robots.draw(g,r,frame[i+2],i,lane(r,i),i===target||!!this.highQuality);
        if(sprint){
          for(let k=0;k<5;k++){
            const d=.43+k*.19;
            g.add("cube",at(frame[i+2][0]-d,lane(r,i)+frame[i+2][1],.039),.11,.21-.024*k,.012,0xffa336,1);
          }
        }
      });
      let [eye,aim,fov]=shot(r,frame,mode,focus,w/h);
      if(mode==="hand"){
        const order=r.decisions.findLast(d=>d.lane===focus&&d.tick<=ms);
        if(/^(tip|push)_left/.test(order?.command||""))eye[1]=2*aim[1]-eye[1];
      }
      if(this.azimuth||this.elevation){
        const [x,y,z]=eye.map((v,k)=>v-aim[k]),d=Math.hypot(x,y,z);
        const a=Math.atan2(y,x)+this.azimuth;
        const el=Math.min(1.56,Math.max(.1,Math.asin(z/d)+this.elevation));
        eye=[aim[0]+d*Math.cos(el)*Math.cos(a),aim[1]+d*Math.cos(el)*Math.sin(a),aim[2]+d*Math.sin(el)];
      }
      const view=g.render(eye,aim,fov,t,r.course.length,r.course.pitch*r.names.length);
      if(inset)closeup(g,ctx,r,frame,target,w,dpr,shortName);
      const single=["chase","hand"].includes(mode),size=w<540?10:(r.names.length>5?11:12);
      const points=NamePlates.anchors(r,frame,view,w,h);
      const obstacles=inset?[NamePlates.rect(w-Math.min(264,w*.249)-20,58,300,Math.min(264,w*.249)/1.62+38)]:[];
      if(Math.abs((this.prevMs??ms)-ms)>400)this.labelSlots.clear();
      this.prevMs=ms;
      this.tags=NamePlates.paint(ctx,points,w,h,{
        size,short:shortName,top:w<540?40:54,bottom:w<540?42:58,obstacles,focus,
        compact:!single&&w<600&&r.names.length>5,only:single?[focus]:null,history:this.labelSlots
      });
    }
  }
  return {Viewer,frameAt,lane};
})();
