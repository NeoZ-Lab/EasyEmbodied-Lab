# Contributing to EasyEmbodied Lab

**Author ZZH** · [中文](#中文) · [Project overview](README.md)

A useful first change can be as small as explaining one surprising vote. Pick a task you can reproduce on your machine.

| Change | Start with | Show in your review |
| --- | --- | --- |
| Make a lesson easier | [First Lab](first_lab/README.md) or [model guide](MODEL_GUIDE.en.md) | The confusing step, a clearer instruction in English and Chinese, and the expected output |
| Try a new observation rule | [Policy input](first_lab/policy.py) and [starter policy](first_lab/my_policy.py) | A comparison with the relevant constant rule, JEPA and the existing combination, including failures |
| Improve a physical experiment | [Panda Lab](panda_lab/README.md) | Seed, force, action, simulation version, measured outcomes and an unchanged control |
| Repair a learning entry | [List sources](learning/README.md) | Canonical repository name, numeric ID, prerequisites and one small bilingual exercise |

## Test the part you changed

Run commands from the repository root. The first command uses Python 3.10+ and the standard library. It checks the generated files, internal links, teaching records and offline tests. No network, GPU or Studio archive is required.

```bash
python tools/check.py
python tools/build_demo.py --check
python tools/build_learning.py --check
python tools/build_monitor.py --check
python vla_lab/check.py
```

Edit source files before rebuilding generated pages. The demo builder reuses the recorded packets inside `demo/index.html`. Keep that file until the new one is built. `python tools/build_learning.py` updates the two README tails and the offline checklist. Run `python tools/build_monitor.py` to rebuild the task 5 viewer from the checked-in measurements and CSV. The VLA study has its own [verification and build instructions](vla_lab/README.md). For browser work, test a narrow screen, keyboard playback, both languages and file access without a network.

After [Panda setup](panda_lab/README.md), run `python tools/check.py --physics` and `python -m panda_lab --all --workers 4 --strict`. For the example, regenerate the nine forces with the documented command and compare the outcomes. Use [`./lab check`](docs/libero.md) for the optional LIBERO environment. Use [`./studio test`](docs/studio.md) only with matching Studio assets.

## Keep comparisons fair

- State the observation time. Keep future observations, outcome files, scene labels, seeds and hidden simulator state out of a decision rule. Label privileged controllers.
- Match starts, actions, budgets and time limits. Do not treat repeated disturbances from one starting state as independent starts. Keep fitting, calibration and evaluation groups separate.
- Include a counterexample or failure analysis. Distinguish a recorded score, a fresh model call and a branch simulated after the decision. Report rescues, harm, abstentions and extra time.
- Link upstream sources, list versions and explain whether new data can be shared. Keep environments, keys, videos, private trajectories, third-party assets and model checkpoints out of Git. See [credits and terms](AUTHORS.md).

## 中文

优先从自己能复现的任务开始。可以修正一条教学说明、比较一个决策规则、改进物理分支实验，或修复一个学习仓库条目。面向读者的内容请同时维护英文和中文。

在仓库根目录运行 `python tools/check.py`，需要 Python 3.10+ 标准库。修改学习清单后运行 `python tools/build_learning.py`，更新两版 README 末尾和离线清单。修改演示源码后运行 `python tools/build_demo.py`，请保留旧的 `demo/index.html` 供生成器提取实录数据。修改任务 5 监控实录后运行 `python tools/build_monitor.py`。浏览器页面还要检查窄屏、键盘操作、中英切换和离线打开。

Panda 配置完成后运行 `python tools/check.py --physics`，另用上方命令复测全部物理分支。LIBERO 和 Studio 各有独立测试入口。提交实验时写明观测时间、初态、动作、预算、版本和复现命令。决策规则不能偷看未来观测、结果、初态编号和模拟器真值。使用真值的脚本策略要单独标记。按初态配对，区分拟合、校准和评测数据，报告救回、误伤、弃权、额外时延及反例。注明实录分数、现场推理和新运行的物理分支。

不要把环境、凭证、视频、私人轨迹、第三方资产或模型检查点提交到 Git。涉及新数据时请附来源、版本和可分发性说明，参见[作者与上游来源](AUTHORS.md#中文)。
