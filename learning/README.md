# Study paths

**Author ZZH** · [中文](#中文) · [All 100 exercises](../README.md#100-learning-repositories)

For a short introduction, open [index.html](index.html) and choose **Grasp route**. Those nine exercises follow a cup from its first measurement to a decision about whether to look again. If you’d like to sample all ten stages, **First steps** picks 31 exercises.

Search by number, repository name, technology or topic. Each name links to GitHub. When local storage is available the browser saves the IDs of projects you check off. Moving the HTML file or changing browsers may start a new checklist.

## Where to start

| I want to… | Try these in order | What to check when you finish |
| --- | --- | --- |
| Learn a first policy | 001 → 003 → 004 → 005 → [First Lab](../first_lab/README.md) | A bar chart and a rule that changes one decision |
| Read a simulated arm | 011 → 012 → 013 → 034 → 035 → [Panda Lab](../panda_lab/README.md) | A pose, a target and two trajectories from the same state |
| Connect a ROS 2 system | 021 → 022 → 023 → 024 → 025 → 026 → 028 → 029 | A message trace and a transform chain. The other labs run without ROS. |
| Study legged robots | 041 → 042 → 046 → 047 → 048 → 049 | A velocity tracking plot and a fall count per route |
| Study learned control | 055 → 056 → 059 → 060 → 061 → 063 → 084 → 087 | A description of what the policy sees, predicts and executes |
| Investigate prediction and takeover | 073 → 074 → 080 → 090 → 092 → 094 → 098 → [VLA study](../vla_lab/README.md) | A prediction timeline and a matched table of rescues and harm |

You can start with the example code and model interfaces without buying hardware or downloading weights.

In exercise 004, open [paired.csv](../vla_lab/paired.csv). Pick one `level`, group the rows by `mode` and sum `win`. Each policy sees the same 72 episodes at every budget. If you add the budgets together you’ll count the same episodes more than once.

## Maintaining the list

1. Edit [repositories.json](repositories.json). Use GitHub's canonical `owner/name` and numeric repository ID, keep a single action in each language and order items by prerequisites. The ID lets progress survive a rename or reordering.
2. Check public access, current ownership, documentation, licensing information and a plausible starting example. Replace moved or unavailable entries. Refresh the date in [stages.json](stages.json) after checking the full list.
3. Edit stage goals and suggested first steps there. Run `python tools/build_learning.py` from the repository root. Commit both README files and the portable HTML with the sources. Run `python tools/build_learning.py --check` to detect drift without a network connection. This command checks consistency only. It does not poll GitHub.

## 中文

想先看懂抓杯实验？在本地打开 [index.html](index.html)，点右上角「中文」，再选「抓取实验」。沿着 9 道题做下去，你会看到模型如何根据观测给出动作建议。想每个方向都试一试，选「各阶段起步」，十个阶段一共 31 题。[全部 100 个练习](../README.zh-CN.md#100-个学习仓库)也列在中文首页末尾。

可以按编号、仓库名、技术或主题搜索。点仓库名才会打开 GitHub。进度存在当前浏览器里，换浏览器或移动文件后，之前的勾选可能就看不到了。

| 想学什么 | 建议顺序 | 做完以后，试着检查一下 |
| --- | --- | --- |
| 第一条策略 | 001 → 003 → 004 → 005 → [第一课](../first_lab/README.zh-CN.md) | 一张对照图和一条改变选择的规则 |
| 仿真机械臂 | 011 → 012 → 013 → 034 → 035 → [Panda](../panda_lab/README.md#中文) | 一个位姿、一个目标和同初态下两条轨迹 |
| ROS 2 | 021 → 022 → 023 → 024 → 025 → 026 → 028 → 029 | 消息记录和坐标变换链。其他实验无需安装 ROS。 |
| 足式机器人 | 041 → 042 → 046 → 047 → 048 → 049 | 速度跟踪图和每条路线的跌倒次数 |
| 学习型控制 | 055 → 056 → 059 → 060 → 061 → 063 → 084 → 087 | 说明策略看见什么、预测什么、执行什么 |
| 预测与接管 | 073 → 074 → 080 → 090 → 092 → 094 → 098 → [VLA 实验](../vla_lab/README.md#中文) | 一张预测时间线和配对的救回、误伤表 |

现在没有机器人或显卡也可以先看代码，找出模型接收哪些输入、输出什么动作。

比如第 004 题，打开项目自带的 [paired.csv](../vla_lab/paired.csv)。先选定一个 `level`（预算），再按 `mode`（策略）分组，把每组的 `win` 加起来。每换一种预算，都要把同样的 72 局再算一遍。如果把不同预算下的结果加在一起，就把同一局重复算了。

维护时修改 [repositories.json](repositories.json) 和 [stages.json](stages.json)，保留 GitHub 的规范名称、数字 ID、双语练习和先后顺序。核对整份清单后再更新核对日期。在仓库根目录运行 `python tools/build_learning.py`，会同步生成两版首页和离线页。`python tools/build_learning.py --check` 只核验本地一致性，不联网检查 GitHub。
