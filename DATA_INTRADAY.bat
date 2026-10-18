@echo off
cd /d "%~dp0"
title Harvey 2.0 - 5-minutendata ophalen
echo 5-minutendata ophalen uit MT5 (MT5 open en verbonden). Dit kan 5-10 minuten duren...
python fetch_intraday.py > data_m5_log.txt 2>&1
type data_m5_log.txt
echo.
pause
