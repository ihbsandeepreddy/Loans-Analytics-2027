@echo off
REM Same app, with a console window that shows messages. Use it if Start Lekha.cmd shows
REM nothing. Close this window to stop the app.
cd /d "%~dp0"
title Lekha - close this window to stop the app
"python\python.exe" -m lekha desktop --window %*
if errorlevel 1 pause
