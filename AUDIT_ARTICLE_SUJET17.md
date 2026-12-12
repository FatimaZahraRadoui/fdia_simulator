# Audit de l'article — Sujet n°17

**Article audité :** `RADOUI_FatimaZahra_sujet17_article.pdf` (13 pages)  
**Sujet officiel :** *Intégrité des capteurs agricoles (sol, humidité)*  
**Modèle IA demandé :** Random Forest  
**Attaque demandée :** injection de fausses données  
**Cas à simuler :** falsification de mesures déclenchant une irrigation erronée.

## Verdict

L'article est **conforme au Sujet 17 et suffisamment solide pour accompagner le simulateur**. Il est particulièrement complet pour un livrable de revue : problème précis, méthodologie de recherche, diagramme PRISMA, taxonomies, tableau comparatif, datasets, métriques, discussion, limites et références sont présents.

Le simulateur est cohérent avec le scénario décrit. Avant l'envoi final, il faut surtout ajouter ou préparer une courte note de liaison entre l'article et l'implémentation réelle, afin de ne pas présenter comme déjà implémentés les facteurs qui restent des hypothèses de recherche.

## 1. Conformité à la consigne du professeur

| Élément demandé | Présence dans l'article | Verdict |
|---|---|---|
| Sujet précis du domaine | Capteurs agricoles d'humidité du sol et irrigation intelligente (titre, sections I–II). | Conforme |
| Attaque précise | FDIA / injection de fausses mesures, avec bias, drift, noise, replay et injection coordonnée (section IV, tableau V). | Conforme |
| Modèle IA imposé | Random Forest au centre du titre, de la revue et du protocole expérimental (sections II, V, VIII). | Conforme |
| Étude bibliographique | 77 travaux retenus, stratégie de recherche, critères et flux PRISMA (section III). | Conforme |
| Taxonomie des menaces | CIA, vecteurs, scénarios et impacts (section IV). | Conforme |
| Taxonomie de l'IA | ML classique, deep learning, approches avancées, déploiement et XAI (section V). | Conforme |
| Comparaison des études | Tableaux VI à VIII et synthèse quantitative (section VI). | Conforme |
| Datasets et métriques | Datasets, protocoles, accuracy, precision, recall, F1, FPR et `T_det` (section VII). | Conforme |
| Discussion, limites, perspectives | Sections VIII et IX. | Conforme |
| Conclusion et références | Section X et 86 références. | Conforme |

## 2. Cohérence avec le simulateur

| Affirmation de l'article | État dans l'application | Observation |
|---|---|---|
| Falsification de mesures d'humidité | Oui | Les valeurs transmises sont modifiées entre les capteurs et le contrôleur ; l'humidité physique n'est pas falsifiée directement. |
| Irrigation erronée | Oui | La vanne peut ouvrir ou fermer à tort ; le simulateur calcule eau, stress hydrique et sur-humidité. |
| Random Forest principal | Oui | `rf` est le détecteur principal ; la page affiche aussi l'importance des variables. |
| Baselines | Oui | Régression logistique, Isolation Forest et règles sont disponibles pour comparaison. |
| Bias, drift, noise, replay | Oui | Les quatre morphologies sont implémentées et testées. |
| Attaque coordonnée multi-capteurs | Oui | Les trois capteurs peuvent être ciblés avec des gains légèrement différents. |
| Caractéristiques temporelles et inter-capteurs | Oui | Moyenne, différences, fenêtres, pente, écart inter-capteurs et cohérence physique sont extraits. |
| Métriques demandées | Oui | Accuracy, precision, recall, F1, FPR, délai de détection et impact eau/sol sont calculés. |
| Visualisation des résultats | Oui | Rejeu, timeline, comparaison sain/attaqué/mitigé, export CSV et rapport d'incident. |
| Mitigation | Oui, expérimentale | Disponible avec Random Forest ou règles ; son efficacité doit être mesurée, jamais supposée. |

## 3. Écarts ou points à formuler prudemment

Ces points ne rendent pas le projet non conforme. Ils doivent simplement être présentés honnêtement.

1. **Protocole chronologique complet.** Le tableau X de l'article propose un découpage chronologique train/validation/test. L'application actuelle entraîne et calibre les détecteurs sur des scénarios synthétiques distincts, puis exécute un scénario de démonstration. Elle ne fournit pas encore un banc expérimental complet avec un test final chronologique indépendant.

2. **Furtivité `κ` et `ρ`.** L'article propose des contraintes de furtivité et quatre hypothèses de recherche (H1–H4). Le simulateur expose des niveaux et amplitudes de `bias`/`drift`, mais pas de paramètres explicites `κ` et `ρ`. Ne pas annoncer que H1–H4 sont validées ; elles restent des hypothèses ou pistes d'évaluation.

3. **Vecteur d'accès.** L'article présente les points A1, A2 et A3. L'application suppose déjà que l'attaquant a accès à la liaison capteurs → contrôleur. Elle ne simule pas une compromission radio, MQTT, LoRaWAN ou firmware.

4. **Données synthétiques.** L'application est un simulateur de recherche. Elle ne remplace pas une validation avec un jeu de données terrain ou un test-bed physique. Cette limite est déjà cohérente avec la discussion de l'article.

5. **Article en anglais.** Il n'y a pas de texte français à corriger dans le PDF : l'article est rédigé en anglais et son niveau est globalement bon. Une correction ligne à ligne nécessiterait le fichier source Word ou LaTeX, afin d'éviter une modification risquée d'un PDF final.

## 4. Ajustement recommandé avant l'envoi

Ajouter, soit à la fin de l'article, soit comme une page séparée après l'article, la note suivante :

> **Lien avec la réalisation.** Le simulateur compagnon implémente un système d'irrigation synthétique en boucle fermée avec trois capteurs d'humidité. Il injecte des attaques `bias`, `drift`, `noise` et `replay` sur les mesures transmises au contrôleur, avec possibilité d'attaque coordonnée. Le Random Forest est le détecteur principal ; les règles, la régression logistique et l'Isolation Forest servent de baselines. Les résultats rapportent accuracy, precision, recall, F1, FPR, délai de détection et impact physique (eau, stress hydrique, sur-humidité). Les paramètres explicites de furtivité `κ` et `ρ`, ainsi qu'une validation sur données de terrain, restent des travaux futurs.

Cette note rend l'article et l'application parfaitement cohérents, sans modifier les conclusions de la revue.

## 5. Scénario officiel à présenter

Pour respecter exactement le sujet 17, présenter ce cas principal :

```text
Attaque : FDIA par biais négatif constant et coordonné
Cible : les trois capteurs d'humidité du sol
Emplacement : liaison capteurs → contrôleur
Effet : les mesures paraissent trop faibles ; le contrôleur irrigue à tort
Conséquence : sur-irrigation, eau gaspillée et sur-humidité possible
Détection : Random Forest
Réponse : mitigation expérimentale fondée sur une estimation physique
```

Dans le formulaire : `bias` → `Inonder` → `Random Forest` → mitigation activée → début jour 8 → durée 36 h → graine 2.

## 6. Checklist d'envoi

- [x] Article de revue sur le sujet 17 ;
- [x] Simulateur fonctionnel avec API et interface ;
- [x] Guide technique et d'utilisation PDF ;
- [x] Tests du simulateur exécutés ;
- [ ] Ajouter la note de liaison ci-dessus à l'article ou au dossier de livraison ;
- [ ] Joindre au moins deux captures : scénario sain et scénario FDIA `bias`/`Inonder` ;
- [ ] Joindre un export CSV ou le rapport d'incident généré ;
- [ ] Vérifier que le professeur accepte l'usage déclaré d'outils IA dans la section « Declarations » ;
- [ ] Fournir, si demandé, le journal de sélection et le script de recherche mentionnés dans l'article.

## 7. Conclusion de l'audit

Le projet peut être envoyé après la préparation des éléments de preuve de démonstration et de la note de liaison. L'attaque principale, le Random Forest et le cas d'irrigation erronée correspondent exactement au Sujet 17. Les scénarios additionnels ne diminuent pas cette conformité : ils renforcent la comparaison, à condition de présenter clairement `bias` coordonné / `Inonder` comme le cas principal.
