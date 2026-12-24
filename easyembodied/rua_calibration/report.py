"""Score the frozen rules on measured branches. Replayed policies share one set of fresh votes."""
from __future__ import annotations

from statistics import fmean

from ..config import require
from ..intervention.evaluation import grouped_interval, metrics, timings
from ..intervention.study import file_hash, read, write
from ..records import digest, encode, local_sources
from ..rua_study.inference import validate_pair
from ..rua_study.study import WEIGHTS, decide, lines
from .engine import load_queue, queue_for
from .plan import (ARMS, BASES, DEV_FORCES, FORCES, LAYOUTS, METHODS, PRIMARY, actions,
                   choose, manifest, probabilities)

RAW = ("manifest.json", "development.json", "collection.json", "physics.jsonl", "requests.jsonl", "votes.jsonl")
OUTPUT = ("summary.json", "card.json", "replay.jsonl")
CONTRASTS = (
    *((f"{arm}_mean_fit", f"{arm}_{ref}") for arm in ARMS
      for ref in ("mean_05", "strict", "normal", "reverse", "normal_fit", "reverse_fit")),
    *((f"{arm}_mean_fit", ref) for arm in ARMS for ref in BASES),
    ("surface_mean_fit", "uncapped_mean_fit"), ("uncapped_mean_fit", "blind_mean_fit"),
    ("surface_mean_fit", "blind_mean_fit"),
)


def _load(root):
    spec, dev = manifest(root), read(root / "development.json")
    queue, meta = load_queue(root)
    require(meta["manifest"] == digest(spec) and meta["files"] == dev["files"]
            and meta["physics"] == file_hash(root / "physics.jsonl"), "Collection changed")
    rows = lines(root / "physics.jsonl")
    require(meta["cases"] == len(rows) and queue_for(rows, dev) == queue, "Observation projection changed")
    ready, *answers = lines(root / "votes.jsonl")
    require(ready["status"] == "ready" and ready["model_sha256"] == WEIGHTS and ready["files"] == dev["files"]
            and ready["batch"] is False and ready["warmup"] == spec["warmup"]
            and ready["worker_sha256"] == spec["sources"]["easyembodied/rua_local.py"]
            and ready["prompt_code_sha256"] == spec["sources"]["playground/cup_infer.py"]
            and len(answers) == len(queue), "Worker mismatch or unfinished inference")
    for item, reply in zip(queue, answers, strict=True):
        validate_pair(reply, item)
    return spec, rows, ready, {v["id"]: v for v in answers}


def replay(row, votes, fits):
    pairs = {arm: votes[row["frozen"][arm]] for arm in ARMS}
    obs = row["observation"]
    selected = actions(obs, pairs, fits)
    signals = {}
    for arm, pair in pairs.items():
        p, result = probabilities(pair), decide(pair)
        # Swapping the two ballots must preserve the mean rule, including a boundary tie.
        swapped = (p["reverse"] + p["normal"]) / 2
        require(choose(swapped, fits[arm + "_mean"]["threshold"]) == selected[arm + "_mean_fit"]
                and choose(swapped, .5) == selected[arm + "_mean_05"], "Order-dependent average")
        signals[arm] = dict(input=pair["id"], scores=p, **result)
    return dict(id=row["id"], layout=row["reset_seed"], family=row["family"], force_n=row["force_n"],
                tick=row["tick"], start=row["start"], displacement_mm=obs["displacement_mm"], peak=obs["ratio"],
                votes=signals, actions=selected, outcomes=row["outcomes"], label=row["label"])


def _methods(rows):
    methods = {}
    for method in METHODS:
        seq = [r["actions"][method] for r in rows]
        m = methods[method] = metrics(rows, seq)
        m["total_fine_checks"] = sum(r["outcomes"][a]["fine_checks"] for r, a in zip(rows, seq))
        m["later_fine_checks"] = m["total_fine_checks"] - m["inspections"]
    return methods


def _orders(rows, arm):
    ballots = [r["votes"][arm] for r in rows]
    gaps = [b["scores"]["reverse"] - b["scores"]["normal"] for b in ballots]
    agree = sum(not b["split"] for b in ballots)
    return dict(n=len(rows), agreed=agree, agreement_rate=agree / len(rows), raw_split=len(rows) - agree,
                tied=sum(b["tie"] for b in ballots), strict_fallback=sum(b["reason"] != "agreed" for b in ballots),
                mean_gap=fmean(gaps), mean_abs_gap=fmean(map(abs, gaps)),
                normal_inspect=sum(b["normal"] == "inspect" for b in ballots),
                reverse_inspect=sum(b["reverse"] == "inspect" for b in ballots),
                fitted_single_disagree=sum(r["actions"][arm + "_normal_fit"]
                                           != r["actions"][arm + "_reverse_fit"] for r in rows),
                exactly_half=sum(b["scores"]["mean"] == .5 for b in ballots),
                distinct_means=len({b["scores"]["mean"] for b in ballots}))


def _panel(rows):
    return dict(methods=_methods(rows), orders={a: _orders(rows, a) for a in ARMS})


def contrast(rows, name, ref, bootstrap):
    changed, rescued, harmed, delta, success = [], [], [], [], []
    for row in rows:
        a, b = row["actions"][name], row["actions"][ref]
        new, old = row["outcomes"][a], row["outcomes"][b]
        delta.append(new["utility"] - old["utility"])
        success.append(int(new["ok"]) - int(old["ok"]))
        if a != b:
            changed.append(row["id"])
        if success[-1] > 0:
            rescued.append(row["id"])
        if success[-1] < 0:
            harmed.append(row["id"])
    def interval(values):
        return grouped_interval(rows, values, bootstrap["repeats"], bootstrap["seed"])
    return dict(changed=changed, wins=rescued, losses=harmed, delta_u=fmean(delta), u95=interval(delta),
                delta_success=fmean(success), success95=interval(success),
                utility_up=sum(d > 0 for d in delta), utility_down=sum(d < 0 for d in delta))


def _resources(ready, votes, rows):
    by_arm = {}
    for arm in ARMS:
        ids = {r["votes"][arm]["input"] for r in rows}
        by_arm[arm] = dict(distinct_inputs=len(ids), pair_ms=timings([votes[k]["ms"] for k in ids]))
    n = len(rows) * len(ARMS)
    return dict(worker=ready, uses=n, distinct_inputs=len(votes), reused=n - len(votes),
                measured_forwards=len(votes) * 2, warmup_forwards=ready["warmup"] * 2,
                by_arm=by_arm, pair_ms=timings([v["ms"] for v in votes.values()]),
                ballot_ms=timings([r["ms"] for v in votes.values() for r in v["runs"]]),
                peak_mib=max(v["peak_mib"] for v in votes.values()),
                peak_reserved_mib=max(v["peak_reserved_mib"] for v in votes.values()))


def summarize(root, spec, ready, votes, rows):
    panels = {str(f): _panel([row for row in rows if row["force_n"] == f]) for f in FORCES}
    unseen = _panel([row for row in rows if row["force_n"] not in DEV_FORCES])
    comparisons = {a + "-" + b: contrast(rows, a, b, spec["bootstrap"]) for a, b in CONTRASTS}
    cuts = {k: {key: v for key, v in d.items() if key != "curve"} for k, d in spec["fits"].items()}
    return dict(schema=1, author="ZZH", cases=len(rows), layouts=len(LAYOUTS), branches=len(rows) * 2,
                development_cases=36, calibrated=cuts, bootstrap=spec["bootstrap"],
                inputs={name: file_hash(root / name) for name in RAW},
                sources=local_sources("easyembodied/rua_calibration/report.py", "easyembodied/rua_calibration/cards.py"),
                origin="Fresh local BF16 votes and paired MuJoCo replay. Utility excludes inference time.",
                all=_panel(rows), by_force=panels, unseen=unseen, primary="-".join(PRIMARY),
                contrasts=comparisons, resources=_resources(ready, votes, rows))


def report(root, verify=False):
    from .cards import cards
    if verify:
        require(read(root / "hashes.json") == {k: file_hash(root / k) for k in (*RAW, *OUTPUT)},
                "Study files changed")
    else:
        require(not any((root / k).exists() for k in (*OUTPUT, "hashes.json")), "Report already exists")
    spec, physics, ready, votes = _load(root)
    rows = [replay(r, votes, spec["fits"]) for r in physics]
    summary = summarize(root, spec, ready, votes, rows)
    table = cards(summary)
    if verify:
        require(lines(root / "replay.jsonl") == rows and read(root / "summary.json") == summary
                and read(root / "card.json") == table, "Changed results")
    else:
        with (root / "replay.jsonl").open("x", encoding="utf-8") as out:
            for r in rows:
                print(encode(r), file=out)
        write(root / "summary.json", summary)
        write(root / "card.json", table)
        write(root / "hashes.json", {k: file_hash(root / k) for k in (*RAW, *OUTPUT)})
    return dict(cases=len(rows), distinct_inputs=len(votes), summary_sha256=file_hash(root / "summary.json"),
                primary={k: len(v) if k in ("changed", "wins", "losses") else v
                         for k, v in summary["contrasts"][summary["primary"]].items()})
