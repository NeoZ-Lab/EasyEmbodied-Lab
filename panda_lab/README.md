# EasyEmbodied Lab · Panda on CPU

**From simulation basics to frontier research** · Author ZZH · [中文](#中文) · [Model comparison guide](../docs/model-guide.md)

After the wrist camera took a picture, the cup moved. Have the arm try both options from the same instant in MuJoCo. In one run it reaches for the old position. In the other it looks again. This works on CPU without a display, GPU, API key or server.

## Run your first pair

Start at the repository root. The commands below use a POSIX shell. The tested environment was Linux x86-64 with CPython 3.12.3, MuJoCo 3.3.7 and NumPy 2.2.6.

```bash
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r panda_lab/requirements.txt
python -m panda_lab fetch
python -m panda_lab
```

Only `fetch` downloads the Panda model. If you already have the pinned directory with `panda.xml`, `LICENSE` and `assets/`, replace the fetch command with the following offline import.

```bash
python -m panda_lab fetch --from-dir /path/to/franka_emika_panda
```

The destination is `$EMBODIED_DATA/playground/deps/menagerie/panda` when you set `EMBODIED_DATA`. Otherwise the base is `$XDG_CACHE_HOME/easyembodied-lab` or `~/.cache/easyembodied-lab`. Set the variable before fetching and keep it for later commands. Existing installations are verified in place. Each run checks the size and SHA-256 of every required file before loading the robot.

## Read the result

In the default case, `shift-1`, MuJoCo runs at 25 Hz up to frame 72. We save the physical state, the controller’s memory and the force bias. Before trying each option we restore all three. The original controller drives the rest of the task, including the cabinet door. Times include the first 2.88 s that both runs share.

| Action | Target immediately after the choice in mm | Outcome | Final frame | Simulation time |
|---|---|---|---:|---:|
| `reuse` | 579.7, 226.4, 72.4 | Cup tips or falls | 136 | 5.44 s |
| `inspect` | 580.4, 201.4, 72.4 | Cup placed, door closed and retreat checked | 436 | 17.44 s |

**PASS** means you reproduced both results. One grasp is supposed to fail. MuJoCo calculates the motion frame by frame from the restored state. No video or saved path drives the robot.

- **V4.1 Flash** chose `protect_progress` in two recorded menu orders. The local default is the same. The program reads those votes once per case and uses the local controller for motion.
- **JEPA** runs locally on the CPU. A small predictor uses three sensor frames and an issued command to predict a representation three frames ahead. The largest error ratio over the last 19 frames is about 16.95× the calibrated threshold here. The recorded prompt capped it at 6×.
- **Fast-RUA** scores come from a frozen cache keyed by the pre-action observation. With the error hidden, both menu orders choose `reuse`. With it shown, the reverse order switches to `inspect`. The combined policy resolves disagreement with the JEPA threshold, which selects `inspect`. Scores are preferences over two actions. Neither large model runs during this exercise.

## Try a counterexample

```bash
python -m panda_lab --case normal-1
python -m panda_lab --case shift-447 --json
python -m panda_lab --all --workers 4 --strict
python -m unittest -v panda_lab.test_lab
```

Compare `normal-1` with `shift-1` to isolate the tray disturbance. In `shift-447`, both Fast-RUA orders recommend the old position despite the alert. The combined policy accepts that vote and fails. JEPA alone picks the successful rescan. In JSON, inspect `cases[0].scores`, `votes`, `reason` and `paths`. Each pair of score tables is ordered forward, then reverse. The values do not estimate success probabilities.

We used 24 seeds, 0–7 and 440–455. Each seed gives one trial in which the cup stays put (`normal`) and one in which it moves (`shift`). At each of those 48 decision points we ran both actions. The table counts how often the action selected by each policy succeeded.

| Condition | Reuse | Inspect | JEPA only | Combined |
|---|---:|---:|---:|---:|
| Stable, 24 | 24 | 24 | 24 | 24 |
| Moved, 24 | 17 | 24 | 24 | 23 |

For this one task, combining the models didn’t improve on checking every time or using the JEPA threshold alone. We ran these tests in simulation only.

## Test your own tray disturbance

Open [example.html](example.html) locally. It contains nine pairs generated with the first command below. No simulator is required to inspect them. To run new physics, finish the setup above and choose a new output filename. Existing files are never replaced.

```bash
python -m panda_lab.explore --seed 19 --forces 0 0.1 0.25 0.4 0.5 0.75 0.95 1.06 1.5 --out trial.html
python -m panda_lab.explore --seed 1 --forces 0 1.06 --out matched.html
python -m panda_lab.explore --seed 28 --forces 0 0.5 1.06 --json
```

- Pick a seed from 0 to 99999 and one to nine force magnitudes from 0 to 1.5 N. Zero selects the stable scene. Positive magnitudes replace the usual 1.06 N push on the sliding tray for the same ten control frames. The simulator determines the sign from the initial cup position. A force is not a prescribed displacement.
- Each magnitude produces a fresh snapshot and two complete branches. The report draws the measured cup, tool, door and tray poses from the decision onward. A failed branch freezes at its last frame. The raw JSON also includes world-space positions in metres, `wxyz` quaternions, finger opening in metres and verification hashes.
- In the **seed 19** sample, old positions work at 0.5 N despite a peak of 8.22×. At 1.06 N the peak reaches 16.08× and only a rescan works. At 1× the simple rule succeeds on all nine pushes and checks seven times. At 12× it still succeeds nine times with three checks. At 20× it makes no checks and succeeds six times. These thresholds were explored on one start. Pick another seed before drawing conclusions.
- The slider uses the unrounded, uncapped peak across 19 measured ratios. It selects between the two measured outcomes. It cannot change the simulation or request a model response. The original controller uses the rounded, capped ratio and checks for cached votes. All nine observations for seed 19 miss the cache. For the two seed 1 conditions above, inspect the recorded votes instead. See the [experiment code](explore.py) and [report builder](report.py).

## Verify or troubleshoot

Run `python tools/check.py --physics` from the root in the Panda environment. The standard-library command without `--physics` isolates itself from installed packages. Panda uses MuJoCo 3.3.7. The optional LIBERO environment pins 3.2.3. In one check, the older engine ended the failed `shift-1` branch at frame 137 instead of 136. Keep separate environments. Fresh tray reports record Python, MuJoCo and NumPy versions in the footer.

- **Missing files or hash mismatch** — Run `fetch` again for a missing installation. For a partial copy or another revision, set `EMBODIED_DATA` to a fresh directory and fetch there. The importer never repairs an existing directory by overwriting it. A local import works without GitHub access.
- **Dependency or timing errors** — Check the active Python interpreter and reinstall the pinned requirements in a clean environment. Use one worker on a small machine. The default check requires the expected decision frame, identical local starting states, success flags, final frames and simulated times. A different outcome fails the check.
- **DIFF** — CPU and math library differences can change exact byte hashes. `--strict` additionally requires the archived state and observation digests, rounded signal, matching vote record and combined choice. On an unmatched observation the program reports this and uses only the JEPA rule. Do not count such a case as a reproduced Fast-RUA decision. Tests skip the live simulation if the model is missing, so fetch first.

## Files and credits

[The Panda description](https://github.com/google-deepmind/mujoco_menagerie/tree/fb36886b3023db08c198264e1e9956ab202c3e3b/franka_emika_panda) comes from Google DeepMind’s MuJoCo Menagerie and derives from Franka Emika’s robot description. The installer retrieves its [Apache 2.0 license](https://github.com/google-deepmind/mujoco_menagerie/blob/fb36886b3023db08c198264e1e9956ab202c3e3b/franka_emika_panda/LICENSE), XML and 67 meshes, totaling 34,317,272 bytes. The repository contains a [hash manifest](data/menagerie.json). [The workbench](../playground/workbench.py) adapts the scene, fingertip contacts and simulation settings in memory.

[The experiment](experiment.py) uses the [arm controller](../playground/arm.py), [practice decisions](../playground/practice.py), [snapshots](../playground/timeline.py) and [CPU predictor](../playground/predict.py). The bundled `home.npz` contains ZZH’s [simulation-trained](../playground/train_predictor.py) state predictor, normalizers, parity samples and training metadata. [Phase calibration](../playground/calibrate.py) uses clean seeds 1080–1095. The JSON files contain home thresholds, two recorded Flash choices, Fast-RUA scores and separate verification targets. The targets are read after simulation. Keep them out of policy inputs. No third-party model weights or Panda assets are included.

## 中文

**从仿真入门到前沿实验** · 作者ZZH · [模型对照指南](../docs/model-guide.zh-CN.md)

腕部相机拍完照片，杯子才开始滑。用 CPU 跑一次 MuJoCo，把机械臂准备伸手那一刻的状态保存下来。一次让它直接抓，另一次让它先看一眼。整个过程不需要显卡、显示器、API 密钥或网页服务。

### 第一次运行

在仓库根目录执行以下命令。已在 Linux x86-64、Python 3.12.3、MuJoCo 3.3.7 和 NumPy 2.2.6 环境验证。

```bash
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r panda_lab/requirements.txt
python -m panda_lab fetch
python -m panda_lab
```

只有 `fetch` 会下载机器人资产。已有对应版本的 `panda.xml`、`LICENSE` 和 `assets/` 时，把下载命令换成 `python -m panda_lab fetch --from-dir /path/to/franka_emika_panda` 即可离线导入。

想存放在大容量磁盘，可在下载和运行前设置 `EMBODIED_DATA`。文件存到 `$EMBODIED_DATA/playground/deps/menagerie/panda`。未指定时，根目录为 `$XDG_CACHE_HOME/easyembodied-lab` 或 `~/.cache/easyembodied-lab`。每次运行都会检查文件大小和 SHA-256。

### 读懂结果

默认案例 `shift-1` 在第 72 帧暂停。程序会记下仿真器的物理状态、控制器的记忆和力偏置。试每种抓法前，都把这三项恢复到同一时刻。仿真每秒走 25 帧，用时包含两次抓取在做决定前共同经历的 2.88 秒。

| 动作 | 选择后的目标位置，单位毫米 | 结果 | 末帧 | 仿真时间 |
|---|---|---|---:|---:|
| `reuse` 沿用旧位置 | 579.7, 226.4, 72.4 | 杯子倾倒或掉落 | 136 | 5.44 秒 |
| `inspect` 重新测量 | 580.4, 201.4, 72.4 | 放好杯子、关门并撤手复查 | 436 | 17.44 秒 |

**看到 PASS 时，其中一次抓取应该是失败的。** 只有两种结果都和预期一致，才算复现成功。这里的动作由 MuJoCo 逐帧重算，没有播放录像，也没有让机器人照着已存轨迹走。

- **V4.1 Flash** 在历史记录中按正反两种顺序都选了 `protect_progress`，与本地默认预案相同。具体运动由本地控制器执行。
- **JEPA** 在 CPU 上实时计算。轻量预测器使用三帧传感器数据和已发出的指令，预测三帧后的状态表征。本例最近 19 帧的误差峰值约为标定阈值的 16.95 倍，历史提示中上限为 6 倍。
- **Fast-RUA** 按决策前观测摘要匹配历史分数。隐藏误差时，正反两序都选沿用。提供误差后，倒序改选复测。两序分歧，程序回退到 JEPA 阈值，最终复测。分数只表示两个动作之间的相对偏好。实验期间不会调用两个大模型。

### 复现反例和全量结果

```bash
python -m panda_lab --case normal-1
python -m panda_lab --case shift-447 --json
python -m panda_lab --all --workers 4 --strict
python -m unittest -v panda_lab.test_lab
```

先看 `normal-1` 和 `shift-1`。种子相同，只改托盘受到的扰动。再看 `shift-447`。Fast-RUA 两次都建议按原位置抓，听了建议的机械臂失败了。只用 JEPA 的那次反而成功。

在 JSON 里打开 `cases[0]`。`scores` 先列原顺序的分数，再列倒序的分数。`votes` 是模型建议，`reason` 说明控制器为什么这么选，`paths` 记录选每个动作会得到什么结果。

我们用了 24 个种子，编号为 0–7 和 440–455。每个种子测两次，一次杯子不动，一次杯子滑开。总共 48 个决定点，每个点都把两种动作分别跑完，所以有 96 次仿真结果。下表按各策略选中的动作统计成功次数。

| 条件 | 沿用 | 复测 | 仅 JEPA | 联动 |
|---|---:|---:|---:|---:|
| 稳定 24 局 | 24 | 24 | 24 | 24 |
| 移动 24 局 | 17 | 24 | 24 | 23 |

在这个任务里，把两个模型一起用，成功率没有超过每次复测或只看 JEPA 阈值。我们还没用真机验证。

### 试试自己设置的托盘推力

在本地打开 [example.html](example.html)，切到中文。这里有 9 组现成的对照，来自下面第一条命令，查看时无需安装仿真器。想换推力重跑，先按上面的步骤配好环境。输出文件要换个名字，程序不会覆盖已有结果。

```bash
python -m panda_lab.explore --seed 19 --forces 0 0.1 0.25 0.4 0.5 0.75 0.95 1.06 1.5 --out trial.html
python -m panda_lab.explore --seed 1 --forces 0 1.06 --out matched.html
python -m panda_lab.explore --seed 28 --forces 0 0.5 1.06 --json
```

- 种子可选 0 到 99999，每次给 1 到 9 个推力大小，范围 0 到 1.5 N。0 对应稳定场景，非零值将原有的 1.06 N 换成指定大小。推力持续 10 个控制帧，方向仍由初始杯位决定，位移由物理仿真算出。
- 每档推力都产生新的快照和两条完整分支。报告按抓取决定之后的实测位姿绘制杯子、工具、柜门和托盘。提前失败的一路停在最后一帧。原始 JSON 还包含世界坐标位姿、`wxyz` 四元数、指距与复核摘要，位置和指距以米计。
- **种子 19** 的样例中，0.5 N 的预测误差峰值达到 8.22×，旧位置仍然能抓到。1.06 N 时达到 16.08×，只有复测能成功。阈值设为 1×，复测 7 次，成功 9 次。调到 12×，复测 3 次，仍然成功 9 次。调到 20×，不再复测，只成功 6 次。这些观察来自同一个初态，先换个种子再看是否成立。
- 滑块基于最近 19 帧未舍入、未截断的误差比值峰值，在两条实测分支中选择。拖动不会重新跑物理或调用模型。原控制器使用舍入且截断的比值，并查找录制投票。种子 19 的九档均未匹配到 Fast-RUA 缓存。想对照有票的情况，可以运行上面种子 1 的两档。参见[实验代码](explore.py)和[报告生成器](report.py)。

### 排错与来源

在 Panda 环境和仓库根目录运行 `python tools/check.py --physics`。不加 `--physics` 时只跑独立的标准库检查。Panda 使用 MuJoCo 3.3.7，LIBERO 则固定为 3.2.3。一次混用测试中，`shift-1` 的失败分支从第 136 帧推迟到第 137 帧。请分开安装环境。新生成的推力报告页脚会保留 Python、MuJoCo 和 NumPy 版本。

- **缺文件或摘要不一致**　目录不存在时可重新运行 `fetch`。已有残缺目录或其他版本时，换一个空的 `EMBODIED_DATA` 后导入。程序不会覆盖原有目录。无法连接 GitHub 时可用本地导入。
- **依赖或用时异常**　在干净环境重装固定版本。内存有限时用单进程。默认检查决策帧、两路共同起点、成败、末帧和仿真时间。测试在缺少资产时会跳过物理仿真，请先导入。
- **出现 DIFF**　不同 CPU 和数学库可能改变逐字节摘要。`--strict` 还要求归档状态与观测摘要、舍入后的信号、分数记录匹配和最终选择均一致。观测不匹配时会标明只用 JEPA，不能算 Fast-RUA 复现成功。
- **第三方来源**　上方 [Files and credits](#files-and-credits) 列出了 MuJoCo Menagerie 固定提交、Apache 2.0 许可及代码入口。外部获取的 69 个文件包括许可证、XML 和 67 个网格，共 34,317,272 字节。仓库只附校验清单、ZZH 用仿真数据训练的轻量预测器、标定、历史建议和独立验收数据。验收数据在仿真完成后读取，不可作为策略输入。未打包第三方模型权重或机器人资产。
