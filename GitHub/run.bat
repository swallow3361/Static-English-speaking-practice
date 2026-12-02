@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo   EchoRead - starting local server...
echo   Open http://127.0.0.1:8000 after the server is ready.
echo.
python -u server.py
if errorlevel 1 (
  echo.
  echo Server stopped with an error. Check the message above.
  pause
)
