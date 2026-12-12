"""Tests V2.1 : ciblage, direction, vérités du rapport, décisions, fausses alertes, rapport .md."""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import app, get_bundle
from fdia_sim.pipeline import run_scenario, evaluate_stream
from fdia_sim.report import build_incident, build_playback, report_md, sensor_integrity

B = get_bundle(12, "fast")


def test_normal_operation_and_false_alerts():
    res = run_scenario(B, "bias", level=0, onset_day=8, duration_h=3, seed=4, mitigation=False)
    assert res["ref"].label.sum() == 0 and not res["ref"].alarm.any()
    _, out = evaluate_stream(B, (), seed=4)
    assert out["rf"]["sample"]["fpr"] < 0.2 and out["rf"]["sample"]["tp"] == 0


def test_targets_direction_and_divergence():
    for tg, dr in (((1,), -1), ((0, 2), 1), ((0, 1, 2), 1)):
        res = run_scenario(B, "bias", level=3, onset_day=8, duration_h=36, seed=1, targets=tg, direction=dr, mitigation=False)
        a, att = res["attack"], res["att"]
        assert a.sensors == tg and (a.magnitude < 0) == (dr < 0)
        other = [k for k in range(3) if k not in tg]
        assert np.allclose(att.received[:, other], att.honest[:, other])
        gap = (att.received - att.honest)[a.onset:a.end][:, tg[0]]
        assert (gap.mean() < 0) == (dr < 0) and abs(gap.mean()) > 5
        v = build_incident(res, B.cfg, "rf")["verdicts"]
        assert v["injection"] and v["deceived"]


def test_integrity_index_single_vs_all_sensors():
    one = run_scenario(B, "bias", level=3, onset_day=8, duration_h=36, seed=1, targets=(1,), mitigation=False)
    E, thr = sensor_integrity(one["att"]); a = one["attack"]
    assert (np.abs(E[a.onset:a.end, 1]) > thr[1]).any()
    assert "S2" in build_incident(one, B.cfg, "rf")["suspects"]
    allv = run_scenario(B, "bias", level=3, onset_day=8, duration_h=36, seed=1, targets=(0, 1, 2), mitigation=False)
    Ea, _ = sensor_integrity(allv["att"])   # décalage commun : seul l'écart de gain entre capteurs reste visible
    assert np.abs(E[a.onset:a.end]).max() > 3 * np.abs(Ea[a.onset:a.end]).max()


def test_report_and_routes():
    res = run_scenario(B, "drift", level=3, onset_day=8, duration_h=36, seed=1, coordinated=True, mitigation=True)
    md = report_md(res, B.cfg, "rf")
    for t in ("Verdicts", "Contrôleur trompé", "Décisions du contrôleur", "Chronologie", "Mitigation"):
        assert t in md
    pb = build_playback(res, B.cfg)
    assert len(pb["resid"]) == 3 and len(pb["rctrl"]) == len(pb["theta"])
    c = app.test_client()
    r = c.post("/report", data=dict(kind="noise", detector="rf", targets="12", direction="-"))
    assert r.status_code == 200 and b"Rapport d'incident" in r.data
    h = c.post("/simulate", data=dict(kind="bias", targets="2", direction="-", detector="rf", mitigation="on")).get_data(as_text=True)
    for t in ("System Overview", "Incident Timeline", "Scenario Configuration", "Mitigated Operation", "Décision modifiée"):
        assert t in h, t
    assert c.post("/api/simulate", json=dict(targets="9")).status_code == 400
    assert c.post("/api/simulate", json=dict(direction="x")).status_code == 400


if __name__ == "__main__":
    for f in (test_normal_operation_and_false_alerts, test_targets_direction_and_divergence,
              test_integrity_index_single_vs_all_sensors, test_report_and_routes):
        f(); print("OK", f.__name__)
