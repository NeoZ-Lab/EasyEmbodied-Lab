# EasyEmbodied Lab · Studio guide

**Author ZZH** · [简体中文](studio.zh-CN.md) · [Start here](../README.md) · [Model guide](model-guide.md) · [Architecture](architecture.md)

The Linux host runs the simulation. Your browser shows what the robot is doing. Pause before a grasp, check the last measurement, choose a different action and see whether the robot finishes the task. All robots here are simulated.

**Before you install Studio**, check whether you have the matching `studio-cpu-assets.tar.gz` archive (about 978 MiB). The repository includes the source. The installer checks for the archive locally and installs Python dependencies. The archive has no public download yet. If you don’t have it, the first four options below still work.

For the [robot races](games.md), use **Games** in the Studio navigation or run `./studio games serve`. The [standalone game setup](games.md) and [recorded races](../demo/games/index.html) work independently of the Studio archive.

## Choose a starting point

| Goal | Entry point from the repository root | Requirements and scope |
|---|---|---|
| Watch a decision change | Open [demo/index.html](../demo/index.html) **from your local copy** in a browser. GitHub shows the source. | Eight recorded cases with rotatable geometric reconstructions. The browser recomputes the relevant one of two small JEPA predictors. No account, server, GPU or upstream model weights required. |
| Write a decision rule | Run `python -m first_lab`. Edit [my_policy.py](../first_lab/my_policy.py) and compare again. | Python 3.10+ standard library. Scores a chosen action against recorded outcomes for 108 decisions. See the [first exercise](../first_lab/README.md). |
| Run new Panda physics | Follow the [Panda setup](../panda_lab/README.md), then run `python -m panda_lab`. | Python 3.12 and local dependencies. Supply your own compatible Panda assets or explicitly choose the external download. No Studio archive required. |
| Audit VLA intervention costs | Open [vla_lab/analysis.html](../vla_lab/analysis.html) locally or run `python vla_lab/check.py`. | The [VLA exercise](../vla_lab/README.md) checks 72 recorded development episodes across 143 combinations of 13 policies and 11 budgets. |
| Explore the full simulator | Follow the steps below for [Studio](../studio). | Requires the matching research archive, including runtime geometry, policies, recordings and reports. Optional large-model inference needs additional runtimes and weights. |

## Install with an existing research archive

Use Linux x86-64, Bash, Python 3.12, uv, tar, sha256sum, GNU realpath and tmux. A browser with WebGL 2 supports the 3D view. The first installation needs a Python package source or a populated uv cache.

Run commands at the repository root on the **simulation host**. This example assumes the archive and its matching `.sha256` file are one directory above the repository. Choose an empty, writable data directory on a disk with space for the extracted files, environment, caches and results. Use an absolute path and keep the same `EMBODIED_DATA` in every shell. The default is `data/` under the repository root.

```bash
export EMBODIED_DATA="$PWD/../easyembodied-data"
mkdir -p "$EMBODIED_DATA"
(cd .. && sha256sum --check studio-cpu-assets.tar.gz.sha256)
```

Continue only after the archive check passes. Extract once. The archive already contains the `playground/` directory.

```bash
tar -xzf ../studio-cpu-assets.tar.gz -C "$EMBODIED_DATA"
(cd "$EMBODIED_DATA" && sha256sum --quiet --check playground/FILES.sha256)
```

After the file check passes, install the [pinned dependencies](../playground/requirements.txt). `setup` creates `$EMBODIED_DATA/playground/venv` and runs the asset checks.

```bash
./studio setup
```

Keep the original archive intact. In the extracted working copy, regenerate the bilingual analysis page once before the first test run. `evidence` replaces the workbook, evidence ZIP and their checksums in `$EMBODIED_DATA/playground/export/`. The original archive manifest applies to the freshly extracted files. If the initial check reported an outdated workbook, check it again after regeneration. Resolve any remaining mismatches before starting the service.

```bash
./studio evidence
./studio doctor
./studio test
./studio start
./studio status
./studio doctor --live
```

The launcher binds to `127.0.0.1:7861` by default. For a different server port, set `export STUDIO_PORT=7865` before starting and reuse it for all service commands. `./studio start` uses a tmux session named for the port, such as `easyembodied-lab-7861`. You can also use `./studio serve` in the foreground. Use one method per port.

Each managed launch checks that the port is available, then checks the new service’s startup identifier. A different checkout or data folder cannot take over the named tmux session through the launcher. If you see an occupied port, choose a free one and adjust the SSH destination. Check the original project and data directory before stopping a session.

Diagnostic summaries use English by default. Use `./studio doctor --lang zh` for Chinese, or set `export EMBODIED_LANG=zh` before setup. This setting is independent of the browser language.

## Connect from a browser

On the same machine, open `http://127.0.0.1:7861/` **after startup**. For a remote simulation host, run the following command on your **own computer**, replacing `user@server` with the SSH destination you normally use. Keep this terminal open.

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:7861:127.0.0.1:7861 user@server
```

Open `http://127.0.0.1:7861/?lang=en` locally. If the local port is busy, change the first `7861` in the forwarding rule to `17861` and use `http://127.0.0.1:17861/`. The second port must match `STUDIO_PORT` on the server. VS Code Remote SSH can also forward that server port.

## Try a controlled comparison

Append a route from the table to the address after the slash, for example `http://127.0.0.1:7861/?lang=en#/models?case=shift-1`. These routes require a running Studio instance with the corresponding assets.

| Route | What to try |
|---|---|
| `#/models?case=shift-1` | Pause at Panda frame 72. Compare the two menu orders. Toggle JEPA on side A and check which action changed. Side B keeps the recorded combined policy. |
| `#/home?task=shift&mode=coach&seed=447&at=choice` | Choose before revealing the advice. Try the old cup position, rewind to the decision, then rescan. Follow both runs to the end. |
| `#/g1?task=kitchen-watch&mode=coach&seed=3&at=choice` | At frame 546, compare the jaw gap with the cup offset relative to the fingers. Open the votes and identify why geometry rejects the proposed hold. Repeat with `seed=6`. |
| `#/pair?case=turn&seed=0` | Compare a preselected Go2 route with a turn that uses a fresh range reading. Both sides advance on the same simulation clock. |
| `#/pair?case=stroke&seed=4603` | Compare the door travel after contact. Did touching the door complete the task? |
| `#/piano?task=crossfade` | Listen after a missed note. Compare retrying with rejoining the beat. A click or key press enables browser audio. |
| `#/fork?seed=37&frame=60` | Inspect the recorded LIBERO handover. Live LIBERO control needs a separate compatible runtime and starting states. |

Use `#/tasks` to browse tasks, `#/practice` to answer questions and `#/pair` for side-by-side runs. The [model guide](model-guide.md) explains the measurements and matched results.

### Make the cup decision with and without JEPA

Open `http://127.0.0.1:7861/?lang=en#/home?task=shift&seed=447&mode=coach&at=choice&view=lite&prediction=monitor`. The live Panda stops at frame 72. Under **Settings → State-JEPA**, switching modes restarts the same seed and runs back to the decision. Export a trajectory first if you want to keep it.

| Setting | What reaches you before you choose |
|---|---|
| `off` | No predictor is attached. Compare the same two wrist images and choose reuse or rescan. |
| `monitor` | JEPA runs locally. The server withholds scores and suggestions until you commit. After choosing, inspect the trace, then retry. |
| `control` (default) | See the error, optionally apply the threshold, or inspect Fast-RUA advice on a cache hit. The CPU exercise makes no new RUA call. |

For this seed, the position estimate is 840 ms old and the newest displayed wrist image is 1,080 ms old. The 19-frame peak is 17.52 times the threshold. The archived prompt was capped at 6. These ratios measure error, not a probability. A saved decision keeps its actual images. Previewing options uses the full simulation state and discloses outcomes. Use the [paired experiments](experiments.md) for scoring and keep practice separate.

## Controls and replay

| Context | Controls |
|---|---|
| Live task | `Space` plays or pauses, `.` steps once, `←` and `→` move through history, `R` resets. Drag to orbit, scroll to zoom or select 2D. |
| Decision practice | Press `1`, `2` or `3` for a listed choice. A preview runs on a copy of the simulation state. |
| Panda arm | `W/S` forward and back, `A/D` sideways, `Q/E` up and down, `G` opens or closes the gripper. |
| Go2 and G1 | `W/S` forward and back, `A/D` turn, `Q/E` step sideways. Use the reach control when G1 stands near a panel. |
| Piano | Left hand `A S D F G`, right hand `H J K L ;`. Mouse and touch also work. |
| Recorded model comparison | `J` and `F` toggle JEPA and Fast-RUA on A. `R` jumps back to the decision. |

**Rewind and branch.** Scrubbing shows past frames. Retrying from the selected frame restores physics and controller state, then replaces the later trajectory. Export first to keep the old branch. In a paired run, take either side into a single task to continue from that state. An episode that ends early stays on its final frame.

**Save a session.** Press `P` in a single live task. The task list in the same tab keeps up to four bookmarks. The server stores explicit snapshots for up to six hours and automatic recovery points for up to 20 minutes, subject to capacity. A restart clears them. If SSH drops, keep the tab open, reconnect the tunnel and use the recovery control. Resuming releases held keys and starts a new rewind history.

**Keep a replay.** After advancing a single or paired run, press `U` to export the current timeline as a standalone HTML replay. You can inspect it offline. Returning to editable physics requires a live snapshot. The JSON download preserves trajectory data for analysis.

## What the CPU service computes

- **V4.1 Flash** supplied recorded task plans during preparation. Playing a task sends no Flash request.
- **JEPA** computes prediction errors when the target observation arrives. Check the role indicator to see whether the error affected the action or was only monitored.
- **Fast-RUA** can supply a cached recommendation on matched inputs. A split vote, a missing match or a geometry veto can trigger a local fallback. Other tasks use only local control.
- **Live inference** is disabled by default. Local Fast-RUA and π₀.₅-JEPA inference require additional software and upstream weights outside the archive. The CPU walkthrough uses neither. A saved recommendation and a new inference have different costs.

## Verify and troubleshoot

Run `./studio doctor` to check the local files, `./studio doctor --live` to also check the service and `./studio test` for the simulator tests. The [launcher](../studio) stores logs under `$EMBODIED_DATA/playground/logs/`. For controlled branch regeneration and its overwrite behavior, see the [model guide](model-guide.md).

| Symptom | Check |
|---|---|
| Setup reports missing or stale assets | Check `EMBODIED_DATA`, the archive version and `playground/FILES.sha256`. Look for an extra nested `playground/`. Keep versions in separate data directories. |
| The browser cannot connect | Run `./studio status` on the simulation host. Check both tunnel ports and the log `studio-7861.log` for the default port. |
| Rendering is slow | Try `#/go2?view=lite` for live simulation or `#/models?case=shift-1&lite=1` for model replay. 2D reduces browser drawing work. |
| A video plays but manual control is absent | Check which runtime and task assets are installed. Recorded LIBERO playback and live takeover have separate dependencies. |
| A cached suggestion is missing | Check the displayed input match and fallback. A repeated seed can produce a different observation after manual intervention. |

Use `./studio stop` to end a tmux service or `./studio restart` to reload it. Both interrupt sessions on that port. For a foreground server, use `Ctrl+C` in its terminal. Check [credits and scope](../AUTHORS.md) before reusing third-party material.
