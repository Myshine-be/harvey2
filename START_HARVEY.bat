@echo off
cd /d "%~dp0"
title Harvey - forward test van alle strategieen (demo)
echo Harvey start de forward test: alle strategieen live op forex, goud, zilver, olie en indexen. Geen orders.
echo MT5 moet open zijn en ingelogd. Laat dit venster open. Stoppen: Ctrl+C.
echo.
python copier.py schaduw
echo.
pause
