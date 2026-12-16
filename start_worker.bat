@echo off
title Behind the Billions — PC Worker (Debug Logs)
cd /d "%~dp0"
echo Starting Behind the Billions PC Worker (visible debug window)...
echo Logs also saved to logs\worker.log. Press Ctrl+C to stop.
".venv\Scripts\python.exe" -u -m btb worker
echo.
echo Worker exited with code %ERRORLEVEL%.
pause
