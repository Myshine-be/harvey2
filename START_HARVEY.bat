@echo off
cd /d "%~dp0"
title Harvey - daghandelaar (demo)
echo Harvey de DAGHANDELAAR: elk uur scant hij forex, goud, zilver, olie en indexen en opent de beste daytrades met SL en TP.
echo Om 21:00 gaat alles dicht en krijg je het dagrapport op Telegram. MT5 moet open zijn. Laat dit venster open. Stoppen: Ctrl+C.
echo.
python copier.py schaduw
echo.
pause
