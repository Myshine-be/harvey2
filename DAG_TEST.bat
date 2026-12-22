@echo off
cd /d "%~dp0"
title Harvey - test daghandelaar op alle markten
echo Harvey test zijn daghandelaar-keuzes op 20 markten met 4 jaar uurdata uit de kluis. Dit duurt 15 a 30 minuten.
echo Harvey zelf mag gewoon blijven draaien.
echo.
python research\dag_test_kluis.py
echo.
pause
