# Guide technique et guide d'utilisation — Simulateur FDIA

**Projet de cybersécurité — Sujet n°17 : Intégrité des capteurs agricoles (sol, humidité)**  
**Modèle IA principal : Random Forest | Attaque : injection de fausses données | Cas simulé : irrigation erronée**

## 1. Objet du projet

Cette application met en œuvre le **Sujet n°17** : elle simule une **attaque par injection de fausses données** (*False Data Injection Attack*, FDIA) contre des capteurs d'humidité du sol dans un système d'irrigation intelligente. Le cas d'étude principal est une attaque de type **biais constant coordonné** sur des capteurs d'humidité du sol, visant à provoquer une sur-irrigation.

Le simulateur ne pilote aucun équipement réel. Il produit un environnement synthétique, contrôlé et reproductible, adapté à l'étude de la chaîne complète :

```text
Sol → capteurs → transmission → contrôleur → vanne → sol
                    ↑
               attaquant FDIA

mesures + état de la vanne + temps → détecteur IA → alarme → mitigation
```

## 2. Cas d'étude retenu

### Attaque principale à présenter

**FDIA par biais négatif constant et coordonné sur les trois capteurs, avec l'objectif “Inonder”.**

L'attaquant falsifie les valeurs transmises de telle manière que le contrôleur croit que le sol est trop sec. Celui-ci ouvre ou maintient ouverte la vanne d'irrigation. Le résultat attendu est une augmentation de l'eau consommée et une possible sur-humidité du sol.

Formulation académique :

> Une attaque FDIA est injectée sur le canal capteurs–contrôleur. Un biais négatif coordonné est appliqué aux trois mesures d'humidité afin d'induire une erreur de décision du contrôleur et une sur-irrigation.

Les scénarios `drift`, `noise` et `replay` sont disponibles pour comparer la robustesse des détecteurs, mais ne doivent pas remplacer ce cas d'étude principal dans la présentation.

## 3. Installation et lancement

### Prérequis

- Python 3.12 ou 3.13 recommandé ;
- `numpy`, `scikit-learn`, `matplotlib` et `Flask`.

### Installation

Depuis le dossier du projet, installer les dépendances :

```powershell
python -m pip install -r requirements.txt
```

Lancer ensuite l'application :

```powershell
python app.py
```

Ouvrir ensuite `http://127.0.0.1:5000` dans le navigateur. Le premier lancement peut être plus long, car les détecteurs sont entraînés puis sauvegardés dans le cache `.cache/`.

## 4. Modèle du système physique simulé

Le système représente un champ unique avec trois capteurs et une vanne d'irrigation.

| Élément | Fonction dans le modèle |
|---|---|
| Sol | Humidité réelle `theta`, comprise entre 0 % et la saturation. |
| Évapotranspiration | Fait diminuer l'humidité selon l'heure et une météo aléatoire. |
| Pluie | Peut augmenter ponctuellement l'humidité du sol. |
| Capteurs | Mesurent l'humidité avec bruit, offset et défauts naturels occasionnels. |
| Contrôleur | Utilise la moyenne des mesures reçues. Il ouvre la vanne sous le seuil bas et la ferme au seuil haut. |
| Vanne | Apporte de l'eau au sol lorsque son état est ouvert. |

Un pas de simulation correspond à **10 minutes**. La durée totale d'un scénario est de 20 jours simulés. Le contrôleur applique une hystérésis : il ouvre sous `theta_low` et ferme à partir de `theta_high`, ce qui évite des ouvertures/fermetures permanentes autour d'un seul seuil.

## 5. Attaques disponibles

Toutes les attaques modifient la valeur **transmise** au contrôleur, jamais directement l'humidité réelle du sol.

| Type | Principe | Unité de l'intensité | Usage recommandé |
|---|---|---|---|
| `bias` | Ajoute un décalage constant à chaque mesure ciblée. | % d'humidité | Cas principal ; impact physique clair. |
| `drift` | Ajoute une dérive qui augmente à chaque pas. | % par pas de 10 min | Étude d'une attaque progressive/furtive. |
| `noise` | Ajoute un bruit aléatoire. | écart-type en % | Étude d'instabilité et de robustesse. |
| `replay` | Rejoue des mesures historiques avec un retard. | pas de retard | Étude de données plausibles mais obsolètes. |

### Objectifs physiques

Deux objectifs assistés sont proposés :

- **Assécher** : le contrôleur reçoit des valeurs trop hautes et n'irrigue pas alors que le sol devient sec ;
- **Inonder** : le contrôleur reçoit des valeurs trop basses et irrigue excessivement.

Ces objectifs existent uniquement pour `bias` et `drift`, car ils nécessitent un décalage signé et contrôlable. Pour `noise` ou `replay`, sélectionner **Manuel**.

En mode objectif, l'attaquant observe d'abord un flux sain, estime les seuils du contrôleur à partir des changements de vanne, puis choisit automatiquement le sens, l'amplitude et les trois capteurs ciblés. Il ne lit pas directement les paramètres internes du contrôleur dans cette phase de reconnaissance.

## 6. Architecture logicielle

| Fichier / module | Responsabilité |
|---|---|
| `app.py` | Application Flask, formulaire web, validation, cache, API et export CSV. |
| `fdia_sim/config.py` | Paramètres du terrain, capteurs, irrigation et seuils. |
| `fdia_sim/environment.py` | Simulation en boucle fermée : sol, capteurs, vanne, contrôleur et mitigation. |
| `fdia_sim/attacks.py` | Définition et injection des quatre morphologies d'attaque. |
| `fdia_sim/attacker.py` | Reconnaissance passive et planification des objectifs Assécher/Inonder. |
| `fdia_sim/features.py` | Extraction causale des caractéristiques pour l'IA. |
| `fdia_sim/detectors.py` | Entraînement, score et alarmes des détecteurs. |
| `fdia_sim/pipeline.py` | Entraînement, calibration et exécution des scénarios. |
| `fdia_sim/metrics.py` | Métriques de détection et d'impact physique. |
| `fdia_sim/report.py` | Chronologie, parcours d'attaque, récit d'incident et rapport Markdown. |
| `fdia_sim/plots.py` | Graphiques de la simulation. |
| `templates/index.html` | Interface utilisateur et rejeu animé. |

### Déroulement interne d'un scénario

1. Génération d'une météo, du bruit des capteurs, des offsets et défauts naturels à partir d'une graine aléatoire.
2. Exécution d'un **run sain** de référence.
3. Création du plan d'attaque puis exécution du **run attaqué** avec les mêmes conditions météo.
4. Extraction des caractéristiques à partir des valeurs reçues par le contrôleur.
5. Calcul du score et des alarmes par le détecteur sélectionné.
6. Si possible, exécution d'un troisième run avec mitigation.
7. Comparaison sain / attaqué / mitigé, calcul des métriques, graphiques et rapport d'incident.

L'utilisation de la même météo et de la même graine dans les trois runs rend la comparaison équitable : la différence observée provient de l'attaque et non d'un changement aléatoire de conditions.

## 7. Détection par IA

Quatre détecteurs sont disponibles :

| Détecteur | Nature | Rôle |
|---|---|---|
| Random Forest (`rf`) | Supervisé | Détecteur principal ; estime une probabilité d'attaque. |
| Régression logistique (`lr`) | Supervisé | Référence simple et interprétable. |
| Isolation Forest (`if`) | Non supervisé | Apprend le comportement normal et cherche des anomalies. |
| Règles (`rule`) | Non IA | Baseline à base de plages, variations et cohérence capteurs. |

Les données d'entraînement sont générées par simulation. Les seuils d'alerte sont calibrés sur un jeu de validation pour viser un taux de faux positifs faible. Pour les modèles à score, une alarme est levée lorsque la moyenne des derniers scores dépasse le seuil.

### Caractéristiques utilisées

Le détecteur ne reçoit pas directement le type d'attaque. Il observe notamment :

- la moyenne des mesures reçues ;
- l'évolution de cette moyenne ;
- l'écart entre les capteurs ;
- l'écart maximal à la moyenne ;
- l'heure sous forme cyclique ;
- l'état de la vanne ;
- des statistiques sur une fenêtre courte `W` et une fenêtre longue ;
- un indice de cohérence physique entre variation d'humidité, heure et état de la vanne.

## 8. Mitigation

La mitigation est disponible avec le **Random Forest** et les **règles**. Lorsqu'une alarme est active, le contrôleur peut délaisser temporairement les données potentiellement falsifiées et utiliser une estimation basée sur le comportement physique récent du système.

Cette fonction est expérimentale. Elle ne garantit pas une amélioration pour toute attaque ; le résultat doit toujours être comparé au scénario sans mitigation. Cette limite doit être citée dans le rapport et pendant la présentation.

## 9. Guide d'utilisation de l'interface

### Paramètres du formulaire

| Champ | Signification |
|---|---|
| Type d'attaque | `bias`, `drift`, `noise` ou `replay`. |
| Objectif de l'attaquant | Manuel, Assécher ou Inonder ; les deux derniers sont réservés à `bias`/`drift`. |
| Intensité | Niveau prédéfini L1 à L4. |
| Magnitude | Valeur manuelle qui remplace le niveau prédéfini. |
| Capteurs ciblés | Un, deux ou les trois capteurs ; `auto` respecte l'option coordonnée. |
| Direction | Signe de l'effet pour `bias` et `drift`. |
| Début et durée | Instant de début et durée de l'attaque ; le début est entre les jours 3 et 14. |
| Détecteur | Méthode de détection sélectionnée. |
| Fenêtre W | Nombre de pas de 10 minutes utilisés pour les caractéristiques temporelles. |
| Entraînement | `rapide` pour la démonstration, `standard` pour une évaluation plus stable. |
| Mitigation | Active la réponse automatisée si elle est compatible avec le détecteur. |
| Graine | Rend le scénario reproductible. |

### Démonstration recommandée

Pour une démonstration orale claire, utiliser :

```text
Type d'attaque : bias
Objectif : Inonder
Détecteur : Random Forest
Début : jour 8
Durée : 36 heures
Mitigation : activée
Graine : 2
```

Étapes à montrer :

1. Lancer la simulation.
2. Lire le résumé et vérifier que l'attaque a bien été injectée.
3. Montrer dans le rejeu la différence entre la mesure réelle, la lecture honnête et la valeur transmise.
4. Montrer que la vanne se comporte différemment du run sain.
5. Montrer la première alarme, son délai et le score du détecteur.
6. Comparer les litres d'eau, la sur-humidité et le scénario avec mitigation.
7. Télécharger le CSV ou le rapport d'incident si le professeur demande les données.

## 10. Lecture des résultats

### Métriques de détection

| Indicateur | Interprétation |
|---|---|
| TP / FP / TN / FN | Vrais et faux positifs, vrais et faux négatifs. |
| Accuracy | Part globale de décisions correctes ; à interpréter avec prudence si l'attaque est rare. |
| Precision | Parmi les alertes, proportion correspondant réellement à une attaque. |
| Recall | Parmi les instants attaqués, proportion détectée. |
| F1-score | Compromis entre precision et recall. |
| FPR | Proportion de données saines qui déclenchent une fausse alerte. |
| T_det | Délai entre le début de l'attaque et la première alarme. |

### Métriques physiques

| Indicateur | Interprétation |
|---|---|
| Eau totale | Volume consommé par la vanne durant le scénario. |
| Delta d'eau | Différence de volume par rapport au run sain. |
| Stress hydrique | Nombre d'heures où l'humidité réelle est sous le seuil de stress. |
| Sur-humidité | Nombre d'heures où l'humidité réelle est au-dessus du seuil de gaspillage. |
| Erreur d'humidité | Écart moyen entre trajectoire attaquée et trajectoire saine. |

Une bonne évaluation ne se limite pas à un F1 élevé : une détection utile doit aussi arriver assez tôt pour empêcher ou réduire l'impact physique.

## 11. API REST

### Endpoints

| Méthode | URL | Usage |
|---|---|---|
| GET | `/api/health` | Vérifie que le service fonctionne. |
| GET | `/api/config` | Retourne les attaques, détecteurs, paramètres et valeurs par défaut. |
| POST | `/api/simulate` | Exécute un scénario et retourne les métriques et séries. |
| POST | `/api/export` | Génère le CSV d'un scénario. |

### Exemple de requête

```json
POST /api/simulate
{
  "kind": "bias",
  "goal": "flood",
  "onset_day": 8,
  "duration_h": 36,
  "detector": "rf",
  "mitigation": true,
  "seed": 2,
  "W": "12",
  "quality": "fast"
}
```

La réponse contient entre autres les métriques de détection, l'impact d'irrigation, la description de l'attaque, le rapport d'incident et des séries temporelles simplifiées. Une requête invalide renvoie une erreur HTTP 400 avec l'explication.

## 12. Export et livrables générés

- **CSV** : état à chaque pas de 10 minutes ; mesures honnêtes et transmises, humidité du sol, vanne, score, alarme, référence saine et données mitigées si disponibles ;
- **Rapport Markdown** : récit de l'incident, chronologie, impact et recommandations ;
- **Interface web** : graphiques, comparaison des runs et rejeu pas à pas.

## 13. Tests et contrôle qualité

Les scripts de test sont dans `tests/` :

```powershell
python tests/test_smoke.py
python tests/test_v2.py
python tests/test_v3.py
python tests/test_v4.py
```

Ils couvrent notamment la validation des entrées, les routes API, les quatre attaques, les détecteurs, les exportations, la cohérence du rejeu, les objectifs physiques et la mitigation.

## 14. Limites à déclarer

- Les données, la météo et les attaques sont synthétiques ;
- le modèle représente un champ, trois capteurs et une vanne, pas une ferme complète ;
- les détecteurs sont entraînés sur les scénarios simulés et non validés sur un jeu de données terrain ;
- la mitigation est expérimentale et n'est pas efficace pour toutes les attaques ;
- les correspondances MITRE ATT&CK for ICS présentées dans l'interface sont indicatives ;
- l'accès de l'attaquant au canal capteurs–contrôleur est une hypothèse du modèle, non une intrusion réseau simulée.

## 15. Phrase de conclusion pour la présentation

> Ce projet démontre une chaîne de cybersécurité complète dans l'IoT agricole : simulation d'un procédé physique, injection d'une FDIA précise, détection par IA, mitigation et mesure de l'impact opérationnel. Le cas principal est une attaque par biais coordonné qui force la sur-irrigation en falsifiant les mesures d'humidité transmises au contrôleur.
