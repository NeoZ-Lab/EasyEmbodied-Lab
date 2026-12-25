/* Original MJCF visual meshes attached to the measured MuJoCo joint tree.
   See geometry.js for the credits and tools/build_race_meshes.py for the converter. */
"use strict";
const Robots = (() => {
  const {at,move,mul,quat,rot,ry}=G;
  const paints=[0x1074ee,0xf55521,0x008d75,0x7843ce,0xd58904,0xd83981,0x0094ab,0x515abf,0x628e12,0x984729,0x0b465d,0xdb3444];
  const hex=i=>"#"+paints[i].toString(16).padStart(6,"0");
  const packs={};
  function skeleton(rig,pose,lane) {
    const root=mul(at(pose[0],lane+pose[1],pose[2]),quat(pose.slice(3,7)));
    const tree=[root];
    for(const [parent,p,q,axis,index] of rig)
      tree.push(rot(mul(move(tree[parent],...p),quat(q)),axis,pose[index]));
    return tree;
  }
  async function unpack(name) {
    const bytes=Uint8Array.from(atob(window.RACE_GEOMETRY[name]),c=>c.charCodeAt(0));
    const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
    const data=await new Response(stream).arrayBuffer();
    const size=new DataView(data).getUint32(0,true);
    const meta=JSON.parse(new TextDecoder().decode(new Uint8Array(data,4,size)));
    const pieces=meta.pieces.map(([link,id,offset,q,rgb])=>({
      link,id,local:mul(at(...offset),quat(q)),material:material(id,rgb)
    }));
    packs[name]={pieces,data,base:4+size,surfaces:meta.surfaces};
  }
  const ready=Promise.all(["go2","g1"].map(unpack));

  // Keep the manufacturer's contrasting shell, visor and rubber surfaces.
  // A small selection of real shoulder and hip panels carries the lane colour.
  function material(id,rgb) {
    if(id==="head_link")return [0x0b111a,7];
    if(id.includes("rubber_hand")||id.includes("ankle_roll")||id==="foot")return [0x262c33,8];
    if(id.includes("shoulder_roll")||id==="waist_support_link"||id==="hip_0"||id==="base_3")
      return [null,9];
    if(id.startsWith("calf"))return [0x363f49,6];
    if(id.startsWith("thigh")&&id.endsWith("_1"))return [0x88929c,5];
    if(id==="logo_link")return [0x202930,6];
    if(rgb[0]<.3)return [id==="base_2"?0x101620:0x202730,6];
    if(rgb[0]>.85)return [0xb7bec4,5];
    return [id==="base_4"?0xd5d9da:0xc4c9ce,5];
  }
  function surface(pack,record) {
    const [offset,n,faces,low,scale]=record;
    const xyz=new Uint16Array(pack.data,pack.base+offset,3*n);
    const tri=new Uint16Array(pack.data,pack.base+offset+6*n,3*faces);
    const v=new Float32Array(n*6), normals=new Float32Array(tri.length);
    for(let i=0;i<n;i++)for(let j=0;j<3;j++)v[i*6+j]=low[j]+xyz[i*3+j]*scale[j];
    // Smooth curved surfaces and split normals at the hard edges of the casing.
    for(let i=0;i<tri.length;i+=3){
      const a=tri[i]*6,b=tri[i+1]*6,c=tri[i+2]*6;
      const x=v[b]-v[a],y=v[b+1]-v[a+1],z=v[b+2]-v[a+2];
      const u=v[c]-v[a],w=v[c+1]-v[a+1],s=v[c+2]-v[a+2];
      const nx=y*s-z*w,ny=z*u-x*s,nz=x*w-y*u;
      const area=Math.hypot(nx,ny,nz)||1, weight=1/Math.sqrt(area);
      normals[i]=nx/area;normals[i+1]=ny/area;normals[i+2]=nz/area;
      for(let j=i;j<i+3;j++){
        const p=tri[j]*6;
        v[p+3]+=nx*weight;v[p+4]+=ny*weight;v[p+5]+=nz*weight;
      }
    }
    for(let i=3;i<v.length;i+=6){
      const length=Math.hypot(v[i],v[i+1],v[i+2])||1;
      v[i]/=length;v[i+1]/=length;v[i+2]/=length;
    }
    const out=new Float32Array(tri.length*6);
    for(let i=0;i<tri.length;i++){
      const j=tri[i]*6,p=(i-i%3);
      const smooth=normals[p]*v[j+3]+normals[p+1]*v[j+4]+normals[p+2]*v[j+5]>.79;
      for(let k=0;k<3;k++){
        out[6*i+k]=v[j+k];out[6*i+3+k]=smooth?v[j+3+k]:normals[p+k];
      }
    }
    return out;
  }
  function install(g,robot) {
    const pack=packs[robot];
    for(const [id,lods] of Object.entries(pack.surfaces))for(let index=0;index<2;index++){
      const key=robot+":"+id+":"+index;
      if(!g.mesh[key])g.register(key,surface(pack,lods[index]));
    }
  }
  function draw(g,race,pose,i,lane,detail) {
    const links=skeleton(race.rig,pose,lane);
    for(const {id,link,local,material} of packs[race.robot].pieces) {
      const [color,finish]=material;
      g.add(race.robot+":"+id+":"+Number(detail),mul(links[link],local),1,1,1,color??paints[i],finish);
    }
    if(race.robot==="g1"){
      // Head_link supplies the actual mounting rim and cap. The scan housing
      // inside its open sensor bay is visual only and does not affect contacts.
      const neck=links[13];
      g.add("tube",move(neck,-.003,0,.384),.099,.098,.069,0x0b1119,7);
      g.add("ball",move(neck,.009,0,.38),.119,.097,.119,0x11171e,7);
      g.add("tube",move(neck,-.001,0,.406),.108,.105,.008,0x232e3d,6);
      g.add("tube",move(neck,-.001,0,.357),.096,.096,.009,0x141d27,6);
      const camera=ry(move(neck,.060,0,.421),Math.PI/2);
      g.add("round",camera,.017,.078,.015,0x101419,6);
      for(const side of [-1,1])g.add("tube",move(camera,0,.022*side,.009),.011,.011,.005,0x101e30,7);
    }
  }
  return {draw,ready,install,skeleton,paints,hex,packs};
})();
