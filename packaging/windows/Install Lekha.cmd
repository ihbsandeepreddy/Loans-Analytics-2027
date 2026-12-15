@echo off
REM Copies the app to your user profile and puts a "Lekha" shortcut on the desktop.
REM No administrator rights are needed. Your engagements are kept elsewhere
REM (%USERPROFILE%\Lekha\engagements) and are not touched by installing or updating.
setlocal
set "SRC=%~dp0."
set "DEST=%LOCALAPPDATA%\Programs\Lekha"

if not exist "%SRC%\python\python.exe" (
  echo Extract the whole zip first, then run this file from the extracted folder.
  pause
  exit /b 1
)
if /i "%~dp0"=="%DEST%\" goto :check

echo Installing to %DEST% ...
echo If the app is open, close its window first.
robocopy "%SRC%" "%DEST%" /MIR /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 (
  echo Copying failed. Close the app and try again.
  pause
  exit /b 1
)

:check
echo Checking that Windows allows every part of the app ...
for /l %%i in (1,1,6) do (
  "%DEST%\python\python.exe" "%DEST%\app\selfcheck.py" && goto :shortcut
)
echo.
echo Windows is blocking part of the app. Run this file again in a few minutes.
pause
exit /b 1

:shortcut
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([IO.Path]::Combine([Environment]::GetFolderPath('Desktop'),'Lekha.lnk')); $s.TargetPath=$env:DEST+'\python\python.exe'; $s.Arguments='-m lekha desktop'; $s.WorkingDirectory=$env:DEST; $s.IconLocation=$env:DEST+'\app\desktop\dist\lekha.ico'; $s.WindowStyle=7; $s.Save()"
if errorlevel 1 (
  echo Could not create the desktop shortcut. Start the app with "%DEST%\Start Lekha.cmd".
) else (
  echo Done. Start the app with the "Lekha" shortcut on your desktop.
  echo It runs in a minimised window; close that window to stop the app.
)
pause
