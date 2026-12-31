#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按 __KEY__ 占位符渲染 Nginx 模板，拒绝未替换占位符。"""
import argparse
import re
import sys
from pathlib import Path


def validate_no_leftovers(text: str) -> None:
    leftovers = sorted(set(re.findall(r"__[A-Z][A-Z0-9_]*__", text)))
    if leftovers:
        raise SystemExit(f"❌ 模板存在未替换占位符：{leftovers}")


def render(template: Path, mapping: dict) -> str:
    text = Path(template).read_text(encoding="utf-8")
    for key, value in mapping.items():
        token = f"__{key}__"
        if token not in text:
            raise SystemExit(f"❌ 模板未使用占位符：{token}")
        text = text.replace(token, f"" if value is None else str(value))
    validate_no_leftovers(text)
    return text


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="渲染 Nginx 模板")
    ap.add_argument("--template", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--var", action="append", default=[])
    args = ap.parse_args(argv)
    mapping = {}
    for item in args.var:
        if "=" not in item:
            raise SystemExit(f"❌ --var 需为 KEY=VALUE：{item}")
        key, value = item.split("=", 1)
        mapping[key] = value
    text = render(Path(args.template), mapping)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
