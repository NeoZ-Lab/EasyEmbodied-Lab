# EasyEmbodied Lab · 用 SmolVLA 跑 LIBERO

**作者 ZZH** · [English](lerobot-libero.md) · [首页](../README.zh-CN.md) · [实测结果](results.zh-CN.md) · [原有分叉实验](libero.zh-CN.md)

先从示范里取一帧交给 SmolVLA。模型会给出动作，但这一帧画面不会变。接着用 [LeRobot 官方评测器](https://huggingface.co/docs/lerobot/en/libero)让模型在 LIBERO 里控制机械臂。这次机器人在仿真里执行指令，下一帧看到什么，取决于刚才怎么动。这就是闭环。

两步都可以用 CPU 跑。如果想先试一道题再决定装不装环境，可以打开[离线练习](experiments.zh-CN.md)。

## 1. 配置隔离环境

在 Linux x86-64 上准备 Bash、[uv](https://docs.astral.sh/uv/) 和 Python 3.12。渲染画面需要 Mesa 软件 EGL 和 DRI 驱动。安装和首次下载时，需要能访问软件包索引、PyTorch 官方下载站和 Hugging Face。无需登录，也不用 API 密钥、完整 Studio 资源包或 GPU。

进入项目根目录，在同一个终端里依次执行下面的命令。第一行会创建临时目录。打算长期保留文件的话，把变量设成数据盘上的绝对路径。

```bash
export EMBODIED_DATA="$(mktemp -d)"
tools/research.sh setup
tools/research.sh prepare --fetch
tools/research.sh prepare
runs=$(mktemp -d "$EMBODIED_DATA/lab-platform/research.XXXXXXXX")
tools/research.sh libero --lang zh --out "$runs/first"
python3 -B -S tools/check_libero.py "$runs/first"
```

启动脚本将独立环境、隔离的 HOME、模型快照、缓存和 LIBERO 配置放在 `$EMBODIED_DATA/lab-platform`。原有 `./lab` 和 `./studio` 的环境独立保留。已有未改动的资产目录时，首次下载可使用 `tools/research.sh prepare --fetch --assets /absolute/path/to/libero/assets`。之后要保留该目录，切换资产请用新的数据根目录。模型权重文件大小为 906,712,520 字节，连同环境、缓存和数据请预留数 GB。启动器不会上传结果。

- [CPU 依赖锁](../easyembodied/requirements-libero-cpu.txt)固定 LeRobot 0.7.1、hf-libero 0.1.6、robosuite 1.4.0、Gymnasium 1.4.0、MuJoCo 3.3.7 和 PyTorch 2.12.1+cpu。曾尝试 PyTorch 2.9.1，包依赖解析通过，运行时导入所需的编译器选项时报错。改用实测版本后通过，未修改上游源码。
- [快照清单](../easyembodied/libero_pins.json)按 SHA-256 核对数据集 7 个文件、处理器 10 个文件、策略 6 个文件和 585 个仿真资产。只有 `prepare --fetch` 允许下载模型和数据。`prepare` 离线校验，运行时再次校验。实测环境用核验过的本地软件包和内容一致的本地资产重新安装。未验证从公网一次性完成全部下载和安装。
- 找不到软件 EGL 设备时，先检查 Mesa 驱动。安装 OSMesa 的机器也可尝试 `MUJOCO_GL=osmesa tools/research.sh libero`，本次未测试此渲染后端。更换硬件、渲染器或库版本后需重新对照观测。

### 网络不稳定时用本地软件包安装

本机直接安装时遇到过 PyTorch 官方源超时。用 **124 个 wheel 包**从空环境离线重建，复跑首个 79 步回合及[四组任务](results.zh-CN.md)，保存的每一帧观测和指令都一致。复测使用本地已校验的 Hub 快照和 LIBERO 资产。仓库不附带软件包或权重。

目标机器须有 `uv`、Python 3.12 和渲染驱动。请使用可信且匹配 Linux x86-64 与 Python 3.12 的 wheel 目录。可在相同平台的联网机器上用 `pip wheel` 准备软件包，少数包需要从源码构建。把 `WHEELS` 设为仓库外的绝对路径，首次构建使用空目录。迁移后请用可信来源提供的校验清单核对。

```bash
# 联网机器
python3.12 -m pip wheel -r easyembodied/requirements-libero-cpu.txt --wheel-dir "$WHEELS"
(cd "$WHEELS" && sha256sum ./*.whl > SHA256SUMS)

# 传输可信文件后，在目标机器执行
(cd "$WHEELS" && sha256sum --check SHA256SUMS)
tools/research.sh setup --wheelhouse "$WHEELS"
tools/research.sh prepare --assets "$LIBERO_ASSETS"
tools/research.sh prepare
```

第一次离线 `prepare` 前，将已校验过的 `$EMBODIED_DATA/lab-platform/cache/huggingface/hub` 中数据集、处理器和模型三个仓库复制到新根目录的相同相对位置，保留实际文件和相对软链接。将 `LIBERO_ASSETS` 指向完整原始资产目录的绝对路径。无需迁移账号凭据。向他人提供第三方文件前请核对[上游条款](ecosystem.zh-CN.md)。之后从上方 `runs=` 一行继续。若可访问 Hub，也可直接使用 `prepare --fetch` 准备数据。离线安装禁用网络下载，并额外比对 CPU 软件包与依赖锁中的哈希，其余包须自行核验来源。

## 2. 看清数据如何流动

在本地打开终端输出的 `index.html`，也可以[通过 SSH 查看](experiments.zh-CN.md)。页面展示已保存的实验。切到研究模式，查看数据集样本、相机预览、机器人状态、归一化后的模型输出、发给仿真的动作、队列状态和耗时。

| 环节 | 实际过程 |
|---|---|
| [数据集](https://huggingface.co/datasets/lerobot/libero/tree/a1aaacb7f6cd6ee5fb43120f673cebb0cfea7dd4) | 原生 `LeRobotDataset` 加载第 0 局，共 214 帧、10 Hz。元数据记载全集 1,693 局。PyAV 解码两个相机。摆放白杯是这段实录的指令。默认对第 0 帧做预测，报告列出参考动作，策略输入不含参考动作。 |
| [策略](https://huggingface.co/lerobot/smolvla_libero/tree/1611e7bf8e0769ca05e39c7604fdee32a96dd82d) | 按固定的 [SmolVLM2 配置和分词器](https://huggingface.co/HuggingFaceTB/SmolVLM2-500M-Video-Instruct/tree/4cde9d208e19519c36917aa170fffc7e381aa0ad)构建模型。严格加载含视觉语言主干的整套微调权重，共 450,046,176 个参数。`load_vlm_weights=False` 用于跳过重复的基础权重下载。 |
| [仿真](../easyembodied/smolvla.py) | 数据集推理完成后重新设定随机种子。原生 `eval_policy` 逐回合重置策略。Spatial 首个任务要求把黑碗放在盘子上。输入是任务文本、两路 256 × 256 RGB 图像和八维状态，包含末端位置、轴角姿态与左右夹爪关节。LeRobot 处理相机方向、键名映射和归一化。 |
| 动作执行 | 每次推理经过 10 步去噪产生 50 步动作，使用前 10 步后再次推理。后处理器将七维相对指令送入 20 Hz 仿真。记录的是 `env.step` 收到的数组。内部电机限幅和实际关节运动需分开理解。 |
| 记录 | Gymnasium 包装器旁路保存 T 条动作和 T + 1 条观测，含终态。原始分辨率的图像摘要用于对照，144 像素 JPEG 用于预览。最后一帧没有策略动作。`queue` 表示从当前动作块取出后续指令。 |

## 3. 复现同一初态

```bash
tools/research.sh "$runs/first/config.json" --out "$runs/again"
python3 -B -S tools/check_libero.py "$runs/first" --repeat "$runs/again"
```

[核查脚本](../tools/check_libero.py)只用标准库，校验逐例摘要、上游版本、时钟、队列边界、成功、原生奖励、步数上限、动作与终态。在同一个 `EMBODIED_DATA` 下还会用官方统计量反查归一化。输出 `stats: skipped` 表示这项未检查，可用 `--stats /path/to/meta/stats.json` 单独指定。重复实验逐帧比对观测和指令，排除耗时。核查脚本本身不会重跑物理，也不能由小图还原完整相机输入。

请用两次独立执行的结果。核查脚本会拒绝同一个文件、它的副本和内容连耗时都一样的记录。它还会核验记录格式、运行源码摘要、依赖锁中十个关键包的版本、明确保存的重置编号、渲染器、同一组内的任务指令和原生评测的 Wilson 区间。即使观测和动作相同，`changed_runner_files` 也会列出两轮间发生变化的运行文件。摘要用于检查一致性，不能证明文件生成过程相互独立。

`outside_unit_box` 统计送入 `env.step` 的七维指令中至少一个分量超出声明范围 [−1, 1] 的步数。`outside_by_axis` 按分量分别统计，一步可能超出多个分量。核查不会修改指令。研究视图显示原值，并支持跳到下一个机械臂指令超范围的时刻。要判断实际运动，继续查看后续状态。

固定初态编号和随机种子的作用不同。单个同步环境从初态表第 0 项开始，每回合前进一项。仿真先用 10 个不计分的空动作稳定场景。LeRobot 依次向环境传入 42、43 等随机种子。每回合开始会清空动作队列，策略所用的 Torch 随机序列从评测开始时的单个种子持续推进。复现后面的回合需要重跑原顺序，只改种子不能选中另一个固定初态。

## 4. 复现四任务检查

继续用上面的终端，给每次实验新建一个目录。保留 `max_steps` 的默认值 `null`，每个任务就能跑到 LIBERO 原来规定的步数上限。

```bash
python3 -B -S - "$runs" <<'PY'
from easyembodied.config import read_config
from pathlib import Path
import json, sys
for suite in ("libero_spatial", "libero_object", "libero_goal", "libero_10"):
    cfg = read_config("libero")
    cfg["parameters"].update(suite=suite, task_id=0, episodes=5, max_steps=None)
    with (Path(sys.argv[1]) / (suite + ".json")).open("x") as f:
        json.dump(cfg, f, indent=2)
PY
for suite in libero_spatial libero_object libero_goal libero_10
do
    tools/research.sh "$runs/$suite.json" --out "$runs/$suite"
    python3 -B -S tools/check_libero.py "$runs/$suite"
done
```

若只想快速检查链路，复制[示例配置](../examples/libero.json)，设 `max_steps` 为 12。核查时加 `--allow-short`。截短实验可能在目标可达前结束，应与[四任务结果](results.zh-CN.md)分开。`dataset_frame` 只改变数据集样本。切换仿真任务请改 `suite` 和 `task_id`。

当前原生入口只接了这一套 CPU SmolVLA 权重。接入其他模型时优先使用 [LeRobot 的策略扩展机制](https://huggingface.co/docs/lerobot/en/bring_your_own_policies)，核对相机名和动作约定，重新做同初态检查。[旧研究入口](libero.zh-CN.md)仍可运行 π₀.₅-JEPA 分叉和恢复实录研究。两套初态和评分协议不同。
