# Contributing to EasyEmbodied Lab

**Author ZZH** · [中文](#中文) · [Project overview](README.md)

Pick a task you can run locally. If one vote surprised you, explaining why the robot followed it makes a useful first contribution.

| Change | Start with | Show in your review |
| --- | --- | --- |
| Make a lesson easier | [First Lab](first_lab/README.md) or [model guide](docs/model-guide.md) | The confusing step, a clearer instruction in English and Chinese, and the expected output |
| Try a new observation rule | [Policy input](first_lab/policy.py) and [starter policy](first_lab/my_policy.py) | A comparison with the relevant constant rule, JEPA and the existing combination, including failures |
| Improve a physical experiment | [Panda Lab](panda_lab/README.md) | Seed, force, action, simulation version, measured outcomes and an unchanged control |
| Repair a learning entry | [List sources](learning/README.md) | Canonical repository name, numeric ID, prerequisites and one small bilingual exercise |

## Test the part you changed

Run these checks from the project root. The first command checks generated files, links and saved results, then runs the offline tests. Python 3.10 or later is enough. You don’t need a network connection, GPU or Studio assets.

```bash
python tools/check.py
python tools/build_demo.py --check
python tools/build_learning.py --check
python tools/build_monitor.py --check
python vla_lab/check.py
```

Edit the source of each page, then rebuild it. The [grasp demo](demo/index.html) keeps its recorded examples inside the generated HTML. Leave that file in place when you run `python tools/build_demo.py`.

- `python tools/build_learning.py` updates the final section of both READMEs and the offline checklist.
- `python tools/build_monitor.py` rebuilds the task 5 viewer from the saved measurements and CSV.
- To check a new chart, run `python3 -B -S -m easyembodied.workbench --study studies/summary.json --export result.html` with a fresh output name. Compare it with [the published page](studies/index.html).
- For VLA records, follow the [verification and build instructions](vla_lab/README.md).

Try the page on a narrow screen, test keyboard playback, switch languages and open it with the network off.

After [Panda setup](panda_lab/README.md), run `python tools/check.py --physics` and `python -m panda_lab --all --workers 4 --strict`. For the example, regenerate the nine forces with the documented command and compare the outcomes. Use [`./lab check`](docs/libero.md) for the optional LIBERO environment. Use [`./studio test`](docs/studio.md) only with matching Studio assets.

## Write for someone running the experiment

Name the observation, the decision and its consequence. For example, “Fast-RUA picked the old position both times. The arm followed that advice and missed the cup.” Someone reading that sentence can find the two votes and check the outcome. Keep the command, units and sample size close to the result. Say what ran live and what came from an earlier run. Update English and Chinese together, using the button names readers will see.

## Keep comparisons fair

- State the observation time. Keep future observations, outcome files, scene labels, seeds and hidden simulator state out of a decision rule. Label privileged controllers.
- Match starts, actions, budgets and time limits. Do not treat repeated disturbances from one starting state as independent starts. Keep fitting, calibration and evaluation groups separate.
- Include a counterexample or failure analysis. Distinguish a recorded score, a fresh model call and a branch simulated after the decision. Report rescues, harm, abstentions and extra time.
- Link upstream sources, list versions and explain whether new data can be shared. Keep environments, keys, videos, private trajectories, third-party assets and model checkpoints out of Git. See [credits and terms](AUTHORS.md).

## 中文

先选一个在你电脑上能跑的任务。比如有一局模型明明选错了，控制器却采纳了它的建议。把这件事说清楚，就是一份有用的贡献。你也可以改一条规则、加一个仿真对照，或修正学习清单中的条目。

写说明时，想想读者手边能看到什么。「Fast-RUA 两次都选了旧位置。机械臂照着抓，没抓住。」读到这里，别人就知道要去哪里看投票、核对哪个动作。结果旁边写清样本数、单位和复现命令。回放里看到的回答和这次新算的预测要分开写。中英文一起改，按钮名称和界面保持一致。

在项目根目录运行 `python tools/check.py`，用 Python 3.10 及以上版本的标准库就够了。修改网页时先改源文件，再重新生成页面。

- 改了学习清单，运行 `python tools/build_learning.py`。两版 README 末尾和离线清单会一起更新。
- 改了抓杯演示，运行 `python tools/build_demo.py`。保留旧的 `demo/index.html`，生成器要从里面读取原始记录。
- 改了任务 5 的监控页，运行 `python tools/build_monitor.py`。
- 想核对研究图表，可以执行 `python3 -B -S -m easyembodied.workbench --study studies/summary.json --export result.html`，用一个没用过的文件名导出，再和[现有页面](studies/index.html)比较。

最后用窄屏打开，试一下键盘快捷键、语言切换和断网访问。

配置好 Panda 后，运行 `python tools/check.py --physics`，再用英文部分列出的命令复测所有抓取动作。LIBERO 和 Studio 有各自的测试命令。

提交实验时写明机器人什么时候看到了什么、从哪里开始、能做哪些动作、调用预算和时限分别是多少。附上软件版本和复现命令。策略不能偷看未来观测、结果文件、起点编号或仿真器里的隐藏状态。确实用到仿真真值的脚本要单独标明。

用同一个起点比较不同策略。同一起点换几种干扰，仍然只算一个起点。训练、校准和评测数据要分开。把挽回的失败、原本能成功却被打断的回合、放弃干预的次数、额外耗时和反例都报出来。告诉读者哪些分数来自记录，哪些模型或仿真是这次重新跑的。

不要把环境、凭证、视频、私人轨迹、第三方资产或模型检查点提交到 Git。涉及新数据时请附来源、版本和可分发性说明，参见[作者与上游来源](AUTHORS.md#中文)。
