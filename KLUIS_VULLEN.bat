@echo off
cd /d "%~dp0"
title Harvey Datakluis - eerste vulling
echo Harvey vult zijn Datakluis: koersen van 36 markten (M5, H1, D1 sinds 2010), kosten en swaps,
echo rentes van 8 centrale banken, posities van de grote spelers (COT) en de nieuwskalender.
echo Dit kan een uur duren. Harvey mag gewoon blijven draaien. MT5 moet open zijn.
echo.
python kluis.py
echo.
pause
