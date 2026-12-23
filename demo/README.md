# The eight-case experiment

**Author ZZH** · [中文](#中文) · [Project](../README.md) · [Model guide](../MODEL_GUIDE.en.md)

Open [index.html](index.html) from a downloaded copy in a recent browser. You can move that file on its own. It needs JavaScript and built-in gzip decompression. It works without a web server and makes no API requests. The page starts in English. The language button also works offline.

## Make a prediction before clicking Outcome

| Case | Try this | Question |
| --- | --- | --- |
| `shift-1` | Select **See split**. Watch the old wrist views, the spike and both menu orders. | Which vote changed when the error became visible? |
| `shift-447` | Choose **JEPA only** on A. Keep the combined policy on B. | When does a unanimous vote override a useful alert? |
| `g1-6` and `g1-3` | Compare the identical 114 mm gap and the signed offsets. | Why does the controller accept one hold and reject the other? |
| `normal-1` | Compare a rescan with the original target. | Can two different decisions produce the same motion? |
| `g1-0`, `g1-2`, `g1-4` | Open **Episode** and inspect the tool scores. | How do ties, a quiet detector and a cleared jam affect the decision? |

Space plays or pauses, the arrow keys step through frames, `J` and `F` toggle JEPA and Fast-RUA on A and `R` returns to the decision. Drag to rotate and scroll to zoom. Try the 2D view on a small device.

## What travels with the file

The local [renderer](src/drawing.js) draws a simplified scene from measured rigid-body positions and orientations. The [predictor code](../playground/static/predictor.js) recomputes 34 forecasts from bundled measurements and small state or gripper predictors for each case. The large-model decisions are recorded. The interactive comparisons choose between measured continuations. Exported JSON includes the outcomes, so keep the full export away from a policy under test.

Run `python tools/build_demo.py --check` from the repository root. [The builder](../tools/build_demo.py) combines the teaching shell, shared viewer code and embedded records. Running without `--check` updates the page from its current packets. Regenerating those packets from raw state requires a separate Studio recording archive. You can independently [run new Panda trajectories](../panda_lab/README.md#test-your-own-tray-disturbance).

## 中文

**作者ZZH** · [中文首页](../README.zh-CN.md) · [模型指南](../MODEL_GUIDE.md)

下载后在本地双击 [index.html](index.html)，右上角切换中文。可以单独复制此文件。使用支持 JavaScript 与内置 gzip 解压的近期浏览器，无需服务器或 API。

- `shift-1` 先看旧腕部图像，再点「看分歧」。加入预测误差后，改变的是哪一票？
- `shift-447` 让 A 只用 JEPA，对照 B 的联动决策。两次模型建议都一样，为什么仍会错？
- `g1-6` 和 `g1-3` 的指距都是 114 毫米。比较杯位偏移，解释为什么同样建议等待，一次通过，一次被否决。
- `normal-1` 观察复测和沿用旧位置的轨迹。其余三局 `g1-0`、`g1-2`、`g1-4` 用来检查同分、未触发报警和阻塞已解除的情况。

空格播放或暂停，方向键逐帧，`J` 和 `F` 切换 A 的两种模型，`R` 回到决策时刻。拖动旋转，滚轮缩放。手机上也能切换二维视角。

画面按仿真实测位姿绘制，浏览器从每局的测量数据重新计算 34 帧预测。大模型选择来自实录。导出的 JSON 含结局，评测策略时不要将整份导出记录作为输入。在仓库根目录运行 `python tools/build_demo.py --check` 核对文件。去掉 `--check` 可从当前嵌入的数据包重新构建页面。从头生成这些数据包需要 Studio 记录，但可以独立[运行新的 Panda 轨迹](../panda_lab/README.md#中文)。
