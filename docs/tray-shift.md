# A moving tray, two robot arms

EasyEmbodied Lab · Author ZZH · [简体中文](tray-shift.zh-CN.md) · [Home](../README.md#experiments)

[Watch the 16-second comparison](https://raw.githubusercontent.com/NeoZ-Lab/EasyEmbodied-Lab/main/docs/media/videos/panda-rebot.mp4) or open [the player](../demo/videos.html) after downloading the repository. Set the comparison slider to **3.84 s**. Switch between A and B and look at the finger nearest the middle of the cup. In A it goes inside the rim. In B both pads close on the outside.

The left and right views show independent simulations of the **Franka Emika Panda** and the **Seeed reBot Arm B601-DM**. The useful comparison is between two decisions on the *same arm*. The robots have different reach, grippers and dynamics.

## Run it on CPU

Use a clean Python 3.12 environment in the checkout. The [Panda requirements](../panda_lab/requirements.txt) pin MuJoCo 3.3.7 and NumPy 2.2.6. The numerical run needs neither a display nor an API key.

```bash
python -m pip install -r panda_lab/requirements.txt
python -m examples.tray_shift fetch
python -m examples.tray_shift --shift-mm 34
python -m examples.tray_shift --shift-mm 0
```

Only `fetch` downloads robot files. It checks file sizes and SHA-256 digests against the [Panda](../panda_lab/data/menagerie.json) and [B601-DM](../examples/tray_shift/b601.json) lists. Set `EMBODIED_DATA` to a data directory before fetching to keep both models under its `playground/deps` directory. Otherwise the [Panda Lab cache](../panda_lab/README.md) is used. To run only one arm, append `--arm panda` or `--arm rebot` to both commands.

If you already have the pinned Seeed files, point the installer at the `DM` directory containing `mjcf/` and `meshes/`.

```bash
python -m examples.tray_shift fetch --arm rebot --from-dir /path/to/Rebot_Arm_description/DM
```

On a computer with a display, `--view` plays back the joint and cup poses from the run you just computed. The viewer has its own scene and never feeds actions into scoring. Press `[` and `]` in MuJoCo to change cameras. On macOS use `mjpython` to launch the interactive viewer.

```bash
python -m examples.tray_shift --arm rebot --view rescan
python -m examples.tray_shift --arm panda --view reuse
python -B -m unittest examples.tray_shift.test_simulation
```

## What the controller knows

1. The cup starts on a rail with a known X coordinate. A simulated line scanner casts 341 downward rays, spaced 0.5 mm apart along Y. The midpoint of the two rim edges gives the initial target. This is idealized range sensing along one axis.
2. A spring-damper drive moves the tray. Only contact carries the free cup. It has a bottom, an open wall made of 24 panels and a solid handle. The gripper can enter the opening.
3. At **1.92 s** each arm saves its full MuJoCo integration state and inverse-kinematics target. A reuses the first measurement. B reads the range scanner again. The motion schedule, control budget and remaining waypoints match. The fork restores the same state byte for byte.
4. The [controller](../examples/tray_shift/simulation.py) solves inverse kinematics in scratch memory at 250 Hz. Position actuators and bias compensation drive the arm. MuJoCo integrates at 1 kHz. The observer records poses and force-bearing contacts at 25 Hz. No weld or scripted attachment holds the cup.
5. The video pauses at the fork and after the missed lift. At **7.12 s of video**, the clock returns to **1.92 s of simulation** for B. The first attempt is cut after the miss. The runner evaluates both branches for the full ten seconds.

`held` requires contacts on both fingers above 0.01 N, cup centre above 170 mm and tilt below 15° at every sample from 6.24 to 7.24 s. `placed` requires no finger support, over 0.1 N of coaster support, tilt under 8° and a centre within 15 mm of the target over the final 0.48 s.

## What happened in the filmed run

The commanded shift was +34 mm. The second scan measured +33.75 mm. Lift is the peak rise of the cup centre relative to the fork.

| Arm | A · first reading | B · new reading | Final support in B |
| --- | ---: | ---: | ---: |
| Panda | 0.99 mm, missed | 148.01 mm, placed | 1.04 N |
| reBot B601-DM | 0.61 mm, missed | 150.63 mm, placed | 1.04 N |

With zero travel both choices produced identical trajectories and both arms placed the cup. At −34 mm both missed on A and placed on B. Try an intermediate value between −34 and +34. These deterministic checks describe this fixture. They do not estimate a success rate, speed advantage or real-hardware reliability.

This example uses classical control. The [Panda experiment with JEPA and Fast-RUA](../panda_lab/README.md) has its own observations, snapshots, cup geometry and 24 moving-cup trials. Its numbers apply only to that experiment.

## Why these models

- [Newbury and colleagues, Table VIII](https://h2t.iar.kit.edu/pdf/Newbury2023.pdf#page=12) counted Panda 15 times and UR5 nine times. Panda was the most frequent individual arm in their grasp-synthesis survey. We use the [MuJoCo Menagerie description](https://github.com/google-deepmind/mujoco_menagerie/tree/fb36886b3023db08c198264e1e9956ab202c3e3b/franka_emika_panda) with its seven joints, native gripper tendon and the Studio contact settings for the pads.
- The [Seeed B601-DM model](https://github.com/Seeed-Projects/reBot-DevArm/tree/d36bda5c5afeb87d420a72cbc38ee9ac15d27465/Rebot_Arm_description/DM) includes six arm joints, sliding fingers, separate visual surfaces and detailed finger collisions. Its coloured MJCF has no actuators. We add bounded position servos for simulation, a 120 mm fixed riser to keep joint 4 within limits and a grasp point 17 mm behind the tips. These settings have not been calibrated on a physical arm.

The clips use [optional offline rendering](simulation-films.md). Geometry files stay in the local cache under the upstream terms. See [credits and provenance](../AUTHORS.md).
