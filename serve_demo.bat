@echo off
chcp 65001 > nul
set PYTHONUTF8=1
cd /d "%~dp0"
set "PY="
where py > nul 2> nul
if %errorlevel%==0 set "PY=py -3"
if not defined PY (where python > nul 2> nul && set "PY=python")
if not defined PY (
  echo [X] Python not found. Please install Python 3 and try again.
  pause
  exit /b 1
)
%PY% "%~dp0serve_demo.py"
echo.
echo Server stopped.
pause
