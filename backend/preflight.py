"""Pre-flight cleanup — runs before FastAPI boots to ensure a clean environment."""

import logging
import os
import signal
import subprocess
import time
from pathlib import Path

logger = logging.getLogger("CassetteAI.preflight")

TARGET_PORT = 8000
KILL_TIMEOUT = 2


def _kill_port_zombies() -> None:
    """Find and kill any processes occupying our target port."""
    try:
        result = subprocess.run(
            ["lsof", "-ti", f":{TARGET_PORT}"],
            capture_output=True, text=True, timeout=5,
        )
        pids = [int(p) for p in result.stdout.strip().split("\n") if p.strip()]
    except Exception:
        return

    if not pids:
        return

    my_pid = os.getpid()
    pids = [p for p in pids if p != my_pid]
    if not pids:
        return

    logger.warning(f"Preflight: found {len(pids)} zombie process(es) on port {TARGET_PORT}: {pids}")

    # Polite SIGTERM first
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass

    # Wait for them to die
    alive = list(pids)
    deadline = time.monotonic() + KILL_TIMEOUT
    while time.monotonic() < deadline:
        alive = []
        for pid in pids:
            try:
                os.kill(pid, 0)  # probe — doesn't actually send a signal
                alive.append(pid)
            except ProcessLookupError:
                pass
        if not alive:
            logger.info("Preflight: zombies terminated gracefully.")
            return
        time.sleep(0.2)

    # Force kill survivors
    for pid in alive:
        try:
            os.kill(pid, signal.SIGKILL)
            logger.warning(f"Preflight: force-killed PID {pid}")
        except ProcessLookupError:
            pass


def _clean_semaphores() -> None:
    """Remove leaked POSIX semaphores from /dev/shm on Linux."""
    shm = Path("/dev/shm")
    if not shm.exists():
        return

    uid = os.getuid()
    cleaned = 0
    for sem in shm.glob("sem.*"):
        try:
            # Only remove semaphores owned by our user
            if sem.stat().st_uid == uid:
                sem.unlink()
                cleaned += 1
        except (PermissionError, FileNotFoundError):
            pass

    if cleaned:
        logger.info(f"Preflight: removed {cleaned} leaked semaphore(s) from /dev/shm")


def perform_cleanup() -> None:
    """Run all pre-flight checks. Safe to call multiple times."""
    _kill_port_zombies()
    _clean_semaphores()
