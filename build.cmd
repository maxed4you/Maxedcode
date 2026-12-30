@echo off
rem One click on Windows: builds maxedcode into the build folder (on macOS and Linux: build.command)
chcp 65001 >nul
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% installer\build.py
set "CODE=%errorlevel%"
if not "%CODE%"=="0" echo The build did not finish. It needs Python 3.10+ (python.org) and Node.js (nodejs.org).
pause
exit /b %CODE%
