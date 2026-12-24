# Panda · 四帧画面能预判何时需要复测杯位吗？

**作者 ZZH** · [English](jepa-study.md) · [实验代码](../easyembodied/jepa_study/) · [启动脚本](../tools/jepa_study.sh)

Panda 测完杯子的位置后，托盘可能还会动。俯视相机拍了四帧彩色画面，最后一帧距离机械臂做决定还有 **480 毫秒**。只看这四帧，能不能判断照旧位置抓会不会让任务失败？

我们固定 V-JEPA 2.1 的权重，用它从画面中提取特征，再训练一个小模型来判断风险。

同样的 384 个 MuJoCo 场景，给模型看四帧，机器人完成了 **362** 局。把最后一帧重复四次，只完成 **327** 局。可见早先的画面有用。不过，直接用像素做预测的简单方法完成了 **374** 局，主指标也没有显示 V-JEPA 有明确优势。

实验可以单独运行，不需要调度器、语言模型、历史投票或 State-JEPA 监控器。

## 先试一题

打开完整实验目录中的 `index.html`。先选**沿用旧杯位**或**复测杯位**，再看两条真实仿真分支的结果。切换**末帧重复四次**、**倒序**或**看到分叉时刻**，可以检查对应模型实际用过的画面。**标出变化**只改变显示。预测下方可直接找漏报、多余复测、动作相同、任一模型单独胜出的例子，也可以在同一布局切换推力。

单文件页面收录全部 384 个留出场景及失误。页面不联网，不在浏览器运行物理仿真和模型。加 `?lang=zh` 或在页首切换语言。题目顺序的打乱独立于结果。每例保存七个时刻的画面，各组输入共享这些记录。

## 核验或重跑

已有运行记录时，在源码根目录用 Python 3.12 和 NumPy 2.2.6 核验。将 `run` 指向包含 `summary.json` 的绝对路径。这一步只需 CPU，无需模型和机器人资产。

```bash
python -B -m easyembodied.jepa_study --out "$run" verify
python -B -m easyembodied.jepa_study.page --out "$run" --verify
```

重新运行时，将 `EMBODIED_DATA` 设为数据盘绝对路径。准备可信的本地 [V-JEPA 对应版本源码](https://github.com/facebookresearch/vjepa2/tree/204698b45b3712590f06245fbfba32d3be539812) 和 ViT-g/384 目标编码器。启动脚本不下载文件、不请求 API、不修改既有环境。

| 输入 | 相对 `$EMBODIED_DATA` 的参考位置 | 覆盖变量 |
|---|---|---|
| 仿真环境 | `playground/venv/bin/python`，安装 [MuJoCo 3.3.7 和 NumPy 2.2.6](../panda_lab/requirements.txt) | `JEPA_SIM_PYTHON` |
| GPU 环境 | `inference-venv/bin/python`，PyTorch 2.9.1+cu128、torchvision 0.24.1+cu128、NumPy 1.26.4、Pillow 12.3.0、timm 1.0.22、einops 0.8.1、safetensors 0.8.0 | `JEPA_GPU_PYTHON` |
| 编码器源码 | `deps/vjepa2`，由 GPU 进程导入 | `JEPA_SOURCE` |
| 权重 | `models/vjepa2_1_vitg_384.safetensors` | `JEPA_CHECKPOINT` |
| Panda 资产 | `playground/deps/menagerie/panda`，对照[固定文件清单](../panda_lab/data/menagerie.json) | 导入前设置 `EMBODIED_DATA` |

如需导入本地 [Panda 模型](https://github.com/google-deepmind/mujoco_menagerie/tree/fb36886b3023db08c198264e1e9956ab202c3e3b/franka_emika_panda)，令 `PANDA_DIR` 指向含 `panda.xml`、`LICENSE` 和 `assets/` 的目录。只有原始可信 [ViT-g/384 权重](https://dl.fbaipublicfiles.com/vjepa2/vjepa2_1_vitg_384.pt) 时，再执行第二条 Python 命令提取 `target_encoder`。本次实测直接使用已校验的 safetensors。可选转换器通过了合成权重测试，输出必须匹配 [design.py](../easyembodied/jepa_study/design.py) 内的固定 SHA-256。

```bash
sim="${JEPA_SIM_PYTHON:-$EMBODIED_DATA/playground/venv/bin/python}"
gpu="${JEPA_GPU_PYTHON:-$EMBODIED_DATA/inference-venv/bin/python}"
"$sim" -B -c 'from pathlib import Path; import sys; from panda_lab.assets import install; install(Path(sys.argv[1]))' "$PANDA_DIR"
CUDA_VISIBLE_DEVICES='' "$gpu" -B -m easyembodied.jepa_study.convert "$LOCAL_PT" \
    "$EMBODIED_DATA/models/vjepa2_1_vitg_384.safetensors"
```

选择一块支持 BF16 且空闲至少 8 GiB 的 CUDA 设备。PyTorch 分配器上限为 7 GiB。默认四个 CPU 工作者，实测用了八个。实验写到新目录，避免覆盖既有证据。

```bash
export CUDA_VISIBLE_DEVICES="$GPU_UUID"
export JEPA_WORKERS=8
run="$(mktemp -d "$EMBODIED_DATA/cup-video.XXXXXXXX")/run"
bash tools/jepa_study.sh run "$run"
bash tools/jepa_study.sh verify "$run"
"$sim" -B -m unittest -v easyembodied.tests.test_jepa_study
```

## 实验测量什么

[采集器](../easyembodied/jepa_study/collect.py) 按 25 Hz 运行[原生 Panda 工位](../playground/arm.py)。新增的固定针孔相机通过射线读取场景颜色，屏蔽机械臂与隐藏的接触外壳，得到 144 × 144 RGB 画面，可见白色杯沿、绿色杯身和托盘边缘。它与腕部复测是两个不同的传感器。深度对照使用另一台有标定的合成分割和深度相机。探针不读取场景编号、推力、杯子真实位姿或未来结果。

| 划分 | 重置种子，含端点 | 推力幅值，单位牛顿 | 场景数 |
|---|---|---|---:|
| 训练 | 7010–7089 | 0、0.55、0.64、0.70、0.75、0.86、1.06 | 560 |
| 验证 | 7100–7123 | 同上七种 | 168 |
| 测试 | 7200–7247 | 0、0.58、0.665、0.69、0.72、0.78、0.94、1.06 | 384 |

先导布局 7000 和 7001 不计入上述三组。相同布局的所有推力条件留在同一组。实验前在本地登记划分、相机、输入时间、选模规则和主指标，核对组间无重复初态或完全相同的提前四帧。1,112 个配对起点共运行 2,224 条物理分支。首次采集测试集时不生成标签。全部分数和选择保存后，逐例重跑前缀并比对画面、传感器和状态哈希，再从第 72 帧运行两个[物理分支](../panda_lab/experiment.py)。

预测目标是 `reuse` 沿用旧杯位时**整段任务是否失败**，包括放杯、关门和撤手检查。分数达到 0.5 就选 `inspect` 复测，后续重试交给相同控制器。Brier 为预测分数和二元失败标记之间的均方误差，越低越好。即使误判，多做一次复测仍可能完成任务。

- **四帧视频**取第 51、54、57、60 帧。[冻结编码器](../easyembodied/jepa_study/encoder.py) 读取双三次缩放到 384 × 384 并按 ImageNet 通道统计量归一化的四帧。两个时间段各含 576 个 1,408 维空间标记，分别求均值后拼为 2,816 维。适配器在旋转位置编码后保留 BF16。
- **重复末帧**把第 60 帧重复四次并重训探针。**倒序**按 60、57、54、51 排列，沿用原四帧探针。**晚看**用 51、58、65、72 帧重训，选择前不再有推理时间。
- **像素**将相同的提前四帧按 8 × 8 分块求均值，得到 3,888 维特征。**变化幅度**分别求三对相邻帧和首尾帧的 RGB 绝对变化均值。**深度**只用可见杯面质心的平面位移，单位毫米。
- [GPU 岭回归探针](../easyembodied/jepa_study/probe.py) 用训练集均值居中，缩放至每行范数平方的均值为 1。截距不正则化，分数限制在 [0, 1]。每组从 0.0001 到 100 的七档正则强度中选择验证 Brier 最低者，同分取更强正则。测试集不调阈值。

## 留出结果

| 方法 | Brier ↓ | 预测正确 | 任务成功 | 复测 | 挽回失败 |
|---|---:|---:|---:|---:|---:|
| 四帧视频 | 0.07125 | 347 | 362 | 184 | 169 |
| 像素 | 0.06641 | 359 | 374 | 196 | 181 |
| 变化幅度 | 0.08091 | 350 | 360 | 177 | 167 |
| 深度 | 0.23875 | 242 | 287 | 139 | 94 |
| 训练集失败率 | 0.25782 | 193 | 193 | 0 | 0 |
| 重复末帧 | 0.16895 | 305 | 327 | 156 | 134 |
| 倒序 | 0.23345 | 259 | 327 | 202 | 134 |
| 晚看 | 0.04582 | 370 | 380 | 197 | 187 |
| 始终沿用 | — | — | 193 | 0 | 0 |
| 始终复测 | — | — | 384 | 384 | 191 |

**主指标**为四帧视频减像素的 Brier 差，结果 +0.00484，配对 95% 区间 [−0.00422, +0.01466]。固定拟合好的探针，按整个布局做 4,000 次自助重采样。其余比较用于描述现象。两种方法有 342 次动作相同。改动的 42 次里，视频多成功 8 次、少成功 20 次，另 14 次结局相同。视频成功率差为 −3.13 个百分点 [−5.73, −0.52]。

42 次动作差异全部来自六种新推力对应的 288 例。视频完成 266 次，像素 278 次。布局 7200、0.78 牛下，视频给 0.27325，沿用旧杯位后在 5.44 秒失败。像素给 0.51822，复测后在 17.44 秒成功。布局 7202、0.94 牛下，视频给 0.55894，复测挽回任务，像素给 0.47734，错过复测。单看推力大小也容易误判，0.94 牛下沿用成功 0/48 次，1.06 牛下却成功 34/48 次。

四帧视频相比重复末帧降低了 0.09770 的 Brier，区间 [0.08414, 0.11123]。倒序也使预测变差，但倒序改变了输入分布。结果反映单一合成工位中的片段敏感性，不能证明模型掌握物理因果、能迁移到真实相机或优于始终复测。托盘本身也能提示位移。本次复测全部成功，因此缺少复测造成伤害的例子。

## 证据和独立打包

单块 A800 以批量 8 运行冻结的 1,013,267,968 参数编码器，共编码 3,720 个片段。PyTorch 分配峰值 2,424 MiB，预留峰值 2,854 MiB。另测单片段首次调用 519 毫秒，预热后的 20 次调用中位数 122.9 毫秒，p95 为 127.3 毫秒。共享设备墙钟时间包括缩放、传输和池化，不计渲染、模型加载、探针选模或机器人控制。没有施加实时截止要求。本实验只训练监督线性探针。

`protocol.json`、`freeze.json`、`predictions.json` 和 `outcomes.json` 依次记录方案、选模、预测与结局。`summary.json` 含逐推力结果，`card.json` 提供双语表格。[CPU 核验](../easyembodied/jepa_study/audit.py) 检查传感器对应关系，从已存数据重算对照特征、42 组岭回归候选、预测、动作和汇总统计。核验不会重跑 GPU 主干或物理仿真，也不提供外部时间戳。

以下两条命令将源码与已核验实验分别打包。源码包只收录显式清单中的文件。证据包含仿真观测、表征、训练出的探针和离线页面。两者均不包含第三方检查点、网格和环境。对外分发前，请核对相关资产和模型条款。

```bash
work="$(mktemp -d "$EMBODIED_DATA/cup-archives.XXXXXXXX")"
python -B -m easyembodied.jepa_study.bundle "$work/jepa-study-source.zip"
"$sim" -B -m easyembodied.jepa_study.bundle "$work/jepa-study-evidence.zip" --evidence "$run"
```
