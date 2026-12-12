@echo off
rem Double-cliquez sur ce fichier : il installe ce qu'il faut (une seule fois) puis lance le simulateur.
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo Python est introuvable. Installez-le depuis python.org en cochant "Add Python to PATH", puis relancez.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo Premiere installation, cela peut prendre quelques minutes...
  python -m venv .venv
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)
rem Ouvre la page d'accueil dans le navigateur apres 4 secondes
start "" cmd /c "timeout /t 4 >nul & start http://127.0.0.1:5000/accueil"
echo Simulateur en cours. Fermez cette fenetre pour l'arreter.
".venv\Scripts\python.exe" app.py
pause
