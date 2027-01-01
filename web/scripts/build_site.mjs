#!/usr/bin/env node
import crypto from "node:crypto"
import fs from "node:fs"
import path from "node:path"
import { spawnSync } from "node:child_process"
import { EN_STATIC_ENTRY_PATHS } from "../src/lib/route-manifest.mjs"
import { fileURLToPath } from "node:url"

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..")
const DIST = path.join(ROOT, "dist")
const PRERENDER = path.join(ROOT, "dist-prerender")
const ARTIFACT = path.join(ROOT, "dist-artifact")
const BUILDER_VERSION = "1.0.0"

function run(label, command, args) {
  console.log(`\n[build:site] ${label}`)
  const result = spawnSync(command, args, { cwd: ROOT, stdio: "inherit", env: process.env })
  if (result.error) throw result.error
  if (result.status !== 0) throw new Error(`${label} 失败（exit ${result.status}）`)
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

function mergeTrees(from, to) {
  for (const source of walk(from)) {
    const rel = path.relative(from, source)
    const target = path.join(to, rel)
    fs.mkdirSync(path.dirname(target), { recursive: true })
    if (fs.existsSync(target)) {
      const left = fs.readFileSync(source)
      const right = fs.readFileSync(target)
      if (!left.equals(right)) {
        // Vite 只产出 SPA 入口 index.html；预渲染首页必须接管它。
        // 这是唯一允许的确定性覆盖，其余同名不同内容都属于冲突。
        if (rel === "index.html") {
          fs.copyFileSync(source, target)
          continue
        }
        throw new Error(`构建产物冲突：${rel} 在 Vite 与 prerender 中内容不同`)
      }
      continue
    }
    fs.copyFileSync(source, target)
  }
}

function sha256(file) {
  return crypto.createHash("sha256").update(fs.readFileSync(file)).digest("hex")
}

function git(args) {
  const result = spawnSync("git", args, { cwd: ROOT, encoding: "utf8" })
  return result.status === 0 ? result.stdout.trim() : null
}

const node = process.execPath
const bin = (name) => path.join(ROOT, "node_modules", ".bin", name)

run("校验发布锁与数据绑定", node, ["scripts/sync_release.mjs", "--check"])
run("校验发布数据", node, ["scripts/validate_data.mjs"])
run("生成 Ant 静态样式", node, ["scripts/gen-antd-css.mjs"])
run("TypeScript 检查", bin("tsc"), ["-b", "--pretty", "false"])
run("Vite 构建", bin("vite"), ["build"])
run("预渲染规范页面", node, ["scripts/prerender.mjs"])

console.log("\n[build:site] 合并构建产物（冲突即失败）")
mergeTrees(PRERENDER, DIST)

run("生成重定向与 Nginx 片段", node, ["scripts/generate_redirects.mjs", "--out", "dist"])
run("生成 CSP 与安全头", node, ["scripts/generate_security_headers.mjs", "--dist", "dist"])
run("验证路由、SEO、404 与资源", node, ["scripts/verify_site.mjs", "--dist", "dist"])

const release = JSON.parse(fs.readFileSync(path.join(ROOT, "src", "data", "release.manifest.json"), "utf8"))
const catalog = JSON.parse(fs.readFileSync(path.join(ROOT, "src", "data", "site-catalog.json"), "utf8"))
const commit = git(["rev-parse", "HEAD"]) ?? "unknown"
const shortCommit = commit === "unknown" ? commit : commit.slice(0, 12)
const now = new Date()
const buildId = process.env.GITHUB_RUN_ID
  ? `${release.release_id}-${shortCommit}-run${process.env.GITHUB_RUN_ID}`
  : `${release.release_id}-${shortCommit}-${now.toISOString().replace(/[-:.TZ]/g, "").slice(0, 14)}`

const STATIC_ENTRIES = 9
const seriesCount = catalog.series.length
const trimCount = catalog.trims.length
const enRouteCount = EN_STATIC_ENTRY_PATHS.length + trimCount
const routeCount = STATIC_ENTRIES + seriesCount + trimCount + enRouteCount

// 白名单打包：只允许站点页面、哈希资源、公开静态文件、Nginx 片段与构建元数据进入制品。
const SITE_FILES_EXACT = new Set([
  "404.html",
  "sitemap.xml",
  "robots.txt",
  "favicon.svg",
  "icons.svg",
  "og-home.png",
  "og-generic.png",
])
const NGINX_FILES = new Set([
  "nginx/redirects.map.conf",
  "nginx/redirects-server.conf",
  "nginx/security-headers.conf",
  "nginx/hsts.conf",
])
const IGNORED_BUILD_FILES = new Set([
  ".vite/manifest.json",
  "_redirects",
  "redirects.manifest.json",
])

function isWhitelistedSiteFile(rel) {
  if (rel.startsWith("assets/")) {
    return !rel.includes("/.") && !rel.endsWith(".map") && !/(\.env|\.pem|\.key|sourcemap)/i.test(rel)
  }
  if (rel === "index.html") return true
  if (rel.endsWith("/index.html") && !rel.split("/").includes("..")) return true
  return SITE_FILES_EXACT.has(rel)
}

fs.rmSync(ARTIFACT, { recursive: true, force: true })
const files = {}
let htmlIndexCount = 0
for (const file of walk(DIST).sort()) {
  const rel = path.relative(DIST, file).split(path.sep).join("/")
  if (rel === "build-info.json" || IGNORED_BUILD_FILES.has(rel)) continue
  const stat = fs.statSync(file)
  if (NGINX_FILES.has(rel)) {
    const target = path.join(ARTIFACT, rel)
    fs.mkdirSync(path.dirname(target), { recursive: true })
    fs.copyFileSync(file, target)
    files[rel] = { sha256: sha256(file), bytes: stat.size }
    continue
  }
  if (!isWhitelistedSiteFile(rel)) {
    throw new Error(`制品白名单外文件：${rel}`)
  }
  if (rel === "index.html" || rel.endsWith("/index.html")) htmlIndexCount += 1
  const target = path.join(ARTIFACT, "site", rel)
  fs.mkdirSync(path.dirname(target), { recursive: true })
  fs.copyFileSync(file, target)
  files[`site/${rel}`] = { sha256: sha256(file), bytes: stat.size }
}
if (htmlIndexCount !== routeCount) {
  throw new Error(`可索引页面数 ${htmlIndexCount} 与 route_count ${routeCount}（中文 9 + ${seriesCount} 车系 + ${trimCount} 车型 + 英文 ${enRouteCount}）不一致`)
}
if (!fs.existsSync(path.join(ARTIFACT, "site", "404.html"))) {
  throw new Error("制品缺少 site/404.html")
}
for (const required of NGINX_FILES) {
  if (!fs.existsSync(path.join(ARTIFACT, required))) throw new Error(`制品缺少 ${required}`)
}

const buildInfo = {
  schema_version: 1,
  build_id: buildId,
  release_id: release.release_id,
  model_version: release.model_version,
  baseline_version: release.baseline_version,
  data_snapshot_version: release.data_snapshot_version,
  release_model_commit: release.model_commit,
  deploy_commit: commit,
  built_at: now.toISOString(),
  builder_version: BUILDER_VERSION,
  generator_version: release.generator_version,
  results_sha256: release.results_sha256,
  route_count: routeCount,
  not_found_count: 1,
  static_entries: STATIC_ENTRIES,
  en_route_count: enRouteCount,
  en_static_entries: EN_STATIC_ENTRY_PATHS.length,
  series_count: seriesCount,
  trim_count: trimCount,
  file_count: Object.keys(files).length,
  files,
}
const buildInfoText = JSON.stringify(buildInfo, null, 2) + "\n"
fs.writeFileSync(path.join(DIST, "build-info.json"), buildInfoText, "utf8")
fs.writeFileSync(path.join(ARTIFACT, "site", "build-info.json"), buildInfoText, "utf8")
fs.writeFileSync(path.join(ARTIFACT, "build-info.json"), buildInfoText, "utf8")

const manifestFiles = [
  ...Object.keys(files),
  "site/build-info.json",
  "build-info.json",
].sort()
const manifestLines = manifestFiles.map((rel) => `${sha256(path.join(ARTIFACT, rel))}  ${rel}`)
fs.writeFileSync(path.join(ARTIFACT, "manifest.sha256"), manifestLines.join("\n") + "\n", "utf8")

console.log(`\n✅ build:site 完成：${buildId}，${buildInfo.file_count} 个文件，${routeCount} 个可索引页面；白名单制品 ${manifestFiles.length} 个文件（${ARTIFACT}）。`)
