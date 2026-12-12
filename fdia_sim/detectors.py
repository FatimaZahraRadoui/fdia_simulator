"""Detectors: Random Forest (main) and three baselines.

Every detector exposes fit(X, y), score(X), score_row(x), threshold, smooth_k.
Alarm rule: mean of the last smooth_k scores >= threshold.
"""
import numpy as np
from sklearn.ensemble import RandomForestClassifier, IsolationForest
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from .features import NAMES, columns


class FastForest:
    """Single-row predictor extracted from a fitted sklearn forest (much faster
    than predict_proba on one row)."""

    def __init__(self, forest):
        self.trees = []
        for est in forest.estimators_:
            tr = est.tree_
            val = tr.value[:, 0, :]
            proba = val / val.sum(axis=1, keepdims=True)
            self.trees.append((tr.children_left, tr.children_right, tr.feature,
                               tr.threshold, proba[:, 1]))

    def predict_row(self, x):
        """Mean class-1 probability of the forest for one feature vector."""
        x = np.asarray(x, dtype=np.float32).astype(np.float64)
        total = 0.0
        for left, right, feat, thr, p1 in self.trees:
            node = 0
            while left[node] != -1:
                node = left[node] if x[feat[node]] <= thr[node] else right[node]
            total += p1[node]
        return total / len(self.trees)


def alarms_from_scores(scores, threshold, k):
    """Alarm = moving average of the last k scores >= threshold (vectorised)."""
    s = np.asarray(scores, dtype=float)
    if k <= 1:
        return s >= threshold
    c = np.cumsum(np.insert(s, 0, 0.0))
    idx = np.arange(len(s))
    lo = np.maximum(0, idx + 1 - k)
    return (c[idx + 1] - c[lo]) / (idx + 1 - lo) >= threshold


class BaseDetector:
    """Common alarm rule."""
    name = "base"
    smooth_k = 3
    threshold = 0.5

    def alarms(self, scores):
        """Boolean alarm vector from a vector of scores."""
        return alarms_from_scores(scores, self.threshold, self.smooth_k)


class RFDetector(BaseDetector):
    """Main detector: Random Forest on the chosen feature set."""
    name = "rf"

    def __init__(self, feature_set="window", n_estimators=100, max_depth=12,
                 min_samples_leaf=5, seed=0):
        self.feature_set = feature_set
        self.cols = columns(feature_set)
        self.params = dict(n_estimators=n_estimators, max_depth=max_depth,
                           min_samples_leaf=min_samples_leaf, random_state=seed,
                           class_weight="balanced_subsample", n_jobs=1)
        self.model = None

    def fit(self, X, y):
        """Train the forest and build the fast single-row predictor."""
        self.model = RandomForestClassifier(**self.params).fit(X[:, self.cols], y)
        self.fast = FastForest(self.model)
        return self

    def score(self, X):
        """Attack probability for every row of X."""
        return self.model.predict_proba(X[:, self.cols])[:, 1]

    def score_row(self, x):
        """Attack probability for one feature vector (control loop)."""
        return self.fast.predict_row(x[self.cols])

    def importances(self):
        """Feature importances sorted from the largest to the smallest."""
        names = [NAMES[i] for i in self.cols]
        return sorted(zip(names, self.model.feature_importances_), key=lambda p: -p[1])


class LogRegDetector(BaseDetector):
    """Baseline: logistic regression on standardised features."""
    name = "lr"

    def __init__(self, feature_set="window", seed=0):
        self.cols = columns(feature_set)
        self.seed = seed

    def fit(self, X, y):
        self.sc = StandardScaler().fit(X[:, self.cols])
        self.model = LogisticRegression(max_iter=1000, class_weight="balanced",
                                        random_state=self.seed).fit(self.sc.transform(X[:, self.cols]), y)
        return self

    def score(self, X):
        return self.model.predict_proba(self.sc.transform(X[:, self.cols]))[:, 1]

    def score_row(self, x):
        raise NotImplementedError("logistic regression is not available in the control loop")


class IFDetector(BaseDetector):
    """Isolation Forest trained on normal samples only (unsupervised)."""
    name = "if"

    def __init__(self, feature_set="window", seed=0):
        self.cols = columns(feature_set)
        self.seed = seed

    def fit(self, X, y):
        Xn = X[y == 0][:, self.cols]
        self.model = IsolationForest(n_estimators=100, random_state=self.seed).fit(Xn)
        self.ref = np.sort(-self.model.score_samples(Xn))
        return self

    def score(self, X):
        raw = -self.model.score_samples(X[:, self.cols])
        return np.searchsorted(self.ref, raw) / len(self.ref)

    def score_row(self, x):
        raise NotImplementedError("Isolation Forest is not available in the control loop")


class RuleDetector(BaseDetector):
    """Classical bad-data check: range, rate-of-change and sensor-agreement rules."""
    name = "rule"
    smooth_k = 1
    threshold = 1.0

    def fit(self, X, y):
        i_m, i_dm, i_sp = NAMES.index("m"), NAMES.index("dm"), NAMES.index("spread")
        Xn = X[y == 0]
        self.i = (i_m, i_dm, i_sp)
        self.lo, self.hi = np.percentile(Xn[:, i_m], 0.05), np.percentile(Xn[:, i_m], 99.95)
        self.rate = np.percentile(np.abs(Xn[:, i_dm]), 99.9)
        self.spr = np.percentile(Xn[:, i_sp], 99.9)
        return self

    def score_row(self, x):
        i_m, i_dm, i_sp = self.i
        bad = x[i_m] < self.lo - 2 or x[i_m] > self.hi + 2 or abs(x[i_dm]) > self.rate or x[i_sp] > self.spr
        return 1.0 if bad else 0.0

    def score(self, X):
        i_m, i_dm, i_sp = self.i
        bad = ((X[:, i_m] < self.lo - 2) | (X[:, i_m] > self.hi + 2)
               | (np.abs(X[:, i_dm]) > self.rate) | (X[:, i_sp] > self.spr))
        return bad.astype(float)
