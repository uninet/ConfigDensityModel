import { useId } from "react"
import { Label } from "@/components/ui/label"
import { Input } from "@/components/ui/input"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Button } from "@/components/ui/button"
import {
  ENERGY_TYPES,
  HIGHLIGHT_DIMENSIONS,
  PRICE_BUCKETS,
  R_BANDS,
  SCENES,
  SCENE_IDS,
  SORT_OPTIONS,
  matchesScene,
  type EnergyType,
  type SceneId,
  type SortKey,
} from "@/lib/model"
import { CARS } from "@/lib/data"
import { TRIM_BY_SLUG } from "@/lib/site-catalog"

/**
 * 车型 → 能源类型（t11）。
 *
 * 为什么不从 cars.json 读：cars.json / cars-slim.json 都没有 energy 字段
 * （实测 276 条全为 undefined），Car 类型也没有。能源类型是**版本级**属性，
 * 真源在 site-catalog.json 的 trims[].energy；车与版本的对应键是 trimSlug。
 * 实测 276 台车 100% 能按 trimSlug 命中（缺 0 台），所以这里做成一次性 Map，
 * 既避免每个筛选项重复查表，也让「查询失败」只有一处兜底。
 */
const ENERGY_BY_CAR_ID = new Map<string, EnergyType | null>(
  CARS.map((car) => {
    const raw = car.trimSlug ? TRIM_BY_SLUG.get(car.trimSlug)?.energy : undefined
    const known = (ENERGY_TYPES as readonly string[]).includes(raw ?? "")
    // 未收录/未知一律记 null，不默认成「纯电」——那会把别的动力误算进纯电档。
    return [car.id, known ? (raw as EnergyType) : null] as const
  }),
)

/** 某台车的能源类型；库里没有则 null（消费端必须显式处理，不得当纯电）。 */
export function energyOf(carId: string): EnergyType | null {
  return ENERGY_BY_CAR_ID.get(carId) ?? null
}

/** 各能源档实际车数，用于 chip 上的计数（燃油档实测为 0，据实显示）。 */
export const ENERGY_COUNTS: Record<EnergyType, number> = (() => {
  const counts = Object.fromEntries(ENERGY_TYPES.map((e) => [e, 0])) as Record<EnergyType, number>
  for (const energy of ENERGY_BY_CAR_ID.values()) {
    if (energy) counts[energy] += 1
  }
  return counts
})()

export type FilterState = {
  query: string
  /** "all" 或亮点维度值之一；仅作筛选属性，不作排序键 */
  highlight: string
  band: string
  price: string
  /** "all" 或 ENERGY_TYPES 之一；数据源是 site-catalog 的 trims[].energy */
  energy: string
  /** 已选用车场景（多选取交集）；空数组 = 不按场景筛 */
  scenes: SceneId[]
  recommendedOnly: boolean
  sortKey: SortKey
  sortDir: "asc" | "desc"
}

export const DEFAULT_FILTERS: FilterState = {
  query: "",
  highlight: "all",
  band: "all",
  price: "all",
  energy: "all",
  scenes: [],
  recommendedOnly: false,
  sortKey: "rank",
  sortDir: "asc",
}

/* ── URL ↔ FilterState（t11）───────────────────────────────────────────
 * 参数名、合法值集合、默认值省略规则全部收在这里，页面只调这两个函数。
 * 之所以不留在 pages 里：筛选维度每加一个，页面就得跟着改两处（读/写），
 * 迟早出现「读认得、写忘了」的单边漂移。放这里以后加维度只动 FilterState
 * 与这两个函数，页面零改动。
 */

const VALID_HIGHLIGHTS = new Set<string>(["all", ...HIGHLIGHT_DIMENSIONS])
const VALID_BANDS = new Set(["all", ...R_BANDS.map((b) => b.id)])
const VALID_PRICES = new Set(["all", ...PRICE_BUCKETS.map((b) => b.id)])
const VALID_ENERGIES = new Set<string>(["all", ...ENERGY_TYPES])
const VALID_SCENES = new Set<string>(SCENE_IDS)
const VALID_SORTS = new Set<string>(SORT_OPTIONS.map((o) => o.key))
const VALID_DIRS = new Set(["asc", "desc"])

/**
 * 设计稿的排序参数名（delta / price）与站内 canonical key（peer / p0）对齐。
 * 读 URL 时把别名归一到 canonical，写 URL 时反向落别名——站内 chip/测试继续用
 * canonical，设计稿深链 ?sort=delta / ?sort=price 也能直接复现同一视图。
 */
const SORT_ALIAS_TO_KEY: Record<string, SortKey> = { delta: "peer", price: "p0" }
const SORT_KEY_TO_ALIAS: Partial<Record<SortKey, string>> = { peer: "delta", p0: "price" }
function canonicalSort(raw: string): string {
  return SORT_ALIAS_TO_KEY[raw] ?? raw
}
function urlSort(key: SortKey): string {
  return SORT_KEY_TO_ALIAS[key] ?? key
}

/** URL 参数名 → FilterState 字段的一览（改参数名只改这一张表）。 */
export const FILTER_PARAM_KEYS = {
  query: "q",
  highlight: "highlight",
  band: "band",
  price: "price",
  energy: "energy",
  scenes: "scene",
  recommendedOnly: "rec",
  sortKey: "sort",
  sortDir: "dir",
} as const

/** 排序默认值是 "peer"（与榜单「比同价位」的默认口径一致），其余维度默认 all/空。 */
const FALLBACK_SORT: SortKey = "peer"
const FALLBACK_DIR: FilterState["sortDir"] = "desc"

/**
 * 价位档自己的默认排序（2026-12-10 需求）。
 *
 * 10 万以下要「按实际配置密度排名」：这一档几乎全是 4–10 万的代步车，
 * 同价位邻域极窄，peer（比同价位）在这个区间里算出来的百分比主要反映
 * 「同一小段价格里谁贵一点」，反而不是用户想看的「谁更值」。实测 10 万以下
 * 55 款，peer 降序榜首是奇瑞QQ3 EV 420摩登版（密度 0.3734，全档第 21 位），
 * 而密度降序榜首是奔腾小马 222km 悦享（0.5882）——正是上游 10万以下段榜的
 * 第 1 名。两者榜单完全不同，所以这一档必须切默认口径。
 *
 * 其余档位保持 peer 降序不变：它们的价格带更宽，邻域拟合才有意义。
 * 传 "all"（不筛价位）时仍用全局 FALLBACK_SORT。
 */
const DENSITY_SORT_PRICE = "lt10"
export function defaultSortFor(price: string): { sortKey: SortKey; sortDir: FilterState["sortDir"] } {
  if (price === DENSITY_SORT_PRICE) return { sortKey: "density", sortDir: "desc" }
  return { sortKey: FALLBACK_SORT, sortDir: FALLBACK_DIR }
}

/**
 * 切价位档时同步排序：只有「当前排序正好是某一档的默认值」才跟着换。
 *
 * 为什么要判断而不是无脑覆盖：用户手动把排序挑成「R 指数」再看 10 万以下，
 * 是明确的意图，不能因为换了价位档就把他挑的列冲掉。反过来，如果他压根没动过
 * 排序（还停在上一档的默认值），那跟着档位换成新档默认值才是他期望的。
 */
export function withPriceDefaultSort(filters: FilterState, price: string): FilterState {
  const prev = defaultSortFor(filters.price)
  const next = defaultSortFor(price)
  const untouched = filters.sortKey === prev.sortKey && filters.sortDir === prev.sortDir
  return untouched
    ? { ...filters, price, ...next }
    : { ...filters, price }
}

/**
 * 空 URL 解析出来的状态，即「榜单页默认视图」。
 *
 * 它与 DEFAULT_FILTERS 故意不同：DEFAULT_FILTERS 是**清除按钮要回到的状态**
 * （sortKey "rank"/"asc"，即按原始名次正序看全集），而空 URL 是**首次进站的
 * 默认视图**（按「比同价位」降序，也就是这个站最想让人先看的那一列）。
 * 两者混用会让「清除筛选」把排序也悄悄改掉，所以这里显式区分，
 * 并由 filter-bar.test.tsx 的往返用例锁住。
 */
export const URL_DEFAULTS: FilterState = {
  ...DEFAULT_FILTERS,
  sortKey: FALLBACK_SORT,
  sortDir: FALLBACK_DIR,
}

export function filtersFromSearchParams(params: URLSearchParams): FilterState {
  const price = params.get(FILTER_PARAM_KEYS.price) ?? "all"
  const safePrice = VALID_PRICES.has(price) ? price : "all"
  // 价位档自己的默认排序优先：URL 没显式给 sort 时，10 万以下按密度降序。
  const priceDefault = defaultSortFor(safePrice)
  const rawSort = params.get(FILTER_PARAM_KEYS.sortKey)
  const sortKey = rawSort === null ? priceDefault.sortKey : canonicalSort(rawSort)
  const sortDir = params.get(FILTER_PARAM_KEYS.sortDir) ?? priceDefault.sortDir
  const highlight = params.get(FILTER_PARAM_KEYS.highlight) ?? "all"
  const band = params.get(FILTER_PARAM_KEYS.band) ?? "all"
  const energy = params.get(FILTER_PARAM_KEYS.energy) ?? "all"
  // 场景是多选：同一参数名可重复出现（?scene=family&scene=commute），
  // 这样值是稳定有序的数组，而不是逗号串——逗号串在 URL 里要额外转义且难读。
  const scenes = params
    .getAll(FILTER_PARAM_KEYS.scenes)
    .filter((s) => VALID_SCENES.has(s)) as SceneId[]
  return {
    query: params.get(FILTER_PARAM_KEYS.query) ?? "",
    highlight: VALID_HIGHLIGHTS.has(highlight) ? highlight : "all",
    band: VALID_BANDS.has(band) ? band : "all",
    price: safePrice,
    energy: VALID_ENERGIES.has(energy) ? energy : "all",
    // 去重：?scene=family&scene=family 不该变成两票
    scenes: [...new Set(scenes)],
    recommendedOnly: params.get(FILTER_PARAM_KEYS.recommendedOnly) === "1",
    sortKey: VALID_SORTS.has(sortKey) ? (sortKey as SortKey) : priceDefault.sortKey,
    sortDir: VALID_DIRS.has(sortDir) ? (sortDir as FilterState["sortDir"]) : priceDefault.sortDir,
  }
}

export function filtersToSearchParams(filters: FilterState): URLSearchParams {
  const params = new URLSearchParams()
  // 只写非默认值：默认状态产出空串，URL 保持干净、可读、可分享。
  if (filters.query) params.set(FILTER_PARAM_KEYS.query, filters.query)
  if (filters.highlight !== "all") params.set(FILTER_PARAM_KEYS.highlight, filters.highlight)
  if (filters.band !== "all") params.set(FILTER_PARAM_KEYS.band, filters.band)
  if (filters.price !== "all") params.set(FILTER_PARAM_KEYS.price, filters.price)
  if (filters.energy !== "all") params.set(FILTER_PARAM_KEYS.energy, filters.energy)
  for (const scene of filters.scenes) params.append(FILTER_PARAM_KEYS.scenes, scene)
  if (filters.recommendedOnly) params.set(FILTER_PARAM_KEYS.recommendedOnly, "1")
  // 与解析侧同一把尺子：该价位档的默认排序不写进 URL（10 万以下 = 密度降序），
  // 只有用户真的手动改成别的排序才落参数，URL 才不会被默认值污染。
  const priceDefault = defaultSortFor(filters.price)
  if (filters.sortKey !== priceDefault.sortKey) params.set(FILTER_PARAM_KEYS.sortKey, urlSort(filters.sortKey))
  if (filters.sortDir !== priceDefault.sortDir) params.set(FILTER_PARAM_KEYS.sortDir, filters.sortDir)
  return params
}

/**
 * D14 / G02：筛选控件统一 middle=40px 高度（对齐 Input/Select lg），
 * 复选框补 focus-visible ring；外层用 <section> 命名 landmark；
 * 结果数 aria-live 保留，键盘全路径可达（Tab 顺序 = DOM 顺序）。
 */
export function FilterBar({
  filters,
  onChange,
  resultCount,
  totalCount,
}: {
  filters: FilterState
  onChange: (next: FilterState) => void
  resultCount: number
  totalCount: number
}) {
  const queryId = useId()
  const highlightId = useId()
  const bandId = useId()
  const sectionId = useId()
  const scenesId = useId()

  const dirty =
    filters.query !== DEFAULT_FILTERS.query ||
    filters.highlight !== DEFAULT_FILTERS.highlight ||
    filters.band !== DEFAULT_FILTERS.band ||
    filters.price !== DEFAULT_FILTERS.price ||
    filters.energy !== DEFAULT_FILTERS.energy ||
    filters.scenes.length !== DEFAULT_FILTERS.scenes.length ||
    filters.recommendedOnly !== DEFAULT_FILTERS.recommendedOnly

  return (
    <section
      aria-labelledby={sectionId}
      className="mt-0"
    >
      <h2 id={sectionId} className="sr-only">车型筛选</h2>

      {/* 一行装完：搜索 + 两个下拉 + 清除。设计稿的筛选条只有价格 chips，
          但搜索/亮点/R 档位是既有能力（E2E 04 锁定），所以压成一行同高的控件。 */}
      <div className="filter-controls">
        <div className="relative min-w-0 flex-[1_1_220px]">
          {/* 用 aria-label 而不是 sr-only 的 <label>：sr-only 是 position:absolute 的
              1px 盒，在窄屏上会和后面「亮点」标签视觉重叠（check_design 实测）。 */}
          <Input
            id={queryId}
            type="search"
            aria-label="搜索车型"
            placeholder="搜车型名，如「零跑 A05」"
            value={filters.query}
            onChange={(e) => onChange({ ...filters, query: e.target.value })}
            className="h-8 text-[0.8125rem]"
          />
        </div>

        <div className="flex items-center gap-2">
          <Label htmlFor={highlightId} className="kicker kicker-muted shrink-0">
            亮点
          </Label>
          <Select
            value={filters.highlight}
            onValueChange={(value) =>
              onChange({ ...filters, highlight: value ?? "all" })
            }
          >
            <SelectTrigger id={highlightId} className="h-8 w-[8.5rem] text-[0.8125rem]">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">全部</SelectItem>
              {HIGHLIGHT_DIMENSIONS.map((dim) => (
                <SelectItem key={dim} value={dim}>{dim}</SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        <div className="flex items-center gap-2">
          <Label htmlFor={bandId} className="kicker kicker-muted shrink-0">
            R 档
          </Label>
          <Select
            value={filters.band}
            onValueChange={(value) => onChange({ ...filters, band: value ?? "all" })}
          >
            <SelectTrigger id={bandId} className="h-8 w-[7.5rem] text-[0.8125rem]">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">全部</SelectItem>
              {R_BANDS.map((band) => (
                <SelectItem key={band.id} value={band.id}>
                  {band.label}（{band.range}）
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        <label className="flex min-h-6 cursor-pointer items-center gap-1.5 text-[0.8125rem] text-muted-foreground">
          {/* 视觉 13px，热区 24×24（WCAG 2.5.8 最小目标）：勾选框本身撑到 24px，
              用负外边距把多出来的空间吃掉，行高不变。 */}
          <input
            type="checkbox"
            className="check-hit"
            checked={filters.recommendedOnly}
            onChange={(e) => onChange({ ...filters, recommendedOnly: e.target.checked })}
          />
          仅看有已核实亮点
        </label>

        <p aria-live="polite" className="tabular ml-auto text-[0.8125rem] text-muted-foreground">
          命中 <b className="font-semibold text-foreground">{resultCount}</b> / {totalCount} 款
        </p>

        {dirty ? (
          <Button
            variant="ghost"
            size="sm"
            className="h-8 px-2 text-[0.8125rem]"
            onClick={() =>
              onChange({ ...DEFAULT_FILTERS, sortKey: filters.sortKey, sortDir: filters.sortDir })
            }
          >
            清除筛选
          </Button>
        ) : null}
      </div>

      {/* 价格档：五个档位一眼看全，点一下就到。与 URL 的 price 参数同一状态。
          切档时若当前排序还停在「上一档的默认排序」，跟着换成新档的默认排序；
          用户手动选过别的排序（不是任何档的默认值）则保留，不擅自改他挑的列。
          这样点「10 万以下」进来就是按实际配置密度排，点回「全部」又回到比同价位。 */}
      <nav aria-label="按价位筛选" className="filter-bar">
        <button
          type="button"
          aria-pressed={filters.price === "all"}
          onClick={() => onChange(withPriceDefaultSort(filters, "all"))}
          className={filters.price === "all" ? "chip is-active" : "chip"}
        >
          全部
          <span className="tabular">{totalCount}</span>
        </button>
        {PRICE_BUCKETS.map((bucket) => (
          <button
            key={bucket.id}
            type="button"
            aria-pressed={filters.price === bucket.id}
            onClick={() => onChange(withPriceDefaultSort(filters, bucket.id))}
            className={filters.price === bucket.id ? "chip is-active" : "chip"}
          >
            {bucket.label}
            <span className="tabular">
              {CARS.filter((c) => c.priceBandId === bucket.id).length}
            </span>
          </button>
        ))}
      </nav>

      {/* 能源档：4 个选项用 chip 而非下拉——档位少、且燃油档在库内 0 款，
          用 chip 才能把「暂未收录」这个事实直接印在界面上（下拉藏起来就说不清了）。
          不叫「动力」是因为它筛的是 energy 字段原值，不是动力参数表。 */}
      <nav aria-label="按能源类型筛选" className="filter-bar mt-2">
        <button
          type="button"
          aria-pressed={filters.energy === "all"}
          onClick={() => onChange({ ...filters, energy: "all" })}
          className={filters.energy === "all" ? "chip is-active" : "chip"}
        >
          全部能源
          <span className="tabular">{totalCount}</span>
        </button>
        {ENERGY_TYPES.map((energy) => {
          const count = ENERGY_COUNTS[energy]
          const active = filters.energy === energy
          // 库内 0 款：渲染成真 disabled 按钮 + 明写原因，不给假数字也不留可点的假入口。
          if (count === 0) {
            return (
              <button
                key={energy}
                type="button"
                disabled
                aria-disabled="true"
                title={`本站暂未收录${energy}车型`}
                className="chip cursor-not-allowed opacity-60"
              >
                {energy}
                <span className="tabular">暂未收录</span>
              </button>
            )
          }
          return (
            <button
              key={energy}
              type="button"
              aria-pressed={active}
              onClick={() => onChange({ ...filters, energy })}
              className={active ? "chip is-active" : "chip"}
            >
              {energy}
              <span className="tabular">{count}</span>
            </button>
          )
        })}
      </nav>

      {/* 用车场景：多选，取交集；每条判据都印在按钮下面，屏幕上能自证。
          不叫「用途」是因为它筛的是维度分阈值，不是车身形态（车身类别在
          rankings 页下方已有独立区块），两者不能混为一谈。 */}
      <div className="filter-bar mt-2 items-start">
        <span id={scenesId} className="kicker kicker-muted shrink-0 self-center">
          场景
        </span>
        <div aria-labelledby={scenesId} role="group" className="flex flex-wrap gap-2">
          {SCENES.map((scene) => {
            const active = filters.scenes.includes(scene.id)
            const count = CARS.filter((c) => matchesScene(c, scene)).length
            return (
              <button
                key={scene.id}
                type="button"
                aria-pressed={active}
                title={scene.basis}
                onClick={() =>
                  onChange({
                    ...filters,
                    scenes: active
                      ? filters.scenes.filter((s) => s !== scene.id)
                      : [...filters.scenes, scene.id],
                  })
                }
                className={active ? "chip is-active" : "chip"}
              >
                {scene.label}
                <span className="tabular">{count}</span>
              </button>
            )
          })}
        </div>
      </div>

      {/* 判据行：把当前选中场景的口径原文写出来，避免「家庭」这种词被自由解释。
          未选场景时不占位，避免筛选条在默认状态下多出一行噪音。 */}
      {filters.scenes.length > 0 ? (
        <p className="mt-2 text-[0.75rem] text-muted-foreground">
          {filters.scenes
            .map((id) => SCENES.find((s) => s.id === id))
            .filter((s): s is (typeof SCENES)[number] => Boolean(s))
            .map((s) => `${s.label}＝${s.basis}`)
            .join("；")}
          （多个场景取交集）
        </p>
      ) : null}
    </section>
  )
}
