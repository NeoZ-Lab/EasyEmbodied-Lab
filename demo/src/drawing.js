/* Orthographic replay with no mesh files or rendering library. Each object has
   a measured [x,y,z,qw,qx,qy,qz] pose in metres. Only the camera interpolates.
   Furniture is cut away so it cannot obscure the contact patch. */
function posePoint(p, x, y, z) {
  const [a,b,c,w,i,j,k] = p;
  const dx = 2 * (j*z - k*y), dy = 2 * (k*x - i*z), dz = 2 * (i*y - j*x);
  return [a+x+w*dx+j*dz-k*dy, b+y+w*dy+k*dx-i*dz, c+z+w*dz+i*dy-j*dx];
}
function tint(hex, factor) {
  const n = parseInt(hex, 16);
  return "rgb(" + [16,8,0].map(s => Math.min(255, Math.round(((n>>s)&255)*factor))).join(",") + ")";
}
const fixedPose = (x,y,z) => [x,y,z,1,0,0,0];
class ToolView {
  constructor(host, options) {
    this.host = host;
    this.canvas = document.createElement("canvas");
    this.canvas.className = "stageCanvas";
    this.canvas.setAttribute("role", "img");
    this.canvas.setAttribute("aria-label", "仿真夹爪和杯子");
    this.ctx = this.canvas.getContext("2d");
    this.camera = {aspect:1};
    this.hand = options.id === "g1";
    this.mode = options.view || "close";
    this.spin = 0;
    this.tilt = 0;
    this.zoom = 1;
    this.canvas.onpointerdown = e => {
      if (this.flat) return;
      this.canvas.setPointerCapture(e.pointerId);
      this.drag = [e.clientX,e.clientY,this.spin,this.tilt];
    };
    this.canvas.onpointermove = e => {
      if (!this.drag || !this.canvas.hasPointerCapture(e.pointerId)) return;
      const [x,y,a,t] = this.drag;
      this.user = true;
      this.spin = a - (e.clientX-x)*.012;
      this.tilt = Math.min(.94, Math.max(-1.4, t + (e.clientY-y)*.009));
      this.paint();
    };
    this.canvas.onlostpointercapture = () => { this.drag = null };
    this.canvas.addEventListener("wheel", e => {
      if (this.flat || e.ctrlKey || e.metaKey) return;
      e.preventDefault();
      this.user = true;
      this.zoom = Math.min(3.4,Math.max(.57,this.zoom*Math.exp(-e.deltaY*.0014)));
      this.paint();
    }, {passive:false});
    host.replaceChildren(this.canvas);
    this.resize = new ResizeObserver(() => this.fit());
    this.resize.observe(host);
    this.translate = () => this.paint();
    document.addEventListener("lab-language", this.translate);
    this.fit();
  }
  open(info) { this.hand=info.id==="g1" }
  dispose() {
    document.removeEventListener("lab-language",this.translate);
    this.resize.disconnect();
    this.canvas.remove();
  }
  fit(){
    const d = Math.min(2, window.devicePixelRatio || 1);
    this.w = this.host.clientWidth;
    this.h = this.host.clientHeight;
    this.canvas.width = Math.round(this.w*d);
    this.canvas.height = Math.round(this.h*d);
    this.ctx.setTransform(d,0,0,d,0,0);
    this.camera.aspect = this.w/Math.max(this.h,1);
    this.paint();
  }
  custom(){
    if (this.mode !== "close" || this.zoom !== 1 || this.spin || this.tilt) this.view("close");
  }
  view(mode){
    if (this.flat) return;
    this.user=false;
    this.zoom=1; this.spin=0; this.tilt=0;
    this.mode=mode;
    this.paint();
  }
  draw(s) {this.state=s;this.paint()}
  projection(){
    const frame=this.state.f, g=this.hand;
    const overhead=this.flat || this.mode==="top";
    const wide=this.mode==="wide" || this.flat;
    const progress = wide ? 1 : mlEase(g ? (frame-624)/125 : (frame-126)/78);
    const near = g ? [1.915,-.157,.944] : [.57,.203,.159];
    const far = g ? [1.862,-.214,.972] : [.462,.061,.138];
    const origin = mlMix(near, far, progress);
    const scale = this.zoom * Math.min(this.w/(.416+.44*progress), this.h/((g?.331:.405)+progress*.18));
    const a = (overhead ? 0 : g ? 1.035 : .55) + this.spin;
    const t = Math.max(.09, Math.min(Math.PI/2, (overhead ? Math.PI/2 : g?.54:.48)+this.tilt));
    const u = Math.cos(a), v = Math.sin(a), ct = Math.cos(t), st = Math.sin(t);
    return ([x,y,z])=>{
      const dx=x-origin[0],dy=y-origin[1],dz=z-origin[2],d=u*dx+v*dy;
      return [this.w*.5+scale*(v*dx-u*dy),this.h*.5-scale*(st*d+ct*dz),-ct*d+st*dz];
    };
  }
  paint(){
    if (!this.state || !this.w || !this.h) return;
    const c=this.ctx,g=this.hand,s=this.state, P=this.projection();
    const cup=s.pose.slice(0,7), palm=s.pose.slice(7,14), door=s.pose.slice(14,21);
    const tray=s.pose.slice(21,28);
    const top=this.mode==="top" || this.flat;
    const ink="183e46", white="f5faf8", accent="319e92", metal="9eafb5";
    const bg=c.createLinearGradient(0,0,0,this.h);
    bg.addColorStop(0,"#d5e9e6");bg.addColorStop(1,"#f0f5f0");
    c.fillStyle=bg;c.fillRect(0,0,this.w,this.h);
    c.lineJoin="round";c.lineCap="round";
    const faces=[];
    function poly(points,fill,stroke=fill,width=.65){
      c.beginPath();
      points.forEach(([x,y],i)=>i?c.lineTo(x,y):c.moveTo(x,y));
      c.closePath();c.fillStyle=fill;c.fill();
      if (stroke){c.strokeStyle=stroke;c.lineWidth=width;c.stroke()}
    }
    function add(points, color){
      const pts=points.map(P);
      const area=pts.reduce((sum,[x,y],i)=>sum+x*pts[(i+1)%pts.length][1]-y*pts[(i+1)%pts.length][0],0);
      if(area>=-.001)return;
      faces.push([pts.reduce((z,p)=>z+p[2],0)/pts.length,pts,color]);
    }
    function flush(){
      faces.sort((a,b)=>a[0]-b[0]);
      for (const [,points,color] of faces) poly(points,color);
      faces.length=0;
    }
    function box(p, xyz, size, color) {
      const verts=Array.from({length:8},(_,i)=>posePoint(p,...xyz.map((x,j)=>x+size[j]*((i>>j&1)-.5))));
      const sides=[[0,2,3,1],[4,5,7,6],[0,1,5,4],[2,6,7,3],[0,4,6,2],[1,3,7,5]];
      sides.forEach((face,i)=>add(face.map(j=>verts[j]),tint(color,[.67,1,.86,.73,.78,.94][i])));
    }
    function cylinder(p,xyz,r,h,color,n=28){
      const rim=dz=>Array.from({length:n},(_,i)=>{
        const theta=i*Math.PI*2/n;
        return posePoint(p,xyz[0]+r*Math.cos(theta),xyz[1]+r*Math.sin(theta),xyz[2]+dz);
      });
      const a=rim(-h/2), b=rim(h/2);
      for(let i=0;i<n;i++){
        const j=(i+1)%n;
        add([a[i],a[j],b[j],b[i]],tint(color,.849+.159*Math.cos((i+.5)*2*Math.PI/n+1.34)));
      }
      add(a.reverse(),tint(color,.71));add(b,tint(color,1.05));
    }
    function stripe(a,b,col,w=1,dash=[]){
      c.strokeStyle=col;c.lineWidth=w;c.setLineDash(dash);
      c.beginPath();c.moveTo(...P(a).slice(0,2));c.lineTo(...P(b).slice(0,2));c.stroke();c.setLineDash([]);
    }
    function shade(x,y,z,rx,ry,col){
      const pts=Array.from({length:30},(_,i)=>P([x+rx*Math.cos(i*.20944),y+ry*Math.sin(i*.20944),z]));
      poly(pts,col,null);
    }
    const floor = g ? .855 : .028;
    const target=g?[1.851,-.404,.846]:[.39,-.217,.006];
    if (g){
      box(fixedPose(2.01,-.022,.83),[0,0,0],[.25,.59,.05],"f4e5cd");
      box(fixedPose(1.958,-.661,.821),[0,0,0],[.39,.69,.046],"e4c59e");
      box(fixedPose(2.145,-.025,1.038),[0,0,0],[.028,.60,.404],"d7bb9a");
      box(door,[0,0,0],[.018,.268,.31],"589e93");
      flush();
    }else{
      box(fixedPose(.3,0,-.025),[0,0,0],[1.18,1.11,.05],"ebd0aa");
      flush();
      box(fixedPose(.63,.105,.011),[0,0,0],[.3,.42,.022],"d5ab82");
      box(fixedPose(.765,.105,.109),[0,0,0],[.022,.42,.215],"e7ccac");
      box(fixedPose(.635,.317,.081),[0,0,0],[.294,.022,.145],"e0b88e");
      flush();
      box(tray,[0,0,0],[.158,.143,.006],"fcf0d7");
      for(const sign of [-1,1])box(tray,[0,.066*sign,.003],[.145,.003,.001],"c6ad89");
      if(this.mode!=="close" || s.f>169) {
        box(door,[.067,0,-.071],[.026,.181,.148],"61978c");
        box(door,[.009,0,0],[.019,.038,.037],"eb773c");
      }
      flush();
    }
    cylinder(fixedPose(...target),[0,0,0],g?.080:.082,.006,g?"229573":"ac7952");
    cylinder(fixedPose(...target),[0,0,.0035],.068,.002,g?"92d2b0":"ffedc9");
    flush();
    const baseZ = g ? (cup[1]<-.32?.847:.855) : (cup[0]>.48?.028:.007);
    shade(cup[0]-.004,cup[1]-.005,baseZ,.047,.046,"#2a302534");
    shade(cup[0],cup[1],baseZ,.034,.034,"#142b2941");
    const tip=posePoint(palm,g?.112:0,0,g?0:.103);
    if(!top && tip[2]>baseZ+.108){
      stripe(tip,[tip[0],tip[1],baseZ],"#116255a1",1.15,[4,4]);
      shade(tip[0],tip[1],baseZ,.007,.007,"#0c6b59");
    }
    if(g) {
      box(cup,[0,0,-.003],[.063,.068,.11],"ee6840");
      box(cup,[0,0,-.048],[.064,.069,.014],"b5503d");
      box(cup,[0,0,.048],[.071,.077,.009],"ffefd5");
      cylinder(cup,[0,0,.053],.035,.006,"fff1d8");
      cylinder(cup,[0,0,.0565],.029,.003,"75423b");
      box(cup,[-.032,0,.004],[.003,.022,.024],white);
      box(palm,[.029,0,0],[.035,.142,.038],white);
      box(palm,[.043,0,0],[.01,.142,.025],ink);
      box(palm,[.028,0,.02],[.016,.045,.004],accent);
      box(palm,[-.089,0,0],[.205,.047,.051],metal);
      cylinder(palm,[0,0,0],.024,.058,ink);
      for (const d of [-1,1]){
        const y=d*(s.gap*.5+.009);
        box(palm,[.097,y,0],[.103,.013,.036],metal);
        box(palm,[.111,y-d*.005,0],[.078,.008,.043],ink);
        box(palm,[.102,y+d*.007,0],[.039,.003,.012],accent);
      }
    }else{
      cylinder(cup,[0,0,0],.030,.089,"00ac88",40);
      cylinder(cup,[0,0,.0445],.031,.004,"ecfff6",40);
      cylinder(cup,[0,0,.046],.027,.002,"096559",40);
      for (const d of [-1,1])box(cup,[.043,0,d*.023],[.027,.009,.008],"009871");
      box(cup,[.054,0,0],[.009,.009,.043],"00a77f");
      box(cup,[-.030,0,.003],[.002,.016,.021],white);
      if(!top){
        cylinder(palm,[0,0,-.135],.036,.165,"dae5e4");
        cylinder(palm,[0,0,-.06],.039,.037,ink);
        cylinder(palm,[0,0,-.042],.037,.007,accent);
        box(palm,[0,0,-.006],[.076,.144,.066],white);
        box(palm,[0,0,.025],[.055,.125,.011],ink);
        box(palm,[.0,0,.034],[.039,.09,.008],metal);
        box(palm,[.0,0,-.04],[.064,.124,.015],"e9f0ee");
        box(palm,[-.038,0,-.01],[.002,.043,.014],accent);
      }
      for (const d of [-1,1]){
        const y=d*(s.gap*.5+.009);
        box(palm,[0,y,.053],[.029,.023,.05],"becfd3");
        box(palm,[0,y,.094],[.024,.018,.047],ink);
        box(palm,[0,y-d*.009,.103],[.021,.003,.026],accent);
      }
    }
    flush();
    // Tilt is a geometric readout for the viewer. It is never passed to the policy.
    const tilt=Math.round(Math.acos(Math.max(-1,Math.min(1,1-2*(cup[4]**2+cup[5]**2))))*180/Math.PI);
    const en=document.documentElement.lang==="en",small=this.w<260;
    const tag=(en?(small?"Tilt ":"Cup tilt  "):"杯身倾角  ")+tilt+"°";
    c.font="600 "+(small?10:11)+"px system-ui, sans-serif";
    c.textBaseline="middle";c.textAlign="left";
    const x=small?6:11, y=small?6:11,h=small?20:25;
    const width=Math.max(32,Math.min(c.measureText(tag).width+16,this.w-(small?69:95)));
    c.fillStyle="rgba(252,255,251,.91)";
    c.beginPath();c.roundRect(x,y,width,h,7);c.fill();
    c.fillStyle=tilt>=32?"#9c3f1b":"#254742";
    c.fillText(tag,x+8,y+h/2,width-14);
  }
}
class MapView extends ToolView {
  constructor(host,info){super(host,info);this.flat=true;this.mode="wide";this.canvas.classList.add("flat")}
}
