@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo First run requires Python 3.11 and an internet connection.
    py -3.11 -m venv .venv
    if errorlevel 1 goto failed
)
if not exist ".venv\guest-ready" (
    ".venv\Scripts\python.exe" -m pip install -r requirements-lock.txt
    if errorlevel 1 goto failed
    echo ready>".venv\guest-ready"
)
".venv\Scripts\python.exe" -m streamlit run guest_app.py --server.address 127.0.0.1 --server.port 8511
if errorlevel 1 goto failed
exit /b 0
:failed
echo Check Python 3.11, your internet connection and port 8511.
pause
exit /b 1
