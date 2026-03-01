#!/usr/bin/env python
"""Single instance ClawBody launcher.

Ensures only ONE instance of ClawBody can run at a time.
Uses a PID file to detect existing instances.
"""

import os
import sys
import time
import subprocess
import psutil
import fcntl


PID_FILE = os.path.expanduser("~/.clawbody.pid")


def get_existing_pid():
    """Get PID from PID file if process is still running."""
    if not os.path.exists(PID_FILE):
        return None

    try:
        with open(PID_FILE, 'r') as f:
            pid = int(f.read().strip())

        # Check if process is still running
        try:
            process = psutil.Process(pid)
            if process.name().lower() in ('python.exe', 'python'):
                # Check if it's actually clawbody
                cmdline = ' '.join(process.cmdline())
                if 'reachy_mini_openclaw' in cmdline:
                    return pid
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

        # Process not running, clean up stale PID file
        try:
            os.unlink(PID_FILE)
        except:
            pass
        return None

    except Exception:
        return None


def write_pid(pid):
    """Write PID to file with file lock."""
    try:
        # Open with exclusive creation
        fd = os.open(PID_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            os.write(fd, f"{pid}\n".encode())
            return True
        except IOError:
            # File is locked by another process
            return False
        finally:
            os.close(fd)
    except Exception:
        return False


def stop_existing_process(pid):
    """Stop existing ClawBody process."""
    try:
        print(f"Stopping existing ClawBody instance (PID: {pid})...")
        process = psutil.Process(pid)
        process.terminate()

        # Wait up to 5 seconds for graceful shutdown
        try:
            process.wait(timeout=5)
        except psutil.TimeoutExpired:
            print("  Force killing...")
            process.kill()

        print("  ✓ Stopped")
        return True
    except psutil.NoSuchProcess:
        print("  ✓ Process already stopped")
        return True
    except Exception as e:
        print(f"  ✗ Error stopping process: {e}")
        return False


def start_clawbody():
    """Start ClawBody in new window."""
    try:
        subprocess.Popen([
            'cmd', '/c',
            f'cd /d C:\\Users\\Administrator\\clawbody && '
            f'start "ClawBody" cmd /k '
            f'title ClawBody && .venv\\Scripts\\python.exe -m reachy_mini_openclaw.main'
        ], shell=True)

        print("✓ Started ClawBody in new window")
        return True
    except Exception as e:
        print(f"✗ Failed to start: {e}")
        return False


def main():
    """Main launcher logic."""
    print("=" * 50)
    print("ClawBody Single Instance Launcher")
    print("=" * 50)
    print()

    # Check for existing instance
    existing_pid = get_existing_pid()

    if existing_pid:
        print(f"⚠️  Found existing ClawBody instance (PID: {existing_pid})")
        print()
        response = input("Stop it and start new? (Y/n): ").strip().lower()

        if response == 'y' or response == 'yes':
            print()
            if stop_existing_process(existing_pid):
                time.sleep(2)
            else:
                print("\nFailed to stop existing instance. Aborting.")
                return 1
        else:
            print("\nUsing existing instance. Aborting.")
            print(f"Process ID: {existing_pid}")
            return 0

    # Write our PID
    current_pid = os.getpid()
    if not write_pid(current_pid):
        print("\n✗ Failed to lock PID file. Another instance may be starting.")
        return 1

    # Start new instance
    print()
    print("Starting new ClawBody instance...")

    if start_clawbody():
        print()
        print("=" * 50)
        print("ClawBody started successfully!")
        print("Process ID:", current_pid)
        print("Web Control Panel: http://localhost:7861")
        print("=" * 50)
        print()
        print("Press Ctrl+C in this window to clean up PID file and exit.")
        print()

        try:
            input("Press Enter to exit launcher (ClawBody will continue running)...")
        finally:
            # Clean up PID file on exit
            try:
                os.unlink(PID_FILE)
            except:
                pass

        return 0
    else:
        print("\n✗ Failed to start ClawBody")
        # Clean up PID file
        try:
            os.unlink(PID_FILE)
        except:
            pass
        return 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n\nLauncher stopped by user.")

        # Clean up PID file
        try:
            os.unlink(PID_FILE)
        except:
            pass

        sys.exit(0)
