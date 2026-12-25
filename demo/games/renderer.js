/* Tiny instanced WebGL2 renderer. Right-handed Z-up coordinates match MuJoCo. */
"use strict";
const G = (() => {
  const sub = (a,b) => [a[0]-b[0],a[1]-b[1],a[2]-b[2]];
  const dot = (a,b) => a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
  const cross = (a,b) => [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
  const norm = v => { const d=Math.hypot(...v)||1; return v.map(x=>x/d); };
  const at = (x=0,y=0,z=0) => [1,0,0,0, 0,1,0,0, 0,0,1,0, x,y,z,1];
  function mul(a,b) {
    const r = new Array(16);
    for (let i=0;i<16;i+=4) {
      for (let k=0;k<3;k++) r[i+k]=a[k]*b[i]+a[k+4]*b[i+1]+a[k+8]*b[i+2]+a[k+12]*b[i+3];
      r[i+3]=b[i+3];
    }
    return r;
  }
  function move(m,x=0,y=0,z=0) {
    const r=m.slice();
    for (let j=0;j<3;j++) r[j+12]+=x*m[j]+y*m[j+4]+z*m[j+8];
    return r;
  }
  function quat([w,x,y,z]) {
    const s=2/(w*w+x*x+y*y+z*z||1);
    return [1-s*(y*y+z*z),s*(x*y+w*z),s*(x*z-w*y),0,
            s*(x*y-w*z),1-s*(x*x+z*z),s*(y*z+w*x),0,
            s*(x*z+w*y),s*(y*z-w*x),1-s*(x*x+y*y),0, 0,0,0,1];
  }
  function rot(m, axis, angle) {
    const s=Math.sin(angle*.5);
    return mul(m,quat([Math.cos(angle*.5),axis[0]*s,axis[1]*s,axis[2]*s]));
  }
  const rx = (m,a) => rot(m,[1,0,0],a);
  const ry = (m,a) => rot(m,[0,1,0],a);
  const rz = (m,a) => rot(m,[0,0,1],a);
  function link(a,b) {
    const delta=sub(b.slice(12),a.slice(12)), z=norm(delta);
    const x=norm(cross(Math.abs(z[1])>.98?[1,0,0]:[0,1,0],z)), y=cross(z,x);
    const center=delta.map((v,i)=>a[12+i]+v/2);
    return [[...x,0,...y,0,...z,0,...center,1], Math.hypot(...delta)];
  }
  function geometry(kind) {
    const out=[];
    function vertex(p,n) { out.push(...p,...n); }
    function surface(nx,ny,fn) {
      for(let i=0;i<nx;i++) for(let j=0;j<ny;j++) {
        const a=fn(i/nx,j/ny), b=fn((i+1)/nx,j/ny), c=fn((i+1)/nx,(j+1)/ny), d=fn(i/nx,(j+1)/ny);
        for(const v of [a,b,c,a,c,d]) vertex(...v);
      }
    }
    const tau=Math.PI*2;
    if(kind==="ball") surface(14,10,(u,v)=>{
      const z=(v-.5)*Math.PI, n=[Math.cos(u*tau)*Math.cos(z),Math.sin(u*tau)*Math.cos(z),Math.sin(z)];
      return [n.map(x=>x*.5),n];
    });
    else if(kind==="tube"||kind==="cone"||kind==="disc") {
      const n=kind==="disc"?32:16, top=kind==="cone"?.11:.5;
      if(kind!=="disc") surface(n,1,(u,v)=>{
        const x=Math.cos(u*tau), y=Math.sin(u*tau), r=v?top:.5;
        return [[r*x,r*y,v-.5],norm([x,y,.5-top])];
      });
      for(const side of (kind==="disc"?[1]:[-1,1])) surface(n,1,(u,v)=>{
        const a=u*tau, r=v*(side>0?top:.5);
        return [[r*Math.cos(a),r*Math.sin(a),kind==="disc"?0:side*.5],[0,0,side]];
      });
    } else if(kind==="sea") surface(1,1,(u,v)=>[[u-.5,v-.5,0],[0,0,1]]);
    else {
      const round=kind==="round";
      for (let f=0;f<6;f++) surface(round?3:1,round?3:1,(u,v)=>{
        const k=f%3, p=[0,0,0];
        p[k]=f>=3?.5:-.5;
        function edge(x){ return x===0?-.5:x===1?.5:x>.5?.33:-.33; }
        p[(k+1)%3]=edge(u); p[(k+2)%3]=edge(v);
        const q=p.map(x=>Math.max(-.33,Math.min(.33,x)));
        const n=round?norm(sub(p,q)):[0,0,0];
        if(!round) n[k]=p[k]*2;
        return [round?q.map((x,i)=>x+.17*n[i]):p,n];
      });
    }
    return new Float32Array(out);
  }
  const vertex = `#version 300 es
  layout(location=0) in vec3 position;
  layout(location=1) in vec3 normal;
  layout(location=2) in mat4 model;
  layout(location=6) in vec4 pigment;
  uniform mat4 camera;
  uniform mat4 sun;
  uniform bool depthOnly;
  out vec3 world, n, lightUV, local;
  flat out vec4 color;
  void main(){
    vec4 p=model*vec4(position,1.);
    world=p.xyz;
    local=position;
    mat3 b=mat3(model);
    vec3 scale=vec3(dot(b[0],b[0]),dot(b[1],b[1]),dot(b[2],b[2]));
    n=normalize(b*(normal/scale));
    color=pigment;
    vec4 shadow=sun*p;
    lightUV=shadow.xyz*.5+.5;
    gl_Position=depthOnly?shadow:camera*p;
  }`;
  const fragment = `#version 300 es
  precision highp float;
  precision highp sampler2DShadow;
  in vec3 world, n, lightUV, local;
  flat in vec4 color;
  uniform vec3 eye;
  uniform float time;
  uniform bool depthOnly;
  uniform sampler2DShadow shadows;
  out vec4 pixel;
  vec2 hash22(vec2 p){
    vec3 p3=fract(vec3(p.xyx)*vec3(.1031,.1030,.0973));
    p3+=dot(p3,p3.yzx+33.33);
    return fract((p3.xx+p3.yz)*p3.zy);
  }
  float noise2(vec2 p) {
    vec2 a=floor(p), b=fract(p); b=b*b*(3.-2.*b);
    return mix(mix(hash22(a).x,hash22(a+vec2(1,0)).x,b.x),
               mix(hash22(a+vec2(0,1)).x,hash22(a+vec2(1)).x,b.x),b.y);
  }
  void main() {
    if (depthOnly) {if(color.w==12.)discard;pixel=vec4(1.);return;}
    vec3 L=normalize(vec3(-.5,-.36,.93)), N=normalize(n), V=normalize(eye-world);
    vec3 base=color.rgb;
    float shadow=1.;
    if(all(greaterThan(lightUV,vec3(0.))) && all(lessThan(lightUV,vec3(1.)))) {
      float bias=.00014+.00042*(1.-max(dot(N,L),0.));
      shadow=texture(shadows,vec3(lightUV.xy,lightUV.z-bias));
    }
    float light=max(dot(N,L),0.)*shadow;
    float sheen=pow(max(0.,dot(normalize(L+V),N)),36.);
    vec3 lit=base*(vec3(.50,.55,.60)+.083*N.z+vec3(.46,.42,.39)*light);
    lit+=.07*sheen*shadow+.032*pow(1.-abs(dot(N,V)),3.);
    if(color.w==1.) lit=base;
    if(color.w==12.){
      vec3 ray=normalize(world-eye);
      float high=smoothstep(.00,.50,ray.z);
      vec3 sky=mix(vec3(.89,.93,.95),vec3(.26,.62,.87),high);
      vec2 pos=ray.xy*3./max(.045,ray.z+.20);
      float cloud=noise2(pos*.76)+.44*noise2(pos*1.31)+.19*noise2(pos*3.);
      sky=mix(sky,vec3(.98,.996,1.),smoothstep(.76,1.25,cloud)*.56);
      pixel=vec4(sky,1.);return;
    }
    if(color.w==11.){
      vec2 rock=vec2(world.x+world.y*.62,world.z*1.73);
      float a=noise2(rock*1.22)+noise2(rock*5.5)*.50;
      lit=mix(base*.65,base*1.13,.4+.25*a)*(.61+.51*light+.15*N.z);
      lit=mix(lit,vec3(.33,.38,.39),smoothstep(.58,1.,1.-N.z)*.38);
      lit=mix(lit,vec3(.28,.45,.55),.23);
    }
    if(color.w==2.) {
      vec2 p=world.xy;
      float a=sin(p.x*3.7+sin(1.62*p.y+time)+time*.96);
      float b=cos(p.y*7.3-1.1*time+a+sin(p.x*1.93));
      float c=sin(p.x*7.2+p.y*3.12-time*1.33+1.7*b);
      float d=sin(p.y*21.3+p.x*4.+1.51*c+b+time*2.1);
      vec3 sea=normalize(vec3(a*.087+c*.053,b*.14+d*.062,1.));
      vec3 R=reflect(-V,sea);
      float fresnel=pow(1.-max(dot(V,sea),0.),3.);
      float sun=pow(max(0.,dot(normalize(V+L),sea)),130.);
      vec3 water=base*(.71+.19*noise2(.27*p)+.063*c+.029*d);
      lit=mix(water,vec3(.68,.83,.92),.72*fresnel);
      lit+=vec3(1.,.92,.78)*sun*.72;
      lit+=.059*pow(1.-abs(R.z),3.);
      lit*=.66+.34*shadow;
    }
    if(color.w==3.) {
      float c=mod(floor((local.x+.5)*4.)+floor((local.y+.5)*24.),2.);
      lit=mix(lit,vec3(.975),c);
    }
    if(color.w==4.) {
      float c=step(.5,fract((local.y+local.z*.26)*9.));
      lit=mix(lit,vec3(.97,.99,1.),c);
    }
    if(color.w==10.) {
      vec2 uv=world.xy;
      float noise=fract(sin(dot(floor(uv*450.),vec2(81.37,125.))) * 123.23);
      float grain=.987+.024*noise;
      float joint=smoothstep(.497,.499,abs(fract(uv.y*2.)-.5));
      lit*=grain-.06*joint;
    }
    if(color.w>=5.&&color.w<10.) {
      // Broad sky and water reflections, stronger at grazing angles.
      vec3 R=reflect(-V,N);
      float rim=pow(1.-clamp(dot(V,N),0.,1.),4.);
      vec3 env=mix(vec3(.10,.25,.27),vec3(.62,.82,.99),smoothstep(-.3,.8,R.z));
      float windowLight=smoothstep(.65,.75,R.z)*(1.-smoothstep(.80,.92,R.z));
      env+=vec3(.49,.52,.54)*windowLight;
      float spec=pow(max(0.,dot(normalize(V+L),N)),color.w==7.?145.:46.);
      float gloss=color.w==8.?.025:color.w==7.?.28:color.w==6.?.115:.15;
      float sky=.5+.5*N.z;
      vec3 ambient=mix(vec3(.29,.34,.39),vec3(.68,.76,.83),sky);
      lit=base*(ambient+.47*light);
      lit=mix(lit,env,gloss*(.42+1.5*rim+windowLight)) + spec*gloss*3.3*shadow;
      lit+=vec3(.78,.91,1.)*rim*.105;
      if(color.w==7.)lit+=.15*smoothstep(.83,1.,dot(R,normalize(vec3(.6,-.3,.7))));
      lit*=.73+.27*smoothstep(.0,.11,world.z);
    }
    float fog=smoothstep(17.,80.,length(eye-world))*(color.w>=5.?.22:.51);
    pixel=vec4(mix(lit,vec3(.73,.88,.96),fog),1.);
  }`;
  function shader(gl, type, source) {
    const sh=gl.createShader(type); gl.shaderSource(sh,source); gl.compileShader(sh);
    if(!gl.getShaderParameter(sh,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(sh));
    return sh;
  }
  // Perspective camera, or an orthographic light camera if span is supplied.
  function camera(eye,target,aspect,fov,span=0) {
    const z=norm(sub(eye,target)), x=norm(cross([0,0,1],z)), y=cross(z,x);
    const focal=span?2/span:1/Math.tan(fov*Math.PI/360), near=.04, far=145;
    const sx=focal/aspect, sy=focal;
    const d=span?-2/(far-near):-(far+near)/(far-near);
    const e=span?-(far+near)/(far-near):-2*far*near/(far-near);
    const m=[];
    for(let j=0;j<3;j++) m.push(sx*x[j],sy*y[j],d*z[j],span?0:-z[j]);
    m.push(-sx*dot(x,eye),-sy*dot(y,eye),e-d*dot(z,eye),span?1:dot(z,eye));
    return m;
  }
  function project(m,[x,y,z],w,h){
    const v=i=>x*m[i]+y*m[i+4]+z*m[i+8]+m[i+12], depth=v(3);
    return [(v(0)/depth+1)*w/2,(1-v(1)/depth)*h/2,depth];
  }
  class Renderer {
    constructor(canvas) {
      const gl=this.gl=canvas.getContext("webgl2",{antialias:true,alpha:true,preserveDrawingBuffer:false});
      if(!gl) return;
      const program=this.program=gl.createProgram();
      gl.attachShader(program,shader(gl,gl.VERTEX_SHADER,vertex));
      gl.attachShader(program,shader(gl,gl.FRAGMENT_SHADER,fragment));
      gl.linkProgram(program);
      if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));
      gl.useProgram(program);
      this.u={};
      for(const k of ["camera","sun","time","eye","depthOnly","shadows"])this.u[k]=gl.getUniformLocation(program,k);
      this.mesh={};
      for(const k of ["cube","round","tube","disc","ball","cone","sea"]) {
        this.register(k,geometry(k));
      }
      gl.bindVertexArray(null);
      const sz=this.shadowSize=1536;
      this.map=gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D,this.map);
      gl.texImage2D(gl.TEXTURE_2D,0,gl.DEPTH_COMPONENT24,sz,sz,0,gl.DEPTH_COMPONENT,gl.UNSIGNED_INT,null);
      for(const p of [gl.TEXTURE_MIN_FILTER,gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D,p,gl.LINEAR);
      for(const p of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D,p,gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_COMPARE_MODE,gl.COMPARE_REF_TO_TEXTURE);
      this.fb=gl.createFramebuffer();
      gl.bindFramebuffer(gl.FRAMEBUFFER,this.fb);
      gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.TEXTURE_2D,this.map,0);
      gl.drawBuffers([gl.NONE]);gl.readBuffer(gl.NONE);
      gl.bindFramebuffer(gl.FRAMEBUFFER,null);
      gl.enable(gl.DEPTH_TEST);
      gl.clearColor(0,0,0,0);
    }
    register(k,data) {
        const gl=this.gl,vao=gl.createVertexArray();
        gl.bindVertexArray(vao);
        gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());
        gl.bufferData(gl.ARRAY_BUFFER,data,gl.STATIC_DRAW);
        for(let i=0;i<2;i++){
          gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,3,gl.FLOAT,false,24,i*12);
        }
        const buffer=gl.createBuffer();
        gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
        for(let i=0;i<5;i++){
          gl.enableVertexAttribArray(2+i);gl.vertexAttribPointer(2+i,4,gl.FLOAT,false,80,i*16);
          gl.vertexAttribDivisor(2+i,1);
        }
        this.mesh[k]={vao,buffer,n:data.length/6,items:[],base:0};
        gl.bindVertexArray(null);
    }
    clear(all=false) {
      for(const item of Object.values(this.mesh))item.items.length=all?0:item.base;
    }
    freeze() {for(const item of Object.values(this.mesh))item.base=item.items.length;}
    add(kind,m,x,y,z,c,fx=0) {
      const a=this.mesh[kind].items;
      a.push(m[0]*x,m[1]*x,m[2]*x,0, m[4]*y,m[5]*y,m[6]*y,0,
             m[8]*z,m[9]*z,m[10]*z,0,m[12],m[13],m[14],1,
             ((c>>16)&255)/255,((c>>8)&255)/255,(c&255)/255,fx);
    }
    render(eye,target,fov,time,length,width) {
      const gl=this.gl, u=this.u, w=gl.drawingBufferWidth,h=gl.drawingBufferHeight;
      const view=camera(eye,target,w/h,fov);
      gl.uniformMatrix4fv(u.camera,false,view);
      const sun=camera([length/2-15,-10.8,27.9],[length/2,0,0],1,0,Math.max(length+7,width+11));
      gl.uniformMatrix4fv(u.sun,false,sun);
      gl.uniform3fv(u.eye,eye);gl.uniform1f(u.time,time);
      for(const {buffer,items} of Object.values(this.mesh)) {
        if(!items.length)continue;
        gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
        gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(items),gl.DYNAMIC_DRAW);
      }
      for (const depth of [true,false]) {
        gl.bindTexture(gl.TEXTURE_2D,depth?null:this.map);
        gl.bindFramebuffer(gl.FRAMEBUFFER,depth?this.fb:null);
        gl.viewport(0,0,depth?this.shadowSize:w,depth?this.shadowSize:h);
        gl.uniform1i(u.depthOnly,depth);
        gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
        for(const [key,obj] of Object.entries(this.mesh)) {
          if(!obj.items.length||(depth&&(key==="sea"||key==="ridge")))continue;
          gl.bindVertexArray(obj.vao);
          gl.drawArraysInstanced(gl.TRIANGLES,0,obj.n,obj.items.length/20);
        }
      }
      gl.bindVertexArray(null);
      return view;
    }
    inset(eye,target,fov,x,y,w,h) {
      // Use the same instance buffers, physical frame and shadow pass as the field camera.
      const gl=this.gl;
      gl.enable(gl.SCISSOR_TEST);
      gl.scissor(x,y,w,h);
      gl.viewport(x,y,w,h);
      gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
      gl.uniform3fv(this.u.eye,eye);
      gl.uniformMatrix4fv(this.u.camera,false,camera(eye,target,w/h,fov));
      for(const item of Object.values(this.mesh)) {
        if(!item.items.length)continue;
        gl.bindVertexArray(item.vao);
        gl.drawArraysInstanced(gl.TRIANGLES,0,item.n,item.items.length/20);
      }
      gl.bindVertexArray(null);
      gl.disable(gl.SCISSOR_TEST);
      gl.viewport(0,0,gl.drawingBufferWidth,gl.drawingBufferHeight);
    }
  }
  return {Renderer,at,move,quat,mul,rot,rx,ry,rz,link,project};
})();
