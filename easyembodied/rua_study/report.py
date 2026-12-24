"""Join ballots to the two physical branches only after the final request has returned."""
from __future__ import annotations

from statistics import fmean

from ..config import require
from ..intervention.evaluation import grouped_interval, metrics, timings
from ..intervention.study import file_hash, read, write
from ..records import digest, encode, local_sources
from .inference import validate_pair
from .study import (ARMS, FORCES, WEIGHTS, controls, decide, inputs, lines, load_queue,
                    manifest, requests)

FILES = ("manifest.json", "collection.json", "physics.jsonl", "requests.jsonl", "votes.jsonl")
OUTPUTS = ("replay.jsonl", "summary.json", "card.json")
COMPARISONS = (("uncapped", "blind"), ("uncapped", "capped"), ("surface", "blind"),
               ("uncapped", "jepa"), ("surface", "visual"), *((arm, "reuse") for arm in ARMS))


def _read(root):
    spec = manifest(root)
    queue = load_queue(root)
    meta = read(root / "collection.json")
    rows = lines(root / "physics.jsonl")
    require(meta["physics"] == file_hash(root / "physics.jsonl") and len(rows) == meta["cases"]
            and requests(rows, spec) == queue, "Unmatched physical trajectories")
    ready, *answers = lines(root / "votes.jsonl")
    source = spec["sources"]
    require(ready["status"] == "ready" and ready["model_sha256"] == WEIGHTS
            and ready["worker_sha256"] == source["easyembodied/rua_local.py"]
            and ready["prompt_code_sha256"] == source["playground/cup_infer.py"]
            and ready["batch"] is False and ready["warmup"] == spec["warmup"]
            and len(answers) == len(queue), "Wrong worker or partial votes")
    pairs = {}
    for reply, item in zip(answers, queue, strict=True):
        validate_pair(reply, item)
        pairs[item["id"]] = reply
    return spec, rows, ready, pairs


def replay(row, pairs):
    obs = row["observation"]
    calls = {}
    actions = controls(obs)
    for arm in ARMS:
        key = row["frozen"][arm]
        pair = pairs[key]
        vote = decide(pair)
        calls[arm] = dict(**vote, input_sha256=key, inspect_scores=[r["scores"]["inspect"] for r in pair["runs"]])
        actions[arm] = vote["action"]
    return dict(id=row["id"], layout=row["reset_seed"], force_n=row["force_n"], tick=row["tick"],
                start=row["start"], wrist_age=obs["wrist_age"], peak=obs["ratio"],
                capped=obs["prompt_peak"], displacement_mm=obs["displacement_mm"], votes=calls,
                actions=actions, outcomes=row["outcomes"])


def _votes(calls):
    n = len(calls)
    ties = sum(c["tie"] for c in calls)
    splits = sum(c["split"] for c in calls)
    agreed = sum(c["reason"] == "agreed" for c in calls)
    return dict(n=n, normal_inspect=sum(c["normal"] == "inspect" for c in calls),
                reverse_inspect=sum(c["reverse"] == "inspect" for c in calls),
                raw_agreed=n - splits, raw_agreement_rate=(n - splits) / n, raw_split=splits,
                any_tie=ties, tie_on_consensus=sum(c["tie"] and not c["split"] for c in calls),
                split_without_tie=n - ties - agreed, strict_agreed=agreed, strict_agreement_rate=agreed / n,
                fallback=n - agreed, strict_inspect=sum(c["action"] == "inspect" for c in calls),
                mean_inspect_score=fmean(p for c in calls for p in c["inspect_scores"]))


def _panel(rows, records):
    methods, votes, sensitivity = {}, {}, {}
    for name in records[0]["actions"]:
        actions = [r["actions"][name] for r in records]
        m = methods[name] = metrics(rows, actions)
        m["total_fine_checks"] = sum(row["outcomes"][a]["fine_checks"] for row, a in zip(rows, actions))
        m["later_fine_checks"] = m["total_fine_checks"] - m["inspections"]
    for name in ARMS:
        calls = [r["votes"][name] for r in records]
        votes[name] = _votes(calls)
        # These are replays of individual ballots or a looser tiebreak, with no additional calls.
        sensitivity[name] = {order: metrics(rows, [v[order] if v[order] != "fallback" else "reuse"
                                                  for v in calls]) for order in ("normal", "reverse", "proposal")}
    return dict(methods=methods, votes=votes, sensitivity=sensitivity)


def _contrast(rows, records, new, base, bootstrap):
    cols = dict(changed=[], wins=[], losses=[], utility_up=[], utility_down=[])
    deltas, gains = [], []
    for r in records:
        a, b = r["actions"][new], r["actions"][base]
        x, y = r["outcomes"][a], r["outcomes"][b]
        deltas.append(int(x["ok"]) - int(y["ok"]))
        gains.append(x["utility"] - y["utility"])
        for key, test in (("changed", a != b), ("wins", deltas[-1] > 0), ("losses", deltas[-1] < 0),
                          ("utility_up", gains[-1] > 0), ("utility_down", gains[-1] < 0)):
            if test:
                cols[key].append(r["id"])
    out = dict(**cols, delta_success=fmean(deltas), delta_utility=fmean(gains))
    for field, values in (("success_95", deltas), ("utility_95", gains)):
        out[field] = grouped_interval(rows, values, bootstrap["repeats"], bootstrap["seed"])
    if base in ARMS:
        votes = [(r["votes"][new], r["votes"][base]) for r in records]
        out["differences"] = {field: sum(a[field] != b[field] for a, b in votes)
                              for field in ("normal", "reverse", "proposal", "reason", "input_sha256")}
        out["max_inspect_score_difference"] = max(abs(x - y) for a, b in votes
                                                  for x, y in zip(a["inspect_scores"], b["inspect_scores"]))
    return out


def _resources(ready, pairs, records):
    by_arm = {}
    for arm in ARMS:
        used = {r["votes"][arm]["input_sha256"]: r["votes"][arm] for r in records}
        by_arm[arm] = dict(distinct_inputs=len(used), votes=_votes(list(used.values())),
                           pair_ms=timings([pairs[key]["ms"] for key in used]))
    n = len(records) * len(ARMS)
    return dict(worker=ready, uses=n, distinct_inputs=len(pairs), reused=n - len(pairs),
                measured_forwards=2 * len(pairs), warmup_forwards=2 * ready["warmup"], by_arm=by_arm,
                pair_ms=timings([p["ms"] for p in pairs.values()]),
                ballot_ms=timings([v["ms"] for p in pairs.values() for v in p["runs"]]),
                peak_mib=max(p["peak_mib"] for p in pairs.values()),
                peak_reserved_mib=max(p["peak_reserved_mib"] for p in pairs.values()))


def _summary(root, spec, rows, ready, pairs, records):
    by_force = {}
    for f in FORCES:
        by_force[str(f)] = _panel([r for r in rows if r["force_n"] == f],
                                  [r for r in records if r["force_n"] == f])
    contrasts = {f"{a}-{b}": _contrast(rows, records, a, b, spec["bootstrap"]) for a, b in COMPARISONS}
    return dict(schema=1, author="ZZH", manifest=digest(spec), layouts=spec["layouts"], cases=len(rows),
                origins=dict(physics="MuJoCo", inference="local BF16", scoring="offline replay"),
                sources=local_sources("easyembodied/rua_study/report.py", "easyembodied/rua_study/cards.py"),
                inputs={name: file_hash(root / name) for name in FILES}, bootstrap=spec["bootstrap"],
                branches=2 * len(rows), clipped=sum(r["peak"] > 6 for r in records),
                resources=_resources(ready, pairs, records), all=_panel(rows, records),
                by_force=by_force, primary="uncapped-blind", contrasts=contrasts)


def report(root, verify=False):
    from .cards import cards

    if verify:
        hashes = read(root / "hashes.json")
        require(hashes == {name: file_hash(root / name) for name in (*FILES, *OUTPUTS)}, "Study file changed")
    else:
        require(not any((root / name).exists() for name in (*OUTPUTS, "hashes.json")), "Prior report exists")
    spec, rows, ready, pairs = _read(root)
    records = [replay(r, pairs) for r in rows]
    summary = _summary(root, spec, rows, ready, pairs, records)
    table = cards(summary, records)
    if verify:
        require(lines(root / "replay.jsonl") == records and read(root / "summary.json") == summary
                and read(root / "card.json") == table, "Report does not match replay")
    else:
        with (root / "replay.jsonl").open("x", encoding="utf-8") as f:
            for r in records:
                print(encode(r), file=f)
        write(root / "summary.json", summary)
        write(root / "card.json", table)
        write(root / "hashes.json", {name: file_hash(root / name) for name in (*FILES, *OUTPUTS)})
    return dict(cases=len(records), distinct_inputs=len(pairs), summary_sha256=file_hash(root / "summary.json"),
                primary=summary["contrasts"][summary["primary"]])


def case(root, index, reveal):
    """Present only decision-time evidence until the learner requests the answer."""
    if reveal:
        _, rows, _, pairs = _read(root)
        require(1 <= index <= len(rows), "No such case")
        return replay(rows[index - 1], pairs)
    rows = lines(root / "physics.jsonl")
    require(1 <= index <= len(rows), "No such case")
    e = inputs(rows[index - 1]["observation"])
    return dict(menu=["reuse", "inspect"], tick=72, wrist_age=e["blind"]["image_ages"],
                estimate_mm=e["blind"]["estimated_xyz_mm"], capped=e["capped"]["peak"],
                uncapped=e["uncapped"]["peak"], surface_mm=e["surface"]["surface_mm"])
