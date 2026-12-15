@echo off
setlocal
cd /d "%~dp0"
if not exist "%~dp0runtime\python.exe" (
  echo Extract the whole PDF Tag Lab ZIP first, then open this launcher again.
  pause
  exit /b 1
)
"%~dp0runtime\python.exe" -X utf8 "%~dp0pilot.py"
if errorlevel 1 (
  echo The pilot could not start. Keep this window open to see the error.
  pause
)
