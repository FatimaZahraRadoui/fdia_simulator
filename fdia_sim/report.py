"""Rapport d'incident : transforme un résultat de scénario en récit d'attaque lisible.

build_incident  -> récit (modèle d'attaquant, chaîne d'attaque, journal, impact, sévérité)
build_playback  -> séries pas à pas pour le rejeu animé de la page web
"""
import numpy as np
from .config import SPD, DT_MIN
from .metrics import irrigation_metrics

STORIES = {
    "bias": dict(
        label="Biais constant",
        how="L'attaquant ajoute un décalage fixe à chaque mesure : les capteurs « mentent » de la même quantité en permanence.",
        why="Un décalage positif fait croire au contrôleur que le sol est plus humide : il n'irrigue plus (stress hydrique). Un décalage négatif déclenche une sur-irrigation.",
        mitre=[("T0856", "Spoof Reporting Message"), ("T0832", "Manipulation of View")],
        advice=["Croiser les capteurs entre eux (écart inter-capteurs) et avec un modèle physique d'évapotranspiration.",
                "Alerter sur toute marche brutale de la moyenne qui ne correspond ni à une pluie ni à une irrigation."]),
    "drift": dict(
        label="Dérive lente",
        how="L'attaquant ajoute une rampe qui grandit à chaque pas de temps : la fausse valeur s'éloigne lentement de la réalité.",
        why="La lenteur évite les règles de seuil et de taux de variation : c'est l'attaque furtive classique contre les contrôles « bad data » traditionnels.",
        mitre=[("T0856", "Spoof Reporting Message"), ("T0832", "Manipulation of View")],
        advice=["Surveiller la pente cumulée sur de longues fenêtres, pas seulement la variation d'un pas à l'autre.",
                "Comparer en continu la mesure avec la prédiction du modèle physique (cohérence humidité / vanne / heure)."]),
    "noise": dict(
        label="Bruit injecté",
        how="L'attaquant superpose un bruit aléatoire de forte amplitude aux mesures.",
        why="La mesure devient instable : le contrôleur ouvre et ferme la vanne à tort, ce qui gaspille de l'eau et use les actionneurs.",
        mitre=[("T0856", "Spoof Reporting Message"), ("T0830", "Adversary-in-the-Middle")],
        advice=["Détecter l'augmentation anormale de la variance locale des mesures.",
                "Filtrer par médiane inter-capteurs avant la décision du contrôleur."]),
    "replay": dict(
        label="Rejeu de mesures",
        how="L'attaquant enregistre des mesures passées et les rejoue : les valeurs paraissent réalistes (bon cycle jour/nuit) mais ne correspondent plus au présent.",
        why="Le contrôleur reste aveugle aux vraies conditions (pluie, irrigation) tout en voyant des données plausibles.",
        mitre=[("T0856", "Spoof Reporting Message"), ("T0830", "Adversary-in-the-Middle")],
        advice=["Vérifier la cohérence avec la vanne et la météo : un rejeu ne réagit pas aux actions du système.",
                "Ajouter horodatage signé / compteur de séquence sur les messages capteurs."]),
}

SEVERITY = [(0.5, "Faible", "ok"), (2.0, "Modérée", "warn"), (5.0, "Élevée", "danger"), (1e9, "Critique", "danger")]


def sensor_integrity(att):
    """Indice d'intégrité inter-capteurs : écart de chaque capteur reçu à la médiane des capteurs,
    corrigé de l'offset appris le 1er jour (sain) ; seuil = max(4 sigma du 1er jour, 0.3).
    Distinct du détecteur ML ; aveugle à une attaque qui décale tous les capteurs ensemble."""
    R = att.received
    E = R - np.median(R, axis=1, keepdims=True)
    E = E - E[:SPD].mean(axis=0)
    return E, np.maximum(4 * E[:SPD].std(axis=0), 0.3)


def clock(t):
    """Étiquette d'un pas : 'Jour 8 06:00' (jour 0 = départ ; même convention que le formulaire et les graphes)."""
    m = (t % SPD) * DT_MIN
    return f"Jour {t // SPD} {m // 60:02d}:{m % 60:02d}"


def window(res, cfg, before_days=2.0, after_days=4.0):
    """Premier et dernier pas de la fenêtre affichée (2 jours avant, 4 jours après)."""
    a = res["attack"]
    return max(0, int(a.onset - before_days * SPD)), min(cfg.steps, int(a.end + after_days * SPD))


def _first(mask, base=0):
    """Premier pas (+ base) où mask est vrai, ou None."""
    k = np.flatnonzero(mask)
    return base + int(k[0]) if len(k) else None


def attack_path(res, cfg, t0, t1, idx, diff, hit, detected, impact, mit, mitigated):
    """Jusqu'où l'attaque est arrivée : étapes calculées, point d'arrêt, course contre le détecteur.

    Chaque étape d'attaque est atteinte seulement si un fait de la simulation le montre :
    injection (écart réel entre mesure transmise et mesure du capteur), contrôleur trompé (la mesure fusionnée
    s'écarte de plus d'1 point), décision modifiée (la vanne diffère du run sain), impact physique (stress,
    sol détrempé ou eau en plus). L'accès au canal est une hypothèse du modèle, pas un résultat.
    Retourne un dict : chain, nodes (par maillon du système), stop (dernière étape atteinte et pourquoi la suivante ne l'est pas),
    race (détection avant ou après la première décision erronée).
    """
    att, ref, atk = res["att"], res["ref"], res["attack"]
    T = len(att.valve)
    gap_all = np.abs(att.received[t0:t1] - att.honest[t0:t1]).max(axis=1)
    fused_gap = np.abs(att.received[t0:t1].mean(axis=1) - att.honest[t0:t1].mean(axis=1))
    t_inj = _first(gap_all > 1e-9, t0)
    t_dec = None if not len(idx) else t0 + int(idx[0])
    t_dis = None if not len(diff) else t0 + int(diff[0])
    t_imp = _first(np.abs(att.theta[t0:] - ref.theta[t0:]) > 1.0, t0)
    t_det = None if not detected else t0 + int(hit[0])
    stages = [
        dict(name="Accès au canal", kind="attack", reached=True, assumed=True, t=None,
             desc="Hypothèse du modèle : l'attaquant est déjà sur la liaison capteurs → contrôleur"),
        dict(name="Injection", kind="attack", reached=t_inj is not None, assumed=False, t=t_inj,
             desc=f"{STORIES[atk.kind]['label']} sur {', '.join('S' + str(s + 1) for s in atk.sensors)}"),
        dict(name="Contrôleur trompé", kind="attack", reached=t_dec is not None, assumed=False, t=t_dec,
             desc="La mesure vue par le contrôleur s'écarte de plus d'1 point de la réalité"),
        dict(name="Décision modifiée", kind="attack", reached=t_dis is not None, assumed=False, t=t_dis,
             desc="La vanne se comporte autrement que dans le run sain"),
        dict(name="Impact physique", kind="attack", reached=bool(impact), assumed=False, t=t_imp,
             desc="Stress, sol détrempé ou eau en plus"),
        dict(name="Détection", kind="defense", reached=detected, assumed=False, t=t_det,
             desc="Alarme levée pendant l'attaque"),
        dict(name="Mitigation", kind="defense", reached=bool(mit is not None and mitigated and mitigated["better"]),
             assumed=False, t=None, na=mit is None, desc="Contrôleur protégé par l'estimateur physique"),
    ]
    for s_ in stages:
        s_["clock"] = clock(s_["t"]) if s_["t"] is not None else None
    atk_stages = stages[:5]
    last = 0
    for k, s_ in enumerate(atk_stages):
        if s_["reached"]:
            last = k
        else:
            break
    gmax = float(fused_gap.max()) if len(fused_gap) else 0.0
    n_dis = int((att.valve != ref.valve).sum())
    dmax = float(np.abs(att.theta - ref.theta).max())
    plan = res.get("plan")
    if last == len(atk_stages) - 1:
        why = "L'attaque est allée jusqu'au bout de la chaîne : la décision et le sol ont été perturbés."
    else:
        nxt = atk_stages[last + 1]["name"]
        if nxt == "Injection":
            why = "Aucun écart n'a été injecté sur les mesures transmises."
        elif nxt == "Contrôleur trompé":
            why = f"L'écart maximal sur la mesure vue par le contrôleur est de {gmax:.2f} point : trop faible pour compter."
        elif nxt == "Décision modifiée":
            n_ref = int(ref.valve[t0:t1].sum())
            why = (f"L'écart maximal sur la mesure vue par le contrôleur est de {gmax:.1f} point(s), mais il n'a fait franchir "
                   f"aucun seuil de décision ({cfg.theta_low:g} % / {cfg.theta_high:g} %) au mauvais moment : la vanne a eu "
                   f"exactement le même comportement que dans le run sain (ouverte {n_ref} pas de 10 min pendant la fenêtre d'attaque"
                   + (", donc aucune irrigation à empêcher)." if n_ref == 0 else ")."))
        else:
            why = (f"La vanne a changé sur {n_dis} pas de 10 min, mais l'humidité réelle est restée à moins de {dmax:.1f} point(s) "
                   f"de la trajectoire saine : pas de stress ni de sol détrempé en plus.")
        if plan and not plan["duration_ok"] and plan["required_h"]:
            why += (f" Son propre plan demandait environ {plan['required_h']:g} h, il n'en avait que "
                    f"{(t1 - t0) // 6} : durée insuffisante.")
    stop = dict(index=last, name=atk_stages[last]["name"], reached_end=last == len(atk_stages) - 1, why=why)
    if detected and t_dis is not None:
        dm = (t_det - t_dis) * DT_MIN
        race = dict(text=(f"Détection {abs(dm)} min AVANT la première décision erronée : l'attaque a été vue avant d'agir." if dm <= 0
                          else f"Détection {dm} min APRÈS la première décision erronée : la vanne s'était déjà trompée."),
                    detected_first=dm <= 0, delta_min=int(dm))
    elif detected:
        race = dict(text="Attaque détectée alors que la vanne n'a jamais été trompée.", detected_first=True, delta_min=None)
    elif t_dis is not None:
        race = dict(text="Attaque NON détectée alors que la vanne a été trompée : l'attaquant a gagné la course.",
                    detected_first=False, delta_min=None)
    else:
        race = dict(text="Ni décision erronée ni alarme : l'attaque est restée sans effet visible.", detected_first=False, delta_min=None)
    nodes = dict(transmission=stages[1], control=stages[2], irrigation=stages[3], physical=stages[4])
    nodes = {k: dict(reached=v["reached"], clock=v["clock"]) for k, v in nodes.items()}
    return dict(chain=stages, nodes=nodes, stop=stop, race=race)


def build_attacker_view(res, cfg, path, suspects):
    """Point de vue de l'attaquant : ce qu'il observe, ce qu'il décide, ce qu'il obtient (étapes lisibles)."""
    atk, obs, plan = res["attack"], res["obs"], res.get("plan")
    sensors = ", ".join(f"S{s + 1}" for s in atk.sensors)
    recon = (f"Il écoute la liaison pendant {obs['days']:g} jours avant d'agir et voit {obs['n_open']} ouverture(s) et "
             f"{obs['n_close']} fermeture(s) de vanne. "
             + (f"Il en déduit un seuil bas ≈ {obs['low_est']:.1f} % et un seuil haut ≈ {obs['high_est']:.1f} % "
                f"(réels : {cfg.theta_low:g} % et {cfg.theta_high:g} %), un séchage ≈ {obs['dry_per_h']:.2f} point/h "
                f"et un écart normal entre capteurs ≈ {obs['spread_med']:.2f} point."
                if not obs["assumed"] else
                f"Écoute insuffisante : il suppose les seuils par défaut ({cfg.theta_low:g} % / {cfg.theta_high:g} %)."))
    if plan:
        goal_txt = dict(starve="Assécher (stress hydrique)", flood="Inonder (eau gaspillée)")[plan["goal"]]
        decide = dict(title=f"Objectif : {goal_txt}", lines=plan["lines"], status="plan")
    else:
        decide = dict(title="Charge choisie par l'opérateur du simulateur (mode manuel)",
                      lines=[f"{atk.describe()} sur {sensors}.",
                             "L'attaquant ne calcule rien ici : la reconnaissance ci-dessus montre seulement ce qu'il pourrait déduire du trafic."],
                      status="manual")
    visible = (f"L'indice inter-capteurs juge suspect : {', '.join(suspects)}." if suspects else
               "Aucun capteur suspect pour l'indice inter-capteurs"
               + (" : un décalage commun ne change presque pas l'écart entre capteurs." if len(atk.sensors) > 1 else "."))
    st = path["stop"]
    steps = [
        dict(phase="1. Reconnaissance", text=recon),
        dict(phase="2. Plan", text=decide["title"], lines=decide["lines"]),
        dict(phase="3. Exécution", text=f"{clock(atk.onset)} : injection sur {sensors} pendant {(atk.end - atk.onset) // 6} h.", lines=[]),
        dict(phase="4. Parcours", text=("Allée jusqu'au bout." if st["reached_end"] else f"Arrêtée après : {st['name']}."), lines=[st["why"]]),
        dict(phase="5. Course", text=path["race"]["text"], lines=[]),
        dict(phase="6. Visibilité", text=visible, lines=[]),
    ]
    return dict(mode="manual" if plan is None else plan["goal"], steps=steps,
                obs={k: (round(v, 3) if isinstance(v, float) else v) for k, v in obs.items()},
                plan=None if plan is None else dict(offset=plan["offset"], required_h=plan["required_h"], duration_ok=plan["duration_ok"]))


def build_incident(res, cfg, detector_label="détecteur"):
    """Construit le récit d'incident (dict JSON-compatible)."""
    atk, ref, att, mit = res["attack"], res["ref"], res["att"], res.get("mit")
    t0, t1, T = atk.onset, atk.end, cfg.steps
    st = STORIES[atk.kind]
    sensors = ", ".join(f"S{s + 1}" for s in atk.sensors)
    ev = []

    def add(t, phase, title, detail, level="info"):
        ev.append(dict(t=int(t), clock=clock(t), phase=phase, title=title, detail=detail, level=level))

    add(t0, "Injection", "Début de l'attaque",
        f"L'attaquant falsifie {sensors} : {atk.describe()}.", "danger")

    gap = np.abs(att.received.mean(axis=1) - att.honest.mean(axis=1))
    idx = np.flatnonzero(gap[t0:t1] > 1.0)
    if len(idx):
        t = t0 + int(idx[0])
        add(t, "Tromperie", "Le contrôleur est trompé",
            f"La mesure reçue s'écarte de {gap[t]:.1f} point(s) d'humidité de la valeur réelle des capteurs.", "warn")

    diff = np.flatnonzero(att.valve[t0:] != ref.valve[t0:])
    if len(diff):
        t = t0 + int(diff[0])
        opened = att.valve[t] == 1
        add(t, "Tromperie", "Première décision d'irrigation erronée",
            "La vanne s'ouvre alors qu'elle devrait rester fermée (sur-irrigation)." if opened else
            "La vanne ne s'ouvre pas (ou se ferme) alors qu'il faudrait irriguer (sous-irrigation).", "danger")

    E, thr = sensor_integrity(att)
    suspects = []
    for k in range(cfg.n_sensors):
        hk = np.flatnonzero(np.abs(E[t0:t1, k]) > thr[k])
        if len(hk):
            tk = t0 + int(hk[0]); suspects.append(f"S{k + 1}")
            add(tk, "Intégrité", f"Capteur S{k + 1} suspect",
                f"Écart à la médiane des capteurs {E[tk, k]:+.2f} (seuil ±{thr[k]:.2f}). Indice inter-capteurs, distinct du détecteur.", "warn")
    ia, ir = res["irr_att"], irrigation_metrics(ref, ref)
    stress_h = max(0, ia["stress_steps"] - ir["stress_steps"]) * DT_MIN / 60
    waste_h = max(0, ia["waste_steps"] - ir["waste_steps"]) * DT_MIN / 60
    dv = ia["delta_v_l"]
    s_idx = np.flatnonzero(att.theta[t0:] < cfg.stress_below)
    if len(s_idx) and stress_h > 0:
        add(t0 + int(s_idx[0]), "Impact", "Stress hydrique de la culture",
            f"L'humidité réelle passe sous {cfg.stress_below:g} % ({stress_h:.1f} h de stress en trop au total).", "danger")
    w_idx = np.flatnonzero(att.theta[t0:] > cfg.waste_above)
    if len(w_idx) and waste_h > 0:
        add(t0 + int(w_idx[0]), "Impact", "Sol détrempé : eau gaspillée",
            f"L'humidité réelle dépasse {cfg.waste_above:g} % ({waste_h:.1f} h de sur-humidité en plus).", "danger")

    hit = np.flatnonzero(att.alarm[t0:t1])
    detected = bool(len(hit))
    if detected:
        add(t0 + int(hit[0]), "Détection", "Alarme du détecteur",
            f"{detector_label} lève l'alarme {int(hit[0]) * DT_MIN} min après le début de l'attaque.", "ok")
    else:
        add(t0 + (t1 - t0) // 2, "Détection", "Aucune alarme pendant l'attaque",
            f"{detector_label} ne voit rien : l'attaque reste invisible pour ce détecteur.", "danger")

    mitigated = None
    if mit is not None:
        m_all = np.flatnonzero(mit.mitigated == 1)
        in_win = [int(k) for k in m_all if t0 <= k < t1 + 12]
        if in_win:
            add(in_win[0], "Réponse", "Mitigation activée",
                "Le contrôleur ignore les mesures reçues et utilise l'estimateur physique.", "ok")
        im = res["irr_mit"]
        better = im["mean_abs_moisture_error"] < ia["mean_abs_moisture_error"]
        mitigated = dict(
            better=bool(better),
            text=(f"Écart d'eau vs sain : {dv:+.0f} L sans mitigation, {im['delta_v_l']:+.0f} L avec. "
                  f"Erreur d'humidité moyenne : {ia['mean_abs_moisture_error']:.2f} → {im['mean_abs_moisture_error']:.2f} %. "
                  + ("La mitigation réduit l'impact." if better else "La mitigation n'améliore pas la situation sur ce scénario (fonction expérimentale).")))

    if t1 < T:
        add(t1, "Fin", "Fin de l'attaque", "Les capteurs retransmettent des valeurs honnêtes.", "info")
        rec = np.flatnonzero(np.abs(att.theta[t1:] - ref.theta[t1:]) < 1.0)
        if len(rec):
            add(t1 + int(rec[0]), "Retour", "Retour à la normale",
                "L'humidité réelle est revenue à ±1 point de la trajectoire saine.", "ok")
    fa_mask = att.alarm.copy()
    fa_mask[max(0, t0 - 12):t1 + 12] = False
    starts = np.flatnonzero(np.diff(np.insert(fa_mask.astype(int), 0, 0)) == 1)
    for k in starts[:3]:
        add(int(k), "Fausse alarme", "Alarme du détecteur sans attaque",
            "Faux positif : aucune attaque n'est en cours à cet instant."
            + (" Avec la mitigation active, le contrôleur bascule alors à tort sur l'estimateur physique." if mit is not None else ""), "warn")
    ev.sort(key=lambda e: e["t"])

    score = stress_h / 12 + waste_h / 12 + abs(dv) / 2000 + (0 if detected else 1)
    sev_label, sev_cls = next((l, c) for lim, l, c in SEVERITY if score < lim)
    impact = stress_h > 0 or waste_h > 0 or abs(dv) >= 100
    sev_note = ("" if impact else "Aucun impact physique constaté : la sévérité vient seulement de l'absence de détection."
                if not detected else "Aucun impact physique constaté.")
    path = attack_path(res, cfg, t0, t1, idx, diff, hit, detected, impact, mit, mitigated)
    chain = path["chain"]
    fa = res["event"]["false_alarm_bursts_per_day"] * cfg.days
    tdet = None if not detected else int(hit[0]) * DT_MIN
    summary = (f"{st['label']} sur {sensors} du {clock(t0)} au {clock(t1 - 1)} : sévérité {sev_label.lower()}, "
               + (f"détectée en {tdet} min." if detected else "non détectée."))
    attacker = build_attacker_view(res, cfg, path, suspects)
    return dict(summary=summary, path=path, attacker=attacker, story=dict(label=st["label"], how=st["how"], why=st["why"],
                                            mitre=st["mitre"], advice=st["advice"]),
                targets=sensors, coordinated=len(atk.sensors) > 1, chain=chain, events=ev,
                severity=dict(label=sev_label, cls=sev_cls, score=round(score, 2), note=sev_note),
                impact=dict(stress_h=round(stress_h, 1), waste_h=round(waste_h, 1), delta_v=round(dv),
                            water_l=round(ia["water_l"])),
                detection=dict(detected=detected, tdet_min=tdet, false_alarm_bursts=round(fa)),
                mitigation=mitigated, suspects=suspects,
                verdicts=dict(injection=bool(np.any(np.abs(att.received[t0:t1] - att.honest[t0:t1]) > 1e-9)),
                              deceived=bool(len(idx)), decision=bool(len(diff)), impact=bool(impact), detected=detected))


def build_playback(res, cfg):
    """Séries pas à pas (10 min) pour le rejeu animé."""
    lo, hi = window(res, cfg)
    att, ref, mit, a = res["att"], res["ref"], res.get("mit"), res["attack"]
    r = lambda arr: np.round(np.asarray(arr, dtype=float), 2).tolist()
    E, thr = sensor_integrity(att)
    d = dict(lo=lo, hi=hi, K=cfg.n_sensors, onset=a.onset, end=a.end, targets=list(a.sensors),
             theta=r(att.theta[lo:hi]), ref_theta=r(ref.theta[lo:hi]), ctrl=r(att.ctrl_in[lo:hi]),
             valve=att.valve[lo:hi].tolist(), alarm=att.alarm[lo:hi].astype(int).tolist(),
             label=att.label[lo:hi].tolist(), ref_valve=ref.valve[lo:hi].tolist(),
             honest=[r(att.honest[lo:hi, k]) for k in range(cfg.n_sensors)],
             recv=[r(att.received[lo:hi, k]) for k in range(cfg.n_sensors)],
             resid=[r(E[lo:hi, k]) for k in range(cfg.n_sensors)], rthr=r(thr), rctrl=r(ref.ctrl_in[lo:hi]),
             score=r(att.score[lo:hi]), thr=round(float(res["det"].threshold), 3), low=cfg.theta_low, high=cfg.theta_high, stress=cfg.stress_below, waste=cfg.waste_above)
    if mit is not None:
        d.update(mtheta=r(mit.theta[lo:hi]), mctrl=r(mit.ctrl_in[lo:hi]), mvalve=mit.valve[lo:hi].tolist(),
                 malarm=mit.alarm[lo:hi].astype(int).tolist(), mflag=mit.mitigated[lo:hi].tolist())
    return d


def report_md(res, cfg, det_label):
    """Rapport d'incident en Markdown, entièrement issu des séries calculées (simulation logicielle)."""
    inc = build_incident(res, cfg, det_label)
    atk, att, ref = res["attack"], res["att"], res["ref"]
    t0, t1, v = atk.onset, atk.end, inc["verdicts"]
    L = ["# Rapport d'incident (simulation logicielle, aucun matériel réel)", "",
         f"- Scénario : {atk.describe()}, début {clock(t0)}, durée {(t1 - t0) // 6} h",
         f"- Détecteur : {det_label}", f"- Sévérité calculée : {inc['severity']['label']}", "", "## Verdicts"]
    names = dict(injection="Injection réussie", deceived="Contrôleur trompé", decision="Décision modifiée",
                 impact="Impact physique constaté", detected="Attaque détectée")
    L += [f"- {names[k]} : {'oui' if v[k] else 'non'}" for k in names]
    L += ["", "## Capteurs concernés (valeur transmise - lecture du capteur)"]
    for s in atk.sensors:
        g = att.received[t0:t1, s] - att.honest[t0:t1, s]
        L.append(f"- S{s + 1} : écart moyen {g.mean():+.2f}, écart absolu max {np.abs(g).max():.2f} point(s)")
    L.append(f"- Capteurs jugés suspects par l'indice inter-capteurs : {', '.join(inc['suspects']) or 'aucun'}")
    ir = irrigation_metrics(ref, ref)
    L += ["", "## Décisions du contrôleur",
          f"- Pas de 10 min où la vanne diffère du run normal : {int((att.valve != ref.valve).sum())} sur {len(att.valve)}",
          f"- Irrigations : {res['irr_att']['irrigations']} (scénario) contre {ir['irrigations']} (normal)",
          "", "## Conséquences physiques (calculées par le modèle)",
          f"- Stress hydrique en plus : {inc['impact']['stress_h']} h ; sur-humidité en plus : {inc['impact']['waste_h']} h",
          f"- Eau : {inc['impact']['water_l']} L ({inc['impact']['delta_v']:+d} L vs normal)",
          "", "## Détection",
          f"- Détectée : {'oui, après ' + str(inc['detection']['tdet_min']) + ' min' if v['detected'] else 'non'} ; "
          f"rafales de fausses alarmes hors scénario : {inc['detection']['false_alarm_bursts']}"]
    if inc["mitigation"]:
        L += ["", "## Mitigation (expérimentale)", f"- {inc['mitigation']['text']}"]
    L += ["", "## Chronologie"] + [f"- {e['clock']} [{e['phase']}] {e['title']} : {e['detail']}" for e in inc["events"]]
    return "\n".join(L) + "\n"
