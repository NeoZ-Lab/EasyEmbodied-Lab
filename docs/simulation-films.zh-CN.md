# 仿真影片是怎么做的

EasyEmbodied Lab · 作者 ZZH · [English](simulation-films.md) · [演示视频](../README.zh-CN.md#演示视频)

[离线播放器](../demo/videos.html?lang=zh)里有七段仿真影片。首页的[托盘滑动](tray-shift.zh-CN.md)用两款机械臂重新跑了 MuJoCo。其余六段沿用原始 Studio 记录。灯光、材质、布景和机位在仿真结束后加入，控制器看不到这些画面。视频保留了机械臂抓空、G1 漏音和 Go2 重新踩踏板的过程。

| 影片 | 画面依据 |
| --- | --- |
| [Panda 与 reBot](tray-shift.zh-CN.md) | [各自的两条分支](../examples/tray_shift/simulation.py)记录了关节和物体的位姿。视频定格或切回分叉点后，播放器的滑块仍按仿真时间对齐。 |
| [《折光》《四个八度》](../playground/instrument.py) | G1 装有两套自制的五指机构。88 个琴键分别运动。四个八度覆盖 E2 到 E6 共 49 个音高。小键盘显示实际登记的触键，两段音轨沿用原仿真演奏的声音。 |
| [Go2 与 G1 配合过闸](../playground/relay_rig.py) | 踏板、闸门、两台机器人和开关按原位姿运动。灯光分别反映踩踏、净空和锁定状态。 |
| [夹爪检查与扶杯](../playground/kitchen_rig.py) | G1 右腕使用实验室自制平行夹爪。夹爪检查在决策帧定格两秒，扶杯片段剪去了几段尝试之间的等待。 |
| [Panda 开柜取杯](../playground/workbench.py) | 杯子、托盘、滑门和机械臂来自连续的一局。JEPA 提醒复测和补关柜门都发生在这局中。 |

影片为 1920 × 1080，每秒 25 帧。下方显示原始测量，移动水印为 `EasyEmbodied Lab`。静音 WebP 预览对同一组镜头做了节选或加速。[查看资产来源](../AUTHORS.md#中文)。

## 自己渲染一帧

先在 CPU 仿真环境中[准备机器人文件](tray-shift.zh-CN.md)。把下面的路径改成数据盘上的新目录。命令使用 Bash，所有输出都放在指定目录下。

```bash
export RENDER_ROOT=/path/to/a/new/run
python -m examples.tray_shift --out "$RENDER_ROOT/run"
python -m tools.films.prepare "$RENDER_ROOT/run" "$RENDER_ROOT/cache" \
  panda-reuse panda-rescan rebot-reuse rebot-rescan
```

[转换工具](../tools/films/prepare.py)会检查机械臂版本，并根据每帧的关节位置重新计算和核对世界坐标下的位姿。网格相对连杆的局部变换和实测刚体位姿分别保存。**缓存含上游机器人网格，请保留在本地**，遵守原项目的许可。

高清渲染是可选步骤。我们在 Linux x86-64 上用 CPU 测试了 Blender 4.5.3 的 Python 包。另建一个 Python 3.11 环境，避免改动仿真环境的 NumPy 版本。

```bash
python3.11 -m venv "$RENDER_ROOT/renderer"
PY="$RENDER_ROOT/renderer/bin/python"
"$PY" -m pip install bpy==4.5.3 numpy==1.26.4
"$PY" -m tools.films.render "$RENDER_ROOT/cache" "$RENDER_ROOT/stills" \
  rebot-reuse --frame 96 --threads 8 --samples 12
"$PY" -m tools.films.render "$RENDER_ROOT/cache" "$RENDER_ROOT/stills" \
  rebot-rescan --frame 96 --threads 8 --samples 12
```

第 96 帧对应 3.84 秒。换成 `panda-reuse` 或 `panda-rescan` 就能看另一台机械臂。加上 `--count 10` 可以连续输出十帧。先调低 `--width` 和 `--samples`，便于快速检查构图。工具输出剪辑前的 PNG，尚未添加字幕、音轨和水印。双臂实验的单幅画面为方形，便于左右并排。小号印字默认使用 Blender 内置字体，也可以把 `EEL_LATO_DIR` 指向本地 Lato 字体目录。

## 其他 Studio 场景

[其他场景脚本](../tools/films)需要**本地 Studio 位姿记录**和对应的机器人资产。公开 MP4 和研究汇总表不含完整的三维状态。若已有原版 Studio 环境及配套的 `场景名.json` 记录，可在仿真环境中按上面的方法运行 `tools.films.prepare`。支持的名称为 `home`、`encore`、`octaves`、`relay`、`fingers` 和 `upright`。帧号指剪辑前的原始记录，例如夹爪决策发生在 `fingers` 的第 546 帧。

Studio 文件里有 `frames` 数组。每帧的 `pose` 按 MuJoCo 模型顺序，依次存入除世界之外每个刚体的绝对 XYZ 坐标和 WXYZ 四元数，长度单位为米。钢琴还需要 `registers.active`，过闸还需要 `relay.pad`、`relay.high` 和 `relay.latched`。模型刚体顺序、任务变体和采样率都应和记录一致。仅看数组长度无法发现排序或标定差异。报告实验结果时请使用仿真日志。灯光、外壳、走线、表面处理和背景设备只用于展示，不参与碰撞和感知评测。
