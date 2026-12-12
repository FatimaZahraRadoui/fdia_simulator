"""Modèle d'attaquant : ce qu'il observe, ce qu'il en déduit, et la charge qu'il choisit.

Hypothèses du modèle (affichées dans l'interface, elles ne sont pas cachées) :
- L'attaquant est déjà placé sur le canal de transmission des capteurs (accès supposé, non simulé en détail).
- Pendant la phase de reconnaissance il écoute passivement : il voit les mesures transmises et les ordres de la vanne.
  Il ne voit ni l'humidité réelle, ni le détecteur, ni les réglages internes du contrôleur.
- Il sait que le contrôleur travaille sur la moyenne des capteurs et connaît les seuils agronomiques (stress, sol détrempé).
Rien n'est garanti : le résultat de son plan est toujours calculé par la simulation, jamais supposé.
"""
import numpy as np
from .config import SPD

GOALS = {
    "manual": "Manuel : paramètres du formulaire",
    "starve": "Assécher : empêcher l'irrigation (stress hydrique)",
    "flood": "Inonder : forcer l'irrigation (eau gaspillée, sol détrempé)",
}


def observe(ref, cfg, onset, max_days=6):
    """Reconnaissance passive : ce que l'attaquant déduit des données transmises avant son attaque.

    ref    : run sain (avant le début de l'attaque, les mesures transmises sont les mesures honnêtes).
    cfg    : configuration (sert seulement de valeurs de repli si l'écoute est insuffisante).
    onset  : premier pas attaqué ; l'écoute porte sur au plus `max_days` jours avant ce pas.
    Retourne un dict : nombre d'ouvertures/fermetures vues, seuils estimés (bas, haut), vitesse de séchage
    (points d'humidité par heure, vanne fermée), vitesse de montée (points par pas, vanne ouverte),
    écart normal entre capteurs, et `assumed` (True si les seuils sont des valeurs de repli).
    """
    lo = max(1, onset - int(max_days * SPD))
    v, c, R = ref.valve[:onset], ref.ctrl_in[:onset], ref.received[:onset]
    opens = [c[t - 1] for t in range(lo, onset) if v[t] == 1 and v[t - 1] == 0]
    closes = [c[t - 1] for t in range(lo, onset) if v[t] == 0 and v[t - 1] == 1]
    d = np.diff(c[lo - 1:onset])
    vv = v[lo:onset]
    ok = np.abs(d) < 0.5                       # écarte pics de capteur et pluie, trop brutaux pour du séchage
    dry, rise = d[(vv == 0) & ok], d[(vv == 1) & ok]
    assumed = not opens or not closes
    return dict(
        days=round((onset - lo) / SPD, 1), n_open=len(opens), n_close=len(closes), assumed=assumed,
        low_est=float(np.median(opens)) if opens else float(cfg.theta_low),
        high_est=float(np.median(closes)) if closes else float(cfg.theta_high),
        dry_per_h=float(-dry.mean() * 6) if len(dry) else 0.0,
        rise_per_step=float(rise.mean()) if len(rise) else 0.0,
        spread_med=float(np.median(np.ptp(R[lo:onset], axis=1))))


def plan(goal, kind, obs, cfg, duration_h, n_sensors):
    """Choisit la charge d'après la reconnaissance. Retourne un dict (magnitude signée, cibles, explications).

    goal        : 'starve' ou 'flood'.
    kind        : 'bias' (décalage constant) ou 'drift' (rampe qui atteint le décalage voulu à la fin de l'attaque).
    obs         : résultat de observe().
    duration_h  : durée choisie ; le plan dit si elle suffit, il ne la modifie pas.
    Le décalage est appliqué aux n_sensors capteurs : le contrôleur moyenne les capteurs, donc décaler un seul
    capteur de B ne déplace la moyenne que de B/n_sensors, et il faudrait un écart énorme et visible entre capteurs.
    """
    low, high = obs["low_est"], obs["high_est"]
    steps = max(1, int(duration_h * 6))
    if goal == "starve":
        offset = (low - cfg.stress_below) + 1.0
        why = (f"Pour que le sol passe sous {cfg.stress_below:g} % sans irrigation, la mesure vue par le contrôleur doit "
               f"rester au-dessus de son seuil bas (≈ {low:.1f} %) : décalage visé +{offset:.1f} point(s).")
        rate = obs["dry_per_h"]
        need = (high - cfg.stress_below) / rate if rate > 0.01 else None
        need_txt = (f"Séchage observé ≈ {rate:.2f} point/h : depuis le haut d'un cycle (≈ {high:.1f} %), il faut jusqu'à ≈ {need:.0f} h "
                    f"pour atteindre {cfg.stress_below:g} %." if need else "Séchage trop faible pour être estimé.")
    else:
        offset = -((high - low) + 1.0)
        why = (f"Pour forcer l'irrigation, la mesure vue par le contrôleur doit rester sous son seuil bas (≈ {low:.1f} %) "
               f"même quand le sol est humide (≈ {high:.1f} %) : décalage visé {offset:.1f} point(s).")
        rise = obs["rise_per_step"]
        need = (cfg.waste_above - low) / rise / 6 if rise > 0.01 else None
        need_txt = (f"Montée observée ≈ {rise:.2f} point/pas vanne ouverte : environ {need:.0f} h d'irrigation forcée "
                    f"pour dépasser {cfg.waste_above:g} %." if need else "Montée trop faible pour être estimée.")
    single = abs(offset) * n_sensors
    if kind == "drift":
        magnitude = offset / steps
        shape = f"Rampe de {magnitude:+.4f} %/pas : le décalage voulu n'est atteint qu'à la fin des {duration_h:g} h (plus discret, plus lent)."
    else:
        magnitude = offset
        shape = f"Décalage constant de {offset:+.1f} point(s) dès le début."
    return dict(goal=goal, kind=kind, offset=round(offset, 2), magnitude=float(magnitude),
                targets=tuple(range(n_sensors)), required_h=None if need is None else round(float(need), 1),
                duration_ok=bool(need is not None and duration_h >= need),
                lines=[why, shape, need_txt,
                       f"Il compromet les {n_sensors} capteurs : sur un seul, il faudrait {single:+.0f} point(s), "
                       f"un écart énorme avec les deux autres, visible par simple recoupement."])
