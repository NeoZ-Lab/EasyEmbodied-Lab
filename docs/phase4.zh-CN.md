# EasyEmbodied Lab · 策略对照工作台

**作者 ZZH** · [English](phase4.md) · [首页](../README.zh-CN.md) · [架构](architecture.zh-CN.md)

机器人明明按时发出了指令，为什么还是漏了一个音？把时间轴停在那一帧，看看手指想按哪个键、控制器实际执行了什么，以及琴键到底有没有动。

## 先看仓库自带的交互图表

解压[项目 ZIP](https://github.com/NeoZ-Lab/EasyEmbodied-Lab/archive/refs/heads/main.zip)，在浏览器打开 [`studies/index.html`](../studies/index.html)。13 组实验共 38 张表，包括下面的八项 GPU 研究。点图里的一行，其他行就会显示和它相差多少。差值按表中显示的精度计算，分母不同的分数按比例比较。也可以[直接看汇总数据](../studies/summary.json)。

1. 选「SmolVLA · 相机和指令」，点「遮住前视相机」作为基准。看「遮住腕部相机」这一行，分别选首步和前 10 步，夹爪指令变号的比例差了多少？想知道任务最后有没有做完，还要看另一项 SmolVLA 执行实验。
2. 选「Fast-RUA · 复测阈值」，比较「校准 JEPA 规则」和「位移 · 校准均值」。把指标从「立即复测」换到「成功」。两种方法都成功了 120/120 次，哪一种测得更少？少了几次？
3. 打开「G1 · 强化学习」。先看冻结 GRU 和「触键和时钟规则」差多少，再比较这条规则与 PPO。PPO 一行合计了三个训练种子，每个种子都测了同样的 384 种情况。

如果想在本机开服务看图表，运行 `python3 -B -S -m easyembodied.workbench --study studies/summary.json`。加上 `--export result.html` 会另存为一个新文件。两种方式都不需要仿真器、GPU 或 API 密钥。

**下载后能看到哪些内容？** 仓库里有汇总表、实验代码和运行说明。打开图表不会重新调用模型。要逐帧看某一局，需要那一局的原始记录。下文提到的训练权重包、各项实验的证据 ZIP、相机原图、完整 Studio 资产和私有 API 记录都保存在实验机器上。自行准备时请先核对所需依赖和使用权限。

## 手头的环境能跑哪些实验？

**只有 Python** 也可以改[一条决策规则](../examples/recheck.py)。下面的命令用标准库读取记录，给你的选择打分。

**拿到了导出的 HTML 报告**，就能在浏览器里回看已经跑过的案例和传感器图。单项 GPU 实验页还能查看当时的预测，无需加载模型。

**装好了 MuJoCo，也准备好仿真模型和训练权重**，可以在 CPU 上让两条策略从同一个起点分别跑一次。等仿真结束，按播放键或拖动时间轴回看。

```bash
python3 -B -S -m easyembodied lesson --methods base,mixed --policy examples/recheck.py
```

## 启动工作台

先用 Python 3.12 配置 [LeRobot CPU 环境](lerobot-libero.zh-CN.md)。只想试一个任务，就把另一个任务的参数从命令里删掉。

- 弹琴需要 [G1 仿真模型](piano-setup.zh-CN.md)。按 [G1 训练指南](pianobc.zh-CN.md)操作，`run` 指向包含 `compact/` 的目录。训练了 ACT 或 DAgger 的话，里面还会有 `act/` 或 `dagger/`。
- 抓杯需要 [Panda 仿真模型](../panda_lab/README.md)。按[抓杯训练指南](intervention.zh-CN.md)操作，`root` 指向包含 `fit/` 的目录。

如果已有核验过的[本地策略包](#迁移策略)，也可以用包里的目录。第三方权重和仿真模型需要另行准备。

```bash
learn="$EMBODIED_DATA/lab-platform/lerobot-venv/bin/python"
export CUDA_VISIBLE_DEVICES="" OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
"$learn" -B -m easyembodied.workbench --piano "$run" --panda "$root/fit" --port 7877
```

在浏览器打开 `http://127.0.0.1:7877/?lang=zh#piano` 看 G1 弹琴，或打开 `http://127.0.0.1:7877/?lang=zh#panda` 看 Panda 抓杯。中文参数 `?lang=zh` 放在井号前。装了 Studio 的三维模型就能切换到 3D，没装时可以看按实测位置和姿态绘制的示意图。

如果仿真跑在服务器上，工作台只接受来自服务器本机的连接。在自己的电脑上运行下面的命令，把登录地址换成平时用的 SSH 地址。

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:7877:127.0.0.1:7877 USER@SERVER
```

### 四组值得试的对照

**音是从哪一步开始弹错的？** 选训练种子 17，比较 GRU 和持续追弹。第 38 帧，两边第一次发出不同指令。到第 62 帧，琴键的响应才第一次不同。两边都弹对了 15/16 个音，持续追弹多弹了一个迟到的音，所以 F1 分别是 0.9677 和 0.9375。可以换个卡键位置或训练种子再试。切换到 ACT，看看哪几步沿用了队列里的动作。也可以只让 A 看不到传感器反馈。

**这次有用，下次会不会帮倒忙？** 在 `#piano/repeat` 里，提前松手有用。在 `#piano/other` 里，提前松手却多弹了一次。再打开 `#panda/failure`，这次抓杯是原来的阈值规则成功，训练出的组合策略失败。这几个例子用来解释具体动作，总体表现要看后面的表格。

**什么时候问 JEPA 会改变决定？** 准备好 [AMMA 文件](amma.zh-CN.md)，打开 `#panda/gate` 或 `#panda/planned`。在布局 6040、推力 0.56 N 下，只看位移的模型建议复测。按 Qwen 事先给的计划，系统在本地运行一次 State-JEPA。另一个模型同时看位移和预测误差后，决定按旧位置抓。这两次都成功了。切换到 DeepSeek 的计划或简单统计表，也会做出相同的选择。可以展开输入，或保存 JSON 逐步核对。读取计划时不调用在线 API。交互演示每组对照允许问一次，批量实验则是每四个案例最多问一次。

**已经按过了，还要再按吗？** 做完[钢琴 PPO 实验](piano-rl.zh-CN.md)，在启动命令里加上 `--ppo "$base/piano-rl/actors"`。比较 `#piano/dropped` 第 67 帧和 `#piano/blocked` 第 65 帧。先看取消补按的概率，再找手指实际收到的第一条不同指令。A 选 PPO，B 依次换成固定 GRU-17、只看时钟、同时看触键和时钟的规则。换训练种子只会换 PPO 的权重，底层 GRU-17 保持不变。

## 分开阅读各条实验路线

八项 GPU 实验都可以单独运行，不用安装或启用 AMMA。点实验名称可以查依赖、命令、结果和已知限制。

| 入口 | 实测内容 | 结果与边界 |
|---|---|---|
| [G1 模仿学习](pianobc.zh-CN.md) | GRU、MLP、仅读谱 GRU、LeRobot ACT 和一轮 DAgger | 24 个留出乐谱家族，共 10,560 个闭环回合。专家、MLP、GRU、ACT 和 DAgger 在主测试的 F1 均为 0.98925。单手五键请求，手指仍由 PD 驱动。 |
| [G1 PPO](piano-rl.zh-CN.md) | 用 1,536 个 MuJoCo 回合在 GPU 训练，决定是否保留冻结 GRU 的补按请求。 | 每个种子通过 380/384，GRU-17 通过 279。触键与时钟规则在 1,152 次配对中与 PPO 的动作完全一致。曲目家族已在模仿学习研究中检查过。 |
| [Panda 干预](intervention.zh-CN.md) | 用配对物理结果训练复测价值模型 | 联合策略在见过的推力上成功 216/216，其他推力上 189/192。标定阈值在后者达到 192/192。仍在同一工位。 |
| [Fast-RUA](rua-study.zh-CN.md) | 36 个起点，四种输入。每次只选一个动作，调换选项顺序再问一遍。 | 只在两次答案相同且没有平票时听模型的，否则就按旧位置抓。换顺序常会改变投票，但四组都成功 24/36 次。 |
| [Fast-RUA 校准](rua-calibration.zh-CN.md) | 用 36 个开发例拟合，120 个新初态测试。打开 `#study/rua_cal`。 | 输入杯面位移时，标定后的模型复测 92 次，标定 JEPA 阈值复测 58 次，都成功 120 次。其余两组输入都退化为始终复测。 |
| [V-JEPA 2.1](jepa-study.zh-CN.md) | 冻结视频表征，训练风险预测头 | 早期四帧成功 362/384。重复末帧为 327，像素基线为 374。 |
| [V-JEPA 位移预测](jepa-forecast.zh-CN.md) | 有单项实验页时，可以在 `#study/forecast` 里先猜一猜，480 毫秒后杯面中心会移到哪里。 | 320 个测试案例里，四帧视频模型的平均误差是 3.22 毫米，像素基线是 2.60 毫米。这里只测预测，没让机械臂抓杯子。 |
| [SmolVLA](vla-study.zh-CN.md) | 36 次 LIBERO 仿真，每轮计划执行 5、10 或 25 步 | 三种设置均成功 8/12。物品和目标两个案例的效果相反。所有新推理都超过 50 毫秒控制周期。 |
| [SmolVLA 输入对照](vla-inputs.zh-CN.md) | 在 24 帧上执行 216 次 GPU 推理，另提供 [CPU 现场推理](vla-live.zh-CN.md)。 | 遮挡腕部相机后，每组前 10 步共 240 条指令里有 89 条夹爪指令变号。这组测试不执行动作。CPU 与 GPU 同种子下的噪声可能不同。 |
| [OpenPI](pi-study.zh-CN.md) | 六个起点，两种权重，分别保留和短时遮挡前视 | π0.5 成功 10/12，π0.5-JEPA 成功 12/12。两次差异都出现在同一起点编号。检查点不同，无法将差异归给单个模块。 |
| [AMMA](amma.zh-CN.md) | 按需调度、Fast-RUA 限时、独立 Qwen 与 DeepSeek 对照 | 主实验中 624 例调用 95 次 JEPA，成功 623 次，与本地持平。净收益尚无明确优势。两种在线模型各八次均超时。 |

## 单独打开一项研究

如果有单项实验证据包，把整个 ZIP 解压到新目录，打开 `OPEN.html`。点表格上方的链接进入交互页。想复核数字，把配套源码包也解压到同一目录。先读 `START.md` 并检查代码，再运行复算命令。要分享上游模型或观测记录，还需另行核对许可。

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
