# Authorship, provenance and terms

**EasyEmbodied Lab · Author ZZH** · [中文](#中文) · [Home](README.md)

ZZH created the experiments, controls, small simulation predictors, analysis tools, teaching material and interface in this project. The lab studies simulation. Its results do not certify a physical robot.

## What is in this repository

| Material | Origin and scope |
| --- | --- |
| [Browser comparison](demo/index.html) and [model illustrations](docs/media) | The eight-case viewer and decision screenshots use selected simulated poses, measurements and [simplified drawings](demo/src/drawing.js). The two-arm video has its own [MuJoCo runs](docs/tray-shift.md). |
| [Simulation films](README.md#demo-videos) and [offline player](demo/videos.html) | ZZH’s camera work, procedural sets, graphics and edits. The [renderer](tools/films) follows recorded body transforms. The tray experiment uses new runs on Panda and reBot. The six Studio edits retain their original motion, timing and two piano audio streams. [Production notes](docs/simulation-films.md). |
| [Model Rush](docs/games.md) | Original obstacle courses, measured poses, contacts, timing and numbered choices. The [offline viewer](demo/games) includes decimated visual surfaces from the two pinned robot models with upstream notices in [geometry.js](demo/games/geometry.js). See [the converter](tools/build_race_meshes.py). Original OBJ/STL files, raw conversations, keys and third-party weights stay outside the checkout. |
| [First Lab](first_lab/data) | Project-generated observation summaries, menu scores, choices and outcomes for Panda and G1. Outcomes live in a separate file. |
| [Panda Lab](panda_lab/data) | A lab-trained numerical state predictor, thresholds, recorded votes, verification targets and an asset checksum manifest. The [force example](panda_lab/example.html) contains output from paired physics runs. |
| [VLA study](vla_lab/README.md), [visual monitor](vla_lab/monitor.html) and [task 5 comparisons](docs/libero-task5.csv) | Derived numeric records, a local viewer and verification code. The study uses simulated LIBERO tasks. It excludes raw camera footage, external checkpoints and network credentials. |
| [Experiment runner](easyembodied), [local examples](examples), [AI guide](AGENTS.md) and [Skill](.agents/skills/easyembodied-lab/SKILL.md) | Original adapters, checks and teaching workflows. Reports, robot meshes, upstream models and locally collected demonstrations stay in the user's data directory. |
| [Research charts](studies/index.html) and [tables](studies/summary.json) | ZZH’s bilingual analysis of aggregate simulation results. No raw camera frames, per-step actions, third-party checkpoints or API transcripts are embedded. |
| [Learning path](learning/README.md) | Original bilingual exercises and links to external projects. Those projects are not bundled with this repository. |

## Upstream projects

Please credit the projects and model authors relevant to your experiment. Follow their notices for source code, datasets, model weights, assets and services. Their requirements can differ.

| Role | Upstream source | How it is used |
| --- | --- | --- |
| Physics and robot | [MuJoCo](https://github.com/google-deepmind/mujoco) · [Franka Emika Panda in MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie/tree/fb36886b3023db08c198264e1e9956ab202c3e3b/franka_emika_panda) | CPU dynamics. The optional installer fetches the robot XML, meshes and [license](https://github.com/google-deepmind/mujoco_menagerie/blob/fb36886b3023db08c198264e1e9956ab202c3e3b/franka_emika_panda/LICENSE) separately. |
| [Second arm](examples/tray_shift) | [Seeed reBot Arm B601-DM](https://github.com/Seeed-Projects/reBot-DevArm/tree/d36bda5c5afeb87d420a72cbc38ee9ac15d27465/Rebot_Arm_description/DM) · [CERN-OHL-W-2.0 notice](https://github.com/Seeed-Projects/reBot-DevArm/blob/d36bda5c5afeb87d420a72cbc38ee9ac15d27465/Rebot_Arm_description/DM/mjcf/SOURCE_LICENSE.txt) | The explicit fetch command verifies the upstream coloured MJCF, its 41 distinct STL files and source licence. The example adds simulated servos and a fixed riser in memory. Upstream assets stay outside Git. |
| Offline rendering | [Blender](https://www.blender.org/) · [FFmpeg](https://ffmpeg.org/) | Cycles renders the original body poses. The tools, model files, local frame caches and controller weights are not distributed in this repository. |
| Learning and evaluation | [LeRobot](https://github.com/huggingface/lerobot/tree/v0.7.1) · [HF LIBERO](https://github.com/huggingface/lerobot-libero) · [Gymnasium](https://github.com/Farama-Foundation/Gymnasium) | Native data format, policy, processing, evaluation and simulator interfaces. See [the compatibility and license table](docs/ecosystem.md). |
| External data and checkpoints | [LIBERO data](https://huggingface.co/datasets/lerobot/libero) · [SmolVLA](https://huggingface.co/lerobot/smolvla_libero) · [SmolVLM2](https://huggingface.co/HuggingFaceTB/SmolVLM2-500M-Video-Instruct) · [LIBERO assets](https://huggingface.co/datasets/lerobot/libero-assets) | The [download manifest](easyembodied/libero_pins.json) identifies revisions and digests. The asset repository has no separate dataset card license listed at review time. No such files are redistributed here. |
| G1 piano | [Unitree RL Gym model](https://github.com/unitreerobotics/unitree_rl_gym/tree/276801e46c5d433564f24658bac64f254b7d2d4b/resources/robots/g1_description) | [The installer](tools/piano_assets.py) verifies a local copy or downloads the required subset and upstream notice. |
| Tasks | [LIBERO](https://github.com/Lifelong-Robot-Learning/LIBERO/tree/8f1084e3132a39270c3a13ebe37270a43ece2a01) · [robosuite](https://github.com/ARISE-Initiative/robosuite) · [LIBERO-Pro](https://huggingface.co/datasets/zhouxueyang/LIBERO-Pro/tree/c86fc3b8293185a6f373677018ff3e37f8391602) | Optional task environments and layout variants. They are installed independently. |
| Vision and action | [OpenPI](https://github.com/Physical-Intelligence/openpi) · [JEPA-WAM code](https://github.com/SpriteWithoutIce/openpi_jepawam/tree/cdf8413f59af3e59fea8e899f90c3d6bc8f9125f) · [JEPA-WAM models](https://huggingface.co/CokeAnd1ce/JEPA_WAM/tree/ca10ccbc191d8f56b4346487913e043b2722b6d2) · [V-JEPA 2.1](https://github.com/facebookresearch/vjepa2/tree/204698b45b3712590f06245fbfba32d3be539812) | Optional π₀.₅ policies and visual target encoder. The [feature probe](inference/prepare.py) applies a small local change to the pinned OpenPI sampler. The browser predictors are separate, small models trained in this lab. |
| Tool selection | [Fast-RUA](https://github.com/roboterax/Fast-RUA/tree/76cde4285fe89b47512dc12028fde914704b1dfa) · [4B SFT weights](https://huggingface.co/Haodong082399/Fast-RUA-4B-SFT/tree/80e4eac50d9a9a63e3c828af3ab6b6ec41c4d101) | The adapter scores a restricted list of skills. A local controller determines what can execute. |
| Planning | [Recorded Flash choices](panda_lab/data/flash.json) | The returned model identifier is included for provenance. The teaching labs read the plan offline. |
| Optional Studio | [Three.js](https://github.com/mrdoob/three.js) · [Safe Robotics Lab Go2 Atomic Skills](https://github.com/SafeRoboticsLab/go2_atomic_skills) · [Unitree RL Gym](https://github.com/unitreerobotics/unitree_rl_gym) | Full-body visualization and additional simulated robots depend on separate assets. The large Studio archive is excluded. |

## Terms

Copyright © 2026 ZZH. The scope depends on the material, including in files that combine code and prose.

- The project's original software, scripts, tests, executable examples and user interface code use the [MIT License](LICENSE). Retain the copyright and license notice when redistributing the software.
- Original guides, exercises, explanatory text and illustrations, including the README figures, use [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) ([legal text](docs/CC-BY-4.0.txt)). Credit ZZH and EasyEmbodied Lab, link to the source and license, and indicate changes.
- Neither grant changes third-party rights or independently licenses upstream code, models, datasets, robot assets or service outputs. Check their own terms before reuse. Recorded observations, model outputs and predictor weights have no separate license grant here.

When adapting a lesson, you can write “Adapted from [EasyEmbodied Lab](https://github.com/NeoZ-Lab/EasyEmbodied-Lab) by ZZH, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).” Briefly describe your changes.

## 中文

**EasyEmbodied Lab · 作者 ZZH** · [中文首页](README.zh-CN.md)

ZZH 负责本项目的仿真实验、控制与分析工具、小型预测器、交互界面和教学内容。当前结果只来自仿真。

- [演示页面](demo/index.html)和模型截图使用简化的工具、杯子与家具。[第一课](first_lab/data)保留观测摘要、投票和分支结果，结果独立存放。首页的[双机移杯实验](docs/tray-shift.zh-CN.md)另行运行两套 MuJoCo 模型。
- [演示视频](README.zh-CN.md#演示视频)和[离线播放器](demo/videos.html)使用 ZZH 制作的三维布景、镜头、图例和剪辑。[渲染工具](tools/films)根据实际记录的刚体位姿出图。六段 Studio 影片保留原始运动、剪辑时间和两段钢琴音轨。详见[制作说明](docs/simulation-films.zh-CN.md)。
- [Seeed reBot Arm B601-DM](https://github.com/Seeed-Projects/reBot-DevArm/tree/d36bda5c5afeb87d420a72cbc38ee9ac15d27465/Rebot_Arm_description/DM) 使用上游彩色 MJCF、网格及[授权说明](https://github.com/Seeed-Projects/reBot-DevArm/blob/d36bda5c5afeb87d420a72cbc38ee9ac15d27465/Rebot_Arm_description/DM/mjcf/SOURCE_LICENSE.txt)。仿真中补充了位置伺服和固定底座。机器人文件按需下载，不随仓库分发。
- [男模女模向前冲](docs/games.zh-CN.md)包含原创赛道、仿真姿态、触发时刻和 API 模型选择的工具编号。[转换器](tools/build_race_meshes.py)从两套固定版本的机器人模型生成轻量显示网格，保留上游来源和许可，见 [geometry.js](demo/games/geometry.js)。原始 OBJ/STL 文件、对话原文、密钥和第三方权重不随仓库分发。
- [Panda 数据](panda_lab/data)包含本项目训练的数值预测器、校准阈值、模型选择实录、复现对照和校验清单。[推力样例](panda_lab/example.html)来自同初态物理分支。机器人描述与网格由使用者另行获取。
- [VLA 实验](vla_lab/README.md#中文)提供仿真衍生数据、页面和核验代码，未附原始视频、外部检查点或凭证。选用的 V-JEPA 视觉教师与浏览器的小型状态预测器用途不同。
- [研究图表](studies/index.html)和[汇总表](studies/summary.json)为 ZZH 根据仿真实验编写的双语分析。未嵌入原始相机帧、逐步动作、第三方权重或 API 对话原文。
- [新实验入口](docs/experiments.zh-CN.md)复用 LeRobot、HF LIBERO、Gymnasium、SmolVLA 与 Unitree G1。[版本与许可说明](docs/ecosystem.zh-CN.md)区分代码、数据、模型与仿真资产。LIBERO 的独立资产仓库在核查时未展示单独的数据卡许可，项目未随附这些材料。
- 上表列出仿真引擎、机器人描述、LIBERO、OpenPI、JEPA-WAM、V-JEPA、Fast-RUA、预案记录和 Studio 的具体来源。引用时请同时标明实际用到的上游工作。[学习清单](learning/README.md#中文)仅含原创练习和链接。

版权所有 © 2026 ZZH。同一文件中包含代码与教程时，按各自内容区分许可。

- 项目原创软件、脚本、测试、可执行示例和界面代码采用 [MIT 许可](LICENSE)。再分发软件时请保留版权和许可声明。
- 原创教程、练习、讲解文字与图例（含首页插图）采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.zh-hans)（[许可全文](docs/CC-BY-4.0.txt)）。请标注作者 ZZH 和项目名称，链接到原作和许可，并说明所做修改。
- 上述许可不改变第三方权利。上游代码、模型、数据集、机器人资产和服务输出需分别核对相关条款。观测实录、模型输出与预测器权重在这里没有另行授予复用许可。

改编教程时可以写「改编自 ZZH 的 [EasyEmbodied Lab](https://github.com/NeoZ-Lab/EasyEmbodied-Lab)，依据 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)」，并简述修改内容。
