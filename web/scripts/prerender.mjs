/**
 * 构建期预渲染：把 shadcn SPA 的语义化路由渲染成静态 HTML 到 dist-prerender/。
 *
 * - 复用 Vite ssrLoadModule 加载 TSX（含 @ 别名、CSS 自动忽略），不新建第三套 UI。
 * - 数据源：src/data/site-catalog.json（46 车系 / 276 打分版本 / 0 占位）。
 * - P0 SEO：详情 URL 一律 /cars/{seriesSlug}/{trimSlug} 英文语义化路径，
 *   禁止 /cars/c171 数字 ID；车系页 /series/{seriesSlug}；legacy /cars/:id、
 *   /trim/:legacySlug 只由 public/_redirects 与前端 Navigate 301，不预渲染正文。
 * - 每页注入独立 title / description(150-160) / canonical / OG 四件套 / JSON-LD。
 * - 得分介绍文本（src/data/score-intros.json，276 条）双通道进入静态页：
 *   ① 可抓取 HTML —— 由 series/car 详情页 SSR 的 ScoreIntroSection
 *      渲染为可见正文（data-testid="score-intro-text"），非悬浮/图片/JS 注入；
 *   ② JSON-LD —— 本脚本把同一条 intro.text 写入 description/articleBody 字段，
 *      使搜索引擎与富媒体解析器可在结构化数据中读到逐字段生成的解读。
 *   关联口径复用 @/lib/score-intro 的 introForTrimSlug（车系/详情正文同源），
 *   与前端展示层完全同源，绝不另写一套匹配逻辑（LG-14：不命中即不写，不猜测）。
 * - 13 款补评分车已升为正式版本，均有英文 slug 与 /cars/ 详情路径，正常收录。
 * - sitemap 328 条绝对 URL（46 车系 + 276 详情 + 6 静态），与 sitemap-gen.mjs 一致。
 * - 幂等：每次先清空输出目录再写。
 */
import fs from "node:fs/promises"
import path from "node:path"
import { fileURLToPath } from "node:url"
import { createServer } from "vite"
import React from "react"
// T1：改用 renderToString 而非 renderToStaticMarkup。
// 实测（scripts/probe-t1-variant-d.mjs）：renderToStaticMarkup 会把 Suspense 的
// `<!--$-->` / `<!--/$-->` 边界注释吞掉，客户端同一棵树 hydrateRoot 时找不到边界，
// 即使子组件同步就位也判 mismatch（React #418）并丢弃整棵服务端 DOM 重画——
// 这正是「正文已可见 → h1 消失 → h1 回来」的闪断。renderToString 保留边界注释，
// 同一棵树水合零报错、服务端节点存活、零翻转。
import { renderToString } from "react-dom/server"
import { StaticRouter } from "react-router"

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..")
import {
  canonPath, chunkKeyForRoute, routeKeyForPath,
  DETAIL_PATH_RE, LEGACY_ID_PATH_RE, SITE_BASE_URL as BASE,
  STATIC_ENTRY_PATHS,
  EN_STATIC_ENTRY_PATHS,
  EN_DETAIL_PATH_RE,
} from "../src/lib/route-manifest.mjs"
const OUT = path.join(ROOT, "dist-prerender")
const DIST_INDEX = path.join(ROOT, "dist", "index.html")
/**
 * G3：robots.txt 的内容真源是 public/robots.txt，本脚本只负责原样搬运到 OUT。
 *
 * 为什么必须搬：deploy.sh 的 5/6 步是 `cp -R dist/. STAGE` 再 `cp -R dist-prerender/. STAGE`，
 * vite build 已经把 public/ 拷进 dist/，于是 dist/robots.txt（public 原样）先落到 STAGE，
 * 紧接着被 dist-prerender/robots.txt 覆盖。旧版这里写死 3 行模板（无 Disallow: /api/、
 * /admin/），覆盖后线上 robots.txt 就丢了这两条声明——public/ 里的声明形同虚设。
 * 改成读真源后两份文件不可能分叉；真的分叉了（有人改了 public 的 Sitemap 却忘了 BASE）
 * 就在构建期直接报错，而不是悄悄产出不一致的 robots.txt。
 */
const ROBOTS_SRC = path.join(ROOT, "public", "robots.txt")
const SITE = "Valuemoto"

function esc(s) {
  return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;")
}
/**
 * C2/t37：title / description / canonical / JSON-LD 的单一真源已上移到
 * app/src/components/app-shell.tsx 的 metaFor（运行时与静态预渲染共用）。
 * 本脚本不再自有 makeTitle / makeDescription / FILLERS —— 旧实现用 FILLERS
 * 凑字到 150+ 字截 159，与运行时 metaFor 逐路由产出不同的标题/描述（t21 实测
 * title 310/328、desc 328/328 分裂），是双生成器漂移的根因，已删除。
 *
 * headFor 现在只做「把 metaFor 结果序列化成 HTML 标签」的纯渲染，不再生成任何
 * meta 内容。meta.canonical 已是绝对 URL（metaFor 产出），无需再拼 BASE。
 */
function headFor({ title, description, canonical, ogImage, jsonld, robots, noCanonical, alternateZh, alternateEn }) {
  const canonicalUrl = canonical || BASE + canonPath("/")
  const og = ogImage || `${BASE}/og-generic.png`
  return [
    '<meta charset="UTF-8" />',
    '<meta name="viewport" content="width=device-width, initial-scale=1.0" />',
    `<title>${esc(title)}</title>`,
    `<meta name="description" content="${esc(description)}" />`,
    noCanonical ? "" : `<link rel="canonical" href="${esc(canonicalUrl)}" />`,
    !noCanonical && alternateZh ? `<link rel="alternate" hreflang="zh-CN" href="${esc(alternateZh)}" />` : "",
    !noCanonical && alternateEn ? `<link rel="alternate" hreflang="en" href="${esc(alternateEn)}" />` : "",
    !noCanonical && alternateZh ? `<link rel="alternate" hreflang="x-default" href="${esc(alternateZh)}" />` : "",
    robots ? `<meta name="robots" content="${esc(robots)}" />` : "",
    '<meta property="og:type" content="website" />',
    noCanonical ? "" : `<meta property="og:url" content="${esc(canonicalUrl)}" />`,
    `<meta property="og:site_name" content="${esc(SITE)}" />`,
    `<meta property="og:title" content="${esc(title)}" />`,
    `<meta property="og:description" content="${esc(description)}" />`,
    `<meta property="og:image" content="${esc(og)}" />`,
    '<meta property="og:image:type" content="image/png" />',
    '<meta property="og:image:width" content="1200" />',
    '<meta property="og:image:height" content="630" />',
    '<meta name="twitter:card" content="summary_large_image" />',
    `<meta name="twitter:image" content="${esc(og)}" />`,
    jsonld ? `<script type="application/ld+json">${JSON.stringify(jsonld).replace(/</g, "\\u003c")}</script>` : "",
  ].filter(Boolean).join("\n    ")
}

/**
 * 语义化详情路由的唯一模式（与 App.tsx 的
 * `path="/cars/:seriesSlug/:trimSlug"` 同形）。预渲染据此校验每条
 * detailPath，避免数字 ID 路径（/cars/c171）被静默渲染成正文。
 */
const DETAIL_ROUTE_PATTERN = "/cars/:seriesSlug/:trimSlug"
// slug 允许字母数字与 - + . _（真实数据里出现 `awd-wan-option-+-2-2026` 这类
// 「加装项 + 年款」组合），因此按「两段非空、且不是旧数字 ID」判定：
//   ✓ /cars/leapmotor-a05/comfort-405
//   ✗ /cars/c171                （旧数字 ID 形态，必须拒绝）
//   ✗ /cars/c171/foo            （首段仍是数字 ID）

async function main() {
  const tpl = await fs.readFile(DIST_INDEX, "utf8")
  // 只提取 Vite 产物资源标签（script / modulepreload / stylesheet / icon）。
  // 必须排除 dist/index.html 自带的 SPA canonical(/app/) 与 noindex/og meta——
  // 它们属于「SPA 迁 /app/」旧设计；本轮整站预渲染独占根域，若带入会造成
  // 每页双 canonical（正确根域 + 错误 /app/），属 SEO 硬缺陷。
  // ADR-01（空白页修复）：捕获组 + 可选反向引用让 <script> 连真实 </script>
  // 一起取出；link 无闭合标签，可选组跳过，行为不变。旧正则只捕开始标签，
  // 未闭合的 module script 会让浏览器把 <body>/#root 当脚本正文吞掉 → 空白页。
  const assets = [...tpl.matchAll(/<(script|link)\b[^>]*>(?:<\/\1>)?/gi)]
    .map((m) => m[0])
    .filter((tag) => {
      if (/rel="canonical"/i.test(tag)) return false
      const rel = (tag.match(/rel="([^"]*)"/i) || [])[1]
      // 只保留**带 src 的外链**脚本；无 src 的内联脚本由 inlineScripts 单独带进 body，
      // 若在这里只取到裸 `<script>` 开始标签注入 head，会把后面的 </head><body> 吞成脚本正文。
      if (/^<script\b/i.test(tag)) return /\bsrc\s*=/i.test(tag)
      return !!rel && /^(icon|modulepreload|stylesheet|apple-touch-icon|manifest)$/i.test(rel)
    })
    .join("\n    ")

  /**
   * 每个路由自己的 chunk + 它在首屏之外需要的依赖，写成 modulepreload。
   *
   * 为什么必须有：App.tsx 的九个页面都是 React.lazy，`/series/` 这类页面的 HTML
   * 只 preload 了入口 index-*.js 的依赖，**不含该路由自己的 chunk**
   * （series-index-*.js）。浏览器必须先下载并执行入口 chunk，之后才发起
   * `import("src/pages/series-index.tsx")`，于是多出一次完整 RTT 的串行等待。
   * 实测本机到服务器 RTT 229ms、TLS 建连后单请求 ttfb ≈ 180~600ms，
   * 用户上报 series-index chunk 928ms 正是这段串行。
   * 预渲染时按 Vite manifest 把「该路由需要、首屏还没给」的 chunk 提前声明，
   * 浏览器在建连后立刻并发预取，不再等入口 JS 执行完才想起来要它。
   *
   * 依赖清单从 manifest 递归求闭包，不靠文件名猜：Vite 改命名规则也不会静默失效。
   */
  const manifestPath = path.join(ROOT, "dist", ".vite", "manifest.json")
  let manifest = null
  try {
    manifest = JSON.parse(await fs.readFile(manifestPath, "utf8"))
  } catch {
    // manifest 缺失（例如手工跳过 vite build 直接跑预渲染）不阻断构建，
    // 只是退回旧行为：不注入路由级 preload。在 stderr 明确说一句，便于排查。
    console.warn(`[prerender] 未找到 ${manifestPath}，跳过路由级 modulepreload`)
  }

  /** manifest 里能递归取到的全部 chunk 键闭包。 */
  const closureOf = (key, seen = new Set()) => {
    const entry = manifest?.[key]
    if (!entry || seen.has(key)) return seen
    seen.add(key)
    for (const dep of entry.imports || []) closureOf(dep, seen)
    return seen
  }

  /** 首屏（入口 chunk + 静态注入的 modulepreload/CSS）已经给出的 chunk。 */
  const baselineChunks = closureOf("index.html")

  /**
   * 所有页面都躲不掉、但静态模板里没有的 chunk —— App 那一大坨。
   *
   * 入口 index-*.js 把 App.tsx 做成 `dynamicImports`（见 main.tsx 的注释：
   * 好处是入口能立刻 hydrate，App 分包在路上时停在 Suspense 上），代价是
   * App 及其依赖（data 40KB + site-catalog 25KB + App 42KB，gzip 合计约 110KB）
   * 也要等入口 JS 执行完才发起请求 —— 又是一次串行 RTT。
   * 这些 chunk 每个页面都要，所以直接写进每页的 preload，让它与入口并行下载。
   */
  const appAlwaysChunks = new Set([
    ...closureOf("src/App.tsx"),
    ...[...(manifest?.["index.html"]?.dynamicImports || [])].flatMap((k) => [...closureOf(k)]),
  ])

  /**
   * 生成某个路由的 modulepreload 标签串。
   *
   * 只对「本路由真正需要、且首屏没有」的 chunk 发 preload：
   * 给不需要的 chunk 乱发会把首屏带宽浪费在别的路由上（react-vendor 已在
   * baseline 里，不会被重复声明）。trim-detail 那个 143KB 的 chunk 只在
   * 详情页才 preload，不进列表页。
   */
  const routePreload = (routeKey) => {
    if (!manifest || !routeKey) return ""
    const key = chunkKeyForRoute(routeKey)
    if (!key) return ""
    // 必带：App 那一坨（每页都要）+ 本路由自己的 chunk
    const needed = new Set([...appAlwaysChunks, ...closureOf(key)])
    const extra = [...needed].filter((k) => !baselineChunks.has(k) && manifest[k]?.file)
    if (!extra.length) return ""
    return extra
      .map((k) => manifest[k].file)
      // 去重：多个路由可能共享同一 chunk
      .filter((f, i, arr) => arr.indexOf(f) === i)
      .map((file) => `<link rel="modulepreload" crossorigin href="/${file}">`)
      .join("\n    ")
  }

  // T1：内联脚本（无 src 的 <script>）注入每个预渲染页的 <head>。
  //
  // 位置很关键：守卫要拦的是「h1 已画出、入口 chunk 还没执行」那段点击。
  // 放到 <body> 末尾时，h1 早已解析并绘出、守卫却还没执行，死区前段的点击
  // 仍然整页重载（实测：painted 时刻 __t1NavQueue 是 undefined）。放 <head>
  // 才能保证任何像素出现之前监听器已经挂好；此时 document 已存在，挂监听足够。
  //
  // 另外上面 assets 的正则只捕获开始标签，内联脚本的正文会丢，故单独提取整段。
  const inlineScripts = [...tpl.matchAll(/<script\b(?![^>]*\bsrc=)[^>]*>[\s\S]*?<\/script>/gi)]
    .map((m) => m[0])
    .join("\n    ")

  const vite = await createServer({
    root: ROOT,
    server: { middlewareMode: true, hmr: false },
    appType: "custom",
    logLevel: "error",
  })
  let catalog, mod, metaFor, resolveRoute, pages, introForTrimSlug, AppTree
  try {
    catalog = (await vite.ssrLoadModule("/src/lib/site-catalog.ts")).SITE_CATALOG
    const shell = await vite.ssrLoadModule("/src/components/app-shell.tsx")
    // C2/t37：单一真源——静态 head 与运行时共用同一 metaFor。
    metaFor = shell.metaFor
    resolveRoute = shell.resolveRoute
    if (typeof metaFor !== "function" || typeof resolveRoute !== "function") {
      throw new Error("app-shell.tsx 未导出 metaFor/resolveRoute，无法统一 SEO 生成器")
    }
    // T1：预渲染与客户端共用同一棵树。AppTree 是 App.tsx 导出的唯一树出口，
    // 这里只通过 pages 属性把页面组件换成同步版本，树形/层级/Suspense 位置完全不变。
    const appMod = await vite.ssrLoadModule("/src/App.tsx")
    AppTree = appMod.AppTree
    if (typeof AppTree !== "function") {
      throw new Error("App.tsx 未导出 AppTree，预渲染无法与客户端共用同一棵树")
    }
    pages = {
      overview: (await vite.ssrLoadModule("/src/pages/overview.tsx")).default,
      rankings: (await vite.ssrLoadModule("/src/pages/rankings.tsx")).default,
      matrix: (await vite.ssrLoadModule("/src/pages/matrix.tsx")).default,
      search: (await vite.ssrLoadModule("/src/pages/search.tsx")).default,
      carDetail: (await vite.ssrLoadModule("/src/pages/car-detail.tsx")).default,
      compare: (await vite.ssrLoadModule("/src/pages/compare.tsx")).default,
      model: (await vite.ssrLoadModule("/src/pages/model.tsx")).default,
      kRules: (await vite.ssrLoadModule("/src/pages/k-rules.tsx")).default,
      method: (await vite.ssrLoadModule("/src/pages/method.tsx")).default,
      seriesIndex: (await vite.ssrLoadModule("/src/pages/series-index.tsx")).default,
      seriesDetail: (await vite.ssrLoadModule("/src/pages/series-detail.tsx")).default,
      trimDetail: (await vite.ssrLoadModule("/src/pages/trim-detail.tsx")).default,
      enOverview: (await vite.ssrLoadModule("/src/pages/en-pages.tsx")).default,
      enRankings: (await vite.ssrLoadModule("/src/pages/en-pages.tsx")).default,
      enCarDetail: (await vite.ssrLoadModule("/src/pages/en-pages.tsx")).default,
      enMethod: (await vite.ssrLoadModule("/src/pages/en-pages.tsx")).default,
      notFound: (await vite.ssrLoadModule("/src/pages/not-found.tsx")).default,
    }
    // 得分介绍：与前端 ScoreIntroSection 同源的只读消费层 + 原始 JSON。
    // JSON-LD 用同一份 intro.text，保证「可见正文 = 结构化数据」不出现两套口径。
    const introLib = await vite.ssrLoadModule("/src/lib/score-intro.tsx")
    introForTrimSlug = introLib.introForTrimSlug
  } finally {
    // ssrLoadModule 完成后即可关闭；渲染不依赖 vite server
    await vite.close()
  }
  mod = { StaticRouter, AppTree }

  /**
   * C2/t37：统一 meta 入口。按规范 URL 解析路由后调用共享 metaFor，
   * 并把得分介绍正文以纯字符串传入（触发 JSON-LD 的 description/articleBody 合并），
   * 保持「可见正文 = 结构化数据」不变量。title/description/canonical/robots 全部
   * 来自 metaFor 单一真源，本脚本不再自行生成任何 meta 内容。
   */
  const alternateZhOf = (u) => {
    const p = u.replace(/\/+$/, "") || "/"
    if (!p.startsWith("/en")) return p
    if (p === "/en") return "/"
    if (p === "/en/rankings") return "/rankings"
    if (p === "/en/method") return "/method"
    if (p.startsWith("/en/cars/")) return p.slice(3)
    return "/"
  }
  const alternateEnOf = (u) => {
    const p = u.replace(/\/+$/, "") || "/"
    if (p === "/") return "/en"
    if (p === "/rankings") return "/en/rankings"
    if (p === "/method") return "/en/method"
    if (p.startsWith("/cars/")) return "/en" + p
    return "/en"
  }

  const metaForPath = (urlPath, introSlug) => {
    const intro = introSlug ? introForTrimSlug(introSlug) : undefined
    const m = metaFor(resolveRoute(urlPath), intro?.text)
    return {
      title: m.title,
      description: m.description,
      canonical: m.canonical,
      robots: m.robots,
      jsonld: m.jsonld,
      alternateZh: m.canonical ? BASE + canonPath(alternateZhOf(urlPath)) : undefined,
      alternateEn: m.canonical ? BASE + canonPath(alternateEnOf(urlPath)) : undefined,
    }
  }

  await fs.rm(OUT, { recursive: true, force: true })
  await fs.mkdir(OUT, { recursive: true })


  const rows = [] // { path, noindex }

  /**
   * T1：页面表由「同步页面组件」构成，键与 App.tsx 的 PageModules 一一对应。
   * 树本身来自 AppTree（与客户端同一份代码），这里只换组件来源，不重写树形。
   * routePattern 参数保留是为了 write() 的调用点签名不变（历史原因），
   * 真实路由匹配由 AppTree 内部的 Routes 完成。
   */
  const pagesFor = (overrides = {}) => ({ ...pages, ...overrides })
  const write = async (urlPath, overrides, meta, inSitemap = true, lang = "zh-CN") => {
    // 与 app/src/main.tsx 的客户端树逐层对齐：
    //   StaticRouter ≈ BrowserRouter，外面同样包一层 Suspense(fallback=null)。
    // 客户端把 App 走分包引进来，水合期会停在这条边界上；服务端产物必须带
    // 同一条边界（renderToString 才吐 `<!--$-->`），否则水合又退化成 mismatch。
    const tree = React.createElement(
      mod.StaticRouter, { location: urlPath },
      React.createElement(React.Suspense, { fallback: null },
        React.createElement(mod.AppTree, { pages: pagesFor(overrides) })
      )
    )
    const body = renderToString(tree)
    // 路由级 modulepreload 必须在入口 script 之前出现：浏览器解析到就发起预取，
    // 与入口 chunk 并行下载，而不是等入口执行完才在 JS 里发现要 import 它。
    const preload = routePreload(routeKeyForPath(urlPath))
    const doc = `<!doctype html>\n<html lang="${lang}">\n  <head>\n    ${headFor(meta)}\n    ${assets}\n    ${preload}\n    ${inlineScripts}\n  </head>\n  <body><div id="root">${body}</div></body>\n</html>\n`
    const rel = urlPath === "/" ? "index.html" : urlPath.replace(/^\//, "") + "/index.html"
    const dest = path.join(OUT, rel)
    await fs.mkdir(path.dirname(dest), { recursive: true })
    await fs.writeFile(dest, doc, "utf8")
    rows.push({ path: urlPath, noindex: /noindex/.test(meta.robots || "") || !!meta.noindex, inSitemap })
  }

  // 页面表全程一致：AppTree 内部按 location 命中唯一路由，不需要逐路由改树。
  const table = pagesFor()

  // ① 首页（ogImage 为静态页特有，metaFor 不承载展示图片，单独注入）
  await write("/", table, {
    ...metaForPath("/"),
    ogImage: `${BASE}/og-home.png`,
  })
  await write("/series", table, metaForPath("/series"))
  // ② 车系——规范路径 /series/{seriesSlug}（英文品牌/车系名，非拼音 key）
  for (const s of catalog.series) {
    const p = `/series/${s.slug}`
    // 车系页展示最优版本的得分介绍（与 series-detail.tsx 同源）。
    await write(p, table, metaForPath(p, s.bestSlug))
  }
  // ③ 打分版本——规范路径 /cars/{seriesSlug}/{semanticSlug}。
  // 语义路由的唯一真源在 App.tsx（path="/cars/:seriesSlug/:trimSlug"）；
  // 这里保留同名模式并逐条校验产出 URL 的形态，防止 detailPath 数据回归成
  // 数字 ID（例如 /cars/c171）却仍被预渲染成正文。
  // 每个车型只预渲染一次正文，避免同 URL 双写覆盖；
  // legacy /trim/ 与 /cars/:id 由 301 指向这里。
  const detailPaths = new Set()
  for (const t of catalog.trims) {
    if (!t.detailPath) continue
    if (detailPaths.has(t.detailPath)) continue
    detailPaths.add(t.detailPath)
    const p = t.detailPath
    if (!DETAIL_PATH_RE.test(p) || LEGACY_ID_PATH_RE.test(p)) {
      throw new Error(`detailPath 不是语义化形态（应匹配 ${DETAIL_ROUTE_PATTERN} 且不得为数字 ID）：${p}`)
    }
    await write(p, table, metaForPath(p, t.slug))
  }
  // ④ 待补版本（当前 release 为 0 款；如未来出现，保持 noindex,nofollow）
  for (const t of catalog.pendingTrims) {
    const p = `/trim/${t.slug}`
    await write(p, table, metaForPath(p))
  }

  // ⑤ 其余九个可索引静态入口中的七个；/ 与 /series 已在上方写入。
  // STATIC_ENTRY_PATHS 是唯一清单，新增静态页时不会只改路由却漏掉预渲染。
  for (const p of STATIC_ENTRY_PATHS) {
    if (p === "/" || p === "/series") continue
    await write(p, table, metaForPath(p), true)
  }
  // P0：不再预渲染 /cars/:id 数字 ID 详情（仅由 301 兼容），规范正文已在
  // ④ 中按 /cars/{seriesSlug}/{trimSlug} 生成，确保一条 URL 只有一份正文。

  // ⑤b 英文版本页面（/en、/en/rankings、/en/method + 全部英文车型页）
  for (const p of EN_STATIC_ENTRY_PATHS) {
    await write(p, table, metaForPath(p), true, "en")
  }
  for (const t of catalog.trims) {
    if (!t.detailPath) continue
    const ep = `/en${t.detailPath}`
    if (!EN_DETAIL_PATH_RE.test(ep)) throw new Error(`英文详情路径不合法: ${ep}`)
    await write(ep, table, metaForPath(ep), true, "en")
  }

  // ⑥ 真 404 页（PRD-v4 §3.2）：Nginx `error_page 404 /404.html` 用它。
  // 必须写入**不带尾斜杠**的 404.html，否则 try_files 会先命中 404.html/index.html。
  // 该页不进 sitemap、不带 canonical（错误地址不该声明规范 URL），
  // 由 Nginx 的 X-Robots-Tag 头额外兜一层 noindex。
  {
    const tree = React.createElement(
      mod.StaticRouter, { location: "/404" },
      React.createElement(React.Suspense, { fallback: null },
        React.createElement(mod.AppTree, { pages: table })
      )
    )
    const body = renderToString(tree)
    const doc = `<!doctype html>\n<html lang="zh-CN">\n  <head>\n    ${headFor({
      title: `页面未找到 · ${SITE}`,
      description: "Valuemoto：该地址没有对应的车或页面。请返回首页或车系目录重新检索。",
      robots: "noindex,follow",
      // 错误地址不该声明规范 URL：否则搜索引擎会把 404 的规范地址记成首页，
      // 与「404 页必须 noindex」的意图冲突。og:url 同理省略。
      noCanonical: true,
    })}\n    ${assets}\n    ${inlineScripts}\n  </head>\n  <body><div id="root">${body}</div></body>\n</html>\n`
    await fs.writeFile(path.join(OUT, "404.html"), doc, "utf8")
  }

  const indexed = rows.filter((r) => !r.noindex && r.inSitemap).map((r) => canonPath(r.path))
  const uniqueIndexed = [...new Set(indexed)]
  if (uniqueIndexed.length !== indexed.length) {
    throw new Error(`预渲染出现重复 canonical：${indexed.length} 条中仅 ${uniqueIndexed.length} 条唯一`)
  }
  const expectedIndexed = STATIC_ENTRY_PATHS.length + catalog.series.length + catalog.trims.length + EN_STATIC_ENTRY_PATHS.length + catalog.trims.length
  if (indexed.length !== expectedIndexed) {
    throw new Error(
      `可索引页面应为 ${expectedIndexed}（中文静态 ${STATIC_ENTRY_PATHS.length} + 车系 ${catalog.series.length} + 车型 ${catalog.trims.length} + 英文静态 ${EN_STATIC_ENTRY_PATHS.length} + 英文车型 ${catalog.trims.length}），实际 ${indexed.length}`,
    )
  }
  const sitemap = `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${indexed.map((u) => `  <url><loc>${BASE}${u}</loc></url>`).join("\n")}\n</urlset>\n`
  await fs.writeFile(path.join(OUT, "sitemap.xml"), sitemap, "utf8")
  // G3：原样搬运 public/robots.txt（含 Disallow: /api/、/admin/），不写模板。
  // 唯一的构建期校验：真源里的 Sitemap 必须是 `${BASE}/sitemap.xml`，否则线上会声明
  // 一个本站不存在的 sitemap 地址——这类分叉在构建期炸掉，比线上悄悄 404 好。
  const robotsSrc = await fs.readFile(ROBOTS_SRC, "utf8")
  const expectSitemap = `${BASE}/sitemap.xml`
  if (!robotsSrc.includes(`Sitemap: ${expectSitemap}`)) {
    throw new Error(
      `public/robots.txt 的 Sitemap 与 BASE 不一致：期望包含 "Sitemap: ${expectSitemap}"。` +
        `请改 public/robots.txt 或 scripts/prerender.mjs 的 BASE，不要在预渲染里另造模板。`
    )
  }
  await fs.writeFile(path.join(OUT, "robots.txt"), robotsSrc, "utf8")

  const noindexCount = rows.filter((r) => r.noindex).length
  console.log(JSON.stringify({ pages: rows.length, indexed: indexed.length, noindex: noindexCount, out: OUT }))
}

main().catch((e) => { console.error(e); process.exit(1) })
