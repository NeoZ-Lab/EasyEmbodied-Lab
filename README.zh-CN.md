# EasyEmbodied Lab

**从仿真入门到前沿实验** · **作者 ZZH** · [English](README.md)

[平台实验](#平台实验) · [游戏](#游戏) · [演示视频](#演示视频) · [打开演示](#打开演示) · [实验结果](#实验结果) · [模型怎样参与决策](#模型怎样参与决策) · [项目规划](#项目规划) · [入门教程](#入门教程) · [100 个学习仓库](#100-个学习仓库)

EasyEmbodied Lab 是一个开源的具身智能仿真实验平台。你可以让机器人从同一个起点试两次，只改一个决定，看看任务能不能完成。

[下载项目 ZIP](https://github.com/NeoZ-Lab/EasyEmbodied-Lab/archive/refs/heads/main.zip) 并解压。打开 [`demo/index.html`](demo/index.html) 试一次抓杯，或打开 [`studies/index.html`](studies/index.html) 对比 **13 组实验、38 张结果表**。两页都能离线使用，不需要显卡或 API 密钥，右上角可切换中文。

## 平台实验

夹爪正要下落，托盘滑了约 **34 毫米**。**照原来的位置抓，还是停下来再量一次？**

[![左边是 Franka Emika Panda，右边是 Seeed reBot Arm B601-DM。两台沿用旧杯位都抓空，复测后都把杯子放上了杯垫。](docs/media/videos/panda-rebot-zh.webp)](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/panda-rebot.mp4)

[**观看双机对照 · 16 秒**](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/panda-rebot.mp4) · [用 CPU 复现实验](docs/tray-shift.zh-CN.md) · [自己渲染一帧](docs/simulation-films.zh-CN.md)

左边是 **Franka Emika Panda**，右边是 **Seeed reBot Arm B601-DM**。留意杯口，第一次两台都把一根夹指伸进了杯子。各自回到同一个 MuJoCo 分叉点再量一次，两台都能把杯子提起来，放稳在杯垫上。预览为两倍速。

**另一组 [Panda 抓杯实验](panda_lab/README.md#中文)**测了 24 次杯子移动的情况。照旧位置抓成功了 **17 次**。用 JEPA 的预测误差决定何时复测，**24 次都成功**。每次都复测也能全部成功。那么，有哪些复测可以省下来？[查看模型当时的输入和判断](docs/media/decision-zh.png)。

| 实验 | 可以改什么 | 实际结果 |
| --- | --- | --- |
| [Fast-RUA 和 JEPA](docs/rua-calibration.zh-CN.md) | 换两种规则，决定抓杯前要不要重新测量。 | 两种方法在 120 个新起点都成功了。把杯子位移告诉 Fast-RUA，校准后需要复测 **92 次**。直接用校准过的 JEPA 阈值，只需复测 **58 次**。 |
| [V-JEPA 2.1 位移预测](docs/jepa-forecast.zh-CN.md) | 给模型看四帧画面，预测 480 毫秒后杯面中心的位置。 | 测了 320 例。V-JEPA 平均误差 **3.22 毫米**，直接用像素预测是 **2.60 毫米**。 |
| [SmolVLA 相机遮挡](docs/vla-inputs.zh-CN.md) | 固定指令和随机噪声，分别遮住前视相机、腕部相机。 | 24 帧画面，每帧比较前 10 步，共 240 条指令。遮住前视相机时，夹爪指令变号 **17 次**，遮住腕部相机时变号 **89 次**。这里只看预测，没执行动作。 |
| [SmolVLA 在 LIBERO 中执行任务](docs/vla-study.zh-CN.md) | 让机器人每执行 5、10 或 25 步就重新规划。 | 三组都成功 **8/12**。从 10 步改成 25 步，有一局转败为胜，另一局恰好相反。 |
| [OpenPI 两套权重](docs/pi-study.zh-CN.md) | 从相同的六个起点抓碗，分别试无遮挡和短时遮挡。 | π₀.₅ 成功 **10/12**，π₀.₅-JEPA 成功 **12/12**。两次改善都在起点编号 42。两套权重的训练设置不同，还不能单独归功于 JEPA。 |
| [G1 钢琴补按](docs/piano-rl.zh-CN.md) | 让琴键卡住或丢掉一条指令，比较 GRU、PPO 和只看触键与时间的规则。 | 冻结的 GRU-17 通过 **279/384** 组压力测试，加上 PPO 后每个种子都通过 **380/384**。三个训练种子下，简单规则都做出了和 PPO 相同的动作。 |

[交互图表](studies/index.html)展示的是已有结果。想改输入、重跑模型，点表格里的实验名查看运行方法。[查看八项独立 GPU 实验](docs/phase4.zh-CN.md#分开阅读各条实验路线) · [下载汇总数据](studies/summary.json)

## 游戏

**男模女模向前冲**支持 2–12 台机器人同时起跑。十个大模型指挥 Go2 和 G1 跑十条赛道。最后一场，两台 G1 同时踩板，冲线只差 **2 毫秒**。

[![带模型名牌的 Go2 通过横风桥，G1 推车入坞、按序开锁。](docs/media/model-rush.webp)](demo/games/index.html)

[下载 ZIP](https://github.com/NeoZ-Lab/EasyEmbodied-Lab/archive/refs/heads/main.zip)，解压后双击 `demo/games/index.html`。同一批选手在经典五场完赛 **49/50**，进阶五场完赛 **27/50**。点「终点判读」逐步检查躯干过线位置，再看全场换道后谁先到。[15 场实录都可离线观看](demo/games/README.md#中文)。

想亲自指挥一台机器人，或让模型重新比赛，按[游戏指南](docs/games.zh-CN.md)安装独立 CPU 环境。无需完整 Studio 资源包。

## 演示视频

点击预览可打开或下载 MP4。两段标有 ♫ 的视频里，G1 会照着乐谱自动演奏。控制器根据琴键按下的深度判断有没有按到，视频里的琴声由实际触键记录合成。

| [**G1 自动弹奏《折光》** · 22 秒 ♫](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/g1-refraction.mp4) | [**Go2 和 G1 配合过闸** · 17 秒](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/go2-g1-gate.mp4) |
| :--- | :--- |
| [![G1 双手沿键盘换位，从白键移到黑键](docs/media/videos/g1-refraction-zh.webp)](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/g1-refraction.mp4) | [![Go2 重新踩住踏板，G1 穿过闸门走向开关](docs/media/videos/go2-g1-gate-zh.webp)](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/go2-g1-gate.mp4) |
| G5 晚了 80 毫秒，G1 还来得及补弹。下一次琴键卡得更久，它跳过 F♯4，赶上了下一拍。 | Go2 一松开踏板，闸门就落了下来。它退回去踩住踏板，等 G1 穿过闸门按下开关。 |
| [**G1 夹爪卡住了** · 16 秒](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/g1-grip-check.mp4) | [**G1 扶起倒下的杯子** · 25 秒](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/g1-cup-recovery.mp4) |
| [![受阻的夹爪继续闭合，夹住杯子后才抬离层板](docs/media/videos/g1-grip-check-zh.webp)](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/g1-grip-check.mp4) | [![G1 从侧面夹住横倒的杯身，转腕扶正](docs/media/videos/g1-cup-recovery-zh.webp)](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/g1-cup-recovery.mp4) |
| 到 **0:06**，JEPA 发现夹爪状态和预测不符。Fast-RUA 建议多夹 0.72 秒，控制器检查夹爪和杯子的相对位置后采纳了建议。[看两次投票](docs/model-guide.zh-CN.md#八个例子逐个看) | 门把手挡住了手腕。G1 先把滑门移开，再从侧面夹住杯身，转动手腕把杯子扶正。 |
| [**G1 自动弹奏《四个八度》** · 16 秒 ♫](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/g1-four-octaves.mp4) | [**Panda 补关柜门** · 29 秒](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/panda-kitchen.mp4) |
| [![两手从键盘两端向中间移动，换位弹奏黑白键](docs/media/videos/g1-four-octaves-zh.webp)](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/g1-four-octaves.mp4) | [![Panda 把杯子放稳，柜门弹开后只重新关门](docs/media/videos/panda-kitchen-zh.webp)](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/panda-kitchen.mp4) |
| 注意右下角的小键盘。G1 的双手沿键盘换位，从 E2 到 E6，49 个音高都弹到了。 | 托盘滑动后，JEPA 提醒机械臂重新测量。后来柜门弹开，Panda 只把门关好，没有再碰已经放稳的杯子。 |

上面六段视频用 Studio 记录的位姿重新渲染。夹爪检查在决策时定格两秒，扶杯片段做了节选。解压后打开 [`demo/videos.html`](demo/videos.html)，可以看全部七段影片、跳到关键时刻或切换中英文。首页的托盘实验还能在仿真时间 **3.84 秒**切换 A 和 B，对照夹指位置。[查看场景制作说明](docs/simulation-films.zh-CN.md)。

## 打开演示

| 想试什么 | 实验入口 | 需要准备什么 |
| --- | --- | --- |
| 回看抓取和接管 | [8 个抓杯案例](demo/README.md#中文) · [VLA 接管对照](vla_lab/analysis.html) · [复核指南](vla_lab/README.md#中文) | 浏览器即可。VLA 实验用 72 局 LIBERO 记录比较 13 种策略和 11 种调用预算。 |
| 重新模拟抓杯或弹琴 | [Panda 抓取](panda_lab/README.md#中文) · [G1 钢琴](docs/piano-setup.zh-CN.md) · [五键策略](examples/keys.py) | CPU、MuJoCo 和机器人模型文件。配好 Panda 环境后运行 `python -m panda_lab`。 |
| 自己换指令、遮相机 | [SmolVLA 现场推理](docs/vla-live.zh-CN.md) | 准备好本地权重和已存观测，就能用 CPU 重新预测动作。此页不驱动机械臂。 |
| 让 VLA 控制机械臂 | [LeRobot + LIBERO](docs/lerobot-libero.zh-CN.md) · [原版 LIBERO 入口](docs/libero.zh-CN.md) | 配好环境后运行 `tools/research.sh libero --lang zh`。原版入口可在 Linux 上用 `./lab setup` 跑脚本对照，也可另配 GPU 推理。 |
| 训练并对照策略 | [策略工作台](docs/phase4.zh-CN.md) · [G1 模仿学习](docs/pianobc.zh-CN.md) · [Panda 复测策略](docs/intervention.zh-CN.md) | 另备本地示范、机器人文件和训练权重。从同一起点跑两次，对照模型指令和实际动作。 |
| 使用完整 Studio | [安装与 SSH 指南](docs/studio.zh-CN.md) | 可操作四足和人形机器人，试导航、家务和钢琴任务。完整 Studio 另需约 978 MiB 的研究资产包，目前未提供公开下载。 |

[Fast-RUA 输入对照](docs/rua-study.zh-CN.md)、[V-JEPA 风险预测](docs/jepa-study.zh-CN.md)和[钢琴 PPO](docs/piano-rl.zh-CN.md)都能单独跑。只有完整 Studio 需要上面提到的资源包。[逐例核验](docs/results.zh-CN.md) · [开源组件](docs/ecosystem.zh-CN.md) · [数据与训练](docs/training.zh-CN.md)

## 实验结果

下面几组对照补充了抓取失败、补按和中途接管的结果。每行里的不同策略用的是同一批起点。

| 实验 | 结果 |
| --- | --- |
| Panda 抓杯 | 杯子滑动的 24 局里，沿用旧位置成功 **17/24**，JEPA 和 Fast-RUA 一起用是 **23/24**。仅用 JEPA 和每次都重新测量都是 **24/24**。同样 24 个起点，杯子没动时，四种方法全都成功。 |
| G1 抓杯 | 12 个起点各测 5 种情况。只用几何规则和加上模型的两套策略，每局选的动作都一样，均成功 **60/60**。 |
| [G1 钢琴](docs/piano-setup.zh-CN.md) | 第 4 个音受阻 6 帧。限定补按时间的起音 F1 为 **0.9677**，一直追着补按为 **0.9375**。两种都通过了，后者多按了一个迟到的音。 |
| [SmolVLA 接入测试](docs/results.zh-CN.md) | 分别测试 Spatial、Object、Goal、LIBERO-10 的第 0 个任务，成功 **5/5、4/5、5/5、2/5**。这里只检查流程能不能跑通。 |
| LIBERO Spatial，72 局开发实验 | 让 VLA 继续执行，成功 **49/72**。允许 P3 不限次数接管，成功 **38/72**。它挽回了 6 局，也让原本能成功的 17 局失败。 |
| [LIBERO Spatial，任务 5](docs/libero.zh-CN.md#监控器在什么时候交给了-rua) | 另选 3 个起点，共 9 局。打开自适应恢复后，3 次报警引发 6 次 Fast-RUA 调用，机器人实际复查 2 次。打开和关闭恢复功能时都成功了 **8/9**。 |

AMMA（Adaptive Multi-Model Agent）是项目里的[一项调度实验](docs/amma.zh-CN.md)。它研究机器人什么时候值得多问一个模型。624 局里，它调用了 95 次 State-JEPA，成功 623 局。只用本地策略也成功 623 局。另一次只给位移信息的实验里，Qwen 提前生成的计划少做了 63 次复测，一张简单的统计表也做出了相同的选择。其他实验都可以独立于 AMMA 运行。

有些起点会在不同条件下重复使用。演示挑的是方便解释的案例，换任务或换成真机还需要另测。[复核 VLA 数据](vla_lab/README.md#中文) · [查看评测方案](docs/architecture.zh-CN.md)

## 模型怎样参与决策

| 你在看什么 | 它负责什么 | 这次实验里发生了什么 |
| --- | --- | --- |
| V4.1 Flash | 补救时要不要重做前面的步骤？ | 演示读取先前的两次选择。调换方案顺序后，模型两次都选了 `protect_progress`，也就是保留已经完成的步骤。本地默认方案也是这个。 |
| JEPA（联合嵌入预测架构） | 预测 120 毫秒后的状态，跟实际观测比较。 | 浏览器运行项目自带的小型状态预测器或夹爪预测器。Panda 实验用 Python 计算状态预测。大型视频模型 V-JEPA 用在另外的实验里。 |
| RUA（Robot-Use Agent） | 在给定的动作里选一个。调换选项顺序再问一次，看它是否改选。 | 入门课读的是 [Fast-RUA](https://github.com/roboterax/Fast-RUA) 当时给的分数。想在本地 GPU 上重新问两次，可以跑[计时实验](docs/amma.zh-CN.md)。 |
| 控制器 | 决定是否执行模型的建议。 | 两票不一致时，Panda 入门演示按 JEPA 阈值做决定，计时实验保留本地策略的选择。G1 还会检查夹爪间距和杯子偏移，必要时拒绝继续等待。 |
| 学出来的策略 | 根据传感器反馈决定按哪个键，或估计再看一眼能有什么好处。 | [工作台](docs/phase4.zh-CN.md)里，MLP、GRU 或 ACT 决定五个键各按不按，抓杯模型估计重新测量的收益。手指和机械臂仍由原控制器驱动。 |
| SmolVLA | 根据两路相机画面、机器人状态和文字指令生成一批动作。 | [LeRobot 实验](docs/lerobot-libero.zh-CN.md)会在 CPU 上运行预训练模型。之后打开报告，看到的是那次运行留下的记录。 |
| VLA（视觉语言动作模型） | 如果中途让别的策略接手，任务还做得完吗？ | 在 π₀.₅-JEPA 实验里，可以按不同预算重算哪些时候要接管。运行 `python vla_lab/check.py` 可核对 143 种策略与预算组合。 |

为什么要把同一组选项换个顺序再问一遍？看 `shift-1`，Fast-RUA 起初两次都选了旧位置。把预测误差也给它看，只有倒过来问的那次改了答案。两票不同，控制器于是按 JEPA 阈值重新测量。可在 `shift-447` 里，模型两次都选错了。[看输入和分数](docs/model-guide.zh-CN.md) · [看控制器怎么接手](docs/architecture.zh-CN.md)

### JEPA 触发了报警，Fast-RUA 却给了两个答案

打开[监控实录](vla_lab/monitor.html)，选「意见分歧」，从第 60 步退到第 55 步。第 55 步，误差第一次超过阈值，VLA 继续执行。第 60 步，误差再次超标，监控器才问 Fast-RUA。两次提问只换了选项顺序，答案却不同，最后还是由 VLA 继续做。切到「短暂越线」，看看这次少了哪一步。

![24×24 视觉块误差图，两次检查都超过阈值。Fast-RUA 先投移动再投复查。工具未执行，两路都在第 104 步成功。](docs/media/monitor-zh.png)

*实录来自 LIBERO 仿真中的 π₀.₅-JEPA、V-JEPA 2.1 和 Fast-RUA。页面离线运行。可以[查看数值明细](docs/libero-task5.csv)或[从头运行实验](docs/libero.zh-CN.md)。*

## 项目规划

下一步，我们会换一批任务和场景，改变传感器延迟、复测成本和动作选项顺序。除了看总成功率，还会记录每次介入是挽回了失败，还是打断了本来能成功的操作。

之后计划把 Studio 的任务拆开安装，试试同一条恢复规则能不能从机械臂用到 Go2 和 G1，再扩展到家务和钢琴。走路要看碰撞和跌倒，做家务要检查前面的步骤有没有白做，弹琴则要看补按会不会耽误下一拍。

真机实验还在规划中。我们会先回放传感器记录，再让模型在有人监督的情况下只给建议，测量仿真与真机的差异、响应时间和停止行为。通过独立安全评审后再考虑小范围试验。

[目录说明](docs/architecture.zh-CN.md#目录说明) · [技术架构与实验计划](docs/architecture.zh-CN.md) · [贡献指南](CONTRIBUTING.md#中文) · [作者与上游来源](AUTHORS.md#中文) · [引用信息](CITATION.cff)

原创代码采用 [MIT 许可](LICENSE)。原创教材与图例采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。详见[适用范围与第三方条款](AUTHORS.md#中文)。

## 入门教程

<details>
<summary><strong>用浏览器试 8 个抓杯案例</strong></summary>

1. 在电脑上双击解压后的 [`demo/index.html`](demo/index.html)。直接在 GitHub 上点 HTML 文件会看到源码。只需较新的浏览器，无需注册、显卡或 API 密钥。
2. 选「01 杯位滑动」，点「看分歧」，再点「跳到结局」。A 继续按原位置抓。到 4.16 秒时，杯子已经歪了 **43°**。B 在抓取前又测了一次位置。可以拖动画面换个角度看。
3. 在 A 打开 **JEPA**、关闭 **Fast-RUA**，选「04 模型误判」。这次简单的规则赢了。[把两个选项调换顺序](docs/rua-study.zh-CN.md)，模型会改主意吗？[看它两次各选了什么](docs/model-guide.zh-CN.md)。

[8 个案例](demo/README.md#中文)都用同一套办法做对照。浏览器会根据每个案例的观测重新做 34 次预测。你改了策略，页面就切换到对应的仿真轨迹。抓取动作和 Fast-RUA 的回答已经录好，浏览器不会重新跑物理仿真。

</details>

<details>
<summary><strong>改一行 Python，再换个推力跑 MuJoCo</strong></summary>

### 第一个实验

先让机器人每次都按旧位置抓杯子。在项目根目录运行下面两条命令。第一条看「Panda 移杯」表里的 `mine` 行，第二条只看其中一局。

```bash
python -m first_lab --lang zh
python -m first_lab --lang zh --case shift-447
```

现在改一个地方。打开 [`first_lab/my_policy.py`](first_lab/my_policy.py)，找到 `choose(obs)`，把 Panda 那行 `return "reuse"` 换成下面这行。G1 的规则保持原样。

```python
return "inspect" if obs.ratio > 1 else "reuse"
```

再跑一次 `python -m first_lab --lang zh`。同样 24 局，`mine` 应该从 **17 局成功变成 24 局成功**。

这条规则用到了 `obs.ratio`。它等于预测误差除以校准阈值。大于 1 时，机器人就再测一次杯子的位置。入门课里的 Panda 记录最高只显示 6 倍，所以看到 6 也可能是误差更大。这个数字不能当作失败概率。程序等所有策略都选完动作，才读取对应的结局。

想从头计算运动和碰撞，可以用 Linux 与 Python 3.12 做 [Panda 实验](panda_lab/README.md#中文)。下面的命令会创建独立环境。`fetch` 从 [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie/tree/fb36886b3023db08c198264e1e9956ab202c3e3b/franka_emika_panda) 获取固定版本的 Panda 并逐文件校验，也可离线导入。

```bash
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r panda_lab/requirements.txt
python -m panda_lab fetch
python -m panda_lab --case shift-1
```

这次 MuJoCo 会从第 72 帧分别跑完两种选择。沿用旧位置，机器人在 5.44 秒时失败。重新测量，它在 17.44 秒时完成家务任务。复现这局时，两种结果都要对得上。

#### 改变推力，再改变规则

打开 [`panda_lab/example.html`](panda_lab/example.html)。杯子起初都放在同一处，托盘受到的推力分 9 档。推力为 **0.5 N** 时，预测误差超过阈值，两种抓法却都成功了。加到 **1.06 N** 时，只有重新测量才能抓稳。把阈值从 **1× 拖到 12×**，看看能省几次检查、会不会漏掉一次该查的情况。

装好 Panda 环境后，可以自己换一组推力做实验。想知道这条规则换个起点还有没有用，改一下 `--seed` 再跑。如果新观测找不到对应的 Fast-RUA 投票，报告会标明机器人改用了 JEPA 阈值规则。

```bash
python -m panda_lab.explore --seed 19 --forces 0 0.5 1.06 --out trial.html
```

</details>

<details>
<summary><strong>让 AI 助手讲解一局实验，或对比两条策略</strong></summary>

### 和 AI 一起学

在编程助手里打开项目。如果它支持仓库里的 Skill，输入 `$easyembodied-lab` 就能开始。其他助手可以先读 [AGENTS.md](AGENTS.md) 和[项目 Skill](.agents/skills/easyembodied-lab/SKILL.md)。离线课程本身不需要 API 密钥，也不用给电脑全局安装插件。

| 目标 | 可以直接这样问 |
| --- | --- |
| 出一道题 | 用 `$easyembodied-lab` 带我做一道抓杯题。先别告诉我编号和结局，只说机器人当时看到了什么、能做什么。等我选完，再解释 JEPA 的判断、Fast-RUA 当时的投票和最后的结果。 |
| 改一条规则 | 复制 `examples/recheck.py`，只改一个阈值。保留原文件，用两份策略各跑一遍相同的 108 个场景。把选了不同动作的案例列出来，先看改坏的。 |
| 复核一局实验 | 帮我读这份 LIBERO `run.json`。哪个是数据集样本？哪几步调用了模型？哪几步只是在执行上一批指令？告诉我起点编号、随机种子、最多能走多少步，以及这局为什么结束。 |
| 对照两条轨迹 | 打开我的[工作台](docs/phase4.zh-CN.md)记录。两套策略第一次发出不同指令是什么时候？机器人实际做出不同动作又是什么时候？请查一下用的权重、最终决定动作的模型或规则，以及有没有超时。 |
| 读一项 GPU 实验 | 从[实验列表](docs/phase4.zh-CN.md)选一项，找个简单方法表现更好的例子。先用仓库里的汇总表解释。有完整证据包时再复算，并告诉我重新推理还缺什么。 |

</details>

<details>
<summary><strong>查找课程、运行命令和学习路线</strong></summary>

| 你想做什么 | 打开或运行 | 能看到什么 |
| --- | --- | --- |
| 写第一条规则 | [第一课](first_lab/README.zh-CN.md) · `python -m first_lab --lang zh` | 只需 Python 3.10 及以上版本。给机器人看 108 个场景，让它选动作，再用 276 条预先跑好的轨迹判定结果。 |
| 和原策略比较 | [运行指南](docs/experiments.zh-CN.md) · `python -B -S -m easyembodied lesson --policy examples/recheck.py --lang zh` | 同样的 108 个场景里，哪些选择变了？有没有原本成功、改完反而失败的？ |
| 找学习资料 | [`learning/index.html`](learning/index.html) · [分方向建议](learning/README.md#中文) | 按方向搜索 100 个开源项目。进度保存在当前浏览器里。 |

</details>

<!-- learning:start -->

## 100 个学习仓库

<details>
<summary><strong>展开学习清单，按 10 个阶段选练习</strong></summary>

不必从头到尾装完 100 个项目。每个阶段有 10 个仓库，每个仓库配一道能动手验证的小题。刚开始学 Python 可以从 001 做起。想先弄懂机械臂为什么会抓偏，可以按下面的顺序选做 9 题。

**抓取实验路线**　001 → 003 → 012 → 034 → 035 → 063 → 074 → 084 → 094

解压后打开[离线学习清单](learning/index.html)，可以搜题、切换语言、勾选做过的练习。想学 ROS 2 或四足机器人，可以看看[分方向学习建议](learning/README.md#中文)。

我们在 2026-12-23 核对了这 100 个公开 GitHub 仓库的链接。题目由本项目设计，我们没有逐个安装所有项目。请先在仿真里练习，训练环境、权重、硬件和许可要求以各仓库的说明为准。

<details>
<summary><strong>001–010 · Python、数据与神经网络</strong></summary>

把几次实验的结果画成图。再训练一个小模型，看看它预测得准不准。

| 顺序 | 仓库 | 动手做什么 |
| ---: | --- | --- |
| 001 | [python/cpython](https://github.com/python/cpython) | 用 Python 循环打印超过设定上限的关节角度。 |
| 002 | [jupyterlab/jupyterlab](https://github.com/jupyterlab/jupyterlab) | 运行两个笔记本单元格。改一下第一个，再依次运行两个，第二个的输出变了吗？ |
| 003 | [numpy/numpy](https://github.com/numpy/numpy) | 将十二个读数排成四行，计算每列均值。 |
| 004 | [pandas-dev/pandas](https://github.com/pandas-dev/pandas) | 打开 `vla_lab/paired.csv`，固定一种干预预算，数一数每条策略成功了几局。 |
| 005 | [matplotlib/matplotlib](https://github.com/matplotlib/matplotlib) | 把上一步按策略统计的成功次数绘成柱状图。 |
| 006 | [scipy/scipy](https://github.com/scipy/scipy) | 用五个时刻的位置拟合三次样条，看看沿途几个时刻的速度各是多少。 |
| 007 | [scikit-learn/scikit-learn](https://github.com/scikit-learn/scikit-learn) | 用鸢尾花数据训练逻辑回归模型。留一部分数据不参与训练，最后用它算准确率。 |
| 008 | [pytorch/pytorch](https://github.com/pytorch/pytorch) | 用自动微分计算平方函数在 3 处的导数并核对结果。 |
| 009 | [pytorch/tutorials](https://github.com/pytorch/tutorials) | 加载一批 FashionMNIST 数据，打印图像和标签的形状。 |
| 010 | [pytorch/examples](https://github.com/pytorch/examples) | 用 MNIST 示例训练一轮，记录测试集准确率。 |

</details>

<details>
<summary><strong>011–020 · 运动学、控制与运动规划</strong></summary>

给夹爪定一个目标位置和方向。机械臂的哪些关节要动？各要转多少？

| 顺序 | 仓库 | 动手做什么 |
| ---: | --- | --- |
| 011 | [petercorke/spatialmath-python](https://github.com/petercorke/spatialmath-python) | 用 SE3 组合平移与旋转，交换顺序后比较结果。 |
| 012 | [petercorke/robotics-toolbox-python](https://github.com/petercorke/robotics-toolbox-python) | 把 Panda 的一个关节转一点，用 fkine 看看机械臂末端的位置和朝向怎么变。 |
| 013 | [Phylliade/ikpy](https://github.com/Phylliade/ikpy) | 求一个目标点的逆运动学解，再用正运动学验证。 |
| 014 | [NxRLab/ModernRobotics](https://github.com/NxRLab/ModernRobotics) | 运行四关节 JacobianSpace 示例，核对矩阵有六行四列。 |
| 015 | [stack-of-tasks/pinocchio](https://github.com/stack-of-tasks/pinocchio) | 运行 UR5 逆动力学示例，打印六个关节的力矩。 |
| 016 | [python-control/python-control](https://github.com/python-control/python-control) | 绘制两个时间常数不同的一阶系统的阶跃响应曲线。 |
| 017 | [m-lundberg/simple-pid](https://github.com/m-lundberg/simple-pid) | 修改锅炉示例的目标温度，对比实测与目标温度曲线。 |
| 018 | [AtsushiSakai/PythonRobotics](https://github.com/AtsushiSakai/PythonRobotics) | 移动 A* 栅格示例中的一个障碍物，对比规划路径。 |
| 019 | [ompl/ompl](https://github.com/ompl/ompl) | 先打印刚体的运动路径。调用 simplifySolution 后再打印一次，哪些路径点变了？ |
| 020 | [pantor/ruckig](https://github.com/pantor/ruckig) | 起点和终点不变，把速度上限调低，看看这段运动要多花多久。 |

</details>

<details>
<summary><strong>021–030 · ROS 2、导航与 MoveIt</strong></summary>

看一条 ROS 2 消息从话题发出去后，仿真机器人做了什么。只想试物理仿真，可以直接跳到第 4 阶段。

| 顺序 | 仓库 | 动手做什么 |
| ---: | --- | --- |
| 021 | [ros2/examples](https://github.com/ros2/examples) | 运行 Python 发布和订阅节点，核对消息序号是否一致。 |
| 022 | [ros/ros_tutorials](https://github.com/ros/ros_tutorials) | 启动 turtlesim，运行 draw_square 画出正方形。 |
| 023 | [ros2/rosbag2](https://github.com/ros2/rosbag2) | 录制海龟的速度指令，重置 turtlesim 后回放。 |
| 024 | [ros/urdf_tutorial](https://github.com/ros/urdf_tutorial) | 拖动关节滑块，在 RViz 中观察 URDF 模型的变化。 |
| 025 | [ros2/geometry2](https://github.com/ros2/geometry2) | 用 tf2_echo 查看机器人两个连杆坐标系之间的变换。 |
| 026 | [ros-controls/ros2_control_demos](https://github.com/ros-controls/ros2_control_demos) | 向仿真中的 RRBot 发送两个关节的目标位置并观察运动。 |
| 027 | [SteveMacenski/slam_toolbox](https://github.com/SteveMacenski/slam_toolbox) | 用仿真激光雷达扫到的数据建一张地图，保存位姿图。 |
| 028 | [ros-navigation/navigation2](https://github.com/ros-navigation/navigation2) | 发送导航目标给仿真中的 Nav2，观察剩余距离。 |
| 029 | [moveit/moveit2_tutorials](https://github.com/moveit/moveit2_tutorials) | 运行首个 MoveIt C++ 教程，在 RViz 查看目标位姿。 |
| 030 | [moveit/moveit2](https://github.com/moveit/moveit2) | 用三个途经点规划一条笛卡尔路径，打印规划成功的路段占全程的比例。 |

</details>

<details>
<summary><strong>031–040 · 物理仿真与 MuJoCo</strong></summary>

改一个物理参数，看同一个动作的结果会差多少。做完 035 就可以试试 Panda 抓杯。

| 顺序 | 仓库 | 动手做什么 |
| ---: | --- | --- |
| 031 | [viblo/pymunk](https://github.com/viblo/pymunk) | 把箱子下落示例中的重力减半，比较 100 步后箱子的高度。 |
| 032 | [erincatto/box2d](https://github.com/erincatto/box2d) | 运行 HelloWorld，找出箱子静止时的高度。 |
| 033 | [bulletphysics/bullet3](https://github.com/bulletphysics/bullet3) | 修改 hello_pybullet.py 中的下落高度，比较落地时间。 |
| 034 | [google-deepmind/mujoco](https://github.com/google-deepmind/mujoco) | 让 MuJoCo 模型前进一百步，核对经过的仿真时间。 |
| 035 | [google-deepmind/mujoco_menagerie](https://github.com/google-deepmind/mujoco_menagerie) | 打开 Panda 的 scene.xml，用查看器控件移动一个关节。 |
| 036 | [google-deepmind/dm_control](https://github.com/google-deepmind/dm_control) | 重置小车倒立摆平衡任务，打印初始位置和速度。 |
| 037 | [kevinzakka/mjctrl](https://github.com/kevinzakka/mjctrl) | 修改 diffik.py 中的圆半径，观察 UR5e 的跟踪轨迹。 |
| 038 | [kevinzakka/mink](https://github.com/kevinzakka/mink) | 用逆运动学让 Panda 末端向前、向下各移动二十厘米。 |
| 039 | [google-deepmind/mujoco_mpc](https://github.com/google-deepmind/mujoco_mpc) | 切换图形界面中的小车倒立摆控制器开关，比较摆杆运动。 |
| 040 | [google-deepmind/mujoco_playground](https://github.com/google-deepmind/mujoco_playground) | 改一下入门笔记本的 nworld，看看状态观测数组的哪些维度变了。 |

</details>

<details>
<summary><strong>041–050 · 强化学习与步态控制</strong></summary>

先看一局为什么结束，是完成了任务还是时间到了？再比较仿真里机器人的实际步速和给它的目标速度。

| 顺序 | 仓库 | 动手做什么 |
| ---: | --- | --- |
| 041 | [Farama-Foundation/Gymnasium](https://github.com/Farama-Foundation/Gymnasium) | 让倒立摆最多跑 5 步，再试 50 步。每次结束时，看看 terminated 和 truncated 分别是什么值。 |
| 042 | [DLR-RM/stable-baselines3](https://github.com/DLR-RM/stable-baselines3) | 训练 PPO 平衡倒立摆，比较训练前后的回合长度。 |
| 043 | [vwxyzjn/cleanrl](https://github.com/vwxyzjn/cleanrl) | 切换三个随机种子运行 ppo.py，绘制回合回报曲线。 |
| 044 | [Farama-Foundation/PettingZoo](https://github.com/Farama-Foundation/PettingZoo) | 在活塞推球任务里固定随机种子和动作，换两种时间惩罚，看看奖励差多少。 |
| 045 | [Farama-Foundation/Gymnasium-Robotics](https://github.com/Farama-Foundation/Gymnasium-Robotics) | 记录 FetchReach 中夹爪到目标点的距离。 |
| 046 | [leggedrobotics/rsl_rl](https://github.com/leggedrobotics/rsl_rl) | 将 PPO 的裁剪参数减半，比较同一行走任务的回报。 |
| 047 | [isaac-sim/IsaacLab](https://github.com/isaac-sim/IsaacLab) | 拿 ANYmal-D 训练初期和后期的两份权重各跑一次，哪次更接近设定的步速？ |
| 048 | [unitreerobotics/unitree_rl_lab](https://github.com/unitreerobotics/unitree_rl_lab) | 对比 Go2 和 G1 仿真行走时的指令速度与实测速度。 |
| 049 | [NVlabs/ProtoMotions](https://github.com/NVlabs/ProtoMotions) | 逐帧比较 G1 的仿真步态与绿色参考动作。 |
| 050 | [LeCAR-Lab/ASAP](https://github.com/LeCAR-Lab/ASAP) | 回放 G1 侧跳仿真，观察双脚落地时的姿态。 |

</details>

<details>
<summary><strong>051–060 · 感知、操作与模仿学习</strong></summary>

从图像里找出要抓的物体，估计它的位置和朝向。让机械臂照这个估计抓一次，看看能不能抓住。

| 顺序 | 仓库 | 动手做什么 |
| ---: | --- | --- |
| 051 | [DLR-RM/BlenderProc](https://github.com/DLR-RM/BlenderProc) | 从两个角度看同一张桌子。对照深度图，再看实例掩码怎么把物体区分开。 |
| 052 | [NVlabs/FoundationPose](https://github.com/NVlabs/FoundationPose) | 跟踪合成 RGB-D 序列中的已知物体，测量平移误差。 |
| 053 | [ethz-asl/vgn](https://github.com/ethz-asl/vgn) | 比较积木随机堆放和紧密排列时的抓取成功率。 |
| 054 | [NVlabs/curobo](https://github.com/NVlabs/curobo) | 规划仿真机械臂轨迹，加入箱子后重新规划绕行路径。 |
| 055 | [ARISE-Initiative/robosuite](https://github.com/ARISE-Initiative/robosuite) | 运行 Panda 的 Lift 任务，测量方块的竖直位移。 |
| 056 | [ARISE-Initiative/robomimic](https://github.com/ARISE-Initiative/robomimic) | 让策略用行为克隆模仿 Lift 示范，在仿真里抓十次，数一数成功了几次。 |
| 057 | [NVlabs/mimicgen](https://github.com/NVlabs/mimicgen) | 生成多次堆叠示范，比较积木的初始位置。 |
| 058 | [HumanCompatibleAI/imitation](https://github.com/HumanCompatibleAI/imitation) | 使用同一批倒立摆专家示范比较 BC 和 GAIL。 |
| 059 | [tonyzhaozh/act](https://github.com/tonyzhaozh/act) | 在双臂传递方块的仿真里，分别打开和关掉 ACT 的时序集成，比较成功率。 |
| 060 | [real-stanford/diffusion_policy](https://github.com/real-stanford/diffusion_policy) | 比较两个扩散策略检查点在 Push-T 上的平均得分。 |

</details>

<details>
<summary><strong>061–070 · 数据集、任务与评测</strong></summary>

比较策略前，先约定机器人从哪些位置出发、做到什么算成功。这里的 LIBERO 用在项目的抓取实验里。

| 顺序 | 仓库 | 动手做什么 |
| ---: | --- | --- |
| 061 | [huggingface/lerobot](https://github.com/huggingface/lerobot) | 检查 ALOHA 仿真中交接方块时的双臂动作。 |
| 062 | [mani-skill/ManiSkill](https://github.com/mani-skill/ManiSkill) | 核实 PickCube 是否要求方块到位且机械臂静止。 |
| 063 | [Lifelong-Robot-Learning/LIBERO](https://github.com/Lifelong-Robot-Learning/LIBERO) | 在 LIBERO-Spatial 里载入三个起始状态，看看哪些物体换了位置。 |
| 064 | [stepjam/RLBench](https://github.com/stepjam/RLBench) | 采样两种 ReachTarget 变体，对比目标颜色和指令。 |
| 065 | [Farama-Foundation/Metaworld](https://github.com/Farama-Foundation/Metaworld) | 解读两组 MT10 观测中的独热编码，找出任务编号。 |
| 066 | [mees/calvin](https://github.com/mees/calvin) | 逐条查看 CALVIN 的指令序列，找出机器人最先在哪个子任务上失败。 |
| 067 | [facebookresearch/habitat-lab](https://github.com/facebookresearch/habitat-lab) | 比较 PointNav 直达和绕行的成功率与 SPL。 |
| 068 | [allenai/ai2thor](https://github.com/allenai/ai2thor) | 让智能体右转，从元数据中列出新进入视野的物体。 |
| 069 | [StanfordVL/BEHAVIOR-1K](https://github.com/StanfordVL/BEHAVIOR-1K) | 选择一项清洁任务，检查重置时哪些目标条件已满足。 |
| 070 | [allenai/procthor](https://github.com/allenai/procthor) | 使用两个随机种子生成住宅，比较房间数量与布局。 |

</details>

<details>
<summary><strong>071–080 · JEPA 与世界模型</strong></summary>

先弄清模型在预测什么，再找出哪一帧才能知道它猜得对不对。可以用项目里提前 120 毫秒的预测练习。

| 顺序 | 仓库 | 动手做什么 |
| ---: | --- | --- |
| 071 | [facebookresearch/dinov2](https://github.com/facebookresearch/dinov2) | 保持编码器权重不变，移动一个物体，比较移动前后哪些图块的特征变了。 |
| 072 | [galilai-group/lejepa](https://github.com/galilai-group/lejepa) | 看最小示例的损失函数。哪一项能防止模型把不同输入都编码成同一个向量？ |
| 073 | [facebookresearch/jepa](https://github.com/facebookresearch/jepa) | 选一段训练视频，画出上下文掩码和目标掩码。哪些图块需要模型自己预测？ |
| 074 | [facebookresearch/vjepa2](https://github.com/facebookresearch/vjepa2) | 在视频预测器的代码里找一找，机器人的动作在哪一行传了进去？ |
| 075 | [gaoyuezhou/dino_wm](https://github.com/gaoyuezhou/dino_wm) | 选一张目标图片，顺着代码看规划器怎样提出几组候选动作。 |
| 076 | [facebookresearch/jepa-wms](https://github.com/facebookresearch/jepa-wms) | 在相同场景和规划预算下比较两个预测器。 |
| 077 | [nicklashansen/tdmpc2](https://github.com/nicklashansen/tdmpc2) | 找出规划器给候选轨迹打分的那段代码，看看它用到了潜在空间里的哪些信息。 |
| 078 | [danijar/dreamerv3](https://github.com/danijar/dreamerv3) | 看一条模型预测出来的轨迹，哪部分用来更新动作策略，哪部分用来训练价值网络？ |
| 079 | [sg-jepa/sg-jepa](https://github.com/sg-jepa/sg-jepa) | 改一个简单任务里的重力。试着预测更远的未来，看误差怎么变。 |
| 080 | [facebookresearch/robo_jepa](https://github.com/facebookresearch/robo_jepa) | 列出固定权重的编码器读到了哪些观测，再看看预测器收到了哪些动作。 |

</details>

<details>
<summary><strong>081–090 · 视觉语言动作模型（VLA）</strong></summary>

选一句指令，看看模型生成几步动作、动作用什么单位，以及别的控制器能在哪一步接手。

| 顺序 | 仓库 | 动手做什么 |
| ---: | --- | --- |
| 081 | [cliport/cliport](https://github.com/cliport/cliport) | 给一句操作指令，找出模型预测从哪里抓、放到哪里。 |
| 082 | [vimalabs/VIMA](https://github.com/vimalabs/VIMA) | 把提示词里的物体图换一张。运行前先猜一猜，哪个动作会变？ |
| 083 | [octo-models/octo](https://github.com/octo-models/octo) | 当前画面不变。一次用文字描述目标，一次给出目标图片，对比模型的动作。 |
| 084 | [openvla/openvla](https://github.com/openvla/openvla) | 把一个动作词元解码，看看它表示什么物理量，用什么单位。 |
| 085 | [moojink/openvla-oft](https://github.com/moojink/openvla-oft) | 只调用一次模型，数一数它给了几步动作。 |
| 086 | [OpenDriveLab/UniVLA](https://github.com/OpenDriveLab/UniVLA) | 选两帧视频，看模型如何用一个隐含的动作表示两帧之间的变化。 |
| 087 | [Physical-Intelligence/openpi](https://github.com/Physical-Intelligence/openpi) | 看看策略如何处理观测，再找出一整批预测动作是怎么拆成逐步指令的。 |
| 088 | [NVIDIA/Isaac-GR00T](https://github.com/NVIDIA/Isaac-GR00T) | 选一种机器人，列出它接收的观测字段和能控制的动作通道，看看两者怎么对应。 |
| 089 | [QwenLM/Qwen-VLA](https://github.com/QwenLM/Qwen-VLA) | 画出视觉语言主干和动作专家模块之间传递的数据。 |
| 090 | [SpriteWithoutIce/openpi_jepawam](https://github.com/SpriteWithoutIce/openpi_jepawam) | 在 π₀.₅ 的训练代码里找到预先算好的未来帧目标，看它怎么参与损失计算。 |

</details>

<details>
<summary><strong>091–100 · 机器人动作选择（RUA）与失败分析</strong></summary>

先查清机器人到底有没有按模型的建议做。再从相同起点比较，数一数它挽回了几次失败，又有几次帮了倒忙。

| 顺序 | 仓库 | 动手做什么 |
| ---: | --- | --- |
| 091 | [huangwl18/VoxPoser](https://github.com/huangwl18/VoxPoser) | 把一句空间指令画成两张图，一张标出目的地，另一张标出要避开的地方。 |
| 092 | [Hebbian-Robotics/rua](https://github.com/Hebbian-Robotics/rua) | 不用连接真机。找一个声明了类型的任务，读代码看它怎样通过检查，再交给编译器。 |
| 093 | [fast-rua/ORA](https://github.com/fast-rua/ORA) | 让机器人在仿真中做同一个任务，比较直接执行代码和调用工具的做法。 |
| 094 | [roboterax/Fast-RUA](https://github.com/roboterax/Fast-RUA) | 读一条观测，沿着工具调用的代码，找到模型给出的技能建议。 |
| 095 | [DAGroup-PKU/PyRUA-Lean](https://github.com/DAGroup-PKU/PyRUA-Lean) | 打开一个示例回合，分别数一数观测和动作各占多少个词元。 |
| 096 | [synsis/StreamRUA](https://github.com/synsis/StreamRUA) | 指令分段传来时，机器人最早什么时候能动，什么时候可以被打断？ |
| 097 | [simpler-env/SimplerEnv](https://github.com/simpler-env/SimplerEnv) | 选同一条操作策略，比较视觉匹配测试和多个任务变体汇总后的成绩。 |
| 098 | [OpenMOSS/VLABench](https://github.com/OpenMOSS/VLABench) | 把一条长指令拆成几个小目标，看看程序怎么判断每个目标有没有完成。 |
| 099 | [RoboTwin-Platform/RoboTwin](https://github.com/RoboTwin-Platform/RoboTwin) | 固定双臂策略，在标准场景和随机化场景里各跑一次，看看结果变没变。 |
| 100 | [EmbodiedBench/EmbodiedBench](https://github.com/EmbodiedBench/EmbodiedBench) | 挑一次导航失败和一次操作失败，分别记下机器人当时缺少什么信息。 |

</details>

</details>

<!-- learning:end -->
