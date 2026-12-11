@echo off
REM Opens Lekhaparikska in your browser. Close this window to stop the app.
cd /d "%~dp0"
title Lekha - close this window to stop the app
"python\python.exe" -m lekha desktop %*
if errorlevel 1 pause
