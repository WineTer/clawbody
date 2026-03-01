@echo off
echo Starting ClawBody...
cd /d C:\Users\Administrator\clawbody
start "" cmd /k ".venv\Scripts\python.exe -m reachy_mini_openclaw.main"
echo ClawBody started in new window.
timeout /t 3
