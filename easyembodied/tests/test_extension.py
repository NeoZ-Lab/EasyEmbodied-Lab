"""The same runner accepts a task and a policy from outside the package. Author ZZH."""
from importlib.util import find_spec
import unittest

from easyembodied.config import ADAPTERS, EXAMPLES, read_config, resolve
from easyembodied.records import execute


def experiment():
    return resolve(read_config(EXAMPLES / "cartpole.json"),
                   adapter=EXAMPLES / "cartpole.py", policy=EXAMPLES / "balance.py")


class ExternalTask(unittest.TestCase):
    def test_preflight_without_gym(self):
        cfg = experiment()
        self.assertNotIn(cfg.task.name, ADAPTERS)
        self.assertEqual((cfg.task.port, cfg.task.hz), ("cart.push", 50))
        self.assertEqual(cfg.methods, ("right", "angle", "custom"))
        bad = read_config(EXAMPLES / "cartpole.json")
        bad["parameters"]["episodes"] = 0
        with self.assertRaisesRegex(ValueError, "episode count"):
            resolve(bad, adapter=EXAMPLES / "cartpole.py")

    @unittest.skipUnless(find_spec("gymnasium"), "Install Gymnasium for CartPole physics")
    def test_native_reset_step_and_time_limit(self):
        import gymnasium as gym

        a, b = execute(experiment()), execute(experiment())
        self.assertEqual(a["trials"], b["trials"])
        self.assertEqual(a["manifest"]["paired_sha256"], b["manifest"]["paired_sha256"])
        with gym.make("CartPole-v1") as env:
            for seed, row in enumerate(a["trials"]):
                initial, _ = env.reset(seed=seed)
                self.assertEqual(initial.tolist(), list(row["observation"].values()))
                paths = row["outcomes"]
                self.assertEqual({p["start"] for p in paths.values()}, {row["start"]})
                for t in range(1, paths["right"]["end"] + 1):
                    _, _, terminated, truncated, _ = env.step(1)
                    self.assertEqual(terminated, t == paths["right"]["end"])
                    self.assertFalse(truncated)
                self.assertTrue(paths["right"]["terminated"])
                self.assertFalse(paths["right"]["ok"])
                self.assertFalse(paths["custom"]["terminated"])
                self.assertTrue(paths["custom"]["truncated"])
                self.assertTrue(paths["custom"]["ok"])
                self.assertEqual(paths["custom"]["end"], env.spec.max_episode_steps)
