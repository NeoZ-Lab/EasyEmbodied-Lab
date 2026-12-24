# SmolVLA × LIBERO · 一次计划应该执行多久？

**作者 ZZH** · [English](vla-study.md) · [实验设计](../easyembodied/vla_study/protocol.py) · [CUDA 运行器](../easyembodied/vla_study/runner.py) · [离线审计](../easyembodied/vla_study/audit.py)

SmolVLA 看两张相机画面，再读机器人状态和文字指令，一次给出 50 步动作。先执行 5 步、10 步还是 25 步，再看一眼现场？

我们预计，看得越勤，每一步平均花在推理上的时间越长。至于哪种做法更容易完成任务，实验前没有预设答案。

每局仿真都用同一套预训练权重。没有继续训练，也没有连接真机。调度模块和故障恢复模块都可以关掉。

## 先配对初态，再比较结果

在源码根目录用 Python 3.10 或更高版本执行以下命令，无需机器学习依赖、模型或 GPU。测试使用合成数据。

```bash
python3 -B -S -m easyembodied.vla_study plan
python3 -B -S -m unittest easyembodied.tests.test_vla_study -v
```

| 保持不变 | 比较的内容 |
|---|---|
| 同一份 [SmolVLA 检查点](https://huggingface.co/lerobot/smolvla_libero/tree/1611e7bf8e0769ca05e39c7604fdee32a96dd82d)，450,046,176 个参数，每次去噪 10 步、生成 50 个候选动作 | LeRobot 原生动作队列取前 *k* 步。检查点默认为 10 步，另测 5 步和 25 步。 |
| 20 Hz 相对控制。Spatial、Object、Goal、LIBERO-10 各取第 0 个任务。每次硬重置，先执行 10 步不计分的静置控制 | 每个任务取初态表的第 0、1、2 行，合计 **12 个配对初态**。每个任务内轮换三种设置的执行顺序。 |
| 每次决策都使用当前指令、两张 256 × 256 RGB 图像和八维状态。图像方位、键名映射和归一化交给原生处理器 | 间隔分别为 0.25、0.5、1.25 秒**仿真时间**。到达间隔后，模型用新观测重新推理。每个控制步都记录传感器数据。 |
| 各组固定初态表行号和环境种子。独立 CUDA 随机数生成器按任务、初态和从 0 开始的控制步编号生成 float32 高斯噪声 | 双方同一步推理时使用相同噪声。额外推理会重新采样。实验衡量整套执行规则的影响，无法单独分离视觉更新和重新采样的贡献。 |

主要结果是 LeRobot 原生成功标志。四个套件的上限依次为 280、280、300 和 520 步，超时计失败。以 *k* = 10 为参照，同一初态下分别报告胜负。只有双方都成功时才比较完成步数。选定的四个任务中，同一任务的多个初态彼此相关，无法据此估算整个 LIBERO 的成功率。

预热使用 Spatial 初态 3，最多 12 步。结束时在同一个进程里再跑一次 Spatial 初态 0、*k* = 10。这两条轨迹都不计入 **36 条正式轨迹**。首次运行前已固定完整方案，规范化 JSON 的 SHA-256 为 `dd84619653a13b0c845523689e8b57249f6a1e38bba9e4934a3d791a87b4332a`。

## 2026 年 12 月 24 日实测结果

**三种设置都成功了 8/12 个初态。** 每次执行 25 步只需 113 次推理，默认 10 步需要 268 次。25 步组多成功一次，也多失败一次。5 步组用了 539 次推理，每个初态的成败都与 10 步组相同。两个对照组相对默认设置都在全部 12 个初态上改变了发送命令。

| 每次执行步数 | 成功 | 控制步数 | 推理次数 | 新推理中位耗时（毫秒） | 每步平均耗时（毫秒） | 超出 [−1, 1] 的步数 |
|---:|---:|---:|---:|---:|---:|---:|
| 5 | 8/12 | 2,681 | 539 | 434.56 | 84.52 | 2,044 |
| 10 | 8/12 | 2,640 | 268 | 423.18 | 41.30 | 1,783 |
| 25 | 8/12 | 2,673 | 113 | 348.77 | 17.91 | 2,010 |

在这张共享 GPU 上，全部 **920 次**新推理都超过了 50 毫秒。**7,994 步**控制的平均耗时包含队列取值。每次生成的算法工作量固定，单次耗时差异可能受到共享负载变化影响。三种设置中，夹爪分量超出声明范围的步数分别为 2,043、1,783、2,008。部分控制步有多个分量同时越界。

| 任务 | 5 步 | 10 步 | 25 步 |
|---|---:|---:|---:|
| Spatial · 黑碗 | 2/3 | 2/3 | 2/3 |
| Object · 汤罐 | 2/3 | 2/3 | 3/3 |
| Goal · 抽屉 | 3/3 | 3/3 | 2/3 |
| LIBERO-10 · 两件物品 | 1/3 | 1/3 | 1/3 |

补充做了一项探索性敏感性检查。每次移除一个完整任务，25 步相对 10 步的成功率差随移除任务在 −1/9 到 +1/9 间变化，5 步相对 10 步则始终为零。结果只描述这批实测初态。

77 步复测的轨迹去除计时后与原记录逐项一致，包括终帧两路图像的哈希。反归一化最大误差小于 2.23 × 10⁻⁷，PyTorch 峰值预留显存约 1.25 GiB。表中计数均不含预热和复测。`summary.json` 中规范化轨迹清单的摘要为 `1e9c739c8316ebb812b1947ba205a72b069516f45a4a30b7dc15578e3c54ab5e`，其中包含计时，重跑时会变化。

## 两个初态，两种相反的结果

对比每次执行 25 步和默认 10 步。两例中，前 10 条发送命令和前 11 帧观测完全相同。到了 t = 10，默认设置重新推理，25 步设置继续执行队列。t = 11 的新观测才首次出现差异。

| 任务和初态 | 10 步设置 | 25 步设置 | t = 11 的末端间距 | 共同时间段内的最大间距 |
|---|---|---|---|---|
| Object 任务 0 · 初态 0，汤罐入篮 | 280 步超时 | 138 步成功 | 0.274 毫米 | t = 130，20.76 毫米 |
| Goal 任务 0 · 初态 1，打开中间抽屉 | 124 步成功 | 300 步超时 | 0.272 毫米 | t = 124，107.76 毫米 |

在汤罐入篮任务中，t = 10 时新计划给出的 X 命令是 0.246077，队列给出的 X 命令是 0.194215。发出这两条命令时，机器人末端仍在同一位置。点击「下一组胜负不同的初态」，可以查看抽屉任务里的相反结果。这里的间距是对同一仿真时刻实测末端位置计算的欧氏距离，属于探索性分析，无法单独解释抓取或打开抽屉失败的原因。

## 离线复现

实测环境为 Linux x86-64、CPython 3.12.3、NVIDIA A800 80GB PCIe、PyTorch 2.9.1+cu128、torchvision 0.24.1+cu128、LeRobot 0.7.1、hf-libero 0.1.6、robosuite 1.4.0 和 MuJoCo 3.3.7。Mesa 软件 EGL 负责渲染，指定的 CUDA 设备负责推理。启动脚本要求指定一张显卡的完整 NVIDIA GPU UUID，启动时空闲至少 12 GiB，并使用全新的输出路径。PyTorch 分配器上限为 10 GiB。CUDA 上下文等额外显存另计。

在以下两种准备方式中**任选一种**。仅使用可信的本地环境和快照。[输入清单](../easyembodied/libero_pins.json) 固定了模型、分词器和处理器文件、LIBERO 统计量及 585 份资源。实验不读取示范视频。启动脚本将可写状态放在 `VLA_HOME`，默认离线，整个流程不上传文件。使用链接时，请保留原始目录。

### A. 已准备好 LeRobot 研究环境

需要 EasyEmbodied Lab 已准备好的研究数据目录和另一套可信的 CUDA 虚拟环境，两者均基于 CPython 3.12。将示例中的两个绝对路径换成本机目录。

```bash
export EMBODIED_DATA=/path/to/prepared/data
export VLA_HOME="$EMBODIED_DATA/lab-platform/phase4/vla"
bash tools/vla_study.sh setup /path/to/cuda-venv
```

启动脚本会新建虚拟环境，链接原 CPU 环境的 LeRobot 和仿真依赖，再链接 CUDA 环境的 torch、torchvision、Triton 与 NVIDIA 库，并复制包元数据。不要在这套链接环境内安装其他依赖。切换依赖时使用新的 `VLA_HOME`。

### B. 独立源码包

解压后进入 `smolvla-study`。准备全新的绝对路径和符合清单的本地快照。将 `MODEL`、`PROCESSOR` 设为两个快照目录，`STATS` 设为数据集的 `meta/stats.json`，`ASSETS` 设为 LIBERO 资源目录。以下工具会检查各文件的摘要并创建本地链接，运行时无需主项目的其他代码。

```bash
export EMBODIED_DATA=/path/to/new/data
export VLA_HOME="$EMBODIED_DATA/lab-platform/phase4/vla"
python3 -B -S -m easyembodied.vla_study.portable stage "$EMBODIED_DATA" \
  --model "$MODEL" --processor "$PROCESSOR" --stats "$STATS" --assets "$ASSETS"
mkdir -p "$VLA_HOME"
ln -s /path/to/trusted/combined-cuda-lerobot-venv "$VLA_HOME/runtime"
```

选择一套含 CUDA 和 LeRobot 的完整环境，核对[实测的 140 个包版本](../easyembodied/vla_study/requirements-cu128.txt)。如需全新安装，需要自己准备对应的可信 wheel，包括两个 CUDA 构建版本。本次复用了现有安装包，版本清单不能验证 wheel 文件内容。

### 运行与查看

将 `GPU_UUID` 设为有权使用的显卡完整标识。脚本会检查设备可见性和 CUDA 运行时识别的设备。设备缺失、可见设备多于一个或身份不匹配时会停止。

```bash
export CUDA_VISIBLE_DEVICES="${GPU_UUID:?Choose one GPU-UUID}"
bash tools/vla_study.sh smoke "$VLA_HOME/smoke"
python3 -B -S -m easyembodied.vla_study audit "$VLA_HOME/smoke"
bash tools/vla_study.sh run "$VLA_HOME/panel"
python3 -B -S -m easyembodied.vla_study audit "$VLA_HOME/panel" --reports "$VLA_HOME"
```

短测最多 12 步，包含两次推理和十次从队列取值，不能生成完整研究报告。复跑时指定全新的输出目录。重新生成报告时另选没有同名文件的目录。要单独导出源码、测试、许可声明、依赖清单和教程，可以运行 `python3 -B -S -m easyembodied.vla_study.portable pack /path/to/new-source.zip`。

下面的跨进程复核命令会分别审计两个目录，比较初态一致的预热轨迹。若要比较两次完整运行，去掉最后一个参数即可。比较范围覆盖全部记录的观测、预测、命令、奖励和终止标志，只忽略计时。连计时也相同的副本会被拒绝。

```bash
python3 -B -S -m easyembodied.vla_study.portable compare "$VLA_HOME/panel" "$VLA_HOME/smoke" --warmup-only
```

**兼容性说明。** LeRobot 0.7.1 在导入策略注册表时会加载另一种策略 Praxis 的注意力包装器，其中有一项 PyTorch 2.9.1 不支持的编译参数。运行器仅在导入注册表时将该动态注意力函数原样返回，随后立即恢复 torch 原函数。已安装的依赖保持不变。SmolVLA 使用即时执行模式，保留检查点中的 bfloat16 和 float32 两种参数类型。运行器严格加载包含完整视觉语言主干的微调权重，通过同步适配器选取 LIBERO 初态行，并检查行号只前进一次。

## 阅读证据

- 在本地打开 `index.html`。切换语言、选择初态和 *k*，再点击「首次动作差异」。虚线代表另一种执行间隔。第 *t* 步发出命令，随后测量第 *t* + 1 步位置。终帧没有命令。图表使用四舍五入后的读数，审计使用原始精度。
- `summary.json` 包含配对结果、步数、计时、越界统计、任务标识和复测对照。`pairs.csv` 每行对应一个正式初态，各条件的 `select_ms` 为累计耗时。`card.json` 提供双语表格。在本地页面网址后加上 `?lang=zh&case=libero_object-0-r0&k=25&t=10`，可直接查看 Object 第一个初态的第 10 步。
- 每次推理保存归一化后的 50 步候选。每个控制步保存实际取出的动作、反归一化后传入 `env.step` 的命令、两张图像的哈希和八维状态。超出声明范围 [−1, 1] 的命令原样保留。单凭命令不能判断电机饱和或实际运动。
- 审计会检查方案、环境清单、统计文件、轨迹摘要、初态表、共用观测和命令前缀、共同推理时刻的噪声、动作队列、反归一化、奖励与终止标志，列出不同的运行器文件，并核对已记录的关键依赖版本。哈希有助于发现不一致，无法重建像素或证明执行来源。
- 计时范围是 CUDA 同步后的 `select_action` 墙钟耗时，包含采样噪声和队列取值。每步耗时按该设置的总耗时除以控制步数计算，不含处理器、物理和渲染。GPU 存在共享负载，同步仿真会等待推理。每步平均成本较低也无法保证每次都能满足 50 毫秒实时期限。

## 署名

ZZH 编写的原创软件采用 [MIT 许可](../LICENSE)。本指南署名 ZZH · [EasyEmbodied Lab](https://github.com/NeoZ-Lab/EasyEmbodied-Lab)，采用 [CC BY 4.0](CC-BY-4.0.txt)。第三方包、模型、数据和资产遵循各自的上游条款。源码包不包含权重、环境、数据集、仿真资产、运行轨迹或生成的报告。
