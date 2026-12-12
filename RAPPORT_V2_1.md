# Rapport V2.1

## Ajouté
- Scenario Configuration : capteurs ciblés (S1, S2, S3, paires, tous, ou auto), direction (+/-) pour biais et dérive, début, durée, amplitude.
- System Overview : Physical Environment → Sensors → Data Transmission → Control Unit → Irrigation, valeurs à l'instant du curseur.
- Par capteur : Real Measurement (humidité du sol), Sensor Reading (mesure du capteur), Transmitted Value, écart injecté ; Controller Input dans le nœud Control Unit.
- Décision selon la mesure honnête vs selon la mesure transmise (zones de seuil du contrôleur), distinguée de la vanne réellement commandée.
- Trois colonnes comparables (même graine, même météo) : Normal / Compromised / Mitigated.
- Indice d'intégrité inter-capteurs (écart à la médiane, offset appris le jour 1, seuil 4 sigma) : identifie les capteurs suspects, distinct du détecteur ML.
- 5 verdicts séparés : injection réussie, contrôleur trompé, décision modifiée, impact physique, détection.
- Rapport d'incident téléchargeable (.md) et chronologie enrichie.

## Limites
- Pas de pompe séparée, de réseau, de latence ni de protocole : la transmission est le point d'injection.
- Une seule variable physique (humidité du sol), un seul champ.
- L'indice inter-capteurs voit mal une attaque qui décale tous les capteurs ensemble (seul l'écart de gain subsiste).
- Mitigation expérimentale (RF et règles).
- Les « décisions » affichées appliquent les seuils sans l'état d'hystérésis.
- Aucun test dans un vrai navigateur.

## Tests exécutés
test_smoke, test_v2, test_v3 (normal sans scénario et faux positifs, 1 / 2 / 3 capteurs, direction, divergence réel/transmis, verdicts, indice d'intégrité, rapport, routes) : tous OK ; `node --check` OK sur le JavaScript.
