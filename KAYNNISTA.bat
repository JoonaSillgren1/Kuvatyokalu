@echo off
setlocal
pushd "%~dp0"

if not exist ".venv\Scripts\pythonw.exe" goto :not_installed
start "" ".venv\Scripts\pythonw.exe" "kuvatyokalu.py"
popd
exit /b 0

:not_installed
echo The application has not been installed yet.
echo Run ASENNA.bat first.
pause
popd
exit /b 1
