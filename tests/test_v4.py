"""Tests V2.2 : reconnaissance, objectifs de l'attaquant, parcours de l'attaque, cohérence du rapport, validation."""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import app, get_bundle
from fdia_sim.pipeline import run_scenario
from fdia_sim.report import build_incident
from fdia_sim.attacker import observe, plan

B = get_bundle(12, "fast")
STAGES = ["Accès au canal", "Injection", "Contrôleur trompé", "Décision modifiée", "Impact physique"]


def test_recon_estimates_thresholds():
    """L'écoute passive retrouve les seuils du contrôleur à moins de 1,5 point, sans lire la configuration."""
    for seed in (1, 2, 3, 4, 5):
        res = run_scenario(B, "bias", level=0, onset_day=8, duration_h=6, seed=seed, mitigation=False)
        o = res["obs"]
        assert not o["assumed"] and o["n_open"] >= 2
        assert abs(o["low_est"] - B.cfg.theta_low) < 1.5 and abs(o["high_est"] - B.cfg.theta_high) < 1.5, (seed, o)
        assert 0.05 < o["dry_per_h"] < 0.5 and o["spread_med"] > 0


def test_recon_uses_only_pre_attack_data():
    """La reconnaissance ne dépend pas de l'attaque : même résultat quelle que soit la charge."""
    a = run_scenario(B, "bias", level=0, onset_day=8, duration_h=6, seed=3, mitigation=False)["obs"]
    b = run_scenario(B, "bias", level=3, onset_day=8, duration_h=60, seed=3, mitigation=False, coordinated=True)["obs"]
    assert a == b


def test_goal_plans():
    """Assécher : décalage positif ; inonder : négatif ; les 3 capteurs ; le sol est réellement touché dans le bon sens."""
    flood = run_scenario(B, "bias", goal="flood", onset_day=8, duration_h=36, seed=2, mitigation=False)
    assert flood["attack"].sensors == (0, 1, 2) and flood["attack"].magnitude < -5 and flood["plan"]["duration_ok"]
    inc = build_incident(flood, B.cfg, "rf")
    assert inc["impact"]["waste_h"] > 0 and inc["impact"]["stress_h"] == 0
    starve = run_scenario(B, "bias", goal="starve", onset_day=8, duration_h=90, seed=2, mitigation=False)
    assert starve["attack"].magnitude > 3 and starve["plan"]["required_h"] > 40
    assert build_incident(starve, B.cfg, "rf")["impact"]["stress_h"] > 0
    short = run_scenario(B, "bias", goal="starve", onset_day=8, duration_h=36, seed=2, mitigation=False)
    assert not short["plan"]["duration_ok"]
    assert "durée insuffisante" in build_incident(short, B.cfg, "rf")["path"]["stop"]["why"] or build_incident(short, B.cfg, "rf")["path"]["stop"]["reached_end"]


def test_drift_goal_reaches_offset_at_end():
    """Avec 'drift', la rampe atteint exactement le décalage visé à la fin de l'attaque."""
    r = run_scenario(B, "drift", goal="flood", onset_day=8, duration_h=36, seed=1, mitigation=False)
    a = r["attack"]
    assert abs(a.magnitude * (a.end - a.onset) - r["plan"]["offset"]) < 0.006   # le plan affiche l'offset arrondi à 0,01


def test_path_is_consistent_with_the_simulation():
    """Chaque étape 'atteinte' correspond à un fait mesurable ; le point d'arrêt est la dernière étape atteinte de la suite."""
    for kw in (dict(kind="bias", level=0, coordinated=False), dict(kind="drift", level=2, coordinated=True),
               dict(kind="bias", goal="flood"), dict(kind="noise", level=3, coordinated=False), dict(kind="replay", level=3, coordinated=True)):
        res = run_scenario(B, seed=1, onset_day=8, duration_h=36, mitigation=True, **kw)
        inc = build_incident(res, B.cfg, "rf")
        reached = [s["reached"] for s in inc["path"]["chain"][:5]]
        k = inc["path"]["stop"]["index"]
        assert all(reached[:k + 1]) and (k == 4 or not reached[k + 1]), (kw, reached, k)
        assert inc["path"]["chain"][0]["assumed"] and inc["path"]["stop"]["why"]
        t0, t1 = res["attack"].onset, res["attack"].end
        d = np.abs(res["att"].received[t0:t1] - res["att"].honest[t0:t1]).max()
        assert inc["path"]["chain"][1]["reached"] == bool(d > 1e-9)
        assert inc["path"]["chain"][3]["reached"] == bool((res["att"].valve != res["ref"].valve).any())
        assert inc["path"]["race"]["text"] and inc["attacker"]["steps"]


def test_no_response_event_outside_attack():
    """'Mitigation activée' n'est une réponse que pendant l'attaque ; une alarme hors attaque est une fausse alarme."""
    res = run_scenario(B, "drift", level=2, coordinated=True, onset_day=8, duration_h=36, seed=1, mitigation=True)
    inc = build_incident(res, B.cfg, "rf")
    t0, t1 = res["attack"].onset, res["attack"].end
    for e in inc["events"]:
        if e["phase"] == "Réponse":
            assert t0 <= e["t"] < t1 + 12
    assert any(e["phase"] == "Fausse alarme" and e["t"] < t0 for e in inc["events"])


def test_validation_and_routes():
    c = app.test_client()
    bad = [dict(goal="x"), dict(goal="flood", kind="noise"), dict(goal="flood", magnitude="3"), dict(goal="starve", targets="1")]
    for body in bad:
        r = c.post("/api/simulate", json=body)
        assert r.status_code == 400 and "error" in r.get_json(), body
    r = c.post("/api/simulate", json=dict(kind="bias", goal="flood", mitigation=False))
    assert r.status_code == 200
    j = r.get_json()
    assert j["incident"]["attacker"]["mode"] == "flood" and j["incident"]["path"]["stop"]["name"]
    h = c.post("/simulate", data=dict(kind="bias", goal="flood", detector="rf", mitigation="on")).get_data(as_text=True)
    for t in ("Parcours de l'attaque", "Vue de l'attaquant", "Course attaquant", "dernier point atteint", "Objectif : Inonder"):
        assert t in h, t
    invalid_page = c.post("/simulate", data=dict(kind="noise", goal="flood"))
    assert invalid_page.status_code == 400
    html = invalid_page.get_data(as_text=True)
    assert "Entrée invalide" in html and "Scenario Configuration" in html and "id=\"kind\"" in html
    assert "goals" in c.get("/api/config").get_json()


def test_labels():
    """Mitigation désactivée = 'non activée' (pas 'échec') ; la magnitude affichée est arrondie ; le motif d'arrêt cite la vanne du run sain."""
    res = run_scenario(B, "bias", goal="starve", onset_day=8, duration_h=36, seed=1, mitigation=False)
    inc = build_incident(res, B.cfg, "rf")
    assert [s for s in inc["path"]["chain"] if s["name"] == "Mitigation"][0]["na"] is True
    assert len(res["attack"].describe()) < 60
    assert "ouverte" in inc["path"]["stop"]["why"]
    c = app.test_client()
    off = c.post("/simulate", data=dict(kind="bias", goal="starve", detector="rf")).get_data(as_text=True)
    assert "Mitigation : non activée" in off
    on = c.post("/simulate", data=dict(kind="bias", goal="starve", detector="rf", mitigation="on")).get_data(as_text=True)
    assert "Mitigation : non activée" not in on and ("Mitigation : échec" in on or "Mitigation : réussie" in on)


if __name__ == "__main__":
    for f in (test_recon_estimates_thresholds, test_recon_uses_only_pre_attack_data, test_goal_plans,
              test_drift_goal_reaches_offset_at_end, test_path_is_consistent_with_the_simulation,
              test_no_response_event_outside_attack, test_validation_and_routes, test_labels):
        f(); print("OK", f.__name__)
