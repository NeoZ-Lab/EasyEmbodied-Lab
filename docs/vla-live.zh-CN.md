# 用本地 CPU 试运行 SmolVLA

**作者 ZZH** · [English](vla-live.md) · [已记录的输入消融](vla-inputs.zh-CN.md) · [CPU 推理代码](../easyembodied/vla_live/worker.py) · [测试](../easyembodied/tests/test_vla_live.py)

在本地工作台打开 `/live-vla.html?lang=zh&frame=1`，从保存的 24 帧画面里选一帧。第一次点运行，CPU 会先加载 SmolVLA。就算两边的输入完全一样，每点一次，模型也会重新算出两组动作。

## 试试只改变一个输入

1. 先选 Spatial 的第 4 号起点，停在第 30 步。A 看到两张原图、机器人状态的八个数和原指令。B 的腕部相机画面默认是黑的。点「在 CPU 上运行 A 和 B」，把滑块从第 1 步拖到第 10 步，看看夹爪那条曲线往哪边走。
2. 选「保留两路原图」和「原指令」。两边的输入和随机噪声都一样，算出来的动作也应该一样。
3. 试试「换任务」「清空」，或者自己写句短指令。改文字时，相机会自动恢复原图，方便你单独看文字的影响。之后再遮相机，就同时改了两项。指令会原样发给模型，不会自动翻译。模型最多读 48 个词元，包含预处理程序在末尾加的换行。

A 和 B 用同一份机器人状态，也共用 CPU 生成的同一份 float32 高斯噪声。种子取自这帧记录。即便种子相同，CPU 和 GPU 算出的噪声也可能不同。想核对两次 CPU 运行的条件是否一致，可以展开「核对本次推理」，比较噪声摘要和模型版本。

模型一次给出 50 步动作，每步有七个数。控制器通常会保留前 10 步。可以只看第 1 步或第 10 步，再分别看前 10 步和全部 50 步。有的差异在某一步很明显，取平均后就很难看出来。

MAE 是两组指令的平均绝对差，用的是后处理完成、还没裁剪的数值。机械臂 MAE 只算前六个数。第七个数控制夹爪，如果一边是正数，另一边为零或负数，就记一次变号。这里算出的指令没有实际执行，要知道有没有碰到物体、任务有没有完成，还得跑仿真。

## 一帧实测

本地浏览器使用第 1 号帧、CPU 噪声种子 4072 和两个 PyTorch 计算线程。五次请求都重新算出了完全一致的 A 组动作块。首次请求耗时 29.85 秒，其中加载与初始化 24.58 秒。其余请求每次耗时 5.03–5.39 秒。具体耗时受硬件和负载影响。

| B 组变化 | 前 10 步 MAE | 夹爪跨零 |
|---|---:|---:|
| 遮住腕部相机，保留原指令 | 0.4746 | 7/10 |
| 保留原图，改为 “pick up the alphabet soup and place it in the basket” | 0.1671 | 3/10 |
| 全部原始输入 | 0 | 0/10 |
| 空指令 | 0.1324 | 2/10 |
| 保留原图，改为「把黑色碗放到盘子上。」 | 0.1196 | 1/10 |

这些对照用的都是同一帧。最后两行改了措辞或语言。指令一换，动作跟着变，说明输入影响了预测。要判断模型是否理解了指令、任务完成得好不好，还需要更多例子和实际执行结果。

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
