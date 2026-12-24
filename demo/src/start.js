const $ = s => document.querySelector(s);
const words = {
  "根据仿真记录绘制": "Drawn from recorded poses",
  "第一次试，先看这里": "Try a grasp",
  "关于离线版": "How to play",
  "从仿真入门到前沿实验": "From simulation basics to frontier research",
  "先别看结局。杯子刚滑了一下，你会让机械臂再看一眼吗？点「看分歧」，再看结果。打开 A 的 JEPA，关掉 Fast-RUA，试试第 4 个案例。": "The cup just moved. Would you ask the arm to check again? Click See split before you look at the outcome. In case 4, try turning JEPA on and Fast-RUA off for A.",
  "空格播放或暂停，左右键逐帧看，R 回到做决定的那一帧。J 控制 A 的 JEPA，F 控制 A 的 Fast-RUA。拖动旋转，滚轮缩放。": "Press Space to play or pause, use the arrows to step through frames and press R to return to the decision. J toggles JEPA on A and F toggles Fast-RUA. Drag to rotate and scroll to zoom.",
  "哪些是现在算的？": "What runs in this browser?",
  "每次都从同一个 MuJoCo 仿真状态开始。画面按记录重现夹爪和杯子的动作。为了看得清楚，省略了机器人身体和部分家具。": "Each run starts from the same MuJoCo state. We draw the gripper and cup from recorded poses and leave out the robot’s body and some furniture so you can see the grasp.",
  "浏览器用记录的观测和指令重新做 34 次 JEPA 预测。Flash 的计划和 Fast-RUA 的分数已经存好。换一种策略，就会看到它选的动作在仿真里产生了什么结果。": "The browser uses the recorded observations and commands to make 34 new JEPA predictions. We saved the Flash plan and Fast-RUA scores in advance. Changing a policy shows the recorded run for its chosen action.",
  "这里选了 8 个教学案例。下方的统计表覆盖 108 次决定，G1 的每个起点各测了 5 种情况。导出的文件里有结局，测试策略时只把做决定前能看到的信息交给它。": "We picked 8 cases for this lesson. The full tables cover 108 decisions, with 5 conditions per G1 start. Exports include outcomes. Give your policy only what the robot could see before it chose.",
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
