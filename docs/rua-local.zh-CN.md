# EasyEmbodied Lab · 现场询问本地 Fast-RUA

**作者 ZZH** · [English](rua-local.md) · [实验操作](experiments.zh-CN.md) · [模型指南](model-guide.zh-CN.md)

如果把「沿用旧位置」排在第一项，模型会不会因为它排在前面就选它？[本地推理程序](../easyembodied/rua_local.py)拿同一组 Panda 腕部相机画面和简短的提示词问两遍。一次把「沿用」排在前面，另一次把「复测」排在前面。

程序会把两次答案都返回。意见不同时，返回 `fallback`。是否采纳建议、迟到的答复怎么处理，由调用它的控制器决定。推理程序不能直接移动机械臂，也不需要访问云端 API、仿真器、历史投票或实验结局。

## 本机对照实验

先运行 `python -B -S -m unittest easyembodied.tests.test_rua_local`，仅用标准库检查通信接口。下面的可选实验会实际加载权重。为对比两种处理方式，串行试验结束后启动第二个进程。同一张卡上还有其他任务时，整组实验可能需要几分钟。

将 `EMBODIED_DATA` 导出为指向外部数据根目录的环境变量。`SIM_PY` 指向[安装 Panda](../panda_lab/README.md#中文) 时准备的 Python，`RUA_PY` 指向另一个推理环境的 Python。实测使用 Python 3.12、PyTorch 2.9.1+cu128、Transformers 5.5.4、Accelerate 1.14.0、Safetensors 0.8.0、NumPy 1.26.4 及 Pillow 12.3.0。将 `RUA_MODEL` 指向本地可信的 [Fast-RUA 权重目录](https://huggingface.co/Haodong082399/Fast-RUA-4B-SFT/tree/80e4eac50d9a9a63e3c828af3ab6b6ec41c4d101)，包含 `model.safetensors` 及处理器文件。模型放在 Git 之外。实测权重文件 SHA-256 为 `9df2b14eab3608b60ad6dbdf07471ec4c2b64304561edd988aeeeb713123aab2`。

`RUA_GPU` 填一张支持 BF16 的显卡 UUID 或序号。启动前要求 19 GiB 空闲显存，PyTorch 分配器上限 16 GiB，CUDA 上下文与驱动另占显存。脚本在运行任何分支之前就完成 32 条请求。使用四个已有开发初态，每个初态测静止与移杯两种条件、两个请求时刻、是否提供 JEPA 分数两种输入。提示词只包含请求当时已取得的测量。

```bash
: "${EMBODIED_DATA:?Set a data directory}"
: "${SIM_PY:?Set a Python executable for Panda}"
: "${RUA_PY:?Set a Python executable for Fast-RUA}"
: "${RUA_MODEL:?Set a local checkpoint directory}"
: "${RUA_GPU:?Choose one available CUDA device}"
export EMBODIED_DATA OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
work=$(mktemp -d "$EMBODIED_DATA/rua.XXXXXXXX")
echo "$work"
export HF_HOME="$work/hf" XDG_CACHE_HOME="$work/cache" TMPDIR="$work"
export CUDA_CACHE_PATH="$work/cuda" TRITON_CACHE_DIR="$work/triton"
CUDA_VISIBLE_DEVICES="" "$SIM_PY" -B - > "$work/requests.jsonl" <<'PY'
import json
from easyembodied.rua_local import request
from panda_lab.experiment import configure
from playground.observed import ObservedPanda
from playground.predict import attach
from playground.practice import cup_due

configure()
i = 0
for seed in (0, 1, 440, 447):
    for scene in ("normal", "shift"):
        w = attach(ObservedPanda(scene="home", seed=seed, mode="auto", challenge=scene))
        w.use_prediction = False
        for tick in (60, 72):
            while w.frame < tick:
                assert not w.terminal
                w.advance()
            assert len(w.raw_recent) >= 19 and cup_due(w) == (tick == 72)
            views = [w.first_view, w.optic]
            for peak in (max(list(w.raw_recent)[-19:]), None):
                i += 1
                obs = dict(robot="panda", ratio=peak, size=views[0]["size"],
                           estimated_mm=[1000 * float(x) for x in w.est],
                           wrist_age=[tick - v["capture_tick"] for v in views],
                           wrist_rgb332=[v["rgb"] for v in views])
                print(json.dumps(request(str(i), obs, lead_ticks=72-tick)))
PY
CUDA_VISIBLE_DEVICES="$RUA_GPU" "$RUA_PY" -Bu -m easyembodied.rua_local \
  --model "$RUA_MODEL" --warmup 2 < "$work/requests.jsonl" > "$work/serial.jsonl"
CUDA_VISIBLE_DEVICES="$RUA_GPU" "$RUA_PY" -Bu -m easyembodied.rua_local \
  --model "$RUA_MODEL" --warmup 2 --batch < "$work/requests.jsonl" > "$work/batch.jsonl"
```

## 如何读懂一次建议

`request(id, obs, lead_ticks=0)` 接受 [Cup 观测](../easyembodied/panda.py)或其字典。它发送两张以 base64 编码的 47 × 47 腕部 RGB332 分割图、从采集时刻算起的图龄，以及四舍五入到 0.1 mm 的历史位置估计。可选的 JEPA 标量取最近 19 个已到期预测的原始误差阈值比峰值。[提示词](../playground/cup_infer.py)保留三位小数，超过六倍仍会显示。传入空值就移除该标量。这里对比的是**模型能看到的信息**。脚本中隐藏标量的对照仍在本地计算了预测。

固定提示词采用 `protect_progress` 规划，没有现场请求 Flash。`lead_ticks` 为正时，提示词明确手臂正在接近目标。`shift-447` 第 60 帧的两张腕图分别已有 39 和 15 帧，峰值为 13.1545。第 72 帧时两图分别已有 51 和 27 帧，峰值为 17.5225。提前询问时不能把后一组观测带入输入。

进程通过 UTF-8 JSON Lines 收发，每行一个对象，关闭标准输入后退出。接入控制器时保持进程常驻，先读到 `ready` 再发送请求。收到 `busy` 或 `unavailable` 表示启动失败。请将标准输出与标准错误分开。读完最后一条答复后关闭标准输入，并等待进程退出。等待需要设置上限，必要时停止卡住的进程。

- 每次使用唯一的可打印 ASCII `id`，长度 1 到 128。`evidence` 仅使用 `request` 生成的字段。ID 返回给调用方，模型看不到。输入每行含换行符最多 16 KiB。额外字段、图像损坏、JSON 键重复、无效数值或图龄将返回 `status=invalid`。模型执行失败会返回 `failed` 并停止进程。
- 调用方只接收 `ok` 答复，还要核对请求仍在等待、输入摘要与预期模型哈希均相符。丢弃旧回合、旧分支和已超过截止时间的答复。进程按接收顺序推理，是否接纳请求、如何设置截止时间由调用方决定。
- `runs` 保存两票。每个 `scores` 是两个候选字母之间的 softmax 分数。`mass` 是模型在全词表上分给这两个字母的概率之和。两个指标都不能当成抓取成功率。沿用原有平票规则，两字母分数相同时选该顺序的首项。`tool` 为共同选择或 `fallback`，进程自身不执行回退动作。
- `ms` 包含从提示词准备到 GPU 同步结束的整组时延。串行每票有独立 `ms`。指定 `--batch` 时，两票共享一次前向计算，各自的 `ms` 为空。`load_ms` 与 `warmup_ms` 独立计时。`peak_mib` 与 `peak_reserved_mib` 是 PyTorch 报告的进程生命周期峰值。核对截止时间还需在调用方计时，包含排队、传输与调度。

在同一终端核对上述两个文件。

```bash
python3 -B -S - "$work" <<'PY'
from pathlib import Path
import json, sys, statistics
from easyembodied.rua_local import digest

def rows(name):
    p = Path(sys.argv[1]) / (name + ".jsonl")
    return [json.loads(line) for line in p.read_bytes().splitlines()]

inputs = rows("requests")
modes = []
for mode in ("serial", "batch"):
    ready, *answers = rows(mode)
    assert ready["status"] == "ready" and len(inputs) == len(answers) == 32
    for q, a in zip(inputs, answers):
        assert a["status"] == "ok" and a["id"] == q["id"]
        assert a["digest"] == digest(q["evidence"])
        assert a["model_sha256"] == ready["model_sha256"]
        assert a["tool"] == (a["normal"] if a["normal"] == a["reverse"] else "fallback")
    print(mode, ready["model_sha256"], statistics.median(a["ms"] for a in answers))
    modes.append(answers)
for a, b in zip(*modes):
    assert a["model_sha256"] == b["model_sha256"]
    assert [v["prompt_sha"] for v in a["runs"]] == [v["prompt_sha"] for v in b["runs"]]
print("Different decisions", sum(a["tool"] != b["tool"] for a, b in zip(*modes)))
PY
```

## 开发样例实测

在一张共享的 NVIDIA A800 80GB PCIe 上，分别用两种方式执行脚本中的 32 条请求。同一初态下，静止和移杯的早期腕图往往一样。隐藏峰值后部分输入重复，每种方式共 **24 份不同输入，4 个独立初态**。保留重复调用用于计时。此次只采集建议，无法据此推断抓取成功率。

| 执行方式 | 双序中位时延 | 双序 P95 | 沿用 | 复测 | 分歧回退 |
|---|---:|---:|---:|---:|---:|
| 串行 | 4795.18 ms | 5388.43 ms | 26 | 0 | 6 |
| 同批 | 4885.83 ms | 5818.62 ms | 25 | 0 | 7 |

两种方式均用合成图完成两次预热。表内时延不含启动和传输。串行单票中位时延为 2397.26 毫秒。显存峰值分配为 10488.75 MiB。Transformers 报告高性能线性注意力实现不可用，回退到 PyTorch，并提示轴向旋转位置编码的校验函数缺失。延迟受硬件、计算内核及其他负载影响。

**改变批量可能改变建议。** 两种方式得到相同的提示词摘要，但 64 张票中有 3 张首选不同，32 组双序建议中有 3 组结果改变。单票条件分数的最大绝对变化为 0.03121。例如第 7 条请求（`shift-0`，第 72 帧）在反序菜单中，串行时沿用得分 0.53121。同批时变成 0.5 平票，首项为复测，两票因此意见相反。三次共识变化都涉及平票。请随实验记录批处理方式和计算精度。默认采用串行。

25 Hz 下提前 12 帧只有 480 毫秒可用。两种方式下的提前请求均未能在这个时间内完成双序投票。如要等待迟到的答复，需单列允许等待的评测协议。引用历史投票与现场 GPU 推理的代价应分开记录。
