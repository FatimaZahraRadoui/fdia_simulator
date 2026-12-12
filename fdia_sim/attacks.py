"""False data injection attack morphologies.

All attacks modify the readings *received* by the controller:
    x~_t = x_t + delta_t   for t in [onset, onset + duration)
"""
from dataclasses import dataclass
import numpy as np
from .config import SPD

KINDS = ("bias", "drift", "noise", "replay")

LEVELS = {
    "bias": [1.5, 3.0, 5.0, 8.0],          # constant offset (% moisture)
    "drift": [0.003, 0.006, 0.012, 0.025],  # slope (% per 10-min step)
    "noise": [0.5, 1.0, 2.0, 4.0],          # amplitude (% moisture)
    "replay": [144, 288, 432, 576],         # lag in steps (1..4 days)
}
LEVEL_NAMES = ["L1", "L2", "L3", "L4"]
UNITS = {"bias": "%", "drift": "%/step", "noise": "% (std)", "replay": "steps lag"}


@dataclass
class AttackSpec:
    """One attack episode: kind, onset, duration, magnitude, attacked sensors, gains."""
    kind: str
    onset: int
    duration: int
    magnitude: float
    sensors: tuple
    gains: tuple
    level: int = -1

    @property
    def end(self) -> int:
        """First step after the attack."""
        return self.onset + self.duration

    def active(self, t: int) -> bool:
        """True if the attack is active at step t."""
        return self.onset <= t < self.end

    def describe(self) -> str:
        """Short description, e.g. 'bias (5 %, single sensor S3)'."""
        mode = "coordinated" if len(self.sensors) > 1 else f"single sensor S{self.sensors[0] + 1}"
        return f"{self.kind} ({self.magnitude:.4g} {UNITS[self.kind]}, {mode})"


def make_attack(kind, level, onset, duration, coordinated, n_sensors, rng, magnitude=None, targets=None):
    """Build an AttackSpec from a preset level (0..3) or an explicit magnitude."""
    if kind not in KINDS:
        raise ValueError(f"unknown attack kind: {kind}")
    mag = float(magnitude) if magnitude is not None else float(LEVELS[kind][level])
    if targets is not None:
        sensors = tuple(int(s) for s in targets)
        gains = tuple(1.0 + 0.05 * rng.standard_normal(len(sensors))) if len(sensors) > 1 else (1.0,)
    elif coordinated:
        sensors = tuple(range(n_sensors))
        gains = tuple(1.0 + 0.05 * rng.standard_normal(n_sensors))
    else:
        sensors = (int(rng.integers(0, n_sensors)),)
        gains = (1.0,)
    return AttackSpec(kind, int(onset), int(duration), mag, sensors, gains,
                      level if magnitude is None else -1)


def apply_attacks(attacks, t, h, honest_hist, atk_noise_row):
    """Return the received readings r (K,) and the attack label at step t."""
    r = h.copy()
    label = 0
    for a in attacks:
        if not a.active(t):
            continue
        label = 1
        for j, s in enumerate(a.sensors):
            g = a.gains[j]
            if a.kind == "bias":
                r[s] = h[s] + g * a.magnitude
            elif a.kind == "drift":
                r[s] = h[s] + g * a.magnitude * (t - a.onset + 1)
            elif a.kind == "noise":
                r[s] = h[s] + g * a.magnitude * atk_noise_row[s]
            elif a.kind == "replay":
                lag = int(a.magnitude)
                r[s] = honest_hist[t - lag, s] if t - lag >= 0 else h[s]
    return r, label


def random_attack_plan(cfg, rng, n_episodes=4, min_gap_steps=144):
    """Random non-overlapping attack episodes for a training stream."""
    T = cfg.steps
    first = 2 * SPD
    usable = T - first - SPD
    slot = usable // n_episodes
    plan = []
    for i in range(n_episodes):
        dur = int(rng.integers(36, 289))
        lo = first + i * slot
        hi = lo + max(slot - dur - min_gap_steps, 1)
        onset = int(rng.integers(lo, max(hi, lo + 1)))
        kind = KINDS[int(rng.integers(0, len(KINDS)))]
        level = int(rng.integers(0, 4))
        plan.append(make_attack(kind, level, onset, dur, bool(rng.random() < 0.5),
                                cfg.n_sensors, rng))
    return plan
