"""Add angular velocity feedback to the angle rule. Author ZZH."""

PORTS = ("cart.push",)
REQUIRES = ("angle_rad", "rate_rad_s")
HZ = 50


def choose(obs):
    # Push right (1) or left (0) based on a 0.2 second linear extrapolation.
    return int(obs.angle_rad + 0.2 * obs.rate_rad_s > 0)
