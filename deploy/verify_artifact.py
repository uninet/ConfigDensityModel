#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""白名单制品校验：只依赖标准库，CI 与生产部署机共用。"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

REQUIRED_TOP = (
    "build-info.json",
    "manifest.sha256",
    "nginx/redirects.map.conf",
    "nginx/redirects-server.conf",
    "nginx/security-headers.conf",
    "nginx/hsts.conf",
    "site/index.html",
    "site/404.html",
    "site/sitemap.xml",
    "site/robots.txt",
)
REQUIRED_BUILD_INFO = (
    "build_id", "release_id", "model_version", "baseline_version",
    "data_snapshot_version", "release_model_commit", "deploy_commit",
    "built_at", "builder_version", "files",
)
FORBIDDEN_SUFFIXES = (".map", ".pem", ".key", ".p12", ".pfx")
FORBIDDEN_COMPONENTS = (".git", ".env", "node_modules", "__pycache__")
MANIFEST_LINE = re.compile(r"^([0-9a-f]{64})  (.+)$")
BUILD_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_rel(rel: str) -> bool:
    if not rel or rel.startswith("/") or "\\" in rel:
        return False
    return all(part not in ("", ".", "..") for part in rel.split("/"))


def walk(root: Path):
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


def verify(artifact: Path) -> list:
    errors = []
    if artifact.is_dir():
        actual_files = set(walk(artifact))
    else:
        return [f"制品目录不存在：{artifact}"]
    for req in REQUIRED_TOP:
        if req not in actual_files:
            errors.append(f"缺少必需文件：{req}")
    for rel in sorted(actual_files):
        if not safe_rel(rel):
            errors.append(f"非法路径：{rel}")
        low = rel.lower()
        if any(low.endswith(suffix) for suffix in FORBIDDEN_SUFFIXES) or any(
            part in FORBIDDEN_COMPONENTS for part in rel.split("/")
        ):
            errors.append(f"白名单外/禁止文件：{rel}")
        if low.endswith(".html"):
            allowed_html = rel.startswith("site/") and (
                rel == "site/index.html" or rel.endswith("/index.html") or rel == "site/404.html"
            )
            if not allowed_html:
                errors.append(f"未授权 HTML 路径：{rel}")

    listed = {}
    manifest_path = artifact / "manifest.sha256"
    if manifest_path.is_file():
        for lineno, line in enumerate(manifest_path.read_text(encoding="utf-8").splitlines(), 1):
            if not line:
                continue
            m = MANIFEST_LINE.match(line)
            if not m:
                errors.append(f"manifest.sha256:{lineno} 格式非法")
                continue
            digest, rel = m.groups()
            if not safe_rel(rel):
                errors.append(f"manifest.sha256:{lineno} 路径穿越/非法：{rel}")
                continue
            if rel in listed:
                errors.append(f"manifest.sha256 重复条目：{rel}")
            listed[rel] = digest
        for rel, digest in sorted(listed.items()):
            path = artifact / rel
            if not path.is_file():
                errors.append(f"manifest 条目缺文件：{rel}")
            elif sha256_file(path) != digest:
                errors.append(f"文件摘要不符：{rel}")
        for rel in sorted((actual_files - {"manifest.sha256"}) - set(listed)):
            errors.append(f"制品含未列入 manifest 的文件：{rel}")

    info = {}
    info_path = artifact / "build-info.json"
    if info_path.is_file():
        try:
            info = json.loads(info_path.read_text(encoding="utf-8"))
        except ValueError as exc:
            errors.append(f"build-info.json 无法解析：{exc}")
    if isinstance(info, dict) and info:
        for field in REQUIRED_BUILD_INFO:
            if info.get(field) in (None, "", [], {}):
                errors.append(f"build-info 缺字段：{field}")
        if not BUILD_ID_RE.match(str(info.get("build_id", ""))):
            errors.append(f"build-info.build_id 非法：{info.get('build_id')!r}")
        route_count = info.get("route_count")
        if not isinstance(route_count, int) or route_count <= 0:
            errors.append(f"build-info.route_count 非法：{route_count!r}")
            route_count = 0
        elif route_count != (
            int(info.get("static_entries", 0))
            + int(info.get("series_count", 0))
            + int(info.get("trim_count", 0))
            + (int(info["en_route_count"]) if "en_route_count" in info else 0)
        ):
            errors.append(
                "build-info.route_count 与 static_entries + series_count + trim_count (+ en_route_count) 不一致："
                f"{route_count} != {info.get('static_entries')} + {info.get('series_count')} + {info.get('trim_count')}"
            )
        if info.get("not_found_count") != 1:
            errors.append(f"build-info.not_found_count 应为 1：{info.get('not_found_count')!r}")
        files = info.get("files")
        if not isinstance(files, dict):
            errors.append("build-info.files 非对象")
        else:
            for rel, meta in files.items():
                if not safe_rel(rel):
                    errors.append(f"build-info.files 非法路径：{rel}")
                    continue
                if rel not in listed:
                    errors.append(f"build-info.files 条目不在 manifest：{rel}")
                    continue
                if not isinstance(meta, dict) or meta.get("sha256") != listed[rel]:
                    errors.append(f"build-info.files 摘要与 manifest 不一致：{rel}")
            if "build-info.json" in files:
                errors.append("build-info.files 不应包含 build-info.json 自身")
        html_files = [rel for rel in listed if rel.endswith(".html")]
        indexed = [rel for rel in html_files if rel != "site/404.html"]
        if len(indexed) != route_count:
            errors.append(f"可索引 HTML 应为 {route_count}：{len(indexed)}")
        if len(html_files) != route_count + 1:
            errors.append(f"HTML 总数应为 {route_count + 1}（{route_count} + 404）：{len(html_files)}")
        file_count = info.get("file_count")
        if isinstance(file_count, int) and len(listed) != file_count + 2:
            errors.append(f"manifest 条目数 {len(listed)} ≠ file_count+2（{file_count}）")

    sec = artifact / "nginx" / "security-headers.conf"
    if sec.is_file():
        text = sec.read_text(encoding="utf-8")
        for needle in (
            "Content-Security-Policy", "frame-ancestors 'none'",
            "X-Content-Type-Options", "Referrer-Policy", "script-src 'self' 'sha256-",
        ):
            if needle not in text:
                errors.append(f"security-headers.conf 缺少：{needle}")
        if "Strict-Transport-Security" in text:
            errors.append("security-headers.conf 不得包含 HSTS（应由 TLS server 单独引入 nginx/hsts.conf）")
        script_src = re.search(r"script-src([^;]*)", text)
        if script_src and "'unsafe-inline'" in script_src.group(1):
            errors.append("CSP script-src 不得包含 'unsafe-inline'")
    hsts = artifact / "nginx" / "hsts.conf"
    if hsts.is_file():
        hsts_text = hsts.read_text(encoding="utf-8")
        if "Strict-Transport-Security" not in hsts_text or "max-age=31536000" not in hsts_text:
            errors.append("nginx/hsts.conf 缺少 HSTS 头")
    redir = artifact / "nginx" / "redirects-server.conf"
    if redir.is_file() and "$vm_redirect_target$is_args$args" not in redir.read_text(encoding="utf-8"):
        errors.append("redirects-server.conf 未保留查询串")
    rmap = artifact / "nginx" / "redirects.map.conf"
    if rmap.is_file():
        text = rmap.read_text(encoding="utf-8")
        if '"/market" "/rankings/"' not in text:
            errors.append("redirects.map.conf 缺少 /market → /rankings/")
        if '"/cars/c171"' not in text:
            errors.append("redirects.map.conf 缺少旧 ID 301")
    return errors


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="校验 Valuemoto 白名单制品")
    ap.add_argument("artifact")
    args = ap.parse_args(argv)
    errors = verify(Path(args.artifact))
    if errors:
        for e in errors:
            print(f"❌ verify_artifact: {e}", file=sys.stderr)
        return 1
    print(f"✅ 制品校验通过：{args.artifact}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
