"""Hold the scheduled key. Try changing the duration or adding sensor feedback. Author ZZH."""

PORTS = ("key.intent5",)
REQUIRES = ("current", "phase", "step")
HZ = 25


def choose(obs):
    return [int(obs.current == i and obs.phase < obs.step - 2) for i in range(5)]
