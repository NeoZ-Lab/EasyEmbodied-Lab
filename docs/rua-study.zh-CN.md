# EasyEmbodied Lab · Fast-RUA 会再看一眼杯子吗？

**作者 ZZH** · [English](rua-study.md) · [本地模型进程](../easyembodied/rua_local.py) · [Panda 环境](../panda_lab/requirements.txt)

Panda 张开夹爪，正准备往下抓。腕部相机拍的两张照片已经有点旧了，杯子的位置也是那时测的。你会让它再看一眼吗？

这个[独立实验](../easyembodied/rua_study/)让同一个本地模型做四次对照，每次给它的信息略有不同。每组都把选项换个顺序再问一遍。先看两次回答，再看控制器什么时候会改用旧位置。最后对比两种动作各自跑完仿真的结果。

这里不用调度器、训练好的选择器、云服务或 API 密钥。

## 先自己作答

打开导出的课堂页面，选一种输入，看看两张图分别是多久前拍的。选「沿用」或「复测」，再看模型双序投票和两条分支各自的结局。保持快照不变，切换输入，观察模型的选择是否变化。点「下一题」重新隐藏答案。语言按钮和 `?lang=zh` 或 `?lang=en` 都能离线使用。页面回放已保存的证据，答案也嵌在文件里，适合教学，无法防止提前查阅。

采集完成后也可在命令行做文字题。第一条只显示决策时已有的信号，第二条需要先完成模型投票。

```bash
python3 -B -S -m easyembodied.rua_study case --out "$study" --index 2
python3 -B -S -m easyembodied.rua_study case --out "$study" --index 2 --reveal
```

## 复现实验

分别准备 [CPU 仿真](../panda_lab/requirements.txt)与[本地推理](../easyembodied/rua_study/requirements-inference.txt)环境、本地可信的 Fast-RUA-4B-SFT 权重及一张空闲的 BF16 显卡。从仓库根目录执行。进程启动时要求 19 GiB 可用显存，PyTorch 分配器上限为 16 GiB，驱动与上下文另占显存。要求权重文件的 SHA-256 为 `9df2b14eab3608b60ad6dbdf07471ec4c2b64304561edd988aeeeb713123aab2`。

源码包包含 ZZH 用仿真训练的 CPU 状态预测器和阈值。机器人 XML、67 个网格、许可文件及第三方模型请放在仓库外。此次使用 CPython 3.12.3 和 [Fast-RUA-4B-SFT 版本 80e4eac](https://huggingface.co/Haodong082399/Fast-RUA-4B-SFT/tree/80e4eac50d9a9a63e3c828af3ab6b6ec41c4d101)。离线导入时，将 `EMBODIED_DATA` 指向外部数据目录，将 `PANDA_DIR` 指向本地的 [Menagerie Panda](https://github.com/google-deepmind/mujoco_menagerie/tree/fb36886b3023db08c198264e1e9956ab202c3e3b/franka_emika_panda) 目录，内含 `panda.xml`、`LICENSE` 与 `assets/`。导入器会校验[文件哈希](../panda_lab/data/menagerie.json)。已有经核验的安装可以跳过此步。

```bash
export EMBODIED_DATA
python3 -B -S -c 'from pathlib import Path; from panda_lab.assets import install; import sys; install(Path(sys.argv[1]))' "${PANDA_DIR:?Set the local Panda directory}"
```

```bash
: "${EMBODIED_DATA:?Set the external data directory}"
: "${SIM_PY:?Set the Panda Python executable}"
: "${RUA_PY:?Set the inference Python executable}"
: "${RUA_MODEL:?Set the local checkpoint directory}"
: "${RUA_GPU:?Choose one free BF16 GPU}"
export EMBODIED_DATA OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
work=$(mktemp -d "$EMBODIED_DATA/rua-study.XXXXXXXX")
study="$work/run"
echo "$study"
export HF_HOME="$work/hf" XDG_CACHE_HOME="$work/cache" TMPDIR="$work"
export CUDA_CACHE_PATH="$work/cuda" TRITON_CACHE_DIR="$work/triton" HF_HUB_OFFLINE=1
python3 -B -S -m unittest easyembodied.tests.test_rua_study
python3 -B -S -m easyembodied.rua_study register --out "$study" --layouts 12
CUDA_VISIBLE_DEVICES="" "$SIM_PY" -B -m easyembodied.rua_study collect --out "$study" --workers 5
CUDA_VISIBLE_DEVICES="$RUA_GPU" "$RUA_PY" -Bu -m easyembodied.rua_study infer --out "$study" --model "$RUA_MODEL"
python3 -B -S -m easyembodied.rua_study score --out "$study"
python3 -B -S -m easyembodied.rua_study verify --out "$study"
python3 -B -S -m easyembodied.rua_study lesson --out "$study" --html "$work/lesson.html"
```

只想检查流程可以选 `--layouts 1`。这会用到正式面板的首个布局，应单独保存。每轮实验都使用新目录，结果不完整时拒绝计分。仅需标准库的步骤使用 Python 3.10 或更新版本。

### 预登记的比较方法

- 使用 8000–8011 共 12 个布局，各施加 0、0.7、1.06 N 的托盘推力。相同布局的所有推力条件归为一组。在第 72 帧、任何分支执行前固定四组输入的哈希。[已有采集器](../easyembodied/intervention/collect.py)为两个动作恢复相同的积分状态与控制器偏置，各自模拟至终局。任务成功还要求放好杯子、关上门。
- 提示词共用固定的 `protect_progress` 方案、两张 47 × 47 腕图、采集图龄和精确到 0.1 mm 的历史估计。只改额外信息。模型看不到布局、真实外力、杯子的绝对真值或分支评分。即便隐藏预测，CPU 监测器仍在共同历史上运行一次。
- 先把「沿用」排在第一位问一次，再把「复测」排在第一位问一次。原始票打平时按首字母计。必须两轮均无平票且动作一致才采纳，否则回退到「沿用」。另把单独采用每一顺序、以及保留原始平票规则的结果列为敏感性分析。两个候选字母间的 softmax 只体现相对偏好，无法当成任务成功概率。
- 主比较为从隐藏预测改为显示完整 JEPA 峰值后的成功率变化。以整个布局为单位，使用种子 773 对布局均值重采样 4,000 次。另对比截断峰值、表面位移、两个固定动作、8 mm 位移阈值和 1.0 倍原始 JEPA 阈值。保留动作变化、挽回、误伤、多余复测和[物理效用](../easyembodied/intervention/study.py)。效用未计入 GPU 等待。成功次数相同，耗时及额外复测也可能不同。

| 条件 | 在共同观测上添加的信息 |
|---|---|
| 隐藏预测 | 无近期运动信息 |
| 截断峰值 | 最近 19 个到期 JEPA 预测的误差与阈值比峰值，最高记为 6，显示三位小数 |
| 完整峰值 | 同一峰值不设上限，显示三位小数 |
| 表面位移 | 固定深度相机看到的杯子表面中心从第 54 到 72 帧的水平位移，精确到 0.1 mm。可见区域变化也会引起位移。隐藏 JEPA。 |

截断组只还原历史上限，与其他三组同样采用真实采集图龄。旧记录中的数值 6 无法反推出完整峰值，需要从原始监测器重新取得。

### 核对证据

`manifest.json` 在采样前记录设计和源文件哈希。`physics.jsonl` 保存决策时已有的 19 帧观测、JEPA 残差、快照哈希和两个物理分支。推理进程只需预登记文件、`collection.json`、`requests.jsonl` 和本地权重，不打开物理分支文件。请求按摘要排序。图像、图龄、目标和最终显示的信号均相同时，复用一对票。`votes.jsonl` 首行是启动信息，其余每行保存两轮原始分数、两个候选字母在全词表中的总概率、提示哈希、选中动作与耗时。

`replay.jsonl` 将每例的各输入条件与相应输入摘要、实测结局关联。`summary.json` 区分逻辑使用次数和不同输入，记录包括各档推力在内的全部比较。`card.json` 为双语表格。`hashes.json` 覆盖输入与报告。哈希可用于和可信副本比对，无法证明实验发生的时间。

标准库核验会重新检查输入投影、传感窗口、成对初态、原始票胜者、回退和评分。另可选用以下两项 CPU 检查，分别复跑原生 Panda 分支和重建本地处理器生成的提示词。各用对应的 Python 环境。

```bash
CUDA_VISIBLE_DEVICES="" "$SIM_PY" -B -m easyembodied.rua_study verify --out "$study" --physics
CUDA_VISIBLE_DEVICES="" "$RUA_PY" -B -m easyembodied.rua_study verify --out "$study" --model "$RUA_MODEL"
```

第一项复跑原控制器，决策后保持监测器运行，核对决策观测、目标、成败、用时及最终积分状态哈希。第二项核对本地权重和处理器文件哈希，重建每个请求的两种选项顺序，连同腕图核查是否去重。此步不做模型前向计算。

### 一个布局的三个问题

预登记中的首个布局可以说明为何要区分漏掉复测与后续恢复较慢。命令行第 1–3 题共用两张腕图，分别在决策前 54 帧和 27 帧采集。各档推力产生各自的快照，同一快照下再分别执行两个动作。固定深度相机提供另一个视角。

| 推力 | 完整峰值 | 表面位移 | 第 72 帧沿用 | 第 72 帧复测 |
|---|---:|---:|---|---|
| 0 N | 0.429 倍 | 0.0 mm | 17.44 秒成功 | 17.44 秒成功 |
| 0.7 N | 9.233 倍 | 13.5 mm | 5.44 秒时杯子倾倒或掉落 | 17.44 秒成功 |
| 1.06 N | 9.600 倍 | 32.5 mm | 后续复测，23.76 秒成功 | 17.44 秒成功 |

两例扰动在截断后均显示 6.000 倍。推力更大的那一例仍能恢复。0 N 时两条分支的终态相同，额外复测要扣 0.025 的测量成本。36 条沿用分支中有 7 条后来又触发了复测。决策次数只统计第 72 帧，回放和课堂还列出后续或总复测次数。

本次先按同一方案在布局 8000 检查采集流程，3 处观测和 6 个终态均与正式面板对应记录一致。统计只纳入 12 个布局的正式面板。另用未经计时改动的原生 Panda 控制器复跑，36 处决策观测和 72 条分支的终态、动作目标、用时及成败全部一致。

## 实测结果

**输入改变了原始票，最终动作却一次也没变。** 每行对应 36 次决策。「复测在后」和「复测在前」分别统计两种菜单顺序里选择复测的原始票数。最后一列只回放复测在前的那一轮，保留平票取首项规则。

| 输入 | 复测在后 | 复测在前 | 同票 | 含平票 | 回退 | 严格双序成功 | 只取复测在前时成功 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 隐藏预测 | 0 | 0 | 36 | 0 | 0 | 24 | 24 |
| 截断峰值 | 0 | 27 | 9 | 5 | 27 | 24 | 34 |
| 完整峰值 | 0 | 24 | 12 | 6 | 24 | 24 | 32 |
| 表面位移 | 0 | 22 | 14 | 2 | 22 | 24 | 34 |

所有严格双序策略都没有立即复测。与沿用相比，挽回和新增失败均为零。8 mm 和 1 倍阈值两个规则都复测 24 次、成功 36 次。相比这两个规则，各严格双序策略均错过 12 个本可挽回的案例。每次都复测也成功 36 次。主比较差值为零个百分点，按布局重采样的区间为 [0, 0]，反映了这 12 个布局上的动作完全相同，不能据此断定其他场景也等效。

在第 2 题，完整峰值使复测分数分别达到 0.2451、0.5312。两轮分歧，回退沿用，最终杯子倾倒或掉落。第 1 题无推力，即便峰值只有 0.429 倍也出现分歧，此时同一回退省去一次额外测量。截断遮住了 24 个峰值。恢复完整峰值后，有 3 例反序票从平票变为更偏好沿用。单序列显示了选项排列带来的影响。看完结果才挑表现更好的顺序会给比较引入偏差。

144 次逻辑使用对应 96 个不同输入、192 次串行实测前向。另有 4 次合成输入预热前向。共享 NVIDIA A800 80GB PCIe 以 BF16 运行，双序中位和 p95 耗时分别为 5,065.08、7,222.42 毫秒，96 个请求全部超过 40 毫秒的单帧时间。单票耗时中位数为 2,529.07 毫秒。PyTorch 峰值分配 10,488.75 MiB，峰值保留 10,534 MiB。线性注意力使用 PyTorch 回退实现，环境还提示缺少轴向旋转位置编码设置的校验函数。计时包含提示处理和推理同步，排除加载、预热及传输。结果是保存的选择与物理分支的离线匹配，未实时驱动机械臂，也没有真机实验。

## 可移植文件

以下命令生成两个可重复打包的 ZIP 文件。将二者解压到同一个新目录，离线打开 `lesson.html`，或执行 `python3 -B -S -m easyembodied.rua_study verify --out run`。凭据目录包含全部输入与原始票。重新运行模型和仿真仍需上述外部依赖。

```bash
python3 -B -S -m easyembodied.rua_study.bundle "$work/rua-study-source.zip"
python3 -B -S -m easyembodied.rua_study.bundle "$work/rua-study-evidence.zip" --evidence "$study"
```
