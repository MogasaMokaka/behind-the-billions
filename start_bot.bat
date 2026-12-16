@echo off
title Behind the Billions — Telegram Bot
cd /d "%~dp0"
echo Starting Behind the Billions Telegram Bot...
echo Press Ctrl+C to stop.
".venv\Scripts\python.exe" -u -m btb bot
echo.
echo Bot exited with code %ERRORLEVEL%.
pause
