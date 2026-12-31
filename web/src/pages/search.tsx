import { useEffect, useMemo, useState } from "react"
import { Link, useSearchParams } from "react-router-dom"
import { AddToCompareButton } from "@/components/compare-dock"
import { CARS, CAR_COUNT, carDetailHref } from "@/lib/data"
import { bandStyle, gateInfo, shortCarName } from "@/lib/deck-view"
import { displayDensity } from "@/lib/display-density"
import { ENERGY_TYPES, PRICE_BUCKETS } from "@/lib/model"
import { carHaystack } from "@/lib/search"
import { SERIES_BY_KEY, SITE_CATALOG, TRIM_BY_SLUG } from "@/lib/site-catalog"
import { useCompare } from "@/lib/use-compare"
import { SILHOUETTE_PATH, silhouetteOf } from "@/lib/visuals"
import type { Car } from "@/lib/types"

const PAGE_DESKTOP = 24
const PAGE_MOBILE = 12
const DEFAULT_SORT = "r-desc"

const SORT_OPTIONS = [
  { value: "r-desc", label: "R 指数：从高到低" },
  { value: "pct-desc", label: "同价位百分位：从高到低" },
  { value: "eq-desc", label: "配置当量：从高到低" },
  { value: "density-desc", label: "修正后密度：从高到低" },
  { value: "price-asc", label: "官方指导价：从低到高" },
  { value: "price-desc", label: "官方指导价：从高到低" },
] as const

type SortValue = (typeof SORT_OPTIONS)[number]["value"]
const SORT_VALUES = new Set<string>(SORT_OPTIONS.map((option) => option.value))

type SearchRow = {
  car: Car
  name: string
  brand: string
  energy: string
  haystack: string
  priceBand: string
  priceBandId: string
  density: number
}

const SEARCH_ROWS: SearchRow[] = CARS.map((car) => {
  const trim = car.trimSlug ? TRIM_BY_SLUG.get(car.trimSlug) : undefined
  const series = trim ? SERIES_BY_KEY.get(trim.series) : undefined
  const brand = series?.brand ?? ""
  const energy = trim?.energy || "未披露"
  const priceBand = trim?.priceBand ?? car.priceBand ?? "未分档"
  const priceBandId = trim?.priceBandId ?? car.priceBandId ?? "unknown"
  const haystack = [
    carHaystack(car),
    trim?.name,
    trim?.englishName,
    trim?.titleEn,
    brand,
    series?.name,
    series?.englishName,
    energy,
    priceBand,
    car.bodyType,
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase()
  return {
    car,
    name: trim?.name ?? car.name,
    brand,
    energy,
    haystack,
    priceBand,
    priceBandId,
    density: displayDensity(car).density,
  }
})

const BRAND_COUNTS = new Map<string, number>()
const ENERGY_COUNTS = new Map<string, number>()
for (const row of SEARCH_ROWS) {
  if (row.brand) BRAND_COUNTS.set(row.brand, (BRAND_COUNTS.get(row.brand) ?? 0) + 1)
  ENERGY_COUNTS.set(row.energy, (ENERGY_COUNTS.get(row.energy) ?? 0) + 1)
}

const BRANDS = [...new Set([...SITE_CATALOG.brands, ...BRAND_COUNTS.keys()])].filter((brand) =>
  BRAND_COUNTS.has(brand),
)
const ENERGIES = ENERGY_TYPES.filter((energy) => (ENERGY_COUNTS.get(energy) ?? 0) > 0)
const TIER_COUNTS: Record<string, number> = Object.fromEntries(
  PRICE_BUCKETS.map((bucket) => [
    bucket.id,
    SEARCH_ROWS.filter((row) => row.priceBandId === bucket.id).length,
  ]),
)

function parseList(params: URLSearchParams, key: string, allowed: readonly string[]): string[] {
  const raw: string[] = []
  params.getAll(key).forEach((value) => raw.push(...value.split(",")))
  const out: string[] = []
  for (const item of raw) {
    const value = item.trim()
    if (value && allowed.includes(value) && !out.includes(value)) out.push(value)
  }
  return out
}

function sortRows(rows: SearchRow[], sort: SortValue): SearchRow[] {
  const out = [...rows]
  if (sort === "r-desc") {
    out.sort((a, b) => a.car.rank - b.car.rank)
    return out
  }
  const asc = sort.endsWith("-asc")
  const valueOf = (row: SearchRow) => {
    if (sort.startsWith("pct")) return row.car.pct ?? 0
    if (sort.startsWith("eq")) return row.car.equivalent
    if (sort.startsWith("density")) return row.density
    return row.car.p0
  }
  out.sort((a, b) => {
    const diff = valueOf(a) - valueOf(b)
    if (Math.abs(diff) > 1e-10) return asc ? diff : -diff
    return a.car.p0 - b.car.p0 || a.car.rank - b.car.rank
  })
  return out
}

function CarShape({ bodyType }: { bodyType?: string }) {
  return (
    <svg viewBox="0 0 100 44" aria-hidden="true" focusable="false">
      <path d={SILHOUETTE_PATH[silhouetteOf(bodyType)]} fill="currentColor" />
      <circle cx="27" cy="34" r="6" fill="var(--vm-paper)" stroke="currentColor" strokeWidth="2.5" />
      <circle cx="75" cy="34" r="6" fill="var(--vm-paper)" stroke="currentColor" strokeWidth="2.5" />
    </svg>
  )
}

export default function SearchPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const { count: compareCount } = useCompare()

  const queryParam = searchParams.get("q") ?? ""
  const query = queryParam.trim()
  const brands = parseList(searchParams, "brand", BRANDS)
  const energies = parseList(searchParams, "energy", ENERGIES)
  const rawTier = searchParams.get("tier") ?? "all"
  const tier = rawTier === "all" || PRICE_BUCKETS.some((bucket) => bucket.id === rawTier) ? rawTier : "all"
  const rawSort = searchParams.get("sort") ?? DEFAULT_SORT
  const sort: SortValue = SORT_VALUES.has(rawSort) ? (rawSort as SortValue) : DEFAULT_SORT

  const [draft, setDraft] = useState(queryParam)
  const [brandOpen, setBrandOpen] = useState(brands.length > 0)
  const [filtersOpen, setFiltersOpen] = useState(true)
  const [pageSize, setPageSize] = useState(PAGE_DESKTOP)
  const [shown, setShown] = useState(PAGE_DESKTOP)

  useEffect(() => {
    if (queryParam !== draft.trim()) setDraft(queryParam)
  }, [draft, queryParam])

  useEffect(() => {
    const mq = window.matchMedia("(max-width: 720px)")
    const apply = (matches: boolean) => {
      const next = matches ? PAGE_MOBILE : PAGE_DESKTOP
      setPageSize(next)
      setShown(next)
      setFiltersOpen(!matches)
    }
    apply(mq.matches)
    const onChange = (event: MediaQueryListEvent) => {
      const next = event.matches ? PAGE_MOBILE : PAGE_DESKTOP
      setPageSize(next)
      setShown(next)
      setFiltersOpen(!event.matches)
    }
    mq.addEventListener?.("change", onChange)
    return () => mq.removeEventListener?.("change", onChange)
  }, [])

  const results = useMemo(() => {
    const needle = query.toLowerCase()
    const rows = SEARCH_ROWS.filter((row) => {
      if (brands.length && !brands.includes(row.brand)) return false
      if (energies.length && !energies.includes(row.energy)) return false
      if (tier !== "all" && row.priceBandId !== tier) return false
      if (needle && !row.haystack.includes(needle)) return false
      return true
    })
    return sortRows(rows, sort)
  }, [brands, energies, query, sort, tier])

  const hasFilters = Boolean(
    query || brands.length || energies.length || tier !== "all" || sort !== DEFAULT_SORT,
  )
  const visible = results.slice(0, shown)
  const rest = results.length - visible.length

  function updateParams(mutate: (next: URLSearchParams) => void) {
    const next = new URLSearchParams(searchParams)
    mutate(next)
    setSearchParams(next, { replace: true })
    setShown(pageSize)
  }

  function setQuery(value: string) {
    setDraft(value)
    updateParams((next) => {
      if (value.trim()) next.set("q", value.trim())
      else next.delete("q")
    })
  }

  function toggleList(key: "brand" | "energy", value: string, selected: string[]) {
    const nextValues = selected.includes(value)
      ? selected.filter((item) => item !== value)
      : [...selected, value]
    updateParams((next) => {
      next.delete(key)
      for (const item of nextValues) next.append(key, item)
    })
  }

  function setTier(value: string) {
    updateParams((next) => {
      if (value === "all") next.delete("tier")
      else next.set("tier", value)
    })
  }

  function setSort(value: SortValue) {
    updateParams((next) => {
      if (value === DEFAULT_SORT) next.delete("sort")
      else next.set("sort", value)
    })
  }

  function clearBrands() {
    if (!brands.length) return
    updateParams((next) => next.delete("brand"))
  }

  function reset() {
    setDraft("")
    setSearchParams(new URLSearchParams(), { replace: true })
    setShown(pageSize)
  }

  function showMore() {
    setShown((current) => current + pageSize)
  }

  return (
    <div className="container container--wide">
      <div className="page-head">
        <nav className="crumbs" aria-label="面包屑">
          <Link to="/">首页</Link>
          <span className="crumbs__sep" aria-hidden="true">/</span>
          <span>搜索车型</span>
        </nav>
        <div className="page-hero page-hero--solo">
          <div className="page-hero__copy">
            <p className="kicker">
              <span className="kdots" aria-hidden="true"><i /><i /><i /><i /></span>
              {CAR_COUNT} 款 · {SITE_CATALOG.meta.brandCount} 个品牌 · {ENERGIES.length} 种能源
            </p>
            <h1 className="page-title">
              {CAR_COUNT} 款车里，<br />
              直接<span className="paint-pill">搜一辆</span>。
            </h1>
            <p className="page-lede">
              按品牌、能源、价格或关键词筛，结果默认按 R 指数（官方名次）排；看中哪辆就加进对比栏。
            </p>
            <label className="hero-search" htmlFor="hero-q">
              <span className="hero-search__icon" aria-hidden="true">
                <svg width="17" height="17" viewBox="0 0 20 20" fill="none">
                  <circle cx="8.5" cy="8.5" r="5.5" stroke="currentColor" strokeWidth="1.6" />
                  <path
                    d="m12.7 12.7 4 4"
                    stroke="currentColor"
                    strokeWidth="1.6"
                    strokeLinecap="round"
                  />
                </svg>
              </span>
              <input
                id="hero-q"
                className="search-input"
                type="search"
                placeholder="搜品牌、车系或车型…"
                aria-label="搜品牌、车系或车型"
                autoComplete="off"
                value={draft}
                onChange={(event) => setQuery(event.target.value)}
              />
            </label>
          </div>
        </div>
      </div>

      <div className="search-page">
        <aside
          className={`panel filter-panel${filtersOpen ? "" : " is-collapsed"}`}
          aria-label="筛选条件"
        >
          <div className="filter-panel__head">
            <b>筛选</b>
            <span>找到 {results.length} 款</span>
            <button
              className="filter-toggle"
              type="button"
              aria-expanded={filtersOpen}
              aria-controls="filter-body"
              onClick={() => setFiltersOpen((open) => !open)}
            >
              <span>{filtersOpen ? "收起" : "展开"}</span>
            </button>
          </div>
          <div className="filter-panel__body" id="filter-body">
            <div className="filter-group">
              <div className="filter-group__title">在结果里筛</div>
              <label className="field" style={{ display: "block" }}>
                <span className="sr-only">在结果里筛</span>
                <input
                  className="search-input"
                  type="search"
                  placeholder="车系、版本、品牌…"
                  value={draft}
                  onChange={(event) => setQuery(event.target.value)}
                />
              </label>
            </div>

            <div className="filter-group">
              <div className="filter-group__title">能源</div>
              <div className="check-list">
                {ENERGIES.map((energy) => (
                  <label className="check" key={energy}>
                    <input
                      type="checkbox"
                      value={energy}
                      checked={energies.includes(energy)}
                      onChange={() => toggleList("energy", energy, energies)}
                    />
                    <span>
                      {energy} <span className="filter-count">({ENERGY_COUNTS.get(energy) ?? 0})</span>
                    </span>
                  </label>
                ))}
              </div>
            </div>

            <div className="filter-group">
              <div className="filter-group__title">价格区间</div>
              <div className="check-list">
                <label className="check">
                  <input
                    type="radio"
                    name="tier"
                    value="all"
                    checked={tier === "all"}
                    onChange={() => setTier("all")}
                  />
                  <span>
                    全部价位 <span className="filter-count">({SEARCH_ROWS.length})</span>
                  </span>
                </label>
                {PRICE_BUCKETS.map((bucket) => (
                  <label className="check" key={bucket.id}>
                    <input
                      type="radio"
                      name="tier"
                      value={bucket.id}
                      checked={tier === bucket.id}
                      onChange={() => setTier(bucket.id)}
                    />
                    <span>
                      {bucket.label}{" "}
                      <span className="filter-count">({TIER_COUNTS[bucket.id] ?? 0})</span>
                    </span>
                  </label>
                ))}
              </div>
            </div>

            <div className="filter-group">
              <div className="filter-group__title">排序</div>
              <label className="field" style={{ display: "block" }}>
                <span className="sr-only">排序方式</span>
                <select value={sort} onChange={(event) => setSort(event.target.value as SortValue)}>
                  {SORT_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>{option.label}</option>
                  ))}
                </select>
              </label>
            </div>

            <details
              className="filter-group"
              open={brandOpen}
              onToggle={(event) => setBrandOpen(event.currentTarget.open)}
            >
              <summary className="filter-group__title">
                <span>品牌（{brands.length ? `已选 ${brands.length}` : "不限"}）</span>
              </summary>
              <div style={{ paddingTop: 6 }}>
                <button
                  className="tab brand-any"
                  type="button"
                  aria-pressed={brands.length === 0}
                  onClick={clearBrands}
                >
                  不限品牌
                </button>
                <div className="check-list check-list--brands">
                  {BRANDS.map((brand) => (
                    <label className="check" key={brand}>
                      <input
                        type="checkbox"
                        value={brand}
                        checked={brands.includes(brand)}
                        onChange={() => toggleList("brand", brand, brands)}
                      />
                      <span>
                        {brand} <span className="filter-count">({BRAND_COUNTS.get(brand) ?? 0})</span>
                      </span>
                    </label>
                  ))}
                </div>
              </div>
            </details>

            <div className="filter-group">
              <button
                className="btn btn--ghost btn--sm btn--block"
                type="button"
                disabled={!hasFilters}
                onClick={reset}
              >
                清空筛选
              </button>
            </div>
          </div>
        </aside>

        <section aria-label="搜索结果">
          <div className="results-head">
            <p className="results-count" aria-live="polite">
              找到 <strong>{results.length}</strong> 款车型
              {query ? `，关键词「${query}」` : ""}
              {brands.length ? `，品牌：${brands.join("、")}` : ""}
              {results.length > shown ? `，显示前 ${shown} 款` : ""}
            </p>
            <div className="section__action">
              {compareCount > 0 ? (
                <Link className="btn btn--ghost btn--sm" to="/compare">
                  去对比（<span>{compareCount}</span>）
                </Link>
              ) : (
                <span className="btn btn--ghost btn--sm" aria-disabled="true">
                  去对比（<span>0</span>）
                </span>
              )}
            </div>
          </div>

          {results.length === 0 ? (
            <div className="empty-slip">
              <strong>没有符合条件的车型</strong>
              去掉一两个条件，或者清空筛选重新看看。
              <div>
                <button type="button" className="btn btn--soft btn--sm" onClick={reset}>
                  清空筛选
                </button>
              </div>
            </div>
          ) : (
            <>
              <div className="result-list">
                {visible.map((row) => {
                  const { car, name, brand, energy, priceBand, priceBandId } = row
                  const gate = gateInfo(car.gateLabel)
                  return (
                    <article
                      className="result-card"
                      key={car.id}
                      data-tier={priceBandId}
                      style={bandStyle(priceBandId)}
                    >
                      <div className="vehicle-cell">
                        <span className="car-thumb" style={{ color: "var(--tc)" }}>
                          <CarShape bodyType={car.bodyType} />
                        </span>
                        <div>
                          <div className="vehicle-cell__name">
                            <Link to={carDetailHref(car)}>{shortCarName(name)}</Link>
                          </div>
                          <div className="vehicle-cell__trim">
                            {brand} · 官方名次 #{car.rank} ·{" "}
                            <span
                              className={gate.badgeClass}
                              title={`智驾准入门槛：${gate.label}`}
                              aria-label={`智驾准入门槛：${gate.label}`}
                            >
                              {gate.label}
                            </span>
                          </div>
                          <div className="vehicle-cell__tags">
                            <span className="tag">{energy}</span>
                            <span className="tag">{priceBand}</span>
                          </div>
                        </div>
                      </div>

                      <div className="result-metric result-metric--price">
                        <div className="result-metric__label">官方指导价</div>
                        <div className="result-metric__value num">¥{car.p0.toFixed(2)} 万</div>
                      </div>
                      <div className="result-metric result-metric--eq">
                        <div className="result-metric__label">配置当量</div>
                        <div className="result-metric__value num">¥{car.equivalent.toFixed(2)} 万</div>
                      </div>
                      <div className="result-metric result-metric--r">
                        <div className="result-metric__label">R 指数</div>
                        <div
                          className={`result-metric__value num ${car.r >= 1 ? "result-metric__value--pos" : "result-metric__value--neg"}`}
                        >
                          {car.r.toFixed(2)}
                        </div>
                      </div>
                      <div className="result-metric result-metric--pct">
                        <div className="result-metric__label">同价位百分位</div>
                        <div className="result-metric__value num">{Math.round(car.pct ?? 0)}%</div>
                        <div className="result-metric__band">{car.rBand ?? "—"}</div>
                      </div>

                      <div className="result-card__actions">
                        <AddToCompareButton carId={car.id} name={name} />
                        <Link className="rc-link" to={carDetailHref(car)}>
                          看详情<span aria-hidden="true">→</span>
                        </Link>
                      </div>
                    </article>
                  )
                })}
              </div>

              {rest > 0 ? (
                <div className="load-more-row">
                  <button className="btn btn--ghost" type="button" onClick={showMore}>
                    显示更多车型（还有 <span>{rest}</span> 款）
                  </button>
                </div>
              ) : null}
            </>
          )}
        </section>
      </div>
    </div>
  )
}
