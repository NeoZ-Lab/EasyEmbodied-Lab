# One grasp, two choices

**Author ZZH** · [中文](#中文) · [Project](../README.md) · [Model guide](../docs/model-guide.md)

Open [index.html](index.html) in a recent browser. The English and Chinese versions share one file. You can move it anywhere and use it offline, as long as your browser supports JavaScript and gzip decompression.

## Which action would you take?

Before you click **Outcome**, pick an action. Then see what happened when the robot tried it.

| Case | What to try |
| --- | --- |
| `shift-1` | Click **See split**. The wrist camera images are old. Did showing Fast-RUA the prediction error change both votes or just one? |
| `shift-447` | Choose **JEPA only** on A. Leave B as it is. Both Fast-RUA votes agree. Which policy gets the cup? |
| `g1-6` and `g1-3` | The jaws are 114 mm apart in both cases. Compare how far the cup is off center. Why is it safe to wait in only one of these simulations? |
| `normal-1` | Try measuring again, then try the old position. Watch what happens when the second measurement gives the same target. |
| `g1-0`, `g1-2`, `g1-4` | Open **Episode**. Look for a tie, a case with no alert and a jam that cleared before the robot had to choose. |

Press Space to play or pause. Use the arrow keys to step through frames and `R` to return to the decision. On A, `J` toggles JEPA and `F` toggles Fast-RUA. Drag to rotate, scroll to zoom, or switch to 2D on a small screen.

## What your browser calculates

Each case starts at a point where we saved the simulator state and tried every available action. The [viewer](src/drawing.js) draws the gripper and nearby objects from their recorded positions and orientations. If you change the action, you see the corresponding run.

The [small JEPA predictors](../playground/static/predictor.js) run in your browser. They make 34 forecasts per case from recorded measurements. Flash and Fast-RUA answers were saved in advance.

The JSON export includes the answers. A policy under test should see only the information available before the robot made its choice.

To verify the page, run `python tools/build_demo.py --check` from the project root. Without `--check`, the [builder](../tools/build_demo.py) rebuilds the page using the records already inside it. Recreating those records requires a separate Studio archive. You can [run your own Panda simulation](../panda_lab/README.md#test-your-own-tray-disturbance) without that archive.

## 中文

**作者 ZZH** · [中文首页](../README.zh-CN.md) · [模型指南](../docs/model-guide.zh-CN.md)

双击 [index.html](index.html)，在右上角切换到中文。只要浏览器支持 JavaScript 和 gzip 解压，单独复制这个文件就可以离线用。

看结局前，先想想你会选哪个动作。

- `shift-1`　点「看分歧」。腕部相机拍的两张照片都已经有点旧了。把预测误差告诉 Fast-RUA 后，它改了几次答案？
- `shift-447`　让 A 只用 JEPA，B 保持原样。Fast-RUA 两次回答都一样，最后哪边抓稳了杯子？
- `g1-6` 和 `g1-3`　两局的夹爪都张开了 114 毫米。看看杯子各偏了多少，为什么只有一局可以继续等？
- `normal-1`　比较「重新测量」和「沿用旧位置」。第二次测到的位置没变，接下来的动作会变吗？
- `g1-0`、`g1-2` 和 `g1-4`　看每局的动作分数，找找哪局出现了平票，哪局没有报警，哪局在做决定前就已经不卡了。

按空格播放或暂停，用方向键逐帧看，按 `R` 回到做决定的那一刻。`J` 和 `F` 分别控制 A 的 JEPA 和 Fast-RUA。拖动画面可以旋转，滚轮可以缩放。手机上也可以切换到二维视图。

**浏览器算了什么？** 每个案例都从同一个仿真状态试过所有可选动作。你选哪个动作，页面就按记录的位置和姿态画出相应的轨迹。浏览器会用小型 JEPA 模型重新计算 34 次预测，Flash 和 Fast-RUA 的回答则是先前保存的。导出的 JSON 包含结局，测策略时只能把机器人当时看到的信息交给它。

在项目根目录运行 `python tools/build_demo.py --check` 核对页面。去掉 `--check`，脚本会用页面内的记录重新生成文件。要重新采集这些记录，需要单独准备 Studio 档案。你也可以[自己跑一次 Panda 仿真](../panda_lab/README.md#中文)，不用等完整档案。
