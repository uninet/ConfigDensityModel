#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SSH 强制部署入口：从 stdin 读取白名单 tar.gz 并调用 install_build。

部署用户的 authorized_keys 应绑定：
  command="/usr/bin/python3 /opt/valuemoto/deploy/forced_deploy.py --root /srv/valuemoto --nginx-dir /etc/valuemoto/nginx ...",restrict

客户端原始命令（SSH_ORIGINAL_COMMAND）只允许 `deploy`；其它命令一律拒绝。
"""
from __future__ import annotations

import argparse
import os
import shlex
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import install_build

DEFAULT_MAX_BYTES = 512 * 1024 * 1024


def parse_original(value: str):
    try:
        parts = shlex.split(value or "")
    except ValueError:
        return None
    return "deploy" if parts == ["deploy"] else None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Valuemoto SSH 强制部署入口（stdin 读取制品）")
    parser.add_argument("--root", required=True)
    parser.add_argument("--nginx-dir", required=True)
    parser.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_BYTES)
    remaining = parser.parse_known_args(argv)
    args, passthrough = remaining[0], remaining[1]

    if parse_original(os.environ.get("SSH_ORIGINAL_COMMAND", "")) is None:
        print("❌ 仅允许 `deploy` 强制命令", file=sys.stderr)
        return 2

    fd, tmp_name = tempfile.mkstemp(prefix="valuemoto-", suffix=".tar.gz")
    tmp_path = Path(tmp_name)
    try:
        total = 0
        with os.fdopen(fd, "wb") as out:
            while True:
                chunk = sys.stdin.buffer.read(1 << 20)
                if not chunk:
                    break
                out.write(chunk)
                total += len(chunk)
                if total > args.max_bytes:
                    print(f"❌ 制品超过字节上限（{total} > {args.max_bytes}），已中止", file=sys.stderr)
                    return 2
        if total == 0:
            print("❌ 收到空的制品流，拒绝部署", file=sys.stderr)
            return 2
        os.chmod(tmp_path, 0o600)
        return install_build.main(
            ["--artifact", str(tmp_path), "--root", args.root, "--nginx-dir", args.nginx_dir, *passthrough]
        )
    finally:
        try:
            tmp_path.unlink()
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main())
