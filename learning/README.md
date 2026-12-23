# Study paths

**Author ZZH** · [中文](#中文) · [All 100 exercises](../README.md#100-learning-repositories)

Open [index.html](index.html) in your local copy. Select **First steps** for 31 exercises across ten stages, or **Grasp route** for nine stops. Search by number, repository name, technology or topic. Each external link opens the project's GitHub page. Checking a box stores the repository ID locally when browser storage is available. Moving the HTML file or using another browser can start a new checklist.

## Where to start

| Goal | Suggested order | Evidence you can bring back |
| --- | --- | --- |
| Learn a first policy | 001 → 003 → 004 → 005 → [First Lab](../first_lab/README.md) | A bar chart and a rule that changes one decision |
| Read a simulated arm | 011 → 012 → 013 → 034 → 035 → [Panda Lab](../panda_lab/README.md) | A pose, a target and two trajectories from the same state |
| Connect a ROS 2 system | 021 → 022 → 023 → 024 → 025 → 026 → 028 → 029 | A message trace and a transform chain. The other labs run without ROS. |
| Study legged robots | 041 → 042 → 046 → 047 → 048 → 049 | A velocity tracking plot and a fall count per route |
| Study learned control | 055 → 056 → 059 → 060 → 061 → 063 → 084 → 087 | A description of what the policy sees, predicts and executes |
| Investigate prediction and takeover | 073 → 074 → 080 → 090 → 092 → 094 → 098 → [VLA study](../vla_lab/README.md) | A prediction timeline and a matched table of rescues and harm |

Use upstream examples and documentation as references. You can read the model interfaces without buying hardware or downloading large weights. For exercise 004, filter [paired.csv](../vla_lab/paired.csv) by `level`, group by `mode` and sum `win`. Each level repeats the same 72 episodes per policy. Combining levels would overcount the trials.

## Maintaining the list

1. Edit [repositories.json](repositories.json). Use GitHub's canonical `owner/name` and numeric repository ID, keep a single action in each language and order items by prerequisites. The ID lets progress survive a rename or reordering.
2. Check public access, current ownership, documentation, licensing information and a plausible starting example. Replace moved or unavailable entries. Refresh the date in [stages.json](stages.json) after checking the full list.
3. Edit stage goals and suggested first steps there. Run `python tools/build_learning.py` from the repository root. Commit both README files and the portable HTML with the sources. Run `python tools/build_learning.py --check` to detect drift without a network connection. This command checks consistency only. It does not poll GitHub.

## 中文

本地打开 [index.html](index.html)，点击右上角「中文」。选「各阶段起步」可走 31 项精简路线，选「抓取实验」可走 9 项短路线。支持按编号、仓库名、技术和主题搜索。点击仓库名才会打开 GitHub。勾选进度保存在本地浏览器，换浏览器或移动文件后可能需要重新记录。[全部 100 个练习](../README.zh-CN.md#100-个学习仓库)也在中文首页末尾。

| 想学什么 | 建议顺序 | 做完留下什么 |
| --- | --- | --- |
| 第一条策略 | 001 → 003 → 004 → 005 → [第一课](../first_lab/README.zh-CN.md) | 一张对照图和一条改变选择的规则 |
| 仿真机械臂 | 011 → 012 → 013 → 034 → 035 → [Panda](../panda_lab/README.md#中文) | 一个位姿、一个目标和同初态下两条轨迹 |
| ROS 2 | 021 → 022 → 023 → 024 → 025 → 026 → 028 → 029 | 消息记录和坐标变换链。其他实验无需安装 ROS。 |
| 足式机器人 | 041 → 042 → 046 → 047 → 048 → 049 | 速度跟踪图和每条路线的跌倒次数 |
| 学习型控制 | 055 → 056 → 059 → 060 → 061 → 063 → 084 → 087 | 说明策略看见什么、预测什么、执行什么 |
| 预测与接管 | 073 → 074 → 080 → 090 → 092 → 094 → 098 → [VLA 实验](../vla_lab/README.md#中文) | 一张预测时间线和配对的救回、误伤表 |

算力有限时可先看接口和上游示例。第 004 题可用 [paired.csv](../vla_lab/paired.csv)，选一个 `level`，按 `mode` 分组，对 `win` 求和。不同预算重复使用同样的 72 局，不能把它们加起来当作独立样本。

维护时修改 [repositories.json](repositories.json) 和 [stages.json](stages.json)，保留 GitHub 的规范名称、数字 ID、双语练习和先后顺序。核对整份清单后再更新核对日期。在仓库根目录运行 `python tools/build_learning.py`，会同步生成两版首页和离线页。`python tools/build_learning.py --check` 只核验本地一致性，不联网检查 GitHub。
