# EasyEmbodied Lab · 让 G1 跟着示范学弹短曲

**作者 ZZH** · [English](pianobc.md) · [首页](../README.zh-CN.md) · [第一次弹琴](piano-setup.zh-CN.md) · [数据约定](training.zh-CN.md)

手指按下去，琴键却卡住了。看过专家怎么弹以后，机器人能学会什么时候该松手吗？

我们让模型读乐谱，每秒做 25 次决定（**25 Hz**），选出右手五个键里哪些要按下。G1 仍靠原来的控制器站稳，手指关节由 PD 控制器驱动。MuJoCo 模拟手指和琴键的接触。计分时看琴键实际按下的那一刻。

模型学的是专家发出的按键请求。它看不到电机力矩、故障标志、这个音有没有命中的评分标签，也看不到之后的物理状态。

## 先玩一次训练出的策略

按下方流程训练轻量模型后，在同一个终端保留 `run` 和 `learn`。运行以下命令，在本地打开打印出的 HTML 文件。报告可回放你刚跑完的仿真。分别切换两路音频，核对策略发出的按键请求、实际送到手指的命令以及听到的音符。

```bash
export PIANO_BC_MODEL="$run/compact/gru-17/selected"
"$learn" -B -m easyembodied piano --methods auto,retry \
  --policy examples/pianobc.py --out "$run/demo"
```

演示默认选训练种子 `17`，另有 `41` 和 `83`。还可以改用 `compact/mlp-41/selected`、`compact/score_gru-83/selected`、`act/chunk-17/selected` 或 `dagger/dagger-17/selected`。每次请用新的输出目录。[策略示例](../examples/pianobc.py)在实验记录中分别标出脚本摘要和 `manifest.model_sha256`。后者标识检查点说明及其权重校验值。原本的 `auto` 和 `retry` 控制器仍可直接运行。仓库不含训练出的权重。

## 从零开始训练

在 Linux 上使用 Python 3.12。把 `EMBODIED_DATA` 设置为数据盘的绝对路径，以下命令均从仓库根目录执行。按 [G1 安装指南](piano-setup.zh-CN.md)准备机器人资产，再按 [LeRobot 环境指南](lerobot-libero.zh-CN.md)完成 `tools/research.sh setup`。安装后，钢琴实验可离线执行，无需 SmolVLA、LIBERO 资产、显卡或 API 密钥。数据无需上传。

默认所有步骤都在已有 CPU 环境运行。如需用 CUDA 训练轻量模型，在开始前将 `PIANO_TRAIN_PYTHON` 设为另一个装有 NumPy 和 CUDA PyTorch 的 Python 可执行文件，把 `PIANO_DEVICE` 设为 `cuda`，`PIANO_GPU` 设为一张可用显卡的编号或 UUID。不同进程读取同一批已核验的数据，保留原 LeRobot 环境。可用 `PIANO_WORKERS` 设置并行的 CPU 仿真进程数。整套实验需要运行数千回合，想快速体验可以先试[无需训练的演示](piano-setup.zh-CN.md)。

```bash
python3 -B -S tools/piano_assets.py check
learn="$EMBODIED_DATA/lab-platform/lerobot-venv/bin/python"
train="${PIANO_TRAIN_PYTHON:-$learn}"
device="${PIANO_DEVICE:-cpu}"
gpu="${PIANO_GPU:-}"
jobs="${PIANO_WORKERS:-2}"
run=$(mktemp -d "$EMBODIED_DATA/lab-platform/piano.XXXXXXXX")
echo "$run"
mkdir -p "$run/tmp" "$run/cache"
export TMPDIR="$run/tmp" XDG_CACHE_HOME="$run/cache" HF_HOME="$run/cache/hf"
export CUDA_VISIBLE_DEVICES="" HF_HUB_OFFLINE=1 HF_DATASETS_OFFLINE=1
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export CUBLAS_WORKSPACE_CONFIG=:4096:8

"$learn" -B -m easyembodied.pianobc collect --out "$run/runs" --workers "$jobs"
"$learn" -B -m easyembodied.data export --source "$run/runs" --out "$run/playing"
"$learn" -B -m easyembodied.pianobc prepare --source "$run/playing" --out "$run/prepared"

CUDA_VISIBLE_DEVICES="$gpu" "$train" -B -m easyembodied.pianobc fit \
  --group compact --source "$run/prepared" --out "$run/compact" --device "$device"
"$learn" -B -m easyembodied.pianobc fit \
  --group act --source "$run/prepared" --out "$run/act" --device cpu
```

[采集器](../easyembodied/pianobc/collection.py)在仿真前登记固定分组方案。LeRobot 0.7.1 写入并重新打开各个原生数据集。[准备流程](../easyembodied/pianobc/prepare.py)用 `LeRobotDataset` 读取训练和验证分区，逐条核对示范的观测、标签、边界和时钟，再保存两组经过核验的数组。拟合进程的数据读取器拒绝选择测试分区。归一化与类别权重只使用训练数据。

### 可选的仿真反馈后训练

三个 MLP 各自在原来 72 个**训练旋律族**上跑 288 个新回合。沿用两种已见节距和两种已见的非零阻塞长度，改变故障出现的音符位置。[因果监督器](../easyembodied/pianobc/feedback.py)只读取公开乐谱时钟及观测到的琴键运动，给学生实际访问的状态重新标注。真实执行的动作全部由学生决定。监督器须先逐条复现训练集 59,184 个原始标签。每个 MLP 从各自验证集选出的权重继续训练，重新初始化优化器。一轮 DAgger 为每个种子增加 39,456 行训练数据，保留原模型。

```bash
"$learn" -B -m easyembodied.pianobc relabel --workers "$jobs" \
  --source "$run/prepared" --base "$run/compact" --out "$run/feedback"
CUDA_VISIBLE_DEVICES="$gpu" "$train" -B -m easyembodied.pianobc postfit \
  --source "$run/prepared" --base "$run/compact" --feedback "$run/feedback" \
  --device "$device" --out "$run/dagger"
```

### 冻结并评估

以下命令包含可选的 DAgger 模型。若跳过了后训练，请从数组中省去 `"$run/dagger"`。两次评测要用完全相同的模型组。

```bash
models=("$run/compact" "$run/act" "$run/dagger")
"$learn" -B -m easyembodied.pianobc evaluate --workers "$jobs" \
  --models "${models[@]}" --source "$run/playing" \
  --split validation --out "$run/validation"
"$learn" -B -m easyembodied.pianobc report --reference "$run/runs" \
  --source "$run/validation" --out "$run/validation-report"
```

查看测试结果前，先确定评测标准，在验证集上结束开发。如果查看测试集后又修改了策略，下一轮需要重新登记独立测试组才能提出新的泛化结论。

```bash
"$learn" -B -m easyembodied.pianobc evaluate --workers "$jobs" \
  --models "${models[@]}" --source "$run/playing" \
  --split test --out "$run/test"
"$learn" -B -m easyembodied.pianobc report --reference "$run/runs" \
  --validation "$run/validation" --source "$run/test" --out "$run/test-report"
"$learn" -B -m unittest -v easyembodied.tests.test_pianobc
```

`frozen.json` 在评测前记录所选检查点、运行代码和实验条件。`open_loop.json` 用专家访问的状态评估开环按键预测。[闭环评测](../easyembodied/pianobc/evaluate.py)时各策略单独重置，自己的动作真正改变后续物理状态。`cases/` 里的每个压缩文件存放 T 条请求和 T + 1 次观测。学习轨迹中的 `scores` 是五个 sigmoid 输出，`source` 表示来源，区分 ACT 队列动作、实时推理以及共同热身。[报告生成器](../easyembodied/pianobc/report.py)核对配对、指令实际被拦下的时刻和琴键起音。建议同时看逐回合 `episodes.csv` 与汇总 `summary.json`。记录中的耗时只覆盖 CPU 策略调用，不含仿真积分及渲染。

## 各种方法学了什么

| 方法 | 输入与决策 |
|---|---|
| 谱面规则 | [按计划时长持续按下](../examples/keys.py)，不读反馈。 |
| 专家 | Studio 观测琴键运动，在评分窗口内重试，超时可跳过。 |
| MLP | 读取当前一帧，两个 64 单元 tanh 隐藏层，输出五位请求。 |
| GRU | 当前及最近共至多 8 帧，64 单元循环层，五个输出。新回合清空记忆。 |
| 仅谱面 GRU | 只用乐谱及时间训练，不读物理运动或上一拍请求。 |
| 关闭物理反馈 GRU | 把完整 GRU 输入中的琴键角度、角速度和手指角度替换成各自训练均值。保留上一拍请求。消融共用完整模型的权重。 |
| ACT | 小型 LeRobot `ACTPolicy` 把谱面作为环境状态，其余 20 维作为机器人观测。编码器和解码器各一层，宽度 48，四个注意力头。关闭视觉与 VAE。每次预测四步，通过原生动作队列执行前两步。把连续动作 L1 损失换成带填充掩码的二元交叉熵。 |
| DAgger-MLP | 使用相同的 MLP 架构，在仿真中对学生访问过的状态重新标注一轮后继续训练。 |

[训练器](../easyembodied/pianobc/fit.py) · [轻量推理](../easyembodied/pianobc/policy.py) · [反馈后训练](../easyembodied/pianobc/postfit.py)

- [32 列观测](training.zh-CN.md)包括谱面时钟、当前与下一音、琴键角度与速度、手指角度和上一拍请求。标准化前将 `(节距, 相位)` 换成 `(相位, 节距 − 相位)`。标准差下限为 10⁻⁶，标准化后截到 ±8。最初 31 步全部松键。历史窗口不会跨越回合边界。
- 模型分别预测五个二元按键意图。每个键的正类权重为训练集中负例数除以正例数。AdamW 训练 32 轮，批大小 1,024，轻量模型学习率 0.004，ACT 为 0.002。DAgger 加训 12 轮，学习率 0.001。各训练种子根据验证集按键微平均 F1 选择轮次及阈值，阈值从 0.05 到 0.95，步长 0.05。如有并列，先选验证集非加权交叉熵更低的，再选阈值更接近 0.5 的。
- 保存 `final` 与 `selected` 检查点、训练日志、输入变换、模型摘要和固定样例。轻量推理只需 NumPy，ACT 使用上游 CPU 环境。不同引擎的分数可能有数值误差。本次 15 个选定检查点在导出后，对各自 32 帧验证样例的二元判断完全一致，最大分数绝对差不超过 0.000211。

## 试验设计

使用 120 首新的原创短句，每段 16 音，按旋律族隔离。分组排除此前试采及默认示例，拒绝整体音程相同和开头六音级差重复的旋律，同时按开头两音隔离三个分区。所有曲子仍共用固定手位，也可能共享短乐节。各分区分别写为原生 LeRobot 数据集。每次仿真使用固定物理种子 0。三个学习种子只控制训练的随机性。

| 分区 | 旋律族 | 专家回合 | 去热身后的行数 |
|---|---:|---:|---:|
| 训练 | 72 | 432 | 59,184 |
| 验证 | 24 | 144 | 19,728 |
| 测试 | 24 | 144 | 19,728 |

三个分区两两核对时，完整记录中每一组对比都找到 4,464 条重复热身帧和 2,304 个匹配的 16 帧窗口。排除共同热身后，**完全相同的行与连续 16 步窗口都为零**。这是 float32 精度下的重复检查，不能证明音乐上的独立性。

验证与测试每个旋律族都经历相同的 22 种条件。每个方法重新运行仿真。主指标先在每个旋律族内对六种主条件和训练种子取平均，再对各族取平均。配对区间使用 5,000 次整族自助重采样，独立单位为旋律族。未见节距、延迟迁移和单次删键均单列为压力测试。

| 组别 | 变动条件 |
|---|---|
| 主试验 | 每音 6 或 10 帧。第四音无阻塞或阻塞 2、6 帧。 |
| 延迟迁移 | 同一批节距，第九音阻塞 1、2、4 帧。2 帧为已见时长。 |
| 未见节距 | 每音 8 或 12 帧，沿用主试验的故障类型。 |
| 单次删键 | 第九音计划起音时或两帧后，在 PD 控制器接收前删掉一条已发出的按键请求。保留原请求。如果这时已经松键，就记录为没有删到。与配对的无删键回合核对干预前的轨迹。 |

沿用 Studio 的 ±80 毫秒评分窗口和 F1 ≥ 0.90 单回合通过标准。即使两边都通过，额外误音也会降低整段得分。起音误差是匹配音符相对计划的绝对时间差，松键误差以琴键实际回到阈值下方与谱面计划结束时刻的差值计算。重入耗时为漏音后最后一次观测到的重新合拍间隔。各项平均值均略去相应的缺失值。

## 留出测试曲上的实测结果

**专家、MLP、GRU、ACT 和 DAgger-MLP 的主试验起音 F1 持平。** 四种学习策略在三个种子下都与专家同为 0.989247。它们比谱面规则多得的分数来自少弹一个迟到的音。以 `test-00-primary-s10-delay6` 为例，C5 应在第 62 帧起音。谱面规则在第 68 帧弹响，已超出计分窗口，随后在第 72 帧又按谱弹了下一个 C5。GRU 放弃了迟到的一击，到第 72 帧才弹。两者都漏了目标音，F1 分别为 0.9375 和 0.9677。主试验相对谱面规则的平均增分 0.005040 全部来自这一种设置，24 个旋律族的增分相同。

下表取自 `test-report/summary.json` 的 `groups`，按实际起音计算 F1。528 个案例各跑 20 路控制器，共 **10,560 个测试回合**，验证集另跑 10,560 回合。每种学习策略或消融方法在每个六条件组中各跑 432 回合，在单次删键组各跑 288 回合。每种固定控制器分别跑 144 和 96 回合。验证与测试使用相同的冻结模型和运行代码。两个分区各自的 144 条主试验专家轨迹均与原示范一致。

| 控制器 | 主试验 | 延迟迁移 | 未见节距 | 单次删键 | 未见节距通过数 |
|---|---:|---:|---:|---:|---:|
| 谱面规则 | 0.984207 | 0.984207 | 0.984207 | 0.984848 | 144/144 |
| 专家 | 0.989247 | 0.989247 | 0.989247 | 0.984848 | 144/144 |
| MLP | 0.989247 | 0.989037 | 0.969882 | 0.991688 | 379/432 |
| GRU | 0.989247 | 0.989028 | 0.987389 | 0.983967 | 432/432 |
| 仅谱面 GRU | 0.984207 | 0.984207 | 0.942696 | 0.984848 | 292/432 |
| 关闭物理反馈 GRU | 0.986631 | 0.985568 | 0.961989 | 0.989462 | 378/432 |
| ACT（`chunk`） | 0.989247 | 0.988687 | 0.986000 | 0.984315 | 432/432 |
| DAgger-MLP | 0.989247 | 0.989247 | 0.989173 | 0.990215 | 432/432 |

主试验仅关闭物理反馈的 GRU 有一个回合未通过（431/432）。关闭反馈后，主试验平均 F1 下降 0.002616，按关闭后减去完整 GRU 计算，配对 95% 区间为 [−0.004396, −0.001182]。单次删键组中，关闭反馈的版本得分反而较高。该组所有控制器每次都命中了第九音，但在起音两帧后删键仍可能导致重复起音。整个测试集有 250 个回合未通过，无跌倒。

### 一轮 DAgger 改变了什么

在 `test-report/episodes.csv` 中按案例 ID 和种子 S 配对 `mlp-S` 与 `dagger-S`。下表按单回合 F1 统计升降，区间固定三个已训练的种子，对 24 个旋律族整族重采样。

| 组别 | 升 / 平 / 降 | 平均 F1 变化 | 配对 95% 区间 |
|---|---:|---:|---:|
| 主试验 | 0 / 432 / 0 | 0.000000 | [0, 0] |
| 延迟迁移 | 3 / 429 / 0 | +0.000210 | [0, +0.000420] |
| 未见节距 | 77 / 355 / 0 | +0.019291 | [+0.015269, +0.023131] |
| 单次删键 | 0 / 274 / 14 | −0.001473 | [−0.002315, −0.000737] |

依次看种子 **17、41、83**，未见节距 F1 从 **0.988799、0.988127、0.932720** 变为 **0.989247、0.989023、0.989247**。新增通过的 53 个回合全部来自种子 83、每音 12 帧的条件。在 `test-17-tempo-s12-delay2` 中，该 MLP 从命中 9 音变为 16 音全中。它在 19,728 帧测试专家状态上的开环按键微平均 F1 前后都是 0.999124。这些专家帧只覆盖主试验节距。

每音 12 帧时，种子 83 的 MLP 在 225 个 D5 的计划起音帧上发出按键请求 **0 次**，全部漏音。后训练模型发出 225 次请求，控制器在计划帧收到 205 次，窗口内实际命中 215 次。剩下 10 次都遇到了 6 帧阻塞。种子 17 和 41 在后训练前已经命中 215/225。这里的计数包含同一批 24 首旋律在不同条件下的重复演奏。

主试验有 11 对回合的请求发生变化，但 432 对实际下发的命令序列全部相同。在 `test-00-drop-s10-drop2` 中，种子 83 的两个模型都在第 112 帧弹响 F5。第 114 帧删键后，后训练模型在第 115 帧又弹了一次 F5，F1 从 1.0000 降到 0.9697。

每个种子新增的 39,456 行中，监督器与学生请求不同的分别有 72、119 和 72 行。后训练还增加了 12 轮训练，改变了数据分布，并用验证集重新选择阈值（种子 83 从 0.95 变为 0.50）。这组对照无法单独估计纠正标签的作用。

### 复现边界

本次轻量模型和 DAgger 在 NVIDIA A800 上训练，使用 PyTorch 2.9.1+cu128 和 NumPy 1.26.4。ACT 训练和所有评测在 CPU 上执行，使用 PyTorch 2.12.1+cpu、NumPy 2.2.6、LeRobot 0.7.1，物理仿真使用 MuJoCo 3.3.7。在各自相同的环境中，复用已准备的数据及保存的反馈重新拟合，15 个选定检查点和 15 个最终检查点的描述文件、权重及验证样例均与原件逐字节一致。默认 CPU 训练可能得到不同策略。要核对这次运行，请保留原检查点、`frozen.json` 和索引对应的轨迹。

在测试集的 1,866,240 个控制帧上，从琴键角度重建起音（≥0.036 弧度按下，≤0.018 弧度松开），与全部 168,008 次起音记录一致。热身后 ACT 实时推理 116,208 次，另执行 114,624 步队列动作。有 8 次实时推理超过 40 毫秒，仿真仍采用了其输出。以上为固定重置条件下同一只仿真手的离线结果，区间只反映旋律族之间的变动。

## 先找一个失败原因，再试一条显式规则

验证案例 `validation-01-tempo-s8-delay0` 的乐谱为 `1300443014204304`，第 64 帧和第 72 帧要重复弹 G5。种子 17 的 GRU 从第 64 帧一直按到第 74 帧。到第二次计划击键前，琴键一直没有回升到松键位置，于是没有第二次起音。谱面规则提前两帧松开，两音都命中。

根据这个失误，单列一种[混合控制器](../easyembodied/pianobc/guard.py)。如果下一音与当前音是同一琴键，且网络到了本格最后一帧仍在请求按下，就把这一个按键位改成零。保留网络原始输出，动作来源记为 `release_guard`。下次 GRU 看到的上一拍请求为实际修改后的命令。这个附加实验由验证集启发，保留原有 20 路对照。

```bash
"$learn" -B -m easyembodied.pianobc.guard --models "$run/compact" \
  --split validation --workers "$jobs" --out "$run/guard-validation"
"$learn" -B -m easyembodied.pianobc.guard --models "$run/compact" \
  --split test --workers "$jobs" --out "$run/guard-test"
```

要在五键任务尝试混合策略，请把 `PIANO_BC_MODEL` 设成完整 GRU 目录，在第一条命令中换用 [`examples/pianobc_guard.py`](../examples/pianobc_guard.py)，并使用新的输出目录。混合实验另外记录模型原始建议和实际覆盖动作。

### 松键守卫整体有效吗？

**验证集与测试集的平均 F1 都下降了。** 守卫实验在六种未见节距条件下，分别重新运行完整 GRU 和带守卫的 GRU，每个分区 432 对，共 864 回合。逐一核对每个分区基线的 86,400 个控制帧，观测、网络输出、请求、下发命令和起音均与主实验 GRU 完全一致。逐回合 F1 和终态也一致。核对时排除了实际运行耗时。

| 汇总文件 | GRU → 加守卫 | 升 / 平 / 降 | 改动次数 / 涉及回合 |
|---|---:|---:|---:|
| `guard-validation/summary.json` | 0.986527 → 0.985768 | 1 / 422 / 9 | 23 / 20 |
| `guard-test/summary.json` | 0.987389 → 0.986585 | 6 / 411 / 15 | 34 / 33 |

测试集平均变化为 −0.000804，配对 95% 区间 [−0.001626, −0.000066]。两边均通过 432/432。34 次覆盖都发生在每音 8 帧的条件下。计入后续反馈，实际下发的命令有 118 帧不同。对比种子 17 的 `test-22-tempo-s8-delay0` 和 `test-22-tempo-s8-delay2`，守卫同样在第 63 帧松键。无阻塞时，第 62 帧的 E5 已经计分，第 64 帧再次起音成为误音。阻塞两帧时，这一操作补回了原本漏掉的第 64 帧 E5。这条探索性规则单列报告。

### 动手对比两段验证乐句

以下例子使用 **CUDA 训练的 GRU 17**，检查点描述文件 SHA-256 为 `768e64bd5b7df98d36825eaed0c49a1a073c5a912bc685c63d549fee7b88547f`。精确复现这两个案例时请保留这套权重。按默认 CPU 配置重新训练属于独立实验。本机另用 CPU 训练的 GRU 17 在这两个乐句的 F1 变化分别是 0.9412 → 0.9143 和 0.9697 → 0.9697。你的运行结果也可能不同。

在 `1300443014204304` 中，守卫在第 71 帧松开 G5，下一次击键能正常起音，F1 从 **0.9677 升到 1.0000**。另一首验证乐句 `3013203302311430` 中，F5 第 86 帧提前起音，已满足第 88 帧的目标。守卫在第 87 帧松开反而使第 88 帧多响一次，F1 从 **1.0000 降到 0.9697**。两种情况仍然都达到单回合通过标准。运行以下命令，在四份报告里对照同一组 GRU 权重的表现。

```bash
export PIANO_BC_MODEL="$run/compact/gru-17/selected"
for phrase in 1300443014204304 3013203302311430; do
  cfg="$run/$phrase.json"
  python3 -B -S - "$phrase" >"$cfg" <<'PY'
import json, sys
with open("examples/piano.json") as f:
    cfg = json.load(f)
cfg["methods"] = ["auto"]
cfg["parameters"].update(melody=sys.argv[1], steps=[8], conditions=["clean"])
print(json.dumps(cfg))
PY
  for policy in pianobc pianobc_guard; do
    "$learn" -B -m easyembodied "$cfg" --policy "examples/$policy.py" \
      --out "$run/$phrase-$policy"
  done
  python3 -B -S tools/compare_runs.py "$run/$phrase-pianobc" "$run/$phrase-pianobc_guard"
done
```

核对 `metrics.clean.B.changed` 中的 `clean-8-0`。同组报告的 `model_sha256` 一致，`policy_sha256` 不同。由于两次都达到了通过标准，`wins` 和 `losses` 两项均为空。再比较 `mean_f1` 和实际多弹或漏掉的音符。
