@echo off
setlocal
cd /d "%~dp0" || exit /b 1
docker info >nul 2>&1
if errorlevel 1 goto docker
docker compose config -q || goto falha
docker compose build prefect || goto falha
docker compose up -d --no-build || goto falha
echo Aguardando o primeiro treinamento e o portal...
for /L %%i in (1,1,80) do (
  curl.exe -fsS "http://127.0.0.1:15051/api/2.0/mlflow/registered-models/alias?name=docflux-documentos&alias=champion" >nul 2>&1 && curl.exe -fsS http://127.0.0.1:18512/_stcore/health >nul 2>&1 && goto pronto
  timeout /t 4 /nobreak >nul
)
goto falha
:pronto
docker compose ps
echo Portal em http://127.0.0.1:18512
echo Prefect em http://127.0.0.1:14221
echo MLflow em http://127.0.0.1:15051
start "" "http://127.0.0.1:18512"
goto fim
:docker
echo Abra o Docker Desktop com containers Linux e tente novamente.
goto fim
:falha
echo Falha ou tempo de espera esgotado. Confira os logs.
docker compose ps -a
docker compose logs --tail 20 fluxo mlflow
:fim
pause
