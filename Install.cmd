@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if exist ".venv" (
  echo Existing .venv found. Check the folder before reinstalling.
  pause
  exit /b 1
)
py -3.13 -I -B -m venv ".venv" || goto failed
".venv\Scripts\python.exe" -I -B -m pip install --only-binary=:all: -r requirements.txt || goto failed
".venv\Scripts\python.exe" -I -B -c "import tkinter,PIL,pypdf" || goto failed
call "%~dp0Configure.cmd"
exit /b %errorlevel%
:failed
echo Setup incomplete. Check Python 3.13, Tk, and the package index.
pause
exit /b 1
