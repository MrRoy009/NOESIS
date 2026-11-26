@echo off
setlocal
cd /d "%~dp0"
title NOESIS Research Institute
if not "%OS%"=="Windows_NT" (
  echo NOESIS start.bat requires Windows 10 or later.
  pause
  exit /b 1
)
where py >nul 2>nul
if not errorlevel 1 (
  py -3.12 -c "import sys;sys.exit(0 if sys.version_info[:2] == (3,12) else 1)" >nul 2>nul
  if not errorlevel 1 (
    py -3.12 scripts\bootstrap.py %*
    goto :finished
  )
)
where python >nul 2>nul
if not errorlevel 1 (
  python -c "import sys;sys.exit(0 if sys.version_info[:2] == (3,12) else 1)" >nul 2>nul
  if not errorlevel 1 (
    python scripts\bootstrap.py %*
    goto :finished
  )
)
echo Python 3.12 is required. Attempting a per-user installation using Windows Package Manager.
echo This may display the installer's standard approval dialog. Windows security settings will not be changed.
where winget >nul 2>nul
if errorlevel 1 (
  echo Windows Package Manager is unavailable. Install Python 3.12 from https://www.python.org/downloads/windows/ then run start.bat again.
  pause
  exit /b 1
)
winget install --id Python.Python.3.12 --exact --source winget --scope user --accept-package-agreements --accept-source-agreements
if errorlevel 1 (
  echo Python installation failed. Review the installer message above, then run start.bat again.
  pause
  exit /b 1
)
if exist "%LocalAppData%\Programs\Python\Python312\python.exe" (
  "%LocalAppData%\Programs\Python\Python312\python.exe" scripts\bootstrap.py %*
  goto :finished
)
echo Python was installed. Close this window and double-click start.bat again to refresh your PATH.
pause
exit /b 0
:finished
if errorlevel 1 (
  echo NOESIS stopped with an error. See logs\bootstrap.log and the message above.
  if not "%NOESIS_NONINTERACTIVE%"=="1" pause
  exit /b 1
)
endlocal
