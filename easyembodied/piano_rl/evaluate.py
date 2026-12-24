"""Pair new physical turns at fixed starts. Guard every action boundary, including misses."""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import gzip
from importlib.metadata import version
import json
from math import isfinite
from multiprocessing import get_context
from time import perf_counter_ns

import numpy as np

from .. import data, piano
from ..config import require
from ..pianobc.evaluate import _timing
from ..pianobc.prepare import checksum, read, write
from ..pianobc.report import _check_notes
from ..records import digest, encode, local_sources
from .design import inputs, panel_case, parent, training_case, verify, world
from .policy import Gate, Policy

SOURCES = ("easyembodied/piano_rl/evaluate.py", "easyembodied/piano_rl/report.py",
           "easyembodied/pianobc/evaluate.py", "easyembodied/pianobc/report.py")


class Control(Gate):
    """All comparison rules see exactly the same potential intervention as the actor."""

    def __init__(self, directory, name):
        super().__init__(directory)
        require(name in ("gru", "clock", "rule"), "Unknown control")
        self.name = name

    def choose(self, obs):
        x = self.offer(obs)
        if x is not None:
            request = dict(gru=False, clock=self.pending["phase"] >= 2,
                           rule=self.seen or self.pending["phase"] > 2)[self.name]
            result = self.finish(obs, int(request))
        else:
            result = self.finish(obs)
        if self.last_source.startswith("ppo_"):
            self.last_source = "gru" if self.name == "gru" else self.name + self.last_source[3:]
        return result


DELAY = {"delayed_lock": 2, "delayed_drop": -1}
DELAY_SLOT = 5


class Later:
    """A prespecified diagnostic. Defer every eligible gate to age two or later."""

    mask = False

    def offer(self, obs):
        x = super().offer(obs)
        if x is not None:
            if self.pending["phase"] < 2:
                self.pending = None
                return None
            if self.mask:
                x[0] = 0.  # neutral midpoint between -1 and +1, actor input only
        return x


class LaterControl(Later, Control):
    pass


class LaterActor(Later, Policy):
    pass


@lru_cache(maxsize=18)
def controller(directory, folder, name, delayed=False):
    if name.startswith(("ppo-", "masked-")):
        kind = LaterActor if delayed else Policy
        path = folder / (name.replace("masked-", "ppo-") + ".json")
        actor = kind(directory, path)
        actor.mask = name.startswith("masked-")
        return actor
    return (LaterControl if delayed else Control)(directory, name)


def _event(policy):
    return dict(source=policy.last_source, proposal=list(policy.proposal), gate=policy.last_gate)


def _play(directory, folder, sequence, step, faults, name, delayed=False):
    expert = name == "expert"
    w = world(sequence, step, faults, expert=expert)
    log = []
    if expert:
        play = w.play

        def measured(tick):
            start = perf_counter_ns()
            play(tick)
            log.append(dict(source="expert", proposal=None, gate=None, ms=(perf_counter_ns()-start)/1e6))

        w.play = measured
        result, stream = piano._perform(w)
    else:
        policy = controller(directory, folder, name, delayed)
        policy.reset()

        def choose(obs):
            start = perf_counter_ns()
            request = policy.choose(obs)
            ms = (perf_counter_ns() - start) / 1e6
            log.append(dict(**_event(policy), ms=ms))
            return request

        result, stream = piano._perform(w, choose)
    require(len(log) + 1 == len(stream), "Missing decision")
    result.update(fall=bool(w.fall), **_timing(w, stream))
    for r, item in zip(stream[:-1], log, strict=True):
        r.update(item)
    return result, stream


def _check(record, name, directory, folder, check_actor):
    """Audit sensor timing, delivered commands, onsets and the output of the frozen selector."""
    stream, result = record["streams"][name], record["outcomes"][name]
    score, faults = record["score"], record["faults"]
    _, requests, delivered = data.frames(dict(score=score, streams={"auto": stream},
                                             outcomes={"auto": result}))
    require(result["fall"] or result["end"] == 40 + 16 * record["step"], "Truncated episode")
    _, f1 = _check_notes(score, result)
    suppressed = set()
    for (start, j), code in zip(score, faults, strict=True):
        if code < 0:
            suppressed.add((start - code, j))
        else:
            suppressed.update((start + tick, j) for tick in range(code))
    expected = [[int(bit and (i, j) not in suppressed) for j, bit in enumerate(row)]
                for i, row in enumerate(requests, 1)]
    require([tuple(row) for row in expected] == delivered, "Actuator suppression mismatch")
    if check_actor and name != "expert":
        policy = controller(directory, folder, name, record["panel"] in DELAY)
        policy.reset()
        for r in stream[:-1]:
            cmd = policy.choose(r["observation"])
            event = _event(policy)
            require(tuple(r["intent"]) == cmd and all(r[k] == v for k, v in event.items()),
                    "Command, actor or event changed")
    events, slots, times, gate_ms = [], set(), [], []
    for i, r in enumerate(stream[:-1]):
        if i >= data.FIRST_ONSET-1:
            require(isfinite(r["ms"]) and r["ms"] >= 0, "Invalid model time")
            times.append(r["ms"])
        if not (event := r["gate"]):
            continue
        slot, phase = divmod(i + 1 - data.FIRST_ONSET, record["step"])
        require(0 <= slot < len(score) and slot not in slots and phase > 0
                and (i + 1, phase, score[slot][1]) == (event["tick"], event["phase"], event["key"]),
                "Wrong or duplicated gate opportunity")
        slots.add(slot)
        events.append(dict(**event, slot=slot))
        gate_ms.append(r["ms"])
    edits = [i+1 for i, r in enumerate(stream[:-1]) if r["proposal"] and r["intent"] != r["proposal"]]
    if name == "gru":
        require(not edits, "Pass-through unexpectedly edited a request")
    released = [e for e in events if e["action"] == "release"]
    require(all(e["tick"] in edits for e in released), "Override did not affect a proposal")
    delayed = [e for e in events if e["slot"] == DELAY_SLOT and record["panel"] in DELAY]
    return dict(delay_count=len(delayed), delay_age_two=sum(e["phase"] == 2 for e in delayed),
                delay_release=sum(e["action"] == "release" for e in delayed),
                family=record["family"], case=record["id"], step=record["step"], panel=record["panel"],
                name=name, f1=f1, opportunities=len(events), release=len(released),
                kept=len(events)-len(released), edits=len(edits),
                release_clean=sum(faults[e["slot"]] == 0 for e in released),
                first_edit=min(edits) if edits else None, suppressed=sum(a != b for a, b in zip(requests, delivered)),
                timing_ms=times, gate_ms=gate_ms,
                **{k: result[k] for k in ("ok", "tp", "fp", "fn", "reentry", "timing", "tilt", "fall",
                                          "release_mae_ms", "stuck", "end", "action_sha256", "final")})


def _case(job):
    mode, folder, directory, root, methods, family, sequence, step, panel = job
    key = f"{family}-s{step}-{panel}"
    path = root / (key + ".json.gz")
    if panel in DELAY:
        faults = [0]*16
        faults[DELAY_SLOT] = DELAY[panel]
    else:
        faults = panel_case(family, panel)
    template = dict(id=key, family=family, panel=panel, step=step, faults=faults,
                    score=[[data.FIRST_ONSET + i * step, int(j)] for i, j in enumerate(sequence)])
    if mode == "run":
        record = dict(template, streams={}, outcomes={})
        for name in methods:
            result, stream = _play(directory, folder, sequence, step, faults, name, panel in DELAY)
            record["outcomes"][name] = result
            record["streams"][name] = stream
        with path.open("xb") as f:
            f.write(gzip.compress(encode(record).encode(), compresslevel=4, mtime=0))
    else:
        record = json.loads(gzip.decompress(path.read_bytes()))
        require(all(record[k] == v for k, v in template.items()), "Changed family or disturbance")
    states, tracks = record["outcomes"], record["streams"]
    require(set(states) == set(methods) == set(tracks)
            and len({s["start"] for s in states.values()}) == 1
            and len({digest(t[0]["observation"]) for t in tracks.values()}) == 1,
            "Missing method or unequal start")
    reference = tracks["gru"]
    rows = []
    for name in methods:
        item = _check(record, name, directory, folder, mode == "verify")
        if name != "expert":
            stop = item["first_edit"] or min(len(reference), len(tracks[name]))
            prefix = lambda trace: [(r["observation"], r.get("intent")) for r in trace[:stop - 1]]
            require(prefix(reference) == prefix(tracks[name]) and
                    reference[stop-1]["observation"] == tracks[name][stop-1]["observation"],
                    "Divergence before first intervention")
            if not item["first_edit"]:
                require(states[name]["final"] == states["gru"]["final"], "Unexpected physical change")
        if mode == "physics":
            result, stream = _play(directory, folder, sequence, step, faults, name, panel in DELAY)
            omit = lambda trace: [{k: v for k, v in r.items() if k != "ms"} for r in trace]
            require(encode(result) == encode(states[name])
                    and digest(omit(stream)) == digest(omit(tracks[name])), "Physical replay mismatch")
        rows.append(item)
    return key, checksum(path), rows


def _frozen(base, out, spec, plan):
    """Check on-policy coverage from the worker-indexed PPO log, independent of SB3."""
    folder = out / "actors"
    freeze = read(out / "freeze.json")
    cfg = read(folder / "settings.json")
    require(freeze["plan"] == digest(spec) == cfg["plan"]
            and freeze["settings"] == checksum(folder / "settings.json")
            and cfg["training_parents"] == sorted(plan["train"])
            and set(freeze["actors"]) == set(map(str, spec["seeds"])), "Changed actor inventory")
    for seed in spec["seeds"]:
        actor = freeze["actors"][str(seed)]
        file = folder / f"ppo-{seed}.json"
        data_ = read(file)
        log = folder / f"rollouts-{seed}.jsonl"
        require(checksum(file) == actor["sha256"] and checksum(log) == actor["rollouts"]
                and data_["plan"] == digest(spec) and data_["base"] == spec["base"]
                and data_["seed"] == seed and actor["decision_mismatch"] == 0,
                "Invalid actor file, parity test or training trace")
        batches = log.read_text().splitlines()
        require(len(batches) == spec["updates"], "Missing PPO rollout")
        expected_index = list(range(spec["workers"]))
        seen = set()
        for i, line in enumerate(batches):
            rows = json.loads(line)
            require(len(rows) == spec["rollout"], "Wrong PPO budget")
            for j, row in enumerate(rows):
                rank = j % spec["workers"]
                expected = training_case(plan["train"], expected_index[rank])[0]
                terms = row["terms"]
                reward = sum(spec["reward"][k] * z for k, z in terms.items())
                require(row["index"] == expected_index[rank] and row["family"] == expected
                        and row["action"] in (0, 1) and abs(reward - row["reward"]) <= 1e-6,
                        "Invalid training family, action or reward")
                seen.add(expected)
                if row["done"]:
                    expected_index[rank] += spec["workers"]
            require(np.mean([r["reward"] for r in rows]) == actor["curve"][i]["mean_reward"],
                    "Changed reward curve")
        require(len(seen) == actor["parents"] and
                actor["complete"] == sum(n // spec["workers"] for n in expected_index)
                and actor["transitions"] == len(batches) * spec["rollout"], "Wrong episode count")
    return checksum(out / "freeze.json")


def _jobs(mode, base, out, spec, plan, split):
    folders = out / "actors", parent(base), out / split
    methods = [k for k in spec["test"]["methods"] if k in ("expert", "gru", "clock", "rule")
               or int(k[4:]) in spec["seeds"]]
    delayed = split == "deferred"
    if delayed:
        methods.extend(f"masked-{s}" for s in spec["seeds"])
    source = plan["test" if delayed else split]
    names = sorted(source)[:2] if spec["smoke"] else sorted(source)
    for name in names:
        for step in ([8] if delayed else spec[split]["steps"]):
            for panel in (DELAY if delayed else spec[split]["panels"]):
                yield (mode, *folders, methods, name, source[name], step, panel)


def _process(mode, base, out, workers, split):
    spec = verify(base, out)
    plan = inputs(base)
    table = dict(frozen=_frozen(base, out, spec, plan), sources=local_sources(*SOURCES), split=split,
                 engine=version("mujoco") if mode != "verify" else read(out / (split+".json"))["engine"])
    root = out / split
    jobs = list(_jobs(mode, base, out, spec, plan, split))
    if mode == "run":
        root.mkdir()
        write(root / "design.json", table)
    else:
        require(read(root / "design.json") == table, "Changed evaluator, split or actor")
    rows, files = [], {}
    with ProcessPoolExecutor(workers, mp_context=get_context("spawn")) as pool:
        for count, (name, sha, group) in enumerate(pool.map(_case, jobs), 1):
            files[name] = sha
            rows.extend(group)
            if count % 24 == 0 or count == len(jobs):
                print(mode, split, count, "/", len(jobs), flush=True)
    final = dict(table, cases=files)
    if mode == "run":
        write(out / (split+".json"), final)
    else:
        require(final == read(out / (split+".json")), "Changed physical record")
    return rows


def run(base, out, workers, mode):
    from .report import build, cards
    require(type(workers) is int and 1 <= workers <= 32, "Invalid worker count")
    summary = dict(author="ZZH", frozen=checksum(out / "freeze.json"), plan=checksum(out / "plan.json"))
    design = dict(plan=summary["plan"], freeze=summary["frozen"], sources=local_sources(*SOURCES),
                  secondary=dict(split="test", scope="timing diagnostic on the same families",
                                 slot=DELAY_SLOT, earliest_age=2, states=DELAY, ticks_per_slot=8,
                                 mask="replace the observed-edge input with zero at inference only",
                                 endpoints=["fraction offered at age 2", "release count", "paired F1"]))
    if mode == "run":
        write(out / "evaluation.json", design)
    else:
        require(read(out / "evaluation.json") == design, "Changed evaluation design")
    for split in ("validation", "test", "deferred"):
        result = _process(mode, base, out, workers, split)
        summary[split] = build(result)
    for name, value in (("summary", summary), ("card", cards(summary))):
        path = out / (name + ".json")
        if mode == "run":
            write(path, value)
        else:
            require(read(path) == value, "Changed report")
    print(mode, "verified", summary["test"]["n"], "test conditions", flush=True)


def evaluate(base, out, workers):
    run(base, out, workers, "run")


def verify_study(base, out, workers=4, physics=False):
    run(base, out, workers, "physics" if physics else "verify")
