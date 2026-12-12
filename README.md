---
title: Simulateur FDIA - capteurs d'humidité
emoji: 💧
colorFrom: blue
colorTo: red
sdk: docker
app_port: 7860
pinned: false
---

# FDIA Simulator V2.2 (capteurs d'humidité du sol, mode sombre)

    python -m pip install -r requirements.txt
    python app.py              # puis http://127.0.0.1:5000
    python tests/test_smoke.py && python tests/test_v2.py && python tests/test_v3.py && python tests/test_v4.py

Le premier lancement entraîne les détecteurs (quelques secondes, ensuite mis en cache dans `.cache/`).
Détails : `RAPPORT_V2.md`, `RAPPORT_V2_1.md`, `RAPPORT_V2_2.md`, `AUDIT.md`.

Nouveautés V2.2 : objectif de l'attaquant (assécher / inonder) avec reconnaissance passive, carte « Parcours de
l'attaque » (jusqu'où elle est arrivée, pourquoi elle s'arrête, course contre le détecteur), maillons du
System Overview marqués pendant le rejeu.

Les scénarios disponibles sont `bias`, `drift`, `noise` et `replay`. `Assécher` / `Inonder` sont des objectifs
physiques possibles seulement pour `bias` et `drift` ; pour `noise` et `replay`, choisir « Manuel ». Le modèle est
une simulation synthétique pour l'étude et la démonstration, pas une reproduction certifiée d'une installation réelle.
