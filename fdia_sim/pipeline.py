"""Training, threshold calibration and scenario execution."""
from dataclasses import dataclass, field
import numpy as np
from .config import EnvConfig
from .attacks import make_attack, random_attack_plan
from .environment import make_noise, simulate
from .features import ExpectedTable, extract_features
from .detectors import RFDetector, LogRegDetector, IFDetector, RuleDetector, alarms_from_scores
from .metrics import sample_metrics, event_metrics, irrigation_metrics

TRAIN_SEED0, VAL_SEED0, TEST_SEED0 = 1000, 5000, 9000


@dataclass
class Bundle:
    """Everything produced by training: config, window W, table, detectors, info."""
    cfg: EnvConfig
    W: int
    table: ExpectedTable
    detectors: dict = field(default_factory=dict)
    info: dict = field(default_factory=dict)


def calibrate_threshold(det, X_list, y_list, target_fpr=0.01):
    """Smallest threshold whose sample-level FPR on validation data is <= target."""
    if det.name == "rule":
        return det.threshold
    scores = [det.score(X) for X in X_list]
    y = np.concatenate(y_list)
    best = 0.99
    for tau in np.linspace(0.05, 0.99, 95):
        a = np.concatenate([alarms_from_scores(s, tau, det.smooth_k) for s in scores])
        fpr = (a & (y == 0)).sum() / max((y == 0).sum(), 1)
        if fpr <= target_fpr:
            best = float(tau)
            break
    return best


def train_bundle(cfg=None, W=12, n_train=10, n_val=5, seed=0, feature_set="window",
                 detectors=("rf", "lr", "if", "rule"), n_estimators=100, target_fpr=0.01,
                 verbose=False):
    """Train all detectors on simulated streams and calibrate their thresholds."""
    cfg = cfg or EnvConfig()
    healthy = [simulate(cfg, make_noise(cfg, TRAIN_SEED0 + 500 + i + 1000 * seed)) for i in range(12)]
    table = ExpectedTable().fit(healthy)
    Xs, ys = [], []
    for i in range(n_train):
        rng = np.random.default_rng(TRAIN_SEED0 + i + 1000 * seed)
        nz = make_noise(cfg, TRAIN_SEED0 + i + 1000 * seed)
        ep = simulate(cfg, nz, random_attack_plan(cfg, rng))
        Xs.append(extract_features(ep, table, W)); ys.append(ep.label)
    X, y = np.vstack(Xs), np.concatenate(ys)
    Xv, yv = [], []
    for i in range(n_val):
        rng = np.random.default_rng(VAL_SEED0 + i + 1000 * seed)
        nz = make_noise(cfg, VAL_SEED0 + i + 1000 * seed)
        ep = simulate(cfg, nz, random_attack_plan(cfg, rng))
        Xv.append(extract_features(ep, table, W)); yv.append(ep.label)
    dets = {}
    makers = {"rf": lambda: RFDetector(feature_set, n_estimators=n_estimators, seed=seed),
              "rf_point": lambda: RFDetector("point", n_estimators=n_estimators, seed=seed),
              "rf_noresid": lambda: RFDetector("window_noresid", n_estimators=n_estimators, seed=seed),
              "lr": lambda: LogRegDetector(feature_set, seed=seed),
              "if": lambda: IFDetector(feature_set, seed=seed),
              "rule": lambda: RuleDetector()}
    for name in detectors:
        d = makers[name]().fit(X, y)
        d.threshold = calibrate_threshold(d, Xv, yv, target_fpr)
        dets[name] = d
        if verbose:
            print(f"  trained {name}: threshold={d.threshold:.2f}")
    return Bundle(cfg, W, table, dets, dict(n_train=n_train, n_val=n_val, attack_share=float(y.mean()),
                                            n_samples=int(len(y)), feature_set=feature_set))


def evaluate_stream(bundle, attacks, seed, det_names=None):
    """Open-loop evaluation of the trained detectors on one attacked stream."""
    cfg = bundle.cfg
    ep = simulate(cfg, make_noise(cfg, seed), attacks)
    X = extract_features(ep, bundle.table, bundle.W)
    out = {}
    for name, det in bundle.detectors.items():
        if det_names and name not in det_names:
            continue
        s = det.score(X)
        a = det.alarms(s)
        out[name] = dict(sample=sample_metrics(ep.label, a), event=event_metrics(attacks, a, cfg.days),
                         alarm=a, score=s)
    return ep, out


def run_scenario(bundle, kind, level=None, magnitude=None, onset_day=8.0, duration_h=36.0,
                 coordinated=False, seed=1, detector="rf", mitigation=True, mit_gain=0.0, mit_clip=2.0, targets=None, direction=1,
                 goal="manual"):
    """Full comparison used by the web app: healthy / attack / attack + mitigation.

    goal='manual'  : l'attaque est décrite par kind / level / magnitude / targets / direction (comportement historique).
    goal='starve' ou 'flood' : l'attaquant écoute d'abord le flux sain (reconnaissance), puis choisit lui-même
                   décalage, direction et capteurs ciblés (voir attacker.py) ; kind doit être 'bias' ou 'drift'.
    Le résultat contient aussi res['obs'] (ce que l'attaquant a observé) et res['plan'] (None en mode manuel).
    """
    from .attacker import observe, plan as attacker_plan
    cfg = bundle.cfg
    rng = np.random.default_rng(seed + 77)
    onset = int(onset_day * 144)
    dur = int(duration_h * 6)
    nz = make_noise(cfg, seed)
    ref = simulate(cfg, nz)
    obs = observe(ref, cfg, onset)
    pl = None
    if goal != "manual":
        if kind not in ("bias", "drift"):
            raise ValueError("goal requires kind 'bias' or 'drift'")
        pl = attacker_plan(goal, kind, obs, cfg, duration_h, cfg.n_sensors)
        atk = make_attack(kind, 0, onset, dur, True, cfg.n_sensors, rng, abs(pl["magnitude"]), targets=pl["targets"])
        atk.magnitude = pl["magnitude"]
    else:
        atk = make_attack(kind, level if level is not None else 0, onset, dur, coordinated,
                          cfg.n_sensors, rng, magnitude, targets=targets)
        if direction < 0 and kind in ("bias", "drift"):
            atk.magnitude = -atk.magnitude
    att = simulate(cfg, nz, (atk,))
    det = bundle.detectors[detector]
    X = extract_features(att, bundle.table, bundle.W)
    s = det.score(X)
    a = det.alarms(s)
    att.score, att.alarm = s, a
    res = dict(attack=atk, ref=ref, att=att, det=det, X=X, obs=obs, plan=pl,
               sample=sample_metrics(att.label, a), event=event_metrics([atk], a, cfg.days),
               irr_att=irrigation_metrics(att, ref), mit=None, irr_mit=None)
    if mitigation and detector in ("rf", "rule"):
        mit = simulate(cfg, nz, (atk,), detector=det, mitigation=True, table=bundle.table, W=bundle.W,
                       mit_gain=mit_gain, mit_clip=mit_clip)
        res["mit"] = mit
        res["irr_mit"] = irrigation_metrics(mit, ref)
        res["event_mit"] = event_metrics([atk], mit.alarm, cfg.days)
    return res
