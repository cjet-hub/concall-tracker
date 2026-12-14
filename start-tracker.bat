@echo off
title Concall tracker
cd /d "%~dp0"

if not exist .venv\Scripts\python.exe (
  echo Setting up for the first time, this takes a few minutes...
  python -m venv .venv
  .venv\Scripts\python.exe -m pip install --quiet -r requirements.txt -r requirements-pipeline.txt
)

rem Shows the Analyse button. Only reachable from this computer.
set CONCALL_LOCAL=1
echo Keep this window open while you use the tracker. Close it to stop.
rem headless: otherwise Streamlit's first run stops to ask for an email address. We open the browser ourselves.
start "" /b cmd /c "timeout /t 6 /nobreak >nul & start "" http://localhost:8511"
.venv\Scripts\python.exe -m streamlit run viewer\app.py --server.address localhost --server.port 8511 --server.headless true
pause
