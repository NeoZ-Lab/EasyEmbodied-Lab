# Model Rush · 男模女模向前冲

**EasyEmbodied Lab · Author ZZH** · [简体中文](games.zh-CN.md) · [Home](../README.md) · [Open the arena](../demo/games/index.html)

Ten G1s set off together. After 22 metres, a single physics step separates the first two finishers. Does swapping their lanes change the outcome?

![Go2 passes a sweeper and G1 reaches for both buttons.](media/model-rush.webp)

## Watch a heat

Open [demo/games/index.html](../demo/games/index.html) from an extracted checkout in a recent browser with JavaScript and gzip decompression. Keep the CSS and JS files beside it. Select **EN** at the top. WebGL 2 draws the 3D view, with an overhead diagram available on browsers without WebGL.

- **Featured** contains five recorded API races. In Split Canyon, ChatBIT wins by 0.090 seconds. In Grand Finale, jump to the right-hand event at 20.384 seconds for a close-up of both contacts.
- **Expert cup** and **Classic cup** each follow the same ten models across five courses. Select **Compare cups** for a side-by-side view or **Finish judge** to inspect a close finish. Scroll down to the standings and select any time to watch the final two seconds of that racer's run. These are separate runs from Featured.
- Click a racer to follow it. Select Race to return to the field. Drag to orbit and double-click to reset. Space plays or pauses, arrow keys skip two seconds and 1–4 switch cameras. Use the timeline or select a highlight.
- **Robot decisions** shows the observation, menu, returned number, command delivered and progress in the next interval. The viewer interpolates joint poses sampled at 25 Hz. Events and finishes use the simulation clock at full physics resolution. Watching or importing JSON makes no API calls.

## Classic five

| Course | Robot | Challenge |
| --- | --- | --- |
| Tidal Rush · `surf` · 15 m | Go2 or G1 | Two sweepers with periods of 6.4 and 5.2 seconds. Pick a side, then take the pressure plate detour or wait for another racer to open the gate. |
| Split Canyon · `canyon` · 15 m | Go2 or G1 | Pass three offset islands. Trade the width of an opening against the cost of crossing the deck. |
| Signal Sprint · `signal` · 14 m | G1 | Press a button before and after a moving barrier. Either hand can open the door by depressing the corresponding button at least 9 mm. |
| Floodgates · `locks` · 15 m | G1 | Pass the island, tip a hinged lever by at least 0.12 rad with the corresponding hand and race for the shared gate. |
| Grand Finale · `final` · 18 m | G1 | A moving barrier, split path, two-hand lock and shared gate. Press both buttons together or in sequence. Each hand must depress its own button at least 9 mm. |

Hand locks open independently per lane. Each G1 rubber hand has to touch its own control at the required displacement. The controller repositions and retries if it misses. At the shared gate, contact and more than 2.9 mm of treadle travel in any lane trigger one physical shutter. On the classic courses it stays open for six seconds after reaching 1.61 m. A robot in the opening keeps it up. Late arrivals can trigger it again.

Every entrant in a heat uses the same robot and tools. Robots settle for half a second inside one MuJoCo world and start on the same tick. Every two simulated seconds they decide concurrently. The clock and mechanisms pause while the models respond. A single four-second boost raises the forward command cap from 0.60 to 0.85 m/s. Actual speed depends on locomotion and contact. The approach locks in a route near an obstacle.

Falling or leaving a lane resets only that racer to the previous checkpoint for two seconds. A spent boost stays spent. Each racer must clear all checkpoints in order within 60 seconds. The first torso root over the line wins. Go2 is judged every 5 ms and G1 every 2 ms, with ties on the same physics step. Remaining entrants continue to the line or receive a DNF on timeout.

## Expert five

The 60-second limit and four-second boost are unchanged. Rotating arms, bridges and trolleys move in the MuJoCo world. Playback follows measured joint angles, travel and activation times.

| Course | Robot | Challenge | Cup finishes |
| --- | --- | --- | ---: |
| Sky Crossing · `skyway` · 18 m | Go2 or G1 | Three 2.56 m gaps. Read the crosswind and choose between a sliding 0.64 m plank and a fixed 0.88 m bridge. | 8/10 |
| Counterspin · `vortex` · 19.5 m | Go2 or G1 | Two counter-rotating arms surround a pendulum. Wait for an opening or rush past. The last gate holds for 3.4 s. | 4/10 |
| Pendulum Code · `cipher` · 18 m | G1 | Press the one-bar lamp before the two-bar lamp. The order reverses at the second door. A wrong input locks the controls for 1.8 s. A pendulum and a split path separate the doors. | 2/10 |
| Freight Dock · `freight` · 19.8 m | G1 | Touch the handle with both hands and push the unpowered rail cart 1.30 m. Pick an exit, clear the rotor, tip a lever and use the shared gate. | 9/10 |
| Deepwater Final · `summit` · 22 m | G1 | Dodge, cross the sliding bridge, enter a button sequence, push a trolley and catch a 3.8 s gate window. | 4/10 |

## Finish judge and lane checks

**Finish judge** shows each torso root's signed distance from the finish. The picture is sampled every 40 ms. The judge uses the engine's full step rate. The higher-rate offsets in the recordings were regenerated from the initial state and recorded commands, after checking every sampled pose, observation, mechanism event and score. Times are simulation times.

At 51.744 s in Deepwater Final, Qwen3 8B was 0.247 mm beyond the line. ChatBIT 30B was 0.173 mm short and crossed on the next step at 51.746 s. The two checks reapply the recorded commands without new model calls. Swapping the first two finishers kept Qwen3 8B ahead. Reversing the whole field put ChatBIT 30B ahead at 51.740 s. Neither check changes the score. A one-step margin is sensitive to lane order.

## Robot geometry

The browser uses the competition's Go2 and G1 kinematic trees. It attaches 33 Go2 and 29 G1 visual parts at their [MuJoCo mesh transforms](../tools/build_race_meshes.py). Close-ups use about 118,500 triangles for Go2 and 119,300 for G1, with lighter meshes at a distance. The 23-DoF G1 has fixed rubber hands, as in [Unitree's G1 description](https://github.com/unitreerobotics/unitree_ros/blob/master/robots/g1_description/g1_23dof.xml). The dark sensor insert, team accents and tracking labels are visual only. The original meshes, policies and collision definitions are unchanged. [Viewer data](../demo/games/geometry.js) and standalone exports include the upstream credits and notices, including the [Go2 mesh notice](../demo/games/LICENSE-Go2.txt) from [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie/blob/fb36886b3023db08c198264e1e9956ab202c3e3b/unitree_go2/LICENSE).

## Take a lane

With Studio already installed, keep your existing `EMBODIED_DATA` and select **Games** in the navigation or run `./studio games serve`. For a standalone installation, use Linux, Bash, Python 3.12 and uv. Run from the checkout root.

```bash
export EMBODIED_DATA="$PWD/../easyembodied-games-data"
./studio games setup
./studio games serve
```

Open `http://127.0.0.1:7880/games/`. For a remote host, forward the port with SSH using `-L 7880:127.0.0.1:7880`. Select **New race**, check **You** and at least one opponent, then choose a skill from the same menu each round. You can seek during the race and save a replay at the end.

Choose a single course, **Classic five**, **Expert five** or **All ten**. Each set starts with two Go2 heats and continues with three G1 heats. Select **Next race** after each finish. Browser races live in the current page. Download the heats you want to keep before refreshing.

The installer takes the required files from pinned revisions of [Go2 Atomic Skills](https://github.com/SafeRoboticsLab/go2_atomic_skills/tree/ce0169d179525c72c712df8e62475e2a0536d124) and [Unitree RL Gym](https://github.com/unitreerobotics/unitree_rl_gym/tree/276801e46c5d433564f24658bac64f254b7d2d4b), including the upstream licenses. It verifies 52 files, about 47 MiB. Python packages and a one-time CPU PyTorch conversion require additional space. To reuse a Python interpreter with torch and NumPy, set `GAMES_EXPORT_PYTHON` to its absolute path. Races run on CPU independently of the full Studio archive.

For offline robot installation, use `./studio games setup --from-dir /path/to/deps` with matching `go2_atomic/` and `unitree_rl_gym/` subdirectories. Python dependencies still require a populated uv cache or a reachable package index. Run `python3 -B -S tools/game_assets.py check` to verify the upstream files.

## Enter API models

The default server supports a human and four local policies. For live API entrants, set the gateway on the simulation host. The key stays on the server. The existing [HTTPS client](../inference/deepseek_client.py) uses OpenAI-style `/v1/models` and `/v1/chat/completions` on port 443. Replace the example host.

```bash
export EASYEMBODIED_FLASH_BASE_URL=https://your-gateway.example/v1
read -rsp 'API key: ' EASYEMBODIED_FLASH_API_KEY
export EASYEMBODIED_FLASH_API_KEY
./studio games models
./studio games models --probe
./studio games serve --online
```

`models` lists candidates, filtering known audio, retrieval and OCR entries. Adding `--probe` sends each candidate one real test question. Each heat sends up to 30 inference requests per API entrant. A ten-race series can send up to 300 per model, twice that with reversed lanes. The online server binds to loopback. Run it on a trusted host, since other users of that machine may also reach its port. The common deadline defaults to 45 wall seconds per round. Use `--timeout` to change it. Invalid, late and truncated replies result in a logged hold. No bot answers on a model's behalf. A failed request may still incur usage. Displayed model identifiers come from the gateway and do not independently verify the weights.

## Command line and reproduction

```bash
./studio games courses
./studio games race --course final --players pilot,scout,rival,surfer --seed 3
./studio games race --course canyon --robot g1 --players pilot,scout --swap
./studio games race --online --players qwen3.8-27b,deepseek-v4.1-flash --course locks
./studio games race --online --players all --course hard --seed 102 --out "$EMBODIED_DATA/games/advanced-102"
```

The last two commands use the configured API. Select 2–12 distinct entrants. Use `--players all` when the filtered catalogue contains 2–12 compatible chat models. Otherwise pass a comma-separated list of model IDs. Use `--course classic` or `--course hard` for one set, or `--course all` for ten races. Add `--swap` to repeat each heat with reversed lanes and the same initial conditions. Each run creates a fresh directory with per-heat JSON, `standings.json` and a self-contained `index.html`. To repackage a heat from the last example, use `./studio games replay "$EMBODIED_DATA/games/advanced-102/01-skyway.json" --out "$EMBODIED_DATA/games/skyway.html"`. Finishers get one point per opponent beaten and half a point for each tie. DNFs score zero. Finish count and then first-place count break points ties.

Both cups used seed 102, Go2 for the first two races and G1 for the remaining three. In the classic cup the ten entrants returned 908 valid decisions and finished 49 of 50 starts. DeepSeek V4.1 Flash scored 36 points, DeepSeek V4 Flash 31.5 and Qwen3 32B 31. PanGu timed out after a reset in Tidal Rush.

The expert cup had 1,308 valid decisions, three timeouts and two format errors. Racers finished 27/50 starts and reset 26 times. The first three were DeepSeek V4.1 Flash with 30.5 points, ChatBIT 30B with 27 and Qwen2.5 14B with 23. The third heat was interrupted at 26 s and restarted under the same conditions. Only the complete run counted. The classic cup uses the original recordings. The expert prompt corrects the earlier fixed Go2 description and adds obstacle state. These are individual competitions. They do not isolate the effect of difficulty or establish general model rankings.

| Shared tool | What it does |
| --- | --- |
| [RUA-style skills](../easyembodied/games/skills.py) | Each stage offers numbered skills based on the approach, committed route and remaining boost. RUA here describes the tool interface. The grasp study's Fast-RUA checkpoint is not used. |
| [SLAM](../playground/race/navigation.py) | Planar EKF-SLAM estimates the robot position and previously unknown landmark locations from a biased odometer, measured heading and relative ranges and bearings to visible tags. |
| [Course VLA](../playground/race/navigation.py) | A 48×48 two-channel overhead semantic image shows cyan and amber course markers. A small conditional regression policy predicts forward and lateral velocity from the image and a colour instruction. It fits on 4,096 synthetic demonstrations on first use. Its vocabulary is limited to marker following. |
| [RL gait and feedback control](../playground/race/gait.py) | Go2 PPO or G1 LSTM runs at 50 Hz. Each robot keeps its own history. All motor commands are written before the shared physics step. G1 also uses joint feedback, [arm control](../playground/race/hands.py) and contact checks. |

Audit files with `python3 -B -S tools/build_races.py` or add `--league` for the classic cup or `--hard` for the expert cup. Add `--export OPEN.html` to pack all three collections in one standalone page. The commands below re-execute the saved choices through physics and compare observations, events, finishes and sampled motion. No model requests are made. For full Studio, substitute `playground/venv` for `games/venv`.

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
py="$EMBODIED_DATA/games/venv/bin/python"
"$py" -B tools/build_races.py --simulate
"$py" -B tools/build_races.py --league --simulate
"$py" -B tools/build_races.py --hard --simulate
"$py" -B -m playground.race.navigation
```

To verify the display meshes, run `python -B tools/build_race_meshes.py --check` in Studio with the original robot files and `fast-simplification`. For maintainers, `tools/build_races.py --hard --finish-samples --review-lanes` runs physics again and updates that replay pack.

On 1,024 held-out synthetic inputs, forward and lateral mean absolute errors against the teacher were about 0.00045 and 0.00294 m/s. Swapping the colour instruction raised them to 0.695 and 0.306 m/s. This tests marker following. All results are from simulation.
