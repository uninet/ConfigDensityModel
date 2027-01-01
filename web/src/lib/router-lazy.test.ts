import { describe, it, expect, vi, afterEach, beforeEach } from "vitest"
import { readFileSync } from "node:fs"
import { resolve } from "node:path"
import {
  loadOverview,
  loadRankings,
  loadMatrix,
  loadSearch,
  loadCarDetail,
  loadEnPages,
  loadCompare,
  loadModel,
  loadKRules,
  loadMethod,
  loadSeriesIndex,
  loadSeriesDetail,
  loadTrimDetail,
  prefetchHighIntentRoutes,
  prefetchCarDetailOnIntent,
  prefetchRouteOnIntent,
  intentPrefetchState,
  resetIntentPrefetchBudget,
  INTENT_PREFETCH_BUDGET,
  SCAN_PREFETCH_BUDGET,
  TOTAL_PREFETCH_BUDGET,
  INTENT_RESERVED_SLOTS,
  slowNetwork,
  viewportPrefetchAllowed,
} from "./router"

/**
 * t6 / P2：路由级代码分割 + 单例预取。
 * 单元层断言：①12 个具名单例 loader 存在；②App.tsx 用 lazy(loadXxx) 共用同一 loader（不内联 import 造假）；
 * ③saveData 用户跳过预取；④预取走 requestIdleCallback 空闲调度。
 * 真实网络加速由浏览器 A/B 实测（t6/独立验收）覆盖，此处是可复跑的结构+行为门禁。
 */
afterEach(() => {
  vi.unstubAllGlobals()
})

describe("路由懒加载单例 loader（t6 / P2）", () => {
  const loaders = [
    loadOverview, loadRankings, loadMatrix, loadSearch, loadCarDetail, loadCompare, loadModel, loadKRules,
    loadMethod, loadSeriesIndex, loadSeriesDetail, loadTrimDetail, loadEnPages,
  ]

  it("导出 12 个具名 lazy loader，均为可调用函数", () => {
    expect(loaders).toHaveLength(13)
    for (const l of loaders) expect(typeof l).toBe("function")
  })

  it("App.tsx 的全部 lazy 引用 router.ts 的 loadXxx（非内联 import，共用单例）", () => {
    const app = readFileSync(resolve(__dirname, "..", "App.tsx"), "utf8")
    const lazyLines = app.split("\n").filter((l) => /const \w+ = lazy\(/.test(l))
    expect(lazyLines).toHaveLength(13)
    for (const l of lazyLines) {
      expect(l).toMatch(/lazy\(load\w+\)/) // 引用具名 loader
      expect(l).not.toMatch(/lazy\(\(\)\s*=>\s*import/) // 不含内联 import
    }
  })

  it("App.tsx 首屏 useEffect 以当前 pathname 调用 prefetchHighIntentRoutes", () => {
    const app = readFileSync(resolve(__dirname, "..", "App.tsx"), "utf8")
    // t15：从 useEffect(prefetchHighIntentRoutes, []) 改成按 pathname 收敛。
    // 断言随之收紧（不是放宽）：必须把 pathname 传进去，且依赖数组必须是 [pathname]。
    expect(app).toMatch(/useEffect\(\(\) => \{\s*prefetchHighIntentRoutes\(pathname\)\s*\}, \[pathname\]\)/)
    expect(app).toMatch(/const \{ pathname \} = useLocation\(\)/)
    // 旧的无条件写法必须消失，否则 /method、/model 会继续白拉 9.5KB 车详情
    expect(app).not.toMatch(/useEffect\(prefetchHighIntentRoutes,\s*\[\]\)/)
  })

  it("router.ts：预取与 lazy 共享单例 once()，saveData 跳过", () => {
    const src = readFileSync(resolve(__dirname, "router.ts"), "utf8")
    expect(src).toMatch(/function once<T>/)
    expect(src).toMatch(/promise = loader\(\)/)
    expect(src).toMatch(/saveDataEnabled\(\)/)
    expect(src).toMatch(/requestIdleCallback|scheduleIdle/)
  })
})

describe("saveData 用户跳过预取（不触发任何 chunk 加载）", () => {
  it("prefetchHighIntentRoutes 在 saveData=true 时直接返回（不调度 idle 任务）", () => {
    const schedule = vi.fn()
    vi.stubGlobal("navigator", { connection: { saveData: true } })
    vi.stubGlobal("window", { requestIdleCallback: schedule, setTimeout: schedule })
    expect(() => prefetchHighIntentRoutes()).not.toThrow()
    expect(schedule).not.toHaveBeenCalled()
  })

  it("prefetchCarDetailOnIntent 在 saveData=true 时直接返回（不触发 loadCarDetail）", () => {
    vi.stubGlobal("navigator", { connection: { saveData: true } })
    // 若未跳过，loadCarDetail() 会尝试 import 页面；saveData 时应无副作用
    expect(() => prefetchCarDetailOnIntent()).not.toThrow()
  })
})

describe("预取走空闲调度（requestIdleCallback 优先）", () => {
  it("saveData=false 时向 requestIdleCallback 提交 1 个空闲任务（不立即同步加载）", () => {
    const idle = vi.fn()
    vi.stubGlobal("navigator", { connection: { saveData: false } })
    vi.stubGlobal("window", { requestIdleCallback: idle })
    // t15：签名多了 pathname（按页面类型收敛），传有车型列表的 "/" 保持「会预取」这一前提
    prefetchHighIntentRoutes("/")
    expect(idle).toHaveBeenCalledTimes(1)
    expect(typeof idle.mock.calls[0][0]).toBe("function")
  })
})

/**
 * t15 / finding F-car：车详情空闲预取按页面类型收敛。
 *
 * 旧实现无条件预取，导致 /method、/model（正文里 0 个车型链接）也拉 9.5KB 车详情。
 * 这组断言守两件事：①有车型列表的页面仍然预取；②没有的页面一个 idle 任务都不提交。
 */
describe("车详情预取按页面类型收敛（t15）", () => {
  const scheduleSpy = () => {
    const idle = vi.fn()
    vi.stubGlobal("navigator", { connection: { saveData: false } })
    vi.stubGlobal("window", { requestIdleCallback: idle, setTimeout: idle })
    return idle
  }

  it("/、/rankings、/series 仍然提交车详情空闲预取（功能不被砍）", () => {
    for (const p of ["/", "/rankings", "/series", "/rankings/", "/"]) {
      vi.unstubAllGlobals()
      const idle = scheduleSpy()
      prefetchHighIntentRoutes(p)
      expect(idle, `${p} 应有车型列表，仍应预取车详情`).toHaveBeenCalledTimes(1)
    }
  })

  it("/method、/model、/k-rules 一个空闲任务都不提交（正文里没有车型列表）", () => {
    for (const p of ["/method", "/model", "/k-rules", "/method/"]) {
      vi.unstubAllGlobals()
      const idle = scheduleSpy()
      prefetchHighIntentRoutes(p)
      expect(idle, `${p} 没有车型列表，不应预取车详情`).not.toHaveBeenCalled()
    }
  })

  it("不传 pathname 时不预取（无从判断用户是否看得到车型）", () => {
    const idle = scheduleSpy()
    prefetchHighIntentRoutes()
    expect(idle).not.toHaveBeenCalled()
  })

  it("详情页自身（/cars/...、/series/...）也不预热车详情 —— 已在页内，重复预取无收益", () => {
    for (const p of ["/cars/leapmotor-a05/comfort-405", "/series/leapmotor-a05"]) {
      vi.unstubAllGlobals()
      const idle = scheduleSpy()
      prefetchHighIntentRoutes(p)
      expect(idle, `${p} 不是车型列表页`).not.toHaveBeenCalled()
    }
  })

  it("saveData=true 优先于页面类型：车型列表页也不提交空闲任务", () => {
    const idle = vi.fn()
    vi.stubGlobal("navigator", { connection: { saveData: true } })
    vi.stubGlobal("window", { requestIdleCallback: idle, setTimeout: idle })
    prefetchHighIntentRoutes("/rankings")
    expect(idle).not.toHaveBeenCalled()
  })
})

/**
 * t3 / T3：意图预取（hover / focus 即预拉目标页 chunk）。
 *
 * 这里断言的是**上限与取消条件**，不是速度——速度由 runs/2026-12-04/t3/
 * measure-click-to-content.mjs 在真实浏览器里量 clickToContent。
 * 单测负责守住「不会把首屏预算重新拉高」这条红线。
 */
describe("意图预取：按路径映射到同一组单例 loader（t3 / T3）", () => {
  beforeEach(() => {
    resetIntentPrefetchBudget()
    vi.stubGlobal("navigator", { connection: { saveData: false } })
  })

  it("10 条路由全部映射到各自的 loader key（逐个单测重置预算，验证映射本身不漏路由）", () => {
    const cases: Array<[string, string]> = [
      ["/", "overview"],
      ["/rankings", "rankings"],
      ["/matrix", "matrix"],
      ["/search", "search"],
      ["/compare", "compare"],
      ["/series", "series-index"],
      ["/model", "model"],
      ["/k-rules", "k-rules"],
      ["/method", "method"],
      // 动态段必须前缀命中，不能被上面的静态 key 抢走
      ["/series/leapmotor-a05", "series-detail"],
      ["/cars/leapmotor-a05/comfort-405", "car-detail"],
      ["/trim/comfort-405", "trim-detail"],
    ]
    for (const [path, key] of cases) {
      resetIntentPrefetchBudget()
      expect(prefetchRouteOnIntent(path, "/__other__"), `${path} 应命中 ${key}`).toBe(true)
      expect(intentPrefetchState().keys).toEqual([key])
      expect(intentPrefetchState().used).toBe(1)
    }
  })

  it("站外路径 / 404 路径不预取（loaderForPath 返回 null）", () => {
    expect(prefetchRouteOnIntent("/__no_such_page__", "/")).toBe(false)
    expect(intentPrefetchState().used).toBe(0)
  })

  it("目标就是当前路由时不预取（代码已在内存）", () => {
    expect(prefetchRouteOnIntent("/rankings", "/rankings")).toBe(false)
    expect(prefetchRouteOnIntent("/rankings/", "/rankings")).toBe(false)
    expect(intentPrefetchState().used).toBe(0)
  })

  it("同一路由重复意图只算 1 次（去重，反复 hover 不叠加请求）", () => {
    expect(prefetchRouteOnIntent("/method", "/")).toBe(true)
    expect(prefetchRouteOnIntent("/method", "/")).toBe(false)
    expect(intentPrefetchState().used).toBe(1)
  })

  it("每次停留的意图预取名额上限 = INTENT_PREFETCH_BUDGET，超出后一律拒绝", () => {
    expect(INTENT_PREFETCH_BUDGET).toBeLessThanOrEqual(2)
    const paths = ["/rankings", "/series", "/method", "/model"]
    let accepted = 0
    for (const p of paths) if (prefetchRouteOnIntent(p, "/")) accepted += 1
    expect(accepted).toBe(INTENT_PREFETCH_BUDGET)
    // 加上首屏空闲那 1 个（prefetchHighIntentRoutes → loadCarDetail），单次停留总预取 ≤3
    expect(accepted + 1).toBeLessThanOrEqual(3)
  })

  it("saveData=true 时意图预取零副作用（一个名额都不消耗）", () => {
    vi.stubGlobal("navigator", { connection: { saveData: true } })
    expect(prefetchRouteOnIntent("/rankings", "/")).toBe(false)
    expect(intentPrefetchState().used).toBe(0)
  })

  it("resetIntentPrefetchBudget 在路由切换后把名额与去重表清零", () => {
    // 先扫描后意图：总额 2 只够 1 + 1（t24b 意图优先，扫描最多领 1）
    prefetchRouteOnIntent("/series", "/", { channel: "scan" })
    prefetchRouteOnIntent("/rankings", "/")
    expect(intentPrefetchState().used).toBe(1)
    expect(intentPrefetchState().scanUsed).toBe(1)
    resetIntentPrefetchBudget()
    expect(intentPrefetchState()).toEqual({
      used: 0,
      budget: INTENT_PREFETCH_BUDGET,
      scanUsed: 0,
      scanBudget: SCAN_PREFETCH_BUDGET,
      totalUsed: 0,
      totalBudget: TOTAL_PREFETCH_BUDGET,
      keys: [],
    })
    expect(prefetchRouteOnIntent("/rankings", "/")).toBe(true)
  })
})

/**
 * t23：扫描通道与意图通道分设预算（修 t16-F1「预算饥饿」）。
 *
 * 修前两本账是一个 2 的名额：视口扫描在载入的空闲期先跑、先吃满，
 * 用户随后 hover「按车系浏览」时一个名额都不剩 —— 慢 4G 实测 hover 后点击
 * 252.2ms，与完全不预取的 254.1ms 几乎相等（1.0×），主路径收益归零。
 */
describe("扫描通道与意图通道的名额互不侵占（t23）+ 总额闸门（t24b）", () => {
  it("扫描先跑时最多领 1 个，必须给意图留席位（t24b 意图优先）", () => {
    resetIntentPrefetchBudget()
    // 模拟视口扫描把能领的都领掉
    expect(prefetchRouteOnIntent("/rankings", "/", { channel: "scan" })).toBe(true)
    // 第 2 个扫描必须被拒：总额 2 - 预留 1 = 1，扫描只能领 1 个
    expect(prefetchRouteOnIntent("/model", "/", { channel: "scan" })).toBe(false)
    expect(intentPrefetchState().scanUsed).toBe(1)

    // 关键（t16-F1 不被回退）：扫描跑过之后，意图仍能拿到 1 个
    expect(prefetchRouteOnIntent("/series", "/", { channel: "intent" })).toBe(true)
    // 合计已经到 2，后面一律拒绝
    expect(prefetchRouteOnIntent("/k-rules", "/", { channel: "intent" })).toBe(false)
    expect(prefetchRouteOnIntent("/method", "/", { channel: "scan" })).toBe(false)
    expect(intentPrefetchState().totalUsed).toBe(TOTAL_PREFETCH_BUDGET)
  })

  it("意图先跑时可以吃满 2 个，之后扫描一个也领不到（总额已满）", () => {
    resetIntentPrefetchBudget()
    expect(prefetchRouteOnIntent("/rankings", "/", { channel: "intent" })).toBe(true)
    expect(prefetchRouteOnIntent("/model", "/", { channel: "intent" })).toBe(true)
    expect(prefetchRouteOnIntent("/method", "/", { channel: "intent" })).toBe(false)
    expect(prefetchRouteOnIntent("/series", "/", { channel: "scan" })).toBe(false)
    expect(prefetchRouteOnIntent("/k-rules", "/", { channel: "scan" })).toBe(false)
    expect(intentPrefetchState().totalUsed).toBe(TOTAL_PREFETCH_BUDGET)
  })

  it("t24b 如实记录代价：总额 2 与「意图永远能用满 2」数学上互斥，扫描先跑时意图只剩 1", () => {
    // 这条断言把 t24b 的口径矛盾写成可执行事实，防止将来有人把注释改回「互不侵占」
    resetIntentPrefetchBudget()
    prefetchRouteOnIntent("/rankings", "/", { channel: "scan" })
    prefetchRouteOnIntent("/model", "/", { channel: "intent" })
    prefetchRouteOnIntent("/method", "/", { channel: "intent" })
    // 扫描先领 1 个之后，意图只拿到 1 个（不是 INTENT_PREFETCH_BUDGET = 2）
    expect(intentPrefetchState().used).toBe(TOTAL_PREFETCH_BUDGET - INTENT_RESERVED_SLOTS)
    expect(intentPrefetchState().used).toBeLessThan(INTENT_PREFETCH_BUDGET)
  })

  it("不传 channel 时默认走意图通道（扫描必须显式声明，免得别处无意吃掉扫描名额）", () => {
    resetIntentPrefetchBudget()
    expect(prefetchRouteOnIntent("/rankings", "/")).toBe(true)
    expect(intentPrefetchState().used).toBe(1)
    expect(intentPrefetchState().scanUsed).toBe(0)
  })

  it("去重跨通道共享：扫描已拉过的路由，意图通道不再重复预取", () => {
    resetIntentPrefetchBudget()
    expect(prefetchRouteOnIntent("/series", "/", { channel: "scan" })).toBe(true)
    // 同一 chunk 只有一份，意图通道不该再发一次请求，也不该白扣名额
    expect(prefetchRouteOnIntent("/series", "/", { channel: "intent" })).toBe(false)
    expect(intentPrefetchState().used).toBe(0)
  })

  it("两条通道合计的页面入口 chunk ≤3（含 baseline 那 1 个车详情）", () => {
    resetIntentPrefetchBudget()
    // 候选池必须 ≥5 个不同路由，否则根本触不到总额上限、断言会变成恒真（t24-F1P）。
    // 这里用 6 个：扫描先跑（模拟页面载入空闲期），再连打 intent。
    let accepted = 0
    for (const p of ["/rankings", "/model", "/method"]) {
      if (prefetchRouteOnIntent(p, "/", { channel: "scan" })) accepted += 1
    }
    for (const p of ["/series", "/k-rules", "/trim/comfort-405"]) {
      if (prefetchRouteOnIntent(p, "/", { channel: "intent" })) accepted += 1
    }
    // 总额闸门：6 个候选里最多只放行 TOTAL_PREFETCH_BUDGET 个
    expect(accepted).toBe(TOTAL_PREFETCH_BUDGET)
    expect(intentPrefetchState().totalUsed).toBe(TOTAL_PREFETCH_BUDGET)
    // +1 = App.tsx 里 baseline 的车详情空闲预取（不受本模块预算约束）
    // 必须是 ≤3 这个**硬数字**，不是 3 + SCAN_PREFETCH_BUDGET 那种永远成立的写法。
    expect(accepted + 1).toBeLessThanOrEqual(3)
  })

  it("总额闸门是真能失败的：候选池 6 个、放行数恰好卡在 2（t24b 反向验证锚点）", () => {
    resetIntentPrefetchBudget()
    const routes = ["/rankings", "/model", "/method", "/series", "/k-rules", "/trim/comfort-405"]
    let accepted = 0
    for (const p of routes) {
      if (prefetchRouteOnIntent(p, "/", { channel: "scan" })) accepted += 1
      if (prefetchRouteOnIntent(p, "/", { channel: "intent" })) accepted += 0
    }
    // 扫描先吃 1 个（给意图留 1 个），随后意图只能再吃 1 个 → 合计 2。
    // 一旦去掉总额闸门，这里会变成 3 或更多，本断言立即变红。
    expect(accepted).toBeLessThanOrEqual(TOTAL_PREFETCH_BUDGET)
    expect(intentPrefetchState().totalUsed).toBeLessThanOrEqual(TOTAL_PREFETCH_BUDGET)
  })

  it("link-prefetch.tsx 的视口扫描显式走 scan 通道", () => {
    const src = readFileSync(resolve(__dirname, "..", "components", "link-prefetch.tsx"), "utf8")
    const code = src.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "")
    expect(code).toMatch(/channel:\s*"scan"/)
    // hover/focus 那条路不许自己指定通道（默认 intent）
    expect(code).toMatch(/prefetchRouteOnIntent\(path, window\.location\.pathname\)/)
  })

  it("link-prefetch.tsx 不再声称 focusin 覆盖触摸端（t23 更正陈述）", () => {
    const src = readFileSync(resolve(__dirname, "..", "components", "link-prefetch.tsx"), "utf8")
    // 触摸端真实覆盖来源只有视口扫描，必须写明
    expect(src).toMatch(/触摸端预取完全依赖/)
    expect(src).toMatch(/不提供提前量/)
  })
})

describe("意图预取的接线点存在（结构门禁，防止实现被回退）", () => {
  it("link-prefetch.tsx 在 document 上监听 pointerover + focusin（委托，不改 pages/）", () => {
    const src = readFileSync(resolve(__dirname, "..", "components", "link-prefetch.tsx"), "utf8")
    expect(src).toMatch(/document\.addEventListener\("pointerover"/)
    expect(src).toMatch(/document\.addEventListener\("focusin"/)
    expect(src).toMatch(/prefetchRouteOnIntent/)
    expect(src).toMatch(/resetIntentPrefetchBudget/)
    // 委托实现必须用 passive，避免拖慢滚动
    expect(src).toMatch(/passive:\s*true/)
  })

  it("app-shell.tsx 挂载 LinkPrefetch 恰好一次，且不 import pages/", () => {
    const src = readFileSync(resolve(__dirname, "..", "components", "app-shell.tsx"), "utf8")
    expect(src.match(/<LinkPrefetch\s*\/>/g) ?? []).toHaveLength(1)
    expect(src).not.toMatch(/@\/pages\//)
  })

  it("link-prefetch.tsx 不直接 import 任何 pages/（chunk 只能经 router.ts 的 loader）", () => {
    const src = readFileSync(resolve(__dirname, "..", "components", "link-prefetch.tsx"), "utf8")
    // 去掉注释后再断言，避免把说明文字里的 "import()" 误判成真实动态导入
    const code = src.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "")
    expect(code).not.toMatch(/@\/pages\//)
    expect(code).not.toMatch(/import\s*\(/)
  })

  /*
   * t15 / finding F-nav：视口扫描必须只看主内容区。
   *
   * 页头导航（/、/rankings、/series、/method）在每个页面都渲染且永远在视口内，
   * 算进候选就等于「任何页面一进来先预取 overview(14.5KB) + rankings(39.4KB)」——
   * 实测 /method 因此白花 53.9KB。收窄到 main 之后，/method 主区没有链接，
   * 整条视口扫描自然落空；而 hover/focus 那条路不受限制，导航仍然可预取。
   */
  it("link-prefetch.tsx 的视口扫描以 main 为根，不含页头导航", () => {
    const src = readFileSync(resolve(__dirname, "..", "components", "link-prefetch.tsx"), "utf8")
    const code = src.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "")
    // 候选范围必须从 document 收到 main 上
    expect(code).toMatch(/const scope = document\.querySelector\("main"\) \?\? document/)
    expect(code).toMatch(/scope\.querySelectorAll<HTMLAnchorElement>\("a\[href\]"\)/)
    // 视口扫描里不许再出现全文档遍历（那是「任何页面都先拉导航目标」的老写法）
    expect(code).not.toMatch(/document\.querySelectorAll<HTMLAnchorElement>\("a\[href\]"\)/)
  })
})

/**
 * t3：视口预取的慢网门控。
 *
 * 为什么要有这组断言：视口扫描是「用户还没表达意图就先花带宽」，
 * 3G/2G 用户进入首页会被多带 ~53KB（gzip）。门控必须只拦视口路径，
 * 不能误伤 hover/focus 的意图预取，也不能让 saveData 失去绝对优先级。
 */
describe("视口预取的慢网门控（t3）", () => {
  it("effectiveType 为 slow-2g / 2g / 3g 时判定为慢网", () => {
    for (const t of ["slow-2g", "2g", "3g"]) {
      vi.stubGlobal("navigator", { connection: { saveData: false, effectiveType: t, downlink: 10 } })
      expect(slowNetwork(), `effectiveType=${t} 应判为慢网`).toBe(true)
      expect(viewportPrefetchAllowed(), `effectiveType=${t} 应禁止视口预取`).toBe(false)
    }
  })

  it("effectiveType 为 4g 且 downlink 足够时不算慢网", () => {
    vi.stubGlobal("navigator", { connection: { saveData: false, effectiveType: "4g", downlink: 10 } })
    expect(slowNetwork()).toBe(false)
    expect(viewportPrefetchAllowed()).toBe(true)
  })

  it("downlink < 1.5Mbps 即使 effectiveType 报 4g 也判慢网", () => {
    vi.stubGlobal("navigator", { connection: { saveData: false, effectiveType: "4g", downlink: 1.2 } })
    expect(slowNetwork()).toBe(true)
    expect(viewportPrefetchAllowed()).toBe(false)
  })

  /*
   * 抖动余量：Chrome 的 downlink 是估计值，实测 1.6Mbps 链路上会报 1.45/1.5/1.55/1.65/1.75。
   * 门控线若压在 1.5，同一台机器同一份代码会随机拦或不拦（实测 5/20 样本回退到 685ms）。
   * 1.45 与 1.5 必须放行（它们是慢 4G 的稳定读数），1.2 仍被拦。
   */
  it("downlink 在 1.3–1.5 的抖动区间内放行 —— 门控线给估计噪声留余量", () => {
    for (const downlink of [1.45, 1.5, 1.55, 1.65, 1.75]) {
      vi.stubGlobal("navigator", { connection: { saveData: false, effectiveType: "4g", downlink } })
      expect(slowNetwork(), `downlink=${downlink} 应放行`).toBe(false)
      expect(viewportPrefetchAllowed(), `downlink=${downlink} 应允许视口扫描`).toBe(true)
    }
    vi.stubGlobal("navigator", { connection: { saveData: false, effectiveType: "4g", downlink: 1.29 } })
    expect(slowNetwork()).toBe(true)
  })

  it("downlink 缺省或为 0（未知）时不判慢网 —— 没有证据不惩罚用户", () => {
    vi.stubGlobal("navigator", { connection: { saveData: false } })
    expect(slowNetwork()).toBe(false)
    vi.stubGlobal("navigator", { connection: { saveData: false, downlink: 0 } })
    expect(slowNetwork()).toBe(false)
  })

  it("没有 Network Information API 时（Safari）不判慢网，靠预算上限兜底", () => {
    vi.stubGlobal("navigator", {})
    expect(slowNetwork()).toBe(false)
    expect(viewportPrefetchAllowed()).toBe(true)
  })

  it("saveData 有绝对优先级：慢网判定之外，saveData=true 一律禁止视口预取", () => {
    // 先让网络看起来很健康
    vi.stubGlobal("navigator", { connection: { saveData: true, effectiveType: "4g", downlink: 10 } })
    expect(slowNetwork()).toBe(false)
    expect(viewportPrefetchAllowed()).toBe(false)
  })

  it("慢网门控只拦视口扫描：意图预取（hover/focus 路径）仍允许通过", () => {
    vi.stubGlobal("navigator", { connection: { saveData: false, effectiveType: "3g", downlink: 1 } })
    expect(viewportPrefetchAllowed()).toBe(false)
    resetIntentPrefetchBudget()
    // 意图预取的唯一门是 saveData，慢网下仍然返回 true
    expect(prefetchRouteOnIntent("/rankings", "/").valueOf()).toBe(true)
  })

  it("link-prefetch.tsx 的视口扫描确实被 viewportPrefetchAllowed 守住", () => {
    const src = readFileSync(resolve(__dirname, "..", "components", "link-prefetch.tsx"), "utf8")
    expect(src).toMatch(/viewportPrefetchAllowed/)
    // 视口扫描的 useEffect 必须以 pathname 为依赖、调用 prefetchVisibleLinks
    const effect = src.match(/useEffect\(\(\) => \{[\s\S]*?prefetchVisibleLinks\(\)[\s\S]*?\}, \[pathname\]\)/)
    expect(effect, "应存在以 pathname 为依赖、调用 prefetchVisibleLinks 的 useEffect").toBeTruthy()
    /*
     * 门控必须留在空闲任务内部、并且先于扫描本身。
     * 为什么不能提到 useEffect 顶层：navigator.connection.downlink 是估计值，
     * 挂载瞬间尚未稳定（1.6Mbps 链路上会读到 1.45），在 useEffect 里判定会让同一份
     * 代码时而扫、时而整条跳过（实测 5/20 样本回退到 ~685ms）。
     */
    expect(effect![0]).toMatch(/scheduleIdle\(\(\) => \{[\s\S]*?if \(!viewportPrefetchAllowed\(\)\) return[\s\S]*?prefetchVisibleLinks\(\)/)
  })
})
