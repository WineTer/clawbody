@echo off
REM ClawBody 单实例启动脚本
REM 确保只有一个 clawbody 进程在运行

cd /d C:\Users\Administrator\clawbody

echo === ClawBody 启动脚本 ===
echo 检查现有进程...

REM 使用 PowerShell 查找并终止现有进程
powershell -Command "$pids = Get-WmiObject Win32_Process | Where-Object { $_.CommandLine -like '*reachy_mini_openclaw.main*' } | Select-Object -ExpandProperty ProcessId; if ($pids) { Write-Host '发现现有进程，正在终止...'; foreach ($pid in $pids) { Write-Host \"  终止 PID: $pid\"; Stop-Process -Id $pid -Force -ErrorAction SilentlyContinue }; Start-Sleep -Seconds 2 }"

echo.
echo 启动 ClawBody...
echo 访问: http://localhost:7861
echo.

REM 启动单一实例
.venv\Scripts\python.exe -m reachy_mini_openclaw.main

pause
