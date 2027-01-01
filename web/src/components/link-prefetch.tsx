import { useEffect } from "react"
import { useLocation } from "react-router-dom"
import {
  prefetchRouteOnIntent,
  resetIntentPrefetchBudget,
  viewportPrefetchAllowed,
} from "@/lib/router"

/**
 * t3 / T3：全局意图预取（进入视口 / hover / focus 即预拉目标页 chunk）。
 *
 * 为什么是「全局委托」而不是给每个 Link 加 onPointerEnter：
 * - 页面里的链接由 10 个页面组件各自渲染，逐个接线等于改 pages/（本任务写域外），
 *   而且以后新增链接必然漏接。挂在 document 上只写一次，站内 **所有** a[href]
 *   自动生效，包括以后新加的。
 * - 用 pointerover / focusin 而不是 pointerenter：pointerenter 不冒泡，
 *   委托到 document 需要 capture 阶段兜底；pointerover 与 focusin 本身冒泡，
 *   行为更可预期（关键盘聚焦同样能触发）。
 *
 * 三类触发（都在 router.prefetchRouteOnIntent 里做去重与名额判定）：
 *   1. 进入视口（scan 通道）：路由切换后空闲时扫一遍「此刻真的在主内容区里、
 *      且在视口内的站内链接」，按 DOM 顺序取，名额用完即停。
 *      **这是触摸端唯一的预取来源**（见下方「触摸端说明」）。
 *      **只扫 main 之内**（t15）：页头导航在每个页面都渲染且永远在视口里，
 *      把它算进候选等于「任何页面都先预取 overview + rankings」。
 *   2. 指针移入站内 <a href="/...">（pointerover，**不受 main 限制**，含页头导航）；
 *   3. 键盘 Tab 聚焦站内 <a href="/...">（focusin，同样不受 main 限制）。
 *      2/3 是用户主动指向，走 intent 通道，比 1 的穷举更该保留。
 *
 * 名额（t23 拆通道 + t24b 加总额闸门，两件事都要看）：
 *   两条通道**合计**只能预取 TOTAL_PREFETCH_BUDGET = 2 个路由，加上 App.tsx
 *   首屏空闲那 1 个既有车详情，**页面入口 chunk 总额 = 3**（这是硬边界）。
 *   intent 与 scan 各有自己的小上限（各 2），但它们**不是可相加的额度** ——
 *   总额闸门先于通道判定。意图优先：扫描在空闲期先跑，但只能领
 *   TOTAL - INTENT_RESERVED_SLOTS = 1 个，永远给意图留 1 个席位。
 *   代价如实写在 router.ts 的 INTENT_RESERVED_SLOTS 注释里：扫描先跑时意图只剩 1 个。
 *
 * 触摸端说明（t23 更正陈述，勿再写「focusin 覆盖触摸」）：
 *   手指点下去时浏览器合成的 pointerover / focusin 与 click 只差 **1.9–2.6ms**，
 *   而 chunk 请求要等到事件之后 29–53ms 才发出（t16 §4，`probe-touch-intent.mjs`）。
 *   即「意图信号与点击同刻」，拿不到任何提前量。所以：
 *   **触摸端预取完全依赖第 1 条的视口扫描；focusin 只是事件会触发，不提供提前量。**
 *   慢网 / saveData 下扫描被门控关掉时，触摸端就没有预取来源，点击走完整往返
 *   （实测 412.6ms）—— 这是已知缺口，见交付说明，不要当成已覆盖。
 *
 * 取消/不触发条件（全部在 router.ts 里判定，组件不重复实现）：
 *   - navigator.connection.saveData === true（用户开了省流量）；
 *   - 链接指向站外 origin、只到 #hash、带 download 或 target 非 _self；
 *   - 链接带 data-prefetch="off"（单链接显式退出）；
 *   - 目标就是当前所在路由（代码已在内存里）；
 *   - 本次页面停留已经预取过该路由（去重，跨通道共享）；
 *   - 两条通道**合计**名额已用完（TOTAL_PREFETCH_BUDGET = 2）；
 *   - 本次停留**该通道**名额已用完（scan 实际最多 1 个，intent 最多 2 个）。
 *
 * 已在飞行中的 chunk 不提供 abort：ES module 的 import() 无法真正取消，
 * 强行 abort 只会让点击时重新发一次请求，反而更慢。浪费由「合计 ≤2 个」兜住。
 */
const OPT_OUT_ATTRIBUTE = "data-prefetch"

/** 视口扫描只在空闲时跑，避免和首屏 LCP 抢带宽。 */
function scheduleIdle(task: () => void, timeoutMs = 2000): void {
  const w = window as Window & {
    requestIdleCallback?: (cb: () => void, opts?: { timeout: number }) => number
  }
  if (typeof w.requestIdleCallback === "function") w.requestIdleCallback(task, { timeout: timeoutMs })
  else window.setTimeout(task, 0)
}

/** 从事件目标向上找最近的站内链接，返回它的 pathname；不适用则 null。 */
function intentPathFrom(target: EventTarget | null): string | null {
  if (!(target instanceof Element)) return null
  const anchor = target.closest("a[href]")
  if (!(anchor instanceof HTMLAnchorElement)) return null
  return anchorPath(anchor)
}

/** 单个 <a> 是否值得预取；值得则返回它的 pathname。 */
function anchorPath(anchor: HTMLAnchorElement): string | null {
  if (anchor.getAttribute(OPT_OUT_ATTRIBUTE) === "off") return null
  if (anchor.hasAttribute("download")) return null
  if (anchor.target && anchor.target !== "_self") return null
  // 同页锚点（#main、/method#changelog 里的纯 #）不预取任何 chunk
  const raw = anchor.getAttribute("href")
  if (!raw || raw.startsWith("#")) return null
  let url: URL
  try {
    url = new URL(raw, window.location.origin)
  } catch {
    return null
  }
  if (url.origin !== window.location.origin) return null
  // chunk 只由 path 决定，query/hash 不参与：/rankings?q=xx 与 /rankings 同一个 chunk
  return url.pathname
}

/** 此刻是否真的落在视口内（含部分可见）。 */
function inViewport(el: Element): boolean {
  const rect = el.getBoundingClientRect()
  if (rect.width === 0 && rect.height === 0) return false
  const vh = window.innerHeight || document.documentElement.clientHeight
  const vw = window.innerWidth || document.documentElement.clientWidth
  return rect.bottom > 0 && rect.top < vh && rect.right > 0 && rect.left < vw
}

/**
 * 扫当前视口内的站内链接并按 DOM 顺序预取。
 * 不遍历全站 DOM 再无条件预热：只处理「此刻用户真的看得见」的链接，
 * 且每个链接都要再过一遍 prefetchRouteOnIntent 的去重 + 名额判定。
 *
 * t15：候选范围从「全文档 a」收窄到「主内容区 a」。
 *
 * 为什么必须收窄：站点头部的导航（/、/rankings、/series、/method）在**每个**
 * 页面都渲染、且永远在视口内，于是任何页面一进来就会先把 overview(14.5KB) 和
 * rankings(39.4KB) 两个大块预取掉 —— 而用户可能只是在读 /method 的算法说明。
 * 实测 /method 预取净成本 76.6KB，其中 53.9KB 来自这两个导航链接
 * （runs/2026-12-05/t15/count-route-cost.mjs 修前数据）。
 *
 * t23 更正（t16-F5）：早先这里写「/method 的 main 内没有任何站点链接」是**错的**。
 * 实测 main 内有 5 条（/method#sources、mailto:、/、/rankings、/series），
 * 但**全部位于视口外**（top 2897 / 6046 / 6194），所以扫描命中 0 条。
 * 结论（该页净成本 0KB）不变，但这个错误陈述曾让「名额饥饿」的验证设计打偏 ——
 * 用「名额本来就空闲的页面」去证明「名额不够时不饥饿」，是无效判据。
 * 饥饿只能在没有门控拦扫描、且扫描真能命中 ≥2 条视口内链接的页面上验
 * （例如首页 /，见 runs/2026-12-05/t23/probe-hover-isolated.mjs）。
 *
 * 这不是砍功能：用户真的把指针移到导航上时，pointerover 那条路照样预取 ——
 * 那条路是「用户主动指向」，与这里的「用户还没表达意图」不是一回事。
 *
 * 找不到 main（例如 404 页或异常态）时退回全文档，避免整条视口预取失效。
 */
function prefetchVisibleLinks(): void {
  const current = window.location.pathname
  const scope = document.querySelector("main") ?? document
  const anchors = scope.querySelectorAll<HTMLAnchorElement>("a[href]")
  for (const anchor of anchors) {
    const path = anchorPath(anchor)
    if (!path) continue
    if (!inViewport(anchor)) continue
    // 走 scan 通道：名额与 hover/focus 的 intent 通道分开（t23 / t16-F1），
    // 扫描再贪心也挤不掉用户真正指向的那个链接。
    if (!prefetchRouteOnIntent(path, current, { channel: "scan" })) {
      // false 可能是「已预取 / 就是当前路由 / 扫描名额用完」，三种都不该继续扫
      continue
    }
  }
}

export function LinkPrefetch() {
  const { pathname } = useLocation()

  // 每次路由切换重置「本次停留」的预取去重表与名额
  useEffect(() => {
    resetIntentPrefetchBudget()
  }, [pathname])

  // 进入视口即预取：路由切换后等空闲再扫，避免和首屏渲染抢带宽。
  //
  // 门控放在**空闲任务内部**而不是 useEffect 里：navigator.connection.downlink 是
  // Chrome 的估计值，页面刚挂载时往往还没稳定（实测同一 1.6Mbps 链路在挂载瞬间
  // 会读到 1.45，几秒后稳定到 1.65–1.75）。在 useEffect 里判定，会让同一份代码
  // 时而扫、时而整条跳过 —— 实测 5/20 样本因此退化成点击后才下载（~685ms）。
  // 放到空闲任务里，判定发生在估计值稳定之后，且每帧只判定一次、成本可忽略。
  // hover、focus 两条意图路径不受这个门控影响 —— 那是用户主动指向，值得抢这 100ms。
  useEffect(() => {
    scheduleIdle(() => {
      if (!viewportPrefetchAllowed()) return
      prefetchVisibleLinks()
    })
  }, [pathname])

  useEffect(() => {
    const onIntent = (event: Event) => {
      const path = intentPathFrom(event.target)
      if (!path) return
      prefetchRouteOnIntent(path, window.location.pathname)
    }
    const opts: AddEventListenerOptions = { passive: true }
    document.addEventListener("pointerover", onIntent, opts)
    document.addEventListener("focusin", onIntent, opts)
    return () => {
      document.removeEventListener("pointerover", onIntent)
      document.removeEventListener("focusin", onIntent)
    }
  }, [])

  return null
}
