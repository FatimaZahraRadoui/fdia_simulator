"""Tests V2 : temps, CSV, 4 attaques x 4 détecteurs, mitigation, cohérence du rejeu."""
import os, sys, csv, io
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import app, get_bundle, episode_csv
from fdia_sim.pipeline import run_scenario
from fdia_sim.report import clock, build_playback, build_incident

B = get_bundle(12, "fast")


def test_time_conversion():
    res = run_scenario(B, "bias", level=2, onset_day=8.0, duration_h=36, coordinated=True, seed=1, mitigation=False)
    a = res["attack"]
    assert a.onset == 8 * 144 and a.end - a.onset == 36 * 6
    assert clock(a.onset) == "Jour 8 00:00" and clock(a.onset + 78) == "Jour 8 13:00"


def test_all_attacks_and_detectors():
    for kind in ("bias", "drift", "noise", "replay"):
        for det in ("rf", "lr", "if", "rule"):
            res = run_scenario(B, kind, level=3, onset_day=8, duration_h=24, coordinated=True, seed=2, detector=det, mitigation=True)
            assert (res["mit"] is not None) == (det in ("rf", "rule")), (kind, det)
            inc = build_incident(res, B.cfg, det)
            assert inc["events"] and inc["detection"]["detected"] == bool(res["event"]["detected"])


def test_injection_does_not_change_physics_and_csv():
    res = run_scenario(B, "bias", level=2, onset_day=8, duration_h=36, coordinated=False, seed=1, mitigation=True)
    att, ref, a = res["att"], res["ref"], res["attack"]
    assert np.allclose(att.honest[:a.onset], ref.honest[:a.onset]) and np.allclose(att.theta[:a.onset], ref.theta[:a.onset])
    s = a.sensors[0]
    gap = att.received[a.onset:a.end, s] - att.honest[a.onset:a.end, s]
    assert np.allclose(gap, a.gains[0] * a.magnitude)
    pb = build_playback(res, B.cfg); i = a.onset - pb["lo"] + 5
    assert pb["theta"][i] == round(float(att.theta[a.onset + 5]), 2) and pb["recv"][s][i] == round(float(att.received[a.onset + 5, s]), 2)
    rows = list(csv.reader(io.StringIO(episode_csv(res))))
    h = rows[0]
    for col in ("time", "step", "day", "hour", "attack_active", "honest_s1", "transmitted_s3", "controller_input",
                "soil_moisture", "valve_state", "detector_score", "alarm", "mitigation_active"):
        assert col in h, col
    assert len(rows) == B.cfg.steps + 1 and rows[a.onset + 1][h.index("attack_active")] == "1" and rows[a.onset + 1][h.index("day")] == "8"


def test_pages():
    c = app.test_client()
    r = c.post("/simulate", data=dict(kind="replay", level="2", detector="lr", mitigation="on"))
    assert r.status_code == 200 and "indisponible" in r.get_data(as_text=True) and "Avant / pendant / après" in r.get_data(as_text=True)


if __name__ == "__main__":
    for f in (test_time_conversion, test_all_attacks_and_detectors, test_injection_does_not_change_physics_and_csv, test_pages):
        f(); print("OK", f.__name__)
