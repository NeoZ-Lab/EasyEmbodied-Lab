import {$,$$,app,ico,ftime} from "./ui.js";
import {annotateVideo} from "./filmNotes.js";
const movies={
  models:["JEPA × Fast-RUA 联动","四个实测分叉，每段在关键帧暂停说明。画面标注了仿真倍速，预案和投票来自真实记录。","models?case=shift-1","home"],
  highlights:["六项演示合辑","六项任务的实际运行片段，原速剪辑。最后一段钢琴按物理触键事件合成声音。","pair","go2"],
  extended:["仓库、厨房和琴房","Go2 重算路线，G1 寻找地标、推车、开柜取杯和换位演奏。保留实际速度，末段完整演奏《折光》。","g1?task=kitchen-full","supper"],
  fingers:["G1 夹稳了吗","闭爪遇阻，先等 0.72 秒，再把杯子从柜里取出来。可在同一决定点选择直接抬手或重新定位。","g1?task=kitchen-watch&mode=coach&seed=0&at=choice","fingers"],
  fixcup:["G1 离场复查","放稳的杯子被碰离垫心，柜门仍然合格。重新抓取，再做一次俯视测量，只修正杯位。","g1?task=kitchen-restore&mode=coach&seed=0&at=choice","fixcup"],
  upright:["G1 扶起倒杯","37 秒时杯子被撞倒。G1 主动推开已合好的滑门，侧夹转腕，扶正后再关一次。全程保持同一物理状态。","g1?task=kitchen-right&mode=coach&seed=0","upright"],
  supper:["开柜取杯与二次恢复","G1 从过道出发，拨开滑门，夹空后补抓，柜门弹开后保住已放好的杯子，再退回过道。","g1?task=kitchen-full","supper"],
  pallet:["推车入库","阻力突然增大。G1 根据测得的车速估算滑行距离，放开推杆。","g1?task=cart-drag","pallet"],
  relay:["双机过闸","Go2 离开踏板后重新开门，G1 到达闸口发出信号，两台机器人接力通过。","g1?task=relay-slip&mode=source","relay"],
  store:["临时货箱","Go2 看到了初始地图中没有的货箱，换路后抵达青色地标。","go2?task=hall","store"],
  search:["寻找青色地标","三个候选位置已知，颜色需要走近才能辨认。G1 连续排除两个地点。","g1?task=search","search"],
  octaves:["四个八度","从 E2 到 E6 的 49 个音，先白键再黑键。双手在演奏中多次重新定位。","piano?task=spectrum","octaves"],
  encore:["双手换位 · 折光","短延迟时补弹，长延迟时放弃过期的音，在下一拍回来。按键音来自实际仿真。","piano?task=crossfade","encore"],
  fork:["抓取分叉","初态 37，三条轨迹从第 80 步开始分开，右下角是对应的腕部画面。","fork?seed=37","fork"],
  arm:["抽屉、柜门与按键","抽屉在抬手时缩回。检查真实行程，补拉一次再继续。","arm?task=jam","arm"],
  go2:["路口复查","中路和左路封闭。Go2 观察后从右侧通过。","go2?task=normal","go2"],
  g1:["绕行与触发面板","G1 沿同一路线前进，按下橙色按钮后收回右手。","g1?task=normal","g1"],
  home:["取杯与离场复查","托盘滑动，柜门弹开。两次恢复都在同一物理回合中完成。","home?task=routine","home"],
  piano:["双手合奏 · 远岸","十指控制固定手位，音频来自实际琴键行程触发的事件。","piano?task=normal","piano"],
  stance:["一步之外","第一次没有碰到面板，调整站位再伸手。","g1?task=offset","g1"],
  transfer:["测距失效后","初态 7004，G1 使用从 Go2 学到的复查阈值。","g1?task=far&seed=7004&mode=source","g1"],
};
export function show(conf){
  const choice=new URLSearchParams(location.hash.split("?")[1]||"").get("show");
  const list=Object.keys(movies).filter(k=>k==="models"||conf.movies.includes(k));
  const active=list.includes(choice)?choice:list[0];
  const coverFor=k=>conf.thumbs.includes(k)?k:({store:"go2",supper:"g1",pallet:"g1",search:"g1",octaves:"piano",encore:"piano"}[k]||"g1");
  const [title,about,link,image]=movies[active],cover=coverFor(image);
  const src=active==="models"?"/showcase/models/EasyEmbodied-Lab.mp4":"/showcase/"+active+".mp4";
  document.title=title+" · 演示片 · EasyEmbodied Lab";
  app.className="frame films";
  app.innerHTML='<div class="taskHead"><div class="taskStart"><a class="icon square" href="#/tasks" aria-label="返回任务库">'+ico("back")+'</a><div><div class="titleRow"><h1>'+title+'</h1><span class="ver">'+(active==="models"?"900p":"720p")+'</span></div><p>由仿真轨迹生成，可保存到本机播放。</p></div></div><a class="btn sm" href="'+src+'" download="EasyEmbodied-Lab-'+active+'.mp4">'+ico("export",16)+'保存视频</a></div>'+
    '<div class="screening"><div class="panel feature"><video id="movie" src="'+src+'" controls playsinline poster="/gallery/'+cover+'.webp" preload="metadata"></video>'+
    '<div id="movieErr" hidden>当前浏览器无法解码这段视频。可以保存到本机播放。</div>'+
    '<div class="filmNote" id="filmNote"></div><div class="synopsis"><p>'+about+'</p><a class="btn green" href="#/'+link+'">'+(active==="models"?"打开可玩实验":active==="highlights"?"试试双路对照":"进入同一任务")+ico("arrow",16)+'</a></div></div>'+
    '<section class="panel playlist"><h2>演示片</h2>'+list.map((k,i)=>'<a href="#/films?show='+k+'" '+(k===active?'aria-current="page"':'')+'><img src="/gallery/'+coverFor(movies[k][3])+'.webp" alt=""><span>'+movies[k][0]+'</span>'+(k===active?ico("play",15):ico("chevron",14))+'</a>').join("")+'</section></div>'+(conf.offline?'<p class="filmTip"><a href="/download/replay" download class="btn sm">'+ico("export",16)+'离线三维回放</a> 不方便持续连接服务器时，保存单个 HTML 文件即可切换视角、逐帧比较。</p>':'');
  const video=$("#movie");
  const release=annotateVideo(video,active,$("#filmNote"));
  const pause=()=>video.pause();
  video.onerror=()=>{$("#movieErr").hidden=false};
  video.onloadedmetadata=()=>{$(".feature video").title=title+" · "+ftime(video.duration)};
  video.play().catch(()=>{});
  return {pause,dispose(){release();pause();video.onerror=null;video.removeAttribute("src");video.load()},
    key(e,down){
      if(!down||e.repeat||e.target===video||e.key!==" ")return false;
      if(video.paused)video.play().catch(()=>{});else pause();
      return true;
    }};
}
