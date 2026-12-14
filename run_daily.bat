@echo off
rem Run once a day by Windows Task Scheduler: checks the watchlist, reads new calls, emails you.
cd /d "%~dp0"
if not exist logs mkdir logs
.venv\Scripts\python.exe -u tracker.py daily >> logs\daily.log 2>&1
