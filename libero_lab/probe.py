"""Real model smoke tests. Run with the simulator Python once the named weights are installed."""
import argparse
import json
import subprocess
import time

import numpy as np
from PIL import Image

from libero_lab.control import array_hash, select_tool, tool_options
from inference.client import Models
from libero_lab.monitor import pair_score
from paths import DATA, EPISODES
from libero_lab.audit import read_episode


def get_views(uid=None):
    if uid is None:
        uid = next(p.parent.name for p in sorted(EPISODES.glob("20*/meta.json"))
                   if json.loads(p.read_text())["task"] == "libero_spatial_t5")
    meta, rows = read_episode(uid)
    raw = np.asarray(Image.open(EPISODES/uid/"poster.jpg").convert("RGB"))
    a, b = np.split(raw, 2, axis=1)
    return meta, dict(front=a, wrist=b, state=np.asarray(rows[0]["state"]))


def policy(client, prompt, images):
    results = []
    timings = []
    for readout, key in ((True, 42), (True, 42), (False, 42), (True, 43)):
        info, result = client.request(images, timeout=360, readout=readout, key=key, prompt=prompt)
        print("Readout", readout, "key", key, "time", info, flush=True)
        timings.append(info["total_ms"])
        results.append(result)
    a, b, c, d = [v["actions"] for v in results]
    if not np.array_equal(a, b) or np.allclose(a, d):
        raise AssertionError("Sampling key failed to reproduce or change the predicted actions")
    error = float(np.max(np.abs(a-c)))
    if error > .005:
        raise AssertionError(f"Probe affected policy actions: max absolute difference {error}")
    if "prediction" in results[0]:
        if not np.array_equal(results[0]["prediction"], results[3]["prediction"]):
            raise AssertionError("Action noise affected the prefix forecast")
    return dict(shapes={k: list(v.shape) for k, v in results[0].items()},
                max_difference=error, identical_readout=bool(np.array_equal(a, c)),
                sampling_repeat=True, times_ms=timings, action_sha256=array_hash(a),
                action_min=float(a.min()), action_max=float(a.max()))


def teacher(client, meta, pairs):
    if not pairs:
        # Geometry smoke test with a real 31-step separation. Only --pairs uses
        # uncompressed original pixels for quantitative offline parity.
        size = meta["camera_size"]
        raw = subprocess.check_output([
            "ffmpeg", "-v", "error", "-threads", "1", "-i", str(EPISODES/meta["id"]/"video.mp4"),
            "-vf", f"select='eq(n,0)+eq(n,31)',crop={size}:{size}:0:0", "-fps_mode", "passthrough",
            "-frames:v", "2", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
        a, b = np.frombuffer(raw, dtype=np.uint8).reshape(2, size, size, 3)
        stats, y = client.request({"source": a, "target": b})
        _, same = client.request({"source": a, "target": b})
        _, reversed_pair = client.request({"source": b, "target": a})
        np.testing.assert_array_equal(y["target"], same["target"])
        if np.array_equal(y["target"], reversed_pair["target"]):
            raise AssertionError("Temporal reversal did not change the teacher output")
        return dict(shape=list(y["target"].shape), stats=stats, deterministic=True,
                    order_sensitive=True, episode=meta["id"],
                    norm=float(np.linalg.norm(y["target"].astype(np.float32), axis=-1).mean()))
    samples = []
    for path in pairs:
        with np.load(path, allow_pickle=False) as pair:
            _, values = client.request(dict(source=pair["source"], target=pair["target"]))
            original = pair_score(pair["prediction"], pair["teacher"])
            repeated = pair_score(pair["prediction"], values["target"])
            samples.append(dict(pair=str(path), identical=bool(np.array_equal(values["target"], pair["teacher"])),
                                error=abs(original["e31"]-repeated["e31"])))
    worst = max(s["error"] for s in samples)
    if worst > 1e-4:
        raise ValueError(f"Teacher parity failure: {worst}")
    return dict(count=len(pairs), samples=samples, worst=worst)


def rua(client, prompt, obs):
    choices = tool_options(obs["state"], -1., [0, -.07, 0], 150)
    result, scores = select_tool(client, choices, obs, prompt, [], "approach",
                                 {"motion": .07, "unusual": ["motion"]}, 150, 2, None)
    return dict(tool=result, response=scores)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("names", nargs="+", choices=("pi05", "pi05-jepa", "teacher", "rua"))
    p.add_argument("--gpu", default="auto")
    p.add_argument("--id", help="Optional poster episode ID")
    p.add_argument("--pairs", help="Verify up to 16 archived pairs belonging to this tag")
    args = p.parse_args()
    episode, views = get_views(args.id)
    prompt = episode["instruction"]
    qa = DATA/"qa/v05"
    qa.mkdir(exist_ok=True, parents=True)
    for name in args.names:
        start = time.monotonic()
        with Models([name], args.gpu) as models:
            client = models[name]
            if name == "teacher":
                pairs = []
                if args.pairs:
                    for report in sorted((DATA/"experiments").glob("20*/report.json")):
                        if json.loads(report.read_text()).get("tag") == args.pairs:
                            pairs.extend(sorted(report.parent.glob("pair-*.npz")))
                    if not pairs:
                        raise ValueError("No saved pairs. Run with --audit-pairs first")
                result = teacher(client, episode, pairs[:16])
            elif name == "rua":
                result = rua(client, prompt, views)
            else:
                result = policy(client, prompt, views)
            record = dict(model=client.info, peak_mib=client.peak_mib, seconds=round(time.monotonic()-start, 3),
                          result=result)
            destination = qa/("probe-"+name+("-pairs" if args.pairs else "")+".json")
            destination.write_text(json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False))
            print("PASS", name, destination, client.peak_mib, "MiB", flush=True)


if __name__ == "__main__":
    main()
