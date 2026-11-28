@echo off
title Traduction FFXI
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo.
  echo  Python n'est pas installe sur ce PC.
  echo  Installez-le depuis https://www.python.org/downloads/
  echo  en cochant "Add python.exe to PATH", puis relancez ce fichier.
  echo.
  pause
  exit /b 1
)
echo Demarrage de l'interface de traduction...
echo Laissez cette fenetre ouverte. Fermez-la pour arreter l'interface.
python -I outils\interface.py
if errorlevel 1 pause
