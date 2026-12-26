# How the simulation films were made

EasyEmbodied Lab · Author ZZH · [简体中文](simulation-films.zh-CN.md) · [Videos](../README.md#demo-videos)

The [offline player](../demo/videos.html) shows seven edited simulations. The [moving tray](tray-shift.md) is a new MuJoCo experiment on two arms. The other six films use the original Studio recordings. A renderer adds lights, materials, camera angles and set dressing after each run. The controller never sees those images. The MP4s show recorded motion, including missed grasps, a skipped note and the second attempt at the pressure plate.

| Film | What drives the picture |
| --- | --- |
| [Panda and reBot](tray-shift.md) | Joint and object poses from [two forks per arm](../examples/tray_shift/simulation.py). The slider compares the same simulation time, even when the video pauses or cuts back. |
| [Refraction and Four Octaves](../playground/instrument.py) | The G1 body carries two custom five-finger tools. All 88 keys move independently. The 49-pitch passage runs from E2 to E6. The little keyboard shows registered keys. Both films keep the audio from the original simulated performances. |
| [Go2 and G1 at the gate](../playground/relay_rig.py) | The treadle, gate, robots and switch follow the recorded poses. The lights indicate pressure, clearance and latch state. |
| [Grip check and cup recovery](../playground/kitchen_rig.py) | The lab's custom parallel jaws attach to G1's right wrist. The grip check holds the decision frame for two seconds. The recovery edit skips intervals between attempts. |
| [Panda at the cabinet](../playground/workbench.py) | The cup, tray, door and arm follow one continuous episode. The JEPA-triggered measurement and the door retry belong to this run. |

Videos are 1920 × 1080 at 25 frames per second. The bottom strip shows recorded measurements. The moving mark reads `EasyEmbodied Lab`. The silent WebP previews shorten or speed up the same shots. See [asset origins](../AUTHORS.md).

## Render your own frame

First [install the robot files](tray-shift.md) in the CPU simulator environment. Choose new output directories on a data volume. This example uses Bash and stores three folders under the path you set.

```bash
export RENDER_ROOT=/path/to/a/new/run
python -m examples.tray_shift --out "$RENDER_ROOT/run"
python -m tools.films.prepare "$RENDER_ROOT/run" "$RENDER_ROOT/cache" \
  panda-reuse panda-rescan rebot-reuse rebot-rescan
```

[Preparation](../tools/films/prepare.py) checks the arm revision and reproduces each world pose from its joint positions. It saves the original local mesh transforms and recorded rigid-body transforms separately. **Keep this cache private.** It contains robot meshes governed by their upstream licences.

For the optional film renderer, create a second environment with Python 3.11 on Linux x86-64. We tested the Blender 4.5.3 Python wheel on CPU. The two environments exchange files, so the simulator keeps its own NumPy version.

```bash
python3.11 -m venv "$RENDER_ROOT/renderer"
PY="$RENDER_ROOT/renderer/bin/python"
"$PY" -m pip install bpy==4.5.3 numpy==1.26.4
"$PY" -m tools.films.render "$RENDER_ROOT/cache" "$RENDER_ROOT/stills" \
  rebot-reuse --frame 96 --threads 8 --samples 12
"$PY" -m tools.films.render "$RENDER_ROOT/cache" "$RENDER_ROOT/stills" \
  rebot-rescan --frame 96 --threads 8 --samples 12
```

Frame 96 is 3.84 s. Change the take name to `panda-reuse` or `panda-rescan` to compare the other arm. Use `--count 10` for ten consecutive frames. Lower `--width` and `--samples` for a quick camera check. The renderer writes clean PNGs before captions, sound, watermark and editing. Each tray view is square for side-by-side playback. Set `EEL_LATO_DIR` to a local Lato font directory for the small printed labels, or use the bundled Blender font.

## Working with Studio recordings

The [other scene builders](../tools/films) take **local Studio pose recordings** and the matching robot assets. The published MP4s and study tables do not contain the 3D states. With the original Studio setup and a directory of matching `TAKE.json` files, run `tools.films.prepare` from the simulator environment as above. The supported names are `home`, `encore`, `octaves`, `relay`, `fingers` and `upright`. Use the original frame number before any cuts. For example, the grip decision is frame 546 of `fingers`.

A Studio file contains a `frames` array. Each `pose` stores one absolute XYZ position in metres and one WXYZ quaternion per non-world MuJoCo body, in model order. The piano also uses `registers.active`. The relay uses `relay.pad`, `relay.high` and `relay.latched`. Use the same body layout, task variant and sampling rate as the source. A matching array length alone cannot detect a different ordering or calibration. Report experiments from the simulator logs. Lighting, covers, cables, finishes and background equipment are visual details. They do not add collision or sensing tests.
