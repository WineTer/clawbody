#!/usr/bin/env python
"""Smart ClawBody restart script.

Ensures only one instance is running by:
1. Checking for existing clawbody processes
2. Gracefully stopping them
3. Starting a single new instance
"""

import subprocess
import time
import sys


def find_clawbody_processes():
    """Find all clawbody processes."""
    try:
        result = subprocess.run(
            ['wmic', 'process', 'where', "commandline like '%reachy_mini_openclaw%'",
            'get', 'processid'],
            capture_output=True,
            text=True,
            timeout=10
        )

        pids = []
        for line in result.stdout.strip().split('\n'):
            if line.strip().isdigit():
                pids.append(int(line.strip()))

        return pids
    except Exception as e:
        print(f"Error finding processes: {e}")
        return []


def stop_process(pid):
    """Stop a process by PID."""
    try:
        result = subprocess.run(
            ['taskkill', '/F', '/PID', str(pid)],
            capture_output=True,
            timeout=5
        )
        return result.returncode == 0
    except Exception:
        return False


def start_clawbody():
    """Start new clawbody instance."""
    try:
        subprocess.Popen(
            ['cmd', '/c',
             'cd /d C:\\Users\\Administrator\\clawbody && '
             'start "ClawBody" cmd /k '
             'title ClawBody && '
             '.venv\\Scripts\\python.exe -m reachy_mini_openclaw.main'],
            shell=True
        )
        return True
    except Exception as e:
        print(f"Error starting ClawBody: {e}")
        return False


def main():
    """Main restart logic."""
    print("=" * 50)
    print("ClawBody Smart Restart")
    print("=" * 50)
    print()

    # Step 1: Find existing processes
    print("[1/4] Finding existing ClawBody processes...")
    pids = find_clawbody_processes()

    if pids:
        print(f"Found {len(pids)} running instance(s): {pids}")
        print()
        print("[2/4] Stopping existing instances...")
        for pid in pids:
            if stop_process(pid):
                print(f"  ✓ Stopped process {pid}")
            else:
                print(f"  ✗ Failed to stop process {pid} (may have already stopped)")
        print()
        print("[3/4] Waiting for clean shutdown...")
        time.sleep(3)
    else:
        print("No existing instances found.")
        print()

    # Step 2: Start new instance
    print("[4/4] Starting new instance...")
    if start_clawbody():
        print("  ✓ Started new ClawBody instance")
    else:
        print("  ✗ Failed to start ClawBody")
        return 1

    print()
    print("=" * 50)
    print("Restart complete!")
    print("Only ONE instance should be running.")
    print("=" * 50)
    print()
    print("Web Control Panel: http://localhost:7861")
    print()

    return 0


if __name__ == "__main__":
    sys.exit(main())
