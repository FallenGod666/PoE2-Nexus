@echo off
setlocal
cd /d "%~dp0"

set "PYTHONW=..\.venv\Scripts\pythonw.exe"
set "PYTHON=..\.venv\Scripts\python.exe"

if exist "%PYTHONW%" (
    start "" "%PYTHONW%" "%~dp0run_hub.py" %*
    exit /b 0
)

if exist "%PYTHON%" (
    start "" "%PYTHON%" "%~dp0run_hub.py" %*
    exit /b 0
)

echo [ERRO] Ambiente virtual .venv nao encontrado em "%~dp0..\.venv\Scripts\".
echo Crie o venv na raiz do projeto PoE2-Bot antes de iniciar o PoE 2 Farm Hub.
pause
exit /b 1
