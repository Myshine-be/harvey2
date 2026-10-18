@echo off
cd /d "%~dp0"
title Harvey 2.0 - Telegram-groep exporteren
echo Benodigde pakketten installeren (eenmalig)...
python -m pip install --quiet telethon
echo.
echo Bij de eerste keer vraagt Telegram je telefoonnummer (bv. +32470123456) en een code uit je Telegram-app.
echo.
python tg_export.py "SMC ANALYSIS GOLD"
echo.
pause
