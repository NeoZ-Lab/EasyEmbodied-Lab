"""Exploratory hybrid comparison for repeated pitches. Author ZZH."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import gzip
from pathlib import Path

import numpy as np

from .. import data
from ..config import require, resolve
from ..records import encode, local_sources
from .collection import SEEDS, TEMPO, scores
from .evaluate import play
from .policy import Policy
from .prepare import checksum, read, write
from .report import _interval, check_episode, SAMPLES, RNG


class ReleaseGuard(Policy):
    """Let a repeated key spring back in the last tick of its current score slot."""

    def __init__(self, directory):
        super().__init__(directory)
        require(self.kind == "gru", "This comparison requires the full GRU")

    def reset(self):
        super().reset()
        self.proposal = None
        self.edits = []

    def choose(self, obs):
        self.proposal = super().choose(obs)
        row = obs if isinstance(obs, dict) else vars(obs)
        j = row["current"]
        if (j is not None and j == row["next_key"] and row["phase"] == row["step"] - 1
                and self.proposal[j]):
            self.last_source = "release_guard"
            self.edits.append((row["tick"] + 1, j, self.proposal))
            final = list(self.proposal)
            final[j] = 0
            return tuple(final)
        return self.proposal


@lru_cache(maxsize=None)
def _load(model):
    return Policy(model), ReleaseGuard(model)


def _case(job):
    out, root, family, melody, seed, step, delay, slot = job
    base, guard = _load(root / f"gru-{seed}" / "selected")
    key = f"{family}-tempo-s{step}-delay{delay}"
    cfg = resolve(data.recipe(melody))
    pair = dict(score=[[data.FIRST_ONSET + i * step, int(j)] for i, j in enumerate(melody)],
                panel="tempo", step=step, delay=delay, slot=slot, outcomes={}, streams={})
    result = dict(id=key, family=family, seed=seed, step=step, delay=delay)
    for name, ctrl in (("gru", base), ("guard", guard)):
        endpoint, stream = play(cfg, name, ctrl, step, delay, slot, None)
        pair["outcomes"][name], pair["streams"][name] = endpoint, stream
        result[name] = check_episode(pair, name, stream)
        result[name + "_passed"] = endpoint["ok"]
    baseline, assisted = pair["streams"].values()
    require(pair["outcomes"]["gru"]["start"] == pair["outcomes"]["guard"]["start"],
            "Changed G1 initial state")
    first = guard.edits[0][0] if guard.edits else len(assisted)
    prefix = lambda rows: [(r["observation"], r["intent"]) for r in rows[:first - 1]]
    require(prefix(baseline) == prefix(assisted), "Action changed before intervention")
    for t, j, proposal in guard.edits:
        delivered = assisted[t - 1]
        require(delivered["source"] == "release_guard" and
                [k for k in range(5) if delivered["intent"][k] != proposal[k]] == [j],
                "Invalid hybrid action")
    pair["edits"] = guard.edits
    result.update(edits=len(guard.edits), command=pair["outcomes"]["gru"]["action_sha256"])
    trace = out / f"{key}-{seed}.json.gz"
    with trace.open("xb") as f:
        f.write(gzip.compress(encode(pair).encode(), compresslevel=2, mtime=0))
    result["trace"] = checksum(trace)
    return result


def evaluate(root, out, split, workers):
    panel = scores()[split]
    out.mkdir(parents=True, exist_ok=False)
    weights = {s: checksum(root / f"gru-{s}" / "selected" / "policy.json") for s in SEEDS}
    require(all(read(root / "models.json")["models"][f"gru-{s}"]["selected"] == weights[s]
                for s in SEEDS), "Changed parent policy")
    write(out / "frozen.json", dict(split=split, design="validation-01-tempo-s8-delay0",
          role="exploratory hybrid", panel=TEMPO, weights=weights, scores=panel,
          runner=local_sources("easyembodied/pianobc/guard.py", "easyembodied/pianobc/evaluate.py",
                               "easyembodied/pianobc/policy.py", "easyembodied/piano.py")))
    jobs = ((out, root, name, melody, seed, *scenario) for name, melody in panel.items()
            for seed in SEEDS for scenario in TEMPO)
    with ProcessPoolExecutor(workers) as pool:
        rows = list(pool.map(_case, jobs))
    draws = np.random.default_rng(RNG).integers(0, len(panel), size=(SAMPLES, len(panel)))
    x, y = (np.asarray([r[k] for r in rows]).reshape(len(panel), -1) for k in ("gru", "guard"))
    summary = dict(pairs=len(rows), families=len(panel), episodes=2 * len(rows), results=rows,
                   gru=float(x.mean()), guard=float(y.mean()), delta=float((y - x).mean()),
                   ci95=_interval((y - x).mean(axis=1), draws), improved=int((y > x).sum()),
                   harmed=int((y < x).sum()), edits=sum(r["edits"] for r in rows),
                   edited_episodes=sum(bool(r["edits"]) for r in rows))
    write(out / "summary.json", summary)
    print(encode({k: v for k, v in summary.items() if k != "results"}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--split", choices=("validation", "test"), default="validation")
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    evaluate(args.models, args.out, args.split, args.workers)
