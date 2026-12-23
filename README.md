# EasyEmbodied Lab

**From simulation basics to frontier research** · Author **ZZH** · [简体中文](README.zh-CN.md)

[Videos](#demo-videos) · [Try it](#try-it) · [First experiment](#first-experiment) · [Behind the decision](#behind-the-decision) · [Results](#results) · [Roadmap](#roadmap) · [100 learning repositories](#100-learning-repositories)

EasyEmbodied Lab helps anyone learn embodied AI and test new research ideas in simulation. Watch a robot make a decision, change one line of Python, then run a fresh physics experiment.

**A cup slides after the robot looks away. Should it trust the old position or check again?**

![The same simulated Panda grasp runs twice. The cup tips when the arm reuses an old position and stays upright after a rescan.](docs/media/grasp-en.gif)

*Two branches from one MuJoCo snapshot, drawn from measured poses. The clip pauses at the split and speeds up the remaining motion. [See the model panel](docs/media/decision-en.png).*

## Demo videos

**G1 plays both piano pieces automatically.** A controller reads the score, moves both hands and checks each keystroke. Click a looping preview to open or download the MP4. The two clips marked ♫ include audio synthesized from simulated keystrokes.

| [**G1 plays Refraction** · 22 s ♫](https://raw.githubusercontent.com/Zhang-zu-hao/EasyEmbodied-Lab/main/docs/media/videos/g1-refraction.mp4) | [**Go2 holds the gate for G1** · 17 s](https://raw.githubusercontent.com/Zhang-zu-hao/EasyEmbodied-Lab/main/docs/media/videos/go2-g1-gate.mp4) |
| :--- | :--- |
| [![G1 shifts both hands from white to black keys on a piano](docs/media/videos/g1-refraction.webp)](https://raw.githubusercontent.com/Zhang-zu-hao/EasyEmbodied-Lab/main/docs/media/videos/g1-refraction.mp4) | [![Go2 returns to the pressure plate and G1 walks under the gate to the switch](docs/media/videos/go2-g1-gate.webp)](https://raw.githubusercontent.com/Zhang-zu-hao/EasyEmbodied-Lab/main/docs/media/videos/go2-g1-gate.mp4) |
| G1 plays G5 80 ms late. After a longer jam it skips F♯4 and rejoins on the next beat. | Go2 steps off the plate. Watch it reopen the gate so G1 can get through and press the switch. |
| [**G1 checks its grip** · 16 s](https://raw.githubusercontent.com/Zhang-zu-hao/EasyEmbodied-Lab/main/docs/media/videos/g1-grip-check.mp4) | [**G1 rights a fallen cup** · 25 s](https://raw.githubusercontent.com/Zhang-zu-hao/EasyEmbodied-Lab/main/docs/media/videos/g1-cup-recovery.mp4) |
| [![A blocked gripper closes around a cup before lifting it off the shelf](docs/media/videos/g1-grip-check.webp)](https://raw.githubusercontent.com/Zhang-zu-hao/EasyEmbodied-Lab/main/docs/media/videos/g1-grip-check.mp4) | [![G1 grasps a fallen cup from the side and turns its wrist to stand it upright](docs/media/videos/g1-cup-recovery.webp)](https://raw.githubusercontent.com/Zhang-zu-hao/EasyEmbodied-Lab/main/docs/media/videos/g1-cup-recovery.mp4) |
| At **0:06** JEPA flags an error. Fast-RUA’s 0.72 s hold passes the geometry check. [Inspect the votes](MODEL_GUIDE.en.md#a-field-guide-to-the-eight-examples). | G1 moves the door handle out of the way, grips the cup from the side and turns its wrist. |
| [**G1 plays Four Octaves** · 16 s ♫](https://raw.githubusercontent.com/Zhang-zu-hao/EasyEmbodied-Lab/main/docs/media/videos/g1-four-octaves.mp4) | [**Panda closes the door again** · 29 s](https://raw.githubusercontent.com/Zhang-zu-hao/EasyEmbodied-Lab/main/docs/media/videos/panda-kitchen.mp4) |
| [![The two hands start far apart and meet in the middle of a piano keyboard](docs/media/videos/g1-four-octaves.webp)](https://raw.githubusercontent.com/Zhang-zu-hao/EasyEmbodied-Lab/main/docs/media/videos/g1-four-octaves.mp4) | [![Panda puts a cup on the coaster and closes a sliding cabinet after it bounces open](docs/media/videos/panda-kitchen.webp)](https://raw.githubusercontent.com/Zhang-zu-hao/EasyEmbodied-Lab/main/docs/media/videos/panda-kitchen.mp4) |
| Follow the lit keys as both hands cover all 49 pitches from E2 to E6. | JEPA triggers a rescan when the tray slips. After the door bounces open, Panda closes it without moving the cup. |

All six clips show simulation. The grip check pauses for two seconds at the decision. The fallen cup sequence is edited for length. For a continuous playlist with chapter markers in English and Chinese, open [`videos.html`](videos.html) in the extracted [project ZIP](https://github.com/Zhang-zu-hao/EasyEmbodied-Lab/archive/refs/heads/main.zip).

## Try it

1. [Download the ZIP](https://github.com/Zhang-zu-hao/EasyEmbodied-Lab/archive/refs/heads/main.zip), extract it, then double-click [`demo/index.html`](demo/index.html) **on your computer**. GitHub shows the file’s source. A recent browser is enough. No installs, account, GPU or API key.
2. In **01 Cup moved**, click **See split** and **Outcome**. Look for the **43°** tilt on A at 4.16 s. B rescans the cup. Drag either view to look around.
3. Turn **JEPA** on and **Fast-RUA** off on A. Open **04 Wrong vote**. Why does the simpler rule win? Inspect the forward and reverse votes. [Walk through the answer](MODEL_GUIDE.en.md).

Choose **中文** to change languages. The [eight illustrated cases](demo/README.md) work offline. The browser recomputes 34 forecasts per case and draws the selected recorded motion. The controls let you compare decisions on the same measurements.

| I want to… | Start here | What runs locally |
| --- | --- | --- |
| **Learn from scratch** | [First Lab](first_lab/README.md) · `python -m first_lab` | Python 3.10+ standard library. Test your rule on 108 decisions and 276 recorded outcomes. |
| **Run new physics** | [Panda Lab](panda_lab/README.md) · `python -m panda_lab` after setup | MuJoCo and a small JEPA on CPU. Install two packages and fetch or supply the Panda files once. |
| **Study VLA recovery** | [`vla_lab/analysis.html`](vla_lab/analysis.html) · [Guide](vla_lab/README.md) | Recompute outcomes for 72 recorded LIBERO episodes under 13 policies and 11 budgets. Inspect both rescues and harm without model downloads. |
| **Plan a course** | [`learning/index.html`](learning/index.html) · [Study paths](learning/README.md) | Search 100 projects, select a route and save your progress in the browser. |
| **Run LIBERO locally** | [Research runner](docs/libero.md) · `./lab setup` on Linux | Record a new two-camera episode with a scripted CPU controller. Optional GPU setup for fresh VLA, V-JEPA and Fast-RUA inference. |
| **Explore the full Studio** | [Studio and SSH guide](docs/studio.md) | Interactive tasks, including quadruped navigation, humanoid manipulation, housework and piano. Requires a separate research archive of about 978 MiB with no public download. |

Only the last entry needs Studio assets. Open the HTML files from your extracted copy.

## First experiment

Run these commands from the repository root. Start with the `mine` row for moved cups.

```bash
python -m first_lab
python -m first_lab --case shift-447
```

In [`first_lab/my_policy.py`](first_lab/my_policy.py), replace only the Panda return line in `choose(obs)` with the following rule. Leave the G1 rule unchanged.

```python
return "inspect" if obs.ratio > 1 else "reuse"
```

Run `python -m first_lab` again. On the same 24 moved cups, `mine` should change from **17 to 24 successes**. For Panda, `obs.ratio` is capped at 6. The ratio measures prediction error relative to a calibrated threshold. A value above one signals an unusual observation. It does not tell you the probability of failure. The evaluator collects every action before it reads the outcomes.

For fresh physical runs, follow the [Panda setup](panda_lab/README.md) on Linux with Python 3.12. The following commands use a virtual environment. The fetch step downloads a pinned Panda model from [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie/tree/fb36886b3023db08c198264e1e9956ab202c3e3b/franka_emika_panda) and verifies each file. An offline import is also available.

```bash
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r panda_lab/requirements.txt
python -m panda_lab fetch
python -m panda_lab --case shift-1
```

Both continuations start at frame 72. One ends in failure at 5.44 s. The other completes the household task at 17.44 s. A passing reproduction includes the failure.

### Change the push, then change the rule

Open [`panda_lab/example.html`](panda_lab/example.html) locally. The tray gets nine different pushes from the same initial setup. At **0.5 N**, the error crosses the threshold but both actions succeed. At **1.06 N**, only a rescan succeeds. Move the threshold from **1× to 12×**. How many rescans can you avoid on this one start without losing a success?

After Panda setup, generate a new comparison. Change the seed to test your rule on another starting state. If Fast-RUA has no recorded votes for the new observation, the report explicitly identifies the JEPA fallback.

```bash
python -m panda_lab.explore --seed 19 --forces 0 0.5 1.06 --out trial.html
```

## Behind the decision

| Component | What to look for | What runs in this checkout |
| --- | --- | --- |
| **V4.1 Flash** | Which household goal should recovery preserve? | Recorded choices between two plans. Both orders chose `protect_progress`, also the local default. |
| **Joint-embedding predictive architecture (JEPA)** | Was the state 120 ms later surprising given the recent observations and command? | Our small state and gripper predictors run in the browser. Panda Lab runs the state predictor in Python. The viewer does not load a full video model. |
| **Robot-use agent (RUA)** | Does showing prediction error change the proposed skill? What if the menu is reversed? | Recorded [Fast-RUA](https://github.com/roboterax/Fast-RUA) 4B scores for paired menus. Panda uses a cached vote only when the observation matches. |
| **Controller and geometry** | Who can override a vote? | On Panda a split vote returns control to the JEPA threshold. On G1 the controller can reject a hold using jaw gap and cup offset. |
| **Vision-language-action policy (VLA)** | Does taking over from a policy help by the end of the episode? | A separate π₀.₅-JEPA study replays decisions and recomputes budgets. Run `python vla_lab/check.py` to verify all 143 policy and budget combinations. |

In `shift-1` both orders originally chose the old cup position. Showing the error changed only the reversed vote. The disagreement triggered the rescan rule. In `shift-447` both votes stayed wrong. [Trace the scores, inputs and fallback rules](MODEL_GUIDE.en.md) or [read the architecture](ARCHITECTURE.en.md).

### A real JEPA alarm, two different votes

Open [the recorded monitor](vla_lab/monitor.html) locally. In **Votes split**, step back from 60 to 55. The first high reading leaves the VLA in control. Five steps later, another high reading prompts two Fast-RUA calls. The winning tool changes when the menu order changes, so the VLA continues. Compare **One spike** to see when the request never happens.

![A 24 by 24 patch error map, two readings above threshold, and Fast-RUA votes for Move then Inspect. Neither tool ran. Both branches succeeded in 104 steps.](docs/media/monitor-en.png)

*Recorded π₀.₅-JEPA, V-JEPA 2.1 and Fast-RUA outputs from LIBERO. The viewer runs offline. [Check the measurements](docs/libero-task5.csv) or [run the experiment](docs/libero.md).*

## Results

| Controlled comparison | What happened | What this teaches |
| --- | --- | --- |
| Panda, 24 moved cups | Reuse **17/24**, combined **23/24**, JEPA alone **24/24**, always rescan **24/24** | Include the cheapest baseline. The combined policy did not beat a simple check. |
| Panda, the same 24 starts with a stable cup | All four succeeded **24/24** | Success alone cannot measure whether a check was worth its cost. |
| G1, 12 starts × 5 conditions | Geometry and the guarded combination chose identical actions and each succeeded **60/60** | The experiment shows no added benefit over geometry here. |
| LIBERO Spatial, 72 development episodes | Continuing the VLA succeeded **49/72**. Uncapped P3 succeeded **38/72**, rescuing 6 and harming 17. | Count losses as well as rescues. A promising intervention can reduce overall success. |
| [LIBERO Spatial, 3 separate starts on task 5](docs/libero.md#what-the-monitor-actually-did) | With and without adaptive recovery, **8/9** successes. Three alarms led to six Fast-RUA calls and two inspections. | Inspect the actual votes. The extra work changed no outcomes on these starts. |

The starts are paired and some conditions share a starting state. These are descriptive simulation results. The teaching cases were selected to explain specific decisions. Generalization to unseen tasks and hardware remains open. [Inspect the VLA evidence](vla_lab/README.md) · [See the evaluation protocol](ARCHITECTURE.en.md).

## Roadmap

| Stage | Next experiment | Evidence to collect |
| --- | --- | --- |
| **Now · Accessible experiments** | Reproduce a failed grasp, swap a policy, verify new Panda runs and inspect VLA handoffs. | Replayable failures, paired outcomes and runnable checks on CPU. |
| **Next · Robust recovery** | Hold out tasks and layouts. Vary the menu order, sensing cost and observation delay. | Gains and losses per start, decision latency and uncertainty across tasks. |
| **Then · More bodies and tasks** | Make Studio tasks individually installable. Transfer the same recovery rule from arms to Go2 and G1, then test housework and piano. | Collisions, falls, lost subgoals and timing errors, alongside success. |
| **Longer term · Physical robots** | Start with recorded sensor replay and supervised observation. Plan limited hardware trials after independent safety review. | Sim-to-real discrepancies, intervention latency and verified stop behavior. No hardware support is claimed today. |

[Architecture and experiment plan](ARCHITECTURE.en.md) · [Contributing](CONTRIBUTING.md) · [Credits and terms](AUTHORS.md) · [Citation](CITATION.cff)

Original software uses [MIT](LICENSE). Original teaching material and illustrations use [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See the [scope and third-party terms](AUTHORS.md#terms).

<!-- learning:start -->

## 100 learning repositories

Each stage has ten repositories in a suggested order and one exercise per repository. Start at 001 or skip familiar topics. To follow the grasp experiment, try the short route below.

**Grasp experiment route**　001 → 003 → 012 → 034 → 035 → 063 → 074 → 084 → 094

After downloading, open the [offline checklist](learning/index.html) to search by topic or number, switch languages and mark progress. See the [study paths](learning/README.md) for other routes.

Checked 100 distinct public GitHub repositories on 2026-12-23. We designed the exercises and verified the links. We have not installed all 100 projects. Check each upstream project for training, weight, hardware and license requirements. Practice in simulation first.

<details open>
<summary><strong>001–010 · Python, data and neural networks</strong></summary>

Read a table of outcomes, plot a comparison, then train a small model.

| Step | Repository | Try this |
| ---: | --- | --- |
| 001 | [python/cpython](https://github.com/python/cpython) | Write a Python loop that prints joint angles above a chosen limit. |
| 002 | [jupyterlab/jupyterlab](https://github.com/jupyterlab/jupyterlab) | Run two notebook cells, change the first, then rerun both and compare outputs. |
| 003 | [numpy/numpy](https://github.com/numpy/numpy) | Reshape twelve readings into four rows and compute each column’s mean. |
| 004 | [pandas-dev/pandas](https://github.com/pandas-dev/pandas) | Group `vla_lab/paired.csv` by policy and count wins for one intervention budget. |
| 005 | [matplotlib/matplotlib](https://github.com/matplotlib/matplotlib) | Plot the success counts from the previous exercise as a bar chart. |
| 006 | [scipy/scipy](https://github.com/scipy/scipy) | Fit a cubic spline through five positions and sample its velocity. |
| 007 | [scikit-learn/scikit-learn](https://github.com/scikit-learn/scikit-learn) | Fit a logistic regression on Iris and report held-out accuracy. |
| 008 | [pytorch/pytorch](https://github.com/pytorch/pytorch) | Differentiate x squared at x = 3 with autograd and verify the gradient. |
| 009 | [pytorch/tutorials](https://github.com/pytorch/tutorials) | Load one FashionMNIST batch and print the image and label shapes. |
| 010 | [pytorch/examples](https://github.com/pytorch/examples) | Run the MNIST example for one epoch and record test accuracy. |

</details>

<details>
<summary><strong>011–020 · Kinematics, control and motion planning</strong></summary>

Explain how a target pose becomes a feasible joint trajectory.

| Step | Repository | Try this |
| ---: | --- | --- |
| 011 | [petercorke/spatialmath-python](https://github.com/petercorke/spatialmath-python) | Compose a translation and rotation in SE3, then reverse their order and compare. |
| 012 | [petercorke/robotics-toolbox-python](https://github.com/petercorke/robotics-toolbox-python) | Change one Panda joint angle and recompute the end-effector pose with fkine. |
| 013 | [Phylliade/ikpy](https://github.com/Phylliade/ikpy) | Solve inverse kinematics for one target and verify it with forward kinematics. |
| 014 | [NxRLab/ModernRobotics](https://github.com/NxRLab/ModernRobotics) | Run JacobianSpace with four joints and verify the matrix has six rows and four columns. |
| 015 | [stack-of-tasks/pinocchio](https://github.com/stack-of-tasks/pinocchio) | Run the UR5 inverse dynamics example and print all six joint torques. |
| 016 | [python-control/python-control](https://github.com/python-control/python-control) | Plot step responses for two first-order systems with different time constants. |
| 017 | [m-lundberg/simple-pid](https://github.com/m-lundberg/simple-pid) | Change the boiler’s target temperature and compare measured and target curves. |
| 018 | [AtsushiSakai/PythonRobotics](https://github.com/AtsushiSakai/PythonRobotics) | Move one obstacle in the A* grid example and compare the paths. |
| 019 | [ompl/ompl](https://github.com/ompl/ompl) | Print the rigid body path before and after calling simplifySolution. |
| 020 | [pantor/ruckig](https://github.com/pantor/ruckig) | Lower the velocity limit and compare travel times between the same endpoints. |

</details>

<details>
<summary><strong>021–030 · ROS 2, navigation and MoveIt</strong></summary>

Follow a command from a topic to a simulated robot. Skip ahead to stage 4 for the standalone physics lab.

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
| 030 | [moveit/moveit2](https://github.com/moveit/moveit2) | Plan a Cartesian path through three waypoints and print the fraction achieved. |

</details>

<details>
<summary><strong>031–040 · Physics simulation and MuJoCo</strong></summary>

Change a physical parameter and measure its effect. Try the Panda experiment after 035.

| Step | Repository | Try this |
| ---: | --- | --- |
| 031 | [viblo/pymunk](https://github.com/viblo/pymunk) | Halve gravity in the falling box example and compare heights after 100 steps. |
| 032 | [erincatto/box2d](https://github.com/erincatto/box2d) | Run HelloWorld and find the height where the box settles. |
| 033 | [bulletphysics/bullet3](https://github.com/bulletphysics/bullet3) | Change the drop height in hello_pybullet.py and compare landing times. |
| 034 | [google-deepmind/mujoco](https://github.com/google-deepmind/mujoco) | Advance a MuJoCo model by 100 steps and check elapsed simulation time. |
| 035 | [google-deepmind/mujoco_menagerie](https://github.com/google-deepmind/mujoco_menagerie) | Open the Panda scene.xml and move one joint using the viewer controls. |
| 036 | [google-deepmind/dm_control](https://github.com/google-deepmind/dm_control) | Reset the cartpole balance task and print its initial position and velocity. |
| 037 | [kevinzakka/mjctrl](https://github.com/kevinzakka/mjctrl) | Change the circle radius in diffik.py and watch the UR5e track it. |
| 038 | [kevinzakka/mink](https://github.com/kevinzakka/mink) | Use inverse kinematics to move the Panda hand 20 cm forward and 20 cm down. |
| 039 | [google-deepmind/mujoco_mpc](https://github.com/google-deepmind/mujoco_mpc) | Toggle the cartpole controller in the GUI and compare pole motion. |
| 040 | [google-deepmind/mujoco_playground](https://github.com/google-deepmind/mujoco_playground) | Change nworld in the quickstart notebook and compare state observation shapes. |

</details>

<details>
<summary><strong>041–050 · Reinforcement learning and locomotion</strong></summary>

Separate task completion from timeout, then measure tracking error on a simulated legged robot.

| Step | Repository | Try this |
| ---: | --- | --- |
| 041 | [Farama-Foundation/Gymnasium](https://github.com/Farama-Foundation/Gymnasium) | Compare CartPole termination and truncation flags under five-step and fifty-step limits. |
| 042 | [DLR-RM/stable-baselines3](https://github.com/DLR-RM/stable-baselines3) | Train PPO on CartPole and compare episode lengths before and after training. |
| 043 | [vwxyzjn/cleanrl](https://github.com/vwxyzjn/cleanrl) | Run ppo.py with three random seeds and plot episode returns. |
| 044 | [Farama-Foundation/PettingZoo](https://github.com/Farama-Foundation/PettingZoo) | Compare Pistonball rewards under two time penalties with identical seeds and actions. |
| 045 | [Farama-Foundation/Gymnasium-Robotics](https://github.com/Farama-Foundation/Gymnasium-Robotics) | Log the distance between achieved and desired goals in FetchReach. |
| 046 | [leggedrobotics/rsl_rl](https://github.com/leggedrobotics/rsl_rl) | Halve PPO’s clipping parameter and compare returns on the same walking task. |
| 047 | [isaac-sim/IsaacLab](https://github.com/isaac-sim/IsaacLab) | Compare velocity tracking in early and late ANYmal-D walking checkpoints. |
| 048 | [unitreerobotics/unitree_rl_lab](https://github.com/unitreerobotics/unitree_rl_lab) | Compare commanded and measured speeds for simulated Go2 and G1 walks. |
| 049 | [NVlabs/ProtoMotions](https://github.com/NVlabs/ProtoMotions) | Compare G1’s simulated walk with the green reference motion frame by frame. |
| 050 | [LeCAR-Lab/ASAP](https://github.com/LeCAR-Lab/ASAP) | Replay the simulated G1 side jump and inspect both feet at landing. |

</details>

<details>
<summary><strong>051–060 · Perception, manipulation and imitation</strong></summary>

Trace an image through pose estimation and a manipulation policy. Test a grasp.

| Step | Repository | Try this |
| ---: | --- | --- |
| 051 | [DLR-RM/BlenderProc](https://github.com/DLR-RM/BlenderProc) | Render depth and instance masks for one tabletop scene from two viewpoints. |
| 052 | [NVlabs/FoundationPose](https://github.com/NVlabs/FoundationPose) | Track a known object through synthetic RGB-D frames and measure translation error. |
| 053 | [ethz-asl/vgn](https://github.com/ethz-asl/vgn) | Compare grasp success rates for piled and tightly packed blocks. |
| 054 | [NVlabs/curobo](https://github.com/NVlabs/curobo) | Plan a simulated arm trajectory, add a box, and replan around it. |
| 055 | [ARISE-Initiative/robosuite](https://github.com/ARISE-Initiative/robosuite) | Run Lift with a Panda arm and measure the cube’s vertical displacement. |
| 056 | [ARISE-Initiative/robomimic](https://github.com/ARISE-Initiative/robomimic) | Train a behavior cloning policy on Lift demonstrations and evaluate ten simulated trials. |
| 057 | [NVlabs/mimicgen](https://github.com/NVlabs/mimicgen) | Generate new stacking demonstrations and compare the blocks’ initial positions. |
| 058 | [HumanCompatibleAI/imitation](https://github.com/HumanCompatibleAI/imitation) | Compare BC and GAIL using the same CartPole expert demonstrations. |
| 059 | [tonyzhaozh/act](https://github.com/tonyzhaozh/act) | Toggle temporal ensembling in ACT and compare simulated cube transfer success rates. |
| 060 | [real-stanford/diffusion_policy](https://github.com/real-stanford/diffusion_policy) | Evaluate two Diffusion Policy checkpoints on Push-T and compare mean scores. |

</details>

<details>
<summary><strong>061–070 · Datasets, tasks and evaluation</strong></summary>

Choose a reset distribution and a success criterion before comparing policies.

| Step | Repository | Try this |
| ---: | --- | --- |
| 061 | [huggingface/lerobot](https://github.com/huggingface/lerobot) | Inspect both arms’ actions during a simulated ALOHA cube handoff. |
| 062 | [mani-skill/ManiSkill](https://github.com/mani-skill/ManiSkill) | Check whether PickCube requires both correct cube placement and a stationary arm. |
| 063 | [Lifelong-Robot-Learning/LIBERO](https://github.com/Lifelong-Robot-Learning/LIBERO) | Reset a LIBERO-Spatial task to three saved states and compare object positions. |
| 064 | [stepjam/RLBench](https://github.com/stepjam/RLBench) | Sample two ReachTarget variations and compare target colors and instructions. |
| 065 | [Farama-Foundation/Metaworld](https://github.com/Farama-Foundation/Metaworld) | Decode the one-hot task identifiers from two MT10 environment observations. |
| 066 | [mees/calvin](https://github.com/mees/calvin) | Record the first failed subtask in each CALVIN instruction sequence. |
| 067 | [facebookresearch/habitat-lab](https://github.com/facebookresearch/habitat-lab) | Compare PointNav success rates and SPL for direct routes and detours. |
| 068 | [allenai/ai2thor](https://github.com/allenai/ai2thor) | Rotate the agent right and list newly visible objects from metadata. |
| 069 | [StanfordVL/BEHAVIOR-1K](https://github.com/StanfordVL/BEHAVIOR-1K) | Choose a cleaning task and check which goal predicates hold at reset. |
| 070 | [allenai/procthor](https://github.com/allenai/procthor) | Generate houses with two seeds and compare room counts and layouts. |

</details>

<details>
<summary><strong>071–080 · JEPA and world models</strong></summary>

Locate the prediction target and determine when the actual observation becomes available.

| Step | Repository | Try this |
| ---: | --- | --- |
| 071 | [facebookresearch/dinov2](https://github.com/facebookresearch/dinov2) | Compare frozen patch features before and after moving an object. |
| 072 | [galilai-group/lejepa](https://github.com/galilai-group/lejepa) | Read the minimal example and isolate the term that prevents representation collapse. |
| 073 | [facebookresearch/jepa](https://github.com/facebookresearch/jepa) | Draw the context and target masks for one training clip. |
| 074 | [facebookresearch/vjepa2](https://github.com/facebookresearch/vjepa2) | Trace how an action enters the action-conditioned video predictor. |
| 075 | [gaoyuezhou/dino_wm](https://github.com/gaoyuezhou/dino_wm) | Follow one planning example from goal image to candidate action sequences. |
| 076 | [facebookresearch/jepa-wms](https://github.com/facebookresearch/jepa-wms) | Compare two predictors under the same environment and planning budget. |
| 077 | [nicklashansen/tdmpc2](https://github.com/nicklashansen/tdmpc2) | Trace where the planner scores a candidate trajectory in latent space. |
| 078 | [danijar/dreamerv3](https://github.com/danijar/dreamerv3) | Map one imagined rollout to the actor and critic updates. |
| 079 | [sg-jepa/sg-jepa](https://github.com/sg-jepa/sg-jepa) | Change gravity in a toy task and compare long-horizon prediction errors. |
| 080 | [facebookresearch/robo_jepa](https://github.com/facebookresearch/robo_jepa) | Identify which robot observations and actions feed the frozen encoder and predictor. |

</details>

<details>
<summary><strong>081–090 · Vision-language-action models (VLA)</strong></summary>

Trace one command through a policy and identify the action units, horizon and handoff point.

| Step | Repository | Try this |
| ---: | --- | --- |
| 081 | [cliport/cliport](https://github.com/cliport/cliport) | Separate the pick and place predictions for one language instruction. |
| 082 | [vimalabs/VIMA](https://github.com/vimalabs/VIMA) | Replace one object image in a multimodal prompt and predict the effect. |
| 083 | [octo-models/octo](https://github.com/octo-models/octo) | Compare language conditioning and goal-image conditioning on the same observation. |
| 084 | [openvla/openvla](https://github.com/openvla/openvla) | Trace a decoded action token back to a physical unit. |
| 085 | [moojink/openvla-oft](https://github.com/moojink/openvla-oft) | Count how many future actions one inference call returns. |
| 086 | [OpenDriveLab/UniVLA](https://github.com/OpenDriveLab/UniVLA) | Follow one video pair through latent action extraction. |
| 087 | [Physical-Intelligence/openpi](https://github.com/Physical-Intelligence/openpi) | Inspect how the policy transforms observations and unpacks an action chunk. |
| 088 | [NVIDIA/Isaac-GR00T](https://github.com/NVIDIA/Isaac-GR00T) | Map one embodiment’s observation keys to its action channels. |
| 089 | [QwenLM/Qwen-VLA](https://github.com/QwenLM/Qwen-VLA) | Sketch the interface between the vision-language backbone and the action expert. |
| 090 | [SpriteWithoutIce/openpi_jepawam](https://github.com/SpriteWithoutIce/openpi_jepawam) | Trace a future-frame target from precomputation to the π₀.₅ training objective. |

</details>

<details>
<summary><strong>091–100 · Robot-use agents (RUA) and failure analysis</strong></summary>

Distinguish a tool proposal from an executed action. Count successes gained and lost on matched starts.

| Step | Repository | Try this |
| ---: | --- | --- |
| 091 | [huangwl18/VoxPoser](https://github.com/huangwl18/VoxPoser) | Turn a spatial instruction into a target map and an avoidance map. |
| 092 | [Hebbian-Robotics/rua](https://github.com/Hebbian-Robotics/rua) | Trace a typed job through validation and compilation without connecting hardware. |
| 093 | [fast-rua/ORA](https://github.com/fast-rua/ORA) | Compare the code and tool-call variants of one simulated task. |
| 094 | [roboterax/Fast-RUA](https://github.com/roboterax/Fast-RUA) | Trace one observation through the tool harness to a proposed skill. |
| 095 | [DAGroup-PKU/PyRUA-Lean](https://github.com/DAGroup-PKU/PyRUA-Lean) | Inspect an example episode and count observation and action tokens separately. |
| 096 | [synsis/StreamRUA](https://github.com/synsis/StreamRUA) | Mark when a streamed instruction becomes executable and when it can be interrupted. |
| 097 | [simpler-env/SimplerEnv](https://github.com/simpler-env/SimplerEnv) | Compare visual matching and variant aggregation for one manipulation policy. |
| 098 | [OpenMOSS/VLABench](https://github.com/OpenMOSS/VLABench) | Break a long instruction into milestones and inspect the success checks. |
| 099 | [RoboTwin-Platform/RoboTwin](https://github.com/RoboTwin-Platform/RoboTwin) | Contrast a clean and a randomized dual-arm task using the same policy. |
| 100 | [EmbodiedBench/EmbodiedBench](https://github.com/EmbodiedBench/EmbodiedBench) | Compare a navigation failure with a manipulation failure and document which observation was missing. |

</details>

<!-- learning:end -->
