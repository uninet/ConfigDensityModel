#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""持 fcntl.flock 排他锁并 exec 后续命令（兼容无 flock 的 macOS 本地环境）。"""
import fcntl
import os
import sys


def main() -> int:
    if len(sys.argv) < 4 or sys.argv[2] != "--":
        print("用法：with_lock.py <lockfile> -- <cmd> [args...]", file=sys.stderr)
        return 2
    lock_path = sys.argv[1]
    parent = os.path.dirname(os.path.abspath(lock_path))
    os.makedirs(parent, exist_ok=True)
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o644)
    fcntl.flock(fd, fcntl.LOCK_EX)
    os.set_inheritable(fd, True)
    os.environ["VM_LOCK_FD"] = str(fd)
    os.execvp(sys.argv[3], sys.argv[3:])
    return 1


if __name__ == "__main__":
    sys.exit(main())
