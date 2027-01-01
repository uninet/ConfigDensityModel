#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""安全解包制品 tar.gz：只允许普通文件与目录，拒绝路径穿越与链接/设备文件。"""
import argparse
import sys
import tarfile
from pathlib import Path


def clean_name(name: str) -> str:
    while name.startswith("./"):
        name = name[2:]
    return name


DEFAULT_MAX_TOTAL_BYTES = 2 * 1024 * 1024 * 1024
DEFAULT_MAX_FILES = 10000


def extract(
    archive,
    dest: Path,
    *,
    max_total_bytes: int = DEFAULT_MAX_TOTAL_BYTES,
    max_files: int = DEFAULT_MAX_FILES,
) -> None:
    dest = Path(dest).resolve()
    seen = set()
    with tarfile.open(archive, "r:gz") as tf:
        members = tf.getmembers()
        file_count = 0
        total_bytes = 0
        for m in members:
            if not (m.isdir() or m.isfile()):
                raise SystemExit(f"❌ 制品包含非普通文件：{m.name}")
            name = clean_name(m.name)
            if not name:
                continue
            if name.startswith("._") or "/._" in name:
                raise SystemExit(f"❌ 禁止 AppleDouble 元数据成员：{m.name}")
            if name.startswith("/") or "\\" in name:
                raise SystemExit(f"❌ 制品路径非法：{m.name}")
            if any(part in ("", ".", "..") for part in name.split("/")):
                raise SystemExit(f"❌ 制品路径穿越：{m.name}")
            target = (dest / name).resolve()
            if target != dest and dest not in target.parents:
                raise SystemExit(f"❌ 制品路径越界：{m.name}")
            if name in seen:
                raise SystemExit(f"❌ 制品存在重复条目：{m.name}")
            seen.add(name)
            if m.isfile():
                if m.size < 0:
                    raise SystemExit(f"❌ 成员大小非法：{m.name}")
                file_count += 1
                total_bytes += m.size
                if file_count > max_files:
                    raise SystemExit(f"❌ 制品文件数超过上限（{max_files}）")
                if total_bytes > max_total_bytes:
                    raise SystemExit(f"❌ 制品解压总大小超过上限（{max_total_bytes} 字节）")
        dest.mkdir(parents=True, exist_ok=True)
        for m in members:
            name = clean_name(m.name)
            if not name:
                continue
            target = dest / name
            if m.isdir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            src = tf.extractfile(m)
            if src is None:
                raise SystemExit(f"❌ 无法读取成员：{m.name}")
            written = 0
            try:
                with open(target, "wb") as out:
                    for chunk in iter(lambda: src.read(1 << 20), b""):
                        written += len(chunk)
                        if written > m.size or written > max_total_bytes:
                            raise SystemExit(f"❌ 成员实际写入超过允许大小：{m.name}")
                        out.write(chunk)
                if written != m.size:
                    raise SystemExit(
                        f"❌ 成员实际大小与声明不一致：{m.name}（{written} ≠ {m.size}）"
                    )
            except BaseException:
                target.unlink(missing_ok=True)
                raise
            target.chmod(0o644)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="安全解包制品 tar.gz")
    ap.add_argument("archive")
    ap.add_argument("dest")
    ap.add_argument("--max-total-bytes", type=int, default=DEFAULT_MAX_TOTAL_BYTES)
    ap.add_argument("--max-files", type=int, default=DEFAULT_MAX_FILES)
    args = ap.parse_args(argv)
    dest = Path(args.dest)
    extract(args.archive, dest, max_total_bytes=args.max_total_bytes, max_files=args.max_files)
    print(f"✅ 已安全解包：{args.archive} → {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
