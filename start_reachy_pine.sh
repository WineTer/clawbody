#!/bin/bash
# Reachy Pine 单实例启动脚本
# 确保只有一个 reachy-pine 进程在运行

cd /c/Users/Administrator/reachy-pine

echo "=== Reachy Pine 启动脚本 ==="
echo "检查现有进程..."

# 检查是否有现有进程
EXISTING_PIDS=$(wmic process where "commandline like '%reachy_mini_openclaw.main%'" get processid 2>/dev/null | grep -E "^[0-9]" | tr -d '\r')

if [ -n "$EXISTING_PIDS" ]; then
    echo "发现现有进程，正在终止..."
    for pid in $EXISTING_PIDS; do
        echo "  终止 PID: $pid"
        taskkill //F //PID $pid >/dev/null 2>&1
    done
    sleep 2
fi

# 再次检查
REMAINING=$(wmic process where "commandline like '%reachy_mini_openclaw.main%'" get processid 2>/dev/null | grep -E "^[0-9]" | wc -l)
if [ "$REMAINING" -gt 0 ]; then
    echo "错误: 无法终止现有进程"
    exit 1
fi

echo "启动 Reachy Pine..."
echo "访问: http://localhost:7861"
echo ""

# 启动单一实例
.venv/Scripts/python.exe -m reachy_mini_openclaw.main
