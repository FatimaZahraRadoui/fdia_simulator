# Mettre le projet en ligne (Hugging Face Spaces, gratuit)

Résultat : UN lien à donner au professeur. Il ouvre la page (article, guide), clique sur « Simuler »,
et le vrai simulateur s'ouvre dans une fenêtre. Rien à installer.

## Étapes
1. Créer un compte sur https://huggingface.co (gratuit).
2. New > Space. Nom au choix (ex. `fdia-simulateur`), SDK **Docker** > **Blank**, visibilité **Public**.
3. Envoyer le CONTENU de ce dossier à la racine du Space (pas le dossier lui-même ; le `Dockerfile`
   doit être à la racine). Deux méthodes :

   A) Par le site (la plus simple) : dans le Space, Files > Add file > Upload files, puis glisser tout le
      contenu du dossier. Le site gère seul les fichiers binaires (PDF, modèle .pkl).
      Vérifier ensuite dans l'onglet Files que ces fichiers sont bien présents :
        site/article.pdf, site/guide.pdf, site/index.html, Dockerfile et .cache/ (dossier caché :
        s'il manque, l'envoyer à part ou voir B).

   B) Par git : Hugging Face REFUSE un push qui contient des fichiers binaires (PDF, .pkl) non suivis par
      LFS/Xet ("Your push was rejected because it contains binary files"). Le fichier `.gitattributes`
      fourni règle cela, mais il faut installer git-lfs AVANT le premier `git add` :
        git lfs install
        git clone https://huggingface.co/spaces/VOTRE-COMPTE/fdia-simulateur
        (copier tout le contenu du dossier dedans, y compris .cache et .gitattributes)
        git add -A && git commit -m "simulateur" && git push

   Sans `.cache/`, l'application se ré-entraîne seule au démarrage : ça marche, mais le premier
   démarrage est plus long.
4. L'onglet « Logs » du Space montre la construction (quelques minutes). Quand c'est « Running »,
   le lien est : https://VOTRE-COMPTE-fdia-simulateur.hf.space
5. Ouvrir ce lien : la page d'accueil s'affiche ; cliquer sur « Simuler ».

## Avant la démonstration
- Un Space gratuit s'endort après un moment sans visite : le premier chargement peut prendre ~1 minute.
  Ouvrez le lien et cliquez sur « Simuler » quelques minutes avant de le présenter.
- Si « Lire l'article » ou « Consulter le guide » ne s'ouvre pas : la page affiche en rouge « Fichier
  introuvable sur le serveur » sous le bouton concerné = le PDF n'a pas été envoyé au Space (voir étape 3).
- Remplacer `site/guide.pdf` par le nouveau guide de réalisation (export PDF du document).

## Si la page est hébergée ailleurs (GitHub Pages, site de l'école)
Dans `site/index.html`, renseigner l'adresse du Space :
    const SIMULATOR_URL = "https://VOTRE-COMPTE-fdia-simulateur.hf.space";

## Plan B (sans internet)
Installer Python, puis double-clic sur `lancer.bat` (Windows) ou `lancer.command` (Mac).
