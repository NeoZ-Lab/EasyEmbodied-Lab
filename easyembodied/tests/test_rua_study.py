"""Check the paired study with synthetic votes. No accelerator, external weights or API."""
from dataclasses import asdict, replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from easyembodied.intervention.study import file_hash, label, read, utility, write
from easyembodied.panda import Sample
from easyembodied.records import digest, encode
from easyembodied.rua_study.inference import _run, _SurfaceProcessor, validate_pair
from easyembodied.rua_study.lesson import export
from easyembodied.rua_study.report import case, report
from easyembodied.rua_study.study import (ARMS, FORCES, WEIGHTS, decide, freeze, inputs, load_queue,
                                          manifest, register, requests)
from easyembodied.tests.test_rua_local import example


def pair(evidence, p, q):
    names = ("inspect" if p > .5 else "reuse", "inspect" if q >= .5 else "reuse")
    runs = [dict(scores=dict(inspect=s, reuse=1-s), tool=name, mass=.2, tokens=343, ms=1.,
                 prompt_sha=digest([evidence, i])) for i, (s, name) in enumerate(zip((p, q), names))]
    return dict(id=digest(evidence), digest=digest(evidence), status="ok", model_sha256=WEIGHTS,
                mode="blind" if evidence["peak"] is None else "jepa", lead_ticks=0, batch=False,
                peak_mib=100., peak_reserved_mib=150., ms=3., runs=runs, normal=names[0], reverse=names[1],
                tool=names[0] if names[0] == names[1] else "fallback")


def synthetic_row(index):
    force = FORCES[index]
    raw, mm = ((.22654, 0.), (8.84, 12.), (11.3, 30.))[index]
    peak = round(min(6., raw), 3)
    history = tuple(Sample(t, (), .05, (), (mm / 1000 if t == 72 else 0., 0., .05), 10, ())
                    for t in range(54, 73))
    obs = asdict(replace(example(), ratio=raw, prompt_peak=peak, history=history, displacement_mm=mm))
    signals = [dict(origin=t-3, tick=t, error=raw, threshold=1., ratio=raw, clipped=raw > 6, legacy=peak)
               for t in range(54, 73)]
    outcomes = {}
    # A rescue and a harm make accidental sign reversals easy to catch.
    for action, ok in (("reuse", index != 1), ("inspect", index != 2)):
        path = dict(start=digest(index), final=digest((index, action)), end=400, seconds=16., realigns=0,
                    violations=0, ok=ok, check_ms=.5, fine_checks=int(action == "inspect"))
        outcomes[action] = dict(**path, utility=utility(path, action))
    return dict(id=f"pulse-8000-{force}", tick=72, reset_seed=8000, force_n=force, start=digest(index),
                family="a", observation=obs, observation_sha256=digest(obs), wrist_sha256=digest(obs["wrist_rgb332"]),
                monitor_ms=[1.] * 72, signals=signals, advice=None, frozen=freeze(obs), outcomes=outcomes,
                label=label(outcomes))


def save_lines(path, rows):
    with path.open("x", encoding="utf-8") as stream:
        for row in rows:
            print(encode(row), file=stream)


class InputAblation(unittest.TestCase):
    def test_allowed_fields_and_precision(self):
        obs = asdict(example())
        data = inputs(dict(obs, seed=9000, force_n=1., group="shift", outcomes={"reuse": False}))
        self.assertEqual(data, inputs(obs))
        self.assertEqual(tuple(data), ARMS)
        self.assertEqual(data["blind"], dict(data["capped"], peak=None))
        self.assertEqual(data["surface"], dict(data["blind"], surface_mm=10.2))
        self.assertEqual(data["uncapped"], dict(data["blind"], peak=round(17.5225, 3)))
        hidden = freeze(dict(obs, ratio=2.9654, prompt_peak=2.965))
        self.assertEqual(hidden["uncapped"], hidden["capped"])
        self.assertEqual(hidden["blind"], freeze(obs)["blind"])
        for bad in (dict(prompt_peak=5.), dict(displacement_mm=float("nan")), dict(displacement_mm=None)):
            with self.assertRaises(ValueError):
                inputs(dict(obs, **bad))

    def test_fixed_surface_clause_is_removed_after_failure(self):
        proc = Mock()
        proc.apply_chat_template.return_value = "No dynamics prediction signal is available.\nA. reuse"
        modified = _SurfaceProcessor(proc, 13.5).apply_chat_template([])
        self.assertIn("13.5 mm", modified)
        self.assertTrue(modified.endswith("A. reuse"))
        proc.apply_chat_template.return_value = "different template"
        with self.assertRaisesRegex(ValueError, "prompt changed"):
            _SurfaceProcessor(proc, .2).apply_chat_template([])
        worker = Mock(proc=proc)
        worker.run.side_effect = ValueError("simulated failure")
        with self.assertRaisesRegex(ValueError, "simulated"):
            _run(worker, dict(id="test", evidence=inputs(example())["surface"]))
        self.assertIs(worker.proc, proc)

    def test_first_letter_tie_split_and_strict_consensus(self):
        e = inputs(example())["uncapped"]
        q = dict(id=digest(e), evidence=e)
        for p, r, proposed, reason, action in ((.8, .5, "inspect", "tie", "reuse"),
                                                (.5, .5, "fallback", "tie", "reuse"),
                                                (.8, .3, "fallback", "split", "reuse"),
                                                (.7, .72, "inspect", "agreed", "inspect"),
                                                (.2, .4, "reuse", "agreed", "reuse")):
            a = pair(e, p, r)
            validate_pair(a, q)
            d = decide(a)
            self.assertEqual((d["proposal"], d["reason"], d["action"]), (proposed, reason, action))
        for bad in (dict(id="old"), dict(batch=True), dict(normal="inspect"), dict(model_sha256="other"),
                    dict(tool="fallback"), dict(ms=-1.), dict(peak_reserved_mib=17000)):
            with self.assertRaises(ValueError):
                validate_pair(dict(a, **bad), q)

    def test_frozen_before_join_and_cross_case_guards(self):
        with TemporaryDirectory() as folder:
            root = Path(folder) / "study"
            register(root, 1)
            with self.assertRaises(FileExistsError):
                register(root, 1)
            spec = manifest(root)
            rows = [synthetic_row(i) for i in range(3)]
            queue = requests(rows, spec)
            self.assertEqual(len(queue), 8)
            for bad in (dict(family="b"), dict(frozen={}), dict(tick=73), dict(advice={}),
                        dict(force_n=.8), dict(start="other")):
                with self.assertRaises(ValueError):
                    requests([*rows[:2], dict(rows[2], **bad)], spec)
            with self.assertRaises(ValueError):
                requests(rows[:2], spec)

    def test_pure_python_pipeline_and_integrity(self):
        with TemporaryDirectory() as folder:
            root = Path(folder) / "study"
            register(root, 1)
            spec = manifest(root)
            rows = [synthetic_row(i) for i in range(3)]
            queue = requests(rows, spec)
            save_lines(root / "requests.jsonl", queue)
            physics = Path(folder) / "elsewhere"
            save_lines(physics, rows)
            write(root / "collection.json", dict(manifest=digest(spec), cases=3, inputs=len(queue),
                                                  physics=file_hash(physics), requests=file_hash(root / "requests.jsonl")))
            self.assertEqual(load_queue(root), queue)  # No access to physical outcomes needed.
            ready = dict(status="ready", model_sha256=WEIGHTS, batch=False, warmup=2, device="synthetic",
                         worker_sha256=spec["sources"]["easyembodied/rua_local.py"],
                         prompt_code_sha256=spec["sources"]["playground/cup_infer.py"])
            replies = [pair(e, .8, .8) if (e["peak"] or 0) > 6 else pair(e, .3, .5)
                       for e in (q["evidence"] for q in queue)]
            save_lines(root / "votes.jsonl", [ready, *replies])
            physics.rename(root / "physics.jsonl")
            self.assertFalse(set(case(root, 2, False)) & {"votes", "id", "actions", "outcomes", "force_n"})
            self.assertEqual(case(root, 2, True)["actions"]["uncapped"], "inspect")
            result = report(root)
            self.assertEqual(result, report(root, verify=True))
            self.assertEqual(result["primary"]["wins"], ["pulse-8000-0.7"])
            self.assertEqual(result["primary"]["losses"], ["pulse-8000-1.06"])
            stats = read(root / "summary.json")["resources"]
            self.assertEqual((stats["uses"], stats["reused"], stats["measured_forwards"]), (12, 4, 16))
            for card in read(root / "card.json")["cards"]:
                self.assertTrue(all(len(r) == len(card["columns"]) for r in card["rows"]))
            lesson = root / "lesson.html"
            self.assertEqual(result, export(root, lesson, "zh"))
            self.assertIn('<html lang="zh">', lesson.read_text(encoding="utf-8"))
            self.assertNotIn("__LESSON__", lesson.read_text(encoding="utf-8"))
            with self.assertRaises(FileExistsError):
                export(root, lesson, "en")
            with self.assertRaisesRegex(ValueError, "Prior report"):
                report(root)
            with (root / "votes.jsonl").open("a") as f:
                print("{}", file=f)
            with self.assertRaisesRegex(ValueError, "file changed"):
                report(root, verify=True)


if __name__ == "__main__":
    unittest.main()
