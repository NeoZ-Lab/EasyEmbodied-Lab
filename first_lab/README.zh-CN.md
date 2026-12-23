# 第一个实验 · 什么时候该让机器人再看一眼？

**作者 ZZH** · [English](README.md) · [模型对照指南](../MODEL_GUIDE.md) · [EasyEmbodied Lab](../README.md)

在仓库根目录用 Python 3.10 或更新版本运行。只用 CPU 和标准库，无需下载数据、联网、配置密钥或安装仿真器。

```bash
python -m first_lab --lang zh
python -m first_lab --lang zh --case shift-447
python -m first_lab --lang zh --case g1-6
```

## 改一行代码

看「Panda 移杯」的 `mine` 行。继续用旧杯位时，24 局只成功了 17 局。打开 [my_policy.py](my_policy.py)，在 `choose(obs)` 里把 Panda 的返回语句改成下面这一行。

```python
return "inspect" if obs.ratio > 1 else "reuse"
```

再跑 `python -m first_lab --lang zh`。移杯组应变为 **24/24**。保留 G1 的返回语句，单独检验 Panda 的变化。再试试返回 `obs.with_jepa[0].choice`，看只采纳 Fast-RUA 正序建议时结果如何。

复查 `shift-447`。JEPA 发出了警报，Fast-RUA 正反两次都选旧杯位。联动策略在 5.48 秒失败，复查分支在 17.44 秒成功。再看 `shift-1`，两次建议不一致，控制器采纳 JEPA 阈值的判断。对比 `g1-6` 和 `g1-3`，两局的两次建议都是等待。杯位偏移改变了控制器允许的动作。

## 看懂观测和结局

在 [inputs.json](data/inputs.json) 查实测值。[评测代码](evaluation.py) 只向函数传入只读观测，选完并检查所有动作后才会打开 [outcomes.json](data/outcomes.json)。请编写可信、无状态的策略。函数在本机使用你的权限执行。

- `panda` 可选 `reuse` 沿用杯位或 `inspect` 重新扫描。`g1` 可选 `lift` 抬手、`hold` 等待 0.72 秒或 `align` 重新对齐抓取。
- `obs.ratio` 衡量 JEPA 预测误差相对标定阈值的大小。Panda 将最近 19 个比值分别限制在 6 以内，再取最大值。G1 取最近 4 次误差的均值除以阈值，还提供指距 `gap_mm` 和带方向的杯位偏移 `offset_mm`。
- `obs.with_jepa` 和 `obs.without_jepa` 分别对应给 Fast-RUA 提供和隐藏误差比。每组都有正序、逆序两次建议。用 `order`、`scores`、`choice` 查看候选顺序、偏好分数和选中动作。最高分并列时取本轮排在最前的动作。

108 个决策点、276 条分支中的 JEPA 观测、Fast-RUA 分数和仿真结局均来自实录。G1 沿用 V4.1 Flash 的家务预案。本次只重算选择和统计，不调用模型。

## 解释结果

| [策略](policy.py) | 如何选择 |
|---|---|
| `mixed` | Panda 在两序一致时采纳建议，分歧时看 JEPA 阈值。G1 在误差比不超过 1 时直接抬手，超出时结合两序建议和几何检查。 |
| `jepa` | 误差比大于 1 就复查或重新对齐。否则沿用杯位或直接抬手。 |
| `mask` | 向 Fast-RUA 隐藏误差比，保留 JEPA 触发和分歧回退。 |
| `no_jepa` | 同时关闭 JEPA 触发和回退。Panda 遇分歧沿用旧杯位。G1 保留几何检查。 |
| `geometry` | 只用于 G1。偏移缺失、绝对值大于 42 mm 或指距小于 55 mm 时重新对齐。其余情况下，指距大于 83 mm 就等待，否则抬手。 |

每行都在相同决策点上和 `mixed` 比较。改选、挽回、误伤以该行为准。只在双方均成功的配对上计算平均省时，用 **mixed 用时减去该行用时**。正值表示该行更快。时间从重置算到回合结束，按仿真 25 Hz 计，不计模型推理耗时。

分组时让同一起点的记录留在一起。Panda 两种场景共享 24 个起点。G1 是 12 个起点各 5 个条件。G1 的 60 局中，`mixed`、`no_jepa`、`mask` 和 `geometry` 逐局动作完全相同，无法证明联动优于单用几何。这些小样本适合探索假设。

## 核验记录

```bash
python -m first_lab --json
python -m first_lab --case g1-0 --json
python -m unittest discover -s first_lab/tests
```

JSON 含局号、起点分组和更多对照。`base` 和 `always` 分别固定选择第一个和最后一个动作。`raw` 与 `reverse` 分别采纳含误差比的正序和逆序建议，`blind` 采用隐藏误差比的正序建议。

维护者可在另备录制档案后运行 `python -m first_lab.export ./recordings/models --check`。把目录换成存放 `index.json` 和 108 份 `*.bin.gz` 的位置。脚本会核对录制文件、预测误差、表决、选择和配对汇总。去掉 `--check` 可重新生成两份随项目提供的 JSON。
