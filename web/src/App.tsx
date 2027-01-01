import {
  Component,
  createContext,
  lazy,
  Suspense,
  useContext,
  useEffect,
  type ComponentType,
  type ErrorInfo,
  type ReactNode,
} from "react"
import { Navigate, Route, Routes, useLocation, useParams } from "react-router-dom"
import { findCar } from "@/lib/data"
import { findSiteTrim } from "@/lib/site-catalog"
import { TooltipProvider } from "@/components/ui/tooltip"
import { AppShell } from "@/components/app-shell"
import NotFoundPage from "@/pages/not-found"
import {
  loadCarDetail,
  loadEnPages,
  loadCompare,
  loadKRules,
  loadMatrix,
  loadMethod,
  loadModel,
  loadOverview,
  loadRankings,
  loadSearch,
  loadSeriesDetail,
  loadSeriesIndex,
  loadTrimDetail,
  prefetchHighIntentRoutes,
} from "@/lib/router"

// 十页懒加载分包（t6 + t7）：lazy 与预取共用 router.ts 的单例 loader，首屏不加载全部页面代码
const OverviewPage = lazy(loadOverview)
const RankingsPage = lazy(loadRankings)
const MatrixPage = lazy(loadMatrix)
const SearchPage = lazy(loadSearch)
const CarDetailPage = lazy(loadCarDetail)
const ComparePage = lazy(loadCompare)
const ModelPage = lazy(loadModel)
const KRulesPage = lazy(loadKRules)
const MethodPage = lazy(loadMethod)
const SeriesIndexPage = lazy(loadSeriesIndex)
const SeriesDetailPage = lazy(loadSeriesDetail)
const TrimDetailPage = lazy(loadTrimDetail)
const EnRouteView = lazy(loadEnPages)


/**
 * T1：页面组件表。
 *
 * 抽成一张表是为了让预渲染（scripts/prerender.mjs）能复用**同一棵树**：
 * 它把同名的同步组件塞进同一张表，树形、层级、Suspense 位置、fallback 一律不变，
 * 只有「页面组件从哪来」不同。
 *
 * 改造前 prerender.mjs 自己手写了一套
 * `TooltipProvider > StaticRouter > AppShell > Routes > 单条 Route`，
 * 而客户端是 `… > RouteErrorBoundary > Suspense(fallback=骨架) > Routes(12 条)`，
 * 多出两层、路由条数也不同 → hydrateRoot 必然判 mismatch（React #418），
 * 丢弃整棵服务端 DOM 重画，于是「正文已可见 → 标题消失 → 标题回来」。
 */
export type PageModules = Record<
  | "overview"
  | "rankings"
  | "matrix"
  | "search"
  | "carDetail"
  | "compare"
  | "model"
  | "kRules"
  | "method"
  | "seriesIndex"
  | "seriesDetail"
  | "trimDetail"
  | "enOverview"
  | "enRankings"
  | "enCarDetail"
  | "enMethod"
  | "notFound",
  ComponentType
>

const lazyPages: PageModules = {
  overview: OverviewPage,
  rankings: RankingsPage,
  matrix: MatrixPage,
  search: SearchPage,
  carDetail: CarDetailPage,
  compare: ComparePage,
  model: ModelPage,
  kRules: KRulesPage,
  method: MethodPage,
  seriesIndex: SeriesIndexPage,
  seriesDetail: SeriesDetailPage,
  trimDetail: TrimDetailPage,
  enOverview: EnRouteView,
  enRankings: EnRouteView,
  enCarDetail: EnRouteView,
  enMethod: EnRouteView,
  notFound: NotFoundPage,
}

const PageModulesContext = createContext<PageModules>(lazyPages)

/**
 * T18：路由级骨架屏（替换原来只有一行「页面加载中…」的纯文字占位）。
 * 骨架形状与真实页面一致（标题条 + 统计条 + 卡片块），切换时视觉跳动更小；
 * 文案仍保留给读屏（role="status" + sr-only），骨架本身 aria-hidden。
 */
function PageFallback() {
  return (
    <div
      className="mx-auto w-full max-w-[var(--content-max)] px-[var(--content-pad)] py-10"
      role="status"
      aria-busy="true"
      aria-label="页面加载中"
    >
      <div aria-hidden="true" className="space-y-3">
        <div className="h-3 w-40 animate-pulse rounded bg-muted motion-reduce:animate-none" />
        <div className="h-9 w-72 max-w-full animate-pulse rounded bg-muted motion-reduce:animate-none" />
        <div className="h-4 w-full max-w-measure animate-pulse rounded bg-muted motion-reduce:animate-none" />
        <div className="h-4 w-3/4 max-w-measure animate-pulse rounded bg-muted motion-reduce:animate-none" />
      </div>
      <div aria-hidden="true" className="grid grid-cols-[minmax(0,1fr)] gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <div
            key={i}
            className="h-24 animate-pulse rounded-xl border border-border bg-muted/50 motion-reduce:animate-none"
          />
        ))}
      </div>
      <div
        aria-hidden="true"
        className="h-64 animate-pulse rounded-xl border border-border bg-muted/40 motion-reduce:animate-none"
      />
    </div>
  )
}

/** 运行时异常兜底（P2-11a）：显示可读错误 UI 而非白屏 */
class RouteErrorBoundary extends Component<
  { children: ReactNode },
  { error: Error | null }
> {
  state = { error: null as Error | null }

  static getDerivedStateFromError(error: Error) {
    return { error }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    // 静态站无上报后端，仅控制台留痕供排查
    console.error("Valuemoto 路由渲染异常", error, info.componentStack)
  }

  render() {
    if (this.state.error) {
      return (
        <div className="mx-auto w-full max-w-3xl px-4 py-20 text-center sm:px-6" role="alert">
          <h1 className="font-heading text-2xl font-semibold">页面暂时无法显示</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            渲染时发生异常，数据本身未受影响。可尝试刷新页面或返回总览。
          </p>
          <pre className="mt-4 overflow-x-auto rounded-lg border border-border bg-muted/40 p-3 text-left text-xs text-muted-foreground">
            {this.state.error.message}
          </pre>
          <button
            type="button"
            onClick={() => {
              this.setState({ error: null })
              window.location.assign("/")
            }}
            className="mt-6 inline-flex min-h-11 items-center rounded-lg bg-primary px-4 text-sm font-medium text-primary-foreground"
          >
            返回总览
          </button>
        </div>
      )
    }
    return this.props.children
  }
}

/** Legacy /cars/:id → 语义化详情（客户端 301 等价；服务端 301 见 public/_redirects）。 */
function LegacyCarRedirect() {
  const { id } = useParams()
  const to =
    findCar(id)?.detailPath ??
    findSiteTrim(id ?? "")?.detailPath ??
    "/series"
  return <Navigate to={to} replace />
}

/**
 * Legacy /trim/:legacySlug → 语义化详情。
 * 已评分版本有英文 detailPath，301 到规范 URL；待补版本尚无英文 slug，
 * 保持在原路径渲染（noindex，不改其可访问性）。
 */
function LegacyTrimRedirect() {
  const { id } = useParams()
  const entry = findSiteTrim(id ?? "")
  const pages = useContext(PageModulesContext)
  if (entry?.detailPath) return <Navigate to={entry.detailPath} replace />
  const TrimDetail = pages.trimDetail
  return <TrimDetail />
}

/**
 * T1：唯一的应用树 —— 客户端水合与构建期预渲染共用。
 *
 * 树形固定为 TooltipProvider > AppShell > RouteErrorBoundary > Suspense > Routes，
 * 12 条路由全部声明，与命中与否无关（预渲染时未命中的路由自然不产出 DOM）。
 * 预渲染用 pages 属性注入同步页面组件，客户端用默认的 lazy 表；
 * 两侧逐层对齐，hydrateRoot 才能就地接管服务端 DOM 而不判 mismatch。
 */
export function AppTree({ pages }: { pages?: PageModules }) {
  // t6 / P2 + t15：首屏挂载后浏览器空闲时预取车型详情 chunk，冷点击不再等分包网络往返。
  // t15 起按路由收敛：只在「看得到车型列表」的页面（/、/rankings、/series）预取，
  // /method、/model 这类说明页正文里没有任何车型链接，预取等于纯浪费 9.5KB。
  // 依赖 [pathname] 而非 []：站内软导航到 /rankings 后，该页的车型卡片同样值得预热。
  const { pathname } = useLocation()
  useEffect(() => {
    prefetchHighIntentRoutes(pathname)
  }, [pathname])

  const p = pages ?? lazyPages
  // JSX 里首字母小写的标签会被当成内置元素，故页面组件一律取大写别名。
  const {
    overview: Overview,
    rankings: Rankings,
    matrix: Matrix,
    search: Search,
    carDetail: CarDetail,
    compare: Compare,
    model: Model,
    kRules: KRules,
    method: Method,
    seriesIndex: SeriesIndex,
    seriesDetail: SeriesDetail,
    notFound: NotFound,
    enOverview: EnOverview,
    enRankings: EnRankings,
    enCarDetail: EnCarDetail,
    enMethod: EnMethod,
  } = p
  const enModules = pages ?? lazyPages
  void enModules
  return (
    <PageModulesContext.Provider value={p}>
      <TooltipProvider>
        <AppShell>
          <RouteErrorBoundary>
            <Suspense fallback={<PageFallback />}>
              <Routes>
                <Route path="/" element={<Overview />} />
                <Route path="/rankings" element={<Rankings />} />
                <Route path="/matrix" element={<Matrix />} />
                <Route path="/search" element={<Search />} />
                <Route path="/market" element={<Navigate to="/rankings" replace />} />
                {/* P0 SEO：详情链接一律车系英文名 slug，禁止 /cars/c171 数字 ID */}
                <Route path="/cars/:seriesSlug/:trimSlug" element={<CarDetail />} />
                <Route path="/compare" element={<Compare />} />
                <Route path="/model" element={<Model />} />
                <Route path="/k-rules" element={<KRules />} />
                <Route path="/method" element={<Method />} />
                <Route path="/series" element={<SeriesIndex />} />
                <Route path="/series/:key" element={<SeriesDetail />} />
                <Route path="/trim/:id" element={<LegacyTrimRedirect />} />
                <Route path="/en" element={<EnOverview />} />
                <Route path="/en/rankings" element={<EnRankings />} />
                <Route path="/en/method" element={<EnMethod />} />
                <Route path="/en/cars/:seriesSlug/:trimSlug" element={<EnCarDetail />} />
                <Route path="/cars/:id" element={<LegacyCarRedirect />} />
                <Route path="*" element={<NotFound />} />
              </Routes>
            </Suspense>
          </RouteErrorBoundary>
        </AppShell>
      </TooltipProvider>
    </PageModulesContext.Provider>
  )
}

export default function App() {
  return <AppTree />
}
