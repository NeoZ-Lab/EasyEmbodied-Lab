# 用本地 CPU 试运行 SmolVLA

**作者 ZZH** · [English](vla-live.md) · [已记录的输入消融](vla-inputs.zh-CN.md) · [CPU 推理代码](../easyembodied/vla_live/worker.py) · [测试](../easyembodied/tests/test_vla_live.py)

在运行中的本地工作台打开 `/live-vla.html?lang=zh&frame=1`。从 24 帧仿真观测中选择一帧，重新计算两组预测。CPU 在第一次请求时加载模型。每次点击都会重新计算两组动作，即使输入完全相同。

## 试试只改变一个输入

1. 从 Spatial 初态 4、时刻 30 开始。A 读取两路原图、八维机器人状态和原始指令。B 默认把腕视图置黑。点击「在 CPU 上运行 A 和 B」，观察夹爪曲线，把滑块从第 1 步拖到第 10 步。
2. 选择「保留两路原图」和「原指令」。此时两组动作应相同，可以用来检查真实模型推理的一致性。
3. 点击「换任务」「清空」或写一条短指令。编辑文字会自动恢复两路原图。若随后再把相机置黑，两类输入就会同时改变。指令直接送入模型，不会自动翻译。模型最多读取 48 个词元，包含检查点处理器添加的换行。

A、B 共用 CPU 生成的同一份 float32 高斯噪声张量，机器人状态相同。CPU 沿用该帧的数字种子。即使种子相同，CPU 与 GPU 生成的噪声值也可能不同。比较 CPU 复跑时，可在「核对本次推理」下查看噪声摘要和模型版本。

模型预测 50 步七维命令，默认队列保留前 10 步。首步、仅第 10 步、前 10 步和全部 50 步可能给出不同结论。MAE 表示后处理后、裁剪前的指令平均绝对差。机械臂 MAE 排除第七维。夹爪跨零按正值与非正值之间的切换计数。这里没有推进仿真，也没有驱动机器人，无法据此判断是否接触物体或完成任务。

## 一帧实测

本地浏览器使用第 1 号帧、CPU 噪声种子 4072 和两个 PyTorch 计算线程。五次请求都重新算出了完全一致的 A 组动作块。首次请求耗时 29.85 秒，其中加载与初始化 24.58 秒。其余请求每次耗时 5.03–5.39 秒。具体耗时受硬件和负载影响。

| B 组变化 | 前 10 步 MAE | 夹爪跨零 |
|---|---:|---:|
| 腕视置黑，保留原指令 | 0.4746 | 7/10 |
| 保留原图，改为 “pick up the alphabet soup and place it in the basket” | 0.1671 | 3/10 |
| 全部原始输入 | 0 | 0/10 |
| 空指令 | 0.1324 | 2/10 |
| 保留原图，改为「把黑色碗放到盘子上。」 | 0.1196 | 1/10 |

这些对照都使用同一帧。最后两个条件改变了措辞或语言，动作变化本身无法证明模型理解了语言或任务表现有所提升。

## 本地准备与命令行

使用已有的 CPU 版 LeRobot 环境和[固定的模型快照](../easyembodied/libero_pins.json)。本次使用 LeRobot 0.7.1 和 PyTorch 2.12.1+cpu。将 `EMBODIED_DATA` 设为已准备好的数据卷。[实测输入实验](vla-inputs.zh-CN.md)的记录需要放在 `lab-platform/phase4/vla-inputs/panel`。若使用独立证据包，把解压后的 `evidence/panel` 放在该位置。模型与处理器快照从 `lab-platform/cache/huggingface/hub` 读取。CPU 子进程只在旁边的 `phase4/vla-live` 写入缓存。

```bash
export EASYEMBODIED_VLA_PYTHON="$EMBODIED_DATA/lab-platform/lerobot-venv/bin/python"
python3 -B -S -m easyembodied.vla_live --frame 1 --mask wrist
python3 -B -S -m easyembodied.vla_live --frame 1 --instruction "put the bowl on the plate"
python3 -B -S -m unittest easyembodied.tests.test_vla_live -v
```

命令行每次结束都会关闭子进程。工作台复用一个串行推理子进程，后续请求可以省去重新加载模型的时间。推理只使用 CPU 版 PyTorch，算子内两个线程，算子间一个线程。子进程使用独立环境，禁用 GPU 可见性，配置本地检查点和离线 Hub 模式，拒绝网络连接。浏览器只访问同源本地接口。

## 服务接口

服务端创建一个 `easyembodied.vla_live.Session(root)`，其中 `root` 为已准备好的 `vla-inputs` 目录。可信解释器的选择顺序依次是显式 `python=` 参数、`EASYEMBODIED_VLA_PYTHON` 环境变量和默认的 `sys.executable`。GET `/live-vla.html` 以 UTF-8 HTML 返回 `session.page()` 的字节。POST `/api/vla` 将解析后的 JSON 交给 `session.run(params)`，返回结果字典的 JSON。服务退出时调用 `session.close()`。

```json
{"frame":1,"mask":"wrist"}
```

只接受 0–23 的整数 `frame`、可选的 `mask` 和 `instruction`。遮挡选项为 `none`、`front`、`wrist`、`both`。省略指令会沿用原文，空字符串会清空指令。单行纯文本最多 160 字符，采用 NFKC 归一化。拒绝路径、网址、标记语言、控制字符和未声明字段。请勿输入私密内容。无效参数触发 `ValueError`，子进程忙或不可用时触发 `RuntimeError`。结果含 `a.actions`、`b.actions`、四个窗口的指标、噪声摘要、种子和毫秒计时。

24 对相机图来自已记录的输入消融实验中八个初态的基线仿真片段。子进程核对固定记录和图像摘要，并检查解码后的 RGB 像素。推理时只提取观测、原始指令和种子，不向模型提供保存过的动作。
