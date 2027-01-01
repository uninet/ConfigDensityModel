/**
 * 路由级代码分割与意图预取（t6 / P2 跳转性能）。
 *
 * 设计约束：
 * - 保留 React.lazy 分包，不把详情页面打进首屏主 chunk（P2.5 不靠删数据/删 lazy 造假）。
 * - 预取与 lazy 共用同一个「一次性 Promise」，因此预取完成后点击详情路由不再发 chunk 网络请求。
 * - saveData 用户跳过预取；预取失败不毒化缓存，后续点击仍可重新加载。
 * - 本模块只负责路由加载逻辑，不含样式与数据改动。
 */

type MaybePrefetchNavigator = Navigator & {
  connection?: {
    saveData?: boolean
    effectiveType?: string
    downlink?: number
  }
}

type IdleWindow = Window & {
  requestIdleCallback?: (callback: () => void, options?: { timeout: number }) => number
}

/** 把动态 import 固化为单例 Promise：预取与 React.lazy 共享，失败可重试。 */
import { ROUTE_MANIFEST } from "./route-manifest.mjs"
function once<T>(loader: () => Promise<T>): () => Promise<T> {
  let promise: Promise<T> | undefined
  return () => {
    if (!promise) {
      promise = loader().catch((error: unknown) => {
        promise = undefined
        throw error
      })
    }
    return promise
  }
}

/** 各页面懒加载器。App.tsx 的 lazy() 与本模块的预取必须使用同一组函数。 */
export const loadOverview = once(() => import("@/pages/overview"))
export const loadRankings = once(() => import("@/pages/rankings"))
export const loadMatrix = once(() => import("@/pages/matrix"))
export const loadSearch = once(() => import("@/pages/search"))
export const loadCarDetail = once(() => import("@/pages/car-detail"))
export const loadCompare = once(() => import("@/pages/compare"))
export const loadModel = once(() => import("@/pages/model"))
export const loadKRules = once(() => import("@/pages/k-rules"))
export const loadMethod = once(() => import("@/pages/method"))
export const loadSeriesIndex = once(() => import("@/pages/series-index"))
export const loadSeriesDetail = once(() => import("@/pages/series-detail"))
export const loadTrimDetail = once(() => import("@/pages/trim-detail"))
export const loadEnPages = once(() => import("@/pages/en-pages"))

function saveDataEnabled(): boolean {
  if (typeof navigator === "undefined") return false
  return (navigator as MaybePrefetchNavigator).connection?.saveData === true
}

/**
 * 慢网判定（t3 / 视口预取的门控）。
 *
 * 为什么需要它：视口扫描是「用户还没表达意图就先花带宽」，3G(750kbps) 用户
 * 进入首页会被多带 ~53KB（gzip），等于白等约 570ms；2G 更糟。而 hover/focus
 * 是用户主动指向，意图明确，慢网下仍然值得预取 —— 所以门控只拦视口扫描，
 * 不拦意图预取。
 *
 * 判定口径（任一命中即视为慢网）：
 *   - effectiveType 属于 slow-2g / 2g / 3g；
 *   - downlink < SLOW_DOWNLINK_MBPS（当前 1.3，见下方常量注释为何不是 1.5）。
 * 拿不到 connection API（Safari 等）时按「不慢」处理：没有证据就不惩罚用户，
 * 此时仍有 saveData 与两条通道合计 ≤2 个（TOTAL_PREFETCH_BUDGET，t24b）兜底。
 */
const SLOW_EFFECTIVE_TYPES = new Set(["slow-2g", "2g", "3g"])
/**
 * downlink 门控线（Mbps）。
 *
 * 为什么不是 1.5：Chrome 的 downlink 是**估计值且会抖动**，实测在 1.6Mbps 的链路下
 * 报出来的是 1.45 / 1.5 / 1.55 / 1.65 / 1.75（见 runs/2026-12-04/t3/probe-gate-nondeterminism.mjs）。
 * 门控线正好压在 1.5 上时，同一台机器上同一份代码会时而拦、时而不拦 ——
 * 表现为 slow4g 切页耗时在 90ms 与 685ms 之间随机跳（5/20 样本回退）。
 * 把线放到 1.3，留出 0.15 的噪声余量：1.6Mbps（慢 4G，预取收益最大的档位）稳定放行，
 * 真正低于 1.3Mbps 的链路仍然被拦。effectiveType 那条分支不受影响。
 */
const SLOW_DOWNLINK_MBPS = 1.3

export function slowNetwork(): boolean {
  if (typeof navigator === "undefined") return false
  const conn = (navigator as MaybePrefetchNavigator).connection
  if (!conn) return false
  if (conn.effectiveType && SLOW_EFFECTIVE_TYPES.has(conn.effectiveType)) return true
  if (typeof conn.downlink === "number" && conn.downlink > 0 && conn.downlink < SLOW_DOWNLINK_MBPS) {
    return true
  }
  return false
}

/**
 * 视口扫描（进入视口即预取）是否允许。saveData 有绝对优先级，其次才是慢网。
 * hover / focus 的意图预取不走这个判定 —— 那是用户主动指向。
 */
export function viewportPrefetchAllowed(): boolean {
  if (saveDataEnabled()) return false
  return !slowNetwork()
}

/** 浏览器空闲时执行；没有 requestIdleCallback 的环境退化为宏任务。 */
function scheduleIdle(task: () => void, timeoutMs = 2000): void {
  const w = window as IdleWindow
  if (typeof w.requestIdleCallback === "function") {
    w.requestIdleCallback(task, { timeout: timeoutMs })
  } else {
    window.setTimeout(task, 0)
  }
}

/**
 * 有「车型列表」的页面：用户在这些页面上看到一排车型卡片，最可能的下一步就是点进
 * 某台车的详情，所以值得在空闲时先把车详情 chunk 预热。
 *
 * 为什么不再无条件预取（t15 / finding F-car）：旧实现在 App 挂载时无条件
 * `loadCarDetail()`，于是 /method、/model 这类**正文里一台车都没有**的说明页
 * 也照样拉 9.5KB 车详情 chunk —— 用户只是在读怎么算密度，全程不会点车。
 * 实测这三页因此各多花 9.5KB（runs/2026-12-05/t15/，修前 /method 70.05KB）。
 *
 * 用路由白名单而不是「DOM 里有没有 /cars/ 链接」：挂载那一刻页面还没渲染完、
 * 数据也可能异步到位，读 DOM 会得到「暂时没有 → 永不预取」的错误结论。
 * 白名单是静态事实，与渲染时机无关。
 */
const CAR_LIST_ROUTES = new Set(["/", "/rankings", "/series"])

/**
 * 首屏挂载后空闲预取车型详情 chunk（用户最高频跳转目的地）。
 *
 * @param pathname 当前路由。不传则按「未知路由」处理 —— 不预取车详情，因为
 *   无法判断用户是否在看得到车型的页面上。App.tsx 传入 useLocation 的值。
 */
export function prefetchHighIntentRoutes(pathname?: string): void {
  if (saveDataEnabled()) return
  if (!pathname || !CAR_LIST_ROUTES.has(pathname.replace(/\/+$/, "") || "/")) return
  scheduleIdle(() => {
    void loadCarDetail().catch(() => {
      // 预取失败不影响功能：点击时 React.lazy 会重新尝试加载。
    })
  })
}

/**
 * 链接级意图预取入口（t3 接线前的保留出口）。
 * 现在由 components/link-prefetch.tsx 走 prefetchRouteOnIntent()，本函数保留给
 * 需要在别处直接预热车详情的调用方；saveData 用户仍然零副作用。
 */
export function prefetchCarDetailOnIntent(): void {
  if (saveDataEnabled()) return
  void loadCarDetail().catch(() => {
    // 同上：失败静默，点击时仍会重试。
  })
}

/* ------------------------------------------------------------------ *
 * t3 / T3：按路径的意图预取（hover / focus 即预拉目标页 chunk）
 *
 * 为什么需要：React.lazy 只在路由匹配时才 import()，点击 → 发 chunk 请求 →
 * 等网络 → 才渲染，实测已水合后仍有 306ms/292ms（桌面）、632ms/338ms（慢 4G）。
 * 意图预取把这次网络往返提前到「用户还在把指针移向链接 / 键盘聚焦」的时候。
 *
 * 三条硬边界（防止把首屏预算重新拉高）：
 * 1. 绝不整站预热：9 个页面 chunk 里最多只会碰到 3 个（下面「三条来源」）；
 * 2. **页面入口 chunk 总额 ≤3** = 意图/扫描两条通道**合计** ≤2（TOTAL_PREFETCH_BUDGET）
 *    + 首屏空闲那 1 个既有车详情。两条通道各有自己的上限（intent 2 / scan 2），
 *    但**总额闸门先于通道判定**，所以它们是「各自的小上限」，不是「可以相加的额度」。
 *    加这条闸门的缘由（t24b / t24-F1P）：t23 只给两条通道各设 2，谁都没管合计，
 *    最坏 2+2+1 = 5，而注释与交付说明却写着 ≤3 —— 陈述与实现自相矛盾。
 *    实测最坏情况（`/` 页扫描跑满 + 连 hover 3 个路由）预取 4 个入口 chunk / 60.15KB，
 *    加总额闸门后回到 3 个 / 约 54KB。
 * 3. saveData / 站外链接 / 已访问路由 / 当前路由一律不预取。
 *
 * 意图优先，扫描只领剩余（这是保住 t16-F1 的关键）：
 *   扫描在页面载入的空闲期先跑，如果让它按自己的 2 个额度随便吃，总额 2 会被它一次吃光，
 *   用户随后 hover 时一个名额都不剩 —— 那正是 t16-F1 的「预算饥饿」。
 *   所以扫描额外受 `TOTAL_PREFETCH_BUDGET - INTENT_RESERVED_SLOTS` 约束：
 *   **扫描永远给意图留至少 1 个名额**。反过来说，意图不受扫描影响这件事只能做到
 *   「留 1 个」，做不到「永远 2 个」—— 总额 2 与「意图永远 2」在数学上互斥，
 *   见交付说明 §2.2。
 *
 * 三条预取来源与各自上限（如实描述，别把它当成「只预取用户指向的那一个」）：
 *   a. hover / focus 意图（components/link-prefetch.tsx 的 pointerover / focusin）
 *      —— 用户真的指向了，走 intent 通道，上限 INTENT_PREFETCH_BUDGET = 2；
 *   b. 视口扫描（同一组件，每次路由切换后 requestIdleCallback 里扫一遍视口内链接）
 *      —— 用户还没表达意图，整条路径先过 viewportPrefetchAllowed()（saveData /
 *      慢网跳过），名额走 scan 通道，上限 SCAN_PREFETCH_BUDGET = 2，
 *      但实际最多只能领到 TOTAL - INTENT_RESERVED_SLOTS = 1 个。
 *      两本账分开正是为了 b 不能把 a 挤掉：拆分前扫描在载入期就吃满共用名额，
 *      慢 4G 下 hover「按车系浏览」实测 252.2ms ≈ 完全不预取的 254.1ms（1.0×）。
 *   c. prefetchHighIntentRoutes() 的 1 个车详情空闲预取 —— **baseline 既有能力**
 *      （t6/P2，App.tsx 的 useEffect(() => prefetchHighIntentRoutes(pathname), [pathname])），
 *      不由 t3 引入、也不受本模块预算约束；t3 是在这 1 个之上再加 ≤2 个页面入口 chunk，
 *      合起来就是硬边界 2 的 3 个。
 *
 * 成本账（口径必须分开写，别混着报 —— t16-F4）：
 *   分母一：**页面入口** chunk ≤3 个（/ 上 = rankings + 车详情 2 个；/series 上 =
 *           series-detail 等；/k-rules 上 = 1 个入口）。这是硬边界 2 管的那个数。
 *   分母二：**全部 js 请求**。页面入口 chunk 会顺带拉起 button / createLucideIcon /
 *           chevron-up 这类 0.9–1.9KB 的共享 UI 碎片，所以请求数比入口 chunk 多：
 *           剔除 baseline 的 car-detail 后实测 / = 4 个、/series = 6 个、/k-rules = 4 个
 *           （t16 §3，冻结快照，transferSize gzip 过线字节）。
 *   契约原文的「≤3」指分母一；分母二按逐路由 KB 预算验收（/ ≤80KB、其余 ≤25KB，
 *   全部通过）。报告里两条口径都要列，不许只挑好看的那条。
 *   想只盯页面入口就会漏掉共享依赖 —— 计数脚本必须统计全部 .js 请求。
 * ------------------------------------------------------------------ */

/**
 * 单次页面停留**两条通道合计**允许预取的路由数上限（t24b / t24-F1P）。
 *
 * 为什么必须有一条「合计」闸门：t23 把名额拆成 intent 2 + scan 2 之后，
 * 两个通道各管各的、谁都没管相加，最坏 2 + 2 + baseline 1 = 5 个页面入口 chunk，
 * 而注释与交付说明一直写着 ≤3 —— 陈述和实现自相矛盾，属于「用陈述掩盖实现」。
 *
 * 本值 2 是「两条通道合计」；加上 App.tsx 首屏空闲那 1 个既有车详情（baseline，
 * 不受本模块预算约束），**页面入口 chunk 总额 = 3**，与硬边界一致。
 */
export const TOTAL_PREFETCH_BUDGET = 2

/**
 * 扫描通道必须给意图通道预留的席位数（t24b：意图优先，扫描只领剩余）。
 *
 * 扫描在页面载入的空闲期就跑，如果让它按自己的 2 个额度随便吃，总额 2 会被它
 * 一次吃光，用户随后 hover 时一个名额都不剩 —— 那正是 t16-F1 的「预算饥饿」。
 * 预留 1 个之后，被动的扫描最多领 1 个，用户真正指向时永远还有 1 个可用。
 *
 * 注意这里只能说「预留 1 个」，不能说「意图永远能用满 2 个」：总额是 2，
 * 扫描先吃 1 个之后意图就只剩 1 个。两者在数学上互斥，见交付说明 §2.2。
 */
export const INTENT_RESERVED_SLOTS = 1

/**
 * 单次页面停留允许的**意图**（hover / focus）预取路由数。
 * 与 SCAN_PREFETCH_BUDGET 各算各的，但两者**合计**还受 TOTAL_PREFETCH_BUDGET 约束
 * （t24b）；加上首屏空闲那 1 个车详情，**页面入口 chunk** ≤3 个。
 * 注意这不是「全部 js 请求数」——口径见文件头注释。
 */
export const INTENT_PREFETCH_BUDGET = 2

/**
 * 单次页面停留允许的**视口扫描**预取路由数（t23 / t16-F1）。
 *
 * 为什么必须与 INTENT_PREFETCH_BUDGET 分开：两者原来共用一个 2 的名额，
 * 而扫描在页面载入的空闲期就先跑，往往把名额吃满，等用户真的把指针移到
 * 「按车系浏览」上时已经一个名额都不剩 —— 慢 4G 实测 hover 后点击 252.2ms，
 * 与完全不预取的 254.1ms 几乎相等（1.0×），t3 的核心卖点在这条主路径上归零。
 *
 * 分开之后扫描不能挤掉意图；但**光分开还不够**（t24b）：两条通道各自的 2 相加
 * 会突破总额。所以扫描的实际限额还要再取一次 min：
 *   min(SCAN_PREFETCH_BUDGET, TOTAL_PREFETCH_BUDGET - INTENT_RESERVED_SLOTS - 已用意图名额)
 * 即「扫描只领剩余、且必须给意图留 1 个」。
 *
 * 成本：纯停留（无 hover）时只有扫描在跑，最多 1 个入口 chunk；
 * hover/focus 是用户主动指向，多花的带宽换来的是「点下去就有」。
 */
export const SCAN_PREFETCH_BUDGET = 2

/** 预取通道。scan = 视口扫描（用户还没表达意图），intent = hover/focus（用户已指向）。 */
export type PrefetchChannel = "scan" | "intent"

export interface PrefetchOptions {
  /**
   * 走哪条通道。默认 "intent"：hover/focus 是主用法，扫描必须显式声明，
   * 免得别处调用时无意中吃掉视口扫描的名额。
   */
  channel?: PrefetchChannel
}

type RouteLoader = () => Promise<unknown>

/**
 * 路径 → 懒加载器映射，必须与 App.tsx 的 <Route> 一一对应。
 * 用前缀匹配而不是精确匹配，是因为详情路由带两级动态段
 * （/cars/{seriesSlug}/{trimSlug}、/series/{seriesSlug}）。
 */
const LOADER_BY_KEY: Partial<Record<string, RouteLoader>> = {
  overview: loadOverview,
  rankings: loadRankings,
  matrix: loadMatrix,
  search: loadSearch,
  "series-index": loadSeriesIndex,
  "series-detail": loadSeriesDetail,
  "car-detail": loadCarDetail,
  compare: loadCompare,
  "trim-detail": loadTrimDetail,
  model: loadModel,
  "k-rules": loadKRules,
  method: loadMethod,
  enOverview: loadEnPages,
  enRankings: loadEnPages,
  enCarDetail: loadEnPages,
  enMethod: loadEnPages,
}
/** manifest key → 预取去重 key（历史沿用 kebab-case，与 manifest 的 camelCase 不同）。 */
const PREFETCH_KEY: Record<string, string> = {
  overview: "overview", rankings: "rankings", carDetail: "car-detail",
  matrix: "matrix", search: "search",
  compare: "compare", model: "model", kRules: "k-rules", method: "method",
  seriesIndex: "series-index", seriesDetail: "series-detail", trimDetail: "trim-detail",
  enOverview: "en-pages", enRankings: "en-pages", enCarDetail: "en-pages", enMethod: "en-pages",
}

function loaderForPath(pathname: string): { key: string; loader: RouteLoader } | null {
  const p = pathname.replace(/\/+$/, "") || "/"
  const route = ROUTE_MANIFEST.find((r) => r.match(p))
  if (!route) return null
  const key: string | undefined = PREFETCH_KEY[route.key]
  if (key === undefined) return null
  const loader = LOADER_BY_KEY[key]
  return loader ? { key, loader } : null
}

/** 本次页面停留已经预取/加载过的路由 key（去重，避免同一路由反复消耗预算）。 */
let prefetchedKeys = new Set<string>()

/** 本次页面停留已消耗的意图（hover/focus）预取名額。 */
let intentPrefetchUsed = 0

/** 本次页面停留已消耗的视口扫描预取名额（t23 / t16-F1：与上面各算各的）。 */
let scanPrefetchUsed = 0

/** 路由切换时由 link-prefetch 组件调用：重置「本次停留」的预算与去重表。 */
export function resetIntentPrefetchBudget(): void {
  prefetchedKeys = new Set<string>()
  intentPrefetchUsed = 0
  scanPrefetchUsed = 0
}

/**
 * 按路径做意图预取。返回 true 表示本次真的发起/命中了一次预取，
 * false 表示被以下任一条件拦下（= 取消条件）：
 * - saveData 开启（用户明确省流量）
 * - 路径不映射到任何懒加载页面（站外、404、静态资源）
 * - 就是当前所在路由（已在内存里，没必要预热）
 * - 该路由本次停留已预取过（去重；跨通道共享，因为 chunk 只有一份）
 * - 两条通道**合计**的总额名额已用完（TOTAL_PREFETCH_BUDGET = 2，t24b）
 * - 本次停留**该通道**的名额已用完（intent 2 个 / scan 2 个，且 scan 还要
 *   给 intent 预留 INTENT_RESERVED_SLOTS 个，所以 scan 实际最多领 1 个）
 */
export function prefetchRouteOnIntent(
  pathname: string,
  currentPathname?: string,
  options: PrefetchOptions = {},
): boolean {
  if (saveDataEnabled()) return false
  const hit = loaderForPath(pathname)
  if (!hit) return false
  if (currentPathname !== undefined) {
    const cur = currentPathname.replace(/\/+$/, "") || "/"
    if (cur === (pathname.replace(/\/+$/, "") || "/")) return false
  }
  // 去重跨通道生效：chunk 只有一份，扫描已经拉过就不必再花意图名额。
  if (prefetchedKeys.has(hit.key)) return false
  const channel: PrefetchChannel = options.channel ?? "intent"

  // 总额闸门先于通道判定（t24b / t24-F1P）：两条通道相加不许超过 TOTAL。
  // 放在通道判定之前是刻意的 —— 否则「各自不超限、合计超限」会重现 t23 的 2+2+1=5。
  if (intentPrefetchUsed + scanPrefetchUsed >= TOTAL_PREFETCH_BUDGET) return false

  if (channel === "scan") {
    // 扫描只领剩余，且必须给意图留 INTENT_RESERVED_SLOTS 个（意图优先）。
    // 这是 t16-F1 不被回退的那条线：扫描在空闲期先跑，不能把意图的席位吃光。
    const scanLimit = Math.min(
      SCAN_PREFETCH_BUDGET,
      TOTAL_PREFETCH_BUDGET - intentPrefetchUsed - INTENT_RESERVED_SLOTS,
    )
    if (scanPrefetchUsed >= scanLimit) return false
    scanPrefetchUsed += 1
  } else {
    if (intentPrefetchUsed >= INTENT_PREFETCH_BUDGET) return false
    intentPrefetchUsed += 1
  }
  prefetchedKeys.add(hit.key)
  void hit.loader().catch(() => {
    // 预取失败不毒化缓存：once() 已在 catch 里清空 promise，点击时仍会重新加载。
  })
  return true
}

/** 只读诊断：当前停留两条通道各自用掉的名额与合计（供测试与性能脚本断言上限）。 */
export function intentPrefetchState(): {
  used: number
  budget: number
  scanUsed: number
  scanBudget: number
  totalUsed: number
  totalBudget: number
  keys: string[]
} {
  return {
    used: intentPrefetchUsed,
    budget: INTENT_PREFETCH_BUDGET,
    scanUsed: scanPrefetchUsed,
    scanBudget: SCAN_PREFETCH_BUDGET,
    totalUsed: intentPrefetchUsed + scanPrefetchUsed,
    totalBudget: TOTAL_PREFETCH_BUDGET,
    keys: [...prefetchedKeys],
  }
}
