@echo off
setlocal
if exist "%~dp0.venv\Scripts\pythonw.exe" (
  start "" "%~dp0.venv\Scripts\pythonw.exe" -I -B "%~dp0configure.py"
) else (
  py -3.13 -I -B "%~dp0configure.py"
)
if errorlevel 1 (
  echo Check Python 3.13 and run Install.cmd first.
  pause
  exit /b 1
)
exit /b 0
