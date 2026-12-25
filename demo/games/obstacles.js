/* Render the measured mechanisms in lane-local coordinates. Dimensions in metres. */
"use strict";
const CourseWorks = (() => {
  const {at,move,rx,ry,rz}=G;
  const dark=0x152a3a, metal=0x8e9ba7, enamel=0xe7ecef, yellow=0xffb326, red=0xed4834;
  const cyan=0x00dcf4, green=0x1cdd99;
  const active=s=>["bridge","cargo","pendulum","rotor"].includes(s.kind);
  const handed=s=>["button","lever","dual","code"].includes(s.kind);
  const start=r=>r.course.stages.reduce((n,s)=>n+(handed(s)?r.names.length:s.kind==="gate"?1:0),0);

  function deck(g,course,y,floor,trim,color) {
    const w=course.width, length=course.length;
    const gaps=course.stages.filter(s=>s.kind==="bridge");
    let begin=-2;
    const box=(x,b,z,w,d,h,c,fx=0)=>g.add("cube",at(x,b,z),w,d,h,c,fx);
    for(const end of [...gaps.map(s=>s.x-s.span/2),length+2]){
      const x=(begin+end)/2, d=end-begin;
      box(x,y,-.236,d,w,.432,trim);
      box(x,y,-.076,d,w,.092,0x90a6af);
      box(x,y,-.03,d,w,.06,floor,10);
      for(const s of [-1,1]){
        const edge=y+s*(w/2-.072);
        box(x,edge,.004,d,.14,.008,color);
        box(x,edge,.009,d,.021,.003,enamel);
        box(x,y+s*(w/2-.01),-.109,d,.034,.038,metal);
        for(let j=begin+.25;j<end;j+=.57)box(j,edge,-.27,.041,.16,.312,dark);
      }
      begin=end+2.56;
    }
    for(let x=-1;x<=length+1;x++){
      if(gaps.some(s=>Math.abs(x-s.x)<s.span/2+.32))continue;
      box(x,y,.002,.012,w-.06,.004,0xa7b7bd);
      box(x,y,.005,.28,.028,.005,enamel);
      for(const s of [-1,1]){
        box(x,y+s*(w/2-.21),.007,.034,.13,.006,enamel);
        if(x%2===0)box(x,y+s*(w/2-.08),.008,.63,.12,.008,enamel);
      }
    }
  }

  function frame(g,s,y,r) {
    const x=s.x;
    const box=(x,b,z,w,d,h,c,fx=0)=>g.add("cube",at(x,b,z),w,d,h,c,fx);
    if(s.kind==="bridge"){
      for(const sign of [-1,1]){
        const edge=x+sign*(s.span/2+.07);
        box(edge,y,.005,.12,2.85,.008,dark);
        for(let k=-6;k<=6;k++){
          g.add("cube",rz(at(edge,y+k*.21,.011),.45),.09,.12,.003,yellow);
        }
        box(edge,y,-.22,.16,2.92,.37,metal);
        box(x,y+sign*1.45,-.328,s.span+.15,.052,.076,metal);
      }
      if(s.wind){
        const face=-Math.sign(s.wind), py=y+face*1.454;
        box(x,py,.298,.098,.082,.65,dark);
        g.add("tube",rx(at(x,py,.72),Math.PI/2),.61,.61,.091,metal);
        g.add("tube",rx(at(x,py,.72),Math.PI/2),.559,.559,.106,dark);
      }
    }
    if(s.kind==="rotor"){
      const z=r.robot==="g1"?.55:.255;
      g.add("tube",at(x,y,z/2),.25,.25,z,dark);
      g.add("tube",at(x,y,.04),.4,.4,.08,metal);
      for(let k=0;k<28;k++){
        const m=rz(at(x,y,.008),k*Math.PI/14);
        g.add("cube",move(m,1.17,0,0),.044,.16,.008,k%2?red:enamel);
      }
    }
    if(s.kind==="pendulum"){
      for(const side of [-1,1]){
        const pil=y+side*1.46;
        box(x,pil,1.1,.184,.116,2.2,dark);
        box(x,pil,.14,.34,.23,.28,yellow);
        for(const sign of [-1,1])g.add("cube",ry(at(x+sign*.235,pil,1.89),sign*.86),.075,.08,.734,metal);
        box(x-.094,pil,1.26,.01,.044,.66,cyan,1);
      }
      box(x,y,2.14,.18,3.03,.22,dark);
      box(x,y,1.91,.19,.158,.32,metal);
      g.add("tube",ry(at(x,y,1.72),Math.PI/2),.244,.244,.27,yellow);
    }
    if(s.kind==="cargo"){
      for(const sign of [-1,1]){
        box(x+.74,y+.219*sign,.008,2.48,.069,.016,metal);
        box(x+1.81,y+.219*sign,.058,.082,.135,.12,yellow);
        box(x+1.46,y+.334*sign,.01,.94,.047,.014,green);
      }
      box(x+1.955,y,.01,.04,.707,.019,green);
      for(let i=0;i<8;i++)box(x-.32+i*.265,y,.006,.04,.4,.01,dark);
    }
  }

  function mechanism(g,s,y,value,t,r,lit){
    const add=g.add.bind(g), p=at(s.x,y,0);
    if(s.kind==="bridge"){
      for(let i=0;i<2;i++){
        const [base,width]=s.planks[i], moving=base*s.side>0;
        const board=move(p,0,base+(moving?value:0),-.065);
        add("cube",board,s.span-.004,width,.13,moving?0xe69d36:0x398ca8,10);
        for(const side of [-1,1]){
          add("cube",move(board,0,side*(width/2-.044),.067),s.span-.01,.044,.006,enamel);
          for(let j=0;j<5;j++)add("tube",move(board,j*.552-1.1,side*(width/2-.081),.071),.023,.023,.008,dark);
        }
        for(let j=0;j<13;j++)add("cube",move(board,j*.189-1.13,0,.067),.009,width-.18,.005,dark);
      }
      if(s.wind){
        const fan=move(p,0,-Math.sign(s.wind)*1.454,.72);
        for(const side of [-1,1])for(let j=0;j<5;j++){
          const m=ry(move(fan,0,.06*side,0),j*1.257+t*s.wind*2);
          add("round",rz(move(m,.151,0,0),.25),.199,.018,.065,metal);
        }
        add("tube",rx(fan,Math.PI/2),.128,.128,.17,yellow);
        for(let j=0;j<4;j++){
          const k=(t*.82+j*.25)%1;
          add("round",move(p,Math.sin(j*3.7)*.31,Math.sign(s.wind)*(k-.5)*2.32,.52+.17*Math.cos(4*j)),.018,.24,.012,enamel,1);
        }
      }
    }else if(s.kind==="rotor"){
      const rotor=rz(move(p,0,0,(r.robot==="g1"?.55:.255)+.095),value);
      add("tube",rotor,.313,.313,.276,dark);
      add("tube",move(rotor,0,0,.145),.226,.226,.042,yellow);
      add("round",move(rotor,.60,0,0),1.20,.155,.17,red);
      for(let k=0;k<5;k++)add("round",move(rotor,.32+.17*k,0,0),.059,.162,.18,enamel);
      add("round",move(rotor,1.15,0,0),.112,.185,.194,yellow);
    }else if(s.kind==="pendulum"){
      const hinge=rx(move(p,0,0,1.72),value);
      add("tube",move(hinge,0,0,-.68),.087,.087,1.36,metal);
      for(let k=1;k<5;k++)add("tube",move(hinge,0,0,-.22*k),.093,.093,.068,dark);
      const ball=move(hinge,0,0,-1.42);
      add("ball",ball,.56,.56,.56,red);
      add("tube",ball,.559,.559,.111,yellow);
      add("tube",ry(ball,Math.PI/2),.212,.212,.553,dark);
    }else if(s.kind==="cargo"){
      const load=move(p,value);
      add("round",move(load,0,0,.187),.682,.511,.091,0x117571);
      add("cube",move(load,-.074,0,.331),.36,.398,.173,0xc89862);
      add("cube",move(load,-.074,0,.331),.043,.401,.175,0xedce92);
      for(const side of [-1,1]){
        add("tube",move(load,-.377,.223*side,.558),.038,.038,.739,metal);
        add("cube",move(load,-.324,.223*side,.192),.15,.063,.06,metal);
        for(const j of [-1,1]){
          const wheel=rx(move(load,.226*j,.209*side,.072),Math.PI/2);
          add("tube",wheel,.144,.144,.04,dark);
          add("tube",wheel,.086,.086,.052,metal);
          add("cube",rz(wheel,-value/.072),.065,.014,.056,enamel);
        }
      }
      add("round",move(load,-.377,0,.958),.048,.596,.155,dark);
      for(const sign of [-1,1])add("round",move(load,-.377,.136*sign,.958),.054,.196,.157,lit?green:yellow);
    }
  }
  return {deck,frame,mechanism,active,handed,start};
})();
