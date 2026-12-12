"""Application web (Flask) du simulateur FDIA.

Lancer :  python app.py   puis ouvrir  http://127.0.0.1:5000
API    :  GET /api/health | GET /api/config | POST /api/simulate | POST /api/export
Page   :  POST /simulate (formulaire) | POST /export (CSV)
"""
import csv
import io
import os
import pickle
import threading
from collections import OrderedDict

import numpy as np
import sklearn
from flask import Flask, Response, render_template, request, jsonify, redirect, send_from_directory
from markupsafe import escape

from fdia_sim import __version__, plots
from fdia_sim.config import EnvConfig
from fdia_sim.attacks import KINDS, LEVELS, LEVEL_NAMES
from fdia_sim.attacker import GOALS
from fdia_sim.metrics import irrigation_metrics
from fdia_sim.pipeline import train_bundle, run_scenario
from fdia_sim.report import build_incident, build_playback, clock, report_md

app = Flask(__name__)
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(HERE, ".cache")
_BUNDLES, _KEY_LOCKS, _GUARD = {}, {}, threading.Lock()
_RESULTS, _RES_LOCK, _RES_MAX = OrderedDict(), threading.Lock(), 12
DETECTORS = {"rf": "Random Forest (principal)", "lr": "Régression logistique", "if": "Isolation Forest",
             "rule": "Règles seuil / taux de variation"}
TARGETS = {"auto": None, "1": (0,), "2": (1,), "3": (2,), "12": (0, 1), "13": (0, 2), "23": (1, 2), "all": (0, 1, 2)}
DEFAULTS = dict(kind="drift", level="3", magnitude="", coordinated="1", onset_day="8", duration_h="36",
                detector="rf", mitigation="1", W="12", seed="1", quality="fast", targets="auto", direction="+", goal="manual")


def get_bundle(W, quality):
    """Détecteurs entraînés (cache mémoire + cache disque, un verrou par configuration)."""
    key = (int(W), quality)
    with _GUARD:
        lock = _KEY_LOCKS.setdefault(key, threading.Lock())
    with lock:
        if key in _BUNDLES:
            return _BUNDLES[key]
        path = os.path.join(CACHE_DIR, f"bundle_{__version__}_sk{sklearn.__version__}_W{key[0]}_{quality}.pkl")
        bundle = None
        try:
            with open(path, "rb") as fh:
                bundle = pickle.load(fh)
        except Exception:
            bundle = None
        if bundle is None:
            n_train, n_val, n_est = (8, 4, 60) if quality == "fast" else (16, 6, 100)
            bundle = train_bundle(EnvConfig(), W=key[0], n_train=n_train, n_val=n_val, n_estimators=n_est, seed=0)
            try:
                os.makedirs(CACHE_DIR, exist_ok=True)
                with open(path, "wb") as fh:
                    pickle.dump(bundle, fh)
            except OSError:
                pass
        _BUNDLES[key] = bundle
        return bundle


def warm_up():
    """Entraîne en arrière-plan la configuration par défaut pour que le premier clic soit rapide."""
    threading.Thread(target=lambda: get_bundle(12, "fast"), daemon=True).start()


def parse(form):
    """Fusionne les champs reçus (formulaire ou JSON) avec DEFAULTS."""
    p = dict(DEFAULTS)
    p.update({k: v for k, v in form.items() if k in DEFAULTS})
    for k in ("coordinated", "mitigation"):
        if isinstance(form, dict):
            p[k] = "1" if form.get(k) in (True, "1", "on", 1) else ""
        else:
            p[k] = "1" if form.get(k) else ""
    return p


class InvalidInput(ValueError):
    """Valeur manquante, inconnue ou hors limites."""


def _number(p, key, lo, hi, cast=float):
    try:
        value = cast(p[key])
    except (TypeError, ValueError):
        raise InvalidInput(f"'{key}' doit être un nombre (reçu : {p[key]!r}).")
    if not (lo <= value <= hi) or value != value:
        raise InvalidInput(f"'{key}' doit être compris entre {lo} et {hi} (reçu : {value}).")
    return value


def validate(p):
    """Valide les paramètres bruts et renvoie des valeurs typées (aucun remplacement silencieux)."""
    if p["kind"] not in KINDS:
        raise InvalidInput(f"'kind' doit être parmi {list(KINDS)} (reçu : {p['kind']!r}).")
    if p["detector"] not in DETECTORS:
        raise InvalidInput(f"'detector' doit être parmi {list(DETECTORS)} (reçu : {p['detector']!r}).")
    if str(p["W"]) not in ("6", "12", "36"):
        raise InvalidInput(f"'W' doit valoir 6, 12 ou 36 (reçu : {p['W']!r}).")
    if p["quality"] not in ("fast", "standard"):
        raise InvalidInput(f"'quality' doit être 'fast' ou 'standard' (reçu : {p['quality']!r}).")
    if p["targets"] not in TARGETS:
        raise InvalidInput(f"'targets' doit être parmi {list(TARGETS)} (reçu : {p['targets']!r}).")
    if p["direction"] not in ("+", "-"):
        raise InvalidInput(f"'direction' doit être '+' ou '-' (reçu : {p['direction']!r}).")
    if p["goal"] not in GOALS:
        raise InvalidInput(f"'goal' doit être parmi {list(GOALS)} (reçu : {p['goal']!r}).")
    if p["goal"] != "manual":
        if p["kind"] not in ("bias", "drift"):
            raise InvalidInput("Un objectif d'attaquant (assécher / inonder) s'applique aux types 'bias' et 'drift' seulement.")
        if str(p["magnitude"]).strip() or p["targets"] != "auto":
            raise InvalidInput("Avec un objectif d'attaquant, c'est lui qui choisit l'amplitude et les capteurs : "
                               "laisser 'magnitude' vide et 'targets' sur 'auto'.")
    magnitude = _number(p, "magnitude", 0.0001, 1000.0) if str(p["magnitude"]).strip() else None
    return dict(kind=p["kind"], W=int(p["W"]), quality=p["quality"], magnitude=magnitude,
                level=_number(p, "level", 1, 4, int) - 1, detector=p["detector"],
                onset_day=_number(p, "onset_day", 3, 14), duration_h=_number(p, "duration_h", 3, 96),
                coordinated=bool(p["coordinated"]), mitigation=bool(p["mitigation"]),
                seed=_number(p, "seed", 0, 10 ** 9, int), targets=p["targets"], direction=p["direction"], goal=p["goal"])


def execute(p):
    """Valide, entraîne (ou réutilise) et exécute le scénario. Résultat mis en cache (LRU)."""
    q = validate(p)
    key = tuple(sorted(q.items()))
    with _RES_LOCK:
        if key in _RESULTS:
            _RESULTS.move_to_end(key)
            return _RESULTS[key]
    bundle = get_bundle(q["W"], q["quality"])
    res = run_scenario(bundle, q["kind"], level=q["level"], magnitude=q["magnitude"],
                       onset_day=q["onset_day"], duration_h=q["duration_h"], coordinated=q["coordinated"],
                       seed=q["seed"], detector=q["detector"], mitigation=q["mitigation"],
                       targets=TARGETS[q["targets"]], direction=1 if q["direction"] == "+" else -1, goal=q["goal"])
    out = (bundle, res, q["detector"], q)
    with _RES_LOCK:
        _RESULTS[key] = out
        while len(_RESULTS) > _RES_MAX:
            _RESULTS.popitem(last=False)
    return out


def summarise(res):
    """Métriques de détection et tableau d'impact (JSON-compatible)."""
    h = lambda steps: round(steps * 10 / 60.0, 1)
    rows = []
    for name, key in (("Référence saine", "ref"), ("Attaque, sans détection", "att"), ("Attaque + mitigation", "mit")):
        ep = res.get(key)
        if ep is None:
            continue
        m = irrigation_metrics(ep, res["ref"])
        rows.append(dict(name=name, water_l=round(m["water_l"]), delta_v=round(m["delta_v_l"]),
                         irrigations=m["irrigations"], stress_h=h(m["stress_steps"]),
                         waste_h=h(m["waste_steps"]), err=round(m["mean_abs_moisture_error"], 2)))
    s, e = res["sample"], res["event"]
    return dict(sample={k: (round(v, 4) if isinstance(v, float) else v) for k, v in s.items()},
                event=dict(detected=bool(e["detected"]), tdet_min=None if np.isnan(e["tdet_min"]) else e["tdet_min"],
                           false_alarm_bursts_per_day=round(e["false_alarm_bursts_per_day"], 3)),
                irrigation=rows)


def _page(p, res=None, status=200, error=None):
    return render_template("index.html", p=p, res=res, kinds=KINDS, levels=LEVELS,
                           level_names=LEVEL_NAMES, detectors=DETECTORS, goals=GOALS,
                           error=error), status


@app.route("/")
def home():
    """Le lien envoyé au professeur : la page d'accueil (article, guide, bouton Simuler)."""
    # Réponse directe (200) : certains hébergeurs testent "/" et n'acceptent pas une redirection.
    # Les liens article.pdf / guide.pdf de la page fonctionnent aussi depuis "/" (routes /article.pdf, /guide.pdf).
    return send_from_directory(os.path.join(HERE, "site"), "index.html")


@app.route("/simulateur")
def index():
    return _page(DEFAULTS)


# --- Page d'accueil (dossier site/) : /accueil -> /site/index.html, PDF servis depuis le même dossier ---
@app.route("/accueil")
def accueil():
    return redirect("/site/index.html")


@app.route("/site/<path:name>")
def site_files(name):
    return send_from_directory(os.path.join(HERE, "site"), name)


@app.route("/article.pdf")
@app.route("/guide.pdf")
def pdf_alias():
    """Les PDF restent accessibles même si la page d'accueil est ouverte à une autre adresse que /site/."""
    return send_from_directory(os.path.join(HERE, "site"), request.path.lstrip("/"))


@app.route("/simulate", methods=["POST"])
def simulate_page():
    """Exécute le scénario du formulaire et affiche récit, rejeu, indicateurs et figures."""
    p = parse(request.form)
    try:
        bundle, res, det, q = execute(p)
    except InvalidInput as err:
        # Keep the complete form visible: the user can correct one field without
        # having to rebuild the scenario from the default page.
        return _page(p, status=400, error=str(err))
    cfg = bundle.cfg
    imgs = dict(timeline=plots.fig_to_b64(plots.fig_timeline(res, cfg)),
                compare=plots.fig_to_b64(plots.fig_compare(res, cfg)))
    if res.get("mit") is not None:
        imgs["timeline_mit"] = plots.fig_to_b64(plots.fig_timeline(res, cfg, use_mitigated=True))
    if det == "rf":
        imgs["importance"] = plots.fig_to_b64(plots.fig_importance(res["det"]))
    mit_note = None
    if q["mitigation"] and res.get("mit") is None:
        mit_note = "La mitigation n'est disponible qu'avec Random Forest ou les règles : elle a été ignorée."
    return _page(p, dict(out=summarise(res), imgs=imgs, attack=res["attack"].describe(), detector=DETECTORS[det],
                         threshold=round(float(res["det"].threshold), 2), mit_note=mit_note,
                         mit_status=("active" if res.get("mit") is not None else ("indisponible" if q["mitigation"] else "inactive")),
                         inc=build_incident(res, cfg, DETECTORS[det]), pb=build_playback(res, cfg)))


def episode_csv(res):
    """CSV du scénario (un pas de 10 min par ligne). Toutes les colonnes viennent de séries calculées.

    Run attaqué : mesures honnêtes, transmises, entrée contrôleur, humidité réelle, vanne, score, alarme.
    Référence saine : ref_*. Run avec mitigation (si calculé) : mit_* et mitigation_active.
    """
    ep, ref, mit = res["att"], res["ref"], res.get("mit")
    K = ep.received.shape[1]
    header = ["time", "step", "day", "hour", "attack_active"]
    header += [f"honest_s{k + 1}" for k in range(K)] + [f"transmitted_s{k + 1}" for k in range(K)]
    header += ["controller_input", "soil_moisture", "valve_state", "detector_score", "alarm",
               "ref_soil_moisture", "ref_valve_state"]
    if mit is not None:
        header += ["mit_controller_input", "mit_soil_moisture", "mit_valve_state", "mit_alarm", "mitigation_active"]
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    for t in range(len(ep.valve)):
        row = [clock(t), t, t // 144, round((t % 144) / 6.0, 2), int(ep.label[t])]
        row += [round(float(v), 3) for v in ep.honest[t]] + [round(float(v), 3) for v in ep.received[t]]
        row += [round(float(ep.ctrl_in[t]), 3), round(float(ep.theta[t]), 3), int(ep.valve[t]),
                round(float(ep.score[t]), 4), int(ep.alarm[t]), round(float(ref.theta[t]), 3), int(ref.valve[t])]
        if mit is not None:
            row += [round(float(mit.ctrl_in[t]), 3), round(float(mit.theta[t]), 3), int(mit.valve[t]),
                    int(mit.alarm[t]), int(mit.mitigated[t])]
        w.writerow(row)
    return buf.getvalue()


def csv_response(text, name):
    return Response(text, mimetype="text/csv", headers={"Content-Disposition": f"attachment; filename={name}"})


@app.route("/export", methods=["POST"])
def export_page():
    try:
        _, res, _, _ = execute(parse(request.form))
    except InvalidInput as err:
        return (f"<p><b>Entrée invalide :</b> {escape(str(err))}</p><p><a href='/'>Retour au formulaire</a></p>", 400)
    return csv_response(episode_csv(res), "fdia_simulation.csv")


@app.route("/report", methods=["POST"])
def report_page():
    """Rapport d'incident (Markdown) du scénario décrit par le formulaire."""
    try:
        bundle, res, det, _ = execute(parse(request.form))
    except InvalidInput as err:
        return (f"<p><b>Entrée invalide :</b> {escape(str(err))}</p><p><a href='/'>Retour au formulaire</a></p>", 400)
    return Response(report_md(res, bundle.cfg, DETECTORS[det]), mimetype="text/markdown",
                    headers={"Content-Disposition": "attachment; filename=fdia_incident_report.md"})


def _json_body():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return None, (jsonify(error="Le corps de la requête doit être un objet JSON (utiliser {} pour les défauts)."), 400)
    unknown = sorted(set(body) - set(DEFAULTS))
    if unknown:
        return None, (jsonify(error=f"Champ(s) inconnu(s) : {unknown}. Autorisés : {sorted(DEFAULTS)}."), 400)
    return body, None


@app.route("/api/export", methods=["POST"])
def api_export():
    body, err = _json_body()
    if err:
        return err
    try:
        _, res, _, _ = execute(parse(body))
    except InvalidInput as e:
        return jsonify(error=str(e)), 400
    return csv_response(episode_csv(res), "fdia_simulation.csv")


@app.route("/api/health")
def api_health():
    return jsonify(status="ok", version=__version__, bundles_loaded=len(_BUNDLES))


@app.route("/api/config")
def api_config():
    c = EnvConfig()
    return jsonify(attack_kinds=list(KINDS), levels=LEVELS, detectors=DETECTORS, goals=GOALS,
                   env={k: getattr(c, k) for k in c.__dataclass_fields__}, defaults=DEFAULTS)


@app.route("/api/simulate", methods=["POST"])
def api_simulate():
    """Scénario complet en JSON : métriques, impact, récit d'incident et séries horaires."""
    body, err = _json_body()
    if err:
        return err
    try:
        bundle, res, det, q = execute(parse(body))
    except InvalidInput as e:
        return jsonify(error=str(e)), 400
    out = summarise(res)
    out["attack"], out["detector"] = res["attack"].describe(), det
    out["incident"] = build_incident(res, bundle.cfg, DETECTORS[det])
    out["mitigation_applied"] = res.get("mit") is not None
    ep, step = res["att"], 6
    out["series"] = dict(step=list(range(0, bundle.cfg.steps, step)),
                         hour=[round(s / 6, 1) for s in range(0, bundle.cfg.steps, step)],
                         true_moisture=[round(float(v), 2) for v in ep.theta[::step]],
                         received=[round(float(v), 2) for v in ep.received.mean(axis=1)[::step]],
                         alarm=[int(v) for v in ep.alarm[::step]], attack=[int(v) for v in ep.label[::step]])
    return jsonify(out)


if os.environ.get("FDIA_WARMUP"):   # hébergement (gunicorn) : entraîne/charge les détecteurs au démarrage
    warm_up()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    warm_up()
    print(f"Simulateur FDIA sur http://127.0.0.1:{port}  (Ctrl+C pour arrêter)")
    # Hébergeur (variable PORT définie) : écouter sur toutes les interfaces, sinon le site est injoignable.
    host = "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1"
    app.run(host=host, port=port, debug=False, threaded=True)
