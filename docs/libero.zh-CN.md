# LIBERO · 从单局仿真到同状态分叉

**作者ZZH** · [English](libero.md) · [项目首页](../README.zh-CN.md) · [离线预算实验](../vla_lab/README.md#中文) · [上游来源](../AUTHORS.md#中文)

这份指南用原来的 LIBERO 程序，比较同一次抓取中选不同动作会有什么结果。如果要读取 LeRobot 原生数据集或评测 SmolVLA，请看 [LeRobot 与 LIBERO 实验](lerobot-libero.zh-CN.md)。

只想查一局为什么失败，双击本地的 [analysis.html](../vla_lab/analysis.html) 就能看记录，不用安装环境。想从头跑仿真，在 Linux 上用 [`./lab`](../lab)。它会一直在当前终端运行，把结果写到磁盘，不需要启动 Studio。

进度提示默认英文。在终端设置 `export EMBODIED_LANG=zh` 可切换成中文。实验报告会同时生成中英文两版。

## 1. 用 CPU 录制一局

准备 Linux x86-64、Bash、uv、curl、GNU tar、coreutils、flock、支持 libx264 的 FFmpeg、Mesa 软件 EGL 与 DRI 驱动。测试使用 Python 3.10.22 和独立的[模拟器依赖](../libero_lab/requirements-sim.txt)。给 `EMBODIED_DATA` 选择一个可写的短路径，Unix 套接字完整路径要在 107 字节内。后续命令都沿用同一个数据目录。

```bash
export EMBODIED_DATA="$PWD/data"
./lab setup
./lab check
./lab run --task 5 --seed 0
```

[安装脚本](../libero_lab/setup_sim.sh)用 SHA-256 核对固定版本的 [LIBERO 源码包](https://github.com/Lifelong-Robot-Learning/LIBERO/tree/8f1084e3132a39270c3a13ebe37270a43ece2a01)，把 10 个空间任务各 50 个初态转换为数值数组。首次会下载依赖和约 232 MiB 的源码包。若已有另一版本，换一个空的数据目录。在无头服务器上找不到 Mesa 软件设备时，Debian 系统可检查 `libegl-mesa0` 和 `libgl1-mesa-dri`。

打开 `$EMBODIED_DATA/episodes/` 下最新的完整回合目录，核对 `video.mp4`、`trace.jsonl` 和 `meta.json`。左右画面分别是外部和腕部视角。脚本策略能够读取模拟器状态，适合检查相机、初态重置和录制流程，不能代表学习型策略的性能。

本次 CPU 检查中，第 138 步将黑碗放到盘子上。20 Hz 的视频包含初态，共 139 帧。还可以不使用显卡进行一次同状态复跑。

```bash
./lab run --task 5 --seed 0 --fork-at 50 --branches C,A --tag cpu-pair
./lab audit --tag cpu-pair --replay
```

重复分支 A 应和 C 一致。比较结果前先核对分叉点和状态摘要。`--replay` 把存储的指令重新送进物理引擎，不会再次调用模型。

## 2. 可选的大模型环境

需要兼容的 NVIDIA 驱动。只做 CPU 实验可以在上一步结束。下面的命令会安装体积较大的 CUDA 环境和明确指定的检查点。先检查空间与上游条款。表中只算最终权重，环境、临时分片、缓存和回合数据还会占用额外空间。

| 参数 | 大小约为 | 用途 |
| --- | ---: | --- |
| `pi05-jepa` | 11.61 GiB | 使用未来表征辅助目标训练的 π₀.₅ |
| `teacher` | 3.77 GiB | 冻结的 V-JEPA 2.1 目标编码器 |
| `rua` | 9.66 GiB | Fast-RUA-4B-SFT，在有限候选中选择工具 |
| `pi05` | 11.59 GiB | 不用辅助目标的可选对照策略 |

```bash
./lab models pi05-jepa teacher rua
```

[安装器](../inference/setup_models.sh)采用 Python 3.12、PyTorch CUDA 12.8、JAX 和固定版本的依赖。`./lab models --env-only` 仍会下载依赖源码、分词器和 Python 环境，跳过表中列出的模型权重。[权重清单](../inference/weights.json) · [教师模型提取](../inference/teacher_weights.py) · [OpenPI 特征读出](../inference/prepare.py)。特征读出工具在指定版本的本地采样器上增加可选输出，保留原文件备份。请使用独立的数据目录。

## 3. 给学习型策略设置一次分叉

```bash
./lab run --policy pi05-jepa --monitor observe --calibration none \
  --task 5 --seed 16 --fault shift --fault-at 40 --fault-steps 8 \
  --fork-at 50 --branches C,A,R --confirm-order --audit-pairs 1 --tag first-pair
./lab audit --tag first-pair
./lab audit --tag first-pair --replay
./lab report --tag first-pair
```

在共享服务器上可用 `--gpu` 指定允许使用的物理显卡编号。默认分配器检查可用显存并给运行库留余量。本次 A800 验证使用本机已有权重和可选的 `EMBODIED_MEMORY_PROFILE=a800-stream` 配置。该配置按需从内存搬运 Fast-RUA 模块，用额外延迟降低显存峰值，仅在当前固定版本和批量大小为 1 时验证过。硬件、软件变化可能影响耗时与选择。

从第 40 步开始施加 8 步偏移。**第 50 步由实验者指定，JEPA 没有决定分叉时刻。** 这一局只观察预测，没有拟合检测器。三条分支在此之前共享历史。

| 分支 | 分叉后的控制方式 | 本次验证结果 |
| --- | --- | --- |
| C | 继续运行 VLA | 第 103 步成功 |
| A | 完整重复继续分支 | 第 103 步成功，记录摘要与 C 一致 |
| R | 由 Fast-RUA 正反顺序各选一次，两票同意才执行 | 两票均选 `inspect`，工具执行 10 步，第 108 步成功 |

查看 R 路第 50 步的记录。`rua` 选 A，归一化候选分数为 0.9669。`order_check` 选 B，分数为 0.7311。菜单顺序颠倒后，两个字母都指向同一个工具。分数反映菜单内的偏好，不能当作成功概率。三路都成功，接管多走了 5 步，另有推理耗时。这是独立的流程检查，与[开发集 72 局](../vla_lab/README.md#中文)分开报告。

## 4. 让监控器决定何时接管

先采集无扰动回合，按任务、策略和渲染设置单独拟合检测器。下方协议可能需要较长的 GPU 时间。不同实验使用不同标签。拟合所需的种子必须有成功的正常轨迹，还要额外留出至少两个成功种子用于校准。保存划分，测试时避开这些初态。

```bash
./lab run --policy pi05-jepa --monitor observe --calibration none \
  --task 5 --seed 0 --episodes 16 --tag nominal
./lab calibrate --task 5 --tag nominal --train 8 --name t5-clean
./lab run --policy pi05-jepa --monitor adaptive --calibration t5-clean \
  --task 5 --seed 20 --episodes 3 --conditions none,shift,slip \
  --with-control --confirm-order --tag held-out
./lab audit --tag held-out
./lab audit --tag held-out-control
./lab report --tag held-out --reference held-out-control
```

阅读 `$EMBODIED_DATA/reports/held-out/summary.zh-CN.md`（同目录有英文版 `summary.md`），对照完整回合、延迟、弃权、救回和误伤。检测器看到异常后提出的恢复动作也可能有害。以上是新实验的起点，严格复现某个历史批次还要匹配当时的设置和输入。

### 监控器在什么时候交给了 RUA

在解压目录打开[监控实录](../vla_lab/monitor.html)。「意见分歧」中，π₀.₅-JEPA 在第 25 步预测特征，第 56 步观测到目标，第 60 步才进行这次检查。色块按 576 个视觉块展示误差，实际决策使用未取整的信号。选择「短暂越线」，从第 70 步往后走到第 75 步，观察只越线一次的情况。

可以[逐行查看 9 组配对记录](libero-task5.csv)，也可以先读下方 3 次决策。任务 5 的 16 个无扰动初态有 14 个成功。我们用 0、1、2、4、5、6、8、9 拟合短期预测器，用 10–15 校准阈值，留下 20–22 做对比。每个测试初态都跑三种条件，分别为无扰动、横向指令偏移（`shift`）和强制张爪（`slip`）。[扰动](../libero_lab/control.py)从第 40 步开始，持续 8 步。第 41 帧能看到第一次受影响的状态转移。

两组均成功 **8/9**。[混合监控器](../libero_lab/monitor.py)共 3 次请求 Fast-RUA 接管。每次都是视觉块预测误差的第 90 百分位（`p90`）连续两次超过校准阈值。两次检查相隔 5 步。表中的比值为该百分位除以阈值。正反序投票按还原后的工具名称比较。

| 初态与扰动 | 决策步 | 上次比值 → 本次比值 | 正序 / 反序 | 与继续执行 VLA 的对比 |
| --- | ---: | --- | --- | --- |
| 20 · 横向偏移 | 70 | 1.0035 → 1.0191 | 复查 / 复查 | 两路均成功，复查这路共多用 13 步。 |
| 21 · 横向偏移 | 60 | 1.0311 → 1.0299 | 移动 / 复查 | 意见不一致，立即交还控制，两路均在第 104 步成功。 |
| 21 · 强制张爪 | 80 | 1.0303 → 1.0053 | 复查 / 复查 | 两路都用完 220 步，未完成任务。 |

6 次调用最终执行了 2 次复查。没有救回或误伤。9 组对比只覆盖**同一任务的 3 个初态**，能说明决策要付出什么成本，还无法据此推断在新任务上是否有益。

CSV 的 `same_through` 表示两路历史已核对一致到哪一步，`delay_steps` 从第一帧受扰起算到决策时刻。投票分数四舍五入至四位小数。投票列留空表示没有调用，调用两次后 `executed_tool` 留空在本例中表示两票不一致。想在物理引擎中回放已保存的命令，执行 `./lab audit --tag held-out --replay`，再用 `held-out-control` 标签复查对照组。
