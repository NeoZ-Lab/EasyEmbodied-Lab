import {ico} from "./ui.js";

// Short descriptions for the default task cards and recorded movies.
// The live HUD reads the current mode and observation, including manual takeover.
const roles={
  home:"状态 JEPA · 可选 Fast-RUA",
  fingers:"手指 JEPA × Fast-RUA",
  fork:"π₀.₅-JEPA × Fast-RUA",
  arm:"状态 JEPA 旁观 · 反馈控制",
  go2:"状态 JEPA 旁观 · 步态网络",
  g1:"状态 JEPA 旁观 · 步态网络",
  piano:"JEPA 与节拍检查",
  fixcup:"离场测量 · 局部重抓",
  upright:"杯体姿态 · 几何检查",
  relay:"踏板信号 · 双机控制",
  supper:"夹持与门位检查",
  octaves:"触键反馈 · 节拍控制",
  store:"地图更新 · 路径规划",
  search:"颜色观测 · 路径规划",
  pallet:"车速反馈 · 松手规则"
};
export const role=id=>roles[id]||"局部控制";
export function landing(){
  return '<section id="firstExperiment" aria-label="可交互模型实验"><div id="mlBusy"><i class="spinner"></i>读取模型对照</div></section>'+
    '<section class="labRoutes" aria-label="探索路线">'+
    '<section><div><small>01</small><h2>从零入门</h2></div><p>如果是你，会照原来的位置抓，还是再看一眼？两种选法都能从同一刻试。</p>'+
    '<div><a href="#/home?task=shift&mode=coach&seed=1&at=choice">我来决定是否复测 '+ico("arrow",14)+'</a><a href="#/practice">全部练习 '+ico("arrow",14)+'</a></div></section>'+
    '<section><div><small>02</small><h2>前沿研究</h2></div><p>对照 JEPA 的预测和 Fast-RUA 的四次投票，看看控制器采纳了哪个动作。可以导出这局记录。</p>'+
    '<div><a id="researchLink" href="#/models?case=shift-1&view=data">查看这局的模型记录 '+ico("arrow",14)+'</a><a href="#/fork?seed=37&frame=60">π₀.₅-JEPA 接管 '+ico("arrow",14)+'</a></div></section></section>';
}
export const helpModels='<h3>从哪一帧开始比较？</h3><p>在首页或「模型联动」里，A 可以单独开关 JEPA 和 Fast-RUA。B 一直用原来的组合，方便对照。先试试「模型误判」，看两次建议都错了会怎样。空格播放，← / → 逐帧看，J 切换 JEPA，F 切换 Fast-RUA，R 回到做决定的那一帧。</p><p>切换策略时，页面会播放从同一个起点跑好的仿真记录。点「我来选动作」可以自己操作。部分练习也能现场运行模型，需要手动开启。</p>';
