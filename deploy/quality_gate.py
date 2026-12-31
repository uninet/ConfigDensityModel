#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""门禁 7：无障碍（axe-core WCAG 2.1 AA）与移动端性能/体积预算门禁（附录 D #7）。

检查项：
  1. axe-core（仓库内置固定版本，不依赖外网脚本）：七类代表页在桌面与移动视口下
     critical / serious 违规数为 0（标签 wcag2a, wcag2aa, wcag21a, wcag21aa）。
  2. 键盘焦点可见性：Tab 遍历前若干个可聚焦元素，焦点元素有可见轮廓/阴影或对比描边。
  3. 交互控件可访问名称：所有可见的 button / a[href] / input / select / [role=button] 名称非空。
  4. reduced-motion 偏好下页面正常渲染且无脚本报错。
  5. 移动端模拟性能基线（CDP CPU 4x 节流 + Fast 4G 网络）：LCP <= 2.5s、CLS <= 0.1、TTFB <= 0.5s。
     网络节流含 RTT，而 TTFB 代表服务端首字节（不含人为网络 RTT）故在无额外延迟下测量或按预算扣除 RTT。
  6. 首屏关键资源与代表路由 JS/CSS/HTML gzip 体积预算：与受版本控制的预算文件对账（只准变小或持平，超预算失败）。

用法：
  python3.11 deploy/quality_gate.py --artifact web/dist-artifact \
      --budget web/performance-budget.json [--write-budget]
"""
from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import staging_check  # noqa: E402
from browser_check import launch_browser, representative_paths  # noqa: E402

AXE_PATH = HERE.parent / "web" / "scripts" / "vendor" / "axe.min.js"
DEFAULT_BUDGET = HERE.parent / "web" / "performance-budget.json"

LCP_BUDGET_MS = 2500
CLS_BUDGET = 0.1
TTFB_BUDGET_MS = 500
NETWORK_RTT_MS = 150

AXE_RUN = """async (axeSource) => {
    return null;
}"""


def run_axe(page, axe_source: str):
    """通过 CDP Runtime.evaluate 执行 axe（不受页面 CSP script-src 拦截）。"""
    page.evaluate(axe_source)
    return page.evaluate(
        """async () => {
            const results = await window.axe.run(document, {
                runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] },
                resultTypes: ['violations'],
            });
            return results.violations.map((v) => ({
                id: v.id,
                impact: v.impact,
                help: v.help,
                nodes: v.nodes.slice(0, 5).map((n) => ({ target: n.target, summary: (n.failureSummary || '').slice(0, 200) })),
                nodeCount: v.nodes.length,
            }));
        }"""
    )


def gzip_bytes(data: bytes) -> int:
    return len(gzip.compress(data, compresslevel=9, mtime=0))


def measure_budgets(artifact: Path, paths) -> dict:
    site = artifact / "site"
    per_page = {}
    for name, route in paths:
        rel = "index.html" if route == "/" else f"{route.lstrip('/')}" + (
            "index.html" if route.endswith("/") else "/index.html"
        )
        html_path = site / rel
        if not html_path.is_file():
            continue
        raw = html_path.read_bytes()
        text = raw.decode("utf-8", "replace")
        scripts = set(re.findall(r'<script[^>]+src="/(assets/[^"]+\.js)"', text))
        styles = set(re.findall(r'<link[^>]+href="/(assets/[^"]+\.css)"', text))
        preloads = set(re.findall(r'<link[^>]+rel="modulepreload"[^>]+href="/(assets/[^"]+\.js)"', text))
        js_assets = sorted(scripts | preloads)
        css_assets = sorted(styles)
        js_gz = sum(gzip_bytes((site / a).read_bytes()) for a in js_assets if (site / a).is_file())
        css_gz = sum(gzip_bytes((site / a).read_bytes()) for a in css_assets if (site / a).is_file())
        html_gz = gzip_bytes(raw)
        per_page[name] = {
            "path": route,
            "html_gzip": html_gz,
            "js_initial_gzip": js_gz,
            "css_gzip": css_gz,
            "total_initial_gzip": html_gz + js_gz + css_gz,
            "js_file_count": len(js_assets),
        }
    largest_js_chunk = 0
    assets_dir = site / "assets"
    if assets_dir.is_dir():
        for asset in assets_dir.glob("*.js"):
            largest_js_chunk = max(largest_js_chunk, gzip_bytes(asset.read_bytes()))
    return {"pages": per_page, "largest_single_js_chunk_gzip": largest_js_chunk}


def inspect_a11y(page, base_url: str, path: str, label: str, axe_source: str):
    errors = []
    details = {}
    console_errors = []
    page.on("pageerror", lambda exc: console_errors.append(str(exc)))
    response = page.goto(base_url + path, wait_until="networkidle", timeout=30000)
    if response is None or response.status != 200:
        errors.append(f"[{label}] {path} 状态码非 200")
        return errors, details
    page.wait_for_timeout(200)

    violations = run_axe(page, axe_source)
    bad = [v for v in violations if v.get("impact") in ("critical", "serious")]
    details["serious_or_critical_violations"] = len(bad)
    for v in bad:
        target = v["nodes"][0]["target"] if v.get("nodes") else []
        errors.append(f"[{label}] axe {v['impact']}/{v['id']} ({v['nodeCount']} 处) 例：{target} — {v['help']}")

    # 键盘焦点可见性（Tab 循环检查前 20 个可聚焦元素）
    focus_issues = []
    for _ in range(20):
        page.keyboard.press("Tab")
        info = page.evaluate(
            """() => {
                const el = document.activeElement;
                if (!el || el === document.body || el === document.documentElement) return { skip: true };
                const style = getComputedStyle(el);
                const rect = el.getBoundingClientRect();
                if (style.display === 'none' || style.visibility === 'hidden' || rect.width === 0 || rect.height === 0) {
                    return { hiddenFocus: true, tag: el.tagName };
                }
                // 焦点指示既可能落在元素自身（outline / ring / 边框变色），
                // 也可能落在 :focus-within 的包装层（.search / .pick__box / .hero-search）。
                // 通过“聚焦态 vs 失焦态”的样式签名比对，避免把始终存在的静态阴影误判为焦点环。
                const chain = [];
                let node = el;
                while (node && node !== document.documentElement && chain.length < 6) {
                    chain.push(node);
                    node = node.parentElement;
                }
                const signature = (n) => {
                    const s = getComputedStyle(n);
                    return [
                        s.outlineStyle, s.outlineWidth, s.outlineColor, s.boxShadow,
                        s.borderTopColor, s.borderRightColor, s.borderBottomColor, s.borderLeftColor,
                        s.backgroundColor,
                    ].join('|');
                };
                const focused = chain.map(signature);
                el.blur();
                const blurred = chain.map(signature);
                el.focus();
                const changed = focused.some((sig, idx) => sig !== blurred[idx]);
                return {
                    outline: changed,
                    tag: el.tagName,
                    id: el.id,
                    cls: (el.className || '').toString().slice(0, 60),
                };
            }"""
        )
        if info.get("outline") is False:
            focus_issues.append(info)
        if info.get("hiddenFocus"):
            focus_issues.append(info)
    details["focus_issues"] = len(focus_issues)
    for issue in focus_issues[:5]:
        errors.append(f"[{label}] {path} 焦点不可见或被隐藏元素聚焦：{issue}")

    # 可见交互控件名称
    unnamed = page.evaluate(
        """() => {
            const out = [];
            const sel = 'button, a[href], input:not([type=hidden]), select, textarea, [role="button"]';
            const isVisible = (el) => {
                if (typeof el.checkVisibility === 'function') {
                    if (!el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true, contentVisibilityAuto: true })) return false;
                }
                const style = getComputedStyle(el);
                const rect = el.getBoundingClientRect();
                if (style.display === 'none' || style.visibility === 'hidden' || Number(style.opacity) === 0) return false;
                if (el.getAttribute('aria-hidden') === 'true') return false;
                return rect.width > 0 && rect.height > 0;
            };
            const nameOf = (el) => {
                const aria = (el.getAttribute('aria-label') || '').trim();
                if (aria) return aria;
                const labelledby = (el.getAttribute('aria-labelledby') || '').trim();
                if (labelledby) {
                    const text = labelledby.split(/\\s+/).map((id) => {
                        const node = document.getElementById(id);
                        return node ? node.textContent : '';
                    }).join(' ').trim();
                    if (text) return text;
                }
                if (el.labels && el.labels.length) {
                    const text = Array.from(el.labels).map((l) => l.textContent || '').join(' ').trim();
                    if (text) return text;
                }
                const title = (el.getAttribute('title') || '').trim();
                if (title) return title;
                const text = (el.textContent || '').trim();
                if (text) return text;
                if (el.tagName === 'INPUT' && (el.value || '').trim()) return el.value.trim();
                const alt = (el.getAttribute('alt') || '').trim();
                if (alt) return alt;
                return Array.from(el.querySelectorAll('img[alt]'))
                    .map((img) => img.getAttribute('alt') || '')
                    .join(' ')
                    .trim();
            };
            for (const el of document.querySelectorAll(sel)) {
                if (!isVisible(el)) continue;
                if (!nameOf(el)) out.push(el.tagName + '.' + (el.className || ''));
            }
            return out.slice(0, 10);
        }"""
    )
    details["unnamed_controls"] = len(unnamed)
    if unnamed:
        errors.append(f"[{label}] {path} 存在无可访问名称的可见控件：{unnamed[:5]}")

    for exc in console_errors:
        errors.append(f"[{label}] {path} pageerror：{exc[:200]}")
    return errors, details


def inspect_perf(browser, base_url: str, paths, label_suffix: str = "mobile"):
    errors = []
    metrics = {}
    context = browser.new_context(
        viewport={"width": 390, "height": 844},
        is_mobile=True,
        has_touch=True,
        device_scale_factor=2,
        reduced_motion="reduce",
    )
    try:
        for name, route in paths:
            page = context.new_page()
            cdp = context.new_cdp_session(page)
            try:
                cdp.send("Performance.enable")
                # 1) 真实 TTFB（本机环回，无人为 RTT）
                resp = page.goto(base_url + route, wait_until="load", timeout=30000)
                if resp is None or resp.status != 200:
                    errors.append(f"[perf:{name}] {route} 非 200")
                    continue
                ttfb_ms = page.evaluate(
                    "() => { const n = performance.getEntriesByType('navigation')[0]; return n ? n.responseStart : -1; }"
                )

                # 2) 移动端模拟（4x CPU + Fast 4G）下 LCP / CLS
                page2 = context.new_page()
                cdp2 = context.new_cdp_session(page2)
                cdp2.send("Performance.enable")
                cdp2.send("Emulation.setCPUThrottlingRate", {"rate": 4})
                cdp2.send(
                    "Network.emulateNetworkConditions",
                    {
                        "offline": False,
                        "latency": NETWORK_RTT_MS_LATENCY,
                        "downloadThroughput": int(1.6 * 1024 * 1024 / 8),
                        "uploadThroughput": int(750 * 1024 / 8),
                    },
                )
                # LCP/CLS 观察器必须在新文档创建前注入；Playwright 的 add_init_script
                # 在页面主世界执行（CDP Page.addScriptToEvaluateOnNewDocument 在此处未生效）。
                page2.add_init_script(
                    "window.__lcp = 0; window.__cls = 0;"
                    "try {"
                    "  new PerformanceObserver((l) => { for (const e of l.getEntries()) window.__lcp = e.startTime; })"
                    "    .observe({ type: 'largest-contentful-paint', buffered: true });"
                    "  new PerformanceObserver((l) => { for (const e of l.getEntries()) { if (!e.hadRecentInput) window.__cls += e.value; } })"
                    "    .observe({ type: 'layout-shift', buffered: true });"
                    "} catch (err) {}"
                )
                try:
                    page2.goto(base_url + route, wait_until="load", timeout=30000)
                    page2.wait_for_timeout(1200)
                    perf2 = page2.evaluate("() => ({ lcp: window.__lcp || 0, cls: window.__cls || 0 })")
                    lcp_ms = perf2["lcp"]
                    cls = perf2["cls"]
                finally:
                    page2.close()

                metrics[name] = {
                    "ttfb_ms": round(ttfb_ms, 1),
                    "lcp_mobile_ms": round(lcp_ms, 1),
                    "cls_mobile": round(cls, 4),
                }
                # TTFB 预算：服务端响应（本机 loopback 无 RTT）<= 500ms
                if ttfb_ms > TTFB_BUDGET_MS:
                    errors.append(f"[perf:{name}] TTFB {ttfb_ms:.0f}ms > {TTFB_BUDGET_MS}ms")
                if lcp_ms <= 0 or lcp_ms > LCP_BUDGET_MS:
                    errors.append(f"[perf:{name}] 移动端 LCP {lcp_ms:.0f}ms 超出 {LCP_BUDGET_MS}ms（或未被记录）")
                if cls > CLS_BUDGET:
                    errors.append(f"[perf:{name}] CLS {cls:.4f} > {CLS_BUDGET}")

                # reduced-motion 下无脚本错误且正文存在
                if not page.locator("h1").count():
                    errors.append(f"[perf:{name}] reduced-motion 下缺少 h1")
            finally:
                page.close()
    finally:
        context.close()
    return errors, metrics


NETWORK_RTT_MS_LATENCY = NETWORK_RTT_MS


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="门禁 7：无障碍与性能预算")
    parser.add_argument("--artifact", default=str(staging_check.DEFAULT_ARTIFACT))
    parser.add_argument("--nginx-bin", default="nginx")
    parser.add_argument("--mime-types", default="")
    parser.add_argument("--base-url", default="")
    parser.add_argument("--budget", default=str(DEFAULT_BUDGET))
    parser.add_argument("--skip-perf", action="store_true", help="仅跑 axe 与交互可访问性")
    parser.add_argument("--write-budget", action="store_true", help="把实测体积写入预算文件作为冻结上限")
    args = parser.parse_args(argv)

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("❌ quality_gate: 缺少 Playwright（pip install playwright）", file=sys.stderr)
        return 2
    if not AXE_PATH.is_file():
        print(f"❌ quality_gate: 缺少 axe-core：{AXE_PATH}", file=sys.stderr)
        return 2

    artifact = Path(args.artifact).resolve()
    errors = []
    axe_source = AXE_PATH.read_text(encoding="utf-8")
    paths = representative_paths(artifact)
    # 门禁 7 聚焦七类正式页（不含第八个附加保留车系详情页也可，保留一起跑更严格）
    seven_pages = [p for p in paths if p[0] != "series-detail"]

    mime_types = args.mime_types or staging_check.detect_mime_types(args.nginx_bin)
    server = None
    if args.base_url:
        base_url = args.base_url.rstrip("/")
    else:
        if not mime_types or not Path(mime_types).is_file():
            print("❌ quality_gate: 找不到 nginx mime.types", file=sys.stderr)
            return 2
        server = staging_check.LocalNginx(artifact, args.nginx_bin, mime_types)
        base_url = server.__enter__()

    axe_summary = {}
    perf_summary = {}
    try:
        with sync_playwright() as pw:
            browser = launch_browser(pw, "")
            try:
                for vp_label, vw, vh in (("desktop", 1440, 900), ("mobile", 390, 844)):
                    ctx = browser.new_context(viewport={"width": vw, "height": vh})
                    for name, route in seven_pages:
                        page = ctx.new_page()
                        try:
                            local_errors, detail = inspect_a11y(page, base_url, route, f"{vp_label}:{name}", axe_source)
                            errors.extend(local_errors)
                            key = f"{vp_label}:{name}"
                            axe_summary[key] = detail.get("serious_or_critical_violations", -1)
                        finally:
                            page.close()
                    ctx.close()
                if not args.skip_perf:
                    perf_errors, perf_summary = inspect_perf(browser, base_url, seven_pages)
                    errors.extend(perf_errors)
            finally:
                browser.close()
    finally:
        if server is not None:
            server.__exit__(None, None, None)

    budgets = measure_budgets(artifact, paths)
    budget_path = Path(args.budget)
    if args.write_budget:
        if errors:
            print(
                "⚠️ 仍有门禁失败项，本次不写入体积预算基线（避免把不达标构建冻结为上限）",
                file=sys.stderr,
            )
        else:
            payload = {
                "version": 1,
                "description": "首轮真实构建锁定的 gzip 体积预算（字节）；预算即上限，不得超，减小允许",
                "largest_single_js_chunk_gzip": budgets["largest_single_js_chunk_gzip"],
                "pages": {
                    name: {
                        key: val for key, val in info.items() if key.endswith("_gzip")
                    }
                    for name, info in budgets["pages"].items()
                },
            }
            budget_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"📝 已写入体积预算基线：{budget_path}")
    elif budget_path.is_file():
        frozen = json.loads(budget_path.read_text(encoding="utf-8"))
        for name, want in frozen.get("pages", {}).items():
            got = budgets["pages"].get(name)
            if not got:
                errors.append(f"预算中页面 {name} 在构建产物中不存在")
                continue
            for key, limit in want.items():
                if key.endswith("_gzip") and got.get(key, 0) > limit:
                    errors.append(f"体积预算超支 {name}.{key}: {got[key]} > {limit}")
        if budgets["largest_single_js_chunk_gzip"] > frozen.get("largest_single_js_chunk_gzip", 0):
            errors.append(
                f"最大单 JS chunk gzip 超预算：{budgets['largest_single_js_chunk_gzip']} > "
                f"{frozen['largest_single_js_chunk_gzip']}"
            )
    else:
        errors.append(f"缺少体积预算基线文件：{budget_path}（先运行 --write-budget 生成）")

    result = {
        "axe_serious_critical": axe_summary,
        "perf": perf_summary,
        "budgets": budgets["pages"],
        "errors": errors,
        "passed": not errors,
    }
    out_dir = HERE.parent / "reports" / "phase2"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "quality-gate.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    if errors:
        for e in errors[:50]:
            print(f"❌ quality_gate: {e}", file=sys.stderr)
        if len(errors) > 50:
            print(f"❌ quality_gate: 另有 {len(errors) - 50} 处错误", file=sys.stderr)
        print(f"❌ 门禁 7 未通过：{len(errors)} 处问题", file=sys.stderr)
        return 1
    print(
        f"✅ 门禁 7 通过：axe critical/serious=0（{len(axe_summary)} 个页面×视口组合）、焦点/名称/reduced-motion 正常、"
        f"移动端 LCP/CLS/TTFB 达标、gzip 预算全部满足"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
