#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SSH 强制回滚入口。

部署用户的 authorized_keys 应绑定独立 key：
  command="/usr/bin/python3 /opt/valuemoto/deploy/forced_rollback.py --root /srv/valuemoto --nginx-dir /etc/valuemoto/nginx",restrict

客户端原始命令（SSH_ORIGINAL_COMMAND）只允许：
  rollback            → 回滚到服务器 previous 记录的 build
  rollback <build_id> → 回滚到指定历史 build（build_id 白名单字符）
可选环境变量 VM_SMOKE_URL 由 authorized_keys 的 environment= 提供，用于回滚后 smoke。
"""
from __future__ import annotations

import argparse
import os
import re
import shlex
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import rollback  # noqa: E402

BUILD_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def parse_original(value: str):
    try:
        parts = shlex.split(value or "")
    except ValueError:
        return None
    if not parts or parts[0] != "rollback":
        return None
    if len(parts) == 1:
        return ""
    if len(parts) == 2 and BUILD_ID_RE.match(parts[1]):
        return parts[1]
    return None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Valuemoto SSH 强制回滚入口")
    parser.add_argument("--root", required=True)
    parser.add_argument("--nginx-dir", required=True)
    args, passthrough = parser.parse_known_args(argv)

    build_id = parse_original(os.environ.get("SSH_ORIGINAL_COMMAND", ""))
    if build_id is None:
        print("❌ 仅允许 `rollback [build_id]` 强制命令", file=sys.stderr)
        return 2

    call = ["--root", args.root, "--nginx-dir", args.nginx_dir]
    if build_id:
        call += ["--build-id", build_id]
    smoke_url = os.environ.get("VM_SMOKE_URL", "")
    if smoke_url:
        call += ["--smoke-url", smoke_url]
    return rollback.main([*call, *passthrough])


if __name__ == "__main__":
    sys.exit(main())
