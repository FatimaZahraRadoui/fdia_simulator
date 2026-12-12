# Rapport V2

## Modifications
- Interface entièrement sombre (palette demandée) : formulaires, cartes, tableaux, badges, KPI, rejeu, journal.
- Graphes Matplotlib sombres + courbes saine / réelle du sol / mesure réelle des capteurs / entrée contrôleur, annotations « début attaque », « 1ère alarme », « fin attaque ».
- Rejeu : annotations sur le canvas, score du détecteur et seuil à l'instant affiché, vitesses x1/x2/x3.
- Section « Avant / pendant / après » (impact et détection calculés, impact non significatif signalé honnêtement).
- Statut de la mitigation (active / inactive / indisponible) ; explications pédagogiques repliables.
- CSV V2 : time, step, day, hour, attack_active, honest_sN, transmitted_sN, controller_input, soil_moisture, valve_state, detector_score, alarm, ref_*, mit_* et mitigation_active (si calculée).

## Bugs corrigés
- Décalage d'un jour : le formulaire donnait « jour 8 » (= pas 1152) mais l'affichage montrait « Jour 9 00:00 ». Convention unique : jour 0 = départ, identique aux graphes (axe en jours écoulés).

## Conservé
4 attaques, 4 détecteurs, entraînement, calibration des seuils, métriques, CSV, API JSON, mitigation expérimentale (RF/règles), cache.

## Tests exécutés
Compilation, `test_smoke.py`, `test_v2.py` (conversion temporelle, 4 attaques x 4 détecteurs, mitigation, physique non modifiée avant l'attaque, écart injecté, cohérence rejeu/série, colonnes CSV, rendu de la page) ; syntaxe du JavaScript vérifiée avec `node --check`. Pas de test dans un vrai navigateur.

## Limites
Simulation synthétique d'un seul champ ; mitigation expérimentale ; correspondances MITRE indicatives ; seuil calibré sur simulation ; rendu visuel non vérifié par capture d'écran.
