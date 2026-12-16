import { useMemo, useState } from "react"
import { Link, useSearchParams } from "react-router-dom"
import type { Car } from "@/lib/types"
import { Button } from "@/components/ui/button"
import { AddToCompareButton } from "@/components/compare-dock"
import {
  DEFAULT_FILTERS,
  FilterBar,
  energyOf,
  filtersFromSearchParams,
  filtersToSearchParams,
  withPriceDefaultSort,
  type FilterState,
} from "@/components/filter-bar"
import { ANCHOR, BASELINE_VERSION, carDetailHref, CARS, DATA_AS_OF, DATA_SNAPSHOT_VERSION, MODEL_VERSION } from "@/lib/data"
import ElectricTypeGuide from "@/components/electric-type-guide"
import { carHaystack } from "@/lib/search"
import {
  PRICE_BUCKETS,
  matchesScenes,
  sortCars,
  type SortKey,
} from "@/lib/model"
import {
  bucketOf,
  formatDelta,
  lacksItems,
  peerDelta,
} from "@/lib/peer"
import { displayDensity } from "@/lib/display-density"
import { GATE_FAIL_IDS } from "@/pages/gate-flags"
import { SITE_CATALOG, TRIM_BY_SLUG } from "@/lib/site-catalog"

/** G4② · 智驾门槛只读展示标注：只查常量，不参与打分/排序/名次。 */
function isGateFail(carId: string): boolean {
  return GATE_FAIL_IDS.has(carId)
}

/** 设计稿 20 行/页；名次用 car.rank（全榜固定名次），不因筛选重排。 */
const PAGE_SIZE = 20

/**
 * 车型 → 品牌：cars.json 无 brand 字段，按 trimSlug → site-catalog.trims[].series
 * → site-catalog.series[].brand 派生。缺失记空串，不做猜测。
 */
const SERIES_BY_KEY = new Map(SITE_CATALOG.series.map((s) => [s.key, s] as const))
const BRAND_BY_CAR_ID = new Map<string, string>(
  CARS.map((car) => {
    const trim = car.trimSlug ? TRIM_BY_SLUG.get(car.trimSlug) : undefined
    const brand = trim ? SERIES_BY_KEY.get(trim.series)?.brand : undefined
    return [car.id, brand ?? ""] as const
  }),
)
const BRANDS = [...new Set([...BRAND_BY_CAR_ID.values()].filter(Boolean))].sort((a, b) =>
  a.localeCompare(b, "zh-Hans-CN"),
)

/**
 * 设计稿的五种排序键：delta→peer、r、density、price→p0、name。
 * 另保留「终榜排名」以便按官方名次浏览（既有能力，不删）。
 */
const VISIBLE_SORTS: { key: SortKey; label: string }[] = [
  { key: "peer", label: "比同价位" },
  { key: "r", label: "R 指数" },
  { key: "density", label: "密度" },
  { key: "p0", label: "价格" },
  { key: "name", label: "车名" },
  { key: "rank", label: "终榜排名" },
]

/** v3.6 车型类别（库内实际 7 类，含 MPV；见 runs/2026-12-10/sync-v36/series-bodytype.json）；"最值得买"= 组内按配置密度降序。 */
const BODY_TYPES = ["两厢车", "三厢车", "掀背轿车", "SUV", "轿跑SUV", "轿跑", "MPV"] as const

/**
 * 每组取「生效密度」TOP n；密度 = 每万元买到的配置，组内可直接比较。
 *
 * 排序键必须是生效密度（= 当量 ÷ P0 × effectiveK），不能是 car.density：
 * 后者乘的是 cars.json 里的原始 K，而 method 页「三、K 修正系数」已声明
 * 「无条款的 K 一律按 1.00 计算，不做隐藏的加减分」。
 */
export function topByDensity(pool: Car[], n = 3): Car[] {
  return [...pool]
    .sort((a, b) => displayDensity(b).density - displayDensity(a).density || a.rank - b.rank)
    .slice(0, n)
}

/** 一条"最值得买"推荐（复用现有 rank-row 视觉，避免引入新样式）。 */
function PickRow({ car, index, badge }: { car: Car; index: number; badge?: string }) {
  return (
    <Link className="rank-row" to={carDetailHref(car)}>
      <span className="rank-no">{String(index).padStart(2, "0")}</span>
      <span className="rank-name">
        <span className="rank-title">{car.name}</span>
        {badge ? <span className="tag-gap" title={badge}>{badge}</span> : null}
        <small>
          {car.bodyType ?? "未分类"} · {car.p0.toFixed(2)} 万 · 密度{" "}
          {displayDensity(car).densityText}
        </small>
      </span>
      <span className="rank-r">R {car.r.toFixed(2)}</span>
    </Link>
  )
}

function sanitizePage(params: URLSearchParams): number {
  const p = Number(params.get("page") ?? "1")
  return Number.isInteger(p) && p > 0 ? p : 1
}

export default function RankingsPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const [filters, setFilters] = useState<FilterState>(() => filtersFromSearchParams(searchParams))
  const [page, setPage] = useState(() => sanitizePage(searchParams))
  // 品牌独立于 FilterState：filter-bar 的往返契约锁住字段集合，品牌单独走 URL。
  const brand = searchParams.get("brand") ?? "all"

  const rows = useMemo(() => {
    const q = filters.query.trim().toLowerCase()
    const bucket = PRICE_BUCKETS.find((b) => b.id === filters.price)

    const filtered = CARS.filter((car) => {
      if (q && !carHaystack(car).includes(q)) return false
      if (
        filters.highlight !== "all" &&
        !car.highlights.some((h) => h.verified && h.dimension === filters.highlight)
      )
        return false
      if (filters.band !== "all" && car.rBandId !== filters.band) return false
      if (bucket && car.priceBandId !== bucket.id) return false
      if (brand !== "all" && BRAND_BY_CAR_ID.get(car.id) !== brand) return false
      if (filters.energy !== "all" && energyOf(car.id) !== filters.energy) return false
      if (!matchesScenes(car, filters.scenes)) return false
      if (filters.recommendedOnly && !car.highlights.some((h) => h.verified)) return false
      return true
    })

    if (filters.sortKey === "peer") {
      const sign = filters.sortDir === "asc" ? 1 : -1
      return [...filtered].sort(
        (a, b) => sign * (peerDelta(a) - peerDelta(b)) || a.rank - b.rank,
      )
    }
    return sortCars(filtered, filters.sortKey, filters.sortDir)
  }, [filters, brand])

  const totalPages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE))
  const currentPage = Math.min(page, totalPages)
  const pageRows = rows.slice((currentPage - 1) * PAGE_SIZE, currentPage * PAGE_SIZE)

  function goToPage(next: number) {
    const clamped = Math.max(1, Math.min(next, totalPages))
    setPage(clamped)
    const params = new URLSearchParams(searchParams)
    if (clamped === 1) params.delete("page")
    else params.set("page", String(clamped))
    setSearchParams(params, { replace: true })
  }

  function update(next: FilterState) {
    setFilters(next)
    setPage(1)
    const params = filtersToSearchParams(next)
    if (brand !== "all") params.set("brand", brand)
    setSearchParams(params, { replace: true })
  }

  function updateBrand(next: string) {
    setPage(1)
    const params = new URLSearchParams(searchParams)
    if (next === "all") params.delete("brand")
    else params.set("brand", next)
    params.delete("page")
    setSearchParams(params, { replace: true })
  }

  function resetAll() {
    setFilters({ ...DEFAULT_FILTERS })
    setPage(1)
    setSearchParams(new URLSearchParams(), { replace: true })
  }

  function toggleSort(key: SortKey) {
    const active = filters.sortKey === key
    if (active) {
      // 同键再点切换方向；写回 canonical key，URL 别名由 filter-bar 负责。
      update({ ...filters, sortDir: filters.sortDir === "asc" ? "desc" : "asc" })
      return
    }
    const sortDir: "asc" | "desc" = key === "name" || key === "rank" || key === "p0" ? "asc" : "desc"
    update({ ...filters, sortKey: key, sortDir })
  }

  return (
    <div className="wrap">
      <section className="page-head" aria-labelledby="headline">
        <p className="kicker">
          全榜 {CARS.length} 款 · 数据 {MODEL_VERSION} · 基准 {BASELINE_VERSION} · 快照 {DATA_SNAPSHOT_VERSION} · 价格核对至 {DATA_AS_OF}
        </p>
        <h1 className="headline" id="headline">
          按「比同价位多买多少」
          <br />
          排的<em>全榜</em>
        </h1>
        <div className="headline-note">
          <p>
            每一行是「这台车每万元买到的配置，比同价位典型水平多多少」。
            <strong>名次用全榜固定名次</strong>，不随筛选重排；标 △ 的行缺少逐项明细。
          </p>
        </div>
      </section>

      <section className="section" aria-labelledby="list-heading">
        <div className="section-head">
          <h2 id="list-heading">全部 {CARS.length} 款</h2>
          <p className="aside">按价位筛选后，排序规则不变；翻页会保留筛选条件。</p>
        </div>

        <FilterBar
          filters={filters}
          onChange={update}
          resultCount={rows.length}
          totalCount={CARS.length}
        />

        {/* 品牌筛选：cars.json 无 brand 字段，从 site-catalog 的 series→brand 派生 */}
        <div className="filter-controls" style={{ marginTop: 8 }}>
          <label className="kicker kicker-muted" htmlFor="rank-brand">品牌</label>
          <select
            id="rank-brand"
            aria-label="按品牌筛选"
            value={brand}
            onChange={(e) => updateBrand(e.target.value)}
            style={{
              minHeight: 32,
              padding: "0 10px",
              border: "1px solid var(--color-line)",
              borderRadius: "var(--radius-sm)",
              background: "var(--color-surface)",
              color: "var(--color-text)",
            }}
          >
            <option value="all">全部品牌</option>
            {BRANDS.map((b) => (
              <option key={b} value={b}>{b}</option>
            ))}
          </select>
        </div>

        {/* 五档分段导航：价位是 5 档，切档同步默认排序（既有 withPriceDefaultSort 口径） */}
        <nav aria-label="按价位分段" className="filter-bar" style={{ marginTop: 8 }}>
          <button
            type="button"
            aria-pressed={filters.price === "all"}
            aria-current={filters.price === "all" ? "page" : undefined}
            className={filters.price === "all" ? "chip is-active" : "chip"}
            onClick={() => update(withPriceDefaultSort(filters, "all"))}
          >
            全部
          </button>
          {PRICE_BUCKETS.map((bucket) => (
            <button
              key={bucket.id}
              type="button"
              aria-pressed={filters.price === bucket.id}
              aria-current={filters.price === bucket.id ? "page" : undefined}
              className={filters.price === bucket.id ? "chip is-active" : "chip"}
              onClick={() => update(withPriceDefaultSort(filters, bucket.id))}
            >
              {bucket.label}
            </button>
          ))}
        </nav>

        {/* 五种排序（delta / r / density / price / name）+ 终榜排名 */}
        <div className="row-actions" role="group" aria-label="排序方式" style={{ marginTop: 12 }}>
          <span className="kicker kicker-muted">排序</span>
          {VISIBLE_SORTS.map((opt) => {
            const active = filters.sortKey === opt.key
            return (
              <button
                key={opt.key}
                type="button"
                name="sort"
                aria-pressed={active}
                onClick={() => toggleSort(opt.key)}
                className={active ? "chip is-active" : "chip"}
              >
                {opt.label}
                {active ? (
                  <span aria-hidden="true">{filters.sortDir === "asc" ? "↑" : "↓"}</span>
                ) : null}
              </button>
            )
          })}
        </div>

        {/* 微条图例：正 = 多给配置 */}
        <p className="figure-meta" style={{ marginTop: 8 }}>
          比同价位：<span className="bucket-bar" style={{ width: 40, display: "inline-block" }} aria-hidden="true"><i style={{ width: "100%", background: "var(--pos)" }} /></span>
          正 = 多给配置
        </p>

        {totalPages > 1 ? (
          <Pager
            currentPage={currentPage}
            totalPages={totalPages}
            rowsCount={rows.length}
            onGoTo={goToPage}
            position="top"
          />
        ) : null}

        <div className="list-head" aria-hidden="true">
          <span>名次</span>
          <span>车型 · 价位档 · 指导价 · 密度</span>
          <span className="list-head-delta">比同价位</span>
          <span>R</span>
        </div>

        <ol className="rank-list">
          {pageRows.map((car) => {
            const href = carDetailHref(car)
            const gap = lacksItems(car)
            // 全榜固定名次：筛选/排序都不改这个数（搜索结果也和详情页一致）。
            const shownRank = car.rank
            const delta = peerDelta(car)
            const microWidth = Math.max(2, Math.min(100, Math.abs(delta) * 100 * 3))
            return (
              <li key={car.id}>
                <Link className="rank-row" to={href} data-rank={shownRank}>
                  <span className="rank-no">{String(shownRank).padStart(3, "0")}</span>
                  <span className="rank-name">
                    <span className="rank-title">{car.name}</span>
                    {gap ? (
                      <span className="tag-gap" title="缺少逐项明细，按维度折算">△</span>
                    ) : null}
                    {isGateFail(car.id) ? (
                      <span
                        data-gate-fail="1"
                        title="该车未通过上游智驾准入门槛，仅作全榜参考，不影响本页名次与排序"
                        style={{
                          display: "inline-block", marginLeft: 6, padding: "0 6px",
                          border: "1px solid var(--color-line-strong, currentColor)",
                          borderRadius: 3, fontSize: "0.68em", lineHeight: 1.6,
                          color: "var(--color-text-muted, inherit)", whiteSpace: "nowrap",
                        }}
                      >
                        上游智驾门槛未通过
                      </span>
                    ) : null}
                    <small>
                      {bucketOf(car).label} · {car.p0.toFixed(2)} 万 · 密度{" "}
                      {displayDensity(car).densityText}
                    </small>
                  </span>
                  <span className="rank-delta">
                    <span className="bucket-bar" style={{ width: 40, display: "inline-block", marginRight: 6 }} aria-hidden="true">
                      <i style={{ width: `${microWidth}%`, background: delta < 0 ? "var(--neg)" : "var(--pos)" }} />
                    </span>
                    {formatDelta(delta)}
                  </span>
                  <span className="rank-r">R {car.r.toFixed(2)}</span>
                </Link>
                <div className="row-actions" style={{ justifyContent: "flex-end", marginTop: -4, marginBottom: 8 }}>
                  <AddToCompareButton carId={car.id} name={car.name} />
                </div>
              </li>
            )
          })}
        </ol>

        {rows.length === 0 ? (
          <div className="py-16 text-center">
            <p className="font-heading text-lg font-semibold">没有符合条件的车型</p>
            <p className="mt-2 text-sm text-muted-foreground">
              试试放宽筛选条件，或清空筛选条件。
            </p>
            <Button size="sm" variant="outline" className="mt-5" onClick={resetAll}>
              清空筛选条件
            </Button>
          </div>
        ) : null}

        {totalPages > 1 ? (
          <Pager
            currentPage={currentPage}
            totalPages={totalPages}
            rowsCount={rows.length}
            onGoTo={goToPage}
            position="bottom"
          />
        ) : null}
      </section>

      <section className="section" aria-labelledby="picks-heading">
        <div className="section-head">
          <h2 id="picks-heading">最值得买 · 分档与车型类别</h2>
          <p className="aside">
            各组内按「配置密度」排前三：每万元买到的配置越多越值。密度用生效 K 计算
            （无条款依据的 K 按 1.00，与<Link to="/method#k">方法页 K 口径</Link>一致），
            与上表「比同价位」是两个尺度：这里比的是组内绝对密度，不看价位邻域。
          </p>
        </div>

        <div className="grid gap-x-12 gap-y-4 pb-2 sm:grid-cols-2">
          {PRICE_BUCKETS.map((bucket) => {
            const pool = CARS.filter((c) => c.priceBandId === bucket.id)
            const picks = topByDensity(pool)
            return (
              <div key={bucket.id}>
                <h3 className="font-heading text-lg font-semibold">
                  {bucket.label} · 最值得买
                </h3>
                <ol className="rank-list">
                  {picks.map((car, i) => (
                    <li key={car.id}>
                      <PickRow car={car} index={i + 1} badge={car.liftbackFlag ? "掀背" : undefined} />
                    </li>
                  ))}
                </ol>
              </div>
            )
          })}
          {BODY_TYPES.map((bt) => {
            const pool = CARS.filter((c) => c.bodyType === bt)
            if (!pool.length) return null
            const picks = topByDensity(pool)
            return (
              <div key={bt}>
                <h3 className="font-heading text-lg font-semibold">{bt} · 最值得买</h3>
                <ol className="rank-list">
                  {picks.map((car, i) => (
                    <li key={car.id}>
                      <PickRow car={car} index={i + 1} badge={car.liftbackFlag ? "掀背" : undefined} />
                    </li>
                  ))}
                </ol>
              </div>
            )
          })}
        </div>
        <p className="chart-caption-note">
          本库无严格越野车 / 旅行车分类；钛7、长城H10 等方盒子承载式 SUV 归入「SUV」，理想 i6 归入「SUV」，
          均为近似归类（推断，未做硬派越野/纯旅行车核实）。「掀背」标记为大开口后备箱三厢车型，
          其空间实用性 P 维已加 +0.05 当量。
        </p>
      </section>

      <ElectricTypeGuide idPrefix="evtype-rankings" />

      <section className="section" aria-labelledby="howto-heading">
        <div className="section-head">
          <h2 id="howto-heading">读懂全榜的五个口径</h2>
        </div>
        <dl className="method-strip">
          <div className="method-item">
            <dt>比同价位</dt>
            <dd>
              密度 ÷ 同价位典型水平 − 1。典型水平是每台车 ±15% 价格邻域内的局部拟合值，不是全站平均。
            </dd>
          </div>
          <div className="method-item">
            <dt>密度</dt>
            <dd>
              配置当量 ÷ 指导价，即每万元买到多少配置。当量 = 30 项得分 × 权重之和。
            </dd>
          </div>
          <div className="method-item">
            <dt>R 指数</dt>
            <dd>
              密度 ÷ 锚点 {ANCHOR}。与价位强负相关，只用于和同价位车比较，不建议跨价位看。
            </dd>
          </div>
          <div className="method-item">
            <dt>△ 标记</dt>
            <dd>缺少逐项明细，该车分数按维度等比折算，可信度低一档。</dd>
          </div>
          <div className="method-item">
            <dt>门槛标注</dt>
            <dd>
              标「上游智驾门槛未通过」的车未满足上游智驾准入线，仅作全榜参考；
              标注不改变名次与排序，口径见<Link to="/method#gate">方法页</Link>。
            </dd>
          </div>
        </dl>
        <p className="chart-caption-note">
          口径与数据来源见<Link to="/method#anchor">方法与口径</Link>，
          量不准的地方见<Link to="/method#limitations">已知局限</Link>。
        </p>
      </section>
    </div>
  )
}

/** 分页控件：顶部/底部同款。翻页只改展示行，不动任何评分数值。 */
function Pager({
  currentPage,
  totalPages,
  rowsCount,
  onGoTo,
  position,
}: {
  currentPage: number
  totalPages: number
  rowsCount: number
  onGoTo: (page: number) => void
  position: "top" | "bottom"
}) {
  const from = (currentPage - 1) * PAGE_SIZE + 1
  const to = Math.min(currentPage * PAGE_SIZE, rowsCount)
  const start = Math.max(1, currentPage - 2)
  const end = Math.min(totalPages, start + 4)
  const pages = Array.from({ length: end - start + 1 }, (_, i) => start + i)
  return (
    <nav
      aria-label={position === "top" ? "排行榜分页（顶部）" : "排行榜分页（底部）"}
      className="pager"
    >
      <span aria-live="polite" className="pager-info">
        第 <b>{from}–{to}</b> 条，共 <b>{rowsCount}</b> 条
        <span className="mx-2 text-line-strong">·</span> 第 {currentPage} / {totalPages} 页
      </span>
      <span className="pager-links">
        <button
          type="button"
          disabled={currentPage <= 1}
          aria-label="上一页"
          onClick={() => onGoTo(currentPage - 1)}
          className={currentPage <= 1 ? "pager-disabled" : undefined}
        >
          上一页
        </button>
        {pages.map((p) => (
          <button
            key={p}
            type="button"
            aria-label={`第 ${p} 页`}
            aria-current={p === currentPage ? "page" : undefined}
            onClick={() => onGoTo(p)}
            className={p === currentPage ? "pager-cur" : undefined}
            style={p === currentPage ? { background: "var(--gold)", color: "var(--gold-ink)", fontWeight: 600 } : undefined}
          >
            {p}
          </button>
        ))}
        <button
          type="button"
          disabled={currentPage >= totalPages}
          aria-label="下一页"
          onClick={() => onGoTo(currentPage + 1)}
          className={currentPage >= totalPages ? "pager-disabled" : undefined}
        >
          下一页
        </button>
      </span>
    </nav>
  )
}
