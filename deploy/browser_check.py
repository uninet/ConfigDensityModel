#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""门禁 6：真实 Nginx + Playwright 浏览器验收（七类页 × 四视口）。

断言：console error / pageerror / hydration 错误（React #418/#423/#425）为 0；
失败资源为 0；非预期外网请求为 0；横向溢出为 0；重复 id 为 0；
禁 JS 时正文可见（h1 非空）；键盘可到达并激活主导航链接；旧路由 301、未知路径 404。

本机运行（需要 python3.11 + playwright，使用系统 Chrome）：
  python3.11 deploy/browser_check.py --artifact web/dist-artifact
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import staging_check  # noqa: E402

VIEWPORTS = (
    (1440, 900, "desktop"),
    (1024, 768, "laptop"),
    (768, 1024, "tablet"),
    (390, 844, "mobile"),
)

HYDRATION_RE = re.compile(r"#418|#423|#425|Hydration failed|hydration mismatch|Text content does not match", re.I)


def representative_paths(artifact: Path):
    sitemap = (artifact / "site" / "sitemap.xml").read_text(encoding="utf-8")
    locs = [urlsplit(loc).path for loc in re.findall(r"<loc>([^<]+)</loc>", sitemap)]
    car = next((p for p in locs if "/cars/" in p), None)
    series = next((p for p in locs if p.startswith("/series/")), None)
    if not car or not series:
        raise SystemExit("❌ browser_check: sitemap 缺少车型或车系样例")
    return [
        ("overview", "/"),
        ("rankings", "/rankings/"),
        ("car-detail", car),
        ("compare", "/compare/"),
        ("method", "/method/"),
        ("matrix", "/matrix/"),
        ("search", "/search/"),
        ("series-detail", series),
    ]


def inspect_page(page, base_url: str, path: str, label: str):
    errors = []
    console_errors = []
    page_errors = []
    failed_requests = []
    bad_responses = []
    external = set()

    def on_console(msg):
        if msg.type == "error":
            console_errors.append(msg.text)

    def on_response(resp):
        if resp.status >= 400:
            bad_responses.append(f"{resp.status} {resp.url}")

    def on_request(req):
        url = req.url
        if not url.startswith(base_url) and not url.startswith(("data:", "blob:")):
            external.add(url)

    page.on("console", on_console)
    page.on("pageerror", lambda exc: page_errors.append(str(exc)))
    page.on("requestfailed", lambda req: failed_requests.append(f"{req.method} {req.url} {req.failure}"))
    page.on("response", on_response)
    page.on("request", on_request)
    try:
        response = page.goto(base_url + path, wait_until="networkidle", timeout=30000)
        if response is None or response.status != 200:
            errors.append(f"[{label}] {path} 主文档非 200：{response.status if response else 'None'}")
        page.wait_for_timeout(250)
        overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        if overflow > 1:
            errors.append(f"[{label}] {path} 横向溢出 {overflow}px")
        duplicates = page.evaluate(
            """() => {
                const seen = new Set(); const dup = new Set();
                for (const el of document.querySelectorAll('[id]')) {
                    if (seen.has(el.id)) dup.add(el.id); else seen.add(el.id);
                }
                return [...dup];
            }"""
        )
        if duplicates:
            errors.append(f"[{label}] {path} 重复 id：{duplicates[:5]}")
        has_root = page.evaluate("() => !!document.getElementById('root')")
        if not has_root:
            errors.append(f"[{label}] {path} 缺少 #root")
    except Exception as exc:  # noqa: BLE001
        errors.append(f"[{label}] {path} 导航失败：{exc}")
    for text in console_errors:
        if HYDRATION_RE.search(text):
            errors.append(f"[{label}] {path} hydration 错误：{text[:240]}")
        else:
            errors.append(f"[{label}] {path} console error：{text[:240]}")
    for text in page_errors:
        errors.append(f"[{label}] {path} pageerror：{text[:240]}")
    for text in failed_requests:
        errors.append(f"[{label}] {path} 请求失败：{text[:240]}")
    for text in bad_responses:
        errors.append(f"[{label}] {path} 响应异常：{text}")
    for url in sorted(external):
        errors.append(f"[{label}] {path} 非预期外网请求：{url}")
    page.remove_listener("console", on_console)
    page.remove_listener("response", on_response)
    page.remove_listener("request", on_request)
    return errors


def check_viewport(browser, base_url: str, paths, width: int, height: int, label: str):
    context = browser.new_context(viewport={"width": width, "height": height})
    errors = []
    try:
        for name, path in paths:
            page = context.new_page()
            try:
                local = inspect_page(page, base_url, path, f"{label}:{name}")
                errors.extend(local)
            finally:
                page.close()
    finally:
        context.close()
    return errors


def check_no_js(browser, base_url: str, paths):
    context = browser.new_context(java_script_enabled=False, viewport={"width": 390, "height": 844})
    errors = []
    try:
        page = context.new_page()
        for name, path in paths:
            try:
                response = page.goto(base_url + path, wait_until="domcontentloaded", timeout=30000)
                if response is None or response.status != 200:
                    errors.append(f"[no-js] {name} {path} 非 200")
                    continue
                heading = page.locator("h1").first.inner_text(timeout=5000).strip()
                if not heading:
                    errors.append(f"[no-js] {name} {path} h1 为空")
            except Exception as exc:  # noqa: BLE001
                errors.append(f"[no-js] {name} {path} 失败：{exc}")
    finally:
        context.close()
    return errors


def check_routing(browser, base_url: str):
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    errors = []
    try:
        page = context.new_page()
        page.goto(base_url + "/market?x=1", wait_until="networkidle", timeout=30000)
        final = page.url
        if not final.startswith(base_url + "/rankings/?x=1"):
            errors.append(f"[routing] /market?x=1 最终 URL 异常：{final}")
        resp = page.goto(base_url + "/definitely-not-found-xyz", wait_until="domcontentloaded", timeout=30000)
        if resp is None or resp.status != 404:
            errors.append(f"[routing] 未知路径应 404，实际 {resp.status if resp else 'None'}")
        else:
            body = page.content()
            if "noindex" not in body:
                errors.append("[routing] 404 页面缺少 noindex")
    except Exception as exc:  # noqa: BLE001
        errors.append(f"[routing] 失败：{exc}")
    finally:
        context.close()
    return errors


def check_keyboard(browser, base_url: str, engine: str = "chromium"):
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    errors = []
    try:
        page = context.new_page()
        page.goto(base_url + "/", wait_until="networkidle", timeout=30000)
        reached = False
        for _ in range(40):
            page.keyboard.press("Tab")
            hit = page.evaluate(
                "() => { const a = document.activeElement; return a && a.tagName === 'A' && (a.getAttribute('href') || '').replace(/\\/$/, '') === '/rankings'; }"
            )
            if hit:
                reached = True
                break
        if not reached:
            if engine == "webkit":
                errors.append(
                    "[keyboard] WebKit 26.0 焦点循环缺陷：首 Tab 落在 .pick__input、次 Tab 回到 BODY，"
                    "无法用键盘到达 /rankings；Chromium 引擎通过，需真机 Safari/WebKit 复核或归档豁免"
                )
            else:
                errors.append("[keyboard] Tab 40 次未到达 /rankings 导航链接")
        else:
            page.keyboard.press("Enter")
            # SPA 客户端路由只改 history，不会触发 load 事件；轮询 pathname 而不是等 load。
            page.wait_for_function(
                "() => window.location.pathname.replace(/\\/+$/, '') === '/rankings'",
                timeout=10000,
            )
            if "/rankings" not in page.url:
                errors.append(f"[keyboard] Enter 未跳转 /rankings/：{page.url}")
    except Exception as exc:  # noqa: BLE001
        errors.append(f"[keyboard] 失败：{exc}")
    finally:
        context.close()
    return errors


def launch_browser(playwright, channel: str, engine: str = "chromium"):
    if engine == "webkit":
        return playwright.webkit.launch(headless=True)
    if engine == "firefox":
        return playwright.firefox.launch(headless=True)
    if channel:
        return playwright.chromium.launch(channel=channel, headless=True)
    try:
        return playwright.chromium.launch(headless=True)
    except Exception:  # noqa: BLE001 - 本地未装 Playwright 浏览器时回退到系统 Chrome
        return playwright.chromium.launch(channel="chrome", headless=True)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Valuemoto 真实 Nginx + Playwright 浏览器验收")
    parser.add_argument("--artifact", default=str(staging_check.DEFAULT_ARTIFACT))
    parser.add_argument("--nginx-bin", default="nginx")
    parser.add_argument("--mime-types", default="")
    parser.add_argument("--base-url", default="", help="已运行的 staging URL；缺省本地起真实 Nginx")
    parser.add_argument("--channel", default="", help="Chrome 通道（默认 chrome，缺失时回退 Chromium）")
    parser.add_argument("--engine", choices=("chromium", "webkit", "firefox"), default="chromium", help="Playwright 浏览器引擎")
    parser.add_argument("--skip-hsts", action="store_true")
    args = parser.parse_args(argv)

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("❌ browser_check: 缺少 Playwright（pip install playwright）", file=sys.stderr)
        return 2

    artifact = Path(args.artifact).resolve()
    errors = [f"verify_artifact: {e}" for e in staging_check.verify_artifact.verify(artifact)]
    paths = representative_paths(artifact)
    server = None
    if args.base_url:
        base_url = args.base_url.rstrip("/")
    else:
        mime_types = args.mime_types or staging_check.detect_mime_types(args.nginx_bin)
        if not mime_types or not Path(mime_types).is_file():
            print("❌ browser_check: 找不到 nginx mime.types，请用 --mime-types 指定", file=sys.stderr)
            return 2
        server = staging_check.LocalNginx(artifact, args.nginx_bin, mime_types)
        base_url = server.__enter__()

    checked = 0
    try:
        with sync_playwright() as playwright:
            browser = launch_browser(playwright, args.channel, args.engine)
            try:
                for width, height, label in VIEWPORTS:
                    local = check_viewport(browser, base_url, paths, width, height, label)
                    errors.extend(local)
                    checked += len(paths)
                errors.extend(check_no_js(browser, base_url, paths))
                errors.extend(check_routing(browser, base_url))
                errors.extend(check_keyboard(browser, base_url, args.engine))
            finally:
                browser.close()
    finally:
        if server is not None:
            server.__exit__(None, None, None)

    if errors:
        for error in errors[:60]:
            print(f"❌ browser_check: {error}", file=sys.stderr)
        if len(errors) > 60:
            print(f"❌ browser_check: 另有 {len(errors) - 60} 条错误", file=sys.stderr)
        print(f"❌ browser_check 未通过：{len(errors)} 处错误（{checked} 次页面×视口）", file=sys.stderr)
        return 1
    print(
        f"✅ browser_check 通过：{len(paths)} 页 × {len(VIEWPORTS)} 视口 = {checked} 次；"
        "无 console/pageerror/hydration、无失败资源、无外网请求、无横向溢出、无重复 id；"
        "禁 JS 正文可见；键盘导航与 301/404 通过"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
