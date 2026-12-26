# 托盘滑了，两款机械臂怎么抓杯？

EasyEmbodied Lab · 作者 ZZH · [English](tray-shift.md) · [返回首页](../README.zh-CN.md#平台实验)

[观看 16 秒对照视频](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/panda-rebot.mp4)，或解压仓库后打开[离线播放器](../demo/videos.html?lang=zh)。把对照滑块拖到**仿真时间 3.84 秒**，切换 A 和 B。盯住靠近杯口的那根夹指，A 中它伸进了杯里，B 中两根夹指都落在杯壁外侧。

左边是 **Franka Emika Panda**，右边是 **Seeed reBot Arm B601-DM**。两个画面来自各自独立的仿真。两款机械臂的臂展、夹爪和动力学不同，适合对照的是同一台机械臂在相同起点下的两次决策。

## 用 CPU 运行

在仓库根目录用独立的 Python 3.12 环境执行。依赖和 [Panda Lab](../panda_lab/requirements.txt) 一致，使用 MuJoCo 3.3.7 和 NumPy 2.2.6。计算结果无需显示器、显卡或 API 密钥。

```bash
python -m pip install -r panda_lab/requirements.txt
python -m examples.tray_shift fetch
python -m examples.tray_shift --shift-mm 34
python -m examples.tray_shift --shift-mm 0
```

只有 `fetch` 会下载模型。它根据 [Panda 文件清单](../panda_lab/data/menagerie.json)和 [B601-DM 文件清单](../examples/tray_shift/b601.json)逐项检查大小和 SHA-256。提前设置 `EMBODIED_DATA`，两个模型会存到该目录下的 `playground/deps`。未设置时沿用 [Panda Lab 的缓存目录](../panda_lab/README.md#中文)。只跑单台时，在下载和运行命令后面都加上 `--arm panda` 或 `--arm rebot`。

手头已有指定版本的 Seeed 文件时，可以直接指向包含 `mjcf/` 和 `meshes/` 的 `DM` 目录。

```bash
python -m examples.tray_shift fetch --arm rebot --from-dir /path/to/Rebot_Arm_description/DM
```

有桌面环境时，加 `--view` 可以观看刚算出的运动。回放使用独立的显示场景，不会影响评分。在 MuJoCo 窗口里按 `[` 和 `]` 切换相机。macOS 上用 `mjpython` 启动交互窗口。

```bash
python -m examples.tray_shift --arm rebot --view rescan
python -m examples.tray_shift --arm panda --view reuse
python -B -m unittest examples.tray_shift.test_simulation
```

## 机械臂知道什么

1. 导轨约束了杯子的移动方向，X 坐标已知。模拟测距器沿 Y 轴每隔 0.5 毫米向下发一条射线，共 341 条。用杯沿两侧的中点估计位置。这是一维、理想化的测距。
2. 弹簧阻尼控制器驱动托盘，杯子靠接触和摩擦随托盘移动。杯子是自由刚体，有杯底、24 片围成的空心杯壁和实体把手。夹指可以伸进杯口。
3. 到 **1.92 秒**，分别保存每台机械臂的 MuJoCo 完整积分状态和逆运动学求解器的关节目标。A 沿用第一次测量，B 重新测量一次。两次都逐字节核对恢复的状态，使用相同的动作时间表、控制预算和后续路径点。
4. [控制器](../examples/tray_shift/simulation.py)在独立的计算区里以 250 Hz 解逆运动学，用位置伺服和偏置力补偿驱动机械臂。MuJoCo 以 1,000 Hz 做物理积分，每秒记录 25 帧位姿和受力接触。没有把杯子焊接或绑定到夹爪上。
5. 视频在分叉点和第一次抓空后短暂停留。播放到 **7.12 秒**时，仿真时钟回到 **1.92 秒**，开始看 B。视频省去了 A 抓空后继续移动的过程，程序会把两条分支各跑满十秒。

`held` 表示 6.24 至 7.24 秒的每个采样点都满足双指各有超过 0.01 牛的接触力、杯心高度超过 170 毫米、倾角小于 15 度。`placed` 表示最后 0.48 秒里夹指已松开，杯垫支撑力超过 0.1 牛，倾角小于 8 度，杯心到目标点小于 15 毫米。

## 这段视频里的结果

托盘位移指令为 +34 毫米，两台复测都读到 +33.75 毫米。下表的抬升量从分叉时的杯心高度算起，取最高值。

| 机型 | A 沿用旧位置 | B 重新测量 | B 最终杯垫支撑力 |
| --- | ---: | ---: | ---: |
| Panda | 0.99 毫米，抓空 | 148.01 毫米，放稳 | 1.04 牛 |
| reBot B601-DM | 0.61 毫米，抓空 | 150.63 毫米，放稳 | 1.04 牛 |

把位移改成 0，两种选择的轨迹逐帧相同，两台都能放稳。改成 −34 毫米，两台都是 A 抓空、B 放稳。可以再试试 −34 至 +34 之间的数值。这几组固定条件只用于检查机制，不能估计总体成功率、比较哪款机械臂更强，或推断真机可靠性。

这段对照使用传统控制。[另一个研究 JEPA 与 Fast-RUA 的 Panda 实验](../panda_lab/README.md#中文)有独立的观测、快照、杯体和 24 个移杯样例。那组数字只适用于原实验。

## 为什么选这两款

- [Newbury 等人的抓取综述表 VIII](https://h2t.iar.kit.edu/pdf/Newbury2023.pdf#page=12)中，Panda 出现 15 次，UR5 出现 9 次。按单一机型统计，Panda 在这批论文中出现最多。这里复用了 [MuJoCo Menagerie 的七轴模型](https://github.com/google-deepmind/mujoco_menagerie/tree/fb36886b3023db08c198264e1e9956ab202c3e3b/franka_emika_panda)、原配夹爪联动机构和 Studio 的指垫接触参数。
- [Seeed B601-DM 的官方模型](https://github.com/Seeed-Projects/reBot-DevArm/tree/d36bda5c5afeb87d420a72cbc38ee9ac15d27465/Rebot_Arm_description/DM)有六个臂关节、平移夹指、分材质外观和独立夹指碰撞网格。彩色 MJCF 没有执行器，因此我们补了带力矩限制的位置伺服。为让第 4 关节保持在限位内，增加了 120 毫米固定底座。抓取点设在指尖后方 17 毫米。这些参数尚未经过真机标定。

影片使用[可选的离线渲染工具](simulation-films.zh-CN.md)。机器人模型文件按上游许可存放在本地缓存中，来源见[署名说明](../AUTHORS.md#中文)。
