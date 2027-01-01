#!/usr/bin/env node
import fs from "node:fs"
import path from "node:path"
import { fileURLToPath } from "node:url"
import {
  LEGACY_REDIRECTS,
  SITE_BASE_URL,
  STATIC_ENTRY_PATHS,
  EN_STATIC_ENTRY_PATHS,
  canonPath,
} from "../src/lib/route-manifest.mjs"

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..")
const args = process.argv.slice(2)
const distIndex = args.indexOf("--dist")
const DIST = path.resolve(ROOT, distIndex >= 0 ? args[distIndex + 1] : "dist")
const catalog = JSON.parse(fs.readFileSync(path.join(ROOT, "src", "data", "site-catalog.json"), "utf8"))

function fail(message) {
  console.error(`❌ verify_site: ${message}`)
  process.exit(1)
}

function walk(dir) {
  const out = []
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name)
    if (entry.isDirectory()) out.push(...walk(full))
    else out.push(full)
  }
  return out
}

const expectedPaths = new Set()
for (const route of STATIC_ENTRY_PATHS) expectedPaths.add(canonPath(route))
for (const series of catalog.series) {
  if (series.slug) expectedPaths.add(canonPath(`/series/${series.slug}`))
}
for (const trim of catalog.trims) {
  if (trim.detailPath) expectedPaths.add(canonPath(trim.detailPath))
}
for (const route of EN_STATIC_ENTRY_PATHS) expectedPaths.add(canonPath(route))
for (const trim of catalog.trims) {
  if (trim.detailPath) expectedPaths.add(canonPath(`/en${trim.detailPath}`))
}
const expectedPageCount = STATIC_ENTRY_PATHS.length + catalog.series.length + catalog.trims.length + EN_STATIC_ENTRY_PATHS.length + catalog.trims.length

if (expectedPaths.size !== expectedPageCount) {
  fail(`路由期望应为 ${expectedPageCount}（${STATIC_ENTRY_PATHS.length} 静态入口 + ${catalog.series.length} 车系 + ${catalog.trims.length} 车型），实际 ${expectedPaths.size}`)
}

const htmlFiles = walk(DIST)
  .filter((file) => file.endsWith(".html"))
  .map((file) => path.relative(DIST, file).split(path.sep).join("/"))
const indexedHtml = htmlFiles.filter((file) => file !== "404.html")

if (indexedHtml.length !== expectedPageCount) {
  fail(`HTML 页面应为 ${expectedPageCount} 个，另加 1 个 404.html；实际页面 ${indexedHtml.length}，404=${htmlFiles.includes("404.html")}`)
}
if (!htmlFiles.includes("404.html")) fail("缺少真实 404.html")

function fileForCanonical(route) {
  const normalized = canonPath(route)
  return normalized === "/" ? "index.html" : `${normalized.slice(1)}index.html`
}

const canonicalSet = new Set()
const forbiddenHtml = [
  [/a7s\.ai/i, "a7s.ai 第三方脚本残留"],
  [/DensityPick/i, "旧品牌 DensityPick 残留"],
  [/密度选车/, "旧品牌「密度选车」残留"],
  [/340\s*款/, "原型旧口径 340 款残留"],
  [/276\s*款/, "旧口径 276 款残留"],
]

for (const route of expectedPaths) {
  const file = fileForCanonical(route)
  if (!htmlFiles.includes(file)) fail(`缺少预渲染文件 ${file}`)
  const html = fs.readFileSync(path.join(DIST, file), "utf8")
  const canonical = html.match(/<link rel="canonical" href="([^"]+)"/i)?.[1]
  const expectedCanonical = `${SITE_BASE_URL}${route}`
  if (canonical !== expectedCanonical) {
    fail(`${file} canonical 不一致：${canonical ?? "缺失"} ≠ ${expectedCanonical}`)
  }
  if (canonicalSet.has(canonical)) fail(`重复 canonical：${canonical}`)
  const isEn = route === "/en" || route.startsWith("/en/")
  if (!html.includes(`<html lang="${isEn ? "en" : "zh-CN"}">`)) fail(`${file} <html lang> 不正确`)
  if (isEn) {
    if (!html.includes('hreflang="zh-CN"') || !html.includes('hreflang="en"')) fail(`${file} 缺少中英 hreflang 互链`)
    if (/\{\{[^}]+\}\}/.test(html)) fail(`${file} 残留模板占位符`)
  }
  canonicalSet.add(canonical)
  if (/<meta name="robots" content="[^"]*noindex/i.test(html)) fail(`${file} 可索引页面被标成 noindex`)
  if (!/<title>[^<]+<\/title>/i.test(html)) fail(`${file} 缺少 title`)
  if (!/<meta name="description" content="[^"]+"/i.test(html)) fail(`${file} 缺少 description`)
  if (!/<h1[\s>]/i.test(html)) fail(`${file} 缺少 h1`)
  if (!html.includes('<div id="root">') || !html.includes("<!--$-->")) {
    fail(`${file} 缺少可水合的 Suspense 服务端标记`)
  }
  if (!/<div id="root"><!--\$--><!DOCTYPE html>|<div id="root"><!--\$-->[\s\S]+<!--\/\$--><\/div>/i.test(html)) {
    fail(`${file} #root 为空或缺少完整 Suspense 边界`)
  }
  for (const [pattern, label] of forbiddenHtml) {
    if (pattern.test(html)) fail(`${file} 出现${label}`)
  }
  for (const match of html.matchAll(/<(?:script|link)\b[^>]*(?:src|href)="(https?:\/\/[^"]+)"/gi)) {
    if (/rel="(?:stylesheet|preload|modulepreload)"/i.test(match[0]) || /^<script/i.test(match[0])) {
      if (!match[1].startsWith(SITE_BASE_URL)) fail(`${file} 外链运行时资源：${match[1]}`)
    }
  }
  for (const match of html.matchAll(/(?:src|href)="(\/assets\/[^"]+)"/g)) {
    const asset = path.join(DIST, match[1].replace(/^\//, ""))
    if (!fs.existsSync(asset)) fail(`${file} 引用了不存在的资源 ${match[1]}`)
  }
}

const notFound = fs.readFileSync(path.join(DIST, "404.html"), "utf8")
if (/<link rel="canonical"/i.test(notFound)) fail("404.html 不应包含 canonical")
if (/<meta property="og:url"/i.test(notFound)) fail("404.html 不应包含 og:url")
if (!/<meta name="robots" content="noindex/i.test(notFound)) fail("404.html 缺少 noindex")
if (!/<title>[^<]+<\/title>/i.test(notFound)) fail("404.html 缺少 title")

const sitemap = fs.readFileSync(path.join(DIST, "sitemap.xml"), "utf8")
const locs = [...sitemap.matchAll(/<loc>([^<]+)<\/loc>/g)].map((match) => match[1])
if (locs.length !== expectedPageCount) fail(`sitemap 应为 ${expectedPageCount} 条，实际 ${locs.length}`)
const locSet = new Set(locs)
if (locSet.size !== locs.length) fail("sitemap 存在重复 URL")
for (const loc of canonicalSet) {
  if (!locSet.has(loc)) fail(`sitemap 缺少 ${loc}`)
}
for (const loc of locSet) {
  if (!canonicalSet.has(loc)) fail(`sitemap 多出 ${loc}`)
}

const redirectsManifest = JSON.parse(fs.readFileSync(path.join(DIST, "redirects.manifest.json"), "utf8"))
const redirects = fs
  .readFileSync(path.join(DIST, "_redirects"), "utf8")
  .split(/\r?\n/)
  .filter(Boolean)
  .map((line) => line.split(/\s+/))
if (redirects.length !== redirectsManifest.finalRedirects) {
  fail(`_redirects 行数 ${redirects.length} 与 manifest ${redirectsManifest.finalRedirects} 不一致`)
}
const redirectSources = new Set()
for (const [from, to, status] of redirects) {
  if (from === to) fail(`_redirects 自环 ${from}`)
  if (redirectSources.has(from)) fail(`_redirects 重复源 ${from}`)
  redirectSources.add(from)
  if (!to.endsWith("/")) fail(`_redirects 目标缺少规范尾斜杠（必须单跳） ${to}`)
  if (!expectedPaths.has(to)) fail(`_redirects 目标不是规范页面 ${to}`)
  if (status !== "301") fail(`_redirects 非 301 规则 ${from} → ${to}`)
}
for (const redirected of LEGACY_REDIRECTS) {
  if (!redirectSources.has(redirected.from)) fail(`_redirects 缺少固定路由 ${redirected.from}`)
}

const nginxMap = fs.readFileSync(path.join(DIST, "nginx", "redirects.map.conf"), "utf8")
const nginxServer = fs.readFileSync(path.join(DIST, "nginx", "redirects-server.conf"), "utf8")
if (!nginxMap.includes('"/market" "/rankings/"')) fail("Nginx map 缺少 /market → /rankings/")
if (!nginxServer.includes("$vm_redirect_target$is_args$args")) fail("Nginx server 片段未保留查询串")

console.log(JSON.stringify({
  indexedPages: indexedHtml.length,
  notFound: true,
  sitemapUrls: locs.length,
  redirects: redirects.length,
  selfLoopsRemoved: redirectsManifest.selfLoopsRemoved,
}))
