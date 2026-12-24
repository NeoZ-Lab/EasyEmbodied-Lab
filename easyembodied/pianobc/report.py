"""Check recorded trajectories and summarize paired families, without rerunning a policy."""
from __future__ import annotations

import csv
import gzip
import json
from collections import defaultdict
from statistics import fmean

import numpy as np

from .. import data
from ..config import require
from ..records import digest, encode
from .collection import protocol, scores
from .evaluate import SCENARIOS
from .prepare import checksum, read, write

SAMPLES = 5000
RNG = 20261224


def _check_notes(score, result):
    """Recompute TP, FP and FN from the physical note edges and the two-tick window."""
    used = set()
    for t, midi in result["onsets"]:
        candidates = [i for i, (when, key) in enumerate(score)
                      if abs(t - when) <= 2 and data.MIDI[key] == midi and i not in used]
        if candidates:
            require(len(candidates) == 1, "Ambiguous note match")
            used.add(candidates[0])
    hit, count, actual = len(used), len(score), len(result["onsets"])
    f1 = 2 * hit / (count + actual)
    require((result["tp"], result["fp"], result["fn"], result["f1"], result["ok"]) ==
            (hit, actual - hit, count - hit, round(f1, 4), f1 >= .9 and not result["fall"]),
            "Piano score does not match the contacts")
    return used, f1


def check_episode(record, name, track):
    result = record["outcomes"][name]
    # Reuse the original teacher recorder's T+1 timing, input whitelist and actuator checks.
    trial = dict(score=record["score"], streams=dict(auto=track), outcomes=dict(auto=result))
    _, requested, delivered = data.frames(trial)
    require(len(track) == 41 + 16 * record["step"] or result["fall"], "Truncated performance")
    lost = [[t + 1, j] for t, (a, b) in enumerate(zip(requested, delivered, strict=True))
            for j in range(5) if a[j] != b[j]]
    slot = record["slot"]
    frame, key = record["score"][slot]
    if record["panel"] == "drop":
        candidates = [[frame + record["drop"], key]]
    else:
        candidates = [[frame + i, key] for i in range(record["delay"])]
    expected = [[t, j] for t, j in candidates if t <= len(requested) and requested[t - 1][j]]
    require(lost == [list(item) for item in result["lost"]] == expected, "Unexpected command suppression")
    matches, f1 = _check_notes(record["score"], result)
    require(result["target_hit"] == (slot in matches), "Bad disturbance target")
    require(result["stuck"] + result["releases"] == len(matches), "Release matched more than once")
    if name not in ("expert", "score_rule"):
        require(all(not any(a) for a in requested[:data.FIRST_ONSET - 1]), "Active warm-up command")
    return f1


def _clean_comparison(record, track, clean):
    """Compare only at or after intervention. A change in requests is not itself recovery."""
    t, _ = record["score"][record["slot"]]
    t += record["drop"] or 0
    # Sensor at boundary t-1 and request for t must still match. Application can differ.
    before = lambda rows: [(r["observation"], r.get("intent")) for r in rows[:t]]
    require(before(track) == before(clean), "Pre-disturbance observation or request differs")
    after = sum(a["intent"] != b["intent"] for a, b in zip(track[t:-1], clean[t:-1]))
    return after


def _family_records(source, index, family, melody, methods, expert=None):
    clean = {}
    for panel, step, delay, slot, drop in SCENARIOS:
        event = f"drop{drop}" if drop is not None else f"delay{delay}"
        key = f"{family}-{panel}-s{step}-{event}"
        file = source / "cases" / f"{key}.json.gz"
        require(index["cases"][key] == checksum(file), "Changed case")
        record = json.loads(gzip.decompress(file.read_bytes()))
        require([record[k] for k in ("id", "family", "panel", "step", "delay", "slot", "drop")]
                == [key, family, panel, step, delay, slot, drop], "Wrong intervention or family")
        require(record["score"] == [[data.FIRST_ONSET + i * step, int(j)] for i, j in enumerate(melody)],
                "Wrong test score")
        outcomes, streams = record["outcomes"], record["streams"]
        require(set(methods) == set(streams) == set(outcomes)
                and len({r["start"] for r in outcomes.values()}) == 1
                and len({digest(r[0]["observation"]) for r in streams.values()}) == 1,
                "Missing controller or unequal start")
        if expert is not None and panel == "primary":
            expected = expert[(family, step, delay)]
            require(all(outcomes["expert"][k] == v for k, v in expected["endpoint"].items()),
                    "Repeated expert differs from recorded controller")
            obs, labels, _ = data.frames(dict(score=record["score"], streams=dict(auto=streams["expert"]),
                                            outcomes=dict(auto=outcomes["expert"])))
            require(digest([obs, labels]) == expected["trajectory"], "Changed expert trajectory")
        if not delay and drop is None:
            clean[step] = streams
        for name, track in streams.items():
            o = outcomes[name]
            f1 = check_episode(record, name, track)
            changed = _clean_comparison(record, track, clean[step][name])
            row = dict(id=key, family=family, panel=panel, step=step, slot=slot, delay=delay,
                       drop=drop, method=name, kind=name.split("-")[0],
                       f1=f1, blocked=len(o["lost"]), changed_after=changed,
                       **{k: o[k] for k in ("ok", "tp", "fp", "fn", "timing", "reentry", "fall", "tilt",
                         "release_mae_ms", "stuck", "target_hit", "late", "releases", "played_ticks",
                         "queued", "calls", "action_sha256", "intended_sha256", "final")})
            yield row, track[data.FIRST_ONSET - 1:-1]


def _avg(values):
    data_ = [v for v in values if v is not None]
    return fmean(data_) if data_ else None


def _interval(x, draws):
    return np.quantile(x[draws].mean(axis=1), [.025, .975]).tolist()


def aggregate(rows, draws):
    """Average the seeds and related interventions before resampling whole families."""
    grouped = defaultdict(list)
    methods = defaultdict(list)
    for r in rows:
        grouped[r["kind"]].append(r)
        methods[r["method"]].append(r)
    families = sorted({r["family"] for r in rows})
    require(len(families) == draws.shape[1], "Incomplete family block")
    by_family = {}
    for name, records in grouped.items():
        sequence = [[r["f1"] for r in records if r["family"] == fam] for fam in families]
        require(len({len(s) for s in sequence}) == 1 and sequence[0], "Unbalanced family weighting")
        by_family[name] = np.array([fmean(s) for s in sequence])
    controls = ("score_rule", "expert", "mlp", "gru")
    reference = {r["id"]: r for r in grouped["score_rule"]}
    result = {}
    for name, records in grouped.items():
        grouped_f1 = by_family[name]
        delta = {}
        for baseline in controls:
            if baseline not in by_family or name == baseline:
                continue
            diff = grouped_f1 - by_family[baseline]
            delta[baseline] = dict(f1=float(diff.mean()), ci95=_interval(diff, draws))
        lost = [r for r in records if r["blocked"]]
        f1_sign = [np.sign(r["f1"] - reference[r["id"]]["f1"]) for r in records]
        result[name] = dict(
            families=len(families), trials=len(records), successes=sum(r["ok"] for r in records),
            seeded_f1={k: fmean(r["f1"] for r in group) for k, group in methods.items()
                       if group[0]["kind"] == name},
            f1=float(grouped_f1.mean()), ci95=_interval(grouped_f1, draws), delta=delta,
            extra=sum(r["fp"] for r in records), missed=sum(r["fn"] for r in records),
            timing_ms=_avg(r["timing"] for r in records), release_mae_ms=_avg(r["release_mae_ms"] for r in records),
            stuck=sum(r["stuck"] for r in records), reentry_ms=_avg(r["reentry"] for r in records),
            reentries=sum(r["reentry"] is not None for r in records), max_tilt=max(r["tilt"] for r in records),
            falls=sum(r["fall"] for r in records), removed=len(lost),
            changed_after=sum(r["changed_after"] > 0 for r in lost),
            target_hit_after_loss=sum(r["target_hit"] for r in lost),
            f1_above_rule=sum(int(v > 0) for v in f1_sign),
            f1_below_rule=sum(int(v < 0) for v in f1_sign),
            paired_win=sum(r["ok"] and not reference[r["id"]]["ok"] for r in records),
            paired_harm=sum(not r["ok"] and reference[r["id"]]["ok"] for r in records))
    return result


def _reference(runs, split):
    manifest = read(runs / "manifest.json")
    require(manifest["plan_sha256"] == digest(scores()), "Wrong expert plan")
    expected = {}
    for item in manifest["episodes"]:
        if item["split"] != split:
            continue
        path = runs / item["run"]
        require(path.parent == runs and checksum(path) == item["run_sha256"], "Modified expert reference")
        trial, = (t for t in read(path)["trials"] if t["id"] == item["trial"])
        step = trial["score"][1][0] - trial["score"][0][0]
        delay = trial["disturbance"][0][1] if trial["disturbance"] else 0
        key = (item["parent"], step, delay)
        require(key not in expected, "Duplicate expert reference")
        expected[key] = dict(endpoint=trial["outcomes"]["auto"], trajectory=item["trajectory"])
    require(len(expected) == len(scores()[split]) * len(data.STEPS) * len(data.CONDITIONS),
            "Missing demonstration")
    return expected


def report(source, out, reference=None, validation=None):
    index, frozen = read(source / "index.json"), read(source / "frozen.json")
    split = frozen["split"]
    families = scores()[split]
    require(split in ("validation", "test") and index["frozen"] == checksum(source / "frozen.json")
            and index["open_loop"] == checksum(source / "open_loop.json")
            and len(index["cases"]) == len(families) * len(SCENARIOS)
            and encode(frozen["protocol"]) == encode(protocol())
            and encode(frozen["scenarios"]) == encode(SCENARIOS), "Unmatched evaluation design")
    expert = _reference(reference, split) if reference else None
    if validation is not None:
        other = read(validation / "frozen.json")
        require(split == "test" and other["split"] == "validation"
                and read(validation / "index.json")["frozen"] == checksum(validation / "frozen.json")
                and {**other, "split": "test"} == frozen,
                "Protocol, code or weights changed between validation and test")
    out.mkdir(parents=True, exist_ok=False)
    methods = frozen["base_methods"] + frozen["methods"]
    rows, latency = [], defaultdict(list)
    for i, (family, melody) in enumerate(sorted(families.items()), 1):
        for row, actions in _family_records(source, index, family, melody, methods, expert):
            rows.append(row)
            for action in actions:
                k = row["kind"] + (".queued" if action["source"] == "queue" else "")
                latency[k].append(action["ms"])
        if i % 6 == 0:
            print("Checked", i, "families", flush=True)
    require(len(rows) == len(index["cases"]) * len(methods), "Missing episode")
    with (out / "episodes.csv").open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    groups = defaultdict(list)
    for r in rows:
        panel = r["panel"]
        groups[panel].append(r)
        event = f"drop{r['drop']}" if panel == "drop" else f"d{r['delay']}"
        groups[f"{panel}-{event}"].append(r)
        groups[f"{panel}-s{r['step']}-{event}"].append(r)
    draws = np.random.default_rng(RNG).integers(0, len(families), size=(SAMPLES, len(families)))
    summary = dict(author="ZZH", split=split, families=len(families), cases=len(index["cases"]),
                   episodes=len(rows), models=frozen["selected"], bootstrap=dict(draws=SAMPLES, seed=RNG),
                   groups={k: aggregate(v, draws) for k, v in groups.items()},
                   open_loop=read(source / "open_loop.json")["methods"],
                   matched_expert=len(expert) if expert else None, matched_validation=bool(validation),
                   latency_ms={k: dict(samples=len(v), p50=float(np.median(v)), p95=float(np.quantile(v, .95)),
                                       over_40_ms=sum(t > 40. for t in v)) for k, v in latency.items()},
                   records=checksum(source / "index.json"), csv=checksum(out / "episodes.csv"))
    write(out / "summary.json", summary)
    print("Paired cases", summary["cases"], "Closed-loop episodes", summary["episodes"])
    for name, result in summary["groups"]["primary"].items():
        print(f"{name:<12} {result['successes']}/{result['trials']} mean F1 {result['f1']:.6f}")
