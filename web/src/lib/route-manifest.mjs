/**
 * 路由清单 —— route identity / canonical / chunk key 的唯一事实源（deep module）。
 *
 * App.tsx（<Routes>）、router.ts（预取 loaderForPath）、scripts/prerender.mjs
 * （routeKeyForPath + modulepreload）都从本清单读取同一组 route pattern 与 key，
 * 消除过去 canonPath / ROUTE_CHUNK / routeKeyForPath 三处逐字同步的负担与漂移。
 */
export const SITE_BASE_URL = "https://cdm.lessgo.top"

/** 规范 URL 路径：目录型页面一律带尾斜杠；必须与 canonical 序列化共用此函数。 */
export function canonPath(p) {
  if (!p || p === "/") return "/"
  return p.endsWith("/") ? p : p + "/"
}

/** canonical 绝对 URL（BASE 也从这里取，生产域名只有一个来源）。 */
export function canonicalUrl(p, base = SITE_BASE_URL) {
  return base + canonPath(p)
}

/** 语义详情路由（两个动态段，首段不得是旧数字 ID）。 */
export const DETAIL_PATH_RE = /^\/cars\/(?!c\d+(?:\/|$))[^/]+\/[^/]+$/
export const LEGACY_ID_PATH_RE = /^\/cars\/c\d+(?:\/|$)/

/**
 * 九个可索引的静态入口。动态车系、车型页面由数据另行展开。
 * 预渲染、sitemap、404 断言和页面数门禁都必须使用这一份清单。
 */
export const STATIC_ENTRY_PATHS = [
  "/",
  "/rankings",
  "/matrix",
  "/search",
  "/compare",
  "/method",
  "/series",
  "/model",
  "/k-rules",
]

/**
 * 固定 301 路由。它们不是可索引页面，不进入 sitemap。
 * 服务端 301 由构建脚本生成；App 内同样保留客户端兜底跳转。
 */
export const EN_DETAIL_PATH_RE = /^\/en\/cars\/(?!c\d+(?:\/|$))[^/]+\/[^/]+$/
export const EN_STATIC_ENTRY_PATHS = ["/en", "/en/rankings", "/en/method"]
export const EN_DETAIL_PATTERN = "/en/cars/:seriesSlug/:trimSlug"

export const LEGACY_REDIRECTS = [
  { from: "/market", to: "/rankings", status: 301 },
]

/**
 * 路由清单。每项：
 *   pattern   React Router 路径
 *   key       PageModules / ROUTE_CHUNK / 预取去重的唯一键
 *   chunk     Vite manifest 键（静态页源码；无 chunk 的为 null）
 *   match     URL → 是否命中该路由
 */
export const ROUTE_MANIFEST = [
  { key: "overview",     pattern: "/",                          chunk: "src/pages/overview.tsx",       match: (p) => p === "/" },
  { key: "rankings",     pattern: "/rankings",                  chunk: "src/pages/rankings.tsx",      match: (p) => p === "/rankings" },
  { key: "matrix",       pattern: "/matrix",                    chunk: "src/pages/matrix.tsx",         match: (p) => p === "/matrix" },
  { key: "search",       pattern: "/search",                    chunk: "src/pages/search.tsx",         match: (p) => p === "/search" },
  { key: "carDetail",    pattern: "/cars/:seriesSlug/:trimSlug", chunk: "src/pages/car-detail.tsx",    match: (p) => DETAIL_PATH_RE.test(p) },
  { key: "compare",      pattern: "/compare",                   chunk: "src/pages/compare.tsx",       match: (p) => p === "/compare" },
  { key: "model",        pattern: "/model",                     chunk: "src/pages/model.tsx",         match: (p) => p === "/model" },
  { key: "kRules",       pattern: "/k-rules",                   chunk: "src/pages/k-rules.tsx",       match: (p) => p === "/k-rules" },
  { key: "method",       pattern: "/method",                    chunk: "src/pages/method.tsx",        match: (p) => p === "/method" },
  { key: "seriesIndex",  pattern: "/series",                    chunk: "src/pages/series-index.tsx",  match: (p) => p === "/series" || p === "/series/" },
  { key: "seriesDetail", pattern: "/series/:key",               chunk: "src/pages/series-detail.tsx", match: (p) => p.startsWith("/series/") },
  { key: "trimDetail",   pattern: "/trim/:id",                  chunk: "src/pages/trim-detail.tsx",   match: (p) => p.startsWith("/trim/") },
  { key: "enOverview",   pattern: "/en",                         chunk: "src/pages/en-pages.tsx",       match: (p) => p === "/en" || p === "/en/" },
  { key: "enRankings",   pattern: "/en/rankings",                chunk: "src/pages/en-pages.tsx",       match: (p) => p === "/en/rankings" || p === "/en/rankings/" },
  { key: "enCarDetail",  pattern: "/en/cars/:seriesSlug/:trimSlug", chunk: "src/pages/en-pages.tsx",    match: (p) => EN_DETAIL_PATH_RE.test(p) },
  { key: "enMethod",     pattern: "/en/method",                  chunk: "src/pages/en-pages.tsx",       match: (p) => p === "/en/method" || p === "/en/method/" },
]

/** URL → route key；null = 404 / 无需额外预取。 */
export function routeKeyForPath(pathname) {
  const p = String(pathname).replace(/\/+$/, "") || "/"
  if (p === "/series") return "seriesIndex"
  for (const route of ROUTE_MANIFEST) {
    if (route.match(p)) return route.key
  }
  return null
}

/** 固定重定向的唯一查询入口；未命中返回 null。 */
export function redirectForPath(pathname) {
  const p = String(pathname).replace(/\/+$/, "") || "/"
  return LEGACY_REDIRECTS.find((redirect) => redirect.from === p) ?? null
}

/** route key → Vite manifest 键；null = 无需 preload。 */
export function chunkKeyForRoute(key) {
  return ROUTE_MANIFEST.find((r) => r.key === key)?.chunk ?? null
}
