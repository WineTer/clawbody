#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Smart ClawBody restart using port checking.

If port 7861 is in use, the application is still running.
This is more reliable than checking process names.
"""

import subprocess
import time
import socket
import sys
import io

# Fix Windows console encoding
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')


# ClawBody uses multiple ports
CLAWBODY_PORT = 7861  # Web panel ONLY (don't kill OpenClaw gateway on 18789)
CLAWBODY_DIR = r"C:\Users\Administrator\clawbody"


def is_port_in_use(port: int) -> bool:
    """Check if port is in use."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.settimeout(1)
            result = s.connect_ex(('127.0.0.1', port))
            return result == 0
        except:
            return False


def is_web_port_in_use() -> bool:
    """Check if web port is in use."""
    return is_port_in_use(CLAWBODY_PORT)


def get_pids_using_web_port() -> list[int]:
    """Get PIDs using the web port."""
    pids = set()
    try:
        result = subprocess.run(
            ['netstat', '-ano'],
            capture_output=True,
            text=True,
            timeout=10
        )

        for line in result.stdout.split('\n'):
            if f':{CLAWBODY_PORT}' in line and ('LISTENING' in line or 'ESTABLISHED' in line):
                parts = line.split()
                if len(parts) >= 5:
                    pid_str = parts[-1].strip()
                    if pid_str.isdigit():
                        pids.add(int(pid_str))
    except Exception as e:
        print(f"Error getting PIDs: {e}")

    return list(pids)


def stop_process(pid: int) -> bool:
    """Stop process by PID."""
    try:
        print(f"  Stopping PID {pid}...")
        subprocess.run(['taskkill', '/F', '/PID', str(pid)],
                      capture_output=True, timeout=10)
        return True
    except Exception as e:
        print(f"  ✗ Failed to stop: {e}")
        return False


def start_clawbody():
    """Start ClawBody in new window."""
    try:
        subprocess.Popen([
            'cmd', '/c',
            f'cd /d {CLAWBODY_DIR} && '
            f'start "ClawBody" cmd /k '
            f'title ClawBody && .venv\\Scripts\\python.exe -m reachy_mini_openclaw.main'
        ], shell=True)
        print("  ✓ Started ClawBody in new window")
        return True
    except Exception as e:
        print(f"  ✗ Failed to start: {e}")
        return False


def main():
    """Main restart logic using port checking."""
    print("=" * 50)
    print("ClawBody Smart Restart (Port-based)")
    print("=" * 50)
    print()

    # Check if web port is in use
    print(f"[1/4] Checking if web port {CLAWBODY_PORT} is in use...")

    in_use = is_web_port_in_use()

    if in_use:
        print(f"  [!] Port {CLAWBODY_PORT} is IN USE - application is running")

        # Get PIDs using web port
        pids = get_pids_using_web_port()
        if pids:
            print(f"[2/4] Found {len(pids)} process(es) using port {CLAWBODY_PORT}: {pids}")
            print(f"[3/4] Stopping existing instances...")

            for pid in pids:
                stop_process(pid)

            print("  [+] All instances stopped")
        else:
            print("  [?] Could not find PIDs using port")

        # Wait for port to be released
        print(f"[4/4] Waiting for port {CLAWBODY_PORT} to be released...")
        all_released = False
        for i in range(15):  # Wait up to 15 seconds
            time.sleep(1)
            if not is_web_port_in_use():
                print(f"  [+] Port released after {i+1}s")
                all_released = True
                break

        if not all_released:
            print(f"  [!] Port still in use after 15s")
    else:
        print(f"  [+] Port {CLAWBODY_PORT} is free")
        print(f"[2/4] No existing instance found")
        print(f"[3/4] Starting new instance...")

    # Start new instance
    print()
    print("Starting new ClawBody instance...")

    if start_clawbody():
        print()
        print("=" * 50)
        print("[+] Restart complete!")
        print(f"Web Control Panel: http://localhost:{CLAWBODY_PORT}")
        print("=" * 50)
        return 0
    else:
        print()
        print("[-] Failed to start ClawBody")
        return 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n\nRestart cancelled by user.")
        sys.exit(0)
