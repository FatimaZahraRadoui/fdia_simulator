"""Detection and irrigation-impact metrics."""
import numpy as np
from .config import DT_MIN


def sample_metrics(y, alarm):
    """Confusion counts, accuracy, precision, recall, F1 and FPR (0.0 on empty denominators)."""
    y = np.asarray(y).astype(bool)
    a = np.asarray(alarm).astype(bool)
    tp, tn = int((y & a).sum()), int((~y & ~a).sum())
    fp, fn = int((~y & a).sum()), int((y & ~a).sum())
    acc = (tp + tn) / max(len(y), 1)
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    fpr = fp / (fp + tn) if fp + tn else 0.0
    return dict(tp=tp, tn=tn, fp=fp, fn=fn, accuracy=acc, precision=prec,
                recall=rec, f1=f1, fpr=fpr)


def event_metrics(attacks, alarm, days, guard=12):
    """Per-episode detection and time-to-detect T_det = t_alarm - t0 (minutes)."""
    a = np.asarray(alarm).astype(bool)
    tdets, detected = [], 0
    for atk in attacks:
        hit = np.flatnonzero(a[atk.onset:atk.end])
        if len(hit):
            detected += 1
            tdets.append(float(hit[0] * DT_MIN))
    mask = np.zeros(len(a), dtype=bool)
    for atk in attacks:
        mask[max(0, atk.onset - guard):atk.end + guard] = True
    fa = a & ~mask
    bursts = int(((np.diff(np.insert(fa.astype(int), 0, 0)) == 1)).sum())
    return dict(n_events=len(attacks), detected=detected,
                detection_rate=detected / len(attacks) if attacks else float("nan"),
                tdet_min=float(np.mean(tdets)) if tdets else float("nan"),
                tdet_list=tdets, false_alarm_bursts_per_day=bursts / max(days, 1))


def irrigation_metrics(ep, ref):
    """Compare an episode with the healthy reference run (same weather)."""
    cfg = ep.cfg
    litres = lambda e: float(e.valve.sum() * DT_MIN * cfg.flow_l_per_min)
    return dict(water_l=litres(ep), delta_v_l=litres(ep) - litres(ref),
                stress_steps=int((ep.theta < cfg.stress_below).sum()),
                waste_steps=int((ep.theta > cfg.waste_above).sum()),
                irrigations=int((np.diff(ep.valve) == 1).sum()),
                mean_abs_moisture_error=float(np.mean(np.abs(ep.theta - ref.theta))))
