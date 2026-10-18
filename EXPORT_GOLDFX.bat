@echo off
cd /d "%~dp0"
title Harvey - export GOLD FX TRADER (kopieerbot blijft draaien)
python tg_export_groep.py "GOLD FX TRADER" goldfx
pause
