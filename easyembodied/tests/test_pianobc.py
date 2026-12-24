"""G1 imitation learning and evaluation contracts. Only grouping requires no extras."""
import json
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from easyembodied import data
from easyembodied.config import EXAMPLES, read_config, resolve
from easyembodied.pianobc.collection import scores, PRIMARY, TRANSFER, TEMPO
from easyembodied.piano import Keys

HAS_NUMPY = find_spec("numpy") is not None
HAS_TORCH = find_spec("torch") is not None


class CollectionTests(unittest.TestCase):
    def test_unseen_melodies_and_dyads(self):
        plan = scores()
        self.assertEqual(plan, scores())
        self.assertEqual([len(v) for v in plan.values()], [72, 24, 24])
        seen = {tag for _, name, m in data.planned(read_config(str(EXAMPLES / "collection.json")))
                for tag in data.melody_tags(name, m)}
        dyads = set()
        for family in plan.values():
            pairs = {s[:2] for s in family.values()}
            self.assertFalse(pairs & dyads)
            dyads.update(pairs)
            for name, melody in family.items():
                tags = data.melody_tags(name, melody)
                self.assertTrue(seen.isdisjoint(tags))
                seen.update(tags)
        self.assertEqual(len(dyads), 25)
        self.assertTrue({s for s, _, _ in PRIMARY}.isdisjoint({s for s, _, _ in TEMPO}))
        self.assertTrue({i for _, _, i in PRIMARY}.isdisjoint({i for _, _, i in TRANSFER}))


def sample(t=0):
    v = (0.,) * 5
    return Keys(t, 6, (t - 31) % 6, 0, 1, v, v, v, (0,) * 5)


@unittest.skipUnless(HAS_NUMPY, "NumPy is optional in the portable classroom")
class PolicyTests(unittest.TestCase):
    def _save(self, folder, kind, weights):
        import numpy as np
        from easyembodied.pianobc.prepare import checksum
        path = folder / "weights.npz"
        np.savez(path, **weights)
        n = 12 if kind == "score_gru" else 32
        spec = dict(version=1, kind=kind, threshold=.5, columns=data.COLUMNS, keys=data.KEYS,
                    hz=25, mean=[0.] * n, scale=[1.] * n, files={"weights.npz": checksum(path)})
        (folder / "policy.json").write_text(json.dumps(spec))

    def test_no_preshow_or_unchecked_weights(self):
        import numpy as np
        from easyembodied.pianobc.policy import Policy, _shapes
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            weights = {k: np.zeros(s, np.float32) for k, s in _shapes("mlp").items()}
            weights["4.bias"][:] = [-2, 2, -2, -2, -2]
            self._save(path, "mlp", weights)
            model = Policy(path)
            with self.assertRaises(ValueError):
                model.choose(dict(vars(sample()), fault=3))
            self.assertTrue(all(model.choose(sample(t)) == (0,) * 5 for t in range(31)))
            self.assertIsNone(model.last_scores)
            self.assertEqual(model.choose(sample(31)), (0, 1, 0, 0, 0))
            with self.assertRaises(ValueError):
                model.choose(sample(31))
            model.reset()
            self.assertEqual(model.choose(sample(31)), (0, 1, 0, 0, 0))
            (path / "weights.npz").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "Changed policy"):
                Policy(path)

    def test_release_count_uses_first_matched_edge(self):
        from types import SimpleNamespace
        from easyembodied.pianobc.evaluate import _timing
        # F5 at 86 matches the planned strike at 88. The extra F5 at 88 is a false positive.
        world = SimpleNamespace(window=2, notes=[(88, 8, 6)], onsets=[[86, 77], [88, 77]])
        track = [dict(observation=dict(angle_rad=[0., 0., 0., .06 if t in (86, 88) else 0., 0.]))
                 for t in range(96)]
        self.assertEqual(_timing(world, track), dict(releases=1, stuck=0, release_mae_ms=280.))

    def test_holdout_constraints(self):
        from easyembodied.pianobc.prepare import arrays
        from easyembodied.pianobc.report import _check_notes, _clean_comparison
        with self.assertRaisesRegex(ValueError, "restricted"):
            arrays(Path("unused"), "test")
        with self.assertRaisesRegex(ValueError, "contacts"):
            _check_notes([[32, 0]], dict(onsets=[], tp=1, fp=0, fn=0, f1=1., ok=True, fall=False))
        row = dict(score=[[1, 0]], slot=0, drop=0)
        with self.assertRaisesRegex(ValueError, "Pre-disturbance"):
            _clean_comparison(row, [dict(observation="one")], [dict(observation="another")])

    def test_registry_rejects_test_statistics(self):
        from easyembodied.pianobc.collection import protocol
        from easyembodied.pianobc.evaluate import registry
        from easyembodied.pianobc.prepare import checksum, write
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            write(path / "verified.json", dict(splits={}))
            write(path / "settings.json", dict(protocol=protocol(), input_splits={
                "train": {}, "validation": {}, "test": {}}))
            write(path / "models.json", dict(settings=checksum(path / "settings.json")))
            with self.assertRaisesRegex(ValueError, "Training protocol"):
                registry(path, [path])

    @unittest.skipUnless(find_spec("mujoco"), "MuJoCo needed for the keyboard edge threshold")
    def test_supervisor_uses_observed_contact(self):
        from dataclasses import replace
        from easyembodied.pianobc.feedback import Supervisor
        def requests(first):
            supervisor = Supervisor()
            pressed = []
            for phase in range(6):
                obs = replace(sample(phase + 31), angle_rad=(.06 if phase >= first else 0.,) + (0.,) * 4)
                pressed.append(supervisor.choose(obs)[0])
            return pressed
        self.assertEqual(requests(1), [1, 1, 1, 1, 0, 0])
        self.assertEqual(requests(3), [1, 1, 1, 1, 1, 0])
        self.assertEqual(requests(4), [1, 1, 1, 0, 0, 0])

    @unittest.skipUnless(HAS_TORCH, "PyTorch needed to verify training")
    def test_histories_and_future_masks_do_not_cross_resets(self):
        import numpy as np
        import torch
        from easyembodied.pianobc.fit import windows, objective
        x, y = np.arange(1, 6)[:, None], np.arange(1, 6)[:, None]
        ends = np.array([0, 2, 5])
        seq, _, length, _ = windows(x, y, ends, "gru")
        np.testing.assert_array_equal(length, [1, 2, 1, 2, 3])
        np.testing.assert_array_equal(seq[2, :, 0], [3] + [0] * 7)
        _, z, valid, queue = windows(x, y, ends, "chunk")
        np.testing.assert_array_equal(z[1, :, 0], [2, 0, 0, 0])
        np.testing.assert_array_equal(queue, [0, 1, 0, 1, 0])
        logits = torch.ones(z.shape)
        def loss():
            return objective(logits, torch.tensor(z, dtype=torch.float32), torch.tensor(valid), torch.ones(1))
        before = loss()
        z[~valid] = -10
        self.assertEqual(loss().item(), before.item())

    @unittest.skipUnless(HAS_TORCH, "PyTorch needed to verify deployment")
    def test_numeric_port_and_type_of_reset_tick(self):
        import numpy as np
        import torch
        from easyembodied.pianobc.policy import Policy, sigmoid
        from easyembodied.pianobc.fit import build, tensors, validation
        from easyembodied.pianobc.evaluate import _teacher_forcing
        x = np.asarray([data.state(vars(sample(31 + i))) for i in range(20)], dtype=np.float32)
        y, ends = np.zeros((20, 5), dtype=np.float32), np.array([0, 10, 20], dtype=np.int64)
        with torch.random.fork_rng(devices=[]):
            torch.random.default_generator.manual_seed(7)
            for kind in ("mlp", "gru", "score_gru"):
                with TemporaryDirectory() as tmp:
                    native, _ = build(kind, "cpu")
                    self._save(Path(tmp), kind, {k: v.numpy() for k, v in native.state_dict().items()})
                    model = Policy(tmp)
                    window, offset = tensors((x, y, ends), kind, model.mean, model.scale, "cpu")
                    ref = sigmoid(validation(native, kind, window, offset))
                    result = _teacher_forcing(model, x, ends)
                    np.testing.assert_array_equal(result, ref >= .5)
                    np.testing.assert_allclose(model.last_scores, ref[-1], atol=2e-6)

    def test_release_guard_only_changes_repeated_last_tick(self):
        import numpy as np
        from easyembodied.pianobc.policy import _shapes
        from easyembodied.pianobc.guard import ReleaseGuard
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            weights = {k: np.zeros(s, np.float32) for k, s in _shapes("gru").items()}
            weights["head.bias"][:] = [3, -3, -3, -3, -3]
            self._save(path, "gru", weights)
            guard = ReleaseGuard(path)
            for t in range(31, 37):
                action = guard.choose(dict(vars(sample(t)), next_key=0))
                self.assertEqual(action[0], int(t != 36))
            self.assertEqual(guard.last_source, "release_guard")
            self.assertEqual(guard.edits, [(37, 0, (1, 0, 0, 0, 0))])
            guard.reset()
            for t in range(31, 37):
                self.assertEqual(guard.choose(sample(t))[0], 1)
            self.assertEqual(guard.edits, [])

    def test_one_deleted_command_preserves_intent(self):
        from tools.check_parity import unavailable
        if reason := unavailable("piano"):
            self.skipTest(reason)
        from easyembodied.pianobc.evaluate import play
        from easyembodied.pianobc.report import _clean_comparison, check_episode
        cfg = resolve(data.recipe("0123432102431210"))
        result, dropped = play(cfg, "score_rule", None, 6, 0, 8, 0)
        _, clean = play(cfg, "score_rule", None, 6, 0, 8, None)
        self.assertEqual(result["lost"], [(80, 0)])
        trial = dict(score=[[32 + 6 * i, int(note)] for i, note in enumerate(cfg.parameters.melody)],
                     outcomes={"score_rule": result}, step=6, panel="drop", slot=8, drop=0)
        self.assertEqual(check_episode(trial, "score_rule", dropped),
                         check_episode(json.loads(json.dumps(trial)), "score_rule", dropped))
        self.assertEqual(dropped[79]["intent"], [1, 0, 0, 0, 0])
        self.assertEqual(dropped[79]["applied"], [0] * 5)
        self.assertEqual(_clean_comparison(dict(score=[[80, 0]], slot=0, drop=0), dropped, clean), 0)
