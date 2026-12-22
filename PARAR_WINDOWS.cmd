@echo off
setlocal
cd /d "%~dp0" || exit /b 1
docker compose stop
pause
