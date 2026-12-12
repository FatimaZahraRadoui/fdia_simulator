# Audit de la v1.0 et corrections (v1.1)

## Performance
| Constat | Correction |
|---|---|
| Un seul verrou global : pendant l'entraînement toute l'app (même /api/health) était bloquée | Un verrou par configuration (W, qualité) |
| Entraînement refait à chaque redémarrage | Cache disque `.cache/` (versionné par version de l'app et de scikit-learn) + préchauffage en arrière-plan au démarrage |
| Même scénario recalculé pour « Simuler » puis « CSV » | Cache LRU de 12 résultats |
| Lissage des alarmes en boucle Python, règle de seuil ligne par ligne | Versions vectorisées NumPy |
| `pyplot` global partagé entre threads (non thread-safe) | Objets `Figure` indépendants |

## Fiabilité / exactitude
- Formulaire : graine min. 1 alors que la validation acceptait 0 : alignés (0 à 10^9). Les `nan` sont refusés.
- Mitigation demandée avec LR/IF ignorée sans le dire : l'interface l'indique maintenant.
- API : le champ `hour` contenait des pas, pas des heures : `step` et `hour` séparés.
- `/api/health` renvoie version et nombre de modèles chargés.

## Présentation
- Rapport d'incident daté, sévérité, chaîne d'attaque/défense, recommandations.
- Rejeu animé : valeur réelle vs valeur transmise par capteur, vanne, alarme, journal.
- Interface en français, graphes en français.

## Limites connues (à citer dans le mémoire)
- Simulation synthétique, un seul champ ; pas de données réelles.
- Mitigation expérimentale (efficace surtout sur biais coordonné soutenu).
- Les correspondances MITRE ATT&CK for ICS sont indicatives.
- Seuil de détection calibré sur FPR 1 % de simulations ; non validé sur terrain.
