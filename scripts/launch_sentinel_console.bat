@echo off
setlocal
title Sentinel Operations Console

rem Local single-user launch. This file does not train models.
rem For a private copy per browser, set SENTINEL_DEMO=1 and run:
rem   python -m sentinel.launch
rem Local testing on this machine only, loopback and a private copy:
rem   python -m sentinel.launch --local

rem Resolve project root from this script location: scripts\ -> project root
set "ROOT=%~dp0.."
pushd "%ROOT%" || (
  echo Could not open the Sentinel project folder.
  pause
  exit /b 1
)

set "PYTHON=%ROOT%\.venv\Scripts\python.exe"
set "APP=%ROOT%\dashboard\app.py"
set "DB=%ROOT%\data\processed\sentinel.db"

if not exist "%PYTHON%" (
  echo Missing virtual environment Python:
  echo   %PYTHON%
  echo Run setup from the README first: python -m venv .venv ^&^& pip install -r requirements.txt ^&^& pip install -e .
  pause
  exit /b 1
)

if not exist "%APP%" (
  echo Missing dashboard app:
  echo   %APP%
  pause
  exit /b 1
)

if not exist "%DB%" (
  echo.
  echo WARNING: No baseline database at data\processed\sentinel.db
  echo Generate, train, and build the queue before the console has full data:
  echo   python -m sentinel.data.generate --profile baseline
  echo   python -m sentinel.ml.train --profile baseline
  echo   python -m sentinel.risk.queue --profile baseline
  echo.
  pause
)

echo Starting Sentinel operations console...
echo Project: %CD%
echo Browser will open to the Streamlit app. Close this window to stop the server.
echo.
"%PYTHON%" -m streamlit run "%APP%" --server.headless false
set "EXITCODE=%ERRORLEVEL%"
if not "%EXITCODE%"=="0" (
  echo.
  echo Streamlit exited with code %EXITCODE%.
  pause
)
popd
exit /b %EXITCODE%
