# EasyEmbodied Lab · 运行一次对照实验

**作者 ZZH** · [English](experiments.md) · [首页](../README.zh-CN.md) · [科研环境](lerobot-libero.zh-CN.md) · [数据与训练](training.zh-CN.md)

夹爪马上要落下了，能直接照着刚才测到的位置抓吗？你可以先写一条规则，在录好的案例里试试它能挽回哪几次失败。这一步只需要 Python 3.10 或更新版本。如果想自己改推力、重算碰撞，再用 MuJoCo 跑一遍。两种做法都不用 API 密钥。

想比较训练好的策略或看八项 GPU 实验，可以打开[工作台](phase4.zh-CN.md)。如果只想知道换一句指令或挡住相机后，模型会给出什么动作，可以在 [CPU 上运行 SmolVLA](vla-live.zh-CN.md)。

## 1. 从离线教学开始

在项目根目录运行下面的命令。`-S` 让 Python 不加载已安装的第三方包。这一课只读本地文件，不用联网、下载模型，也不用显卡或仿真器。

```bash
python -B -S -m easyembodied lesson --methods base,jepa,mixed --policy examples/recheck.py
```

在命令末尾加 `--lang zh`，终端就会显示中文。想用浏览器看结果，每次运行都要存到新目录。下面的示例默认用临时目录。想长期保留报告，先把 `EMBODIED_DATA` 设成数据盘上可写的目录。

```bash
export EMBODIED_DATA="${EMBODIED_DATA:-$(mktemp -d)}"
mkdir -p "$EMBODIED_DATA/reports"
runs=$(mktemp -d "$EMBODIED_DATA/reports/compare.XXXXXXXX")
python -B -S -m easyembodied lesson --policy examples/recheck.py --out "$runs/lesson"
```

终端会打印 `index.html` 的路径。在浏览器里打开它，点「先试试」，选完动作才能看到结局。切到研究视图可以比较两条策略。想直接看某一局，在文件名后加 `#case=shift-447&a=jepa&b=mixed&view=research`。页面可以随时切回入门视图，也可以换语言。

报告展示的是已经跑完的实验。看动作来源，就知道当时是用了以前存下的决定、重新运行了模型，还是从上一批动作里取了下一步。

1. 对比两次投票与误差比。两票都建议沿用旧测量，误差阈值策略要求复测。
2. 再展开两条结局。这个例子里直接下降会失手，复测可以完成任务。
3. 去其他起点找反例。教学包有 108 个决策点、276 条实录结局。Panda 两种条件共享 24 个起点，G1 有 12 个起点，每个衍生出 5 个关联条件。这些数据仅供教学。

和 [First Lab](../first_lab/README.zh-CN.md) 一样，程序等所有策略选好动作，才打开结果文件。早期 Panda 记录把误差比四舍五入，超过 6 的都记成 6。看到 6 时，已经没法从旧记录里找回原来的峰值。Fast-RUA 的分数表示它更想选哪个动作，不能用来估计成功率。

## 2. 添加自己的策略

复制一份示例文件，只在副本里改阈值。运行时传入新文件的路径，这样还能和原来的 `mine` 比。

```bash
cp examples/recheck.py "$runs/try.py"
# 修改 try.py 的比较条件，再运行下面两条命令。
python -B -S -m easyembodied lesson --policy "$runs/try.py" --check
python -B -S -m easyembodied lesson --policy "$runs/try.py" --out "$runs/changed"
```

加 `--json` 可以在终端打印完整记录。想先检查各项设置能不能一起用，加 `--check`。这一步只检查配置和接口，不下载文件，也不运行模型。

要保存自己的设置，从 [examples](../examples) 复制一份配置，运行时把预设名换成文件路径。JSON 里可以写 `task`、`embodiment`、`methods`、`seed`、`device` 和 `parameters`。如果命令行也写了 `--seed` 或 `--methods`，以命令行为准。多个方法用逗号隔开，放在最前面的作为比较基准。离线课每次都用同一批案例。只想看一局，用 `parameters.case` 指定编号。

| 策略示例 | 决策时能看到什么 | 返回值 |
| --- | --- | --- |
| [recheck.py](../examples/recheck.py) 接 `grasp.choice` | 机器人、实录误差比、可用时的 G1 几何读数、含或不含分数的正反序投票 | Panda 选 `reuse` 或 `inspect`。G1 选 `lift`、`hold` 或 `align` |
| 同一文件接 `cup.check` | 19 帧历史、最近估计的杯位、两幅较早的腕图、各自年龄和可见深度位移。仅控制模式提供原始比值与旧提示峰值 | 只选一次 `reuse` 或 `inspect`，后续运动及抓取仍由原有控制器执行 |
| [keys.py](../examples/keys.py) 接 `key.intent5` | 即将执行的谱面时相、当前和下一音、已完成帧数、实测琴键角度和角速度、手指位置、上次请求 | 25 Hz，C5 到 G5 五个二值按键。G1 平衡、手指伺服、接触与计分仍由 Studio 实现 |
| [balance.py](../examples/balance.py) 接 `cart.push` | 原生小车位置、速度、杆角及角速度 | 50 Hz，0 或 1 |

在策略文件里用 `PORTS` 写明要控制什么，`REQUIRES` 列出需要的观测，`HZ` 写每秒做几次决定。只在特定事件发生时才行动，就把频率填成 `None`。不记历史的规则只需实现 `choose(obs)`。如果策略会记住前几步，再写一个不带参数的 `reset()`，每局开始前清空记忆。

策略只能看做决定时已经知道的信息，不能读取结果标签或仿真器的内部字段。`--policy` 和 `--adapter` 会用你的本机权限执行 Python，没有沙箱隔离。只运行你信任的文件。JSON 配置不能指定要执行的文件。

### 对比同一策略的两个版本

把 [recheck.py](../examples/recheck.py) 复制到项目根目录，命名为 `my_rule.py`。只把 `ratio > 1.0` 改成 `ratio > 6.0`。想想旧记录里的上限，这条规则还有机会触发复测吗？

保留第一步生成的报告。[对比工具](../tools/compare_runs.py)只读两份记录，不执行策略代码。它会核对随机种子、案例顺序、起始观测和可选动作。缺一局就会停下来。检查原生 LIBERO 运行时，改用[轨迹核查工具](lerobot-libero.zh-CN.md)。

```bash
python -B -S -m easyembodied lesson --policy my_rule.py --out "$runs/edited"
python -B -S tools/compare_runs.py "$runs/lesson" "$runs/edited" | python -m json.tool
```

`metrics.shift.B` 表示新版相对原版的变化。预计 24 个动作改变，挽回 0 例，损失 7 例。先看 `shift-447`。对比指定方法时传 `--a` 和 `--b`，默认两边都取 `custom`。

## 3. 在 MuJoCo 里重新跑

[安装 Panda 资产](../panda_lab/README.md#中文)或[配置 G1 钢琴](piano-setup.zh-CN.md)。两者共用[两项直接依赖](../panda_lab/requirements.txt)。在上面的同一个终端里切到仿真 Python。两项实验均可脱离完整版 Studio 资产包运行。要同时测两种机器人，需把资产放到同一个数据根目录。

```bash
python -B -m easyembodied panda --policy examples/recheck.py --out "$runs/cup"
python -B -m easyembodied examples/panda-off.json --out "$runs/off"
python -B -m easyembodied examples/panda-monitor.json --out "$runs/monitor"
python -B -S tools/compare_runs.py "$runs/off" "$runs/monitor" --a visual --b visual
python -B -m easyembodied examples/panda-panel.json --out "$runs/paired"
python -B -m easyembodied examples/panda-forces.json --out "$runs/forces"
python -B -m easyembodied piano --policy examples/keys.py --out "$runs/keys"
python -B tools/check_parity.py --require-all --json > "$runs/parity.json"
```

**Panda 抓杯。** 到第 72 帧，所有策略都能选「按原位置抓」或「重新测量」。试每个动作前，MuJoCo 都回到同一个状态。旧版练习还可以用快捷键直接采用阈值规则。

- 关闭 JEPA，程序就不做预测，也不查依赖这项预测的历史投票。
- 只开监控，程序会把预测写进日志，但策略看不到分数。
- 让 JEPA 参与控制，策略就能同时读到完整比值和以前截断过的值。缺少必需信息时，程序会在开跑前报错。

`visual` 用深度相机和仿真分割图，测量杯子可见表面的中心移动了多远。它比只看腕部图像的策略多用一个传感器。两者能选的动作仍然一样。

**推力实验。** 打开 `forces/index.html#view=research&case=pulse-901-0.25&a=visual&b=raw_peak&cost=10`。先看为什么两种策略选择不同，再拖动复测成本滑杆。它只按当前 A、B 策略对全部条件的结果重新计分，例均分为 `(100 × 成功次数 − 单次扣分 × 复测次数) / 总例数`。实际动作、耗时和成功率不变。要改动实验本身，复制[配置](../examples/panda-forces.json)，保留 `scene="both"`。`panel.starts` 是从 `seed` 起连续取的初态数，最后一个编号不能超过 99999。`panel.forces` 接受 2 到 9 个不同的数值，范围为 0 到 1.5 N，必须包含 0 作为对照。换输出目录重新运行。

**G1 弹琴。** 策略根据 `t` 时刻看到的情况发出按键请求，控制器在 `t+1` 处理。如果执行器卡住，琴键可能根本没动。只有琴键转过规定的角度，才算弹出了这个音。

在 `delay6-8-0` 里对比 `auto` 和 `retry`。只要 F1 至少为 0.90，机器人又站得稳，就算通过。即使两边都通过了，也要看看有没有多按一次。没有干扰的 16 个音主要用来检查机械结构和控制接口。这里的例子用手写规则，训练方法见[模仿学习实验](pianobc.zh-CN.md)。

## 4. 换一个仿真器

在独立环境安装 `gymnasium==1.4.0`，也可使用[科研环境](lerobot-libero.zh-CN.md)。[倒立摆适配器](../examples/cartpole.py)通过[轻量绑定](../easyembodied/config.py)导出 `TASK`，内部使用原生 Gymnasium 的 `reset` 和 `step`。无需修改内置列表。适配器提供可校验的参数、原生运行循环和逐起点的观测、决策与实测结局。每个新起点用 `cfg.begin_episode()` 重置本地策略。对 LeRobot 请使用[上游策略扩展机制](https://huggingface.co/docs/lerobot/en/bring_your_own_policies)及原生处理器。

```bash
python -B -m easyembodied examples/cartpole.json --adapter examples/cartpole.py --policy examples/balance.py --out "$runs/cart"
```

小车必须坚持 500 步，因时间上限截断且没有提前倒下才算成功。请分别检查 `terminated` 与 `truncated`。想试真实预训练 VLA，请继续看 [LeRobot 与 LIBERO](lerobot-libero.zh-CN.md)。

## 5. 读懂并复现实验

每次运行会生成三个文件。看报告，打开 `index.html`。想逐步检查动作，读 `run.json`。想知道最终用了哪些参数，看 `config.json`。复跑时沿用配置和同一份可信代码，把 `--out` 换成新目录。记录里用 SHA-256 核对文件内容。配置里不存本机路径，如果用过 `--adapter` 或 `--policy`，复跑时还需再传一次。

- `trials` 储存观测、已提交的动作、来源、结局和可用的逐帧记录。起点标识在物理分支中指 MuJoCo 积分状态，在 LIBERO 中指初始观测指纹。仅凭相同观测不能证明所有隐状态都一致。
- `metrics` 在各条件内相对第一种方法统计挽回和损失。只有比较方法成功才算挽回。节省时间仅对双方都成功的起点求均值。横线表示没有这个量。只换名字、没有改变动作或实际控制序列，不计作动作变化。
- `manifest.paired_sha256` 比较动作与结局，排除实际运行耗时。更严格的检验可用[物理逐例核对](../tools/check_parity.py)和 [LIBERO 轨迹核验](../tools/check_libero.py)。保留失败结果。报告用于检查实验，训练请使用专门的数据集。

所有报告生成后，运行 `python -B -S tools/gallery.py "$runs"` 就能得到双语总入口 `index.html`。已有文件不会被覆盖。可直接进入练习，有成功和失败的回合时还可分别跳转。入口包含本地实验信息和预览图，请和实验记录一起保留在本地。

如果还想玩原来的交互实验，改用 `python -B -S tools/gallery.py "$runs" --classroom` 一次生成总入口。它会把三个独立页面复制到新建的 `classroom/` 目录。八个带运动演示的案例中，先选动作，再点「看同一案例的运动轨迹」。用 J 和 F 键开关 A 侧的 JEPA 和 Fast-RUA。浏览器从已有输入复算每例的 34 帧预测，投票和物理运动来自实录。[托盘推力](../panda_lab/example.html)和 [LIBERO 监控](../vla_lab/monitor.html)是较早的独立实验，不能计入本次的评测样本。

**通过 SSH 查看。** 远端只开放选定的结果目录。内置服务无需额外框架。

```bash
python -m http.server 8765 --bind 127.0.0.1 --directory "$runs"
```

本机运行 `ssh -N -L 8765:127.0.0.1:8765 user@server`，再打开 `http://127.0.0.1:8765/` 查看总入口，或 `http://127.0.0.1:8765/lesson/` 查看单份报告。报告用于查看已完成的实验。已有独立资产时，可从 [Studio](studio.zh-CN.md) 进入实时控制。
