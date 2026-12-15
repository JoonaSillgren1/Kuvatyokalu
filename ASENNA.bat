@echo off
setlocal
title WebP Image Tool - Setup
pushd "%~dp0"

echo Checking Python installation...
where py >nul 2>nul
if errorlevel 1 goto :no_python

echo Creating the application environment...
py -3 -m venv .venv
if errorlevel 1 goto :install_error

echo Installing image support...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto :install_error
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :install_error

echo.
echo Installation completed successfully.
echo Start the application with KAYNNISTA.bat.
echo.
pause
popd
exit /b 0

:no_python
echo.
echo Python was not found on this computer.
echo Install Python 3 from: https://www.python.org/downloads/windows/
echo Select "Add python.exe to PATH" during installation.
echo Then run ASENNA.bat again.
echo.
pause
popd
exit /b 1

:install_error
echo.
echo Installation failed.
echo Check the messages above and your internet connection, then try again.
echo.
pause
popd
exit /b 1
