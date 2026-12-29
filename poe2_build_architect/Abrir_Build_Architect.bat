@echo off
setlocal
cd /d "%~dp0"

set "PYTHONW=..\.venv\Scripts\pythonw.exe"
set "PYTHON=..\.venv\Scripts\python.exe"

if exist "%PYTHONW%" (
    start "" "%PYTHONW%" "%~dp0run_architect.py" %*
    exit /b 0
)

if exist "%PYTHON%" (
    start "" "%PYTHON%" "%~dp0run_architect.py" %*
    exit /b 0
)

where pythonw.exe >nul 2>&1
if %errorlevel%==0 (
    start "" pythonw.exe "%~dp0run_architect.py" %*
    exit /b 0
)

where python.exe >nul 2>&1
if %errorlevel%==0 (
    start "" python.exe "%~dp0run_architect.py" %*
    exit /b 0
)

echo [ERRO] Python / .venv nao encontrado em "%~dp0..\.venv\Scripts\".
echo Crie o ambiente virtual .venv na raiz do projeto PoE2-Bot antes de iniciar o PoE 2 Build Architect.
pause
exit /b 1
