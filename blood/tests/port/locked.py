#!/usr/bin/env python3
"""Serialize one build or test command across local Cortex worktrees."""
import fcntl
import subprocess
import sys


def locked(command, **kwargs):
    with open('/tmp/cortex-blood-port-build.lock', 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return subprocess.run(command, **kwargs)


if __name__ == '__main__':
    sys.exit(locked(sys.argv[1:]).returncode)
