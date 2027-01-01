@echo off
cd /d "%~dp0"
title Harvey Lab - onderzoek en papertrading (geen orders)
echo Harvey Lab scant de markt, oefent met virtueel geld en schrijft elke avond een rapport in lab\rapporten.
echo Dit programma kan GEEN orders versturen. MetaTrader 5 moet open zijn. Laat dit venster open. Stoppen: Ctrl+C.
echo.
python lab\harvey_lab.py
echo.
pause
