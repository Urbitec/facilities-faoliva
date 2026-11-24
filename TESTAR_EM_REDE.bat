@echo off
chcp 65001 >nul
title Chamados F A Oliva - TESTE NA REDE
cd /d "%~dp0"

echo ==========================================================
echo   Chamados F A Oliva - TESTE NA REDE (outros PCs acessam o seu)
echo ==========================================================

where py >nul 2>nul && (set PY=py) || (set PY=python)
%PY% --version >nul 2>nul || (
  echo.
  echo Python nao encontrado. Instale em https://www.python.org/downloads/
  echo marcando "Add python.exe to PATH" e rode este arquivo de novo.
  pause & exit /b 1
)

if not exist venv (
  echo Criando ambiente Python ^(so na primeira vez^)...
  %PY% -m venv venv || (pause & exit /b 1)
)
echo Instalando dependencias...
venv\Scripts\python -m pip install -q --disable-pip-version-check -r requirements.txt || (pause & exit /b 1)

set AUTH_MODE=dev
set DATABASE_URL=sqlite:///./teste_local.db
set COOKIE_SECURE=false
set UPLOAD_DIR=uploads_teste
set BASE_URL=http://localhost:8040

for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /c:"IPv4"') do for /f "tokens=*" %%b in ("%%a") do set MEUIP=%%b
echo.
echo ----------------------------------------------------------
echo   Nos outros computadores, abra:  http://%MEUIP%:8040
echo   Se o Windows perguntar sobre o Firewall, clique em PERMITIR
echo   (rede privada). Este computador precisa ficar ligado.
echo ----------------------------------------------------------
echo.
echo Abrindo http://localhost:8040  (feche esta janela para parar)
echo Para comecar do zero, apague o arquivo teste_local.db
echo.
start "" http://localhost:8040
venv\Scripts\python -m uvicorn app.main:app --host 0.0.0.0 --port 8040
pause
