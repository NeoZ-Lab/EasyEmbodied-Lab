# EasyEmbodied Lab · 开源生态与复用边界

**作者 ZZH** · [English](ecosystem.md) · [架构](architecture.zh-CN.md) · [首页](../README.zh-CN.md)

## 首批科研环境的技术选择

加载数据和策略用 LeRobot，测试机械臂操作用 LIBERO。只做第一课，两者都不用装。抓杯和钢琴沿用原来的 MuJoCo 控制器，项目用适配器把它们接到同一套实验命令下。以后要换控制器，得先说明换它能解决什么问题，再检查相同条件下机器人做出的动作是否一致。

所有基础方法和课程都能在没有 AMMA 时运行。[独立实验](phase4.zh-CN.md)各自完成训练、推理和仿真，工作台只负责展示它们的结果。

早期方案打算单独设计模型接口、训练器、插件目录和数据格式。现在这些工作交给各框架原有的工具。EasyEmbodied Lab 负责选择实验，检查策略能否读到需要的观测、能否发出合法动作，再把不同方法的结果记下来供比较。图中虚线表示还在计划中的工作。

```mermaid
flowchart TD
  UI[EasyEmbodied Lab · CLI / lessons] --> A[Local run and comparison]
  A --> B[First Lab · recorded decisions]
  A --> C[Studio · Panda / Piano]
  A --> D[LeRobot runtime]
  A --> X[External Gymnasium task]
  D --> E[LeRobotDataset / processors]
  D --> F[PreTrainedPolicy / plugins]
  D --> G[LeRobot evaluation]
  G --> H[Gymnasium / hf-libero / robosuite]
  H --> I[MuJoCo]
  C --> I
  A --> J[Decision trace / matched evidence]
  D -. training .-> K[lerobot-train]
  L[AMMA · optional Panda scheduler] --> J
  C --> M[Gymnasium · G1 retry gate]
  M --> N[Stable-Baselines3 PPO]
  S[Fast-RUA / V-JEPA / OpenPI / SmolVLA studies] --> J
  J --> W[Workbench · measurements and lessons]
```

### 哪个接口负责什么

- **数据。** 复用 [LeRobotDataset v3](https://huggingface.co/docs/lerobot/en/lerobot-dataset-v3) 的元数据、回合索引、Parquet 与相机视频。划分来源、分叉编号、截断标记和决策成本独立保存，不能送给模型。报告 JSON 只索引证据，不生成第二份训练语料。
- **策略。** 复用 LeRobot 的[外部策略包机制](https://huggingface.co/docs/lerobot/en/bring_your_own_policies)、预训练加载器、前后处理。小课沿用 `choose(obs)`，不要求安装深度学习依赖。
- **评测。** [LeRobot LIBERO](https://huggingface.co/docs/lerobot/en/libero) 负责标准回合、动作处理和环境成功判定。保留每回合结果与明确的任务编号。原科研环境的快照实验采用不同复位方式，单列报告。
- **环境。** 新的通用强化学习环境优先采用 [Gymnasium 的 reset 和 step](https://gymnasium.farama.org/api/env/)，分别报告终止与截断，声明真实动作和观测空间。兼容场景使用 [SB3 检查器](https://stable-baselines3.readthedocs.io/en/master/guide/custom_env.html)。一次已录决策的两条后续分支保留为有限反事实表，不模拟不存在的状态转移。
- **执行。** 保留本体原生控制环。[MuJoCo 状态](https://mujoco.readthedocs.io/en/stable/programming/simulation.html)不能保存 Python 控制器、消息延迟或策略记忆。分叉时必须一同恢复。若不同策略无法合法重建历史，从共同起点复位比较。

### 模块复用与许可证清单

下表记录核查时的仓库或材料声明。分发前分别复核所用版本、网格、数据和权重。代码许可证不能代替其加载的全部材料的授权。

| 组件 | 复用范围与边界 | 上游声明 |
|---|---|---|
| [LeRobot](https://pypi.org/project/lerobot/0.7.1/) | 数据、模型、处理器、执行与评测。复用原生 ACT 策略。[钢琴研究](pianobc.zh-CN.md)另行训练轻量对照策略 | [Apache-2.0](https://github.com/huggingface/lerobot/blob/v0.7.1/LICENSE) |
| [HF LIBERO](https://github.com/huggingface/lerobot-libero) 与[原版 LIBERO](https://github.com/Lifelong-Robot-Learning/LIBERO) | 自然语言任务、BDDL、初态、相机、成功判定和控制。HF 分支与原版解释器隔离 | [HF 分支 MIT](https://github.com/huggingface/lerobot-libero/blob/main/LICENSE) · [原版 MIT](https://github.com/Lifelong-Robot-Learning/LIBERO/blob/master/LICENSE) |
| [Gymnasium](https://gymnasium.farama.org/api/env/) 与 [Stable-Baselines3](https://stable-baselines3.readthedocs.io/en/master/guide/custom_env.html) | 环境生命周期、包装器、向量化与 [PPO 补按训练](piano-rl.zh-CN.md)。基础课不依赖它们 | [Gymnasium MIT](https://github.com/Farama-Foundation/Gymnasium/blob/main/LICENSE) · [SB3 MIT](https://github.com/DLR-RM/stable-baselines3/blob/master/LICENSE) |
| [robosuite](https://robosuite.ai/docs/overview.html) 与 [MuJoCo](https://github.com/google-deepmind/mujoco) | 机器人定义、控制器与物理。经 LIBERO 或现有原生绑定复用。固定碰撞与控制参数 | [robosuite MIT](https://github.com/ARISE-Initiative/robosuite/blob/master/LICENSE) · [MuJoCo Apache-2.0](https://github.com/google-deepmind/mujoco/blob/main/LICENSE) |
| [RoboCasa](https://robocasa.ai/docs/introduction/installation.html) | 后续做长时家务迁移。独立准备资产与其指定的 robosuite 分支。换厨房后需另列任务定义与评分 | [代码 MIT](https://github.com/robocasa/robocasa/blob/main/LICENSE)，另查模型和纹理 |
| [RoboPianist](https://github.com/kevinzakka/robopianist) 与 [dm_control](https://github.com/google-deepmind/dm_control) | 可作为独立手部基准，复用 MIDI 工具、奖励和任务定义。现有 G1 本体、指序、时序与物理触键计分保持独立 | [RoboPianist Apache-2.0](https://github.com/kevinzakka/robopianist/blob/main/LICENSE) · [dm_control Apache-2.0](https://github.com/google-deepmind/dm_control/blob/main/LICENSE)，另查曲目权利 |
| [OpenPI](https://github.com/Physical-Intelligence/openpi) | 复用训练时的输入输出变换和已有 π₀.₅ 服务。JAX 及定制环境隔离。比较前核对坐标系与动作归一化 | [代码 Apache-2.0](https://github.com/Physical-Intelligence/openpi/blob/main/LICENSE)，逐项复核权重条款 |
| [Isaac Lab](https://isaac-sim.github.io/IsaacLab/main/index.html) | 以后做并行步态与人形实验。先验证执行器与复位语义。Isaac Sim、驱动和 GPU 另设环境 | [BSD-3-Clause 及附加声明](https://github.com/isaac-sim/IsaacLab/blob/main/LICENSE)。[上游说明](https://github.com/isaac-sim/IsaacLab)另列模拟器与第三方限制 |
| [V-JEPA](https://github.com/facebookresearch/vjepa2) 与 [Fast-RUA](https://github.com/roboterax/Fast-RUA) | 可选教师与工具选择器。状态预测、视频编码、受限缓存投票和在线工具调用分别记录 | [V-JEPA 代码大部分为 MIT，部分文件为 Apache-2.0](https://github.com/facebookresearch/vjepa2#license) · [Fast-RUA 代码 Apache-2.0](https://github.com/roboterax/Fast-RUA/blob/76cde4285fe89b47512dc12028fde914704b1dfa/LICENSE)，权重和数据单列 |

[lerobot/libero 数据](https://huggingface.co/datasets/lerobot/libero)、[SmolVLA LIBERO](https://huggingface.co/lerobot/smolvla_libero) 与 [SmolVLM 处理器](https://huggingface.co/HuggingFaceTB/SmolVLM2-500M-Video-Instruct)的上游卡片标注 Apache-2.0。记录各自的来源和修订号。[独立的 LIBERO 仿真资产](https://huggingface.co/datasets/lerobot/libero-assets)在核查时没有明确的数据卡授权，继续外置。[项目署名与许可](../AUTHORS.md)沿用原创代码 MIT、原创教材与图例 CC BY 4.0。原有 CPU 练习继续使用[项目自有的小型预测器](../panda_lab/README.md)。本次研究更新不包含新训练权重、上游资产、凭据或原始训练轨迹。

### 版本兼容方案

| 进程 | 已测或选定的约束 | 隔离理由 |
|---|---|---|
| 教学 | Python 3.10+ 标准库，浏览器报告可独立打开 | 无需仿真、GPU、密钥、网络、上游权重 |
| Panda 与 Studio | [Panda 依赖](../panda_lab/requirements.txt)、[Studio 依赖](../playground/requirements.txt)与配套网格。原基线 Python 3.12、MuJoCo 3.3.7、NumPy 2.2.6 | 保留帧号、传感器标定、状态恢复与执行器行为 |
| 已有 `./lab` | Python 3.10、[MuJoCo 3.2.3、robosuite 1.4.1](../libero_lab/requirements-sim.txt)、原始 LIBERO 与 Gym | 保留历史初态、分支核对与服务接口 |
| LeRobot 与 HF LIBERO | 独立 Linux Python 3.12 环境。[LeRobot 0.7.1](https://pypi.org/project/lerobot/0.7.1/) 的 `smolvla,libero,evaluation` 与 [hf-libero 0.1.6](https://pypi.org/project/hf-libero/0.1.6/)、robosuite 1.4.0、Gymnasium 1.4.0、MuJoCo 3.3.7、Torch 2.12.1+cpu。[精确依赖](../easyembodied/requirements-libero-cpu.txt)与[运行命令](lerobot-libero.zh-CN.md) | 两个发行包可能导入同名 LIBERO 模块。LeRobot 使用 Gymnasium、输入输出处理器和权重指定的相机名。不要复制旧 Gym 空间、改错相机方向或重复缩放夹爪 |
| 后续集成 | RoboCasa 按[安装说明](https://robocasa.ai/docs/introduction/installation.html)使用指定的 robosuite 分支。dm_control / RoboPianist、OpenPI、Isaac Sim 另设环境 | 这些是后续备选。完成实测前不声称已安装、能成功或性能优异 |

以[数据卡](https://huggingface.co/datasets/lerobot/libero)和 [LeRobot LIBERO 指南](https://huggingface.co/docs/lerobot/en/libero)为起点。数据采样率、环境步进频率、动作块长度和推理频率分开记录。权重的重命名和归一化只执行一次。保留 RGB、状态、指令、控制模式、划分、种子与初态标识。一个回合只能说明链路是否跑通，不能估计基准成功率。

### 为什么需要这五项自主开发

1. **交互教学。** 双语展示可见输入如何影响动作和结局。通用模型加载器不能解释特定否决或顺序分歧。
2. **反事实分叉。** 对同一状态运行两条真实物理后续，核查共享了什么。仅汇总成功率看不出哪一次干预救回或改坏任务。
3. **多模型调度。** [AMMA](amma.zh-CN.md)记录请求、成本、时效与最终动作归属。Panda 实验有从不调用和始终调用两组对照。[钢琴 PPO](piano-rl.zh-CN.md)使用 Gymnasium 和 Stable-Baselines3 训练，导出的策略在本地推理时无需加载训练器。
4. **异常监控。** 保留未截断的分数、阈值、到期帧及缺失，另存旧截断特征用于回归。误差超限不能直接解释成可救的失败。
5. **恢复决策。** 在相同时间和代价预算下比较候选动作相对继续执行的价值。分析器在选择封存后才能看到成对结局，这类标签不能传入策略。

先采用静态任务绑定、可信本地策略、LeRobot 原生评测和现有物理循环。出现两个实际复用需求再提取新接口。其他生态能够补充独立运行器，核心不强制导入 LeRobot。
