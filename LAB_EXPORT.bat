@echo off
cd /d "%~dp0"
title Harvey Lab - gegevens exporteren (alleen lezen)
python lab\uitvoering.py export 250 > lab\export.log 2>&1
