@echo off
REM Double-click to open the Lekhaparikska dashboards in your browser.
REM Uses python.exe directly, so it works where lekha.exe is blocked (Smart App Control).
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m lekha ui %*
) else (
  py -m lekha ui %*
)
if errorlevel 1 pause
