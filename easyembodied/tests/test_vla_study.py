"""Offline invariants for the CUDA study. All data in this file are synthetic. Author ZZH."""
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from copy import deepcopy
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from easyembodied.vla_study.audit import _compare_traces, audit, episode, paired, panel
from easyembodied.vla_study.cards import cards, page, paired_csv
from easyembodied.vla_study.portable import FILES, bundle, stage
from easyembodied.vla_study.protocol import HERE, HORIZONS, PINS, STRIDES, digest, file_hash, plan, trial, write

STATS = {k: {"mean": [0.] * n, "std": [1.] * n} for k, n in (("action", 7), ("observation.state", 8))}


def fixture(spec, ok=True):
    n = 13 if ok else spec["limit"]
    k = spec["stride"]
    frames = []
    for tick in range(n + 1):
        start = (tick // k) * k
        x = 0.001 * max(tick - k, 0)
        state = [x, 0., 1., 0., 0., 0., float(spec["reset"]), 0.]
        row = dict(tick=tick, state=state, image_sha256=[digest(state), digest(str(tick))])
        if tick < n:
            action = [start * 0.001, 1.1, 0., 0., 0., 0., -1.01]
            hit = ok and tick == n - 1
            if tick == start:
                seed = spec["noise_base"] + tick
                row.update(chunk=[action] * 50, noise_seed=seed, noise_sha256=digest(seed))
            ms = 100. if tick == start else 0.1
            row.update(action=action.copy(), model_action=action.copy(), normalized_state=state.copy(),
                       select_ms=ms + (0.5 if spec["role"] == "repeat" else 0.), success=hit,
                       reward=float(hit), terminated=hit, truncated=tick + 1 == spec["horizon"])
        frames.append(row)
    per_episode = [dict(episode_ix=0, seed=spec["env_seed"], success=ok,
                        sum_reward=float(ok), max_reward=float(ok))]
    aggregated = dict(n_episodes=1, n_success=int(ok), avg_sum_reward=float(ok),
                      avg_max_reward=float(ok), pc_success=100. * ok, eval_s=n / 2,
                      pc_success_ci95=[20.654931437723747, 100.] if ok else [0., 79.34506856227625])
    return dict(spec=spec, instruction="Move", reset_sha256=digest(spec["case"]),
                bddl_sha256=digest(spec["suite"]), frames=frames,
                native=dict(per_episode=per_episode, aggregated=aggregated))


def synthetic_panel():
    failures = {"main-libero_spatial-0-r0-k5", "main-libero_object-0-r1-k10",
                "main-libero_goal-0-r2-k25"}
    rows, metrics = [], {}
    for spec in plan()["runs"]:
        ok = (spec["role"] != "warmup" and spec["id"] not in failures
              and spec["case"] != "libero_10-0-r0")
        row = fixture(spec, ok)
        rows.append(row)
        metrics[spec["id"]] = episode(row, spec, STATS)
    return rows, metrics


class VLAStudy(unittest.TestCase):
    def test_design(self):
        runs = plan()["runs"]
        self.assertEqual(Counter(r["role"] for r in runs), {"warmup": 1, "main": 36, "repeat": 1})
        self.assertEqual(len(set(r["id"] for r in runs)), len(runs))
        self.assertEqual(plan(smoke=True)["runs"], [runs[0]])
        self.assertNotIn(runs[0]["case"], {r["case"] for r in runs[1:]})
        for suite, horizon in HORIZONS.items():
            block = [r for r in runs if r["suite"] == suite and r["role"] == "main"]
            self.assertEqual(len(block), 9)
            for i in range(3):
                group = block[3 * i:3 * (i + 1)]
                self.assertEqual({(r["reset"], r["env_seed"], r["limit"]) for r in group},
                                 {(i, 42 + i, horizon)})
                self.assertEqual({r["stride"] for r in group}, set(STRIDES))
                self.assertEqual({r["stride"] for r in block[i::3]}, set(STRIDES))
                self.assertEqual(len({r["noise_base"] for r in group}), 1)

    def test_short_rollout_is_not_a_timeout(self):
        spec = plan(smoke=True)["runs"][0]
        row = fixture(spec, ok=False)
        m = episode(row, spec, STATS)
        self.assertEqual((m["failure"], m["steps"], m["calls"]), ("short_test", 12, 2))
        self.assertEqual(m["outside_unit_box"], 12)
        self.assertEqual(m["outside_by_axis"], [0, 12, 0, 0, 0, 0, 12])
        row["frames"][-2]["truncated"] = True
        with self.assertRaisesRegex(ValueError, "simulator"):
            episode(row, spec, STATS)
        with self.assertRaisesRegex(ValueError, "short test"):
            cards({"scope": "short_test"})

    def test_wrong_queues_commands_and_outcomes(self):
        spec = trial("libero_goal", 1, 5)
        for tick, change, message in [
            (1, dict(noise_seed=42), "queue boundary"),
            (1, dict(action=[0.] * 7), "normalization"),
            (1, dict(model_action=[0.] * 7), "queue"),
            (5, dict(chunk=[[0.] * 7] * 49), "generation"),
            (5, dict(noise_seed=0), "generation"),
            (6, dict(select_ms=float("nan")), "policy output"),
            (7, dict(success=True), "simulator"),
            (13, dict(action=[0.] * 7), "terminal"),
        ]:
            row = fixture(spec)
            row["frames"][tick].update(change)
            with self.subTest(t=tick, check=message), self.assertRaisesRegex(ValueError, message):
                episode(row, spec, STATS)
        row = fixture(spec)
        row["native"]["per_episode"][0]["seed"] += 1
        with self.assertRaisesRegex(ValueError, "native evaluator"):
            episode(row, spec, STATS)

    def test_pairing_uses_actual_draws_and_tick_order(self):
        a, b = [fixture(trial("libero_goal", 1, k)) for k in (10, 5)]
        match = paired(a, b)
        self.assertEqual((match["common_prefix"], match["first_different_tick"],
                          match["first_position_difference"], match["shared_draws"]), (5, 5, 6, 2))
        b["frames"][10]["noise_sha256"] = digest("different draw")
        with self.assertRaisesRegex(ValueError, "different noise"):
            paired(a, b)
        b["frames"][5]["image_sha256"][0] = digest("different state right before replan")
        with self.assertRaisesRegex(ValueError, "common commands"):
            paired(a, b)
        b["reset_sha256"] = digest("different initial state")
        with self.assertRaisesRegex(ValueError, "reset"):
            paired(a, b)

    def test_paired_counts_and_repeat(self):
        rows, metrics = synthetic_panel()
        m = panel(rows, metrics)
        self.assertEqual((m["distinct_starts"], m["main_rollouts"]), (12, 36))
        self.assertTrue(m["repeat"]["same_trace"])
        self.assertEqual(m["vs_10"]["5"]["exploratory_delta_omitting_task"]["libero_spatial"], 1 / 9)
        exported = list(csv.DictReader(StringIO(paired_csv(dict(scope="native", **m)))))
        self.assertEqual(len(exported), len({r["case"] for r in exported}))
        self.assertEqual(len(exported), 12)
        self.assertEqual(exported[0]["ok_k5"], "False")
        self.assertEqual(exported[0]["first_different_tick_k5_vs_k10"], "5")
        ref = m["conditions"]["10"]
        self.assertEqual((ref["n"], ref["successes"], ref["horizon_failures"]), (12, 10, 2))
        for alternative in ("5", "25"):
            contrast = m["vs_10"][alternative]
            self.assertEqual(contrast["wins"], ["libero_object-0-r1"])
            self.assertEqual(len(contrast["losses"]), 1)
            self.assertEqual(contrast["both_failed"], ["libero_10-0-r0"])
            self.assertEqual(contrast["step_savings_both_succeeded"], [0] * 9)
        repeat = rows[-1]
        repeat["frames"] = deepcopy(rows[1]["frames"])
        with self.assertRaisesRegex(ValueError, "timing"):
            panel(rows, metrics)

    def test_viewer_is_portable_and_quotes_inert_text(self):
        rows, metrics = synthetic_panel()
        result = dict(scope="native", **panel(rows, metrics))
        result["tasks"][0]["instruction"] = "</script><script>invalid()</script>"
        book = cards(result)
        self.assertEqual(len(book["cards"]), 3)
        for c in book["cards"]:
            self.assertTrue(c["rows"] and all(len(r) == len(c["columns"]) for r in c["rows"]))
        html = page(result, rows, book)
        self.assertNotIn("</script><script>invalid()", html)
        self.assertNotIn("__DATA__", html)
        self.assertNotIn("<script src=", html)
        payload = json.loads(html.split('id="record">')[1].split("</script>")[0])
        self.assertEqual(len(payload["traces"]), 36)
        self.assertTrue(all(k.startswith("main-") for k in payload["traces"]))

    def test_complete_file_and_hashes(self):
        with TemporaryDirectory() as temp, patch.dict(PINS["dataset"]["files"]):
            folder = Path(temp)
            write(folder / "stats.json", STATS)
            PINS["dataset"]["files"]["meta/stats.json"] = file_hash(folder / "stats.json")
            design = plan(smoke=True)
            spec = design["runs"][0]
            row = fixture(spec, ok=False)
            name = spec["id"] + ".json"
            sources = {s: file_hash(HERE / s) for s in ("__init__.py", "__main__.py", "protocol.py", "runner.py")}
            m = dict(plan_sha256=digest(design), start_utc="2026-01-01T00:00:00+00:00",
                     gpu=dict(device="cuda:0", name="synthetic", cuda="12.8", allocator_limit_gib=10,
                              uuid_sha256=digest("synthetic")),
                     torch_deterministic=True, renderer="Mesa software EGL", parameters=450046176,
                     rename={"observation.images.image": "observation.images.camera1",
                             "observation.images.image2": "observation.images.camera2"},
                     versions={"lerobot": "0.7.1", "hf-libero": "0.1.6", "mujoco": "3.3.7",
                               "robosuite": "1.4.0", "torch": "2.9.1+cu128", "torchvision": "0.24.1+cu128"},
                     sources=sources, runner_sha256=digest(sources),
                     launcher_sha256=file_hash(HERE.parents[1] / "tools/vla_study.sh"))
            write(folder / "plan.json", design)
            write(folder / "manifest.json", m)
            write(folder / name, row)
            with self.assertRaises(FileNotFoundError):
                audit(folder)
            write(folder / "complete.json", dict(manifest_sha256=digest(m), peak_reserved=2, peak_allocated=1,
                                                  finish_utc="2026-01-01T00:00:01+00:00",
                                                  episodes={name: digest(row)}))
            self.assertEqual(audit(folder)["changed_runner_files"], [])
            with self.assertRaises(FileExistsError):
                write(folder / name, {})
            extra = folder / "main-extra.json"
            write(extra, {})
            with self.assertRaisesRegex(ValueError, "unlisted"):
                audit(folder)
            extra.unlink()
            (folder / name).write_text('{"name":1,"name":2}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate JSON"):
                audit(folder)
            (folder / name).write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "digest differs"):
                audit(folder)


class PortableStudy(unittest.TestCase):
    def test_compare_includes_endpoints_and_rejects_duplicate_measurements(self):
        first = fixture(trial("libero_goal", 1, 5))
        other = deepcopy(first)
        with self.assertRaisesRegex(ValueError, "identical even in timing"):
            _compare_traces(first, other)
        other["frames"][0]["select_ms"] += 1.
        self.assertIsNone(_compare_traces(first, other))
        other["frames"][-1]["image_sha256"][0] = digest("different last view")
        mismatch = _compare_traces(first, other)
        self.assertEqual((mismatch["tick"], mismatch["different"]), (13, ["image_sha256"]))
        other["reset_sha256"] = digest("another reset")
        with self.assertRaisesRegex(ValueError, "mismatched protocol"):
            _compare_traces(first, other)

    def test_archive_is_deterministic_and_contains_only_study_files(self):
        with TemporaryDirectory() as temp, redirect_stdout(StringIO()):
            first, second = (Path(temp) / name for name in ("first.zip", "second.zip"))
            bundle(first)
            bundle(second)
            self.assertEqual(file_hash(first), file_hash(second))
            with self.assertRaises(FileExistsError):
                bundle(first)
            with ZipFile(first) as archive:
                names = archive.namelist()
                self.assertEqual(names, sorted("smolvla-study/" + f for f in FILES))
                self.assertFalse(any(name.endswith((".safetensors", ".whl", ".pyc")) for name in names))
                self.assertTrue(archive.getinfo("smolvla-study/tools/vla_study.sh").external_attr >> 16 & 0o111)

    def test_stage_verifies_before_linking(self):
        with TemporaryDirectory() as temp, patch.dict(PINS, clear=True), redirect_stdout(StringIO()):
            root = Path(temp)
            inputs, assets, target = root / "inputs", root / "assets", root / "output"
            inputs.mkdir()
            assets.mkdir()
            write(assets / "item.json", {})
            PINS["assets"] = dict(count=1, sha256=digest({"item.json": file_hash(assets / "item.json")}))
            for kind in ("model", "processor", "dataset"):
                file = inputs / (kind + ".json")
                write(file, {"kind": kind})
                name = "meta/stats.json" if kind == "dataset" else file.name
                PINS[kind] = dict(repo_id=f"test/{kind}", revision="snapshot", files={name: file_hash(file)})
            with self.assertRaisesRegex(ValueError, "Wrong snapshot"):
                stage(target, inputs, inputs, inputs / "model.json", assets)
            self.assertFalse(target.exists())
            stage(target, inputs, inputs, inputs / "dataset.json", assets)
            self.assertEqual(len([f for f in target.rglob("*") if f.is_symlink()]), 3)
            with self.assertRaisesRegex(ValueError, "fresh data root"):
                stage(target, inputs, inputs, inputs / "dataset.json", assets)


if __name__ == "__main__":
    unittest.main()
