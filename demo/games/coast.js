/* Procedural shoreline and stage-specific trackside scenery. No remote textures. */
"use strict";
const Coast=(()=>{
  const {at,move,rx,ry,rz}=G;
  const steel=0x2e404f, pale=0xdee2df, safety=0xff9827;
  function ridge(){
    const out=[];
    const point=(a,t)=>{
      const k=a*2*Math.PI;
      const base=1+.076*Math.sin(k*7)+.032*Math.sin(k*19.5)+.025*Math.sin(k*53.5+t);
      const h=.56+.15*Math.sin(k*4.5)+.12*Math.cos(k*9.5)+.08*Math.sin(k*17+t)+.06*Math.cos(k*37+2*t)+.05*Math.sin(k*63+1.5*t);
      const r=base+.43*t+.02*Math.sin(t*17+k*15);
      return [r*Math.cos(k),r*Math.sin(k),h*Math.sin(Math.PI*t)+.023*Math.sin(t*22+k*163)];
    };
    function tri(a,b,c){
      const [x,y,z]=b.map((v,i)=>v-a[i]),[u,v,w]=c.map((v,i)=>v-a[i]);
      const n=[y*w-z*v,z*u-x*w,x*v-y*u],len=Math.hypot(...n)||1;
      for(const p of [a,b,c])out.push(...p,...n.map(q=>q/len));
    }
    for(let i=0;i<288;i++)for(let j=0;j<11;j++){
      const a=point(i/288,j/11),b=point((i+1)/288,j/11);
      const c=point((i+1)/288,(j+1)/11),d=point(i/288,(j+1)/11);
      tri(a,d,b);tri(b,d,c);
    }
    return new Float32Array(out);
  }
  function shore(g,r,theme){
    if(!g.mesh.ridge)g.register("ridge",ridge());
    const m=g.add.bind(g),mid=r.course.length/2,span=r.course.pitch*r.names.length/2;
    const key=r.course.key, desert=key==="canyon";
    const center=at(mid,0,-.78);
    m("ridge",rz(center,1.1),54,49,15.2,desert?0xb88970:0x507786,11);
    m("ridge",rz(center,.6),38,span+24,desert?9.8:7.4,desert?0xb36c44:0x376d65,11);
    m("tube",at(mid,0,0),189,189,136,0x79bde6,12);
    for(const side of [-1,1]){
      for(let i=-1;i<6;i++){
        const x=4.9*i+1.1, y=side*(span+6+1.8*Math.sin(3.7*i));
        const foot=rz(at(x,y,0),side>0?0:Math.PI);
        if(key==="freight"){
          m("cube",foot,5,4.6,.96,0x697b85);
          m("cube",move(foot,0,-2.31,.43),4.95,.093,.18,safety);
          for(let k=0;k<2+i%2;k++){
            const crate=move(foot,.96,.47,1.14+1.33*k);
            const paint=[0xa64528,0x195e7b,0xb5bdb4,0x1a6f69][(i+4+k)%4];
            m("cube",crate,2.46,1.52,1.3,paint);
            for(let j=-6;j<=6;j++)m("cube",move(crate,j*.18,-.77,-.02),.055,.049,1.17,paint);
          }
          if(i%2===0){
            const tower=move(foot,-1.06,.33);
            for(const dir of [-1,1])m("cube",move(tower,dir*.34,0,3.77),.178,.39,6.6,safety);
            for(let j=1;j<8;j++)m("cube",ry(move(tower,0,0,j-.25),j%2?.66:-.66),.093,.16,.95,safety);
            m("cube",move(tower,0,-2.,6.75),.59,7.55,.38,safety);
            m("cube",move(tower,0,-.44,6.1),.95,1.28,1.15,0x334658);
            m("cube",move(tower,0,-.44,5.81),1.,1.33,.53,safety);
            m("tube",move(tower,0,-5.,5.63),.032,.032,1.96,steel);
            m("cube",move(tower,0,-5.,4.61),.23,.23,.32,safety);
          }
        }else if(["skyway","vortex"].includes(key)){
          if(i%2===0)continue;
          const tower=move(foot,0,side===1?4:8);
          m("tube",move(tower,0,0,.30),.72,.72,1.75,safety);
          m("tube",move(tower,0,0,3.26),.25,.25,5.2,pale);
          m("round",move(tower,0,0,5.93),.58,1.22,.6,pale);
          m("ball",move(tower,0,-.64,5.95),.57,.57,.57,steel);
        }else if(key==="cipher"){
          m("tube",move(foot,0,0,1.7),.44,.44,4.36,steel);
          for(let a=0;a<3;a++)m("tube",move(foot,0,0,2.1+a*.45),.48,.48,.13,0x56eeec,1);
          m("cone",move(foot,0,0,4.09),1.73,1.73,.82,0x284b68);
          m("ball",move(foot,0,0,4.52),.26,.26,.26,0xf6b16e,1);
        }else if(key==="summit"){
          const stand=move(foot,0,-1,0);
          for(let row=0;row<5;row++){
            const h=.81+row*.51;
            m("cube",move(stand,0,.67*row,h/2-.45),4.92,.71,h,steel);
            for(let j=-4;j<=4;j++){
              const seat=move(stand,j*.52,.67*row,h-.37);
              m("round",seat,.443,.43,.19,(j+row)%4?theme[1]:pale);
              m("round",move(seat,0,.17,.19),.434,.09,.32,(j+row)%4?theme[1]:pale);
            }
          }
          m("cube",move(stand,0,1.12,4.19),5.,3.67,.097,pale);
          m("tube",move(stand,2.3,3,1.87),.135,.135,4.61,steel);
          for(let j=-3;j<=3;j++)m("cube",move(stand,.6*j,-.66,4.1),.447,.108,.163,0xffedb7,1);
        }else if(desert){
          for(let j=0;j<5;j++){
            const h=1.4+1.6*Math.sin(7*i-j)*Math.cos(3*j)+.3;
            m("round",rz(move(foot,j*.92-2,.38*Math.cos(j),.3*h-.5),j*.84),2.58,2.47,h,theme[4],11);
          }
        }else{
          const k=i+1,tree=move(foot,0,0,-.02);
          m("ball",move(foot,0,0,-.58),4.44,3.59,1.36,0xdfc18a);
          m("tube",ry(move(tree,0,0,1.17),.18),.14,.14,2.42,0x765035);
          for(let j=0;j<8;j++){
            const palm=rz(move(tree,.21,0,2.31),j*.7853+k);
            const l=j%2?1.33:.98,leaf=j%2?0x246346:0x48835a;
            m("ball",ry(move(palm,.36,0,.095),-.31),.92,.257,.14,leaf);
            m("ball",ry(move(palm,l*.78,0,.015),.42),l*.69,.23,.087,leaf);
          }
        }
      }
    }
  }
  function moving(g,r,t){
    if(!["skyway","vortex"].includes(r.course.key))return;
    const span=r.course.pitch*r.names.length/2;
    for(const side of [-1,1])for(let i=-1;i<6;i+=2){
      const hub=rz(at(4.9*i+1.1,side*(span+6+1.8*Math.sin(3.7*i)+(side===1?4:8)),5.95),side===1?0:Math.PI);
      for(let j=0;j<3;j++){
        const blade=ry(move(hub,0,-.66),j*2.094+t*.53+i);
        g.add("round",move(blade,0,0,1.94),.20,.102,3.8,pale);
        g.add("round",move(blade,0,0,3.82),.17,.09,.50,safety);
      }
    }
  }
  return {shore,moving};
})();
