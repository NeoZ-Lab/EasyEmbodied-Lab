# EasyEmbodied Lab

**From simulation basics to frontier research** · Author **ZZH** · [简体中文](README.zh-CN.md)

[Experiments](#experiments) · [Games](#games) · [Demo videos](#demo-videos) · [Try it](#try-it) · [Results](#results) · [Behind the decision](#behind-the-decision) · [Roadmap](#roadmap) · [Tutorials](#tutorials) · [100 learning repositories](#100-learning-repositories)

EasyEmbodied Lab lets you test robot policies in simulation. Try two actions from the same starting state and see which one helps the robot finish the task.

[Download the ZIP](https://github.com/NeoZ-Lab/EasyEmbodied-Lab/archive/refs/heads/main.zip) and extract it. Open [`demo/index.html`](demo/index.html) to try a grasp or [`studies/index.html`](studies/index.html) to compare **13 experiments across 38 tables**. Both pages work offline without a GPU or API key.

## Experiments

The tray slides **34 mm** as the gripper approaches the cup. **Should the arm trust its first reading or measure again?**

[![Franka Emika Panda on the left and Seeed reBot Arm B601-DM on the right. Both miss at the old position, then pick up the cup after a new scan.](docs/media/videos/panda-rebot.webp)](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/panda-rebot.mp4)

[**Watch both arms · 16 s**](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/panda-rebot.mp4) · [Run the comparison on CPU](docs/tray-shift.md) · [Render a frame](docs/simulation-films.md)

**Franka Emika Panda** is on the left and **Seeed reBot Arm B601-DM** on the right. Watch the rim. On the first attempt, each arm puts one finger inside the cup. From the same MuJoCo checkpoint for each arm, a fresh scan lets both lift the cup and set it on the coaster. The preview runs at 2× speed.

In a **separate [Panda experiment](panda_lab/README.md)**, trusting the old position worked in **17 of 24** moving-cup trials. Using JEPA prediction error to decide when to look again worked in **24 of 24**. Checking every time also worked in all 24. How many checks could we have skipped? [See the model inputs and decisions](docs/media/decision-en.png).

| Experiment | What you can change | What we observed |
| --- | --- | --- |
| [Fast-RUA and JEPA](docs/rua-calibration.md) | Compare two ways of deciding when to check the cup position. | Both methods succeeded on all 120 starts. Fast-RUA with cup displacement in the prompt needed **92** checks after calibration. A calibrated JEPA threshold needed **58**. |
| [V-JEPA 2.1](docs/jepa-forecast.md) | Predict where the cup surface will move in 480 ms using four camera frames. Compare with a pixel baseline. | On 320 cases, the mean position error was **3.22 mm** with V-JEPA and **2.60 mm** with pixels. |
| [SmolVLA camera test](docs/vla-inputs.md) | Keep the instruction and noise fixed. Mask the front camera, then the wrist camera. | We compared the first 10 predicted commands on each of 24 frames. The gripper command changed sign **17/240** times with the front camera masked and **89/240** with the wrist camera masked. We didn’t execute these commands. |
| [SmolVLA in LIBERO](docs/vla-study.md) | Replan after 5, 10 or 25 commands and let the robot execute them. | All three settings succeeded **8/12** times. Going from 10 to 25 fixed one failure and introduced another. |
| [OpenPI checkpoints](docs/pi-study.md) | Run π₀.₅ and π₀.₅-JEPA on the same six starts, with and without a brief camera obstruction. | **10/12** vs **12/12**. Both gains came from reset index 42. The checkpoints differ in more than JEPA. |
| [G1 piano retries](docs/piano-rl.md) | Drop a command or jam a key. Compare a frozen GRU, a PPO retry policy and a rule using contact and time. | GRU-17 passed **279/384** stress tests. With PPO it passed **380/384** per seed. The simple rule matched PPO’s actions across all three training seeds. |

The [interactive charts](studies/index.html) show recorded results. To change the inputs or run the models yourself, follow the linked protocols. [Explore all eight independent GPU studies](docs/phase4.md#read-the-experiments-separately) · [Summary data](studies/summary.json)

## Games

**Model Rush · 男模女模向前冲** puts 2–12 robots on the same starting line. Ten models steer Go2 and G1 across ten courses. In the expert final two robots hit the treadles together and finished just **2 ms apart**.

[![Named Go2 and G1 racers tackle moving bridges, a trolley and a two-hand lock.](docs/media/model-rush.webp)](demo/games/index.html)

[Download the ZIP](https://github.com/NeoZ-Lab/EasyEmbodied-Lab/archive/refs/heads/main.zip), extract it and open `demo/games/index.html`. Select **EN**. The same ten API models finished **49/50** starts in the classic cup and **27/50** in the expert cup. Open **Finish judge** to step through the crossings and see what happens when every lane is reversed. [All 15 recordings work offline](demo/games/README.md).

To drive a robot yourself or run new model races, use [the game guide](docs/games.md). The standalone CPU setup works without the full Studio archive.

## Demo videos

Click a preview to open or download the MP4. In the two clips marked ♫, G1 reads a score and plays with both hands. Its controller checks how far each key travels. The audio follows the simulated keystrokes.

| [**G1 plays Refraction** · 22 s ♫](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/g1-refraction.mp4) | [**Go2 holds the gate for G1** · 17 s](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/go2-g1-gate.mp4) |
| :--- | :--- |
| [![G1 shifts both hands from white to black keys on a piano](docs/media/videos/g1-refraction.webp)](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/g1-refraction.mp4) | [![Go2 returns to the pressure plate and G1 walks under the gate to the switch](docs/media/videos/go2-g1-gate.webp)](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/go2-g1-gate.mp4) |
| G1 plays G5 80 ms late. When the next jam lasts longer, it skips F♯4 to catch the next beat. | When Go2 steps off the plate, the gate closes. Go2 steps back on so G1 can get through and press the switch. |
| [**G1 checks its grip** · 16 s](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/g1-grip-check.mp4) | [**G1 rights a fallen cup** · 25 s](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/g1-cup-recovery.mp4) |
| [![A blocked gripper closes around a cup before lifting it off the shelf](docs/media/videos/g1-grip-check.webp)](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/g1-grip-check.mp4) | [![G1 grasps a fallen cup from the side and turns its wrist to stand it upright](docs/media/videos/g1-cup-recovery.webp)](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/g1-cup-recovery.mp4) |
| At **0:06** JEPA detects an unexpected grip. Fast-RUA suggests holding for another 0.72 s. The controller checks the position of the jaws and cup before accepting. [See both votes](docs/model-guide.md#a-field-guide-to-the-eight-examples). | A door handle blocks G1’s wrist. G1 slides the door aside, grips the cup from the side and turns it upright. |
| [**G1 plays Four Octaves** · 16 s ♫](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/g1-four-octaves.mp4) | [**Panda closes the door again** · 29 s](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/panda-kitchen.mp4) |
| [![The two hands start far apart and meet in the middle of a piano keyboard](docs/media/videos/g1-four-octaves.webp)](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/g1-four-octaves.mp4) | [![Panda puts a cup on the coaster and closes a sliding cabinet after it bounces open](docs/media/videos/panda-kitchen.webp)](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/panda-kitchen.mp4) |
| Follow the lit keys as both hands cover all 49 pitches from E2 to E6. | JEPA triggers a rescan when the tray slips. After the door bounces open, Panda closes it without moving the cup. |

The six clips above use recorded Studio poses. The grip check pauses for two seconds at the decision. We shortened the fallen-cup sequence. Open [`demo/videos.html`](demo/videos.html) in the extracted folder for all seven films, chapter jumps and commentary in English and Chinese. In the tray experiment, switch between A and B at **3.84 s** to compare finger positions. [How the scenes were made](docs/simulation-films.md).

## Try it

| What you want to run | Entry point | What you’ll need |
| --- | --- | --- |
| Replay a grasp or inspect a handoff | [Eight grasp cases](demo/README.md) · [VLA decisions](vla_lab/analysis.html) · [Verification guide](vla_lab/README.md) | A browser. The VLA comparison covers 13 policies and 11 budgets on 72 recorded LIBERO episodes. |
| Simulate a new grasp or piano phrase | [Panda Lab](panda_lab/README.md) · [G1 piano](docs/piano-setup.md) · [Five-key policy](examples/keys.py) | CPU, MuJoCo and the robot files. After Panda setup, run `python -m panda_lab`. |
| Change a camera input or instruction | [Live SmolVLA](docs/vla-live.md) | CPU, local weights and saved observations. You get fresh predictions without moving the arm. |
| Run a VLA in closed loop | [LeRobot + LIBERO](docs/lerobot-libero.md) · [Original LIBERO runner](docs/libero.md) | After setup, run `tools/research.sh libero`. The separate Linux runner uses `./lab setup` for a scripted baseline and offers GPU inference. |
| Train and compare policies | [Workbench](docs/phase4.md) · [G1 imitation](docs/pianobc.md) · [Panda intervention model](docs/intervention.md) | Local demonstrations, robot assets and trained weights. Compare commands with executed actions from the same start. |
| Use the full Studio | [Studio and SSH guide](docs/studio.md) | Try quadruped navigation, humanoid manipulation, housework or piano. The separate 978 MiB research archive has no public download yet. |

You can run [Fast-RUA input tests](docs/rua-study.md), [V-JEPA risk prediction](docs/jepa-study.md) and [piano PPO](docs/piano-rl.md) independently. Only the full Studio requires the separate archive. [Setup checks](docs/results.md) · [Upstream projects](docs/ecosystem.md) · [Data and training](docs/training.md)

## Results

These additional comparisons use the same starts for each policy within a row. The videos above show selected cases.

| Experiment | What happened |
| --- | --- |
| Panda grasp | When the cup moved, reusing its position worked **17/24** times. JEPA with Fast-RUA scored **23/24**. Both JEPA alone and always looking again reached **24/24**. With a stationary cup at those same 24 starts, all four methods succeeded every time. |
| G1 grasp | Across 12 starts and 5 conditions, the geometry rule and the model with geometry checks chose the same action every time. Both scored **60/60**. |
| [G1 piano](docs/piano-setup.md) | With the fourth note blocked for six ticks, limiting retries gave **0.9677** onset F1. Continuing to retry gave **0.9375**. Both passed, but the second policy played an extra late note. |
| [SmolVLA setup check](docs/results.md) | On task 0 of Spatial, Object, Goal and LIBERO-10, SmolVLA succeeded **5/5, 4/5, 5/5 and 2/5** times. This checks four individual tasks. |
| LIBERO Spatial, 72 development episodes | Letting the VLA continue gave **49/72** successes. With no limit on handoffs, P3 rescued 6 failures and spoiled 17 successes, finishing at **38/72**. |
| [LIBERO Spatial, task 5](docs/libero.md#what-the-monitor-actually-did) | On 3 separate starts, the adaptive monitor raised three alarms, made six Fast-RUA calls and triggered two inspections. With recovery on or off the robot succeeded **8/9** times. |

One optional [scheduling experiment](docs/amma.md), Adaptive Multi-Model Agent (AMMA), asks when it’s worth consulting another model. AMMA called State-JEPA on 95 of 624 trials and succeeded 623 times. Local control also succeeded 623 times. In a separate test with only displacement as input, a plan prepared by Qwen saved 63 rescans. A simple table made the same choices. You can use the rest of the lab without AMMA.

Some conditions reuse the same starts. We haven’t established that these results carry over to new tasks or real robots. [Check the VLA records](vla_lab/README.md) · [Read the protocol](docs/architecture.md)

## Behind the decision

| Component | Its job | Where you can see it |
| --- | --- | --- |
| V4.1 Flash | Choose which parts of the task to leave alone during recovery. | The demo reads two recorded choices. Flash selected `protect_progress` in both orders, the same plan the local controller would use. |
| Joint-embedding predictive architecture (JEPA) | Predict the state 120 ms ahead and compare it with the observation. | Small state and gripper predictors run in the browser. Panda Lab runs its state predictor in Python. The large video encoder belongs to a separate study. |
| Robot-use agent (RUA) | Pick an action from a list. Reverse the options and ask again to check consistency. | First Lab reads stored [Fast-RUA](https://github.com/roboterax/Fast-RUA) scores. The [timing experiment](docs/amma.md) runs both orders on a local GPU. |
| Controller | Decide whether to act on the recommendation. | When the votes disagree, the Panda demo uses a JEPA threshold. The timing study keeps the local decision. G1 also checks jaw spacing and cup offset before it agrees to wait. |
| Learned policies | Choose which keys to press or estimate the benefit of another look at the cup. | In the [workbench](docs/phase4.md), an MLP, GRU or ACT chooses which of five keys to press. A separate model estimates what a rescan would change. The original controllers still drive the motors. |
| SmolVLA | Generate a sequence of actions from two camera views, the robot state and an instruction. | The [LeRobot experiment](docs/lerobot-libero.md) runs the checkpoint on CPU. Opening the report later shows the completed run. |
| Vision-language-action policy (VLA) | Test whether letting another policy take over improves the final result. | In the π₀.₅-JEPA study, replay the decisions with different budgets. Run `python vla_lab/check.py` to check all 143 combinations. |

Why ask twice? In `shift-1`, Fast-RUA picked the old cup position in both orders. When it saw the prediction error, it changed only its second answer. The split vote left the decision to the JEPA rule, which called for another look. In `shift-447`, both votes were wrong. [See the scores](docs/model-guide.md) or [follow the control logic](docs/architecture.md).

### A real JEPA alarm, two different votes

Open the [recorded monitor](vla_lab/monitor.html) and select **Votes split**. Step back from 60 to 55. The error first crosses the threshold at step 55, and the VLA keeps going. Five steps later the error is still high, so the monitor asks Fast-RUA twice. Reversing the options changes the answer. The VLA keeps control. Now find the brief spike and see which of those events never happens.

![A 24 by 24 patch error map, two readings above threshold, and Fast-RUA votes for Move then Inspect. Neither tool ran. Both branches succeeded in 104 steps.](docs/media/monitor-en.png)

*Recorded π₀.₅-JEPA, V-JEPA 2.1 and Fast-RUA outputs from LIBERO. The viewer runs offline. [Check the measurements](docs/libero-task5.csv) or [run the experiment](docs/libero.md).*

## Roadmap

Next we’ll vary sensor delays, the cost of a second look and the order of the options on new tasks and layouts. We want to know which interventions rescue a failed attempt and which ones interrupt a task that would have succeeded.

We also plan to make Studio tasks installable separately and test whether an arm’s recovery rule transfers to Go2 and G1. For walking, we’ll count collisions and falls. For housework, we’ll check whether a correction undoes earlier work. For piano, we’ll measure whether a retry disrupts the next beat.

Work on physical robots is still in the planning stage. We’ll start with recorded sensors and supervised recommendations, measure delays and differences from simulation, and check stop behavior. Limited hardware trials would follow an independent safety review.

[Repository layout](docs/architecture.md#repository-layout) · [Architecture and experiment plan](docs/architecture.md) · [Contributing](CONTRIBUTING.md) · [Credits and terms](AUTHORS.md) · [Citation](CITATION.cff)

Original software uses [MIT](LICENSE). Original teaching material and illustrations use [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See the [scope and third-party terms](AUTHORS.md#terms).

## Tutorials

<details>
<summary><strong>Try the eight grasp cases in your browser</strong></summary>

1. Double-click [`demo/index.html`](demo/index.html) in the extracted folder. On GitHub the same link shows the source. You need a recent browser. There’s no account, GPU or API key to set up.
2. In **01 Cup moved**, click **See split**, then **Outcome**. A reaches for the old position. By 4.16 s the cup has tilted **43°**. B measures the position again before reaching. Drag either view to look around.
3. On A, leave **JEPA** on and turn **Fast-RUA** off. Select **04 Wrong vote**. This time the simple rule wins. Does [reversing the order of the options](docs/rua-study.md) change the model’s answer? [Check its two votes](docs/model-guide.md).

Use **中文** to switch languages. For each of the [eight examples](demo/README.md), the browser recalculates 34 predictions from recorded observations. Changing a decision selects a different motion recorded in MuJoCo. The Fast-RUA votes and the physics runs were saved in advance.

</details>

<details>
<summary><strong>Change one line of Python, then try a different push in MuJoCo</strong></summary>

### First experiment

Start with an arm that always trusts the last cup position. Run these commands from the project root. The first prints your results in the `mine` row. The second shows what happened in one of the trials.

```bash
python -m first_lab
python -m first_lab --case shift-447
```

Open [`first_lab/my_policy.py`](first_lab/my_policy.py). In `choose(obs)`, replace Panda’s `return "reuse"` with the line below. Leave the G1 rule alone.

```python
return "inspect" if obs.ratio > 1 else "reuse"
```

Run `python -m first_lab` again. On the same 24 trials with a moving cup, `mine` should go from **17 successes to 24**.

The new rule looks at `obs.ratio`, the prediction error divided by a threshold set during calibration. Above 1, the robot checks the cup position again. A reading of 6 in this Panda exercise means 6 or more because the original recorder capped the value. The ratio tells you how unusual the observation was. It cannot tell you the probability of failure. The evaluator collects all the choices before reading the outcomes.

For fresh physical runs, follow the [Panda setup](panda_lab/README.md) on Linux with Python 3.12. The following commands use a virtual environment. The fetch step downloads a pinned Panda model from [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie/tree/fb36886b3023db08c198264e1e9956ab202c3e3b/franka_emika_panda) and verifies each file. An offline import is also available.

```bash
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r panda_lab/requirements.txt
python -m panda_lab fetch
python -m panda_lab --case shift-1
```

MuJoCo runs both choices from frame 72. Reaching for the old position fails at 5.44 s. Checking again lets the arm finish the task at 17.44 s. To reproduce this case, you should see both outcomes.

#### Change the push, then change the rule

Open [`panda_lab/example.html`](panda_lab/example.html) locally. The tray starts in the same position each time, with nine different pushes. At **0.5 N** the error crosses the threshold and both choices still succeed. At **1.06 N** only a second measurement works. Move the threshold from **1× to 12×**. How many checks can you skip before you miss one that matters?

Once Panda is set up, try your own pushes. Change `--seed` to see if your rule works from another start. When there’s no recorded Fast-RUA vote for a new observation, the report tells you that the controller used the JEPA threshold instead.

```bash
python -m panda_lab.explore --seed 19 --forces 0 0.5 1.06 --out trial.html
```

</details>

<details>
<summary><strong>Ask an AI assistant to explain a run or compare two policies</strong></summary>

### Learn with an AI assistant

Open the project in your coding assistant. If it supports repository skills, use `$easyembodied-lab`. Otherwise, ask it to read [AGENTS.md](AGENTS.md) and the [project skill](.agents/skills/easyembodied-lab/SKILL.md) first. The offline lessons need no global install or API key.

| Goal | Try asking |
| --- | --- |
| Try a case | Use `$easyembodied-lab` to give me a cup exercise. Show me what the robot saw and the actions it could take. Wait for my choice before revealing the case ID, the JEPA prediction, the recorded votes and the outcome. |
| Change a rule | Copy `examples/recheck.py` and change one threshold. Run both files on the same 108 decisions. Show me where my version chose a different action, starting with any cases I made worse. |
| Read a run | Walk me through my LIBERO `run.json`. Which example came from the dataset? At which steps did the model run, and when did the controller take an action from the queue? Include the initial state, seed, step limit and why the run ended. |
| Compare two runs | Look at my [workbench](docs/phase4.md) trace. When did the policies first send different commands? When did the robot first move differently? Identify the checkpoint, the rule or model that made the decision and any missed deadlines. |
| Check a GPU result | Pick a [study](docs/phase4.md) in which a simple method did better. Explain the result from the published tables. If I have the evidence package, repeat the numerical check and tell me what I’d need to run inference again. |

</details>

<details>
<summary><strong>Find a lesson and the commands to run it</strong></summary>

| What you want to try | Open or run | What to expect |
| --- | --- | --- |
| Write your first rule | [First Lab](first_lab/README.md) · `python -m first_lab` | Use Python 3.10 or later to choose actions at 108 decision points. The lab scores your choices against 276 recorded outcomes. |
| Compare policies | [Run a comparison](docs/experiments.md) · `python -B -S -m easyembodied lesson --policy examples/recheck.py` | Try your rule on the same 108 decisions. Look for a case where changing the action cost you a success. |
| Find a project to study | [`learning/index.html`](learning/index.html) · [Study paths](learning/README.md) | Search 100 repositories by topic. Your browser saves your progress. |

</details>

<!-- learning:start -->

## 100 learning repositories

<details>
<summary><strong>Browse exercises by topic across 10 stages</strong></summary>

Each stage has ten projects with one exercise apiece. If you’re new to Python, start at 001. To understand how a robot misses a cup, try these nine exercises first.

**Grasp experiment route**　001 → 003 → 012 → 034 → 035 → 063 → 074 → 084 → 094

Open the [offline checklist](learning/index.html) in the extracted folder to search, switch languages and mark your progress. For ROS 2 or legged robots, see [other study paths](learning/README.md).

We checked the links to these 100 public GitHub repositories on 2026-12-23. We wrote the exercises but haven’t installed every project. Start in simulation and check the upstream instructions for training, weights, hardware and licenses.

<details>
<summary><strong>001–010 · Python, data and neural networks</strong></summary>

Use the results of a few runs to draw a chart. Then train a small model and check its predictions.

| Step | Repository | Try this |
| ---: | --- | --- |
| 001 | [python/cpython](https://github.com/python/cpython) | Write a Python loop that prints joint angles above a chosen limit. |
| 002 | [jupyterlab/jupyterlab](https://github.com/jupyterlab/jupyterlab) | Run two notebook cells. Edit the first one and run both again. Did the second result change? |
| 003 | [numpy/numpy](https://github.com/numpy/numpy) | Reshape twelve readings into four rows and compute each column’s mean. |
| 004 | [pandas-dev/pandas](https://github.com/pandas-dev/pandas) | Pick one budget in `vla_lab/paired.csv` and count how often each policy succeeds. |
| 005 | [matplotlib/matplotlib](https://github.com/matplotlib/matplotlib) | Plot the success counts from the previous exercise as a bar chart. |
| 006 | [scipy/scipy](https://github.com/scipy/scipy) | Fit a cubic spline to five positions and sample the velocity at several points. |
| 007 | [scikit-learn/scikit-learn](https://github.com/scikit-learn/scikit-learn) | Train a logistic regression model on Iris. How accurate is it on examples you set aside? |
| 008 | [pytorch/pytorch](https://github.com/pytorch/pytorch) | Differentiate x squared at x = 3 with autograd and verify the gradient. |
| 009 | [pytorch/tutorials](https://github.com/pytorch/tutorials) | Load one FashionMNIST batch and print the image and label shapes. |
| 010 | [pytorch/examples](https://github.com/pytorch/examples) | Run the MNIST example for one epoch and record test accuracy. |

</details>

<details>
<summary><strong>011–020 · Kinematics, control and motion planning</strong></summary>

Pick a point for the gripper to reach. Which joints need to move, and by how much?

| Step | Repository | Try this |
| ---: | --- | --- |
| 011 | [petercorke/spatialmath-python](https://github.com/petercorke/spatialmath-python) | Compose a translation and rotation in SE3, then reverse their order and compare. |
| 012 | [petercorke/robotics-toolbox-python](https://github.com/petercorke/robotics-toolbox-python) | Change one joint angle on Panda. Use fkine to check the gripper’s new position and orientation. |
| 013 | [Phylliade/ikpy](https://github.com/Phylliade/ikpy) | Solve inverse kinematics for one target and verify it with forward kinematics. |
| 014 | [NxRLab/ModernRobotics](https://github.com/NxRLab/ModernRobotics) | Run JacobianSpace with four joints and verify the matrix has six rows and four columns. |
| 015 | [stack-of-tasks/pinocchio](https://github.com/stack-of-tasks/pinocchio) | Run the UR5 inverse dynamics example and print all six joint torques. |
| 016 | [python-control/python-control](https://github.com/python-control/python-control) | Plot step responses for two first-order systems with different time constants. |
| 017 | [m-lundberg/simple-pid](https://github.com/m-lundberg/simple-pid) | Change the boiler’s target temperature and compare measured and target curves. |
| 018 | [AtsushiSakai/PythonRobotics](https://github.com/AtsushiSakai/PythonRobotics) | Move one obstacle in the A* grid example and compare the paths. |
| 019 | [ompl/ompl](https://github.com/ompl/ompl) | Print the rigid body’s path, call simplifySolution and print the path again. What changed? |
| 020 | [pantor/ruckig](https://github.com/pantor/ruckig) | Keep the start and finish fixed. How much longer does the move take if you lower the speed limit? |

</details>

<details>
<summary><strong>021–030 · ROS 2, navigation and MoveIt</strong></summary>

Follow one ROS 2 message from a topic to a robot in simulation. To work on physics alone, skip to stage 4.

| Step | Repository | Try this |
| ---: | --- | --- |
| 021 | [ros2/examples](https://github.com/ros2/examples) | Run the Python publisher and subscriber and check their message counters match. |
| 022 | [ros/ros_tutorials](https://github.com/ros/ros_tutorials) | Launch turtlesim and run draw_square to trace a square. |
| 023 | [ros2/rosbag2](https://github.com/ros2/rosbag2) | Record the turtle’s velocity commands and replay them after resetting turtlesim. |
| 024 | [ros/urdf_tutorial](https://github.com/ros/urdf_tutorial) | Move a joint slider and watch the URDF model change in RViz. |
| 025 | [ros2/geometry2](https://github.com/ros2/geometry2) | Use tf2_echo to inspect the transform between two robot links. |
| 026 | [ros-controls/ros2_control_demos](https://github.com/ros-controls/ros2_control_demos) | Send two joint positions to the simulated RRBot and inspect its motion. |
| 027 | [SteveMacenski/slam_toolbox](https://github.com/SteveMacenski/slam_toolbox) | Build a map from simulated laser scans and save the pose graph. |
| 028 | [ros-navigation/navigation2](https://github.com/ros-navigation/navigation2) | Send a goal to Nav2 in simulation and monitor the remaining distance. |
| 029 | [moveit/moveit2_tutorials](https://github.com/moveit/moveit2_tutorials) | Run the first MoveIt C++ tutorial and inspect the target pose in RViz. |
| 030 | [moveit/moveit2](https://github.com/moveit/moveit2) | Plan a Cartesian path through three waypoints. What fraction of the path did the planner solve? |

</details>

<details>
<summary><strong>031–040 · Physics simulation and MuJoCo</strong></summary>

Change one physical setting and measure what happens. After 035 you can try the Panda grasp.

| Step | Repository | Try this |
| ---: | --- | --- |
| 031 | [viblo/pymunk](https://github.com/viblo/pymunk) | Halve gravity in the falling box example. Compare the box height after 100 steps. |
| 032 | [erincatto/box2d](https://github.com/erincatto/box2d) | Run HelloWorld and find the height where the box settles. |
| 033 | [bulletphysics/bullet3](https://github.com/bulletphysics/bullet3) | Change the drop height in hello_pybullet.py and compare landing times. |
| 034 | [google-deepmind/mujoco](https://github.com/google-deepmind/mujoco) | Advance a MuJoCo model by 100 steps and check elapsed simulation time. |
| 035 | [google-deepmind/mujoco_menagerie](https://github.com/google-deepmind/mujoco_menagerie) | Open the Panda scene.xml and move one joint using the viewer controls. |
| 036 | [google-deepmind/dm_control](https://github.com/google-deepmind/dm_control) | Reset the cartpole balance task and print its initial position and velocity. |
| 037 | [kevinzakka/mjctrl](https://github.com/kevinzakka/mjctrl) | Change the circle radius in diffik.py and watch the UR5e track it. |
| 038 | [kevinzakka/mink](https://github.com/kevinzakka/mink) | Use inverse kinematics to move the Panda hand 20 cm forward and 20 cm down. |
| 039 | [google-deepmind/mujoco_mpc](https://github.com/google-deepmind/mujoco_mpc) | Toggle the cartpole controller in the GUI and compare pole motion. |
| 040 | [google-deepmind/mujoco_playground](https://github.com/google-deepmind/mujoco_playground) | Change nworld in the quickstart notebook. Which dimensions of the state observation change? |

</details>

<details>
<summary><strong>041–050 · Reinforcement learning and locomotion</strong></summary>

Find out why a run ended. Did the robot finish or run out of time? Then compare its walking speed with the requested speed.

| Step | Repository | Try this |
| ---: | --- | --- |
| 041 | [Farama-Foundation/Gymnasium](https://github.com/Farama-Foundation/Gymnasium) | Give CartPole 5 steps, then 50. Compare terminated and truncated at the end of each run. |
| 042 | [DLR-RM/stable-baselines3](https://github.com/DLR-RM/stable-baselines3) | Train PPO on CartPole and compare episode lengths before and after training. |
| 043 | [vwxyzjn/cleanrl](https://github.com/vwxyzjn/cleanrl) | Run ppo.py with three random seeds and plot episode returns. |
| 044 | [Farama-Foundation/PettingZoo](https://github.com/Farama-Foundation/PettingZoo) | Keep the seed and actions fixed in Pistonball. What happens to the reward under two different time penalties? |
| 045 | [Farama-Foundation/Gymnasium-Robotics](https://github.com/Farama-Foundation/Gymnasium-Robotics) | Log the distance between achieved and desired goals in FetchReach. |
| 046 | [leggedrobotics/rsl_rl](https://github.com/leggedrobotics/rsl_rl) | Halve PPO’s clipping parameter and compare returns on the same walking task. |
| 047 | [isaac-sim/IsaacLab](https://github.com/isaac-sim/IsaacLab) | Try an early and a late ANYmal-D checkpoint. Which one tracks the requested walking speed more closely? |
| 048 | [unitreerobotics/unitree_rl_lab](https://github.com/unitreerobotics/unitree_rl_lab) | Compare commanded and measured speeds for simulated Go2 and G1 walks. |
| 049 | [NVlabs/ProtoMotions](https://github.com/NVlabs/ProtoMotions) | Compare G1’s simulated walk with the green reference motion frame by frame. |
| 050 | [LeCAR-Lab/ASAP](https://github.com/LeCAR-Lab/ASAP) | Replay the simulated G1 side jump and inspect both feet at landing. |

</details>

<details>
<summary><strong>051–060 · Perception, manipulation and imitation</strong></summary>

Find the object in an image. Check how the arm uses its estimated position and orientation to pick it up.

| Step | Repository | Try this |
| ---: | --- | --- |
| 051 | [DLR-RM/BlenderProc](https://github.com/DLR-RM/BlenderProc) | Render the same tabletop from two viewpoints. Compare the depth map and instance masks. |
| 052 | [NVlabs/FoundationPose](https://github.com/NVlabs/FoundationPose) | Track a known object through synthetic RGB-D frames and measure translation error. |
| 053 | [ethz-asl/vgn](https://github.com/ethz-asl/vgn) | Compare grasp success rates for piled and tightly packed blocks. |
| 054 | [NVlabs/curobo](https://github.com/NVlabs/curobo) | Plan a simulated arm trajectory, add a box, and replan around it. |
| 055 | [ARISE-Initiative/robosuite](https://github.com/ARISE-Initiative/robosuite) | Run Lift with a Panda arm and measure the cube’s vertical displacement. |
| 056 | [ARISE-Initiative/robomimic](https://github.com/ARISE-Initiative/robomimic) | Train a policy to imitate Lift demonstrations, then count successes in ten simulated grasps. |
| 057 | [NVlabs/mimicgen](https://github.com/NVlabs/mimicgen) | Generate new stacking demonstrations and compare the blocks’ initial positions. |
| 058 | [HumanCompatibleAI/imitation](https://github.com/HumanCompatibleAI/imitation) | Compare BC and GAIL using the same CartPole expert demonstrations. |
| 059 | [tonyzhaozh/act](https://github.com/tonyzhaozh/act) | Run a simulated cube handoff with ACT’s temporal ensembling on and off. Compare success rates. |
| 060 | [real-stanford/diffusion_policy](https://github.com/real-stanford/diffusion_policy) | Evaluate two Diffusion Policy checkpoints on Push-T and compare mean scores. |

</details>

<details>
<summary><strong>061–070 · Datasets, tasks and evaluation</strong></summary>

Decide where the robot should start and what counts as success before comparing policies. The grasp experiments use LIBERO.

| Step | Repository | Try this |
| ---: | --- | --- |
| 061 | [huggingface/lerobot](https://github.com/huggingface/lerobot) | Inspect both arms’ actions during a simulated ALOHA cube handoff. |
| 062 | [mani-skill/ManiSkill](https://github.com/mani-skill/ManiSkill) | Check whether PickCube requires both correct cube placement and a stationary arm. |
| 063 | [Lifelong-Robot-Learning/LIBERO](https://github.com/Lifelong-Robot-Learning/LIBERO) | Load three starting states in LIBERO-Spatial. Which objects are in different places? |
| 064 | [stepjam/RLBench](https://github.com/stepjam/RLBench) | Sample two ReachTarget variations and compare target colors and instructions. |
| 065 | [Farama-Foundation/Metaworld](https://github.com/Farama-Foundation/Metaworld) | Decode the one-hot task identifiers from two MT10 environment observations. |
| 066 | [mees/calvin](https://github.com/mees/calvin) | For each CALVIN instruction sequence, find the first step that failed. |
| 067 | [facebookresearch/habitat-lab](https://github.com/facebookresearch/habitat-lab) | Compare PointNav success rates and SPL for direct routes and detours. |
| 068 | [allenai/ai2thor](https://github.com/allenai/ai2thor) | Rotate the agent right and list newly visible objects from metadata. |
| 069 | [StanfordVL/BEHAVIOR-1K](https://github.com/StanfordVL/BEHAVIOR-1K) | Choose a cleaning task and check which goal predicates hold at reset. |
| 070 | [allenai/procthor](https://github.com/allenai/procthor) | Generate houses with two seeds and compare room counts and layouts. |

</details>

<details>
<summary><strong>071–080 · JEPA and world models</strong></summary>

What does the model predict? When can you check that prediction against an observation? Try the lab’s 120 ms forecast.

| Step | Repository | Try this |
| ---: | --- | --- |
| 071 | [facebookresearch/dinov2](https://github.com/facebookresearch/dinov2) | Keep the encoder fixed and move an object. Which image patches now have different features? |
| 072 | [galilai-group/lejepa](https://github.com/galilai-group/lejepa) | In the smallest example, which term in the loss stops the encoder from giving everything the same representation? |
| 073 | [facebookresearch/jepa](https://github.com/facebookresearch/jepa) | Draw the context and target masks for one training clip. Which patches does the model have to predict? |
| 074 | [facebookresearch/vjepa2](https://github.com/facebookresearch/vjepa2) | Find the line where the video predictor first takes the robot’s action as input. |
| 075 | [gaoyuezhou/dino_wm](https://github.com/gaoyuezhou/dino_wm) | Pick a goal image and follow the planner until it produces the first set of candidate actions. |
| 076 | [facebookresearch/jepa-wms](https://github.com/facebookresearch/jepa-wms) | Compare two predictors under the same environment and planning budget. |
| 077 | [nicklashansen/tdmpc2](https://github.com/nicklashansen/tdmpc2) | Where does the planner score a proposed path using its internal representation of the scene? |
| 078 | [danijar/dreamerv3](https://github.com/danijar/dreamerv3) | Take one rollout predicted by the model. Which parts update the policy, and which train the value network? |
| 079 | [sg-jepa/sg-jepa](https://github.com/sg-jepa/sg-jepa) | Change gravity in a small task. How does the prediction error grow as you look farther ahead? |
| 080 | [facebookresearch/robo_jepa](https://github.com/facebookresearch/robo_jepa) | Which observations go into the frozen encoder? Which actions go into the predictor? |

</details>

<details>
<summary><strong>081–090 · Vision-language-action models (VLA)</strong></summary>

Follow one instruction to the robot. Find the action units, how many steps it plans and when another controller can take over.

| Step | Repository | Try this |
| ---: | --- | --- |
| 081 | [cliport/cliport](https://github.com/cliport/cliport) | For one instruction, find where the policy thinks it should pick up the object and where it should put it down. |
| 082 | [vimalabs/VIMA](https://github.com/vimalabs/VIMA) | Swap the picture of one object in the prompt. Before running the model, predict which action will change. |
| 083 | [octo-models/octo](https://github.com/octo-models/octo) | Keep the observation fixed. Compare a goal described in words with the same goal shown in a picture. |
| 084 | [openvla/openvla](https://github.com/openvla/openvla) | Decode one action token. What physical quantity does it represent, and in which units? |
| 085 | [moojink/openvla-oft](https://github.com/moojink/openvla-oft) | How many steps ahead does the policy plan in a single call? |
| 086 | [OpenDriveLab/UniVLA](https://github.com/OpenDriveLab/UniVLA) | Use a pair of video frames to find the latent action that describes the change between them. |
| 087 | [Physical-Intelligence/openpi](https://github.com/Physical-Intelligence/openpi) | Follow an observation into the policy and find how its output is split into individual commands. |
| 088 | [NVIDIA/Isaac-GR00T](https://github.com/NVIDIA/Isaac-GR00T) | Pick one robot and match its observation fields to the action channels it uses. |
| 089 | [QwenLM/Qwen-VLA](https://github.com/QwenLM/Qwen-VLA) | Draw the data that passes from the vision-language backbone to the action expert. |
| 090 | [SpriteWithoutIce/openpi_jepawam](https://github.com/SpriteWithoutIce/openpi_jepawam) | Find where the training code for π₀.₅ loads a precomputed target for a future frame. How does it affect the loss? |

</details>

<details>
<summary><strong>091–100 · Robot-use agents (RUA) and failure analysis</strong></summary>

Did the robot follow the model’s advice? Compare matched starts and count both failures prevented and successes lost.

| Step | Repository | Try this |
| ---: | --- | --- |
| 091 | [huangwl18/VoxPoser](https://github.com/huangwl18/VoxPoser) | Turn a spatial instruction into two maps, one showing where to go and one showing what to avoid. |
| 092 | [Hebbian-Robotics/rua](https://github.com/Hebbian-Robotics/rua) | Without connecting a robot, follow a job with declared types through the checks and the compiler. |
| 093 | [fast-rua/ORA](https://github.com/fast-rua/ORA) | For the same simulated task, compare running generated code with calling a tool. |
| 094 | [roboterax/Fast-RUA](https://github.com/roboterax/Fast-RUA) | Start with one observation. Which skill does the model propose, and where does the code make that choice? |
| 095 | [DAGroup-PKU/PyRUA-Lean](https://github.com/DAGroup-PKU/PyRUA-Lean) | In one example episode, count the tokens used by observations and by actions separately. |
| 096 | [synsis/StreamRUA](https://github.com/synsis/StreamRUA) | For a streaming instruction, mark the earliest point where the robot can act and when it can be interrupted. |
| 097 | [simpler-env/SimplerEnv](https://github.com/simpler-env/SimplerEnv) | For one policy, compare the visual matching score with the score across multiple variants. |
| 098 | [OpenMOSS/VLABench](https://github.com/OpenMOSS/VLABench) | Break a long instruction into smaller goals. How does the evaluator check each one? |
| 099 | [RoboTwin-Platform/RoboTwin](https://github.com/RoboTwin-Platform/RoboTwin) | Run the same two-arm policy in a standard scene and a randomized one. What changes? |
| 100 | [EmbodiedBench/EmbodiedBench](https://github.com/EmbodiedBench/EmbodiedBench) | Choose a failed navigation run and a failed manipulation run. Which observation was missing in each case? |

</details>

</details>

<!-- learning:end -->
