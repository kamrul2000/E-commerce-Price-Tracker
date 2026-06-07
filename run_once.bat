@echo off
REM Single scrape run -- used as the Windows Task Scheduler entry point.
REM Logs are appended to data\scheduler.log
cd /d "%~dp0"
python main.py >> "%~dp0data\scheduler.log" 2>&1
