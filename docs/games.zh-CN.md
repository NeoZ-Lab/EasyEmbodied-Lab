# 男模女模向前冲

**EasyEmbodied Lab · 作者 ZZH** · [English](games.md) · [项目首页](../README.zh-CN.md) · [打开游戏厅](../demo/games/index.html)

十台 G1 同时起跑，22 米后前两名只差一个物理步。把它们换到对方的赛道，结果会变吗？

![Go2 经过横移挡板，G1 双手开门。](media/model-rush.webp)

## 先看一场

解压仓库，在支持 JavaScript 和 gzip 解压的近期浏览器中打开 [demo/games/index.html](../demo/games/index.html)。保留相邻的 CSS 和 JS 文件。页面默认中文，点右上角 EN 可切换英语。WebGL 2 提供三维画面，无法使用时切到俯视简图。

- **精选对局**有五场 API 实录。选「峡谷岔路」看 ChatBIT 以 0.090 秒险胜。选「水上总决赛」，点 20.384 秒的右手事件，近看两只手先后按下按钮。
- **进阶十模联赛**和**经典十模联赛**各跑五场，使用同一批十个模型。点「联赛对比」看积分和完赛数，点「终点判读」查看过线细节。向下滚动查看总积分，点分场成绩可跟拍该选手最后两秒。
- 点选手跟拍，点「转播」回到同场视角。拖动画面转动镜头，双击复位。空格播放，左右键跳 2 秒，数字键 1–4 换机位。点「关键时刻」或拖时间轴定位。
- 「指令回看」把模型拿到的观测、可选工具、返回编号、实际指令和本轮推进距离放在一起。网页按 25 Hz 记录的关节姿态插值，机关和判线用原始物理时刻。播放和导入 JSON 都不会调用 API。

## 经典五场

| 赛道 | 机型 | 怎么过 |
| --- | --- | --- |
| 激浪摆阵 `surf` · 15 m | Go2 或 G1 | 两道挡板分别以 6.4 和 5.2 秒为周期横移。选左右空隙，最后可以绕行踩板或直行借门。 |
| 峡谷岔路 `canyon` · 15 m | Go2 或 G1 | 连续三座偏心岛。看两侧净宽和自己所在的位置，决定是否横穿跑道。 |
| 触灯疾走 `signal` · 14 m | G1 | 两次单手开门，中间穿过横移挡板。左手按左键或右手按右键，压下至少 9 mm。 |
| 拨杆开闸 `locks` · 15 m | G1 | 绕过岔路岛，用对应的手推转左侧或右侧铰接拨杆至少 0.12 rad，再抢联动门。 |
| 水上总决赛 `final` · 18 m | G1 | 横移、分岔、双手按键、联动门。可以双手同按或先左后右，每只手都要让对应按键达到 9 mm。 |

手部关卡逐道解锁。G1 的橡胶手必须碰到本方对应机关，且关节行程达标。两手分开计数，失败后可以调整站位重试。联动闸门由所有道共用，任一选手接触本方踏板并压下超过 2.9 mm 就能触发。经典赛升至 1.61 m 以上后放行 6 秒。过门时防夹，落下后可以再次踩板。

同一局用同款机器人和同一套工具。在同一个 MuJoCo 世界站稳半秒，再同帧起跑。选手每 2 秒按当前观测同时决策。模型等待时间单列，所有机关也会暂停。每台可冲刺一次，4 秒内前进指令上限从 0.60 提到 0.85 m/s。真实速度取决于步态和碰撞。靠近路口会锁定路线。

摔倒或越界只将失误方送回上一检查点，停 2 秒，已用冲刺不返还。60 秒内依次过关，躯干根节点先过线者胜。Go2 每 5 ms 判线，G1 每 2 ms 判线，同一物理步过线并列，超时记 DNF。其余选手继续跑到完赛或超时。

## 进阶五场

进阶赛仍限 60 秒，每台只有一次 4 秒冲刺。新增的转轴、桥板和货车都在 MuJoCo 中运动。回放读取物理记录的关节角、位置和触发时刻。

| 赛道 | 机型 | 怎么过 | 十模联赛完赛 |
| --- | --- | --- | ---: |
| 云桥险渡 `skyway` · 18 m | Go2 或 G1 | 三段 2.56 m 断桥。0.64 m 窄桥会横移，0.88 m 宽桥固定。看横风方向，提前对准落脚点。 | 8/10 |
| 逆旋风车 `vortex` · 19.5 m | Go2 或 G1 | 两根反向旋转的扫杆夹着重摆。常规路线在入口等空档，选抢过就直接迎上。末关放行 3.4 秒。 | 4/10 |
| 钟摆密令 `cipher` · 18 m | G1 | 一条灯先按、两条灯后按。第一扇门先右后左，第二扇门相反。按错会亮红灯，1.8 秒后才能重试。两道门之间还要躲重摆、过偏心岛。 | 2/10 |
| 重载码头 `freight` · 19.8 m | G1 | 双手都得碰到车把，把无动力轨道车推满 1.30 m。选绕行侧，过扫杆、拨杆和联动门。 | 9/10 |
| 深水总决战 `summit` · 22 m | G1 | 躲重摆，过横移桥，按序解锁，推车入坞，最后在 3.8 秒窗口内抢门。 | 4/10 |

## 判线和换道复核

「终点判读」显示躯干根节点到终点的有符号距离。普通画面每 40 ms 一帧，判线用物理引擎原始步长。实录的高频距离来自相同初态和已录决策的重新仿真，加入前核对所有采样姿态、观察、机关事件和成绩。时间以仿真时钟为准。

深水总决战在 51.744 秒时，Qwen3 8B 已越线 0.247 mm，ChatBIT 30B 还差 0.173 mm，下一步在 51.746 秒越线。表中的「互换前两名」和「全部逆排」只调换道次并重放原指令，不再次请求模型。前者仍是 Qwen3 8B 先到，后者则是 ChatBIT 30B 在 51.740 秒先到。复核不计分。胜差接近一个物理步，这次结果对排道敏感。

## 机器人外观

游戏使用与比赛一致的 Go2 和 G1 关节树。浏览器按 [MuJoCo 视觉网格](../tools/build_race_meshes.py) 的局部位置与旋转装配 33 个 Go2 和 29 个 G1 可见部件。近景分别约 11.85 万和 11.93 万个三角面，全景切换至轻量网格。G1 采用 23 自由度、固定橡胶手配置，可对照[宇树的 G1 模型定义](https://github.com/unitreerobotics/unitree_ros/blob/master/robots/g1_description/g1_23dof.xml)。传感器安装位的深色内衬、队色及悬浮名牌只参与显示。原始网格、策略权重和碰撞定义未改动。[显示数据](../demo/games/geometry.js)和单文件导出均保留上游署名和许可，含来自 [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie/blob/fb36886b3023db08c198264e1e9956ab202c3e3b/unitree_go2/LICENSE) 的 [Go2 网格声明](../demo/games/LICENSE-Go2.txt)。

## 自己参赛

有完整 Studio 环境时，沿用 `EMBODIED_DATA`，点 Studio 导航栏的「游戏」或直接运行 `./studio games serve`。新安装可用 Linux、Bash、Python 3.12 和 uv，从仓库根目录运行以下命令。

```bash
export EMBODIED_DATA="$PWD/../easyembodied-games-data"
./studio games setup
./studio games serve
```

打开 `http://127.0.0.1:7880/games/`。远程机器可用 SSH 的 `-L 7880:127.0.0.1:7880` 转发。点「新建比赛」，选择「我来指挥」和至少一名对手。每轮选择同一份工具菜单里的一个动作。可以拖时间轴回看，比赛结束后点「保存回放」。

在「新建比赛」中选择单场、「经典五场」、「进阶五场」或「十场全能赛」。每组前两场用 Go2，后三场换 G1，每场结束后点「下一场」。浏览器中的新比赛保存在当前页面里，刷新前请下载想保留的场次。

独立安装只下载 [Go2 Atomic Skills 固定提交](https://github.com/SafeRoboticsLab/go2_atomic_skills/tree/ce0169d179525c72c712df8e62475e2a0536d124) 和 [Unitree RL Gym 固定提交](https://github.com/unitreerobotics/unitree_rl_gym/tree/276801e46c5d433564f24658bac64f254b7d2d4b) 的所需文件，含两份上游许可证。安装器核验 52 个文件，共约 47 MiB。另需 Python 依赖和一次性转换用的 CPU PyTorch。已有含 torch 和 NumPy 的 Python 时，可先设置 `GAMES_EXPORT_PYTHON` 为其绝对路径。比赛只需 CPU，无需完整版 Studio 资源包。

如本地已有匹配的 `go2_atomic/` 和 `unitree_rl_gym/` 两个源目录，可用 `./studio games setup --from-dir /path/to/deps`。依赖仍需本地 uv 缓存或可访问的软件源。用 `python3 -B -S tools/game_assets.py check` 核对原始文件。

## 让模型上场

普通启动只提供真人和四种规则选手。需要实调时，在仿真主机的终端设置网关变量，密钥只交给服务端。沿用平台的 [HTTPS 网关](../inference/deepseek_client.py)，要求 OpenAI 风格的 `/v1/models` 和 `/v1/chat/completions`，443 端口。替换示例地址。

```bash
export EASYEMBODIED_FLASH_BASE_URL=https://your-gateway.example/v1
read -rsp 'API key: ' EASYEMBODIED_FLASH_API_KEY
export EASYEMBODIED_FLASH_API_KEY
./studio games models
./studio games models --probe
./studio games serve --online
```

`models` 查询目录，排除已知语音、检索和 OCR 项。加 `--probe` 会向每个候选模型实际发送一道动作题。每个 API 模型每场最多收到 30 次推理请求，十场全能赛最多 300 次，加换道复赛后上限翻倍。在线服务只监听本机回环地址，同一机器的其他用户也可能访问该端口，请在可信主机上运行。默认每轮共同期限 45 秒，可用 `--timeout` 修改。格式错误、超时、截断时停一轮并记录原因，未用规则选手代答。网络失败也可能产生用量。页面显示网关返回的版本标识，不能用它证明权重身份。

## 命令行和复核

```bash
./studio games courses
./studio games race --course final --players pilot,scout,rival,surfer --seed 3
./studio games race --course canyon --robot g1 --players pilot,scout --swap
./studio games race --online --players qwen3.8-27b,deepseek-v4.1-flash --course locks
./studio games race --online --players all --course hard --seed 102 --out "$EMBODIED_DATA/games/advanced-102"
```

最后两条会使用已配置的 API。每局支持 2–12 名不同选手。筛选后的目录含 2–12 个兼容对话模型时可用 `--players all`。其他情况请用逗号分隔选定的模型 ID。用 `--course classic` 跑经典五场，`--course hard` 跑进阶五场，`--course all` 连跑十场。用 `--swap` 在同一初始条件下反向排道复赛。每次运行保存到新目录，含逐场 JSON、`standings.json` 和可单独复制的 `index.html`。最后一条命令完成后，用 `./studio games replay "$EMBODIED_DATA/games/advanced-102/01-skyway.json" --out "$EMBODIED_DATA/games/skyway.html"` 可重新打包首场比赛。杯赛每领先一名对手得 1 分，同步过线各得 0.5 分，DNF 得 0 分。同分再比较完赛数和第一名次数。

两组联赛都使用种子 102，前两场 Go2，后三场 G1。经典赛中，网关共接受 908 次有效选择，50 次出发有 49 次完赛。DeepSeek V4.1 Flash 得 36 分，DeepSeek V4 Flash 得 31.5 分，Qwen3 32B 得 31 分。盘古在激浪摆阵复位后未能按时完赛。

进阶赛 1,313 次决策中，1,308 次有效、3 次超时、2 次格式错误。27/50 完赛，复位 26 次。前三名为 DeepSeek V4.1 Flash 30.5 分、ChatBIT 30B 27 分、Qwen2.5 14B 23 分。第三场首次运行在 26 秒中断，计分采用相同条件下完整重跑的一局。经典赛沿用原实录，进阶赛还修正了旧系统提示固定写 Go2 的问题，并补充了机关状态。两组是各一次的实赛，不能单独归因于难度或推断通用模型能力。

| 共同工具 | 输入和动作 |
| --- | --- |
| [RUA 风格技能调用](../easyembodied/games/skills.py) | 根据关卡、位置、路线锁定与冲刺余量生成合法技能。所有模型都返回编号。这里的 RUA 是技能调用接口，未加载抓杯实验的 Fast-RUA 模型。 |
| [SLAM](../playground/race/navigation.py) | 用带偏差的速度计、已知航向和可见地标的相对距离与方位做平面 EKF-SLAM，同时估计机器人位置和未知地标位置。 |
| [赛道 VLA](../playground/race/navigation.py) | 48×48 双通道俯视语义图显示青色和橙色赛标。小型条件回归策略根据颜色指令预测前进、横移速度。首次调用在 CPU 上用 4,096 个合成示范拟合。词表仅覆盖赛标跟踪。 |
| [RL 步态与传统控制](../playground/race/gait.py) | 50 Hz 的 Go2 PPO 或 G1 LSTM 步态接收限速、横移和转向命令。每台保留独立历史，所有关节写入后统一步进。G1 另用关节反馈、[伸手控制](../playground/race/hands.py)和实际接触复核。 |

只核对文件可运行 `python3 -B -S tools/build_races.py`，加 `--league` 核对经典联赛，`--hard` 核对进阶赛，加 `--export OPEN.html` 将三组实录合成一个独立网页。以下命令会用已记录的工具编号重新运行物理仿真，逐轮比对观测、事件、成绩和采样姿态，不再请求模型。使用完整 Studio 时把 `games/venv` 换成 `playground/venv`。

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
py="$EMBODIED_DATA/games/venv/bin/python"
"$py" -B tools/build_races.py --simulate
"$py" -B tools/build_races.py --league --simulate
"$py" -B tools/build_races.py --hard --simulate
"$py" -B -m playground.race.navigation
```

维护者可在已有原始机器人资源且装有 `fast-simplification` 的 Studio 环境运行 `python -B tools/build_race_meshes.py --check`，检验显示网格。重建进阶数据时，`tools/build_races.py --hard --finish-samples --review-lanes` 会重新运行物理并更新该组回放。

在独立的 1,024 个合成输入上，VLA 对参考速度的前进、横向平均绝对误差分别约 0.00045、0.00294 m/s。交换颜色指令后分别约 0.695、0.306 m/s。这项检查衡量的是色标跟踪。所有实验均为仿真。
