"""Pre-register families before physics and use the existing split-safe recorder."""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from random import Random

from .. import data
from ..config import EXAMPLES, read_config, require, resolve
from ..records import digest, encode, execute

SEEDS = (17, 41, 83)
KINDS = ("mlp", "gru", "score_gru", "chunk")
# One delayed note per episode. The controller never receives the delay or slot.
PRIMARY = tuple((s, d, 3) for s in data.STEPS for d in (0, 2, 6))
TRANSFER = tuple((s, d, 8) for s in (6, 10) for d in (1, 2, 4))
TEMPO = tuple((s, d, 3) for s in (8, 12) for d in (0, 2, 6))
PANEL = dict(primary=PRIMARY, transfer=TRANSFER, tempo=TEMPO)


def scores():
    """Partition initial dyads, reject transpositions and any shared opening pattern."""
    earlier = data.planned(read_config(str(EXAMPLES / "collection.json")))
    earlier.append(("legacy", "legacy", read_config("piano")["parameters"]["melody"]))
    seen = {tag for _, name, m in earlier for tag in data.melody_tags(name, m)}
    rng, plan = Random(20261224), {}
    # A dyad shared across splits would give identical first training rows.
    for split, size, jumps in (("train", 72, (0, 1, 4)), ("validation", 24, (2,)), ("test", 24, (3,))):
        pool = plan[split] = {}
        for i in range(size):
            name = f"{split}-{i:02d}"
            start = i % 5
            second = (start + jumps[(i // 5) % len(jumps)]) % 5
            for _ in range(5000):
                m = f"{start}{second}" + "".join(str(rng.randrange(5)) for _ in range(14))
                if len(set(m)) < 5 or any(k * 3 in m for k in "01234"):
                    continue
                tags = data.melody_tags(name, m) + (("dyad", m[:2]),)
                if not seen.intersection(tags):
                    pool[name] = m
                    seen.update(tags[:-1])
                    break
            else:
                raise ValueError("Exhausted score pool")
        seen.update(("dyad", m[:2]) for m in pool.values())
    data.planned(plan)
    return plan


def protocol():
    return dict(author="ZZH", plan_sha256=digest(scores()), panel=PANEL, seeds=SEEDS,
                kinds=KINDS, train="expert auto, primary only, 72 families",
                selection="validation request micro-F1, break ties by lower BCE then distance from 0.5",
                primary="mean physical note F1 over primary settings and training seeds, by family",
                comparisons=["expert", "score_rule", "mlp", "gru", "score_gru", "chunk", "muted_gru"],
                audit="paired bootstrap over 24 held-out families, timing, re-entry, falls, release",
                stress="tempo and transfer evaluated separately, no selection on test")


def _record(args):
    out, i, melody = args
    record = execute(resolve(data.recipe(melody)))
    (out / f"run-{i}.json").write_text(encode(record) + "\n", encoding="utf-8")
    return len(record["trials"])


def collect(out, workers):
    require(workers >= 1, "Need at least one worker")
    plan = scores()
    out.mkdir(parents=True, exist_ok=False)
    for name, obj in (("protocol", protocol()), ("plan", plan)):
        (out / f"{name}.json").write_text(encode(obj) + "\n", encoding="utf-8")
    rows = data.planned(plan)
    with ProcessPoolExecutor(workers) as pool:
        tasks = ((out, i, m) for i, (_, _, m) in enumerate(rows))
        for i, count in enumerate(pool.map(_record, tasks), 1):
            if i % 12 == 0:
                print(i, "of", len(rows), "families collected", flush=True)
            require(count == len(PRIMARY), "Missing expert run")
    index, _ = data.inspect(out)
    (out / "manifest.json").write_text(encode(index) + "\n", encoding="utf-8")
    print("Expert episodes", len(index["episodes"]), flush=True)
