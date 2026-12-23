// Highlights and extended use the cut list in film.py. Times here are chapter
// boundaries in the edited files. Task films use uncut 25 Hz simulation time.
const highlights=[[0,"fork"],[8.60,"arm"],[17.84,"go2"],[25.84,"g1"],[31.40,"stance"],[36.44,"home"],[51.36,"piano"]];
const extended=[[0,"store"],[11.12,"search"],[22.52,"pallet"],[29.80,"supper"],[63.32,"encore"]];
const modelChapters=[
  [0,"shift-1","01　杯位滑动","JEPA 峰值改变了倒序建议。意见分歧后，B 用阈值复测。"],
  [20.40,"g1-6","02　短时卡住","B 采用再夹 0.72 秒的建议。两路都成功，几何基线也会这样做。"],
  [41.12,"g1-3","03　几何否决","偏移超过 42 mm，程序拒绝了两次相同的建议。"],
  [61.84,"shift-447","04　联动误判","B 采纳沿用旧杯位的建议。只用 JEPA 反而救回了这一局。"]
];
const notes={
  fork:["π₀.₅-JEPA × Fast-RUA","第 60 步，预测和爪宽偏差触发接管。Fast-RUA 选回抓技能。之后三路在相同状态下比较交还方式。","fork?seed=37&frame=60"],
  fingers:["手指 JEPA × Fast-RUA","第 546 帧，闭爪偏差超限。Fast-RUA 两次选继续夹紧，几何检查通过。一个顺序出现同分。","models?case=g1-0"],
  home:["状态 JEPA × 复测规则","本片使用 Flash 预案。第 186 帧复测杯位，由 JEPA 阈值放行。Fast-RUA 未参与本片，可另看同类任务的联动对照。","models?case=shift-1"],
  piano:["JEPA × 节拍检查","第 96 和 224 帧误差超限，控制器按剩余节拍决定补音或跳过。Flash 预选限时策略，未调用 RUA。","pair?case=notes"],
  arm:["行程检查","Flash 预选复查方案。实际滑轨行程决定是否补拉，JEPA 只记录偏差，未调用 RUA。","pair?case=stroke"],
  go2:["局部测距与步态网络","Flash 预选转身复查，路口选择来自局部测距。JEPA 只观测，未调用 RUA。","pair?case=route"],
  g1:["步态网络与接触反馈","Flash 预选路线复查。局部测距决定绕行，接触信号决定按键。JEPA 只观测，未调用 RUA。","g1?task=normal"],
  stance:["站位复查","右手没碰到按钮，控制器让身体前移。JEPA 只记录偏差，未调用 RUA。","pair?case=steps"],
  transfer:["Go2 → G1","迁移的是测距时效阈值。局部策略决定是否复查路线，未调用 RUA。","g1?task=far&seed=7004&mode=source"],
  upright:["杯体姿态与几何检查","先移开把手，再侧夹转腕。顺序由几何规则决定，JEPA 和 RUA 都没有选择这个动作。","g1?task=kitchen-right&mode=coach&seed=0&at=choice"],
  fixcup:["离场检查","复用家务预案。杯位与门位置决定重做哪一步。JEPA 和 RUA 未选择离场动作。","pair?case=restore"],
  supper:["双指接触与门位反馈","复用家务预案。接触和门位驱动补抓与补关门。这里没有调用手指 JEPA 和 RUA 选动作。","pair?case=supper"],
  relay:["双机控制","踏板、门状态和通信延迟决定交接时机。本片没有让 JEPA 或 RUA 选择动作。","pair?case=signal"],
  search:["地标搜索","在候选位置测颜色，局部规划器决定下一站。JEPA 和 RUA 没有选择路径。","g1?task=search"],
  store:["地图更新","局部地图记录新路障，路径规划器重新选路。JEPA 和 RUA 没有选择路径。","go2?task=hall"],
  pallet:["车速与滑行距离","控制器按车速和阻力估计松手时机。JEPA 和 RUA 没有选择动作。","pair?case=dock"],
  octaves:["音符与手位","按乐谱移动双手，用琴键行程确认触键。换位与重入由节拍规则控制，未使用 RUA。","pair?case=octaves"],
  encore:["节拍与重入","由节拍与手位规则决定能否赶上下一拍，JEPA 只观测，未调用 RUA。","pair?case=tempo"]
};
const marks={fingers:[546/25,"跳到闭爪判断"],home:[186/25,"跳到复测"],piano:[96/25,"跳到漏键"],fork:[60/20,"跳到接管"]};
export function annotateVideo(video,id,host){
  const list=id==="highlights"?highlights:id==="extended"?extended:null;
  let shown=null;
  function update(){
    if(id==="models"){
      const [t,key,title,body]=modelChapters.findLast(([x])=>video.currentTime+.0001>=x);
      if(shown===key)return;
      shown=key;
      host.innerHTML='<section><b>'+title+'</b><p>'+body+'</p><div class="filmSteps">'+modelChapters.map(([at,k,label])=>'<button data-clip="'+at+'" class="btn sm'+(key===k?" tinted":"")+'" aria-pressed="'+(key===k)+'">'+label+'</button>').join("")+'</div></section><a class="btn green" href="#/models?case='+key+'">亲自对照这一局 ↗</a>';
      for(const b of host.querySelectorAll("[data-clip]"))b.onclick=()=>{
        video.currentTime=Number(b.dataset.clip);
        video.play().catch(()=>{});
      };
      return;
    }
    const item=list?list.findLast(([t])=>video.currentTime+.0001>=t)[1]:id;
    if(shown===item||!notes[item])return;
    shown=item;
    const [title,note,link]=notes[item];
    const mark=marks[id];
    host.innerHTML='<section><b>'+title+'</b><p>'+note+'</p></section><div>'+
      (mark?'<button class="btn sm">'+mark[1]+'</button>':'')+
      '<a class="btn sm" href="#/'+link+'">'+(item==="home"?"另看联动实验 ↗":item==="fork"||item==="fingers"?"看模型证据 ↗":"打开任务对照 ↗")+'</a></div>';
    if(mark)host.querySelector("button").onclick=()=>{video.pause();video.currentTime=mark[0]};
  }
  video.ontimeupdate=update;
  video.onseeked=update;
  update();
  return ()=>{video.ontimeupdate=null;video.onseeked=null};
}
