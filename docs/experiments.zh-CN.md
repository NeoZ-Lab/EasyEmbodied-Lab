# EasyEmbodied Lab · 运行一次对照实验

**作者 ZZH** · [English](experiments.md) · [首页](../README.zh-CN.md) · [科研环境](lerobot-libero.zh-CN.md) · [数据与训练](training.zh-CN.md)

机械臂下降前，要不要再看一眼杯子？可以先用已有观测做选择，再在物理仿真里复跑两个分支，最后加一条自己的策略，看看哪些案例发生了变化。三条路径都不需要 API Key。第一条只要 Python 3.10 或更新版本。

进阶可以试[策略对照工作台](phase4.zh-CN.md)，运行新的 MuJoCo 配对仿真，查看八项独立 GPU 实验，或单独体验 [SmolVLA 现场输入对照](vla-live.zh-CN.md)。

## 1. 从离线教学开始

在项目根目录运行。`-S` 会禁用已安装的第三方包。这个命令无需联网、GPU、模型下载、包管理器或仿真器。

```bash
python -B -S -m easyembodied lesson --methods base,jepa,mixed --policy examples/recheck.py
```

加 `--lang zh` 可显示中文终端文本。要在浏览器检查依据，每次运行请用新目录。下面的示例在没有设置 `EMBODIED_DATA` 时使用临时目录。长期使用请先把该变量设为数据盘上的可写目录。

```bash
export EMBODIED_DATA="${EMBODIED_DATA:-$(mktemp -d)}"
mkdir -p "$EMBODIED_DATA/reports"
runs=$(mktemp -d "$EMBODIED_DATA/reports/compare.XXXXXXXX")
python -B -S -m easyembodied lesson --policy examples/recheck.py --out "$runs/lesson"
```

用浏览器打开打印出来的 `index.html`。点「先试试」先看观测和可选动作，选完才会显示实测结局。页面能切换中英文、入门和研究视图，还可以对照策略。可在文件名后加 `#case=shift-447&a=jepa&b=mixed&view=research`。报告展示已经完成的运行，能区分历史决策、实验当时的模型推理与从队列取出的动作。

1. 对比两次投票与误差比。两票都建议沿用旧测量，误差阈值策略要求复测。
2. 再展开两条结局。这个例子里直接下降会失手，复测可以完成任务。
3. 去其他起点找反例。教学包有 108 个决策点、276 条实录结局。Panda 两种条件共享 24 个起点，G1 有 12 个起点，每个衍生出 5 个关联条件。这些数据仅供教学。

这里复用了原有 [First Lab](../first_lab/README.zh-CN.md) 的决策顺序，先做完选择，再读结果文件。旧版 Panda 只记录了经过取整、上限为 6 的提示分数。超过上限的部分无法从旧记录还原。Fast-RUA 的实录投票表示候选偏好，不能解释为经过校准的成功概率。

## 2. 添加自己的策略

复制一个示例，改动规则，再显式传入文件路径。可以修改阈值，保留原来的 `mine` 策略作为对照。

```bash
cp examples/recheck.py "$runs/try.py"
# 修改 try.py 的比较条件，再运行下面两条命令。
python -B -S -m easyembodied lesson --policy "$runs/try.py" --check
python -B -S -m easyembodied lesson --policy "$runs/try.py" --out "$runs/changed"
```

加 `--json` 可将完整记录输出到标准输出。`--check` 只验证配置和接口，不获取资产，也不执行推理。JSON 接受 `task`、`embodiment`、`methods`、`seed`、`device` 和 `parameters`。可以复制 [examples](../examples) 里的配置，把预设名换成文件路径。`--seed` 与用逗号分隔的 `--methods` 可覆盖配置。第一种方法作为配对基准。离线课使用固定样本，可以通过 `parameters.case` 指定一例。

| 策略示例 | 决策时能看到什么 | 返回值 |
| --- | --- | --- |
| [recheck.py](../examples/recheck.py) 接 `grasp.choice` | 机器人、实录误差比、可用时的 G1 几何读数、含或不含分数的正反序投票 | Panda 选 `reuse` 或 `inspect`。G1 选 `lift`、`hold` 或 `align` |
| 同一文件接 `cup.check` | 19 帧历史、最近估计的杯位、两幅较早的腕图、各自年龄和可见深度位移。仅控制模式提供原始比值与旧提示峰值 | 只选一次 `reuse` 或 `inspect`，后续运动及抓取仍由原有控制器执行 |
| [keys.py](../examples/keys.py) 接 `key.intent5` | 即将执行的谱面时相、当前和下一音、已完成帧数、实测琴键角度和角速度、手指位置、上次请求 | 25 Hz，C5 到 G5 五个二值按键。G1 平衡、手指伺服、接触与计分仍由 Studio 实现 |
| [balance.py](../examples/balance.py) 接 `cart.push` | 原生小车位置、速度、杆角及角速度 | 50 Hz，0 或 1 |

文件中声明 `PORTS`、`REQUIRES`、`HZ`。事件触发的频率填 `None`。实现无状态的 `choose(obs)`，或者额外提供无参数 `reset()`，每回合清空记忆。策略不能读取结果标签或仿真器私有字段。`--policy` 和 `--adapter` 会执行本地 Python，只传可信代码。Python 模块无法隔离恶意实现。JSON 不能选择要执行的文件。

### 对比同一策略的两个版本

将 [recheck.py](../examples/recheck.py) 复制到仓库根目录新文件 `my_rule.py`，只把 `ratio > 1.0` 改成 `ratio > 6.0`。沿用第一步生成的课程报告。[对比工具](../tools/compare_runs.py)直接读取两份记录，不执行策略文件。它核对种子、案例顺序、初始观测和可选分支，缺少案例时会停止对照。LIBERO 原生复现单独使用[轨迹核查工具](lerobot-libero.zh-CN.md)。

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

**Panda。** 任务时钟让两种物理选择都在第 72 帧出现。旧版练习还可以显示阈值规则快捷键。关闭模型后不推理，也不查依赖该模型的缓存。仅监控时保留预测日志，策略看不到分数。参与控制时同时提供未截断的比值和旧特征。缺少必需输入的策略会在预检时报错。两个分支均从同一快照恢复。`visual` 使用仿真分割和深度相机中可见杯面质心的位移，与只读腕图的策略相比多用了一个传感器。所有策略共享相同的物理选项。

**推力实验。** 打开 `forces/index.html#view=research&case=pulse-901-0.25&a=visual&b=raw_peak&cost=10`。先看为什么两种策略选择不同，再拖动复测成本滑杆。它只按当前 A、B 策略对全部条件的结果重新计分，例均分为 `(100 × 成功次数 − 单次扣分 × 复测次数) / 总例数`。实际动作、耗时和成功率不变。要改动实验本身，复制[配置](../examples/panda-forces.json)，保留 `scene="both"`。`panel.starts` 是从 `seed` 起连续取的初态数，最后一个编号不能超过 99999。`panel.forces` 接受 2 到 9 个不同的数值，范围为 0 到 1.5 N，必须包含 0 作为对照。换输出目录重新运行。

**钢琴。** 在 `t` 的观测上提出动作，`t+1` 时执行。执行器可能阻塞，琴键真实转动过阈值才会起音。试着在 `delay6-8-0` 比较 `auto` 和 `retry`。即便都通关，也要检查额外起音和音符 F1。通关要求 F1 至少 0.90 且站立稳定。无干扰的 16 音短句用于验证接口和机械结构。示例策略是人工规则，还没有训练模仿模型。

## 4. 换一个仿真器

在独立环境安装 `gymnasium==1.4.0`，也可使用[科研环境](lerobot-libero.zh-CN.md)。[倒立摆适配器](../examples/cartpole.py)通过[轻量绑定](../easyembodied/config.py)导出 `TASK`，内部使用原生 Gymnasium 的 `reset` 和 `step`。无需修改内置列表。适配器提供可校验的参数、原生运行循环和逐起点的观测、决策与实测结局。每个新起点用 `cfg.begin_episode()` 重置本地策略。对 LeRobot 请使用[上游策略扩展机制](https://huggingface.co/docs/lerobot/en/bring_your_own_policies)及原生处理器。

```bash
python -B -m easyembodied examples/cartpole.json --adapter examples/cartpole.py --policy examples/balance.py --out "$runs/cart"
```

小车必须坚持 500 步，因时间上限截断且没有提前倒下才算成功。请分别检查 `terminated` 与 `truncated`。想试真实预训练 VLA，请继续看 [LeRobot 与 LIBERO](lerobot-libero.zh-CN.md)。

## 5. 读懂并复现实验

每次运行输出最终配置 `config.json`、证据记录 `run.json` 和独立页面 `index.html`。复跑时复用配置和同一份可信本地代码，指定新的 `--out`。记录内通过 SHA-256 标明文件内容。保存的配置不会携带个人路径，需要重新传入相应的 `--adapter` 和 `--policy`。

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
