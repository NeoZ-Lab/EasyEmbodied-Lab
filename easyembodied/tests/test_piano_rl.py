"""Check sparse recovery without assets, a CUDA device or an RL framework."""
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from easyembodied.piano import Keys
from easyembodied.records import digest, encode

if find_spec("numpy") is not None:
    import numpy as np
    from easyembodied.piano_rl.design import TRAIN_PATTERN, panel_case, training_case
    from easyembodied.piano_rl.evaluate import LaterActor
    from easyembodied.piano_rl.replay import actions
    from easyembodied.piano_rl.policy import ACTIONS, FEATURES, SHAPES, Actor, Gate, Student

IDLE = (0,)*5
PRESS = (1, 0, 0, 0, 0)


def measured(phase, position=0., previous=PRESS):
    return Keys(tick=31+phase, step=8, phase=phase, current=0, next_key=1,
                angle_rad=(position, 0., 0., 0., 0.), speed_rad_s=IDLE,
                finger_rad=IDLE, previous=previous)


@unittest.skipUnless(find_spec("numpy"), "Install NumPy for the actor tests")
class ActorContract(unittest.TestCase):
    def gate(self, kind=None):
        gate = object.__new__(kind or Gate)
        gate.kind = "gru"
        gate.reset()
        gate.last_scores = np.ones(5, dtype=np.float32)
        return gate

    def test_repeated_press_suppression_expires_on_next_slot(self):
        g = self.gate()
        with patch.object(Student, "choose", return_value=PRESS):
            self.assertIsNone(g.offer(measured(0)))
            self.assertIsNone(g.offer(measured(1, .06)))
            x = g.offer(measured(2))
            self.assertEqual(x[0], 1.)
            self.assertEqual(g.finish(measured(2), 1, .99), IDLE)
            self.assertEqual(g.last_gate, dict(key=0, phase=2, tick=34, seen=True,
                                               release_probability=.99, action="release"))
            self.assertEqual(g.proposal, PRESS)
            self.assertIsNone(g.offer(measured(3)))
            self.assertEqual(g.finish(measured(3)), IDLE)
            self.assertIsNone(g.last_gate)
            self.assertIsNone(g.offer(measured(0)))
            self.assertEqual(g.finish(measured(0)), PRESS)

    def test_allowing_retry_preserves_base_and_can_only_be_chosen_once(self):
        g = self.gate()
        with patch.object(Student, "choose", return_value=PRESS):
            x = g.offer(measured(1))
            self.assertEqual(x[0], -1.)
            with self.assertRaises(ValueError):
                g.offer(measured(1))
            self.assertEqual(g.finish(measured(1), 0), PRESS)
            self.assertEqual(g.last_source, "ppo_keep")
            self.assertIsNone(g.offer(measured(2)))
            with self.assertRaises(ValueError):
                g.finish(measured(2), 0)

    def test_gate_requires_visible_contact_loss_and_current_and_previous_intentions(self):
        with patch.object(Student, "choose", return_value=PRESS):
            self.assertIsNone(self.gate().offer(measured(1, .036)))
            self.assertIsNone(self.gate().offer(measured(1, previous=IDLE)))
            g = self.gate()
            g.offer(measured(1, .04))
            self.assertIsNone(g.offer(measured(2, .019)))
            self.assertIsNotNone(g.offer(measured(3, .018)))
        with patch.object(Student, "choose", return_value=IDLE):
            self.assertIsNone(self.gate().offer(measured(1)))

    def test_deferred_gate_has_equal_timing_and_one_input_is_masked(self):
        with patch.object(Student, "choose", return_value=PRESS):
            xs = []
            for mask in (False, True):
                g = self.gate(LaterActor)
                g.mask = mask
                self.assertIsNone(g.offer(measured(1)))
                self.assertEqual(g.finish(measured(1)), PRESS)
                xs.append(g.offer(measured(2)))
            self.assertEqual([x[0] for x in xs], [-1., 0.])
            self.assertTrue(np.array_equal(xs[0][1:], xs[1][1:]))

    def test_actor_rejects_wrong_parent_or_modified_weights(self):
        record = dict(version=1, author="ZZH", seed=1, base="A", features=FEATURES, actions=ACTIONS,
                      weights=[np.zeros(shape).tolist() for shape in SHAPES])
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "actor.json"
            sha = digest(record)
            path.write_text(encode(dict(record, sha256=sha)))
            a = Actor(path, "A")
            self.assertEqual(a.predict(np.zeros(len(FEATURES), dtype=np.float32)), (0, .5))
            with self.assertRaises(ValueError):
                Actor(path, "B")
            record["weights"][-1][0] = 2.
            path.write_text(encode(dict(record, sha256=sha)))
            with self.assertRaises(ValueError):
                Actor(path, "A")

    def test_training_uses_full_parent_cycles_before_revisiting(self):
        train = {f"parent-{i}": i for i in range(72)}
        rows = [training_case(train, i) for i in range(144)]
        for n in (0, 72):
            self.assertEqual({row[0] for row in rows[n:n+72]}, set(train))
        for name, key, step, faults in rows:
            self.assertEqual(key, train[name])
            self.assertIn(step, (6, 10))
            self.assertCountEqual(faults, TRAIN_PATTERN)
        self.assertEqual(rows[0], training_case(train, 0))

    def test_replay_restores_the_same_worker_across_ppo_batches(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "log.jsonl"
            path.write_text("[0,1,2,3]\n[4,5,6,7]\n")
            self.assertEqual(list(actions(path, 1, 2)), [1, 3, 5, 7])
            self.assertEqual(list(actions(path, 0, 2)), [0, 2, 4, 6])

    def test_held_out_faults_use_disjoint_slots_and_include_clean_controls(self):
        self.assertEqual(panel_case("test-00", "clean"), [0]*16)
        for panel in ("jam", "drop", "mixed"):
            cases = panel_case("test-00", panel)
            self.assertEqual([i for i, x in enumerate(cases) if x], [2, 5, 9, 13])
            self.assertEqual(cases, panel_case("test-00", panel))


if __name__ == "__main__":
    unittest.main()
