"""Closed-loop smart-irrigation simulation (soil, sensors, controller, attacks)."""
from dataclasses import dataclass
import numpy as np
from .config import EnvConfig, SPD
from .attacks import apply_attacks


@dataclass
class Noise:
    """Pre-generated randomness: healthy / attacked / mitigated runs share it."""
    et_factor: np.ndarray
    rain: np.ndarray
    sensor_noise: np.ndarray
    offsets: np.ndarray
    faults: list
    atk_noise: np.ndarray
    seed: int = 0


@dataclass
class Episode:
    """Result of one simulated stream (all arrays indexed by step)."""
    cfg: EnvConfig
    seed: int
    attacks: list
    hour: np.ndarray
    theta: np.ndarray       # true soil moisture
    honest: np.ndarray      # honest readings (T, K) incl. natural faults
    received: np.ndarray    # readings received by the controller (T, K)
    ctrl_in: np.ndarray     # value actually used by the controller
    valve: np.ndarray
    label: np.ndarray       # 1 while an attack is active
    score: np.ndarray
    alarm: np.ndarray
    mitigated: np.ndarray   # 1 when the physical estimator was used


def hour_of_day(t):
    """Hour of the day (0 to 24) of step t."""
    return (t % SPD) * 24.0 / SPD


def diurnal(hour):
    """Daylight factor in [0, 1] (half sine 06:00-18:00) scaling evapotranspiration."""
    return max(np.sin(np.pi * (hour - 6.0) / 12.0), 0.0) if 6.0 <= hour <= 18.0 else 0.0


def make_noise(cfg: EnvConfig, seed: int) -> Noise:
    """Pre-generate all randomness from a seed."""
    rng = np.random.default_rng(seed)
    T, K = cfg.steps, cfg.n_sensors
    et_factor = np.clip(1.0 + cfg.weather_sd * rng.standard_normal(cfg.days), 0.5, 1.6)
    rain = np.zeros(T)
    for d in range(cfg.days):
        if rng.random() < cfg.rain_prob_per_day:
            start = d * SPD + int(rng.integers(30, 100))
            tot = rng.uniform(*cfg.rain_total)
            rain[start:start + cfg.rain_steps] += tot / cfg.rain_steps
    sensor_noise = cfg.sensor_noise * rng.standard_normal((T, K))
    offsets = cfg.sensor_offset_sd * rng.standard_normal(K)
    faults = []
    for _ in range(int(rng.poisson(cfg.fault_rate_per_day * cfg.days))):
        kind = "spike" if rng.random() < 0.5 else "stuck"
        faults.append(dict(kind=kind, start=int(rng.integers(SPD // 2, T - SPD // 2)),
                           sensor=int(rng.integers(0, K)),
                           dur=int(rng.integers(1, 4)) if kind == "spike" else int(rng.integers(6, 37)),
                           amp=float(rng.choice([-1, 1]) * rng.uniform(3, 6)), val=None))
    atk_noise = rng.standard_normal((T, K))
    return Noise(et_factor, rain, sensor_noise, offsets, faults, atk_noise, seed)


def simulate(cfg: EnvConfig, nz: Noise, attacks=(), detector=None, mitigation=False,
             table=None, W=12, trust_lag=18, mit_gain=0.0, mit_clip=2.0) -> Episode:
    """Run one closed-loop episode.

    detector   object with score_row(x), threshold and smooth_k (see detectors.py)
    mitigation if True and the detector raises an alarm, the controller ignores the
               received readings and uses a physics-based estimator instead.
    """
    from .features import OnlineFeatures, ExpectedTable
    T, K = cfg.steps, cfg.n_sensors
    table = table if table is not None else ExpectedTable()
    theta = np.empty(T + 1)
    theta[0] = cfg.theta0
    honest = np.zeros((T, K))
    recv = np.zeros((T, K))
    ctrl_in = np.zeros(T)
    valve = np.zeros(T, dtype=int)
    label = np.zeros(T, dtype=int)
    score = np.zeros(T)
    alarm = np.zeros(T, dtype=bool)
    mit = np.zeros(T, dtype=int)
    faults = [dict(f) for f in nz.faults]
    feats = OnlineFeatures(W, table, T) if detector is not None else None
    irrigating, irr_steps = False, 0
    est = None
    chist, mhist, recent = [], [], []
    for t in range(T):
        hr = hour_of_day(t)
        valve[t] = 1 if irrigating else 0
        h = theta[t] + nz.offsets + nz.sensor_noise[t]
        for f in faults:
            if f["start"] <= t < f["start"] + f["dur"]:
                if f["kind"] == "spike":
                    h[f["sensor"]] += f["amp"]
                else:
                    if f["val"] is None:
                        f["val"] = honest[t - 1, f["sensor"]] if t > 0 else h[f["sensor"]]
                    h[f["sensor"]] = f["val"]
        h = np.round(h / cfg.quant) * cfg.quant
        honest[t] = h
        r, lab = apply_attacks(attacks, t, h, honest, nz.atk_noise[t])
        recv[t], label[t] = r, lab
        if detector is not None:
            x = feats.push(r, valve[t], hr)
            s = detector.score_row(x)
            score[t] = s
            recent.append(s)
            if len(recent) > detector.smooth_k:
                recent.pop(0)
            alarm[t] = (np.mean(recent) >= detector.threshold)
        c = float(r.mean())
        mhist.append(c)
        if mitigation and detector is not None and alarm[t]:
            # physics-based estimator, restarted from a trusted reading that precedes the
            # detection delay, corrected slowly (gain) and by a bounded amount (clip).
            pred = (chist[max(0, len(chist) - 1 - trust_lag)] if chist else cfg.theta0) if est is None \
                else est + table.get(hr, valve[t])
            innov = float(np.median(mhist[-12:])) - pred
            est = pred + mit_gain * float(np.clip(innov, -mit_clip, mit_clip))
            c = est
            mit[t] = 1
        else:
            est = None
            chist.append(c)
        ctrl_in[t] = c
        if irrigating:
            irr_steps += 1
            if c >= cfg.theta_high or irr_steps >= cfg.irr_max_steps:
                irrigating, irr_steps = False, 0
        elif c < cfg.theta_low:
            irrigating, irr_steps = True, 0
        day = t // SPD
        stress_factor = float(np.clip((theta[t] - 5.0) / (cfg.wilting - 5.0), 0.1, 1.0))
        et = cfg.et_peak * nz.et_factor[day] * (cfg.et_night_frac + (1 - cfg.et_night_frac) * diurnal(hr)) * stress_factor
        theta[t + 1] = np.clip(theta[t] - et + cfg.irr_rate * valve[t] + nz.rain[t], 0.0, cfg.saturation)
    hours = (np.arange(T) % SPD) * 24.0 / SPD
    return Episode(cfg, nz.seed, list(attacks), hours,
                   theta[:T].copy(), honest, recv, ctrl_in, valve, label, score, alarm, mit)
