#!/bin/bash
# Mac / Linux : double-cliquez (ou clic droit > Ouvrir). Installe une fois puis lance le simulateur.
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  echo "Première installation, quelques minutes..."
  python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt
fi
(sleep 4; open http://127.0.0.1:5000/accueil 2>/dev/null || xdg-open http://127.0.0.1:5000/accueil) &
.venv/bin/python app.py
