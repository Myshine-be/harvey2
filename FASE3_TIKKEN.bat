@echo off
cd /d "%~dp0"
title Harvey fase 3 - ticks lezen (alleen lezen)
python fase3\tikken.py 260 > fase3\tikken.log 2>&1
