#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""候选与线上共用的发布 smoke（仅依赖标准库）。

检查：版本标识、代表页、sitemap/robots、301/尾斜杠、真实 404、/api 404、
HTML 与 assets 缓存头、安全头/CSP、gzip、共享 assets。
"""
from __future__ import annotations

import argparse
import http.client
import json
import re
import ssl
import sys
from pathlib import Path
from urllib.parse import urlsplit

REPRESENTATIVE_PAGES = (
    "/rankings/",
    "/method/",
    "/matrix/",
    "/search/",
    "/compare/",
    "/series/",
    "/model/",
    "/k-rules/",
)


def request(base_url, path, headers=None, timeout=10.0, insecure=False):
    parts = urlsplit(base_url)
    scheme = parts.scheme or "http"
    host = parts.hostname
    port = parts.port or (443 if scheme == "https" else 80)
    req_headers = {"User-Agent": "valuemoto-smoke/1.0", "Accept": "*/*", "Connection": "close"}
    if headers:
        req_headers.update(headers)
    if scheme == "https":
        ctx = ssl.create_default_context()
        if insecure:
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        conn = http.client.HTTPSConnection(host, port, timeout=timeout, context=ctx)
    else:
        conn = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        conn.request("GET", path, headers=req_headers)
        resp = conn.getresponse()
        body = resp.read()
        return resp.status, {k.lower(): v for k, v in resp.getheaders()}, body
    finally:
        conn.close()


def _script_src(csp):
    match = re.search(r"script-src([^;]*)", csp)
    return match.group(1) if match else ""


def check_security_headers(hdrs, where, expect_hsts, errors):
    if hdrs.get("x-content-type-options") != "nosniff":
        errors.append(f"{where}: 缺少 X-Content-Type-Options: nosniff")
    if hdrs.get("referrer-policy") != "strict-origin-when-cross-origin":
        errors.append(f"{where}: Referrer-Policy 异常")
    if hdrs.get("x-frame-options") != "DENY":
        errors.append(f"{where}: X-Frame-Options 应为 DENY")
    permissions = hdrs.get("permissions-policy", "")
    for needle in ("geolocation=()", "microphone=()", "camera=()"):
        if needle not in permissions:
            errors.append(f"{where}: Permissions-Policy 缺少 {needle}")
    csp = hdrs.get("content-security-policy", "")
    if not csp:
        errors.append(f"{where}: 缺少 Content-Security-Policy")
    else:
        for needle in (
            "default-src 'self'",
            "script-src 'self' 'sha256-",
            "script-src-attr 'none'",
            "object-src 'none'",
            "base-uri 'self'",
            "frame-ancestors 'none'",
        ):
            if needle not in csp:
                errors.append(f"{where}: CSP 缺少 {needle}")
        if "'unsafe-inline'" in _script_src(csp):
            errors.append(f"{where}: CSP script-src 不得包含 'unsafe-inline'")
    hsts = hdrs.get("strict-transport-security")
    if expect_hsts:
        if not hsts or "max-age=" not in hsts:
            errors.append(f"{where}: TLS 环境缺少 HSTS")
    elif hsts:
        errors.append(f"{where}: 非 TLS 环境不应返回 HSTS")
    server = hdrs.get("server", "")
    if "/" in server:
        errors.append(f"{where}: Server 头泄露版本号：{server}")


def run_smoke(base_url, build_dir, expect_hsts=False, insecure=False, timeout=10.0):
    errors = []
    build_dir = Path(build_dir)
    info = json.loads((build_dir / "build-info.json").read_text(encoding="utf-8"))
    build_id = info["build_id"]
    release_id = info["release_id"]
    model_version = info["model_version"]
    route_count = info.get("route_count")
    if not isinstance(route_count, int) or route_count <= 0:
        errors.append(f"build-info.route_count 非法：{route_count!r}")
        route_count = 0

    def get(path, headers=None):
        try:
            return request(base_url, path, headers=headers, timeout=timeout, insecure=insecure)
        except Exception as exc:  # noqa: BLE001 - smoke 需要收集所有网络异常
            errors.append(f"GET {path} 失败：{exc}")
            return None

    def location_parts(loc):
        sp = urlsplit(loc or "")
        return sp.path, sp.query

    # 1) 版本标识
    result = get("/build-info.json")
    if result:
        status, hdrs, body = result
        if status != 200:
            errors.append(f"/build-info.json 期望 200，实际 {status}")
        else:
            try:
                served = json.loads(body.decode("utf-8"))
                for key, want in (
                    ("build_id", build_id),
                    ("release_id", release_id),
                    ("model_version", model_version),
                ):
                    if served.get(key) != want:
                        errors.append(f"/build-info.json {key}={served.get(key)!r} ≠ {want!r}")
            except ValueError as exc:
                errors.append(f"/build-info.json 无法解析：{exc}")
        if "no-cache" not in hdrs.get("cache-control", ""):
            errors.append("/build-info.json 缺少 Cache-Control: no-cache")

    # 2) 首页
    home_html = b""
    result = get("/")
    if result:
        status, hdrs, body = result
        home_html = body
        if status != 200:
            errors.append(f"/ 期望 200，实际 {status}")
        if "text/html" not in hdrs.get("content-type", ""):
            errors.append("/ Content-Type 非 HTML")
        if b'<div id="root">' not in body:
            errors.append("/ 缺少可水合 #root")
        if model_version.encode() not in body:
            errors.append(f"/ HTML 未包含模型版本 {model_version}")
        if "no-cache" not in hdrs.get("cache-control", ""):
            errors.append("/ 缺少 Cache-Control: no-cache")
        check_security_headers(hdrs, "/", expect_hsts, errors)

    # 3) 代表页
    for path in REPRESENTATIVE_PAGES:
        result = get(path)
        if not result:
            continue
        status, hdrs, body = result
        if status != 200:
            errors.append(f"{path} 期望 200，实际 {status}")
            continue
        if "text/html" not in hdrs.get("content-type", ""):
            errors.append(f"{path} 非 HTML")
        if b"<h1" not in body:
            errors.append(f"{path} 缺少 h1")
        if b'<div id="root">' not in body:
            errors.append(f"{path} 缺少 #root")
        if "no-cache" not in hdrs.get("cache-control", ""):
            errors.append(f"{path} 缺少 no-cache")
        check_security_headers(hdrs, path, expect_hsts, errors)

    # 4) sitemap / robots / 代表车系车型
    result = get("/sitemap.xml")
    if result:
        status, hdrs, body = result
        if status != 200:
            errors.append(f"/sitemap.xml 期望 200，实际 {status}")
        else:
            locs = re.findall(r"<loc>([^<]+)</loc>", body.decode("utf-8", "replace"))
            if len(locs) != route_count:
                errors.append(f"sitemap 条数 {len(locs)} ≠ route_count {route_count}")
            samples = []
            for loc in locs:
                path = urlsplit(loc).path
                if "/cars/" in path and not any(s[1] == "车型" for s in samples):
                    samples.append((path, "车型"))
                if path.startswith("/series/") and path != "/series/" and not any(
                    s[1] == "车系" for s in samples
                ):
                    samples.append((path, "车系"))
                if len(samples) >= 2:
                    break
            if len(samples) < 2:
                errors.append("sitemap 未包含车系/车型样例")
            for path, label in samples:
                sample = get(path)
                if sample and (sample[0] != 200 or b"<h1" not in sample[2]):
                    errors.append(f"代表{label}页 {path} 异常（status={sample[0]}）")
    result = get("/robots.txt")
    if result:
        status, hdrs, body = result
        text = body.decode("utf-8", "replace")
        if status != 200:
            errors.append(f"/robots.txt 期望 200，实际 {status}")
        if "Disallow: /api/" not in text or "Sitemap:" not in text:
            errors.append("/robots.txt 内容不合规")

    # 5) 重定向
    result = get("/market?x=1")
    if result:
        status, hdrs, _ = result
        path, query = location_parts(hdrs.get("location", ""))
        if status != 301 or path != "/rankings/" or query != "x=1":
            errors.append(f"/market?x=1 重定向异常：{status} {hdrs.get('location')}")
    result = get("/rankings")
    if result:
        status, hdrs, _ = result
        path, _ = location_parts(hdrs.get("location", ""))
        if status != 301 or path != "/rankings/":
            errors.append(f"/rankings 尾斜杠重定向异常：{status} {hdrs.get('location')}")
    result = get("/index.html?y=2")
    if result:
        status, hdrs, _ = result
        path, query = location_parts(hdrs.get("location", ""))
        if status != 301 or path != "/" or query != "y=2":
            errors.append(f"/index.html 规范重定向异常：{status} {hdrs.get('location')}")
    map_file = build_dir / "nginx" / "redirects.map.conf"
    if map_file.is_file():
        sample = None
        for line in map_file.read_text(encoding="utf-8").splitlines():
            match = re.match(r'^\s*"([^"]+)"\s+"([^"]+)"\s*;\s*$', line)
            if match and not match.group(1).endswith("/"):
                sample = (match.group(1), match.group(2))
                break
        if not sample:
            errors.append("redirects map 未找到可用重定向样例")
        else:
            src, dst = sample
            result = get(f"{src}?utm=smoke")
            if result:
                status, hdrs, _ = result
                path, query = location_parts(hdrs.get("location", ""))
                if status != 301 or path != dst or query != "utm=smoke":
                    errors.append(
                        f"旧路由 {src} 301 异常：{status} {hdrs.get('location')}（期望 {dst}?utm=smoke）"
                    )

    # 6) 404
    # 无 index.html 的中间目录（如 /cars/<series>/）也必须返回真 404，不得回退为 Nginx 403 autoindex
    missing_checks = ["/api", "/api/anything", "/definitely-not-found-xyz"]
    series_samples = [p.name for p in (build_dir / "site" / "cars").iterdir() if p.is_dir()][:1] if (build_dir / "site" / "cars").is_dir() else []
    for slug in series_samples:
        missing_checks.append(f"/cars/{slug}/")
    for path in missing_checks:
        result = get(path)
        if not result:
            continue
        status, hdrs, body = result
        if status != 404:
            errors.append(f"{path} 期望 404，实际 {status}")
        if b"noindex" not in body:
            errors.append(f"{path} 404 页缺少 noindex")
        if "no-store" not in hdrs.get("cache-control", ""):
            errors.append(f"{path} 404 缺少 Cache-Control: no-store")
        check_security_headers(hdrs, path, expect_hsts, errors)

    # 7) assets 缓存、压缩与共享资产
    asset_paths = re.findall(
        r"(/assets/[A-Za-z0-9._-]+\.(?:js|css))", home_html.decode("utf-8", "replace")
    )
    src_assets = build_dir / "site" / "assets"
    if not asset_paths and src_assets.is_dir():
        first = sorted(p.name for p in src_assets.iterdir() if p.suffix in (".js", ".css"))[:1]
        asset_paths = [f"/assets/{name}" for name in first]
    if not asset_paths:
        errors.append("未找到可检查的 /assets 资源")
    for apath in asset_paths[:2]:
        result = get(apath, headers={"Accept-Encoding": "gzip"})
        if not result:
            continue
        status, hdrs, _ = result
        if status != 200:
            errors.append(f"{apath} 期望 200，实际 {status}")
            continue
        cache_control = hdrs.get("cache-control", "")
        if "immutable" not in cache_control or "max-age=31536000" not in cache_control:
            errors.append(f"{apath} 缓存头异常：{cache_control}")
        if hdrs.get("x-content-type-options") != "nosniff":
            errors.append(f"{apath} 缺少 nosniff")
        if "content-security-policy" not in hdrs:
            errors.append(f"{apath} 缺少 CSP")
    if src_assets.is_dir():
        biggest = sorted(
            (p for p in src_assets.iterdir() if p.suffix in (".js", ".css")),
            key=lambda p: p.stat().st_size,
            reverse=True,
        )
        if biggest and biggest[0].stat().st_size >= 1024:
            apath = f"/assets/{biggest[0].name}"
            result = get(apath, headers={"Accept-Encoding": "gzip"})
            if result:
                status, hdrs, _ = result
                if status != 200 or hdrs.get("content-encoding") != "gzip":
                    errors.append(
                        f"{apath} 未启用 gzip（status={status}, encoding={hdrs.get('content-encoding')}）"
                    )
    result = get("/assets/not-exist-xyz.js")
    if result and result[0] != 404:
        errors.append(f"/assets 未知资源期望 404，实际 {result[0]}")

    return errors


def main(argv=None):
    parser = argparse.ArgumentParser(description="Valuemoto 发布 smoke")
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--build-dir", required=True)
    parser.add_argument("--expect-hsts", action="store_true")
    parser.add_argument("--insecure", action="store_true")
    parser.add_argument("--timeout", type=float, default=10.0)
    args = parser.parse_args(argv)
    errors = run_smoke(
        args.base_url,
        args.build_dir,
        expect_hsts=args.expect_hsts,
        insecure=args.insecure,
        timeout=args.timeout,
    )
    if errors:
        for error in errors:
            print(f"❌ smoke: {error}", file=sys.stderr)
        return 1
    print(f"✅ smoke 通过：{args.base_url} ← {args.build_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
