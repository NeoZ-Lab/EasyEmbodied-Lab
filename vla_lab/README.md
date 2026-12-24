# EasyEmbodied Lab · VLA decisions and intervention budgets

**From simulation basics to frontier research** · Author ZZH · [中文](#中文)

When a vision-language-action policy loses its grasp, does a recovery action help? Inspect recorded π₀.₅-JEPA decisions, monitor recommendations and Fast-RUA choices from three LIBERO Spatial development tasks. Change the budget and see which episodes gain or lose a success. No GPU, model download, simulator, account or network connection is required.

**Follow one decision first.** Open [monitor.html](monitor.html) locally to inspect the patch errors, trigger time, menu votes and handback in [nine separate task 5 comparisons](../docs/libero.md#what-the-monitor-actually-did). Run `python tools/build_monitor.py --check` from the repository root to verify the [106 checks](monitor/measurements.json) against the [pair table](../docs/libero-task5.csv) and generated page. This recording is independent of the development study below.

## Start here

Double-click [analysis.html](analysis.html) in your local copy. A fresh browser opens in English. The language switch remembers your choice. Or run the following commands from the repository root with Python 3.9 or newer. The verifier uses only the standard library.

```bash
python vla_lab/check.py
python vla_lab/check.py --policy P3 --per100 10 --charge-all
python vla_lab/check.py --policy guard --per100 25 --shuffle 8
```

Every command verifies **143 ledgers**, 13 policies under 11 budget settings, before printing the requested schedule. It checks all 10,296 episode entries, recomputes descriptive intervals from 4,096 grouped resamples, replays 128 shuffled orders and checks a separate G1 experiment. If a file hash differs, restore a matching copy of the whole folder before interpreting the results.

## Three checks to try

1. **Budget and harm** opens on P3 at 10 units per 100 episodes. In the original order, 48 interventions are requested and six accepted. There are 45 successes. Select **Bill readouts** to include four extra observations per P3 intervention. One intervention fits and 49 episodes succeed. Select **Unlimited** for the full comparison. Use **Shuffle** to see how order matters under a cap.
2. **Grasp feedback** shows the same 72 episodes. Select cell 01 (`d01`). At step 70 the monitor recommends recovery. A 20-step regrasp ends at 90, then the controller closes for five steps. At 95, P2 and P3 both choose to close again. Reversing the same candidate menu selects a retry that succeeds at 154. The original order fails by 220. Across the 48 eligible decisions, adding prediction error alone changes zero actions. Reversing the menu changes 32.
3. **G1 gripper** covers a separate experiment. At frame 546 the controller can lift, hold or realign. Both the guarded combination and geometry alone succeed in 60 of 60 cases. These are five conditions on each of 12 physical starts. The reported action delay excludes inference latency.

## Which episodes qualify?

Tasks 3, 5 and 8 each have eight starting states, each tested without a disturbance and with an 8-step or 15-step gripper release. The first decision window follows the experiment schedule. A monitor recommendation and an eligible recovery action are different requirements.

- The [monitor](../libero_lab/monitor.py) records `R` for recovery in 39 of 72 cases. The [first action rule](../playground/development.py) permits a regrasp in 48. The **Alerts only** policy requires both conditions, leaving 38 interventions without a budget cap. The remaining episodes continue with C.
- The [later check](../playground/late_policy.py) uses a separate rule on the original baseline. After detecting a widening gap despite a close command, it waits 30 steps. It triggers if the last ten commands all requested opening and the measured gap exceeds 67 mm. The 20 triggers reuse the same episodes.
- P0 uses the old observation. P1 updates robot state, P2 adds fresh images and P3 adds prediction error. The `guard` policy keeps the five-step closing probe on disagreement. Learned gates use frozen predictions from other tasks. The workbook uses saved monitor flags and model scores. It does not reconstruct the sensor stream or rerun inference.

| Uncapped policy | Successes out of 72 | Rescued vs C | Harmed vs C | Net |
|---|---:|---:|---:|---:|
| C, continue the VLA | 49 | 0 | 0 | 0 |
| P3, all eligible cases | 38 | 6 | 17 | −11 |
| `alarm`, only eligible R cases | 43 | 6 | 12 | −6 |
| `guard`, require agreement | 43 | 7 | 13 | −6 |

A rescue changes a baseline failure to success. Harm changes a baseline success to failure. P3’s descriptive 95% interval for the success-rate difference is −33.333 to +2.778 percentage points. The resamples draw tasks and then starts within tasks, keeping all three conditions together. These development tasks informed policy design. Independent validation and real-world testing remain open.

### Why six interventions fit a budget of seven

For 72 episodes, a rate of 10 gives `floor(72 × 10 / 100) = 7` units and at most seven interventions. Each P3 request needs two units available but spends one. After six approvals only one remains. With extra readouts billed, P3 reserves six units and spends five. Resampling H reserves and spends three. Other policies reserve two and spend zero to two, plus applicable readouts. Each episode allows at most 40 physical tool steps. The ledger simulates charges and leaves the original inference timing unchanged.

### Inspect the files

| File | What to check |
|---|---|
| [decisions.jsonl](decisions.jsonl) | 72 ordered episodes, signs of a slip, legal actions, snapshot digests, votes and frozen predictions. Inspect `votes.P2`, `votes.P3` and `votes.reverse` on the first line. |
| [branches.csv](branches.csv) | 360 early and 60 additional late branches. Match each decision to a final step and success flag. Late checks reuse C. |
| [paired.csv](paired.csv) | Requested and accepted actions, charges and paired differences by method, budget and episode. The five rates 0, 10, 25, 50 and 100 each have two accounting modes. A plus sign includes readouts. The eleventh schedule is `free`. |
| [resample.csv](resample.csv) | 4,096 sets of 72 zero-based episode indices. |
| [fingers.jsonl](fingers.jsonl) | 60 G1 records with three outcomes apiece, sensor values and decisions. |
| [manifest.json](manifest.json) · [check.py](check.py) | Digests, expected totals and the independent standard-library calculation. |

These are compact records from ZZH’s simulation experiments. The tables include outcomes. Keep them out of model inputs. Verification covers internal consistency and accounting. Reconstructing the original physics, checking raw trace hashes or obtaining new votes requires the source experiments. No raw images, videos, checkpoints or original action streams are included.

## 中文

**先看一次接管。** 本地打开 [monitor.html](monitor.html)，沿着时间轴看视觉误差、报警时机、两次投票和交还控制。它包含[任务 5 的独立 9 组对照](../docs/libero.zh-CN.md#监控器在什么时候交给了-rua)，与下方开发集分开统计。在仓库根目录运行 `python tools/build_monitor.py --check`，核验 [106 次检查](monitor/measurements.json)、[配对表](../docs/libero-task5.csv)和离线页面是否一致。

**EasyEmbodied Lab · VLA 决策与干预预算** · 从仿真入门到前沿实验 · 作者ZZH

抓取松脱时，接管真的能增加成功次数吗？在本地双击 [analysis.html](analysis.html)，点右上角「中文」。可离线审查 π₀.₅-JEPA 的仿真决策、监控建议、Fast-RUA 打分与预算。不需要显卡、模型、模拟器或网络。

从仓库根目录用 Python 3.9 及以上版本运行，只依赖标准库。

```bash
python vla_lab/check.py
python vla_lab/check.py --policy P3 --per100 10 --charge-all
python vla_lab/check.py --policy guard --per100 25 --shuffle 8
```

每条命令先复核 13 个策略、11 种额度配置构成的 **143 份账本**，共 10,296 条逐局记录。再用 4,096 组重采样索引复算区间，检查 128 次换序和独立的 G1 实验，最后输出自定义预算结果。若摘要不一致，请恢复同一版本的整个文件夹后再看结论。

### 三个可以动手验证的问题

1. **预算与误伤**　默认按每百局 10 份额度运行 P3。原顺序下申请 48 次，批准 6 次，成功 45 局。勾选「加计观测」后只能批准 1 次，成功 49 局。勾选「不限额」看全量效果，限额时可用「换序试算」测试顺序影响。
2. **闭爪反馈**　点第 01 格 `d01`。第 70 步监控建议恢复，回抓 20 步，再闭爪 5 步。第 95 步时 P2 和 P3 都选继续闭爪，最终到第 220 步仍失败。反转候选顺序后改选重抓，第 154 步成功。48 个合法决定中，单独加入预测误差没有改变动作，反转菜单改变了 32 个动作。
3. **G1 手指**　这是另一组实验。第 546 帧可抬手、等待或重新定位。受限组合和单用几何都成功 60 局。数据由 12 个物理初态各测 5 种条件组成，额外动作时间不含推理延迟。

### 触发和结果

LIBERO Spatial 的任务 3、5、8 各有 8 个初态。每个初态各测无干扰、松爪 8 步、松爪 15 步。首次介入窗口按实验日程确定。72 局中有 39 局收到恢复建议 `R`，48 局允许回抓，两者都满足的有 38 局。只在告警时干预的 `alarm` 策略对其余回合沿用 C。

晚复查沿用原回合。检测到闭爪指令下指距反增后再等 30 步，末 10 步均要求张开且指距大于 67 毫米才触发。本组触发 20 次，不能额外计为独立样本。

P0 使用旧观测，P1 更新本体状态，P2 再加新图像，P3 再加预测误差。`guard` 在正反序意见不一致时保留五步闭爪试探后交还。学习门控使用其他任务训练的冻结预测。页面使用历史告警与分数，不重新运行大模型或传感器。

| 不限额策略 | 成功局数，满分 72 | 相对 C 救回 | 相对 C 误伤 | 净变化 |
|---|---:|---:|---:|---:|
| C 继续原策略 | 49 | 0 | 0 | 0 |
| P3 全部合法回合 | 38 | 6 | 17 | −11 |
| `alarm` 仅合法且告警 | 43 | 6 | 12 | −6 |
| `guard` 要求两序一致 | 43 | 7 | 13 | −6 |

救回指原先失败、现在成功，误伤指原先成功、现在失败。重采样先抽任务再抽任务内的初态，同一初态的三种条件一起抽。P3 成功率差的描述性 95% 区间为 −33.333 至 +2.778 个百分点。三个开发任务参与过方法设计，尚未独立验证或在真机测试。

**七份额度为什么只批准六次**　每百局 10 份折算成 72 局后向下取整为 7，同时最多干预 7 局。P3 每次需先预留 2 份，实际扣 1 份。批准 6 次后剩余 1 份，不够再预留。加计观测时预留 6 份、实际扣 5 份。重新采样 H 预留并扣 3 份，其他方法预留 2 份、实际扣 0 至 2 份，适用时另计观测。每局工具动作最多 40 步。模拟计费与实际推理耗时分开计算。

**查表**　先读 `decisions.jsonl` 第一行的三组投票，再从 `branches.csv` 查该局真实分支结果，最后在 `paired.csv` 对照申请、批准和成败差。后缀 `+` 表示加计观测，`free` 表示不限额。`resample.csv` 保存分组重采样索引，`fingers.jsonl` 单列 G1 实验。`manifest.json` 给出文件摘要和预期统计量。

本目录来自 ZZH 的仿真实验。复核范围为所附数据的一致性与统计，不能据此还原物理过程、重新验证原始轨迹签名或生成新的模型建议。表中包含结局，不可作为模型输入。目录没有原始图像、视频、动作流或模型权重。

## Rebuild from source · 从原始统计重建

Maintainers with the Studio Python environment and the four original result tables can run this at the repository root. Set `EMBODIED_DATA` to that data root. It preserves this guide and refreshes its digest. The offline checks above need none of the original tables.

仅维护者重建时需要 Studio 环境和四份原始统计表。在仓库根目录设置 `EMBODIED_DATA` 后执行以下命令，保留本手册并更新摘要。日常离线复核无需运行此步骤。

```bash
python - <<'PY'
from pathlib import Path
import json
from playground.auditkit import compact, payload, verify

folder = Path("vla_lab")
files = payload()
files["README.md"] = (folder / "README.md").read_bytes()
manifest = json.loads(files.pop("manifest.json"))
manifest["sha256"] = {name: verify.sha(blob) for name, blob in files.items()}
files["manifest.json"] = compact(manifest).encode()
for name, blob in files.items():
    if name != "README.md":
        (folder / name).write_bytes(blob)
verify.check(folder, quiet=True)
PY
```
