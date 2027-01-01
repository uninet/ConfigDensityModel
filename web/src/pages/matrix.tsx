import { Fragment, useEffect, useMemo, useState, type CSSProperties } from "react"
import { Link, useSearchParams } from "react-router-dom"
import { AddToCompareButton } from "@/components/compare-dock"
import { CARS, CAR_COUNT } from "@/lib/data"
import { bandStyle, shortCarName } from "@/lib/deck-view"
import { evidenceGrade } from "@/lib/item-evidence"
import { DIM_NAMES, DIM_ORDER, PRICE_BUCKETS } from "@/lib/model"
import { ITEMS_BY_DIM, SERIES_BY_KEY, SITE_CATALOG, type SiteDimId, type SiteTrim } from "@/lib/site-catalog"
import { carHaystack } from "@/lib/search"
import type { Car } from "@/lib/types"

const COL_PAGE = 10
const MAX_COLS = 20
const ITEMS = SITE_CATALOG.items

const CAT_DOT: Record<string, string> = {
  S: "#f0c330",
  D: "#f0562e",
  A: "#2447e0",
  C: "#17493a",
  T: "#f0c330",
  P: "#f0562e",
  F: "#2447e0",
}
const ALL_DOT = "conic-gradient(#f0c330 0 25%, #17493a 0 50%, #2447e0 0 75%, #f0562e 0)"

const CAR_BY_TRIM = new Map<string, Car>(
  CARS.filter((car): car is Car & { trimSlug: string } => Boolean(car.trimSlug)).map((car) => [
    car.trimSlug,
    car,
  ]),
)

type MatrixVehicle = {
  trim: SiteTrim
  car: Car | undefined
  brand: string
  haystack: string
  priceBandId: string
  energy: string
}

const VEHICLES: MatrixVehicle[] = SITE_CATALOG.trims.map((trim) => {
  const car = CAR_BY_TRIM.get(trim.slug)
  const series = SERIES_BY_KEY.get(trim.series)
  return {
    trim,
    car,
    brand: series?.brand ?? "",
    haystack: [
      trim.name,
      trim.seriesEnglishName,
      trim.englishName,
      trim.titleEn,
      series?.brand,
      series?.name,
      series?.englishName,
      car ? carHaystack(car) : "",
    ]
      .filter(Boolean)
      .join(" ")
      .toLowerCase(),
    priceBandId: trim.priceBandId ?? car?.priceBandId ?? "unknown",
    energy: trim.energy || "未披露",
  }
})

const BAND_LABEL = new Map(PRICE_BUCKETS.map((bucket) => [bucket.id, bucket.label]))
const ENERGIES = [...new Set(VEHICLES.map((vehicle) => vehicle.energy).filter((energy) => energy !== "未披露"))].sort(
  (a, b) => a.localeCompare(b, "zh-Hans-CN"),
)
const MISSING_COUNT = VEHICLES.filter((vehicle) => !hasFullItems(vehicle.trim)).length

function valueOf(trim: SiteTrim, itemId: string): number | null {
  if (!trim.items || Array.isArray(trim.items)) return null
  const value = trim.items[itemId]
  return typeof value === "number" && Number.isFinite(value) ? value : null
}

function hasFullItems(trim: SiteTrim): boolean {
  return !Array.isArray(trim.items) && ITEMS.every((item) => valueOf(trim, item.id) !== null)
}

function formatPrice(value: number | string): string {
  const parsed = Number(value)
  return Number.isFinite(parsed) ? `¥${parsed.toFixed(2)} 万` : "—"
}

function formatR(value: number | string): string {
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed.toFixed(2) : "—"
}

export function MatrixEvidenceLegend() {
  return (
    <p className="matrix-ev-legend">
      每格证据：<span className="ev-chip ev-chip--a ev-chip--mini">A</span> 强证据 ·{" "}
      <span className="ev-chip ev-chip--b ev-chip--mini">B</span> 中等证据 ·{" "}
      <span className="ev-chip ev-chip--d ev-chip--mini">△</span> 弱或未披露，只说明依据强弱、不改分数；
      <Link to="/method#evidence">查看口径</Link>
    </p>
  )
}

export default function MatrixPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const categoryParam = searchParams.get("cat")
  const category: "all" | SiteDimId =
    categoryParam && DIM_ORDER.includes(categoryParam as SiteDimId) ? (categoryParam as SiteDimId) : "all"
  const tierParam = searchParams.get("tier") ?? "all"
  const tier = PRICE_BUCKETS.some((bucket) => bucket.id === tierParam) ? tierParam : "all"
  const energyParam = searchParams.get("energy") ?? "all"
  const energy = ENERGIES.includes(energyParam) ? energyParam : "all"
  const rawQuery = searchParams.get("q") ?? ""
  const query = rawQuery.trim()
  const sortParam = searchParams.get("sort")
  const sort: "r" | "eq" | "price" = sortParam === "eq" || sortParam === "price" ? sortParam : "r"
  const shown = Math.max(COL_PAGE, Math.min(MAX_COLS, Number(searchParams.get("shown") ?? COL_PAGE) || COL_PAGE))

  const [filtersOpen, setFiltersOpen] = useState(true)
  const [mobileId, setMobileId] = useState<string | null>(null)
  const [evidenceReady, setEvidenceReady] = useState(false)
  useEffect(() => setEvidenceReady(true), [])

  // 移动端默认收起筛选，桌面端默认展开；断点切换时回到对应默认值。
  useEffect(() => {
    const mq = window.matchMedia("(max-width: 720px)")
    const sync = (matches: boolean) => setFiltersOpen(!matches)
    sync(mq.matches)
    const onChange = (event: MediaQueryListEvent) => sync(event.matches)
    mq.addEventListener?.("change", onChange)
    return () => mq.removeEventListener?.("change", onChange)
  }, [])

  const visible = useMemo(() => {
    const needle = query.toLowerCase()
    const rows = VEHICLES.filter((vehicle) => {
      if (tier !== "all" && vehicle.priceBandId !== tier) return false
      if (energy !== "all" && vehicle.energy !== energy) return false
      if (needle && !vehicle.haystack.includes(needle)) return false
      return true
    })
    if (sort === "eq") rows.sort((a, b) => Number(b.trim.equivalent) - Number(a.trim.equivalent))
    else if (sort === "price") rows.sort((a, b) => Number(a.trim.p0) - Number(b.trim.p0))
    else rows.sort((a, b) => b.trim.r - a.trim.r)
    return rows
  }, [energy, query, sort, tier])

  const columns = useMemo(() => visible.slice(0, shown), [visible, shown])
  const items = category === "all" ? ITEMS : (ITEMS_BY_DIM.get(category) ?? [])
  const bodyGroups = useMemo(
    () => (category === "all" ? DIM_ORDER : [category]).map((dim) => ({ dim, items: ITEMS_BY_DIM.get(dim) ?? [] })),
    [category],
  )

  const maxByItem = useMemo(() => {
    const max = new Map<string, number>()
    for (const group of bodyGroups) {
      for (const item of group.items) {
        let best = 0
        for (const vehicle of columns) {
          const score = valueOf(vehicle.trim, item.id)
          if (score !== null && score > best) best = score
        }
        max.set(item.id, best)
      }
    }
    return max
  }, [bodyGroups, columns])

  const mobileActive = columns.find((vehicle) => vehicle.trim.slug === mobileId) ?? columns[0]

  function updateParam(key: string, value: string | null) {
    const next = new URLSearchParams(searchParams)
    if (!value || value === "all") next.delete(key)
    else next.set(key, value)
    if (key !== "shown") next.delete("shown")
    setSearchParams(next, { replace: true })
  }

  function showMore() {
    const next = new URLSearchParams(searchParams)
    next.set("shown", String(Math.min(MAX_COLS, shown + COL_PAGE)))
    setSearchParams(next, { replace: true })
  }

  const rest = visible.length - columns.length

  return (
    <div className="container container--wide">
      <div className="page-head">
        <nav className="crumbs" aria-label="面包屑">
          <Link to="/">首页</Link>
          <span className="crumbs__sep" aria-hidden="true">/</span>
          <span>配置当量矩阵</span>
        </nav>
        <div className="page-hero page-hero--matrix">
          <div className="page-hero__copy">
            <p className="kicker">
              <span className="kdots" aria-hidden="true"><i /><i /><i /><i /></span>
              7 个维度 · {ITEMS.length} 项配置 · {CAR_COUNT} 款车型
            </p>
            <h1 className="page-title">
              一行一项，<br />
              一列<span className="paint-pill">一辆车</span>。
            </h1>
            <p className="page-lede">
              每辆车按配置项列出 0–5 分、权重与依据；桌面用矩阵横向比车，手机用「切换车型」下拉查看单车得分。
              缺少逐项证据的 {MISSING_COUNT} 款显示「—」，不按维度比例补造。
            </p>
          </div>
          <div className="page-hero__art" aria-hidden="true">
            <div className="dot-grid">
              {ITEMS.map((item) => (
                <i key={item.id} style={{ "--dc": CAT_DOT[item.dim] ?? "#2447e0" } as CSSProperties} />
              ))}
            </div>
          </div>
        </div>
      </div>

      <section className="section" style={{ paddingTop: 28 }} aria-labelledby="matrix-title">
        <div className="section__head" style={{ marginBottom: 14, flexWrap: "wrap" }}>
          <div>
            <p className="section__eyebrow section--cobalt">30 项配置 × 车型</p>
            <h2 className="section__title" id="matrix-title">逐项配置得分矩阵</h2>
            <p className="section__desc">
              先选配置维度，再按价格档、能源或关键词筛车；桌面点车型列头加入对比，手机用「切换车型」下拉查看逐项得分。
            </p>
          </div>
        </div>

        <div className="panel matrix-panel">
          <div className="panel__head">
            <div className="tabs matrix-tabs" role="group" aria-label="配置维度筛选">
              <button
                className="tab"
                type="button"
                aria-pressed={category === "all"}
                style={{ "--dot": ALL_DOT } as CSSProperties}
                onClick={() => updateParam("cat", "all")}
              >
                <i aria-hidden="true" />
                全部 <span className="tab__n">{ITEMS.length}</span>
              </button>
              {DIM_ORDER.map((dim) => (
                <button
                  className="tab"
                  type="button"
                  key={dim}
                  aria-pressed={category === dim}
                  style={{ "--dot": CAT_DOT[dim] } as CSSProperties}
                  onClick={() => updateParam("cat", dim)}
                >
                  <i aria-hidden="true" />
                  {DIM_NAMES[dim]} <span className="tab__n">{ITEMS_BY_DIM.get(dim)?.length ?? 0}</span>
                </button>
              ))}
            </div>

            <details
              className="matrix-filter-details"
              open={filtersOpen}
              onToggle={(event) => setFiltersOpen(event.currentTarget.open)}
            >
              <summary className="matrix-filter-details__summary">价格 / 能源 / 搜索 / 排序</summary>
              <div className="matrix-tools">
                <select
                  className="select"
                  aria-label="价格档"
                  value={tier}
                  onChange={(event) => updateParam("tier", event.target.value)}
                >
                  <option value="all">全部价位</option>
                  {PRICE_BUCKETS.map((bucket) => (
                    <option key={bucket.id} value={bucket.id}>{bucket.label}</option>
                  ))}
                </select>
                <select
                  className="select"
                  aria-label="能源类型"
                  value={energy}
                  onChange={(event) => updateParam("energy", event.target.value)}
                >
                  <option value="all">全部能源</option>
                  {ENERGIES.map((option) => (
                    <option key={option} value={option}>{option}</option>
                  ))}
                </select>
                <input
                  className="field__input"
                  type="search"
                  placeholder="品牌 / 车系 / 版本…"
                  aria-label="筛选车型"
                  value={rawQuery}
                  onChange={(event) => updateParam("q", event.target.value)}
                />
                <div className="segmented" role="group" aria-label="车型排序">
                  {([
                    ["price", "按指导价"],
                    ["eq", "按当量"],
                    ["r", "按 R 指数"],
                  ] as const).map(([value, label]) => (
                    <button
                      className="segmented__btn"
                      type="button"
                      key={value}
                      aria-pressed={sort === value}
                      onClick={() => updateParam("sort", value)}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>
            </details>
          </div>

          <div className="matrix-countbar" aria-live="polite">
            <p className="panel__sub">
              <strong>{items.length}</strong> 个配置项 × <strong>{columns.length}</strong> 款车型（符合条件{" "}
              <span>{visible.length}</span> 款，当前显示 <span>{columns.length}</span> 款）
            </p>
            {rest > 0 && shown < MAX_COLS ? (
              <button className="btn btn--ghost btn--sm" type="button" onClick={showMore}>
                再显示 {Math.min(COL_PAGE, rest)} 款（还有 {rest} 款）
              </button>
            ) : null}
          </div>
          <p className="matrix-scroll-hint">
            <span className="matrix-scroll-hint--desktop">表内可上下、左右滚动；首列固定显示配置项，表头固定显示车型。</span>
            <span className="matrix-scroll-hint--mobile">从「切换车型」下拉选择一辆车，查看它的 30 项逐项得分。</span>
          </p>
          {evidenceReady ? <MatrixEvidenceLegend /> : null}

          <div className="table-scroll matrix-scroll">
            <table className="data-table matrix-table">
              <caption className="sr-only">配置当量逐项得分矩阵；「—」表示该车型没有逐项证据。</caption>
              <thead>
                <tr>
                  <th scope="col" className="matrix-sticky">配置项</th>
                  {columns.map((vehicle) => {
                    const { trim, car, energy: vehicleEnergy, priceBandId } = vehicle
                    const full = hasFullItems(trim)
                    return (
                      <th
                        scope="col"
                        className="matrix-col"
                        key={trim.slug}
                        data-tier={priceBandId}
                        style={bandStyle(priceBandId)}
                      >
                        <div className="m-col">
                          <strong>
                            <Link to={trim.detailPath ?? "/series"}>{shortCarName(trim.name)}</Link>
                          </strong>
                          <span className="m-col__trim">
                            {vehicleEnergy} · {BAND_LABEL.get(priceBandId) ?? "未分档"}
                          </span>
                          <span className="num">
                            {formatPrice(trim.p0)} · R {formatR(trim.r)}
                          </span>
                          {!full ? <span className="m-col__missing">无逐项证据</span> : null}
                          <span className="m-col__foot">
                            {car ? <AddToCompareButton carId={car.id} name={shortCarName(trim.name)} className="m-col__add" /> : null}
                          </span>
                        </div>
                      </th>
                    )
                  })}
                </tr>
              </thead>
              <tbody>
                {columns.length === 0 ? (
                  <tr>
                    <td colSpan={2} className="matrix-empty-cell">
                      <div className="table-empty">
                        <strong>没有符合条件的车型</strong>
                        放宽一下价格档、能源类型或关键词试试。
                      </div>
                    </td>
                  </tr>
                ) : (
                  bodyGroups.map((group) => (
                    <Fragment key={group.dim}>
                      <tr className="matrix-group">
                        <th scope="colgroup" colSpan={columns.length + 1}>
                          {group.dim} · {DIM_NAMES[group.dim]}（{group.items.length} 项）
                        </th>
                      </tr>
                      {group.items.map((item) => (
                        <tr key={item.id}>
                          <td className="matrix-sticky">
                            <div className="item-name">{item.id} · {item.name}</div>
                            <div className="item-code">
                              {DIM_NAMES[item.dim as SiteDimId] ?? item.dim} · 权重 {item.weight.toFixed(2)}
                            </div>
                          </td>
                          {columns.map(({ trim }) => {
                            const score = valueOf(trim, item.id)
                            if (score === null) {
                              return (
                                <td className="matrix-num" key={`${trim.slug}-${item.id}`}>
                                  <span className="matrix-cell--none" title="无逐项证据">—</span>
                                </td>
                              )
                            }
                            const isBest = score === maxByItem.get(item.id) && score > 0 && columns.length > 1
                            const pct = Math.max(0, Math.min(100, (score / 5) * 100))
                            const grade = evidenceGrade(trim.slug, item.id)
                            return (
                              <td
                                className="matrix-num"
                                key={`${trim.slug}-${item.id}`}
                                title={`${item.id} ${item.name} · ${score.toFixed(1)} 分`}
                              >
                                <div className="matrix-cell matrix-cell--score">
                                  <span
                                    className={`matrix-cell__val${isBest ? " is-best" : ""}`}
                                    data-g={evidenceReady ? grade ?? undefined : undefined}
                                  >
                                    {score.toFixed(1)}
                                  </span>
                                  <span className="matrix-cell__bar" aria-hidden="true">
                                    <span style={{ width: `${pct}%` }} />
                                  </span>
                                </div>
                              </td>
                            )
                          })}
                        </tr>
                      ))}
                    </Fragment>
                  ))
                )}
              </tbody>
            </table>
          </div>

          <div className="matrix-mobile">
            {columns.length === 0 || !mobileActive ? (
              <div className="table-empty">
                <strong>没有符合条件的车型</strong>
                放宽一下价格档、能源类型或关键词试试。
              </div>
            ) : (
              <>
                <div className="matrix-mobile__picker">
                  <label htmlFor="matrix-mobile-vehicle">
                    <span>切换车型</span>
                    <small>共 {columns.length} 款 · 下拉选择</small>
                  </label>
                  <select
                    id="matrix-mobile-vehicle"
                    className="field__input"
                    value={mobileActive.trim.slug}
                    onChange={(event) => setMobileId(event.target.value)}
                  >
                    {columns.map((vehicle) => (
                      <option key={vehicle.trim.slug} value={vehicle.trim.slug}>
                        {shortCarName(vehicle.trim.name)}
                      </option>
                    ))}
                  </select>
                </div>
                <article className="matrix-mobile__vehicle">
                  <div>
                    <div className="matrix-mobile__name">
                      <Link to={mobileActive.trim.detailPath ?? "/series"}>{shortCarName(mobileActive.trim.name)}</Link>
                    </div>
                    <div className="matrix-mobile__meta">
                      {[
                        mobileActive.brand,
                        mobileActive.energy,
                        BAND_LABEL.get(mobileActive.priceBandId) ?? "未分档",
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </div>
                  </div>
                  <div className="matrix-mobile__actions">
                    {mobileActive.car ? (
                      <AddToCompareButton carId={mobileActive.car.id} name={shortCarName(mobileActive.trim.name)} />
                    ) : null}
                  </div>
                </article>
                <div className="matrix-mobile__items">
                  {bodyGroups.map((group) => (
                    <section
                      className="matrix-mobile-group"
                      key={group.dim}
                      aria-label={DIM_NAMES[group.dim]}
                    >
                      <h3 className="matrix-mobile-group__head">
                        {group.dim} · {DIM_NAMES[group.dim]}（{group.items.length} 项）
                      </h3>
                      {group.items.map((item) => {
                        const score = valueOf(mobileActive.trim, item.id)
                        const grade = evidenceGrade(mobileActive.trim.slug, item.id)
                        return (
                          <div className="matrix-mobile-item" key={item.id}>
                            <div className="matrix-mobile-item__main">
                              <span className="item-code">
                                {item.id} · 权重 {item.weight.toFixed(2)}
                              </span>
                              <strong>{item.name}</strong>
                            </div>
                            {score === null ? (
                              <span className="matrix-cell--none" title="无逐项证据">—</span>
                            ) : (
                              <>
                                <div className="matrix-mobile-item__score">
                                  <b className="num" data-g={evidenceReady ? grade ?? undefined : undefined}>{score.toFixed(1)}</b>
                                </div>
                                <span className="matrix-cell__bar" aria-hidden="true">
                                  <span
                                    style={{
                                      width: `${Math.max(0, Math.min(100, (score / 5) * 100))}%`,
                                    }}
                                  />
                                </span>
                              </>
                            )}
                          </div>
                        )
                      })}
                    </section>
                  ))}
                </div>
              </>
            )}
          </div>

          <div className="panel__body">
            <p className="chart-note" style={{ margin: 0 }}>
              横条长度 = 得分 ÷ 5；「—」= 无逐项证据，不按维度比例补造。桌面蓝字为同配置最高分；车型详情与方法页的门槛说明只评价上游智驾资料是否达到本站收录门槛，不代表车辆安全或合规认证。
            </p>
          </div>
        </div>
      </section>
    </div>
  )
}
