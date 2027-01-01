@echo off
cd /d "%~dp0"
title Harvey - handboek testen met de kluis (ook zilver)
echo Test alle strategieen uit het handboek op goud, zilver, EURUSD en GBPUSD. Plaatst geen orders.
echo.
python research\handboek.py kluis\harvey.db handboek_uit > handboek_uitslag.txt 2>&1
type handboek_uitslag.txt
echo.
pause
