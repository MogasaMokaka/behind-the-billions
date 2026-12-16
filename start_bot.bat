@echo off
title Behind the Billions — Emergency Polling Bot Fallback
cd /d "%~dp0"
echo Starting emergency local polling fallback (deletes webhook first)...
echo Use start_worker.bat for the normal 24/7 Cloud Worker PC runner.
".venv\Scripts\python.exe" -u -m btb bot --polling
echo.
echo Bot exited with code %ERRORLEVEL%.
pause
