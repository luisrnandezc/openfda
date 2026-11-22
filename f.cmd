@echo off
python "%~dp0tools\check_flights.py" %*
exit /b %errorlevel%
