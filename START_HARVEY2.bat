@echo off
cd /d "%~dp0"
title Harvey 2 - GOLD FX TRADER (demo 0,02 lot)
echo Harvey 2 start. De TWEEDE MT5 moet open zijn, ingelogd op het EUR 5.000-demo-account, met Algo Trading AAN.
echo Laat dit venster open. Stoppen: Ctrl+C.
echo.
python copier.py goldfx
pause
