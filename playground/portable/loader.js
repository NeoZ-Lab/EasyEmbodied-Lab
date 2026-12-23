/* Bundled for file://. The restrictive CSP also rules out network requests. */
const $=s=>document.querySelector(s);
const $$=s=>[...document.querySelectorAll(s)];
const assets=JSON.parse($("#assets").textContent);
const menu=JSON.parse($("#settings").textContent);
$("#assets").remove();
$("#settings").remove();
const file=(text,type)=>URL.createObjectURL(new Blob([text],{type}));
function unpack(x){return Uint8Array.from(atob(x),c=>c.charCodeAt(0))}
function uncompress(name){
  if(!window.DecompressionStream)throw new Error("此浏览器不支持本地解压，请用新版 Chrome 或 Edge 打开。");
  const bytes=new Blob([unpack(assets[name])]).stream().pipeThrough(new DecompressionStream("gzip"));
  return new Response(bytes);
}
async function modules(){
  const code={};
  for(const k of ["core","three","OrbitControls","RoundedBoxGeometry","BufferGeometryUtils","viewer","ui","counter","field","schematic","audio"]){
    let source=await uncompress(k+"/js").text();
    source=source.replace(/\bfrom\s+(["'])([^"']+)\1/g,(match,q,path)=>{
      const name=path==="./three.core.js"?"core":path.split("/").at(-1).replace(".js","");
      if(code[name])return "from '"+code[name]+"'";
      return match;
    });
    code[k]=file(source,"text/javascript");
  }
  return {Stage:(await import(code.viewer)).Stage,Schematic:(await import(code.schematic)).Schematic,Audio:(await import(code.audio)).KeysAudio};
}
