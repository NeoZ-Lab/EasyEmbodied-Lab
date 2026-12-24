"""Export a self-contained paired OpenPI lesson directly from the numerical evidence ZIP."""
from __future__ import annotations

import argparse
from base64 import b64encode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import struct
from zipfile import ZipFile
import zlib

from ..pi_study.report import _compare
from ..pi_study.run import CONDITIONS, LENGTH, MODELS, SEEDS, START, TASKS, check, file_sha

TICKS = (0, START)


def _png(image):
    """Lossless 256-square RGB still. No conversion of the policy input values."""
    check(image.shape == (256, 256, 3) and image.dtype.name == "uint8", "Bad camera input")

    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))

    rows = b"".join(b"\x00" + row.tobytes() for row in image)
    header = struct.pack(">IIBBBBB", 256, 256, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")
    return b64encode(png).decode("ascii")


def _files(path):
    with ZipFile(path) as archive:
        expected = json.loads(archive.read("manifest.json"))["sha256"]
        check(len(archive.namelist()) == len(expected) + 1 and
              set(archive.namelist()) == set(expected) | {"manifest.json"}, "Bad archive inventory")
        data = {}
        for name, digest in expected.items():
            check(name.endswith((".json", ".jsonl", ".npz")), "Use a numerical archive without videos")
            raw = archive.read(name)
            check(sha256(raw).hexdigest() == digest, f"Bad evidence hash for {name}")
            data[name] = raw
    return data


def _npz(raw):
    import numpy as np

    with np.load(BytesIO(raw), allow_pickle=False) as f:
        return {k: f[k] for k in f.files}


def _case(data, item, prompt, still):
    import numpy as np

    uid = item["episode"]
    check(re.fullmatch(r"20\d{6}T\d{6}Z-[0-9a-f]{10}", uid), "Unexpected episode ID")
    base = f"raw/episodes/{uid}/"
    evidence = {f: data[base + f] for f in ("meta.json", "trace.jsonl", "features.npz")}
    evidence.update({f"input_{t}": data[f"witness/{uid}-{t}.npz"] for t in TICKS})
    check(item["evidence"] == {name: sha256(raw).hexdigest() for name, raw in evidence.items()},
          "Episode evidence changed")
    meta = json.loads(evidence["meta.json"])
    trace = [json.loads(line) for line in evidence["trace.jsonl"].splitlines()]
    receipt = json.loads(data[f"replays/{uid}.json"])
    n = item["steps"]
    check(meta["id"] == uid and meta["instruction"] == prompt and meta["seed"] == item["seed"]
          and meta["policy"] == item["policy"] and meta["task"] == f'libero_spatial_t{item["task"]}'
          and meta["fault"]["kind"] == item["condition"] and meta["video_fps"] == 20
          and receipt["evidence"] == item["evidence"] and receipt["frames"] == len(trace) == n + 1
          and meta["steps"] == n and n > START + LENGTH and n <= 220
          and receipt["success"] == trace[-1]["success"] == item["success"] == meta["success"]
          and (item["success"] or n == 220) and trace[0]["signature"] == item["reset_signature"]
          and receipt["trajectory"] == item["trajectory"] == meta["digest"]
          == sha256("".join(r["signature"] for r in trace).encode()).hexdigest(),
          "Replay receipt or case differs")
    check(all(r["step"] == t and r["episode"] == uid and bool(r["sensor_fault"]) ==
              (item["condition"] == "occlude" and START <= t < START + LENGTH)
              and (not t or r["action"] == r["command"]) for t, r in enumerate(trace)),
          "Changed command alignment or sensor window")
    arrays = _npz(evidence["features.npz"])
    calls = list(range(0, n, 5))
    commands = np.array([r["action"] for r in trace[1:]])
    state = np.array([r["state"] for r in trace])
    check(calls == arrays["t"].tolist() and commands.shape == (n, 7)
          and np.array_equal(commands, arrays["actions"][:, :5].reshape(-1, 7)[:n])
          and (np.abs(commands) <= 1).all() and state.shape == (n + 1, 8) and np.isfinite(state).all(),
          "Invalid command or state history")
    inputs, views = {}, {}
    for t in TICKS:
        obs = _npz(evidence[f"input_{t}"])
        check(str(obs["signature"]) == trace[t]["signature"] and int(obs["key"]) == trace[t]["key"]
              and np.array_equal(obs["state"], state[t]), "Witness and trace differ")
        inputs[t] = obs
        views[str(t)] = dict(images=[still(obs[k]) for k in ("front", "wrist")], key=int(obs["key"]))
    run = dict(item=item, inputs=inputs, prompt=prompt, keys=[trace[t]["key"] for t in calls],
               features={k: arrays[k][[0, calls.index(START)]] for k in ("actions", "z", "q")},
               history=[r["signature"] for r in trace[:START]], action_at_start=trace[START]["action"])
    display = dict(views=views, commands=commands.tolist(), xyz=(state[:, :3] * 1000).tolist(),
                   steps=n, success=item["success"], id=uid)
    return run, display


def _pair(a, b, masking):
    """Action i was selected for t=i and applied before observation i+1."""
    from math import dist

    n = min(a["steps"], b["steps"])
    first = next((i for i in range(n) if a["commands"][i] != b["commands"][i]), None)
    check(first is not None and first + 5 <= n, "No complete first divergence")
    check(first == (START if masking else 0), "Unexpected first different command")
    check(a["xyz"][:first+1] == b["xyz"][:first+1], "Earlier physical states differ")
    distance = [dist(a["xyz"][i], b["xyz"][i]) for i in range(n + 1)]
    return dict(first=first, distance=distance)


def panel(path):
    """Audit all 24 trials and re-use the release study's original pairing and mask checks."""
    data = _files(path)
    summary = json.loads(data["summary.json"])
    check(summary["design"] == json.loads(data["design.json"]) and len(summary["episodes"]) == 24,
          "Expected the complete matched study")
    images, ids = [], {}

    def still(rgb):
        key = sha256(rgb.tobytes()).hexdigest()
        if key not in ids:
            ids[key] = len(images)
            images.append(_png(rgb))
        return ids[key]

    archive = {(r["policy"], r["task"], r["seed"], r["condition"]): r for r in summary["episodes"]}
    runs, cases = {}, {}
    for t in TASKS:
        for s in SEEDS:
            episodes = []
            for p in MODELS:
                for c in CONDITIONS:
                    k = (p, t, s, c)
                    run, display = _case(data, archive[k], summary["prompts"][str(t)], still)
                    runs[k] = run
                    episodes.append(display)
            comparisons = []
            for i, j in ((0, 2), (1, 3), (0, 1), (2, 3)):
                comparisons.append(dict(a=i, b=j, **_pair(episodes[i], episodes[j], i // 2 == j // 2)))
            cases[f"{t}-{s}"] = dict(episodes=episodes, comparisons=comparisons)
    checked = _compare(runs)
    check(all(summary[k] == v for k, v in checked.items()), "Scores differ from the frozen evaluation")
    for model, arm in enumerate(MODELS):
        for r in checked["front_mask"][arm]["cases"]:
            pair = cases[f'{r["task"]}-{r["seed"]}']["comparisons"][2 + model]
            pair["mask"] = r
    return dict(images=images, cases=cases, totals=summary["success"]["all-all"],
                steps=[START, START + LENGTH], frames=summary["replayed_frames"],
                prompts=summary["prompts"], evidence=file_sha(path))


def render(path):
    template = Path(__file__).with_name("pi_view.html").read_text(encoding="utf-8")
    check(template.count("__DATA__") == 1, "Expected one evidence slot")
    record = json.dumps(panel(path), ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))
    return template.replace("__DATA__", record.replace("<", r"\u003c"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", type=Path, required=True, help="Directory for the standalone index.html")
    parser.add_argument("--evidence", type=Path, help="Defaults to STUDY/pi-study-evidence.zip")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args(argv)
    body = render(args.evidence or args.study / "pi-study-evidence.zip")
    dest = args.study / "index.html"
    if args.verify:
        check(dest.read_text(encoding="utf-8") == body, "Page differs from verified evidence")
    else:
        args.study.mkdir(exist_ok=True, parents=True)
        with dest.open("x", encoding="utf-8") as f:
            f.write(body)
    print(dest.name, dest.stat().st_size, file_sha(dest))


if __name__ == "__main__":
    main()
