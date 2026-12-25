# EasyEmbodied Lab · Studio 使用指南

**作者ZZH** · [English](studio.md) · [项目入门](../README.zh-CN.md) · [模型指南](model-guide.zh-CN.md) · [架构设计](architecture.zh-CN.md)

Studio 在 Linux 主机上跑仿真，你用浏览器操作。比如在机械臂伸手前按下暂停，看看相机上次测到的杯子位置。换个动作，再让它把任务做完。这里控制的都是仿真机器人。

**安装前先看手里有没有资源包。** 完整版 Studio 需要版本匹配的 `studio-cpu-assets.tar.gz`，约 978 MiB。仓库里有源码，暂未提供这个包的公开下载。安装命令会检查本地资源并安装 Python 依赖。没有资源包也可以做下表前四项实验。

从 Studio 导航栏点「游戏」，或用 `./studio games serve` 打开[男模女模向前冲](games.zh-CN.md)。[独立安装](games.zh-CN.md)和[离线观赛](../demo/games/index.html)都不需要 Studio 资源包。

## 选择入口

| 目标 | 仓库根目录下的入口 | 条件与范围 |
|---|---|---|
| 观察一次决策变化 | 在浏览器中打开**本地副本**里的 [demo/index.html](../demo/index.html)。GitHub 文件页显示源码。 | 8 个案例用几何图形重绘实录，视角可旋转。浏览器按案例复算两套自研小型 JEPA 中的一套。无需账号、服务器、GPU 或上游模型权重。 |
| 自己写决策规则 | 运行 `python -m first_lab`，修改 [my_policy.py](../first_lab/my_policy.py) 后再比较。 | Python 3.10+ 标准库。用 108 个决策点对应的已录制结局给所选动作评分。详见[第一次练习](../first_lab/README.zh-CN.md)。 |
| 新跑一局 Panda 物理仿真 | 按 [Panda 安装说明](../panda_lab/README.md)准备环境，运行 `python -m panda_lab`。 | Python 3.12 和本地依赖。可提供已有的兼容 Panda 资产，也可明确选择从外部下载。无需 Studio 资源包。 |
| 复核 VLA 干预成本 | 在本地打开 [vla_lab/analysis.html](../vla_lab/analysis.html) 或运行 `python vla_lab/check.py`。 | [VLA 练习](../vla_lab/README.md)用已有记录复核 72 个开发回合和 143 组策略与预算组合（13 种策略 × 11 种预算）。 |
| 探索完整仿真环境 | 按下文启动 [Studio](../studio)。 | 需要版本匹配的研究资源包，内含运行时几何、策略、录制数据和报告。可选的大模型推理还需额外运行环境与权重。 |

## 已有研究资源包时如何安装

建议使用 Linux x86-64，准备 Bash、Python 3.12、uv、tar、sha256sum、GNU realpath 和 tmux。浏览器支持 WebGL 2 即可使用三维视图。首次安装需要能访问 Python 包源，或已有完整的 uv 缓存。

在**运行仿真的主机**上进入仓库根目录。下面假设资源包及配套的 `.sha256` 文件放在仓库的上一级目录。选择一个空的可写数据目录，为解压文件、环境、缓存和实验结果预留空间。请使用绝对路径，每次打开终端都设置相同的 `EMBODIED_DATA`。默认位置为仓库根目录下的 `data/`。

```bash
export EMBODIED_DATA="$PWD/../easyembodied-data"
mkdir -p "$EMBODIED_DATA"
(cd .. && sha256sum --check studio-cpu-assets.tar.gz.sha256)
```

先确认资源包校验通过，再解压一次。包内已经包含 `playground/` 目录。

```bash
tar -xzf ../studio-cpu-assets.tar.gz -C "$EMBODIED_DATA"
(cd "$EMBODIED_DATA" && sha256sum --quiet --check playground/FILES.sha256)
```

文件校验通过后，安装[指定版本的依赖](../playground/requirements.txt)。`setup` 会创建 `$EMBODIED_DATA/playground/venv` 并检查资源。

```bash
./studio setup
```

保留原始压缩包。在解压得到的工作副本中，首次测试前重新生成一次双语分析页。`evidence` 会替换 `$EMBODIED_DATA/playground/export/` 下的分析页、证据 ZIP 和对应校验值。原始清单用于核对刚解压的文件。若首次检查提示分析页过期，重新生成后再验证。其余不匹配问题需在启动服务前解决。

```bash
./studio evidence
./studio doctor
./studio test
./studio start
./studio status
./studio doctor --live
```

启动器默认监听 `127.0.0.1:7861`。如需更换服务端口，可在启动前设置 `export STUDIO_PORT=7865`，后续服务命令也使用同一设置。`./studio start` 创建按端口命名的 tmux 会话，例如 `easyembodied-lab-7861`。也可以用 `./studio serve` 在终端前台运行。每个端口选一种方式即可。

启动器先检查端口是否可用，再核对本次启动的服务标识。同名 tmux 会话归另一份代码或不同数据目录使用时，启动器会退出。端口已占用时请选用空闲端口，同步调整 SSH 转发的目标。要停止已有会话，请确认使用原来的代码和数据目录。

诊断摘要默认英文。想看中文，可运行 `./studio doctor --lang zh`，或在安装前设置 `export EMBODIED_LANG=zh`。浏览器里的语言选择独立保存。

## 连接浏览器

在同一台电脑上，**启动成功后**访问 `http://127.0.0.1:7861/`。若仿真跑在远程服务器，在**自己的电脑**上运行下列命令，把 `user@server` 换成平时使用的 SSH 目标。保持此终端开启。

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:7861:127.0.0.1:7861 user@server
```

本地浏览器访问 `http://127.0.0.1:7861/?lang=zh`。本机端口被占用时，将转发参数中第一个 `7861` 改为 `17861`，访问 `http://127.0.0.1:17861/`。第二个端口必须与服务器上的 `STUDIO_PORT` 相同。也可以在 VS Code Remote SSH 中转发该服务端口。

## 试一次受控对照

将下表路径接在地址末尾的斜杠之后，例如 `http://127.0.0.1:7861/?lang=zh#/models?case=shift-1`。这些路径需要已启动的 Studio 与对应资源。

| 路径 | 观察与操作 |
|---|---|
| `#/models?case=shift-1` | 在 Panda 第 72 帧暂停，比较正反序投票。在 A 路切换 JEPA，找出改变的动作。B 路保留实录里的联动策略。 |
| `#/home?task=shift&mode=coach&seed=447&at=choice` | 在展开建议前自己判断。先沿用旧杯位，回到决定点再复测。两次都看到回合结束。 |
| `#/g1?task=kitchen-watch&mode=coach&seed=3&at=choice` | 在第 546 帧对照指距与杯心相对夹指的偏移量。展开投票，找出几何检查否决原地补夹的原因，再试 `seed=6`。 |
| `#/pair?case=turn&seed=0` | 比较 Go2 的预选路线和转向后按最新测距选路。两路按同一仿真时钟推进。 |
| `#/pair?case=stroke&seed=4603` | 比较接触后的柜门行程。碰到柜门就算操作完成了吗？ |
| `#/piano?task=crossfade` | 听漏音后的演奏，比较追弹和按节拍重新加入。首次点击或按键后浏览器才会发声。 |
| `#/fork?seed=37&frame=60` | 检查 LIBERO 的接管实录。实时手控还需要独立的兼容运行环境与初态文件。 |

`#/tasks` 是任务库，`#/practice` 用于决策练习，`#/pair` 用于双路对照。[模型指南](model-guide.zh-CN.md)解释测量值和配对结果。

### 在同一个抓杯决定点切换 JEPA

打开 `http://127.0.0.1:7861/?lang=zh#/home?task=shift&seed=447&mode=coach&at=choice&view=lite&prediction=monitor`。实时 Panda 在第 72 帧暂停。在**任务设置 → State-JEPA** 里切换模式，会沿用同一初态重新运行到决定点。如需保留原轨迹，请先导出。

| 设置 | 提交选择前可以看到什么 |
|---|---|
| 关闭 `off` | 不加载预测器。根据相同的两张腕图，选择沿用或复测。 |
| 仅监控 `monitor` | JEPA 在本机运行，提交选择前服务器不发送分数和建议。选完查看曲线，再回到上次决定。 |
| 提供建议与阈值选项 `control`（默认） | 可看预测偏差、自选阈值规则，或在缓存命中时查看 Fast-RUA 建议。CPU 练习不会现场调用 RUA。 |

在这个初态下，最近的杯位估计距今 840 毫秒，最后一张腕图拍摄于 1,080 毫秒前。最近 19 帧的偏差峰值达到阈值的 17.52 倍，历史提示词只记录到 6 倍。这个比值衡量预测误差，不能当成失败概率。续玩存档时仍可看到原来的两张图。「试算各选项」会使用完整仿真状态，提前展示结局。教学练习不计入评测，科研计分请用[配对实验](experiments.zh-CN.md)。

## 控制与回放

| 场景 | 操作 |
|---|---|
| 实时任务 | `Space` 开始或暂停，`.` 单步，`←` 与 `→` 移动时间轴，`R` 重置。拖动旋转、滚轮缩放，也可选择二维。 |
| 决策练习 | 按 `1`、`2` 或 `3` 选择对应动作。试算在仿真状态的副本中进行。 |
| Panda 机械臂 | `W/S` 前后、`A/D` 左右、`Q/E` 升降、`G` 开合夹爪。 |
| Go2 与 G1 | `W/S` 前进后退、`A/D` 转向、`Q/E` 横移。G1 站到面板附近后使用伸手按钮。 |
| 钢琴 | 左手 `A S D F G`，右手 `H J K L ;`。也支持鼠标和触屏。 |
| 实录模型对照 | `J` 和 `F` 切换 A 路的 JEPA 和 Fast-RUA。`R` 回到决定点。 |

**回退与分叉**　拖动时间轴可以查看过去的帧。从指定帧重试会恢复物理状态和控制器状态，随后覆盖原来的后续轨迹。想保留旧分支时，先导出。双路对照中可以任选一侧转入单路任务，从该状态继续。提前结束的一侧会停在最后一帧。

**保存进度**　单路实时任务中按 `P`。同一标签页的任务库最多显示四处存档。服务器内存中，手动存档最长保留六小时，自动恢复点最长保留二十分钟，容量不足时可能提前淘汰。重启会清空这些状态。SSH 断开后请保留标签页，恢复转发，再点击恢复进度。续玩时系统会松开按键，从存档处重新记录回退历史。

**保留回放**　单路或双路前进几帧后，按 `U` 将当前时间线导出为独立 HTML 回放，可以离线查看。要恢复可操作的物理仿真，需要实时服务中的快照。也可下载 JSON 轨迹数据用于分析。

## CPU 服务实际计算什么

- **V4.1 Flash** 在准备阶段提供任务预案记录。运行任务时不会向 Flash 发送请求。
- **JEPA** 在目标观测到达后计算预测误差。角色标识显示该误差参与了决策还是只用于观察。
- **Fast-RUA** 在输入匹配时可以提供缓存建议。顺序分歧、缓存未命中或几何否决都可能触发本地回退。其他任务可能只使用本地控制。
- **现场推理**默认关闭。本地运行 Fast-RUA 和 π₀.₅-JEPA 还需包外软件和上游权重。上述 CPU 流程无需这些依赖。读取历史建议与重新推理的成本应分开计算。

## 验证与排错

运行 `./studio doctor` 检查本地资源，`./studio doctor --live` 会额外检查运行中的服务，`./studio test` 用于仿真测试。[启动器](../studio)将日志保存在 `$EMBODIED_DATA/playground/logs/`。如何重新生成受控分支及哪些文件会被覆盖，见[模型指南](model-guide.zh-CN.md)。

| 现象 | 检查方法 |
|---|---|
| 安装时报告缺少资源或版本不符 | 检查 `EMBODIED_DATA`、资源包版本和 `playground/FILES.sha256`，排除多解压一层 `playground/` 的情况。不同版本使用独立数据目录。 |
| 浏览器连不上 | 在仿真主机运行 `./studio status`。核对转发两端的端口，默认端口对应日志为 `studio-7861.log`。 |
| 渲染较慢 | 实时仿真试 `#/go2?view=lite`，模型回放试 `#/models?case=shift-1&lite=1`。二维视图可减少浏览器的绘制工作。 |
| 能看录像却无法手控 | 检查运行环境与任务资源。LIBERO 实录回放和实时接管依赖不同。 |
| 没有匹配的缓存建议 | 检查页面上的输入匹配与回退提示。即使使用相同种子，手动干预也可能改变观测。 |

`./studio stop` 停止 tmux 服务，`./studio restart` 重新加载。两者都会中断该端口上的现有会话。前台运行时在对应终端按 `Ctrl+C`。复用第三方材料前请阅读[署名与范围说明](../AUTHORS.md)。
