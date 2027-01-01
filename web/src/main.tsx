import { StrictMode, Suspense, lazy, useEffect } from "react"
import { hydrateRoot } from "react-dom/client"
import { BrowserRouter, useNavigate } from "react-router-dom"
import "./index.css"

/**
 * App 走分包（而不是静态 import）。
 *
 * 静态 import 会把 App → app-shell → lib/data 全链拉进入口的 modulepreload
 * 关键路径：data chunk 单块 gzip 就 128KB，比入口自身还大。实测（150ms RTT /
 * 1.6Mbps / 4x CPU）静态 import 时 hydration 要等 data 下完（≈1.74s），
 * 而死区 = painted(≈0.95s) → hydrated(≈1.74s) ≈ 805ms。
 *
 * 改成 dynamic import 后入口只依赖 react-dom + 路由，能立刻 hydrate；App 分包
 * 在路上时 React 停在下面的 Suspense 边界上 —— 关键前提是服务端产物必须带
 * 同一条边界（renderToString 才保留 `<!--$-->`），这一点由 prerender.mjs 保证：
 * 它渲染的是同一个 Suspense 包裹的同一棵树。实测此时 React 保留服务端 HTML
 * 原样在屏上，不画骨架、不 mismatch。
 */
const App = lazy(() => import("./App.tsx"))

// T7 / O2：设计类型标记，供外壳与工具识别当前页面契约（data-radius / data-buttons / data-motion）。
const rootEl = document.documentElement
rootEl.dataset.type = "software"
rootEl.dataset.radius = "md"
rootEl.dataset.buttons = "md"
rootEl.dataset.motion = "off"

/** 死区期间 index.html 内联守卫写入的队列与开关（T1-B / T31）。 */
type QueuedNav = { el: Element | null; path: string }
type T1Window = Window & {
  __t1NavQueue?: QueuedNav[]
  __t1CtlQueue?: HTMLElement[]
  __t1RouterLive?: boolean
}

const t1w = window as T1Window

/** 元素上是否已经有 React 处理器（fiber 或 props 键）。 */
function hasReactHandler(el: Element | null): boolean {
  if (!el) return false
  for (const k in el) {
    if (k.startsWith("__reactProps$") || k.startsWith("__reactFiber$")) return true
  }
  return false
}

/**
 * T31：把死区里拦下的点击交还给 React，逐元素放行。
 *
 * 为什么不是「水合完成就整体放行」（T1 的做法，已证明不够）：
 *  ① 水合在 ≈710ms 完成，但页面自己的 lazy chunk 要到 ≈1650–2074ms 才到，
 *     中间 662–1209ms 里守卫已撤、链接却还没有处理器 → 点链接退化成整页重载
 *     （CDP 实测主帧导航 2 次），点按钮被完全丢弃（URL 与内容都不变）。
 *  ② 就算等到 chunk 到，水合也是**分片**的：实测 /rankings 在 1396ms 时页头
 *     11 个链接已有处理器，正文 52 个要等到 1952ms。任何「全局开关」都会在
 *     1396–1952ms 之间把正文链接重新交给浏览器。
 *
 * 所以守卫改成逐元素判断（见 index.html 的 hasReactHandler），本组件只负责：
 * 收到 t1:queued 后轮询队列，哪个元素挂上处理器就重新点它一次。
 * 重新点击时守卫会看到该元素已有处理器而直接放行，交给 React Router 原生处理，
 * 不会形成循环。
 *
 * 渲染 null，不产生 DOM（因此不影响与预渲染产物的逐节点对齐）。
 */
function DeadWindowNavBridge() {
  const navigate = useNavigate()

  useEffect(() => {
    let timer: number | undefined

    const flush = () => {
      const navQueue = t1w.__t1NavQueue ?? []
      const ctlQueue = t1w.__t1CtlQueue ?? []
      t1w.__t1NavQueue = navQueue
      t1w.__t1CtlQueue = ctlQueue

      // 只回放「最后一个」：前面几次被后续点击覆盖，等价于用户最终想去的地方。
      // 优先对原节点 click()，让 React Router 走它自己的 onClick（保留 replace/state
      // 语义）；节点已不在文档里时退回 navigate(path)。
      const nav = [...navQueue].reverse().find((x) => x && typeof x === "object")
      if (nav) {
        navQueue.length = 0
        if (nav.el instanceof Element && nav.el.isConnected && hasReactHandler(nav.el)) {
          ;(nav.el as HTMLElement).click()
        } else if (nav.path && nav.path !== window.location.pathname + window.location.search) {
          navigate(nav.path, { replace: true })
        }
        return
      }

      const ctl = [...ctlQueue]
        .reverse()
        .find((el) => el instanceof Element && el.isConnected && hasReactHandler(el))
      if (ctl) {
        ctlQueue.length = 0
        ;(ctl as HTMLElement).click()
      }
    }

    // 有排队就每 16ms 试一次；队列空了就停（下一次点击会再次唤醒）。
    const tick = () => {
      flush()
      const pending =
        (t1w.__t1NavQueue?.length ?? 0) + (t1w.__t1CtlQueue?.length ?? 0)
      if (pending === 0 && timer !== undefined) {
        window.clearInterval(timer)
        timer = undefined
      }
    }

    const onQueued = () => {
      if (timer !== undefined) return
      timer = window.setInterval(tick, 16)
      tick()
    }

    window.addEventListener("t1:queued", onQueued)
    // 挂载前可能已经有排队（水合窗口内点的），补一次
    onQueued()

    return () => {
      window.removeEventListener("t1:queued", onQueued)
      if (timer !== undefined) window.clearInterval(timer)
    }
  }, [navigate])

  return null
}

/**
 * T1-A：就地接管预渲染 DOM，绝不重建。
 *
 * 旧实现用 createRoot，会把 <div id="root"> 里的预渲染全文整体丢弃、换成一屏
 * PageFallback 骨架，再等 React 画回来 —— 用户看到「内容已出现 → 标题消失 →
 * 标题再出现」，这段时间站内链接也没有 React 处理器。
 *
 * 只把 createRoot 换成 hydrateRoot 还不够，必须同时满足两条：
 *  ① 树一致：预渲染复用 App.tsx 的同一个 AppTree（scripts/prerender.mjs 不再
 *     手写 `TooltipProvider > StaticRouter > AppShell > Routes > Route` 那套旧树）；
 *  ② 渲染器带边界：预渲染用 renderToString 而非 renderToStaticMarkup ——
 *     后者会吞掉 Suspense 的 `<!--$-->` 边界注释，实测即使子组件同步就位也照样
 *     React #418 并丢弃整棵服务端 DOM。
 * 满足这两条后，水合瞬间页面分包即使还在路上，React 19 也会保留服务端 HTML
 * 直到分包到达（实测 flips=0、服务端 h1 节点存活、无报错），不会画骨架屏。
 */
hydrateRoot(
  document.getElementById("root")!,
  <StrictMode>
    <BrowserRouter>
      {/* 这条 Suspense 与 prerender.mjs 侧一一对应（服务端包了同一条边界）。
          fallback 为 null：挂起期间保留服务端 HTML 原样在屏上，绝不画骨架屏。 */}
      <Suspense fallback={null}>
        <App />
      </Suspense>
      <DeadWindowNavBridge />
    </BrowserRouter>
  </StrictMode>,
)
