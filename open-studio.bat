@echo off
title SlideLab
cd /d "%~dp0"
python studio.py --open %*
pause
