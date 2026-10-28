@echo off
cd /d "%~dp0"
title Harvey - SMC ANALYSIS GOLD + GOLD FX TRADER (demo)
echo Harvey start voor BEIDE groepen in EEN venster. MT5 moet open zijn, ingelogd op DEMO, Algo Trading AAN.
echo Laat dit venster open. Stoppen: Ctrl+C.
echo.
python copier.py harvey1 goldfx
echo.
pause
