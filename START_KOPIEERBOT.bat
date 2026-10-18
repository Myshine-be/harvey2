@echo off
cd /d "%~dp0"
title Harvey 2.0 - KOPIEERBOT (demo) - venster open laten
echo Harvey kopieerbot start. MT5 moet open zijn, ingelogd op DEMO, met Algo Trading AAN.
echo Laat dit venster open en de pc aan. Stoppen: Ctrl+C.
echo.
python copier.py
echo.
pause
