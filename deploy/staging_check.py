#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真实 Nginx staging 静态爬取门禁（附录 D 门禁 5，仅依赖标准库）。

在真实 Nginx（本地候选实例或已部署的 staging/production URL）上执行：
  1. build-info.route_count 个规范页全量 200：canonical/title/h1/#root/noindex；
  2. 爬全站内部链接（所有预渲染页 href/src）：最终必须 200，最多单跳重定向；
  3. slug-redirects.tsv 全量对账：自环剔除、链压平，与 redirects.map.conf 完全一致；
     每个源（含尾斜杠变体）单跳 301 到规范目标、保留 query、目标直接 200；
  4. 未知路径、未知详情、/api/*、/404.html、未知 assets 真 404（noindex + no-store）；
  5. 尾斜杠 301 到规范目录 URL；/index.html 与 /<path>/index.html 301 到规范目录并保留 query；
  6. 复用 deploy/smoke.py 的代表页、缓存头、安全头、CSP、gzip 断言。

用法：
  python3 deploy/staging_check.py --artifact web/dist-artifact
  python3 deploy/staging_check.py --artifact web/dist-artifact \
      --base-url https://staging.example.com --expect-hsts
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin, urlsplit

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import deploylib  # noqa: E402
import render_nginx  # noqa: E402
import smoke as smoke_mod  # noqa: E402
import verify_artifact  # noqa: E402

REPO = HERE.parent
WEB = REPO / "web"
DEFAULT_ARTIFACT = WEB / "dist-artifact"
DEFAULT_TSV = WEB / "scripts" / "generated" / "slug-redirects.tsv"
DEFAULT_ROUTE_MANIFEST = WEB / "src" / "lib" / "route-manifest.mjs"
REDIRECT_STATUSES = (301, 302, 303, 307, 308)


def canon(path: str) -> str:
    if not path or path == "/":
        return "/"
    return path if path.endswith("/") else path + "/"


def normalize_path(value: str, where: str) -> str:
    raw = (value or "").strip()
    if not raw or not raw.startswith("/") or raw.startswith("//") or "\\" in raw:
        raise ValueError(f"{where} 不是合法站内路径：{value!r}")
    if re.search(r"[?#\s]", raw):
        raise ValueError(f"{where} 含 query/fragment/空白：{value!r}")
    normalized = raw.rstrip("/") or "/"
    if normalized == "/":
        raise ValueError(f"{where} 不得为站点根路径")
    return normalized


def parse_legacy_redirects(path) -> list:
    path = Path(path)
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8")
    block = re.search(r"export const LEGACY_REDIRECTS\s*=\s*\[(.*?)\]", text, re.S)
    if not block:
        return []
    return [
        (m.group(1), m.group(2), int(m.group(3)))
        for m in re.finditer(
            r'from:\s*"([^"]+)"\s*,\s*to:\s*"([^"]+)"\s*,\s*status:\s*(\d+)',
            block.group(1),
        )
    ]


def build_direct_map(tsv_path, route_manifest_path):
    """复刻 generate_redirects.mjs 的源侧规则：固定 301 + TSV，自环剔除、重复源不同目标失败。"""
    direct = {}
    self_loops = []
    errors = []
    raw_rows = 0

    def add(source, target, status, where):
        try:
            src = normalize_path(source, f"{where} source")
            dst = normalize_path(target, f"{where} target")
        except ValueError as exc:
            errors.append(str(exc))
            return
        if status != 301:
            errors.append(f"{where} 状态码必须是 301：{status}")
            return
        if src == dst:
            self_loops.append(src)
            return
        if src in direct:
            if direct[src] != dst:
                errors.append(f"重复源 {src} 指向不同目标：{direct[src]} / {dst}")
            return
        direct[src] = dst

    for src, dst, status in parse_legacy_redirects(route_manifest_path):
        add(src, dst, status, "route-manifest")

    tsv = Path(tsv_path)
    if not tsv.is_file():
        errors.append(f"缺少重定向真源 TSV：{tsv}")
        return direct, self_loops, raw_rows, errors
    for lineno, line in enumerate(tsv.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.strip().startswith("#"):
            continue
        raw_rows += 1
        fields = [field.strip() for field in line.split("\t")]
        if len(fields) < 2:
            errors.append(f"{tsv}:{lineno} 少于两列")
            continue
        try:
            status = int(fields[2]) if len(fields) > 2 and fields[2] else 301
        except ValueError:
            errors.append(f"{tsv}:{lineno} 状态码非法：{fields[2]!r}")
            continue
        add(fields[0], fields[1], status, f"{tsv}:{lineno}")
    return direct, self_loops, raw_rows, errors


def flatten_redirects(direct: dict, canonical_paths: set):
    flattened = {}
    errors = []
    for source in sorted(direct):
        seen = {source}
        nxt = direct[source]
        loop = False
        while nxt in direct:
            if nxt in seen:
                errors.append(f"重定向环：{' → '.join([*sorted(seen), nxt])}")
                loop = True
                break
            seen.add(nxt)
            nxt = direct[nxt]
        if loop:
            continue
        target = canon(nxt)
        if target == source:
            errors.append(f"压平后形成自环：{source}")
        elif target == "/api" or target.startswith("/api/"):
            errors.append(f"重定向目标不得为 /api：{source} → {target}")
        elif target not in canonical_paths:
            errors.append(f"重定向目标不是已知规范页：{source} → {target}")
        else:
            flattened[source] = target
    return flattened, errors


def expected_map_entries(flattened: dict) -> dict:
    entries = {}
    for source, target in flattened.items():
        entries[source] = target
        entries[source + "/"] = target
    return entries


def check_artifact_redirects(artifact: Path, flattened: dict) -> list:
    errors = []
    expected = expected_map_entries(flattened)
    map_path = artifact / "nginx" / "redirects.map.conf"
    actual = {}
    if not map_path.is_file():
        return [f"缺少 {map_path}"]
    for lineno, line in enumerate(map_path.read_text(encoding="utf-8").splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped in (
            "map $uri $vm_redirect_target {",
            "}",
            'default "";',
        ):
            continue
        match = re.match(r'^"([^"]+)"\s+"([^"]+)"\s*;$', stripped)
        if not match:
            errors.append(f"redirects.map.conf:{lineno} 无法解析：{stripped[:120]}")
            continue
        source, target = match.groups()
        if source in actual:
            errors.append(f"redirects.map.conf 重复源：{source}")
        actual[source] = target
    for key in sorted(set(expected) - set(actual)):
        errors.append(f"redirects.map.conf 缺少 {key} → {expected[key]}")
    for key in sorted(set(actual) - set(expected)):
        errors.append(f"redirects.map.conf 多出 {key} → {actual[key]}")
    for key in sorted(set(expected) & set(actual)):
        if expected[key] != actual[key]:
            errors.append(f"redirects.map.conf 目标不符 {key}：{actual[key]} ≠ {expected[key]}")
    server_path = artifact / "nginx" / "redirects-server.conf"
    if not server_path.is_file():
        errors.append(f"缺少 {server_path}")
    elif "return 301 $vm_redirect_target$is_args$args;" not in server_path.read_text(encoding="utf-8"):
        errors.append("redirects-server.conf 缺少保留 query 的 301 返回")
    return errors


def load_canonical(artifact: Path):
    errors = []
    sitemap = artifact / "site" / "sitemap.xml"
    if not sitemap.is_file():
        return {}, "", [f"缺少 {sitemap}"]
    locs = re.findall(r"<loc>([^<]+)</loc>", sitemap.read_text(encoding="utf-8"))
    mapping = {}
    origin = ""
    for loc in locs:
        parts = urlsplit(loc)
        if not origin:
            origin = f"{parts.scheme}://{parts.netloc}"
        if canon(parts.path) != parts.path:
            errors.append(f"sitemap URL 非规范尾斜杠：{loc}")
        if parts.path in mapping:
            errors.append(f"sitemap 重复路径：{parts.path}")
        mapping[parts.path] = loc
    info_path = artifact / "build-info.json"
    expected_pages = None
    if info_path.is_file():
        try:
            expected_pages = json.loads(info_path.read_text(encoding="utf-8")).get("route_count")
        except ValueError as exc:
            errors.append(f"build-info.json 无法解析：{exc}")
    if not isinstance(expected_pages, int) or expected_pages <= 0:
        errors.append(f"build-info.route_count 非法：{expected_pages!r}")
    elif len(mapping) != expected_pages:
        errors.append(f"sitemap 规范页应为 {expected_pages}，实际 {len(mapping)}")
    return mapping, origin, errors


def detect_mime_types(nginx_bin: str) -> str:
    for candidate in (
        "/etc/nginx/mime.types",
        "/usr/local/etc/nginx/mime.types",
        "/opt/homebrew/etc/nginx/mime.types",
    ):
        if Path(candidate).is_file():
            return candidate
    try:
        proc = subprocess.run([nginx_bin, "-V"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return ""
    match = re.search(r"--conf-path=(\S+)", (proc.stderr or "") + (proc.stdout or ""))
    if match:
        candidate = Path(match.group(1)).with_name("mime.types")
        if candidate.is_file():
            return str(candidate)
    return ""


class LocalNginx:
    def __init__(self, artifact: Path, nginx_bin: str, mime_types: str):
        self.artifact = Path(artifact).resolve()
        self.nginx_bin = nginx_bin
        self.mime_types = str(mime_types)
        self.tmpdir = None
        self.conf = None

    def __enter__(self):
        self.tmpdir = Path(tempfile.mkdtemp(prefix="vm-staging-"))
        for sub in ("run", "logs", "client_body", "proxy", "fastcgi", "uwsgi", "scgi"):
            (self.tmpdir / sub).mkdir(parents=True, exist_ok=True)
        port = deploylib.free_port()
        site_text = deploylib.render_site_conf(
            self.artifact,
            self.artifact / "site" / "assets",
            listen=f"listen 127.0.0.1:{port};",
            server_name="localhost",
        )
        site_conf = self.tmpdir / "site.conf"
        site_conf.write_text(site_text, encoding="utf-8")
        self.conf = self.tmpdir / "nginx.conf"
        self.conf.write_text(
            render_nginx.render(
                deploylib.MAIN_TEMPLATE,
                {
                    "RUN_DIR": str(self.tmpdir / "run"),
                    "LOG_DIR": str(self.tmpdir / "logs"),
                    "MIME_TYPES": self.mime_types,
                    "SITE_CONF": str(site_conf),
                },
            ),
            encoding="utf-8",
        )
        try:
            proc = deploylib.run_cmd([self.nginx_bin, "-c", str(self.conf), "-p", str(self.tmpdir)])
        except FileNotFoundError:
            self.__exit__(None, None, None)
            raise SystemExit(f"❌ 未找到 Nginx 可执行文件：{self.nginx_bin}（请用 --nginx-bin 指定）")
        if proc.returncode != 0:
            detail = proc.stderr.decode("utf-8", "replace")[-1200:]
            self.__exit__(None, None, None)
            raise SystemExit(f"❌ staging Nginx 启动失败：{detail}")
        deadline = time.time() + 10
        ready = False
        while time.time() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                    ready = True
                    break
            except OSError:
                time.sleep(0.1)
        if not ready:
            self.__exit__(None, None, None)
            raise SystemExit("❌ staging Nginx 未在预期时间内就绪")
        return f"http://127.0.0.1:{port}"

    def __exit__(self, exc_type, exc, tb):
        if self.conf is not None and Path(self.conf).is_file():
            try:
                deploylib.run_cmd([self.nginx_bin, "-c", str(self.conf), "-p", str(self.tmpdir), "-s", "stop"])
            except OSError:
                pass
        if self.tmpdir is not None:
            shutil.rmtree(self.tmpdir, ignore_errors=True)
        return False


def extract_links(text: str, page_path: str, origin: str) -> set:
    links = set()
    for match in re.finditer(r'(?:href|src)="([^"]+)"', text, re.I):
        raw = html.unescape(match.group(1)).strip()
        if not raw or raw.startswith(("#", "mailto:", "tel:", "javascript:", "data:")):
            continue
        resolved = urljoin(origin + page_path, raw)
        parts = urlsplit(resolved)
        if f"{parts.scheme}://{parts.netloc}" != origin:
            continue
        if parts.path:
            links.add(parts.path)
    return links


def check_pages(base_url: str, canonical_map: dict, origin: str, timeout: float, workers: int):
    def one(item):
        path, expected_loc = item
        errors = []
        try:
            status, headers, body = smoke_mod.request(base_url, path, timeout=timeout)
        except Exception as exc:  # noqa: BLE001 - 收集所有网络异常
            return path, [f"规范页 {path} 请求失败：{exc}"], False, set()
        if status != 200:
            return path, [f"规范页 {path} 期望 200，实际 {status}"], False, set()
        if "text/html" not in headers.get("content-type", ""):
            errors.append(f"规范页 {path} Content-Type 非 HTML")
        text = body.decode("utf-8", "replace")
        if '<div id="root">' not in text:
            errors.append(f"规范页 {path} 缺少可水合 #root")
        if not re.search(r"<h1[\s>]", text, re.I):
            errors.append(f"规范页 {path} 缺少 h1")
        if re.search(r'<meta\s+name="robots"\s+content="[^"]*noindex', text, re.I):
            errors.append(f"规范页 {path} 被标成 noindex")
        canonical = re.search(r'<link\s+rel="canonical"\s+href="([^"]+)"', text, re.I)
        if not canonical:
            errors.append(f"规范页 {path} 缺少 canonical")
        elif html.unescape(canonical.group(1)) != expected_loc:
            errors.append(f"规范页 {path} canonical 不符：{canonical.group(1)} ≠ {expected_loc}")
        return path, errors, True, extract_links(text, path, origin)

    errors = []
    ok_paths = set()
    links = set()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for path, local_errors, ok, page_links in pool.map(one, sorted(canonical_map.items())):
            errors.extend(local_errors)
            if ok:
                ok_paths.add(path)
            links.update(page_links)
    return errors, ok_paths, links


def check_internal_links(base_url: str, links: set, timeout: float, workers: int) -> list:
    base_parts = urlsplit(base_url)
    base_origin = f"{base_parts.scheme}://{base_parts.netloc}"

    def one(path):
        current = path
        hops = 0
        while True:
            try:
                status, headers, _ = smoke_mod.request(base_url, current, timeout=timeout)
            except Exception as exc:  # noqa: BLE001
                return [f"内部链接 {path} 请求失败：{exc}"]
            if status in REDIRECT_STATUSES:
                location = headers.get("location", "")
                if not location:
                    return [f"内部链接 {path} 重定向缺少 Location"]
                hops += 1
                if hops > 1:
                    return [f"内部链接 {path} 出现多跳重定向（到 {current}）"]
                target = urlsplit(urljoin(base_url + current, location))
                if f"{target.scheme}://{target.netloc}" != base_origin:
                    return [f"内部链接 {path} 重定向到站外：{location}"]
                current = target.path + (("?" + target.query) if target.query else "")
                continue
            if status != 200:
                return [f"内部链接 {path} 最终 {status}（{current}）"]
            return []

    errors = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for local in pool.map(one, sorted(links)):
            errors.extend(local)
    return errors


def check_redirects_http(base_url: str, flattened: dict, ok_paths: set, timeout: float, workers: int) -> list:
    base_netloc = urlsplit(base_url).netloc
    tasks = []
    for source, target in sorted(flattened.items()):
        tasks.append((source, target, ""))
        tasks.append((source + "/", target, ""))
        tasks.append((source + "?vm_stage=1&x=2", target, "vm_stage=1&x=2"))

    def one(task):
        path, target, want_query = task
        try:
            status, headers, _ = smoke_mod.request(base_url, path, timeout=timeout)
        except Exception as exc:  # noqa: BLE001
            return [f"重定向 {path} 请求失败：{exc}"]
        if status != 301:
            return [f"重定向 {path} 期望 301，实际 {status}"]
        location = headers.get("location", "")
        if not location:
            return [f"重定向 {path} 缺少 Location"]
        parts = urlsplit(location)
        local = []
        if parts.netloc and parts.netloc != base_netloc:
            local.append(f"重定向 {path} 指向站外：{location}")
        if parts.path != target:
            local.append(f"重定向 {path} 目标 {parts.path!r} ≠ {target!r}")
        if want_query and parts.query != want_query:
            local.append(f"重定向 {path} 未保留 query：{parts.query!r} ≠ {want_query!r}")
        if target not in ok_paths:
            local.append(f"重定向 {path} 的目标未验证为 200：{target}")
        return local

    errors = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for local in pool.map(one, tasks):
            errors.extend(local)
    return errors


def check_canonicalization(base_url: str, canonical_paths: set, timeout: float, workers: int) -> list:
    def one(path):
        errors = []
        if path == "/":
            probes = [("/index.html?vm_stage=1", "/", "vm_stage=1")]
        else:
            no_slash = path.rstrip("/")
            probes = [
                (no_slash, path, ""),
                (f"{no_slash}/index.html?vm_stage=1", path, "vm_stage=1"),
            ]
        for request_path, want_path, want_query in probes:
            try:
                status, headers, _ = smoke_mod.request(base_url, request_path, timeout=timeout)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"规范化检测 {request_path} 请求失败：{exc}")
                continue
            location = headers.get("location", "")
            parts = urlsplit(location)
            if status != 301 or parts.path != want_path:
                errors.append(f"{request_path} 期望 301 → {want_path}，实际 {status} {location!r}")
                continue
            if want_query and parts.query != want_query:
                errors.append(f"{request_path} 未保留 query：{parts.query!r} ≠ {want_query!r}")
        return errors

    errors = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for local in pool.map(one, sorted(canonical_paths)):
            errors.extend(local)
    return errors


UNKNOWN_PATHS = (
    "/definitely-not-found-xyz",
    "/definitely-not-found-xyz/",
    "/cars/no-such-series/no-such-trim",
    "/cars/no-such-series/no-such-trim/",
    "/series/no-such-series",
    "/trim/no-such-trim",
    "/api",
    "/api/",
    "/api/v1/anything",
    "/assets/not-exist-xyz.js",
    "/404.html",
    "/foo/bar.html",
)


def check_not_found(base_url: str, timeout: float) -> list:
    errors = []
    for path in UNKNOWN_PATHS:
        try:
            status, headers, body = smoke_mod.request(base_url, path, timeout=timeout)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"404 检测 {path} 请求失败：{exc}")
            continue
        if status != 404:
            errors.append(f"{path} 期望 404，实际 {status}")
            continue
        text = body.decode("utf-8", "replace")
        if not re.search(r"noindex", text, re.I):
            errors.append(f"{path} 404 页缺少 noindex")
        if "no-store" not in headers.get("cache-control", ""):
            errors.append(f"{path} 404 缺少 Cache-Control: no-store")
        if re.search(r'<link\s+rel="canonical"', text, re.I):
            errors.append(f"{path} 404 页不应包含 canonical")
    return errors


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Valuemoto 真实 Nginx staging 静态爬取门禁")
    parser.add_argument("--artifact", default=str(DEFAULT_ARTIFACT))
    parser.add_argument("--source-tsv", default=str(DEFAULT_TSV))
    parser.add_argument("--route-manifest", default=str(DEFAULT_ROUTE_MANIFEST))
    parser.add_argument("--nginx-bin", default=os.environ.get("NGINX_BIN", "nginx"))
    parser.add_argument("--mime-types", default="")
    parser.add_argument("--base-url", default="", help="已运行的 staging/production URL；缺省则本地起真实 Nginx")
    parser.add_argument("--expect-hsts", action="store_true")
    parser.add_argument("--insecure", action="store_true")
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args(argv)

    artifact = Path(args.artifact).resolve()
    errors = [f"verify_artifact: {e}" for e in verify_artifact.verify(artifact)]
    canonical_map, origin, sitemap_errors = load_canonical(artifact)
    errors.extend(f"sitemap: {e}" for e in sitemap_errors)
    canonical_paths = set(canonical_map)
    direct, self_loops, raw_rows, redirect_errors = build_direct_map(args.source_tsv, args.route_manifest)
    errors.extend(f"redirects: {e}" for e in redirect_errors)
    for source in self_loops:
        if canon(source) not in canonical_paths:
            errors.append(f"redirects: 自环剔除源 {source} 不是规范页（{canon(source)}）")
    flattened, flatten_errors = flatten_redirects(direct, canonical_paths)
    errors.extend(f"redirects: {e}" for e in flatten_errors)
    errors.extend(f"redirects: {e}" for e in check_artifact_redirects(artifact, flattened))
    if errors:
        for error in errors[:60]:
            print(f"❌ staging_check: {error}", file=sys.stderr)
        if len(errors) > 60:
            print(f"❌ staging_check: 另有 {len(errors) - 60} 条静态错误", file=sys.stderr)
        return 1

    server = None
    if args.base_url:
        base_url = args.base_url.rstrip("/")
    else:
        mime_types = args.mime_types or detect_mime_types(args.nginx_bin)
        if not mime_types or not Path(mime_types).is_file():
            print("❌ staging_check: 找不到 nginx mime.types，请用 --mime-types 指定", file=sys.stderr)
            return 2
        server = LocalNginx(artifact, args.nginx_bin, mime_types)
        base_url = server.__enter__()

    try:
        page_errors, ok_paths, links = check_pages(
            base_url, canonical_map, origin, args.timeout, args.workers
        )
        errors.extend(page_errors)
        errors.extend(check_internal_links(base_url, links, args.timeout, args.workers))
        errors.extend(check_redirects_http(base_url, flattened, ok_paths, args.timeout, args.workers))
        errors.extend(check_canonicalization(base_url, canonical_paths, args.timeout, args.workers))
        errors.extend(check_not_found(base_url, args.timeout))
        errors.extend(
            f"smoke: {e}"
            for e in smoke_mod.run_smoke(
                base_url,
                artifact,
                expect_hsts=args.expect_hsts,
                insecure=args.insecure,
                timeout=args.timeout,
            )
        )
    finally:
        if server is not None:
            server.__exit__(None, None, None)

    if errors:
        for error in errors[:60]:
            print(f"❌ staging_check: {error}", file=sys.stderr)
        if len(errors) > 60:
            print(f"❌ staging_check: 另有 {len(errors) - 60} 条错误", file=sys.stderr)
        print(f"❌ staging_check 未通过：{len(errors)} 处错误", file=sys.stderr)
        return 1
    print(
        "✅ staging_check 通过："
        f"{len(canonical_map)} 规范页 / {len(links)} 内部链接 / "
        f"{len(flattened)} 重定向（TSV {raw_rows} 行，剔除自环 {len(self_loops)}）/ "
        f"{len(expected_map_entries(flattened))} map 条目 / {len(UNKNOWN_PATHS)} 条 404 路径"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
