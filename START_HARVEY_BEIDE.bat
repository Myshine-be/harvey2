@echo off
cd /d "%~dp0"
echo Harvey start voor BEIDE groepen (twee vensters). MT5 moet open zijn, ingelogd op DEMO, Algo Trading AAN.
start "Harvey 1 - SMC ANALYSIS GOLD" cmd /k python copier.py
timeout /t 5 /nobreak >nul
start "Harvey - GOLD FX TRADER" cmd /k python copier.py goldfx
echo Beide vensters gestart. Dit venster mag dicht.
timeout /t 10
