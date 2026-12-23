
const modelRoot=$("#app");
try{
  const lib=await modules();
  const query=new URLSearchParams(location.search);
  const detectors=new Map();
  const room=new ModelRoom({
    async predict(c){
      if(!detectors.has(c.scene)){
        const coeff=await uncompress(c.scene+"/predictor").json();
        detectors.set(c.scene,mlForecastModel(coeff));
      }
      return verifyJEPA(detectors.get(c.scene),c.samples,c.hand,c.latent,c.hand?c.evidence.ratio:c.evidence.peak);
    },
    root:modelRoot,config:menu,online:false,
    Stage:lib.Stage,Sketch:lib.Schematic,
    lite:query.get("lite")==="1",chapter:query.get("case"),compare:query.get("a"),
    help:()=>$("#modelHelp").showModal(),packReader:id=>uncompress(id+"/pack"),
    mesh:key=>key,read:key=>uncompress(key).json()
  });
  $("#dismiss").onclick=()=>$("#modelHelp").close();
  window.addEventListener("keydown",e=>{
    if($("#modelHelp").open||e.altKey||e.metaKey||e.ctrlKey||e.target.matches("input,select,textarea"))return;
    if(room.key(e,true))e.preventDefault();
  });
  window.addEventListener("pagehide",()=>room.dispose(),{once:true});
}catch(e){
  modelRoot.textContent="未能打开离线实验。"+e.message;
}
