@echo off
cd /d "%~dp0"
py -3.12 -X utf8 pinch_pico.py
if errorlevel 1 pause
