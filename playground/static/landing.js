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
    '<section><div><small>01</small><h2>从零入门</h2></div><p>先选动作，再看机器人怎么做。换个选择，比较同一起点的结局。</p>'+
    '<div><a href="#/home?task=shift&mode=coach&seed=1&at=choice">我来决定是否复测 '+ico("arrow",14)+'</a><a href="#/practice">全部练习 '+ico("arrow",14)+'</a></div></section>'+
    '<section><div><small>02</small><h2>前沿研究</h2></div><p>对照 JEPA 预测、Fast-RUA 的四次选择和几何检查，导出原始证据。</p>'+
    '<div><a id="researchLink" href="#/models?case=shift-1&view=data">检查本局证据 '+ico("arrow",14)+'</a><a href="#/fork?seed=37&frame=60">π₀.₅-JEPA 接管 '+ico("arrow",14)+'</a></div></section></section>';
}
export const helpModels='<h3>用同一帧做对照</h3><p>首页和「模型联动」里，A 路可以开关 JEPA 和 Fast-RUA，B 路始终使用记录的联动策略。按空格播放，← / → 逐帧，J 切换 JEPA，F 切换 Fast-RUA，R 回到决定。查看「模型误判」了解两次选择都错的例子。</p><p>回放使用真实模型结果和仿真轨迹。切换策略会选取同一快照下提前跑完的对应轨迹。想直接操作，点「我来选动作」进入实时仿真。现场推理只在支持的练习里手动启动。</p>';
