# Rapport V2.2

## Ajouté
- **Attaquant à objectif** (`fdia_sim/attacker.py`) : en mode « Assécher » ou « Inonder », l'attaquant écoute d'abord la
  liaison (mesures transmises + ordres de la vanne, jusqu'à 6 jours avant l'attaque), estime les seuils du contrôleur,
  la vitesse de séchage et l'écart normal entre capteurs, puis choisit lui-même le décalage, la direction et les capteurs
  (les 3, car la moyenne dilue une attaque sur un seul capteur). Types possibles : `bias`, `drift`.
  Le plan dit si la durée choisie suffit (ex. assécher demande environ 72 h) ; il ne la modifie pas.
- **Parcours de l'attaque** : étapes Accès au canal (hypothèse) → Injection → Contrôleur trompé → Décision modifiée →
  Impact physique, chacune atteinte seulement si un fait de la simulation le montre, avec l'heure. Dernier point atteint,
  raison de l'arrêt, course attaquant / détecteur (détection avant ou après la première décision erronée).
- **System Overview** : chaque maillon indique si l'attaque y est arrivée (et quand), maillon perturbé en rouge pendant
  le rejeu, cadre orange sur le dernier point atteint. Le rejeu démarre au début de l'attaque.
- **Vue de l'attaquant** : reconnaissance, plan, exécution, parcours, course, visibilité.
- API : champ `goal` (`manual`, `starve`, `flood`) ; `incident.path` et `incident.attacker` dans `/api/simulate`.

## Corrigé
- « Mitigation activée » apparaissait comme une réponse au jour 2 (avant l'attaque) : c'était une fausse alarme. Elle est
  maintenant classée « Fausse alarme » ; « Réponse » ne vaut que pendant l'attaque.
- Les étapes « Interception » et « Injection » étaient toujours cochées ; l'injection est maintenant vérifiée sur les données.
- Mitigation désactivée affichée « échec » : maintenant « non activée ».
- Magnitude affichée avec 6 décimales (-9.38333) : arrondie.
- Sévérité « Modérée » sans impact : une note explique qu'elle vient seulement de l'absence de détection.

## Tests exécutés
test_smoke, test_v2, test_v3 et test_v4 (reconnaissance à ±1,5 point des seuils réels, indépendance vis-à-vis de l'attaque,
plans assécher / inonder, rampe, cohérence du parcours avec les séries, événements, validation, routes, libellés) : tous OK.
Page vérifiée dans Chromium (captures, aucune erreur JavaScript).

## Limites
- L'accès au canal est une hypothèse, pas simulé (pas de réseau, de latence ni de protocole).
- Un seul champ, une seule vanne, humidité du sol seulement.
- L'attaquant ne voit pas le détecteur et ne s'adapte pas pendant l'attaque (pas de boucle de rétroaction).
- ΔV (eau vs run sain) est peu informatif : sur 20 jours l'eau totale suit l'évapotranspiration ; préférer stress et sol détrempé.
- Assécher échoue si la durée est inférieure au temps de séchage observé : le simulateur l'affiche au lieu de le cacher.
- Mitigation toujours expérimentale.
