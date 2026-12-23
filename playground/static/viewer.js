import * as T from "three";
import {OrbitControls} from "/vendor/examples/jsm/controls/OrbitControls.js";
import {RoundedBoxGeometry} from "/vendor/examples/jsm/geometries/RoundedBoxGeometry.js";
import {mergeGeometries} from "/vendor/examples/jsm/utils/BufferGeometryUtils.js";

const V=(xyz)=>new T.Vector3(...xyz);
const pi=Math.PI;
const store=new Map();
const cap=(a,b,c)=>Math.min(c,Math.max(b,a));

export async function fetchPack(id,sha,reader) {
  if(!store.has(sha)) {
    const read=async()=>{
      const resp=reader?await reader(id):await fetch("/pack/"+id+"?v="+sha);
      if(!resp.ok)throw new Error("无法读取 3D 资源");
      const buffer=await resp.arrayBuffer();
      const n=new DataView(buffer).getUint32(0,true);
      const data=JSON.parse(new TextDecoder().decode(new Uint8Array(buffer,4,n)));
      if(data.scene!==id||data.format!==3)throw new Error("请刷新页面加载新场景");
      return {data,buffer,offset:n+4};
    };
    const promise=read().catch(e=>{store.delete(sha);throw e});
    store.set(sha,promise);
  }
  return store.get(sha);
}

function prim(kind,size) {
  const [x,y,z]=size;
  if(kind===2)return new T.SphereGeometry(x,16,10);
  if(kind===3)return new T.CapsuleGeometry(x,2*y,5,12).rotateX(pi/2);
  if(kind===4)return new T.SphereGeometry(1,14,9).scale(x,y,z);
  if(kind===5)return new T.CylinderGeometry(x,x,y*2,36).rotateX(pi/2);
  if(kind===6){
    const edge=Math.min(x,y,z);
    const r=Math.min(edge*.24,.012);
    if(edge<.0029||Math.max(x,y,z)>1.6)return new T.BoxGeometry(x*2,y*2,z*2);
    return new RoundedBoxGeometry(2*x,2*y,2*z,1,r);
  }
  throw new Error("未知几何体 "+kind);
}

function modelMesh(pack,key) {
  const [start,n,f]=pack.data.meshes[key], offset=pack.offset+start;
  const geom=new T.BufferGeometry();
  geom.setAttribute("position",new T.BufferAttribute(new Float32Array(pack.buffer,offset,n),3));
  geom.setIndex(new T.BufferAttribute(new Uint32Array(pack.buffer,offset+4*n,f),1));
  geom.computeVertexNormals();
  return geom;
}

function model(pack,scene) {
  const {data}=pack;
  const roots=data.bodies.map((s,i)=>{
    const o=new T.Group();
    o.name=s;
    scene.add(o);
    return o;
  });
  const meshes=new Map(), materials=new Map(), fixed=[];
  const pianoKeys=new Map();
  function material(code,mechanism=false){
    const key=code+"/"+mechanism;
    if(!materials.has(key)){
      const opts={color:code,metalness:mechanism?.14:.038,roughness:mechanism?.47:.72};
      materials.set(key,new T.MeshStandardMaterial(opts));
    }
    return materials.get(key);
  }
  for(const [b,k,hex,size,pos,quat,mesh,name] of data.geoms) {
    const q=new T.Quaternion(quat[1],quat[2],quat[3],quat[0]);
    const p=V(pos);
    if(mesh>=0&&!meshes.has(mesh))meshes.set(mesh,modelMesh(pack,mesh));
    let g=mesh>=0?meshes.get(mesh):prim(k,size);
    if(!b&&mesh<0){
      if(g.index)g=g.toNonIndexed();
      g.deleteAttribute("uv");
      g.applyQuaternion(q);
      g.translate(p.x,p.y,p.z);
      const color=new T.Color(hex);
      const count=g.getAttribute("position").count;
      let attr=new T.BufferAttribute(new Float32Array(count*3),3);
      for(let i=0;i<count;i++)attr.setXYZ(i,color.r,color.g,color.b);
      g.setAttribute("color",attr);
      fixed.push(g);
      continue;
    }
    const piece=new T.Mesh(g,material(hex,k===7));
    if(name.startsWith("cap")&&data.scene==="piano"){
      piece.material=piece.material.clone();
      pianoKeys.set(Number(name.slice(3)),piece);
    }
    piece.name=name;
    piece.position.copy(p);
    piece.quaternion.copy(q);
    piece.castShadow=true;
    piece.receiveShadow=true;
    roots[b].add(piece);
  }
  if(fixed.length){
    const g=mergeGeometries(fixed,false);
    const scenery=new T.Mesh(g,new T.MeshStandardMaterial({vertexColors:true,roughness:.77}));
    scenery.receiveShadow=true;
    scenery.castShadow=true;
    roots[0].add(scenery);
    fixed.forEach(g=>g.dispose());
  }
  const upper=roots.find(x=>x.name==="torso_link");
  if(upper){
    // Fill the open sensor housing in the source STL with an optical insert.
    const glass=new T.Mesh(new T.SphereGeometry(1,32,20).scale(.051,.049,.07),
                    new T.MeshStandardMaterial({color:0x152537,roughness:.23,metalness:.27}));
    glass.position.set(.009,0,.38);
    upper.add(glass);
    for(const side of [-1,1]){
      const slit=new T.Mesh(new RoundedBoxGeometry(.005,.023,.005,2,.002),
                           new T.MeshBasicMaterial({color:0x59eed9}));
      slit.position.set(.056,side*.018,.385);
      slit.rotation.z=side*.38;
      upper.add(slit);
    }
  }
  return {roots,pianoKeys};
}

function contactMap(){
  const cvs=document.createElement("canvas");
  cvs.width=cvs.height=128;
  const ctx=cvs.getContext("2d"),grad=ctx.createRadialGradient(64,64,0,64,64,64);
  grad.addColorStop(0,"#1627266b");
  grad.addColorStop(.55,"#16272637");
  grad.addColorStop(1,"#16272600");
  ctx.fillStyle=grad;
  ctx.fillRect(0,0,128,128);
  return new T.CanvasTexture(cvs);
}

function glowDisk(scene,w,h){
  const material=new T.MeshBasicMaterial({map:contactMap(),transparent:true,depthWrite:false});
  const mesh=new T.Mesh(new T.PlaneGeometry(w,h),material);
  scene.add(mesh);
  return mesh;
}

function line(scene,color,alpha=1) {
  const mat=new T.LineBasicMaterial({color,transparent:true,opacity:alpha,depthWrite:false});
  const geo=new T.BufferGeometry();
  const pts=new T.BufferAttribute(new Float32Array(800*3),3);
  geo.setAttribute("position",pts);
  geo.setDrawRange(0,0);
  const o=new T.Line(geo,mat);
  o.frustumCulled=false;
  scene.add(o);
  o.set=points=>{
    points.forEach((a,i)=>pts.setXYZ(i,a[0],a[1],a[2]));
    pts.needsUpdate=true;
    geo.setDrawRange(0,points.length);
  };
  return o;
}

function guides(scene,extent,z) {
  const grid=new T.GridHelper(extent*6,96,0x9aaaa8,0x9aaaa8);
  grid.material.opacity=.19;
  grid.material.transparent=true;
  grid.material.depthWrite=false;
  grid.rotation.x=pi/2;
  grid.position.z=z+.0001;
  scene.add(grid);
  return grid;
}

export class Stage {
  constructor(host,options={}){
    this.host=host;
    this.options=options;
    this.disposed=false;
    this.dirty=true;
    this.lastUpdate=0;
    this.mark=true;
    this.path=true;
    const test=document.createElement("canvas");
    if(!test.getContext("webgl2",{antialias:true,alpha:false,preserveDrawingBuffer:!!options.snapshot}))throw new Error("WebGL2");
    this.renderer=new T.WebGLRenderer({canvas:test,antialias:true,alpha:false,
                    powerPreference:"high-performance",preserveDrawingBuffer:!!options.snapshot});
    const r=this.renderer;
    const gl=r.getContext(),ext=gl.getExtension("WEBGL_debug_renderer_info");
    this.software=!options.snapshot&&(ext&&/swiftshader|llvmpipe|software|lavapipe/i.test(gl.getParameter(ext.UNMASKED_RENDERER_WEBGL)));
    this.gl=gl;
    r.setPixelRatio(this.software?.81:Math.min(devicePixelRatio||1,options.snapshot?2:1.65));
    r.shadowMap.enabled=true;
    r.shadowMap.type=T.PCFSoftShadowMap;
    r.outputColorSpace=T.SRGBColorSpace;
    r.domElement.className="stageCanvas";
    host.replaceChildren(r.domElement);
    this.scene=new T.Scene();
    this.scene.background=new T.Color(0xe0e6e3);
    this.camera=new T.PerspectiveCamera(38,1,.005,90);
    this.camera.up.set(0,0,1);
    const ctrl=this.orbit=new OrbitControls(this.camera,r.domElement);
    ctrl.enableDamping=true;
    ctrl.dampingFactor=.17;
    ctrl.screenSpacePanning=true;
    ctrl.zoomSpeed=.92;
    ctrl.rotateSpeed=.77;
    ctrl.maxPolarAngle=pi*.491;
    ctrl.addEventListener("change",()=>this.dirty=true);
    ctrl.addEventListener("start",()=>{this.transition=null;this.user=true});
    this.observe=new ResizeObserver(()=>this.resize());
    this.observe.observe(host);
    this.resize();
  }

  async open(info,sha){
    const pack=await fetchPack(info.geometry||info.id,sha,this.options.packReader);
    if(this.disposed)return;
    this.info=info;
    this.c=info.camera;
    this.kitchen=info.geometry==="kitchen";
    const c=this.c, scene=this.scene;
    const k=this.id=info.id;
    this.walk=k==="g1"||k==="go2";
    this.piano=k==="piano";
    this.trace=[];
    this.lastFrame=-1;
    this.camera.near=c.near;
    this.camera.far=12*c.radius;
    this.orbit.minDistance=.11*c.scale;
    this.orbit.maxDistance=2*c.radius;
    this.camera.updateProjectionMatrix();
    this.wire=model(pack,scene);
    if(this.wire.roots.length!==info.nb)throw new Error("场景版本已变化");
    const scale=c.scale;
    scene.fog=new T.Fog(0xe3eae7,1.2*c.radius,2.7*c.radius);
    const sky=new T.HemisphereLight(0xf4faff,0xffede0,1.78);
    sky.position.set(0,0,5);
    scene.add(sky);
    const sun=new T.DirectionalLight(0xfff8ef,1.93);
    const aim=V(c.look);
    sun.position.copy(aim).add(V([2.1*scale,-2.45*scale,5.3*scale]));
    sun.target.position.copy(aim);
    sun.castShadow=true;
    const box=info.mapGrid?7.75:this.walk?5.:this.piano?1.37:1.;
    const edge=this.options.snapshot?2048:this.software?768:1536;
    sun.shadow.mapSize.set(edge,edge);
    Object.assign(sun.shadow.camera,{near:.05,far:scale*14,left:-box,right:box,top:box,bottom:-box});
    sun.shadow.bias=-.00016;
    sun.shadow.normalBias=.0025*scale;
    sun.shadow.radius=2.5;
    scene.add(sun,sun.target);
    this.sun=sun;
    const rim=new T.DirectionalLight(0xc1e9ff,.76);
    rim.position.set(-2,2,2.5);
    scene.add(rim);
    const floor=new T.Mesh(new T.PlaneGeometry(12*c.radius,12*c.radius),
                    new T.MeshStandardMaterial({color:0xd5dedb,roughness:.95}));
    floor.position.z=c.ground-.002;
    floor.receiveShadow=true;
    scene.add(floor);
    this.grid=guides(scene,c.radius,c.ground);
    this.route=line(scene,0x00846d,.91);
    this.scan=line(scene,0xe07c31,.94);
    this.tail=line(scene,0x198897,.79);
    this.fade=glowDisk(scene,this.walk?(this.id==="go2"?1.17:.84):.48,this.walk?.65:.43);
    this.fade.position.set(0,0,this.walk?.011:this.piano?-.00004:.0035);
    this.pins=[];
    if(this.walk){
      for(let j=0;j<4;j++){
        const pin=new T.Mesh(new T.RingGeometry(.048,.071,36),new T.MeshBasicMaterial({color:0x15977a,side:T.DoubleSide,transparent:true,opacity:.85}));
        pin.visible=false;
        scene.add(pin);
        this.pins.push(pin);
      }
    }
    this.midi=info.music?.notes;
    this.view(this.options.view||"wide",false);
    this.resize();
    this.loop();
  }

  draw(state,reset=false) {
    if(!this.wire||this.disposed)return;
    const bod=this.wire.roots, p=state.pose;
    for(let j=1;j<bod.length;j++){
      const i=7*(j-1);
      bod[j].position.set(p[i],p[i+1],p[i+2]);
      bod[j].quaternion.set(p[i+4],p[i+5],p[i+6],p[i+3]);
    }
    if(this.piano){
      if(state.registers){
        for(const n of this.sounding||[])this.wire.pianoKeys.get(n).material.emissive.setHex(0);
        this.sounding=state.registers.active;
        for(const n of this.sounding)this.wire.pianoKeys.get(n).material.emissive.setHex(n<=63?0x36a88f:0xe6864e);
      }else for(let i=0;i<10;i++){
        const mat=this.wire.pianoKeys.get(this.midi[i]).material;
        mat.emissive.setHex(state.keys?.includes(i)?i<5?0x36a88f:0xe6864e:0x000000);
      }
    }
    if(this.walk)this.fade.position.set(p[0],p[1],.011);
    if(this.info.trail&&state.tip&&this.lastFrame!==state.f){
      if(state.f<this.lastFrame||reset)this.trace=[];
      const tip=state.tip.slice();
      if(this.walk)tip[2]=.019;
      this.trace.push(tip);
      if(this.trace.length>(this.walk?650:139))this.trace.shift();
      this.tail.set(this.trace);
    }
    this.tail.visible=this.path;
    this.lastFrame=state.f;
    if(state.ray&&this.mark){
      this.scan.material.color.setHex(state.ray[2]?0xf46226:0x00b395);
      this.scan.set([state.ray[0],state.ray[1]]);
    }else this.scan.set([]);
    if(this.walk){
      const points=(state.route||[]).map(a=>[a[0],a[1],.018]);
      this.route.visible=this.mark&&state.mode!=="manual";
      this.route.set([[p[0],p[1],.018],...points]);
      for(let j=0;j<this.pins.length;j++){
        const obj=this.pins[j];
        obj.visible=j<points.length&&this.route.visible;
        if(obj.visible)obj.position.copy(V(points[j]));
      }
    }
    this.state=state;
    if(this.mode==="driver")this.driver();
    if(this.mode==="follow"||this.mode==="close"){
      const t=this.trackTarget();
      if(!this.followTarget||reset){
        const move=t.clone().sub(this.orbit.target);
        this.camera.position.add(move);
        this.orbit.target.copy(t);
      }
      this.followTarget=t;
    }
    this.dirty=true;
  }

  driver(){
    if(!this.walk)return;
    const s=this.state,dog=s?.relay?.pilot==="go2",human=this.id==="g1"&&!dog,b=dog?s.relay.go2:s?.tip||[0,0,human?.79:.33];
    const yaw=dog?s.relay.heading:s?.yaw||0,dx=Math.cos(yaw),dy=Math.sin(yaw);
    const lift=human?.47:.09,offset=human?.17:.36;
    const eye=V([b[0]+dx*offset,b[1]+dy*offset,b[2]+lift]);
    this.camera.position.copy(eye);
    if(s?.kitchen&&!["walk","leave"].includes(s.kitchen.stage)){
      const t=s.kitchen.hand;
      this.camera.position.copy(V([b[0]+.107,b[1]-.07,b[2]+.45]));
      this.orbit.target.copy(V([t[0]*.55+1.91*.45,t[1]*.77-.048,t[2]]));
    }else this.orbit.target.copy(eye.clone().add(V([dx*1.6,dy*1.6,human?-.61:-.19])));
    this.camera.lookAt(this.orbit.target);
    this.dirty=true;
  }
  trackTarget() {
    const s=this.state;
    if(this.piano)return V([.36,0,.83]);
    if(s?.relay?.pilot==="go2")return V([s.relay.go2[0]+.21,s.relay.go2[1],.36]);
    if(s?.kitchen){
      const p=s.kitchen.hand;
      if(this.mode==="close")return V(p);
      return V([s.tip[0]+.13,s.tip[1]-.11,.793]);
    }
    if(this.walk){
      const b=s?.tip||[0,0,this.id==="g1"?.79:.34];
      return V([b[0]+(this.mode==="follow"?.50:.105),b[1],this.id==="g1"?.72:.28]);
    }
    const t=s?.tip||[.4,0,.38];
    return V([t[0],t[1],Math.max(.09,t[2]-.035)]);
  }

  view(mode,animate=true) {
    if(!this.c)return;
    const c=this.c;
    this.mode=mode;
    this.orbit.enabled=mode!=="driver";
    this.camera.fov=mode==="driver"?cap(2*Math.atan(1.17/this.camera.aspect)*180/Math.PI,56,92):38;
    this.camera.updateProjectionMatrix();
    this.followTarget=null;
    if(mode==="driver"){this.transition=null;this.driver();return}
    this.user=false;
    const aspect=this.camera.aspect;
    const factor=cap(1.48/aspect,1,2.25);
    let eye=V(c.eye),look=V(c.look);
    if(mode==="wide"&&this.info?.geometry==="relay"){
      look=V([2.68,.721,.56]);
      eye=look.clone().add(V([-3.573,-6.427,4.212]).multiplyScalar(factor));
    }else if(this.piano&&mode==="fullbody"){
      look.set(.17,0,.753);
      eye=look.clone().add(V([1.177,-2.464,.759]).multiplyScalar(factor));
    }else if(mode==="wide"&&!this.piano&&!this.walk){
      look.set(.31,.03,.234);
      eye=look.clone().add(V([-.786,-1.362,.87]).multiplyScalar(factor));
    }else if(mode==="top"){
      const h=this.kitchen?3.62:c.top||(this.walk?9.7:this.piano?1.07:1.85);
      if(this.piano)look.set(.345,0,.823);
      eye=look.clone().add(V([this.piano?-.178:0,this.piano?0:-.001,h*factor]));
    } else if(mode==="close"||mode==="follow"){
      look=this.trackTarget();
      if(this.piano&&mode==="close"){
        look.set(.306,0,.86);
        eye=look.clone().add(V([.63,-.24,.321]).multiplyScalar(factor));
      }else if(this.piano){
        eye=look.clone().add(V([-.128,.0001,.58]).multiplyScalar(factor));
      }else{
        const off=V(c[mode]).multiplyScalar(factor);
        eye=look.clone().add(off);
      }
      this.followTarget=look.clone();
    } else {
      eye=look.clone().add(eye.sub(look).multiplyScalar(factor));
    }
    this.transition=null;
    if(animate){
      this.transition={a:this.camera.position.clone(),b:this.orbit.target.clone(),eye,look,start:performance.now()};
    }else{
      this.camera.position.copy(eye);
      this.orbit.target.copy(look);
      this.orbit.update();
    }
    this.dirty=true;
  }

  custom(eye,look) {
    this.transition=null;
    this.mode="custom";
    this.followTarget=null;
    this.orbit.target.copy(V(look));
    this.camera.position.copy(V(eye));
    this.orbit.update();
    this.dirty=true;
  }

  resize(){
    const w=Math.max(2,this.host.clientWidth),h=Math.max(2,this.host.clientHeight);
    this.renderer.setSize(w,h,false);
    this.camera.aspect=w/h;
    this.camera.updateProjectionMatrix();
    if(this.c&&!this.user&&this.mode!=="custom")this.view(this.mode||"wide",false);
    this.dirty=true;
  }

  loop() {
    if(this.disposed)return;
    const tick=performance.now();
    const tr=this.transition;
    if(tr){
      let a=cap((tick-tr.start)/385,0,1);
      a=a*a*(3-2*a);
      this.camera.position.lerpVectors(tr.a,tr.eye,a);
      this.orbit.target.lerpVectors(tr.b,tr.look,a);
      if(a===1)this.transition=null;
      this.dirty=true;
    }else if(this.followTarget&&(this.mode==="follow"||this.mode==="close")){
      const delta=this.followTarget.clone().sub(this.orbit.target);
      if(delta.lengthSq()>.0000004&&!this.user){
        const mv=delta.multiplyScalar(.32);
        this.orbit.target.add(mv);
        this.camera.position.add(mv);
        this.dirty=true;
      }else if(this.user&&this.lastFollow){
        const mv=this.followTarget.clone().sub(this.lastFollow);
        this.orbit.target.add(mv);
        this.camera.position.add(mv);
      }
      this.lastFollow=this.followTarget.clone();
    }
    if(this.mode!=="driver")this.orbit.update();
    if(this.software&&this.fence){
      const status=this.gl.clientWaitSync(this.fence,0,0);
      if(status!==this.gl.TIMEOUT_EXPIRED){
        this.gl.deleteSync(this.fence);
        this.fence=null;
      }
    }
    if(this.dirty&&!this.fence&&(!this.software||tick-this.lastUpdate>=66)){
      this.renderer.render(this.scene,this.camera);
      if(this.software){
        this.fence=this.gl.fenceSync(this.gl.SYNC_GPU_COMMANDS_COMPLETE,0);
        this.gl.flush();
      }
      this.dirty=false;
      this.lastUpdate=tick;
    }
    this.raf=requestAnimationFrame(()=>this.loop());
  }

  dispose(){
    this.disposed=true;
    cancelAnimationFrame(this.raf);
    this.observe?.disconnect();
    this.orbit?.dispose();
    this.scene?.traverse(o=>{
      o.geometry?.dispose();
      o.material?.map?.dispose();
      o.material?.dispose();
    });
    this.sun?.shadow?.dispose();
    if(this.fence)this.gl.deleteSync(this.fence);
    this.renderer?.dispose();
    this.renderer?.forceContextLoss();
    this.renderer?.domElement?.remove();
  }
}
