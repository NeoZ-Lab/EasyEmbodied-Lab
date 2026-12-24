"""Replay validation probes, then score all frozen controllers in fresh G1 physics."""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import gzip
import multiprocessing
from time import perf_counter_ns
from importlib.metadata import version

import numpy as np

from .. import data, piano
from ..config import require, resolve
from ..records import digest, encode, local_sources
from .collection import KINDS, SEEDS, PANEL, protocol, scores
from .policy import Policy
from .prepare import checksum, read, read_partition, write

# Additional paired probes. Drop a single request at the ninth strike or mid-hold.
DROPS = tuple((s, 0, 8, t) for s in data.STEPS for t in (0, 2))
SCENARIOS = [(k, *v, None) for k, panel in PANEL.items() for v in panel]
SCENARIOS.extend(("drop", *v) for v in DROPS)


def observation(x, tick):
    def key(one_hot):
        return int(np.argmax(one_hot)) if one_hot.any() else None
    return piano.Keys(int(tick), int(x[0]), int(x[1]), key(x[2:7]), key(x[7:12]),
                      *(tuple(map(float, x[a:a + 5])) for a in (12, 17, 22, 27)))


def verify_probe(path, student):
    obj = read(path / "policy.json")
    require(checksum(path / "probe.json") == obj["probe_sha256"], "Changed calibration inputs")
    probe = read(path / "probe.json")
    ref = np.asarray(probe["scores"])
    prediction = []
    student.reset()
    for i, x in enumerate(np.asarray(probe["x"])):
        student.choose(observation(x, data.FIRST_ONSET - 1 + i))
        prediction.append(student.last_scores)
    student.reset()
    err = float(np.abs(np.asarray(prediction) - ref).max())
    require(err < 1e-3 and np.array_equal(np.asarray(prediction) >= student.threshold,
                                        ref >= student.threshold), "Inference port mismatch")
    return err


def registry(source, roots):
    files, selected, training = {}, {}, []
    native = read(source / "verified.json")["splits"]
    for root in roots:
        settings = read(root / "settings.json")
        index = read(root / "models.json")
        require(index["settings"] == checksum(root / "settings.json")
                and encode(settings["protocol"]) == encode(protocol())
                and set(settings["input_splits"]) == {"train", "validation"},
                "Training protocol mismatch")
        for split, meta in settings["input_splits"].items():
            require(all(meta[key] == value for key, value in native[split].items()),
                    "Checkpoint belongs to another collection")
        training.append({"settings": index["settings"], "models": checksum(root / "models.json")})
        for name, saved in index["models"].items():
            require(name not in files, "Duplicate model name")
            kind, seed = name.split("-")
            require(kind in (*KINDS, "dagger") and int(seed) in SEEDS, "Unexpected model")
            path = root / name / "selected"
            spec = read(path / "policy.json")
            require(saved["selected"] == checksum(path / "policy.json")
                    and spec["seed"] == int(seed) and spec["kind"] == ("mlp" if kind == "dagger" else kind),
                    "Wrong checkpoint")
            selected[name], files[name] = saved["selected"], path
    require({f"{k}-{s}" for k in KINDS for s in SEEDS} <= files.keys(), "Missing comparison")
    if any(name.startswith("dagger") for name in files):
        require(all(f"dagger-{s}" in files for s in SEEDS), "Incomplete post-training group")
    for s in SEEDS:
        files[f"muted_gru-{s}"] = files[f"gru-{s}"]
    return files, selected, training


@lru_cache(maxsize=None)
def loaded(path, mute):
    return Policy(path, mute=mute)


def _teacher_forcing(student, x, ends):
    predictions = []
    for a, b in zip(ends[:-1], ends[1:], strict=True):
        student.reset()
        for i in range(a, b):
            predictions.append(student.choose(observation(x[i], data.FIRST_ONSET - 1 + i - a)))
    return np.asarray(predictions, dtype=bool)


def open_loop(folder, split, files):
    from .fit import request_metrics

    (x, y, ends), meta = read_partition(folder, split)
    target = y.astype(bool)
    results = {}
    for name, path in files.items():
        mute = name.startswith("muted_")
        student = loaded(path, mute)
        deviation = None if mute else verify_probe(path, student)
        decisions = _teacher_forcing(student, x, ends)
        results[name] = dict(probe_max_abs=deviation, **request_metrics(target, decisions))
    return dict(split=split, native=meta, methods=results)


def _intercept(world, slot, delta):
    """Remove just one bit after a request and before PD. Keep the original intent."""
    frame, finger, _ = world.notes[slot]
    advance = world.player.advance

    def deliver(command):
        if world.frame + 1 == frame + delta:
            command[finger] = 0.
        advance(command)

    world.player.advance = deliver


def _timing(world, stream):
    """Aggregate absolute release-time error only for physically matched onsets."""
    release, stuck, used = [], 0, set()
    for frame, note in world.onsets:
        index = data.MIDI.index(note)
        # Like Piano.mark, count only the first edge matched to each scheduled note.
        # A second strike inside the same window is a false positive.
        hits = [(abs(t - frame), i, t + length) for i, (t, j, length) in enumerate(world.notes)
                if j == index + 5 and abs(t - frame) <= world.window and i not in used]
        if not hits:
            continue
        _, slot, target = min(hits)
        used.add(slot)
        end = next((f for f in range(frame + 1, len(stream))
                    if stream[f]["observation"]["angle_rad"][index] <= .018), None)
        if end is None:
            stuck += 1
        else:
            release.append(40 * abs(end - target))
    return dict(release_mae_ms=float(np.mean(release)) if release else None,
                releases=len(release), stuck=stuck)


def play(cfg, method, student, step, delay, slot, drop):
    from examples.keys import choose as by_score

    auto = method == "expert"
    w = piano._world(cfg, "auto" if auto else "custom", step, "clean")
    if delay:
        w.faults = {slot: delay}
    if drop is not None:
        _intercept(w, slot, drop)
    if student:
        student.reset()
    events = []

    def record(obs):
        before = perf_counter_ns()
        keys = student.choose(obs) if student else by_score(obs)
        duration = (perf_counter_ns() - before) / 1e6
        scores_ = student.last_scores if student else None
        events.append(dict(source=student.last_source if student else "score_rule",
                           scores=scores_.tolist() if scores_ is not None else None, ms=duration))
        return keys

    if auto:
        original = w.play

        def measured(t):
            before = perf_counter_ns()
            original(t)
            events.append(dict(source="expert", scores=None, ms=(perf_counter_ns() - before) / 1e6))

        w.play = measured
    result, stream = piano._perform(w, None if auto else record)
    for row, info in zip(stream[:-1], events, strict=True):
        row.update(info)
    latencies = [row["ms"] for row in stream[data.FIRST_ONSET - 1:-1]]
    frame, finger, _ = w.notes[slot]
    lost = [(i + 1, j) for i, row in enumerate(stream[:-1])
            for j, (a, b) in enumerate(zip(row["intent"], row["applied"], strict=True)) if a != b]
    if drop is not None:
        require(not lost or lost == [(frame + drop, finger - 5)], "Wrong isolated request removed")
    result.update(_timing(w, stream), fall=bool(w.fall), lost=lost,
                  target_hit=bool(w.matches[slot]), calls=sum(e["source"] not in ("warmup", "queue")
                                                              for e in events[data.FIRST_ONSET - 1:]),
                  queued=sum(e["source"] == "queue" for e in events),
                  p50_ms=float(np.median(latencies)), p95_ms=float(np.quantile(latencies, .95)),
                  late=sum(ms > 40. for ms in latencies), played_ticks=len(latencies))
    return result, stream


def simulate(work):
    out, files, family, melody, case = work
    panel, step, delay, slot, drop = case
    cfg = resolve(data.recipe(melody))
    event = f"drop{drop}" if drop is not None else f"delay{delay}"
    key = f"{family}-{panel}-s{step}-{event}"
    paths, streams = {}, {}
    methods = ["expert", "score_rule", *files]
    for name in methods:
        controller = loaded(files[name], name.startswith("muted_")) if name in files else None
        paths[name], streams[name] = play(cfg, name, controller, step, delay, slot, drop)
    require(len({p["start"] for p in paths.values()}) == 1 and
            len({digest(v[0]["observation"]) for v in streams.values()}) == 1, "Unpaired G1 start")
    score = [[data.FIRST_ONSET + i * step, int(j)] for i, j in enumerate(melody)]
    record = dict(id=key, family=family, panel=panel, step=step, delay=delay, drop=drop, slot=slot,
                  score=score, streams=streams, outcomes=paths)
    compressed = gzip.compress(encode(record).encode(), compresslevel=2, mtime=0)
    with (out / "cases" / f"{key}.json.gz").open("xb") as f:
        f.write(compressed)
    return key, checksum(out / "cases" / f"{key}.json.gz")


def evaluate(source, roots, out, split, workers):
    require(workers > 0 and split in ("validation", "test"), "Unknown split or invalid workers")
    files, selected, training = registry(source, roots)
    out.mkdir(parents=True, exist_ok=False)
    (out / "cases").mkdir()
    # Commit model identities, intervention timing and scenarios before any split evaluation.
    write(out / "frozen.json", dict(protocol=protocol(), split=split, scenarios=SCENARIOS,
          selected=selected, training=training, base_methods=["expert", "score_rule"],
          methods=list(files), source=checksum(source / "verified.json"),
          versions={k: version(k) for k in ("torch", "numpy", "mujoco", "lerobot")},
          runner=local_sources("easyembodied/pianobc/evaluate.py", "easyembodied/pianobc/policy.py",
                               "easyembodied/piano.py", "playground/piano.py", "playground/instrument.py",
                               "examples/keys.py")))
    batches = [(out, files, family, melody, case)
               for family, melody in sorted(scores()[split].items()) for case in SCENARIOS]
    write(out / "open_loop.json", open_loop(source, split, files))
    print("Open-loop checks complete", flush=True)
    with ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn")) as pool:
        closed = pool.map(simulate, batches)
        records = {}
        for i, (name, signature) in enumerate(closed, 1):
            records[name] = signature
            if i % len(SCENARIOS) == 0:
                print(i, "of", len(batches), "paired cases", flush=True)
    require(len(records) == len(batches), "Missing cases")
    write(out / "index.json", dict(frozen=checksum(out / "frozen.json"),
                                   open_loop=checksum(out / "open_loop.json"), cases=records))
