# 第一个实验 · 什么时候该让机器人再看一眼？

**作者 ZZH** · [English](README.md) · [模型对照指南](../docs/model-guide.zh-CN.md) · [EasyEmbodied Lab](../README.md)

杯子刚刚滑了一下。机器人该按原来的位置抓，还是再测一次？这一课只改一行 Python，就能看到哪几局的结果变了。

在项目根目录，用 Python 3.10 或更新版本运行下面的命令。所有数据都在仓库里，只用标准库和 CPU，不用联网、安装仿真器或设置密钥。

```bash
python -m first_lab --lang zh
python -m first_lab --lang zh --case shift-447
python -m first_lab --lang zh --case g1-6
```

## 改一行代码

先看「Panda 移杯」表。`mine` 是你的策略，初始写法是每次都选 `reuse`，也就是相信上次测到的位置。24 局成功了 17 局。

打开 [my_policy.py](my_policy.py)，在 `choose(obs)` 里把 Panda 的 `return "reuse"` 改成下面这一行。先别动 G1 的代码。

```python
return "inspect" if obs.ratio > 1 else "reuse"
```

再跑 `python -m first_lab --lang zh`。这次预测误差超过阈值时，机器人会重新测量。移杯的 24 局应该都成功，表里显示 **24/24**。

接下来可以把这行改成 `return obs.with_jepa[0].choice`，让机器人每次都听 Fast-RUA 第一次给的建议。哪几局的结果变了？

先看 `shift-447`。JEPA 已经报警了，Fast-RUA 却两次都说可以照原位置抓。听它的，机器人在 5.48 秒时失败。重新看一眼，机器人在 17.44 秒时完成了任务。

再看 `shift-1`。把同样两个选项换个顺序，Fast-RUA 就改了答案。两次意见不同，控制器改按 JEPA 的阈值做决定。

最后比较 `g1-6` 和 `g1-3`。这两局里，Fast-RUA 每次都建议等一等。看看杯子偏了多少，就知道为什么控制器只在其中一局同意等。

## 看懂观测和结局

你可以在 [inputs.json](data/inputs.json) 看到机器人当时测到了什么。[评测程序](evaluation.py)把这些信息打包成只读的 `obs`，交给你写的函数。等所有策略都选好动作，程序检查完每个选择，才会打开存放结果的 [outcomes.json](data/outcomes.json)。

函数会用你的本机权限运行。只运行你信任的代码，也别让上一局的状态影响下一局。

| 机器人 | 可以选的动作 |
|---|---|
| `panda` | `reuse` 按原位置抓，`inspect` 重新测量杯子的位置。 |
| `g1` | `lift` 抬手，`hold` 多等 0.72 秒，`align` 重新对齐再抓。 |

`obs.ratio` 表示预测误差是校准阈值的多少倍。Panda 看最近 19 帧，把每帧超过 6 倍的值都记成 6，再取其中的最大值。G1 则先算最近 4 次误差的平均值，再除以阈值。G1 还会告诉你夹爪张开多宽（`gap_mm`），以及杯子往哪边偏了多少（`offset_mm`，正负号表示方向）。

想知道模型有没有用到误差比，可以比较 `obs.with_jepa` 和 `obs.without_jepa`。前者把误差比告诉 Fast-RUA，后者把它隐藏。每组都问了两次，第二次把动作列表倒过来。看 `order` 能知道选项顺序，`scores` 是模型对各项的偏好，`choice` 是最终选中的动作。最高分并列时，程序取排在前面的那个。

这里共有 108 次决定，276 种动作结果。JEPA 的测量值、Fast-RUA 的分数和仿真结果都事先存好了。G1 还沿用了 V4.1 Flash 的家务计划。你运行命令时，程序只重算各策略的选择和成绩，不会调用模型。

## 解释结果

| [策略](policy.py) | 如何选择 |
|---|---|
| `mixed` | Panda 在两次回答相同时照做，答案不同时看 JEPA 是否报警。G1 的误差比不超过 1 就抬手，超过 1 才考虑两次回答，并检查夹爪和杯子的相对位置。 |
| `jepa` | 误差比大于 1 时，Panda 重新测量，G1 重新对齐。其余情况下，Panda 按原位置抓，G1 直接抬手。 |
| `mask` | 不告诉 Fast-RUA 误差比。控制器仍能看到它，用它决定何时询问模型，以及两次答案不同时怎么办。 |
| `no_jepa` | Fast-RUA 和控制器都不看 JEPA。两次回答不一致时，Panda 用旧位置。G1 仍检查夹爪和杯子的位置。 |
| `geometry` | 只有 G1 用这条规则。测不到杯子偏移量、偏移的绝对值超过 42 mm，或夹爪间距小于 55 mm，任一情况都要重新对齐。否则，间距超过 83 mm 就等一等，剩下的情况直接抬手。 |

读表时，把 `mixed` 当作参照。在同一局里，另一行选了不同动作，记一次「改选」。如果 `mixed` 失败而这行成功，记一次「挽回」。反过来就是一次「误伤」。

「省时」只算两种方法都成功的局。用 `mixed` 的用时减去这一行的用时，再取平均。正数表示这一行更快。仿真从重置计时到回合结束，每秒 25 帧，模型推理的时间另计。

Panda 的两种场景共用 24 个起点。G1 有 12 个起点，每个起点试了 5 种情况。统计时要把同一起点的记录放在一起。G1 这 60 局里，`mixed`、`no_jepa`、`mask` 和 `geometry` 每局选的动作都一样。仅凭这些例子，还看不出多问一个模型有什么好处。

## 核验记录

```bash
python -m first_lab --json
python -m first_lab --case g1-0 --json
python -m unittest discover -s first_lab/tests
```

JSON 里有局号、起点分组和几种补充策略。`base` 总选第一项，`always` 总选最后一项。模型能看见误差比时，`raw` 采用原顺序的答案，`reverse` 采用反过来问的答案。`blind` 则采用隐藏误差比后按原顺序问的答案。

维护者可在另备录制档案后运行 `python -m first_lab.export ./recordings/models --check`。把目录换成存放 `index.json` 和 108 份 `*.bin.gz` 的位置。脚本会核对录制文件、预测误差、表决、选择和配对汇总。去掉 `--check` 可重新生成两份随项目提供的 JSON。
