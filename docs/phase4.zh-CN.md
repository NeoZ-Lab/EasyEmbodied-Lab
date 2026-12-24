# EasyEmbodied Lab · 策略对照工作台

**作者 ZZH** · [English](phase4.md) · [首页](../README.zh-CN.md) · [架构](../ARCHITECTURE.md)

机器人请求按键时，琴键可能还卡着。模型给出建议时，机械臂可能已经下降。使用工作台时，分开看 **策略看到了什么、发出了什么请求、控制器实际执行了什么、最后发生了什么**。

## 先看仓库自带的交互图表

解压仓库后，在浏览器打开 [`studies/index.html`](../studies/index.html)。页面读取仓库自带的[实测汇总](../studies/summary.json)，共 13 组、38 张表，涵盖下文八项独立 GPU 实验。点击条形即可切换比较基准。分母不同时按比例比较，差值按当前展示的精度计算。

1. 先看 **SmolVLA · 同一帧改变输入**，比较「前视置黑」与「腕视置黑」，再切换首步和前 10 步。夹爪指令变号只说明候选动作有变化，任务成败另看 LIBERO 闭环。
2. 打开 **Fast-RUA 阈值校准**，把指标从立即复测次数切到成功数。输入位移后拟合的双序均值和校准 JEPA 规则都成功 120/120，代价却不同。
3. 在 **G1 · 强化学习** 中，先把冻结 GRU 和结合触键与时钟的规则放在一起比较，再看 PPO。PPO 行汇总了三个训练种子在同一批 384 个条件下的表现。

只想启动结果页时，运行 `python3 -B -S -m easyembodied.workbench --study studies/summary.json`。加上 `--export result.html` 即可另存为新的独立页面。查看汇总无需仿真器、GPU 或 API Key，页面不进行现场推理，也不包含逐回合原始数据。公开仓库提供新实验所需的代码和操作说明。下文提到的训练权重包、独立证据 ZIP、原始相机帧、完整 Studio 资产和私有 API 记录留在本地，需要相应依赖与授权才能自行生成。

## 从合适的入口开始

- **只有 Python。** 下面的第一条命令只用标准库和已记录的物理结果。修改[一条策略](../examples/recheck.py)就能比较选择。这条路线没有实时模型推理。
- **运行物理仿真和训练好的策略。** 备好本地资产与权重后，工作台在 CPU 上重新运行两路 MuJoCo 闭环。点击播放或拖动时间轴可以回看刚刚完成的运行。
- **查看已完成的实验。** 在浏览器打开导出的 HTML。工作台导出文件提供多组实录和传感器视图，独立 GPU 实验页可以切换所查看的证据。查看实测记录无需加载模型或输入网络凭据。

```bash
python3 -B -S -m easyembodied lesson --methods base,mixed --policy examples/recheck.py
```

## 启动工作台

可以单独选一个任务，也可以两个一起用。准备 Python 3.12 的 [LeRobot CPU 环境](lerobot-libero.zh-CN.md)与任务资产。按 [G1 训练](pianobc.zh-CN.md)得到含 `compact/` 的 `run`，还可选装 `act/` 与 `dagger/`。按 [Panda 训练](intervention.zh-CN.md)得到含 `fit/` 的 `root`。也可以使用已核验的[本地策略包](#迁移策略)。不需要的任务参数直接省略。第三方权重与任务资产另行准备，见 [Panda 环境](../panda_lab/README.md)和 [G1 环境](piano-setup.zh-CN.md)。

```bash
learn="$EMBODIED_DATA/lab-platform/lerobot-venv/bin/python"
export CUDA_VISIBLE_DEVICES="" OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
"$learn" -B -m easyembodied.workbench --piano "$run" --panda "$root/fit" --port 7877
```

打开 G1 `http://127.0.0.1:7877/?lang=zh#piano` 或 Panda `http://127.0.0.1:7877/?lang=zh#panda`。若运行在远端，在自己电脑上用对应 SSH 地址执行下面的命令。服务只监听服务器的回环地址。中文参数 `?lang=zh` 放在井号前。已安装 Studio 的几何资源时可以切换三维视角，缺少这些资源时则按实测位姿绘制示意图。

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:7877:127.0.0.1:7877 USER@SERVER
```

### 四组值得试的对照

1. **跟踪漏音。** 从 GRU 和持续追弹开始。使用本次选定的种子 17，首次按键请求分歧在第 38 帧，首次实际起音分歧在第 62 帧。两路均命中 15/16，迟到的额外按键让 F1 从 0.9677 变为 0.9375。换一个阻塞位置或训练种子再试。切换到 ACT 后分辨重新生成命令和读取队列。还可以只屏蔽 A 路物理反馈。
2. **看一次退步。** 在重复音 `#piano/repeat`中提前松键有帮助，在另一乐句 `#piano/other`中却多触发一次起音。抓杯的失败例 `#panda/failure`中，学习出的联合策略失败，原始阈值成功。这些是挑选出来说明机制的例子，整体效果请看全量表格。
3. **看一次真正改变动作的模型调用。** 准备好 [AMMA 文件](amma.zh-CN.md)后，打开按需调度 `#panda/gate`或已存计划 `#panda/planned`。布局 6040、推力 0.56 N 时，本地位移价值头建议复测。Qwen 计划申请一次现场 State-JEPA，联合位移和误差的价值头改为沿用，最终两路都成功。已存 DeepSeek 计划和统计表做出相同决定。切换策略、展开输入、保存 JSON 复核。使用计划不调用在线 API。每组交互都有一次新额度，整批实验另行执行四例一次的配额。
4. **该不该再按一次？** 训练[钢琴 PPO](piano-rl.zh-CN.md) 后加上 `--ppo "$base/piano-rl/actors"`。对比 `#piano/dropped` 第 67 帧和 `#piano/blocked` 第 65 帧，看取消补按的概率，查找实际执行的首条不同指令。A 路选 PPO，B 路依次换成固定 GRU-17、纯时钟、触键与时钟。切换训练种子只改变 PPO 权重，底层 GRU 保持不变。

## 分开阅读各条实验路线

每份说明都列出命令、依赖、结果和限制。各项独立 GPU 实验都能脱离 AMMA 调度器运行。

| 入口 | 实测内容 | 结果与边界 |
|---|---|---|
| [G1 模仿学习](pianobc.zh-CN.md) | GRU、MLP、仅读谱 GRU、LeRobot ACT 和一轮 DAgger | 24 个留出乐谱家族，共 10,560 个闭环回合。专家、MLP、GRU、ACT 和 DAgger 在主测试的 F1 均为 0.98925。单手五键请求，手指仍由 PD 驱动。 |
| [G1 PPO](piano-rl.zh-CN.md) | 用 1,536 个 MuJoCo 回合在 GPU 训练，决定是否保留冻结 GRU 的补按请求。 | 每个种子通过 380/384，GRU-17 通过 279。触键与时钟规则在 1,152 次配对中与 PPO 的动作完全一致。曲目家族已在模仿学习研究中检查过。 |
| [Panda 干预](intervention.zh-CN.md) | 用配对物理结果训练复测价值模型 | 联合策略在见过的推力上成功 216/216，其他推力上 189/192。标定阈值在后者达到 192/192。仍在同一工位。 |
| [Fast-RUA](rua-study.zh-CN.md) | 36 例、四种输入、两种选项顺序 | 严格同票、否则沿用时，各组成功 24/36。选项顺序影响明显。只选单个决定点的动作。 |
| [Fast-RUA 校准](rua-calibration.zh-CN.md) | 用 36 个开发例拟合，120 个新初态测试。打开 `#study/rua_cal`。 | 输入杯面位移时，标定后的模型复测 92 次，标定 JEPA 阈值复测 58 次，都成功 120 次。其余两组输入都退化为始终复测。 |
| [V-JEPA 2.1](jepa-study.zh-CN.md) | 冻结视频表征，训练风险预测头 | 早期四帧成功 362/384。重复末帧为 327，像素基线为 374。 |
| [V-JEPA 位移预测](jepa-forecast.zh-CN.md) | 在 `#study/forecast` 猜测 480 毫秒后的可见杯面中心位移。 | 留出 320 例。四帧表征预测头的平均误差为 3.22 毫米，像素基线为 2.60 毫米。仅评估预测，未执行抓取。 |
| [SmolVLA](vla-study.zh-CN.md) | 36 次 LIBERO 仿真，每轮计划执行 5、10 或 25 步 | 三种设置均成功 8/12。物品和目标两个案例的效果相反。所有新推理都超过 50 毫秒控制周期。 |
| [SmolVLA 输入对照](vla-inputs.zh-CN.md) | 在 24 帧上执行 216 次 GPU 推理，另提供 [CPU 现场推理](vla-live.zh-CN.md)。 | 遮挡腕部相机后，每组前 10 步共 240 条指令里有 89 条夹爪指令变号。这组测试不执行动作。CPU 与 GPU 同种子下的噪声可能不同。 |
| [OpenPI](pi-study.zh-CN.md) | 六个起点，两种权重，分别保留和短时遮挡前视 | π0.5 成功 10/12，π0.5-JEPA 成功 12/12。两次差异都出现在同一起点编号。检查点不同，无法将差异归给单个模块。 |
| [AMMA](amma.zh-CN.md) | 按需调度、Fast-RUA 限时、独立 Qwen 与 DeepSeek 对照 | 主实验中 624 例调用 95 次 JEPA，成功 623 次，与本地持平。净收益尚无明确优势。两种在线模型各八次均超时。 |

## 单独打开一项研究

采用工作台打包格式的实测证据 ZIP 里有 **`OPEN.html`**。完整解压后，打开该文件就能看到实测表格，从表格上方进入本地交互页。需要复核数字时，把同名配套源码 ZIP 解压到同一新目录。先读 `START.md` 并检查代码，再执行复算命令。允许本地核验不等于取得上游模型或观测的再分发权。

若已生成结果卡片，将 `base` 设为各实验目录的共同父目录。下面用标准库单独生成 Fast-RUA 校准课程，不加载 Panda、G1 资产、AMMA 或任何模型权重。去掉 `--export` 即可在本地开服务。`--only` 接受 `jepa forecast rua_lab rua_cal vla vla_inputs pi piano_rl` 中的任意子集。缺少交互页时仍能查看已有实测表格。

```bash
new=$(mktemp -d "$base/compare.XXXXXXXX")
python3 -B -S -m easyembodied.workbench.evidence --root "$base" \
  --only rua_cal --lessons --out "$new/study.json"
python3 -B -S -m easyembodied.workbench --study "$new/study.json" --export "$new/index.html"
```

需要本地分发时，先用各实验自己的导出器生成可信的源码和证据 ZIP。[打包命令](../easyembodied/workbench/study_packs.py)从对应实验目录读取文件，保留原始文件名和清单，补充双语说明与校验索引。输出路径应为新目录。默认仅打包源码。加上 `--with-evidence` 还会生成独立的证据 ZIP，并在其中放入 `OPEN.html`。命令不上传文件，也不会重新调用模型。

```bash
python3 -B -S -m easyembodied.workbench.study_packs --root "$base" \
  --only rua_cal --out "$new/source"
python3 -B -S -m easyembodied.workbench.study_packs --root "$base" \
  --only rua_cal --with-evidence --out "$new/paired"
```

## 汇总本地报告

[证据汇总工具](../easyembodied/workbench/evidence.py)读取 `base` 下的已完成实验。支持 `piano`、`piano-rl`、`panda/{v1,coverage}`、`amma/{cpu,rua,planning,sensitivity}`、`jepa`、`jepa-forecast`、`rua-study`、`rua-calibration`、`vla`、`vla-inputs` 和 `pi5`。缺少的实验会跳过。将 `--matched` 指向等调用次数对照的汇总文件。各独立 GPU 实验提供双语 `card.json`。用 `--lessons` 时只复制可信的独立页面。

数据齐备后，下面四条可选命令可增加四个交互页。第一、二、四条加 `--verify` 即可复核已有页面，第三条请给出新文件名后与已有页面比对。OpenPI 页面读取所在实验目录下的 `pi-study-evidence.zip`。PPO 页面可查看补按实录和固定决策时刻屏蔽触键信息的结果。

```bash
"$learn" -B -m easyembodied.workbench.forecast --reference "$base/jepa" --study "$base/jepa-forecast"
"$learn" -B -m easyembodied.workbench.pi_view --study "$base/pi5"
python3 -B -S -m easyembodied.workbench.rua_fit \
  --study "$base/rua-calibration/run" --dev "$base/rua-study/run" \
  --out "$base/rua-calibration/index.html"
python3 -B -S -m easyembodied.workbench.retry_view --study "$base/piano-rl"
```

向新目录导出报告。没有相应实验时可删除对应参数。已存计划需要匹配的调度器和机械臂模型。PPO 依赖原有 GRU-17。`--vla` 还需准备[本地模型和保存的观测](vla-live.zh-CN.md)，它会启用独立的 `/live-vla.html?frame=1` 页面。只有手动请求才会推理，不连接远程 API。只需要轻量工作台时去掉 `--vla`。

```bash
python3 -B -S -m easyembodied.workbench.evidence --root "$base" \
  --matched "$base/amma/matched/summary.json" --lessons --out "$base/reports/study.json"

args=(--piano "$base/piano" --panda "$base/panda/v1/fit"
      --gate "$base/amma/cpu/gate.json" --plan "$base/amma/planning/frozen.json"
      --ppo "$base/piano-rl/actors"
      --study "$base/reports/study.json")
"$learn" -B -m easyembodied.workbench "${args[@]}" --export "$base/reports/EasyEmbodied-Lab.html"
"$learn" -B -m easyembodied.workbench "${args[@]}" --vla "$base/vla-inputs" --port 7877
```

服务端只读取指定的本地页面和模型。浏览器只能选择实验参数，无法提交文件路径、Python 源码、模型网址或密钥。已存样例来自完整运行。「实测结果」只读冻结数据，单例操作不会修改统计。界面显示的单例效用没有扣除调度费，比较净效用请看研究表格。

导出 HTML 最多包含九组配对实录。八个可选的独立页放在同一目录才能从主页面跳转，离线查看无需服务端或凭据。Python 服务另可加 `--packages DIR`。在该目录准备可信的 `packages.json`，把[允许的 ZIP 文件名](../easyembodied/workbench/packages.py)映射到小写 SHA-256。仅列入清单的普通 ZIP 文件可下载，单包上限 96 MiB，每次下载时再次校验。此功能默认关闭。分发数据与模型前还需单独核对上游许可。

## 迁移策略

五类钢琴策略各训练三个种子，加上机械臂模型和本地调度器后，可以打包选定的权重。如果有已生成的汇总调度表也会一起收录。校验清单可发现意外变更。请只解压可信归档，选择空目录。将 `run` 设置为解压后的 `piano`，`root` 指向 `panda/v1`，即可使用相同启动方法。模型文件、仿真资产、软件版本需分别准备。换硬件重新训练可能得到不同权重。 还有三份可选的 PPO 权重，可用 `--ppo "$BUNDLE/piano-rl/actors"` 启用。包内不含上游 VLA 权重。

```bash
python3 -B -S -m easyembodied.workbench.bundle --root "$base" "$base/reports/policies.zip"
python3 -B -S -m easyembodied.workbench.bundle "$base/reports/policies.zip"
```

[工作台回归测试](../easyembodied/tests/test_workbench.py) · [调度测试](../easyembodied/tests/test_planning.py) · [数据防泄漏](training.zh-CN.md) · [早期实验对照](results.zh-CN.md)
