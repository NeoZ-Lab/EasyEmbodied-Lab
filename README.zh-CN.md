# EasyEmbodied Lab

**从仿真入门到前沿实验** · **作者 ZZH** · [English](README.md)

[演示视频](#演示视频) · [打开演示](#打开演示) · [和 AI 一起学](#和-ai-一起学) · [第一个实验](#第一个实验) · [模型怎样参与决策](#模型怎样参与决策) · [实验结果](#实验结果) · [项目规划](#项目规划) · [100 个学习仓库](#100-个学习仓库)

EasyEmbodied Lab 想让每个人更容易入门具身智能，也能亲手检验前沿想法。先看懂一次抓取，再改一行策略，最后自己跑一次物理实验。当前只做仿真。

**[下载项目 ZIP](https://github.com/NeoZ-Lab/EasyEmbodied-Lab/archive/refs/heads/main.zip)** 并解压。打开 [`demo/index.html`](demo/index.html) 改变一次抓杯决策，或打开 [`studies/index.html`](studies/index.html) 浏览 **13 组实验**。两者都能离线使用。可以先在 SmolVLA 图表中对比遮挡前视和腕部相机的结果，点击任意条形切换基准。

**选一个研究问题。** [调换选项会改变 Fast-RUA 的投票吗？](docs/rua-study.zh-CN.md) · [V-JEPA 能预测滑动的杯子吗？](docs/jepa-forecast.zh-CN.md) · [遮住腕部相机后，VLA 的动作会怎么变？](docs/vla-inputs.zh-CN.md) · [查看八项独立 GPU 实验](docs/phase4.zh-CN.md#分开阅读各条实验路线)

**机械臂刚拍完照，杯子就滑开了。该照着旧位置抓，还是再看一眼？**

![从同一仿真状态分叉。左侧沿用旧杯位，杯子倾倒。右侧重新测量，杯子保持直立。](docs/media/grasp-zh.gif)

*两条分支从同一个 MuJoCo 快照出发，画面按实测位姿绘制。动图在分歧处暂停，后半段加速。[查看完整的模型决策面板](docs/media/decision-zh.png)。*

## 演示视频

**两首钢琴曲都由 G1 自动演奏。** 控制器按乐谱移动双手，用琴键行程确认触键。点击预览可打开或下载 MP4。标有 ♫ 的两段按实际触键合成琴声。

| [**G1 自动弹奏《折光》** · 22 秒 ♫](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/g1-refraction.mp4) | [**Go2 和 G1 配合过闸** · 17 秒](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/go2-g1-gate.mp4) |
| :--- | :--- |
| [![G1 双手沿键盘换位，从白键移到黑键](docs/media/videos/g1-refraction.webp)](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/g1-refraction.mp4) | [![Go2 重新踩住踏板，G1 穿过闸门走向开关](docs/media/videos/go2-g1-gate.webp)](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/go2-g1-gate.mp4) |
| G5 晚了 80 毫秒，仍能补弹。再次卡键时，G1 跳过 F♯4，在下一拍跟上。 | Go2 离开踏板，闸门落下。它重新踩住踏板，G1 趁机穿过闸门，按下常开开关。 |
| [**G1 夹爪卡住了** · 16 秒](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/g1-grip-check.mp4) | [**G1 扶起倒下的杯子** · 25 秒](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/g1-cup-recovery.mp4) |
| [![受阻的夹爪继续闭合，夹住杯子后才抬离层板](docs/media/videos/g1-grip-check.webp)](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/g1-grip-check.mp4) | [![G1 从侧面夹住横倒的杯身，转腕扶正](docs/media/videos/g1-cup-recovery.webp)](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/g1-cup-recovery.mp4) |
| **0:06**，JEPA 报警。Fast-RUA 建议再夹 0.72 秒，几何检查放行。[查看投票](MODEL_GUIDE.md#八个例子逐个看)。 | 门把手挡住了手腕。G1 先移开滑门，再从侧面夹住杯身，转腕扶正。 |
| [**G1 自动弹奏《四个八度》** · 16 秒 ♫](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/g1-four-octaves.mp4) | [**Panda 补关柜门** · 29 秒](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/panda-kitchen.mp4) |
| [![两手从键盘两端向中间移动，换位弹奏黑白键](docs/media/videos/g1-four-octaves.webp)](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/g1-four-octaves.mp4) | [![Panda 把杯子放稳，柜门弹开后只重新关门](docs/media/videos/panda-kitchen.webp)](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/panda-kitchen.mp4) |
| 看右下角随触键亮起的小键盘。双手换位，弹遍 E2 到 E6 的 49 个音高。 | 托盘滑动后，JEPA 触发复测。柜门回弹时，机械臂只补关门，保留已经摆好的杯子。 |

六段都是仿真实录。抓杯演示在决策点定格两秒，扶杯片段经过剪辑。[下载项目 ZIP](https://github.com/NeoZ-Lab/EasyEmbodied-Lab/archive/refs/heads/main.zip) 并解压，打开 [`videos.html`](videos.html) 即可离线连播、切换中英文讲解和跳到关键时刻。

## 打开演示

1. [下载项目 ZIP](https://github.com/NeoZ-Lab/EasyEmbodied-Lab/archive/refs/heads/main.zip)，解压后在**本地**双击 [`demo/index.html`](demo/index.html)，右上角切换到「中文」。直接在 GitHub 上点 HTML 文件会看到源码。只需较新的浏览器，无需安装环境、注册账号、显卡或 API 密钥。
2. 选择「01 杯位滑动」，点「看分歧」再点「跳到结局」。注意第 4.16 秒 A 路杯子倾斜了 **43°**，B 路先复测杯位。拖动画面可旋转视角。
3. 在 A 路打开 **JEPA**，关闭 **Fast-RUA**，再选「04 模型误判」。这次为什么简单规则反而赢了？对照正序与倒序两次投票，[跟着模型指南读一遍](MODEL_GUIDE.md)。

离线页有 [8 个精选案例](demo/README.md#中文)，浏览器为每局重新计算 34 帧预测。切换策略后，页面会播放从同一观测出发、事先跑过的仿真轨迹。

| 我想做什么 | 从哪里开始 | 实际运行的内容 |
| --- | --- | --- |
| **从零入门** | [第一课](first_lab/README.zh-CN.md) · `python -m first_lab --lang zh` | Python 3.10+ 标准库。在 108 个决策点、276 条实录分支上检验自己的选择。 |
| **对比自己的策略** | [运行指南](docs/experiments.zh-CN.md) · `python -B -S -m easyembodied lesson --policy examples/recheck.py --lang zh` | 在同样的 108 个决策点上测试新策略，保留基线，逐例查看得失。 |
| **让 G1 弹五个键** | [钢琴安装](docs/piano-setup.zh-CN.md) · [自定义策略](examples/keys.py) | CPU 运行新仿真。听一听发出了按键指令、琴键却没按时落下会怎样。 |
| **训练和比较策略** | [策略工作台](docs/phase4.zh-CN.md) · [G1 模仿学习](docs/pianobc.zh-CN.md) · [Panda 干预价值](docs/intervention.zh-CN.md) | 用本地训练的权重，从相同初态运行两路策略，追踪按键请求、物理起音和决定是否调用 JEPA 的过程。 |
| **改一次模型输入** | [SmolVLA 现场推理](docs/vla-live.zh-CN.md) · [LIBERO 重规划](docs/vla-study.zh-CN.md) · [OpenPI 权重对比](docs/pi-study.zh-CN.md) | 固定噪声，换指令或遮挡相机。区分候选动作和另行测量的闭环结果，需准备本地文件。 |
| **检查一次恢复** | [Fast-RUA 校准](docs/rua-calibration.zh-CN.md) · [V-JEPA 风险预测](docs/jepa-study.zh-CN.md) · [钢琴 PPO](docs/piano-rl.zh-CN.md) | 统计多花了多少次复测，和简单规则比较，核实实际结局。可独立于 AMMA 运行。 |
| **跑预训练 VLA** | [LeRobot + LIBERO](docs/lerobot-libero.zh-CN.md) · 安装后运行 `tools/research.sh libero --lang zh` | 加载真实数据集与 SmolVLA，用双相机在仿真里跑新回合，区分新推理与队列取动作。 |
| **重新跑物理仿真** | [Panda 实验](panda_lab/README.md#中文) · 配置后运行 `python -m panda_lab` | CPU 上运行 MuJoCo 和小型 JEPA。安装两个库，下载或从本地导入一次 Panda 资产。 |
| **查看实测结果** | [交互图表](studies/index.html) · [汇总数据](studies/summary.json) · [实验指南](docs/phase4.zh-CN.md) | 切换指标，在同一任务内比较方法。38 张表来自已完成的实验，直接打开即可。 |
| **研究 VLA 接管** | [`vla_lab/analysis.html`](vla_lab/analysis.html) · [复核指南](vla_lab/README.md#中文) | 复核 72 局 LIBERO 记录中的 13 种策略和 11 种预算，逐局查看救回与误伤。无需下载大模型。 |
| **规划学习路线** | [`learning/index.html`](learning/index.html) · [分方向建议](learning/README.md#中文) | 搜索 100 个仓库，选择路线，在本地浏览器记录进度。 |
| **本地运行 LIBERO** | [研究入口](docs/libero.zh-CN.md) · Linux 上执行 `./lab setup` | 用 CPU 脚本策略录制双相机仿真。另有可选的 GPU 环境，可重新运行 VLA、V-JEPA 和 Fast-RUA 推理。 |
| **体验完整版 Studio** | [安装与 SSH 指南](docs/studio.zh-CN.md) | 含四足导航、人形操作、家务和钢琴等互动任务。需要约 978 MiB 的独立研究资产包，尚无公开下载。 |

只有最后一项需要完整的 Studio 资产包。请在本地打开 HTML。[实测结果](docs/results.zh-CN.md) · [生态与复用](docs/ecosystem.zh-CN.md) · [数据与训练](docs/training.zh-CN.md)

## 和 AI 一起学

用编程助手打开本仓库。[AGENTS.md](AGENTS.md) 说明项目约定，[EasyEmbodied Lab Skill](.agents/skills/easyembodied-lab/SKILL.md) 提供三个工作流程。支持仓库级 Skill 的助手可直接使用 `$easyembodied-lab`，其他助手可以先读这两个文件。离线课程无需全局安装或 API 密钥。

| 目标 | 可以直接这样问 |
| --- | --- |
| 跟我学 | 用 `$easyembodied-lab` 给我出一道匿名抓杯题，只给当时能看到的观测和可选动作。等我选完，再揭晓案例编号，逐步解释 JEPA 规则、实录投票和实际结果。 |
| 改策略 | 复制 `examples/recheck.py`，只改一个阈值。用原版和新版分别跑同样的 108 个决策点，逐例列出动作变化和损失，保留原基线。 |
| 复现实验 | 核查我的 LIBERO `run.json`，区分数据集样例、新推理和从队列取出的动作。给出实际初态编号、随机种子、步数上限和结局，再说明这份记录不能证明什么。 |
| 研究已训练的策略 | 读取我的[工作台](docs/phase4.zh-CN.md)轨迹，找出第一次请求分歧和第一次物理结果分歧。最终动作由哪个模型或规则决定？标明具体权重和超时情况。 |
| 离线复核 GPU 实验 | 在[实验索引](docs/phase4.zh-CN.md)里选一组，复算保存的记录，讲解一个反例，再列出重新推理所需的条件。 |

## 第一个实验

在仓库根目录运行下面两条命令，先看「Panda 移杯」里的 `mine` 行。

```bash
python -m first_lab --lang zh
python -m first_lab --lang zh --case shift-447
```

打开 [`first_lab/my_policy.py`](first_lab/my_policy.py)，在 `choose(obs)` 里只改 Panda 的返回语句，保留 G1 的规则。

```python
return "inspect" if obs.ratio > 1 else "reuse"
```

再次运行 `python -m first_lab --lang zh`。同样 24 局移杯，自己的策略应从 **17 局成功变为 24 局成功**。`obs.ratio` 是预测误差相对于校准阈值的倍数，Panda 将它截到最大 6 倍。超过 1 表示观测异常，不能据此直接推算失败概率。评测程序先收集所有选择，再读分支结局。

想从头计算运动和碰撞，可以用 Linux 与 Python 3.12 做 [Panda 实验](panda_lab/README.md#中文)。下面的命令会创建独立环境。`fetch` 从 [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie/tree/fb36886b3023db08c198264e1e9956ab202c3e3b/franka_emika_panda) 获取固定版本的 Panda 并逐文件校验，也可离线导入。

```bash
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r panda_lab/requirements.txt
python -m panda_lab fetch
python -m panda_lab --case shift-1
```

两条分支都从第 72 帧开始。一条在 5.44 秒失败，另一条在 17.44 秒完成家务任务。两种结局都重现才算通过。

### 改变推力，再改变规则

在本地打开 [`panda_lab/example.html`](panda_lab/example.html)，同一初态下给托盘 9 档推力。**0.5 N** 时，误差超过阈值，但两条分支都成功。**1.06 N** 时，只有复测能成功。把阈值从 **1× 拖到 12×**，这个初态下能保住所有成功、同时省去几次复测？

完成 Panda 配置后，可以运行下面的命令生成新对照。再换个初态种子，检验刚才的规则还能不能用。如果新观测没有匹配到 Fast-RUA 录制结果，报告会明确说明此次使用 JEPA 回退规则。

```bash
python -m panda_lab.explore --seed 19 --forces 0 0.5 1.06 --out trial.html
```

## 模型怎样参与决策

| 模块 | 要观察的问题 | 这里实际做了什么 |
| --- | --- | --- |
| **V4.1 Flash** | 纠错时，哪些已完成的步骤要保住？ | 读取两种顺序的预案选择实录，两次都选了 `protect_progress`，与本地默认方案相同。 |
| **联合嵌入预测架构 JEPA** | 根据近期观测和控制指令预测，120 毫秒后的状态出乎意料吗？ | 浏览器运行本项目的小型状态或夹爪预测器。Panda 实验用 Python 重新运行状态预测器。页面无需加载大型视频模型。 |
| **机器人使用智能体 RUA** | 机械臂下降前，正反选项顺序能否及时给出一致建议？ | 入门课读取 [Fast-RUA](https://github.com/roboterax/Fast-RUA) 已存打分，单独的[计时实验](docs/amma.zh-CN.md)可在本地 GPU 上重新跑双序推理。 |
| **控制器与几何检查** | 谁可以推翻模型建议？ | 最初的 Panda 演示在分票时使用 JEPA 阈值，计时实验保留本地价值决策。G1 会根据指距与杯位偏移否决等待建议。 |
| **从执行中学习** | 漏音或杯子移位后，什么发生了变化？ | [并排比较策略](docs/phase4.zh-CN.md)。MLP、GRU 或 ACT 输出五指按键请求。抓杯价值模型预测复测的作用。两者都保留原运动控制器。 |
| **SmolVLA** | 这条动作指令来自哪两个视角和哪条语言指令？ | [LeRobot 原生实验](docs/lerobot-libero.zh-CN.md)在 CPU 上重新推理。打开报告时查看的是已完成的实录。 |
| **视觉语言动作策略 VLA** | 接管后，整个回合更容易成功吗？ | 单独的 π₀.₅-JEPA 实验回放决策，重新计算预算。运行 `python vla_lab/check.py` 可核对 143 组策略与预算组合。 |

在 `shift-1` 里，模型本来两次都选旧杯位。加入预测误差后，只有倒序那一票改变了。由于两票不一致，控制器按阈值决定复测。换到 `shift-447`，两票仍然一致选错。[逐项查看输入、分数与回退规则](MODEL_GUIDE.md)或[阅读架构设计](ARCHITECTURE.md)。

### JEPA 触发了报警，Fast-RUA 却给了两个答案

在本地打开[监控实录](vla_lab/monitor.html)。选择「意见分歧」，从第 60 步退回到第 55 步。第一次越线时 VLA 继续执行。五步后再次越线，监控器请求 Fast-RUA 按两种菜单顺序投票。两次选出的工具不同，控制器把任务交还给 VLA。再看「短暂越线」，为什么这次没有请求接管？

![24×24 视觉块误差图，两次检查都超过阈值。Fast-RUA 先投移动再投复查。工具未执行，两路都在第 104 步成功。](docs/media/monitor-zh.png)

*实录来自 LIBERO 仿真中的 π₀.₅-JEPA、V-JEPA 2.1 和 Fast-RUA。页面离线运行。可以[查看数值明细](docs/libero-task5.csv)或[从头运行实验](docs/libero.zh-CN.md)。*

## 实验结果

| 受控对照 | 观察到的结果 | 值得继续问的问题 |
| --- | --- | --- |
| Panda，24 局移杯 | 沿用旧位 **17/24**，联动 **23/24**，仅 JEPA **24/24**，始终复测 **24/24** | 联动没能超过简单复测，什么情况下值得增加一次模型判断？ |
| Panda，同样 24 个初态，杯位稳定 | 四种方法均 **24/24** | 只看成功率，能判断多花的检查时间是否值得吗？ |
| G1，12 个初态 × 5 种条件 | 几何规则与带检查的联动策略逐局同选，均 **60/60** | 当前数据无法证明比几何规则更好。增加哪些扰动才能区分二者？ |
| [G1 钢琴，第 4 音受阻](docs/piano-setup.zh-CN.md) | 阻塞 6 帧时，限时补按的音符 F1 为 **0.9677**，持续追弹为 **0.9375**。 | 两种策略都通过了回合阈值，能听出多按的迟到音吗？ |
| [SmolVLA，4 个 LIBERO 任务](docs/results.zh-CN.md) | Spatial、Object、Goal、LIBERO-10 各测第 0 个任务，依次成功 **5/5、4/5、5/5、2/5**。 | 小样本用于检验接入流程，无法代表完整套件的表现。 |
| LIBERO Spatial，72 局开发集 | 继续 VLA 成功 **49/72**。不限预算的 P3 成功 **38/72**，救回 6 局、误伤 17 局。 | 看起来有帮助的接管，为什么降低了总成功数？ |
| [LIBERO Spatial，任务 5 另留 3 个初态](docs/libero.zh-CN.md#监控器在什么时候交给了-rua) | 开关自适应恢复均成功 **8/9**。3 次报警引发 6 次 Fast-RUA 调用，实际复查 2 次。 | 逐票查看，为什么多做了检查却没有改变结局？ |
| [Fast-RUA，120 个新初态](docs/rua-calibration.zh-CN.md) | 输入位移并标定阈值后复测 **92** 次。标定 JEPA 阈值只需 **58** 次。两者均成功 120 次。 | 成功率会掩盖反复测量的成本。 |
| [V-JEPA 2.1 位移预测](docs/jepa-forecast.zh-CN.md) | 预测 480 毫秒后杯面中心位移，平均误差 **3.22 毫米**，像素基线 **2.60 毫米**。 | 比较时保留成本低的对照。 |
| [LIBERO 中的 SmolVLA](docs/vla-study.zh-CN.md) | 每执行 5、10 或 25 步重新规划，三组均成功 **8/12**。 | 相同成功率下，单例可能一胜一负。 |
| [G1 补按控制](docs/piano-rl.zh-CN.md) | 压力测试中 PPO 通过 **380/384**，冻结的 GRU-17 通过 **279/384**。 | 三个训练种子下，结合触键与时钟的规则都能复现 PPO 的动作。 |

实验采用配对初态，部分条件共享同一个起点。演示案例按教学需要挑选，表中为受控仿真的描述性结果。是否能推广到新任务和真机仍需验证。[复核 VLA 数据](vla_lab/README.md#中文) · [查看评测方案](ARCHITECTURE.md)。

## 项目规划

| 阶段 | 计划做什么 | 用什么验证 |
| --- | --- | --- |
| **当前 · 人人能动手** | 体验离线课程，对比 Panda 抓取和 G1 钢琴策略，或通过 LeRobot 评测 SmolVLA。 | [逐例校验与限制](docs/results.zh-CN.md)、原生数据集读写和实际漏音。 |
| **当前 · 从执行中学习** | 训练[钢琴策略](docs/pianobc.zh-CN.md)和[抓杯干预价值预测器](docs/intervention.zh-CN.md)，与原控制器对照。 | 在[配对实验](docs/phase4.zh-CN.md)里查看实际起音、挽回、误伤和额外代价。 |
| **当前 · 研究单个模型** | [八项独立实验](docs/phase4.zh-CN.md#分开阅读各条实验路线)，分别考察 Fast-RUA、V-JEPA、SmolVLA、OpenPI 与 PPO。 | 各自采用配对对照，单独标明新仿真、已存推理与回放。 |
| **下一步 · 恢复策略** | 留出新任务与新布局，改变选项顺序、观测成本和延迟。 | 按初态报告救回与误伤、决策耗时、跨任务不确定性。 |
| **再往后 · 跨本体与多任务** | 把 Studio 任务拆成可单独安装的实验。将同一恢复规则从机械臂迁到 Go2、G1，再验证家务与钢琴。 | 除成功率外，记录碰撞、跌倒、被破坏的子目标和节拍误差。 |
| **长期 · 迁移到真机** | 从传感器记录回放和受监督的旁路观察开始，经过独立安全评审后再规划受限试验。 | 量化仿真与真机差异、干预时延和停止行为。当前不支持真机控制。 |

**Adaptive Multi-Model Agent（AMMA）** 是可选的原创[多模型调度实验](docs/amma.zh-CN.md)。主实验 624 例中按需调用 95 次 State-JEPA，与本地策略一样成功 623 次。受限观测下，Qwen 预先生成的计划减少了 63 次复测，简单统计表也做出了相同选择。其他路线均可独立使用。

[技术架构与实验计划](ARCHITECTURE.md) · [贡献指南](CONTRIBUTING.md#中文) · [作者与上游来源](AUTHORS.md#中文) · [引用信息](CITATION.cff)

原创代码采用 [MIT 许可](LICENSE)。原创教材与图例采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。详见[适用范围与第三方条款](AUTHORS.md#中文)。

<!-- learning:start -->

## 100 个学习仓库

每阶段按建议顺序列出 10 个仓库，每个仓库配一个能检查结果的小练习。初学者从 001 开始，已掌握的内容可以跳过。只想读懂这次抓取实验，可以走下面的短路线。

**抓取实验路线**　001 → 003 → 012 → 034 → 035 → 063 → 074 → 084 → 094

下载后打开 [离线学习清单](learning/index.html)，按编号或关键词搜索，切换中英文，勾选完成进度。另见[分方向学习建议](learning/README.md#中文)。

于 2026-12-23 核对了 100 个不同的 GitHub 公开仓库。练习由本项目设计，未逐项安装全部项目。训练、权重、硬件和许可要求请查看各仓库说明。先在仿真中练习。

<details open>
<summary><strong>001–010 · Python、数据与神经网络</strong></summary>

读懂一张回合结果表，画出对照图，再训练一个小模型。

| 顺序 | 仓库 | 动手做什么 |
| ---: | --- | --- |
| 001 | [python/cpython](https://github.com/python/cpython) | 用 Python 循环打印超过设定上限的关节角度。 |
| 002 | [jupyterlab/jupyterlab](https://github.com/jupyterlab/jupyterlab) | 运行两个笔记本单元格，修改第一个后重跑两格并比较输出。 |
| 003 | [numpy/numpy](https://github.com/numpy/numpy) | 将十二个读数排成四行，计算每列均值。 |
| 004 | [pandas-dev/pandas](https://github.com/pandas-dev/pandas) | 读取 `vla_lab/paired.csv`，选一个干预额度，按策略统计成功次数。 |
| 005 | [matplotlib/matplotlib](https://github.com/matplotlib/matplotlib) | 把上一步按策略统计的成功次数绘成柱状图。 |
| 006 | [scipy/scipy](https://github.com/scipy/scipy) | 用五个时刻的位置拟合三次样条，再采样速度。 |
| 007 | [scikit-learn/scikit-learn](https://github.com/scikit-learn/scikit-learn) | 用鸢尾花数据训练逻辑回归，报告留出集准确率。 |
| 008 | [pytorch/pytorch](https://github.com/pytorch/pytorch) | 用自动微分计算平方函数在 3 处的导数并核对结果。 |
| 009 | [pytorch/tutorials](https://github.com/pytorch/tutorials) | 加载一批 FashionMNIST 数据，打印图像和标签的形状。 |
| 010 | [pytorch/examples](https://github.com/pytorch/examples) | 用 MNIST 示例训练一轮，记录测试集准确率。 |

</details>

<details>
<summary><strong>011–020 · 运动学、控制与运动规划</strong></summary>

解释如何把目标位姿转成机械臂能执行的关节轨迹。

| 顺序 | 仓库 | 动手做什么 |
| ---: | --- | --- |
| 011 | [petercorke/spatialmath-python](https://github.com/petercorke/spatialmath-python) | 用 SE3 组合平移与旋转，交换顺序后比较结果。 |
| 012 | [petercorke/robotics-toolbox-python](https://github.com/petercorke/robotics-toolbox-python) | 改变 Panda 的一个关节角度，用 fkine 重算末端位姿。 |
| 013 | [Phylliade/ikpy](https://github.com/Phylliade/ikpy) | 求一个目标点的逆运动学解，再用正运动学验证。 |
| 014 | [NxRLab/ModernRobotics](https://github.com/NxRLab/ModernRobotics) | 运行四关节 JacobianSpace 示例，核对矩阵有六行四列。 |
| 015 | [stack-of-tasks/pinocchio](https://github.com/stack-of-tasks/pinocchio) | 运行 UR5 逆动力学示例，打印六个关节的力矩。 |
| 016 | [python-control/python-control](https://github.com/python-control/python-control) | 绘制两个时间常数不同的一阶系统的阶跃响应曲线。 |
| 017 | [m-lundberg/simple-pid](https://github.com/m-lundberg/simple-pid) | 修改锅炉示例的目标温度，对比实测与目标温度曲线。 |
| 018 | [AtsushiSakai/PythonRobotics](https://github.com/AtsushiSakai/PythonRobotics) | 移动 A* 栅格示例中的一个障碍物，对比规划路径。 |
| 019 | [ompl/ompl](https://github.com/ompl/ompl) | 调用 simplifySolution 前后分别打印刚体路径。 |
| 020 | [pantor/ruckig](https://github.com/pantor/ruckig) | 降低速度上限，比较相同起终点之间的运动用时。 |

</details>

<details>
<summary><strong>021–030 · ROS 2、导航与 MoveIt</strong></summary>

跟踪一条消息如何变成仿真动作。只想学单机物理实验也可以直接去第 4 阶段。

| 顺序 | 仓库 | 动手做什么 |
| ---: | --- | --- |
| 021 | [ros2/examples](https://github.com/ros2/examples) | 运行 Python 发布和订阅节点，核对消息序号是否一致。 |
| 022 | [ros/ros_tutorials](https://github.com/ros/ros_tutorials) | 启动 turtlesim，运行 draw_square 画出正方形。 |
| 023 | [ros2/rosbag2](https://github.com/ros2/rosbag2) | 录制海龟的速度指令，重置 turtlesim 后回放。 |
| 024 | [ros/urdf_tutorial](https://github.com/ros/urdf_tutorial) | 拖动关节滑块，在 RViz 中观察 URDF 模型的变化。 |
| 025 | [ros2/geometry2](https://github.com/ros2/geometry2) | 用 tf2_echo 查看机器人两个连杆坐标系之间的变换。 |
| 026 | [ros-controls/ros2_control_demos](https://github.com/ros-controls/ros2_control_demos) | 向仿真中的 RRBot 发送两个关节的目标位置并观察运动。 |
| 027 | [SteveMacenski/slam_toolbox](https://github.com/SteveMacenski/slam_toolbox) | 利用仿真激光扫描数据建图，并保存位姿图。 |
| 028 | [ros-navigation/navigation2](https://github.com/ros-navigation/navigation2) | 发送导航目标给仿真中的 Nav2，观察剩余距离。 |
| 029 | [moveit/moveit2_tutorials](https://github.com/moveit/moveit2_tutorials) | 运行首个 MoveIt C++ 教程，在 RViz 查看目标位姿。 |
| 030 | [moveit/moveit2](https://github.com/moveit/moveit2) | 用三个途经点规划笛卡尔路径，打印完成比例。 |

</details>

<details>
<summary><strong>031–040 · 物理仿真与 MuJoCo</strong></summary>

改一个物理参数并量出变化。完成 035 后就可以尝试 Panda 实验。

| 顺序 | 仓库 | 动手做什么 |
| ---: | --- | --- |
| 031 | [viblo/pymunk](https://github.com/viblo/pymunk) | 将箱子下落示例的重力减半，比较一百步后箱子的高度。 |
| 032 | [erincatto/box2d](https://github.com/erincatto/box2d) | 运行 HelloWorld，找出箱子静止时的高度。 |
| 033 | [bulletphysics/bullet3](https://github.com/bulletphysics/bullet3) | 修改 hello_pybullet.py 中的下落高度，比较落地时间。 |
| 034 | [google-deepmind/mujoco](https://github.com/google-deepmind/mujoco) | 让 MuJoCo 模型前进一百步，核对经过的仿真时间。 |
| 035 | [google-deepmind/mujoco_menagerie](https://github.com/google-deepmind/mujoco_menagerie) | 打开 Panda 的 scene.xml，用查看器控件移动一个关节。 |
| 036 | [google-deepmind/dm_control](https://github.com/google-deepmind/dm_control) | 重置小车倒立摆平衡任务，打印初始位置和速度。 |
| 037 | [kevinzakka/mjctrl](https://github.com/kevinzakka/mjctrl) | 修改 diffik.py 中的圆半径，观察 UR5e 的跟踪轨迹。 |
| 038 | [kevinzakka/mink](https://github.com/kevinzakka/mink) | 用逆运动学让 Panda 末端向前、向下各移动二十厘米。 |
| 039 | [google-deepmind/mujoco_mpc](https://github.com/google-deepmind/mujoco_mpc) | 切换图形界面中的小车倒立摆控制器开关，比较摆杆运动。 |
| 040 | [google-deepmind/mujoco_playground](https://github.com/google-deepmind/mujoco_playground) | 修改入门笔记本中的 nworld，比较状态观测的形状。 |

</details>

<details>
<summary><strong>041–050 · 强化学习与步态控制</strong></summary>

区分任务结束与超时，再测量仿真足式机器人的跟踪误差。

| 顺序 | 仓库 | 动手做什么 |
| ---: | --- | --- |
| 041 | [Farama-Foundation/Gymnasium](https://github.com/Farama-Foundation/Gymnasium) | 比较倒立摆五步与五十步上限下的终止和截断标志。 |
| 042 | [DLR-RM/stable-baselines3](https://github.com/DLR-RM/stable-baselines3) | 训练 PPO 平衡倒立摆，比较训练前后的回合长度。 |
| 043 | [vwxyzjn/cleanrl](https://github.com/vwxyzjn/cleanrl) | 切换三个随机种子运行 ppo.py，绘制回合回报曲线。 |
| 044 | [Farama-Foundation/PettingZoo](https://github.com/Farama-Foundation/PettingZoo) | 固定随机种子和动作，比较活塞推球在两种时间惩罚下的奖励。 |
| 045 | [Farama-Foundation/Gymnasium-Robotics](https://github.com/Farama-Foundation/Gymnasium-Robotics) | 记录 FetchReach 中夹爪到目标点的距离。 |
| 046 | [leggedrobotics/rsl_rl](https://github.com/leggedrobotics/rsl_rl) | 将 PPO 的裁剪参数减半，比较同一行走任务的回报。 |
| 047 | [isaac-sim/IsaacLab](https://github.com/isaac-sim/IsaacLab) | 比较 ANYmal-D 在训练初期与后期的步行速度跟踪误差。 |
| 048 | [unitreerobotics/unitree_rl_lab](https://github.com/unitreerobotics/unitree_rl_lab) | 对比 Go2 和 G1 仿真行走时的指令速度与实测速度。 |
| 049 | [NVlabs/ProtoMotions](https://github.com/NVlabs/ProtoMotions) | 逐帧比较 G1 的仿真步态与绿色参考动作。 |
| 050 | [LeCAR-Lab/ASAP](https://github.com/LeCAR-Lab/ASAP) | 回放 G1 侧跳仿真，观察双脚落地时的姿态。 |

</details>

<details>
<summary><strong>051–060 · 感知、操作与模仿学习</strong></summary>

从图像追踪到位姿估计与操作策略，完成一次抓取测试。

| 顺序 | 仓库 | 动手做什么 |
| ---: | --- | --- |
| 051 | [DLR-RM/BlenderProc](https://github.com/DLR-RM/BlenderProc) | 渲染同一桌面场景在两个视角下的深度图和实例掩码。 |
| 052 | [NVlabs/FoundationPose](https://github.com/NVlabs/FoundationPose) | 跟踪合成 RGB-D 序列中的已知物体，测量平移误差。 |
| 053 | [ethz-asl/vgn](https://github.com/ethz-asl/vgn) | 比较积木随机堆放和紧密排列时的抓取成功率。 |
| 054 | [NVlabs/curobo](https://github.com/NVlabs/curobo) | 规划仿真机械臂轨迹，加入箱子后重新规划绕行路径。 |
| 055 | [ARISE-Initiative/robosuite](https://github.com/ARISE-Initiative/robosuite) | 运行 Panda 的 Lift 任务，测量方块的竖直位移。 |
| 056 | [ARISE-Initiative/robomimic](https://github.com/ARISE-Initiative/robomimic) | 使用 Lift 示范训练行为克隆策略，评测十次仿真抓取。 |
| 057 | [NVlabs/mimicgen](https://github.com/NVlabs/mimicgen) | 生成多次堆叠示范，比较积木的初始位置。 |
| 058 | [HumanCompatibleAI/imitation](https://github.com/HumanCompatibleAI/imitation) | 使用同一批倒立摆专家示范比较 BC 和 GAIL。 |
| 059 | [tonyzhaozh/act](https://github.com/tonyzhaozh/act) | 切换 ACT 的时序集成，比较双臂传递方块的仿真成功率。 |
| 060 | [real-stanford/diffusion_policy](https://github.com/real-stanford/diffusion_policy) | 比较两个扩散策略检查点在 Push-T 上的平均得分。 |

</details>

<details>
<summary><strong>061–070 · 数据集、任务与评测</strong></summary>

先选初态分布和成功标准，再比较策略。这里的 LIBERO 对应抓取复核实验。

| 顺序 | 仓库 | 动手做什么 |
| ---: | --- | --- |
| 061 | [huggingface/lerobot](https://github.com/huggingface/lerobot) | 检查 ALOHA 仿真中交接方块时的双臂动作。 |
| 062 | [mani-skill/ManiSkill](https://github.com/mani-skill/ManiSkill) | 核实 PickCube 是否要求方块到位且机械臂静止。 |
| 063 | [Lifelong-Robot-Learning/LIBERO](https://github.com/Lifelong-Robot-Learning/LIBERO) | 载入 LIBERO-Spatial 的三个初态，比较物体位置。 |
| 064 | [stepjam/RLBench](https://github.com/stepjam/RLBench) | 采样两种 ReachTarget 变体，对比目标颜色和指令。 |
| 065 | [Farama-Foundation/Metaworld](https://github.com/Farama-Foundation/Metaworld) | 解读两组 MT10 观测中的独热编码，找出任务编号。 |
| 066 | [mees/calvin](https://github.com/mees/calvin) | 记录每条 CALVIN 指令序列中首个失败的子任务。 |
| 067 | [facebookresearch/habitat-lab](https://github.com/facebookresearch/habitat-lab) | 比较 PointNav 直达和绕行的成功率与 SPL。 |
| 068 | [allenai/ai2thor](https://github.com/allenai/ai2thor) | 让智能体右转，从元数据中列出新进入视野的物体。 |
| 069 | [StanfordVL/BEHAVIOR-1K](https://github.com/StanfordVL/BEHAVIOR-1K) | 选择一项清洁任务，检查重置时哪些目标条件已满足。 |
| 070 | [allenai/procthor](https://github.com/allenai/procthor) | 使用两个随机种子生成住宅，比较房间数量与布局。 |

</details>

<details>
<summary><strong>071–080 · JEPA 与世界模型</strong></summary>

找到预测目标，确定真实观测最早何时可用，再回看实验中的 120 毫秒预测。

| 顺序 | 仓库 | 动手做什么 |
| ---: | --- | --- |
| 071 | [facebookresearch/dinov2](https://github.com/facebookresearch/dinov2) | 移动物体，比较冻结编码器前后的图块特征。 |
| 072 | [galilai-group/lejepa](https://github.com/galilai-group/lejepa) | 从最小示例找出防止表征坍塌的损失项。 |
| 073 | [facebookresearch/jepa](https://github.com/facebookresearch/jepa) | 画出一段训练视频的上下文掩码和目标掩码。 |
| 074 | [facebookresearch/vjepa2](https://github.com/facebookresearch/vjepa2) | 沿代码追踪动作如何进入视频预测器。 |
| 075 | [gaoyuezhou/dino_wm](https://github.com/gaoyuezhou/dino_wm) | 从目标图像跟到规划器生成的候选动作序列。 |
| 076 | [facebookresearch/jepa-wms](https://github.com/facebookresearch/jepa-wms) | 在相同场景和规划预算下比较两个预测器。 |
| 077 | [nicklashansen/tdmpc2](https://github.com/nicklashansen/tdmpc2) | 找到规划器在潜在空间给候选轨迹评分的位置。 |
| 078 | [danijar/dreamerv3](https://github.com/danijar/dreamerv3) | 追踪一条想象轨迹如何用于更新策略和价值网络。 |
| 079 | [sg-jepa/sg-jepa](https://github.com/sg-jepa/sg-jepa) | 改变小任务中的重力，比较长时预测误差。 |
| 080 | [facebookresearch/robo_jepa](https://github.com/facebookresearch/robo_jepa) | 分清哪些观测送入冻结编码器、哪些动作送入预测器。 |

</details>

<details>
<summary><strong>081–090 · 视觉语言动作模型（VLA）</strong></summary>

追踪一条指令在策略中的传递，确认动作单位、时间跨度和控制权交接点。

| 顺序 | 仓库 | 动手做什么 |
| ---: | --- | --- |
| 081 | [cliport/cliport](https://github.com/cliport/cliport) | 拆解同一指令下的抓取位置与放置位置预测。 |
| 082 | [vimalabs/VIMA](https://github.com/vimalabs/VIMA) | 替换多模态提示中的物体图片，预测动作会怎样变化。 |
| 083 | [octo-models/octo](https://github.com/octo-models/octo) | 用同一观测比较语言指令和目标图像两种条件。 |
| 084 | [openvla/openvla](https://github.com/openvla/openvla) | 将一个解码后的动作词元还原到物理单位。 |
| 085 | [moojink/openvla-oft](https://github.com/moojink/openvla-oft) | 数一次推理会返回多少个未来动作。 |
| 086 | [OpenDriveLab/UniVLA](https://github.com/OpenDriveLab/UniVLA) | 跟踪一对视频帧如何生成潜在动作。 |
| 087 | [Physical-Intelligence/openpi](https://github.com/Physical-Intelligence/openpi) | 检查策略怎样转换观测并拆解连续动作块。 |
| 088 | [NVIDIA/Isaac-GR00T](https://github.com/NVIDIA/Isaac-GR00T) | 梳理一个机器人本体的观测字段和动作通道。 |
| 089 | [QwenLM/Qwen-VLA](https://github.com/QwenLM/Qwen-VLA) | 画出视觉语言主干与动作专家之间的接口。 |
| 090 | [SpriteWithoutIce/openpi_jepawam](https://github.com/SpriteWithoutIce/openpi_jepawam) | 追踪未来帧目标如何从预计算进入 π₀.₅ 训练损失。 |

</details>

<details>
<summary><strong>091–100 · 机器人使用智能体（RUA）与失败分析</strong></summary>

区分工具建议和实际动作，在相同初态下分别统计救回和误伤的回合。

| 顺序 | 仓库 | 动手做什么 |
| ---: | --- | --- |
| 091 | [huangwl18/VoxPoser](https://github.com/huangwl18/VoxPoser) | 把一条空间指令拆成目标图和避障图。 |
| 092 | [Hebbian-Robotics/rua](https://github.com/Hebbian-Robotics/rua) | 只读代码，跟踪类型化任务的校验与编译过程。 |
| 093 | [fast-rua/ORA](https://github.com/fast-rua/ORA) | 对照同一仿真任务的代码执行与工具调用两种方案。 |
| 094 | [roboterax/Fast-RUA](https://github.com/roboterax/Fast-RUA) | 从一条观测追踪到工具系统提出的候选技能。 |
| 095 | [DAGroup-PKU/PyRUA-Lean](https://github.com/DAGroup-PKU/PyRUA-Lean) | 查看示例回合，分别统计观测和动作的词元数。 |
| 096 | [synsis/StreamRUA](https://github.com/synsis/StreamRUA) | 标出流式指令可执行和可中断的时刻。 |
| 097 | [simpler-env/SimplerEnv](https://github.com/simpler-env/SimplerEnv) | 比较同一操作策略的视觉匹配与多变体汇总结果。 |
| 098 | [OpenMOSS/VLABench](https://github.com/OpenMOSS/VLABench) | 将长指令拆成里程碑，逐项检查成功判定。 |
| 099 | [RoboTwin-Platform/RoboTwin](https://github.com/RoboTwin-Platform/RoboTwin) | 固定策略，对照双臂任务的标准与随机化场景。 |
| 100 | [EmbodiedBench/EmbodiedBench](https://github.com/EmbodiedBench/EmbodiedBench) | 比较一次导航和一次操作失败，记录各自缺失的观测。 |

</details>

<!-- learning:end -->
