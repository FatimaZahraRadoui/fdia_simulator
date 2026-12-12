"""Causal windowed features computed from the *received* readings only.

The same code is used offline (training / evaluation) and online (detector in
the control loop), so both give identical values.
"""
import numpy as np

SPD_CAL = 144   # calibration period: first day (steps)

POINT = ["m", "dm", "spread", "maxres", "hsin", "hcos", "valve"]
WIN_W = ["m_mean_W", "m_std_W", "m_slope_W", "dm_mean_W", "dm_std_W",
         "phys_sum_W", "spread_mean_W", "maxres_max_W"]
WIN_L = ["m_std_L", "m_slope_L", "dm_mean_L", "phys_sum_L",
         "spread_mean_L", "maxres_max_L"]
NAMES = POINT + WIN_W + WIN_L

RESIDUAL = ["spread", "maxres", "spread_mean_W", "maxres_max_W",
            "spread_mean_L", "maxres_max_L"]

FEATURE_SETS = {
    "point": POINT,
    "window": NAMES,
    "window_noresid": [n for n in NAMES if n not in RESIDUAL],
}


def columns(feature_set):
    """Indices in NAMES of the features of a feature set."""
    return [NAMES.index(n) for n in FEATURE_SETS[feature_set]]


class ExpectedTable:
    """Expected one-step change of the fused reading per (hour of day, valve state).

    Learned on healthy streams; gives the physical-consistency check
    phys_t = dm_t - expected_change(hour_t, valve_t).
    """

    def __init__(self):
        self.table = np.zeros((24, 2))

    def fit(self, episodes):
        """Learn the mean one-step change per (hour, valve) on healthy episodes."""
        buckets = {(h, v): [] for h in range(24) for v in (0, 1)}
        for ep in episodes:
            m = ep.received.mean(axis=1)
            dm = np.diff(m, prepend=m[0])
            for t in range(1, len(m)):
                buckets[(int(ep.hour[t]), int(ep.valve[t]))].append(dm[t])
        for (h, v), vals in buckets.items():
            if vals:
                self.table[h, v] = float(np.mean(vals))
        return self

    def get(self, hour, valve):
        """Expected one-step change for the given hour and valve state."""
        return self.table[int(hour) % 24, int(valve)]


class OnlineFeatures:
    """Incremental feature extractor (one call to push() per time step)."""

    def __init__(self, W, table, capacity):
        self.W = int(W)
        self.L = min(4 * self.W, 288)
        self.table = table
        n = int(capacity)
        self.m = np.zeros(n)
        self.dm = np.zeros(n)
        self.phys = np.zeros(n)
        self.spread = np.zeros(n)
        self.maxres = np.zeros(n)
        self.t = 0
        self._x = {}
        self._csum = None
        self._calib = None

    def _xs(self, n):
        if n not in self._x:
            x = np.arange(n) - (n - 1) / 2.0
            self._x[n] = (x, float((x * x).sum()))
        return self._x[n]

    def _slope(self, y):
        n = len(y)
        if n < 2:
            return 0.0
        x, sxx = self._xs(n)
        return float((x * y).sum() / sxx)

    def push(self, r, valve, hour):
        """Add the readings of the current step and return the 21 causal features.

        During the first day the per-sensor offsets are estimated, then frozen.
        """
        t = self.t
        if t < SPD_CAL:
            self._csum = (r - r.mean()) if self._csum is None else self._csum + (r - r.mean())
            self._calib = self._csum / (t + 1)
        r = r - self._calib
        m = float(r.mean())
        spread = float(r.max() - r.min())
        maxres = float(np.abs(r - m).max())
        dm = m - self.m[t - 1] if t > 0 else 0.0
        phys = dm - self.table.get(hour, valve)
        self.m[t], self.dm[t], self.phys[t] = m, dm, phys
        self.spread[t], self.maxres[t] = spread, maxres
        W, L = self.W, self.L
        lw, ll = max(0, t + 1 - W), max(0, t + 1 - L)
        mW, mL = self.m[lw:t + 1], self.m[ll:t + 1]
        dW, dL = self.dm[lw:t + 1], self.dm[ll:t + 1]
        f = [m, dm, spread, maxres,
             np.sin(2 * np.pi * hour / 24.0), np.cos(2 * np.pi * hour / 24.0), float(valve),
             mW.mean(), mW.std(), self._slope(mW), dW.mean(), dW.std(),
             self.phys[lw:t + 1].sum(), self.spread[lw:t + 1].mean(), self.maxres[lw:t + 1].max(),
             mL.std(), self._slope(mL), dL.mean(),
             self.phys[ll:t + 1].sum(), self.spread[ll:t + 1].mean(), self.maxres[ll:t + 1].max()]
        self.t += 1
        return np.asarray(f, dtype=float)


def extract_features(ep, table, W):
    """Feature matrix (T x len(NAMES)) of a simulated episode."""
    T = len(ep.valve)
    ex = OnlineFeatures(W, table, T)
    X = np.empty((T, len(NAMES)))
    for t in range(T):
        X[t] = ex.push(ep.received[t], ep.valve[t], ep.hour[t])
    return X
