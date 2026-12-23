const $ = s => document.querySelector(s);
const words = {
  "根据仿真位姿重绘": "Motion drawn from recorded poses",
  "第一次玩": "First try",
  "关于离线版": "How to play",
  "从仿真入门到前沿实验": "From simulation basics to frontier research",
  "取杯前，杯子滑开了。先点「看分歧」，再看结局。把 A 的 JEPA 打开，关掉 Fast-RUA，再试一次。第四局里，两次模型建议都错了。":
    "The cup moved before the grasp. Choose See split, then Outcome. Turn on JEPA and turn off Fast-RUA on A. Try again. In the fourth example both votes are wrong.",
  "空格播放，左右键逐帧，J 与 F 开关模型，R 回到决定。拖动画面可以旋转，滚轮可以缩放。":
    "Press Space to play, arrows to step, J and F to toggle the models and R to return to the decision. Drag to rotate or scroll over the scene to zoom.",
  "我看到的是什么": "What is running?",
  "画面按实测位姿绘制，只画工具和任务物体。杯子姿态、夹爪开度和结局来自相同初始状态的 MuJoCo 分支。图示隐去了机器人身体和部分家具。":
    "The diagrams show the tool and task objects. Cup poses, gripper openings and outcomes come from MuJoCo runs that share a starting state. Robot bodies and some furniture are omitted.",
  "浏览器使用自研的小型 JEPA 权重，从观测和控制指令复算 34 帧预测。Flash 预案和 Fast-RUA 候选分数来自实录。切换策略会切换已模拟过的分支。":
    "Your browser runs the lab’s small JEPA predictors on recorded observations and controls for 34 frames. Flash plans and Fast-RUA scores are recorded. Changing policies selects an existing branch.",
  "这八个例子经过挑选。总表覆盖 108 个决策点。每个 G1 初态重复五种条件。导出的记录含结局，研究时请只向策略传递决定前可见的信息。":
    "These eight cases were selected for teaching. Tables cover 108 decisions. Each G1 starting state has five conditions. Exports include answers. Give your policy only the evidence available at decision time.",
  "仿真夹爪和杯子": "Simulated gripper and cup",
  "离线模型对照": "Offline comparison",
  "作者ZZH": "Author ZZH",
  "关闭": "Close",
};
initI18n(modelEn, words);
const params = new URLSearchParams(location.search);
const payload = JSON.parse($("#lab-records").textContent);
$("#lab-records").remove();
async function unpackPacket(source) {
  if (!window.DecompressionStream) throw new Error("Open with a recent browser that supports gzip.");
  const bytes = Uint8Array.from(atob(source), c => c.charCodeAt(0));
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
  return new Response(stream).json();
}
const predictors = new Map();
try {
  const room = new ModelRoom({
    root: $("#app"), config: payload.config, online: false, Stage: ToolView, Sketch: MapView,
    lite: params.get("lite") === "1", chapter: params.get("case"), compare: params.get("a"),
    help: () => $("#modelHelp").showModal(), mesh: name => name,
    read: key => unpackPacket(payload.cases[key]),
    async predict(c) {
      if (!predictors.has(c.scene)) {
        const layers = await unpackPacket(payload.weights[c.scene]);
        predictors.set(c.scene, mlForecastModel(layers));
      }
      return verifyJEPA(predictors.get(c.scene), c.samples, c.hand, c.latent,
                        c.hand ? c.evidence.ratio : c.evidence.peak);
    },
  });
  $("#dismiss").onclick = () => $("#modelHelp").close();
  window.addEventListener("keydown", e => {
    if ($("#modelHelp").open || e.altKey || e.metaKey || e.ctrlKey ||
        e.target.matches("input,select,textarea") || (e.key === " " && e.target.closest("button"))) return;
    if (room.key(e, true)) e.preventDefault();
  });
  window.addEventListener("pagehide", e => {if (e.persisted) room.pause(); else room.dispose()});
} catch (e) {
  $("#app").textContent = "Could not load this file. 无法加载离线文件。 " + e.message;
}
