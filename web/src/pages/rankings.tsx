import { useMemo, useRef, useState } from "react"
import { Link, useSearchParams } from "react-router-dom"
import { AddToCompareButton } from "@/components/compare-dock"
import { energyOf } from "@/components/filter-bar"
import { CARS, CAR_COUNT, carDetailHref } from "@/lib/data"
import { bandCode, bandIndex, bandStyle, formatWan, shortCarName } from "@/lib/deck-view"
import { displayDensity } from "@/lib/display-density"
import { PRICE_BUCKETS } from "@/lib/model"
import { peerDelta } from "@/lib/peer"
import { carHaystack } from "@/lib/search"
import type { Car } from "@/lib/types"

export function topByDensity(pool: Car[], n = 3): Car[] {
  return [...pool]
    .sort((a, b) => displayDensity(b).density - displayDensity(a).density || a.rank - b.rank)
    .slice(0, n)
}

type SortKey = "r" | "eq" | "price" | "pct"

const ENERGIES = ["纯电", "插混", "增程"]
const R_BANDS = [...new Map(CARS.map((car) => [car.rBandId, car.rBand])).entries()].filter(
  ([id]) => Boolean(id),
)

const TIERS = PRICE_BUCKETS.map((bucket) => {
  const pool = CARS.filter((car) => car.priceBandId === bucket.id)
  return {
    bucket,
    count: pool.length,
    avgR: pool.length ? pool.reduce((sum, car) => sum + car.r, 0) / pool.length : 0,
  }
})

function compareCars(a: Car, b: Car, key: SortKey, dir: "asc" | "desc"): number {
  const value = (car: Car) => {
    if (key === "r") return car.r
    if (key === "eq") return car.equivalent
    if (key === "price") return car.p0
    return car.pct ?? 0
  }
  const delta = value(a) - value(b)
  if (Math.abs(delta) > 1e-10) return dir === "asc" ? delta : -delta
  return a.rank - b.rank
}

function SortGlyph({ direction }: { direction?: "asc" | "desc" }) {
  return (
    <svg width="11" height="11" viewBox="0 0 12 12" aria-hidden="true" fill="none">
      <path
        d={direction === "asc" ? "m3 7 3-3 3 3" : "m3 5 3 3 3-3"}
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

export default function RankingsPage() {
  const [params, setParams] = useSearchParams()
  const [chartMode, setChartMode] = useState<"scatter" | "bars">("scatter")
  const [selectedId, setSelectedId] = useState("")
  const [desktopShown, setDesktopShown] = useState(30)
  const [mobileShown, setMobileShown] = useState(8)
  const chartDetailsRef = useRef<HTMLDetailsElement>(null)

  const query = (params.get("q") ?? "").trim()
  const rawPrice = params.get("price") ?? params.get("tier") ?? "all"
  const price = TIERS.some((tier) => tier.bucket.id === rawPrice) ? rawPrice : "all"
  const energy = ENERGIES.includes(params.get("energy") ?? "") ? (params.get("energy") as string) : "all"
  const band = R_BANDS.some(([id]) => id === params.get("band")) ? (params.get("band") as string) : "all"
  const gatePass = params.get("gate") === "pass"
  const sortParam = params.get("sort")
  const sort: SortKey = sortParam === "eq" || sortParam === "price" || sortParam === "pct" ? sortParam : "r"
  const defaultDir = sort === "price" ? "asc" : "desc"
  const dirParam = params.get("dir")
  const dir: "asc" | "desc" = dirParam === "asc" || dirParam === "desc" ? dirParam : defaultDir

  function update(mutate: (next: URLSearchParams) => void) {
    const next = new URLSearchParams(params)
    mutate(next)
    setParams(next, { replace: true })
  }

  function setFilter(key: string, value: string) {
    update((next) => {
      if (!value || value === "all") next.delete(key)
      else next.set(key, value)
    })
    setDesktopShown(30)
    setMobileShown(10)
  }

  function setSort(key: SortKey) {
    update((next) => {
      const targetDir: "asc" | "desc" = key === sort ? (dir === "asc" ? "desc" : "asc") : key === "price" ? "asc" : "desc"
      if (key === "r" && targetDir === "desc") {
        next.delete("sort")
        next.delete("dir")
      } else {
        next.set("sort", key)
        if (targetDir === (key === "price" ? "asc" : "desc")) next.delete("dir")
        else next.set("dir", targetDir)
      }
    })
  }

  function clearFilters() {
    update((next) => {
      for (const key of ["q", "price", "tier", "energy", "band", "gate"]) next.delete(key)
    })
    setDesktopShown(30)
    setMobileShown(10)
  }

  const filtered = useMemo(() => {
    const needle = query.toLowerCase()
    return CARS.filter((car) => {
      if (needle && !carHaystack(car).includes(needle)) return false
      if (price !== "all" && car.priceBandId !== price) return false
      if (energy !== "all" && energyOf(car.id) !== energy) return false
      if (band !== "all" && car.rBandId !== band) return false
      if (gatePass && car.gateLabel !== "✅") return false
      return true
    }).sort((a, b) => compareCars(a, b, sort, dir))
  }, [band, dir, energy, gatePass, price, query, sort])

  const selected = filtered.find((car) => car.id === selectedId) ?? filtered[0]
  const desktopRows = filtered.slice(0, desktopShown)
  const mobileRows = filtered.slice(0, mobileShown)
  const dirty = Boolean(query || price !== "all" || energy !== "all" || band !== "all" || gatePass)

  return (
    <div className="container container--wide">
      <div className="page-head">
        <nav className="crumbs" aria-label="面包屑">
          <Link to="/">首页</Link><span className="crumbs__sep" aria-hidden="true">/</span><span>市场对比</span>
        </nav>
        <div className="page-hero">
          <div className="page-hero__copy">
            <p className="kicker"><span className="kdots" aria-hidden="true"><i /><i /><i /><i /><i /></span>市场对比 · {CAR_COUNT} 款</p>
            <h1 className="page-title">把价格、当量和 R，放回同一张表。</h1>
            <p className="page-lede">
              五个价格带各有自己的位置。先看图和仪表盘，再进表格逐项比较；名次只读本站发布结果（R 指数降序），筛选不会重排。
            </p>
            {selected ? (
              <div className="market-position">
                <span className="market-position__label">当前定位</span>
                <strong>{shortCarName(selected.name)}</strong>
                <span>R {selected.r.toFixed(2)}</span>
                <span>同价位 {Math.round(selected.pct ?? 0)}%</span>
                <button
                  type="button"
                  className="market-position__chart"
                  onClick={() => {
                    const details = chartDetailsRef.current
                    if (!details) return
                    details.open = true
                    details.scrollIntoView({ behavior: "smooth", block: "start" })
                  }}
                >
                  看分布图
                </button>
              </div>
            ) : null}
          </div>
          <div className="page-hero__art">
            <div className="tier-sheet" role="group" aria-label="五个价格带速览">
              {TIERS.map((tier) => (
                <button
                  key={tier.bucket.id}
                  className="tier-tile"
                  type="button"
                  style={bandStyle(tier.bucket.id)}
                  aria-pressed={price === tier.bucket.id}
                  onClick={() => {
                    setFilter("price", price === tier.bucket.id ? "all" : tier.bucket.id)
                    if (typeof document !== "undefined") {
                      document.getElementById("market-table")?.scrollIntoView({ behavior: "smooth", block: "start" })
                    }
                  }}
                >
                  <span className="tier-tile__code">{bandCode(tier.bucket.id)}</span>
                  <strong className="tier-tile__label">{tier.bucket.label}</strong>
                  <span className="tier-tile__meta">{tier.count} 款 · 均 R {tier.avgR.toFixed(2)}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      <section className="section" aria-label="筛选条件">
        <div className="panel">
          <div className="panel__body">
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(150px,1fr))", gap: 12, alignItems: "end" }}>
              <label className="field">
                <span className="field__label">关键词</span>
                <input
                  className="field__input"
                  type="search"
                  value={query}
                  placeholder="品牌、车系或车型"
                  onChange={(event) => {
                    const value = event.target.value
                    update((next) => {
                      if (value.trim()) next.set("q", value)
                      else next.delete("q")
                    })
                  }}
                />
              </label>
              <label className="field">
                <span className="field__label">价格带</span>
                <select className="field__input" value={price} onChange={(event) => setFilter("price", event.target.value)}>
                  <option value="all">全部</option>
                  {TIERS.map((tier) => <option key={tier.bucket.id} value={tier.bucket.id}>{tier.bucket.label}</option>)}
                </select>
              </label>
              <label className="field">
                <span className="field__label">能源</span>
                <select className="field__input" value={energy} onChange={(event) => setFilter("energy", event.target.value)}>
                  <option value="all">全部</option>
                  {ENERGIES.map((item) => <option key={item} value={item}>{item}</option>)}
                </select>
              </label>
              <label className="field">
                <span className="field__label">R 档</span>
                <select className="field__input" value={band} onChange={(event) => setFilter("band", event.target.value)}>
                  <option value="all">全部</option>
                  {R_BANDS.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
                </select>
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: 8, minHeight: 40, fontSize: 13 }}>
                <input
                  type="checkbox"
                  checked={gatePass}
                  onChange={(event) => {
                    update((next) => {
                      if (event.target.checked) next.set("gate", "pass")
                      else next.delete("gate")
                    })
                    setDesktopShown(30)
                    setMobileShown(10)
                  }}
                />
                只看智驾资料符合收录门槛
              </label>
              <button type="button" className="btn btn--ghost btn--sm" disabled={!dirty} onClick={clearFilters}>清除筛选</button>
            </div>
          </div>
        </div>
      </section>

      <section className="chart-panel" aria-label="比同价位与官方指导价分布">
        <div className="panel market-chart-panel">
          <div className="panel__head">
            <div>
              <h2 className="panel__title">{chartMode === "scatter" ? "比同价位典型水平 × 官方指导价" : "R 指数前 20 款"}</h2>
              <p className="panel__sub">图上的车与下面表格共用同一组筛选。纵轴 0% 是同价位典型水平；点图上的点，仪表盘换成它。</p>
            </div>
          </div>
          <details className="chart-details" ref={chartDetailsRef}>
            <summary className="chart-details__summary">
              <span className="chart-details__icon" aria-hidden="true">
                ▦
              </span>
              <span className="chart-details__copy">
                <strong>价格—同价位表现图</strong>
                <small>横滑 · 点图选车</small>
              </span>
            </summary>
            <div className="chart-toolbar chart-tools">
              <div className="segmented" role="group" aria-label="图表类型">
                <button type="button" className="segmented__btn" aria-pressed={chartMode === "scatter"} onClick={() => setChartMode("scatter")}>散点</button>
                <button type="button" className="segmented__btn" aria-pressed={chartMode === "bars"} onClick={() => setChartMode("bars")}>柱状</button>
              </div>
              <label className="chart-picker">
                <span className="field__label">当前车型</span>
                <select
                  className="field__input"
                  value={selected?.id ?? ""}
                  disabled={!filtered.length}
                  onChange={(event) => setSelectedId(event.target.value)}
                >
                  {filtered.slice(0, 80).map((car) => <option key={car.id} value={car.id}>{shortCarName(car.name)}</option>)}
                </select>
              </label>
            </div>
            <div className="panel__body">
              <div className="chart-wrap">
                {filtered.length ? (
                  <MarketChart mode={chartMode} cars={filtered} selectedId={selected?.id} onSelect={setSelectedId} />
                ) : (
                  <div className="table-empty"><strong>这个筛选下没有车型</strong><p>换个价格带，或取消「只看智驾资料符合收录门槛」。</p></div>
                )}
              </div>
              <ul className="chart-legend">
                <li><i className="legend-swatch" style={{ background: "var(--vm-cobalt)" }} />当前车型</li>
                <li><i className="legend-swatch" style={{ background: "var(--vm-band-2)" }} />散点 = 一款车</li>
                <li><i className="legend-swatch legend-swatch--line" style={{ background: "var(--vm-forest)" }} />0% = 同价位典型水平</li>
              </ul>
              <p className="chart-note">散点横轴为官方指导价，纵轴为相对同价位典型水平的百分比（0% 为典型水平）；柱状图按 R 指数从高到低，最多 20 根。</p>
            </div>
          </details>
        </div>

        <aside className="dashboard" aria-label="当前车型仪表盘">
          {selected ? (
            <>
              <div className="dashboard__heading">
                <div>
                  <div className="dashboard__title">当前车型 · #{selected.rank}</div>
                  <h2 className="dashboard__vehicle">
                    {shortCarName(selected.name)}
                  </h2>
                </div>
                <Link className="dashboard__detail" to={carDetailHref(selected)}>看详情</Link>
              </div>
              <RCard car={selected} />
              <EquivalentCard car={selected} />
              <PercentileCard car={selected} />
            </>
          ) : (
            <div className="dashboard__heading">
              <div><div className="dashboard__title">当前车型</div><p className="dashboard__vehicle">没有符合条件的车型</p></div>
            </div>
          )}
        </aside>
      </section>

      <section className="section" id="market-table" aria-labelledby="market-table-title">
        <div className="section__head">
          <div>
            <p className="section__eyebrow section--cobalt">逐辆比较</p>
            <h2 className="section__title" id="market-table-title">挑一档，一辆一辆比。</h2>
            <p className="section__desc">
              默认按 R 指数从高到低。点列头或手机「排序」换指标，点一行更新仪表盘。
            </p>
          </div>
        </div>
        <div className="panel market-table-panel">
          <div className="panel__head">
            <p className="panel__sub">
              筛出 <strong>{filtered.length}</strong> 款
            </p>
            <p className="chart-note">
              智驾资料门槛在车型详情展示，不参与打分、K 修正与排序；<Link to="/method#gate">查看口径</Link>
            </p>
          </div>
          <div className="table-scroll market-table-scroll">
            <table className="data-table market-table">
              <thead>
                <tr>
                  <th scope="col">车型</th>
                  <SortableHead label="指导价" sort="price" current={sort} dir={dir} onSort={setSort} />
                  <SortableHead label="配置当量" sort="eq" current={sort} dir={dir} onSort={setSort} />
                  <SortableHead label="R 指数" sort="r" current={sort} dir={dir} onSort={setSort} />
                  <SortableHead label="同价位百分位" sort="pct" current={sort} dir={dir} onSort={setSort} />
                  <th scope="col">操作</th>
                </tr>
              </thead>
              <tbody>
                {desktopRows.map((car) => {
                  const active = car.id === selected?.id
                  return (
                    <tr
                      key={car.id}
                      data-rank={car.rank}
                      className={active ? "is-selected" : ""}
                      aria-current={active ? "true" : undefined}
                      tabIndex={0}
                      onClick={() => setSelectedId(car.id)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter" || event.key === " ") {
                          event.preventDefault()
                          setSelectedId(car.id)
                        }
                      }}
                    >
                      <td>
                        <Link className="vehicle-cell" to={carDetailHref(car)} onClick={(event) => event.stopPropagation()}>
                          <strong className="vehicle-cell__name">{shortCarName(car.name)}</strong>
                          <span className="vehicle-cell__tags">{car.priceBand} · 本站榜单 #{car.rank}</span>
                        </Link>
                      </td>
                      <td className="is-numeric">¥{car.p0.toFixed(2)} 万</td>
                      <td className="is-numeric">{formatWan(car.equivalent)}</td>
                      <td className="is-numeric">{car.r.toFixed(2)}</td>
                      <td className="is-numeric">{Math.round(car.pct ?? 0)}%</td>
                      <td>
                        <div className="row-actions">
                          <AddToCompareButton carId={car.id} name={car.name} />
                          <Link to={carDetailHref(car)} className="rr-detail">详情</Link>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
            {!filtered.length ? <div className="table-empty"><strong>这个筛选下没有车型</strong><p>换个价格带，或取消「只看智驾资料符合收录门槛」。</p></div> : null}
          </div>
          <div className="market-mobile-tools">
            <select
              aria-label="排序"
              className="field__input"
              value={sort}
              onChange={(event) => {
                setSort(event.target.value as SortKey)
              }}
            >
              <option value="r">R 指数</option>
              <option value="eq">配置当量</option>
              <option value="pct">同价位百分位</option>
              <option value="price">指导价</option>
            </select>
          </div>
          <div className="market-mobile-list">
            {mobileRows.map((car) => {
              const active = car.id === selected?.id
              return (
                <article key={car.id} className={`m-vehicle-card${active ? " is-active" : ""}`} style={bandStyle(car.priceBandId)}>
                  <div className="m-vehicle-card__top">
                    <div>
                      <div className="m-vehicle-card__name"><Link to={carDetailHref(car)}>{shortCarName(car.name)}</Link></div>
                      <div className="m-vehicle-card__meta">{car.priceBand} · 本站榜单 #{car.rank}</div>
                    </div>
                  </div>
                  <div className="m-vehicle-card__lead">
                    <div><span>指导价</span><b>¥{car.p0.toFixed(2)} 万</b></div>
                    <div><span>R 指数 · {car.rBand}</span><b>{car.r.toFixed(2)}</b></div>
                  </div>
                  <details className="m-vehicle-card__more">
                    <summary>当量、同价位</summary>
                    <div className="m-vehicle-card__metrics">
                      <div><span>当量</span><b>{car.equivalent.toFixed(2)} 万</b></div>
                      <div><span>同价位</span><b>{Math.round(car.pct ?? 0)}%</b></div>
                    </div>
                  </details>
                  <div className="m-vehicle-card__foot">
                    <div className="m-vehicle-card__actions">
                      <AddToCompareButton carId={car.id} name={car.name} />
                      <Link className="m-vehicle-card__detail" to={carDetailHref(car)}>详情</Link>
                    </div>
                  </div>
                </article>
              )
            })}
          </div>
          {desktopShown < filtered.length || mobileShown < filtered.length ? (
            <div className="panel__body market-loadmore">
              <button
                type="button"
                className="btn btn--ghost btn--block"
                onClick={() => {
                  if (window.innerWidth < 721) setMobileShown((n) => n + 10)
                  else setDesktopShown((n) => n + 30)
                }}
              >
                再载入更多
              </button>
            </div>
          ) : null}
        </div>
      </section>
    </div>
  )
}

function SortableHead({
  label,
  sort,
  current,
  dir,
  onSort,
}: {
  label: string
  sort: SortKey
  current: SortKey
  dir: "asc" | "desc"
  onSort: (key: SortKey) => void
}) {
  const active = current === sort
  return (
    <th scope="col" className="is-numeric" aria-sort={active ? (dir === "asc" ? "ascending" : "descending") : "none"}>
      <button type="button" onClick={() => onSort(sort)}>
        {label} {active ? <SortGlyph direction={dir} /> : <SortGlyph />}
      </button>
    </th>
  )
}

function MarketChart({
  mode,
  cars,
  selectedId,
  onSelect,
}: {
  mode: "scatter" | "bars"
  cars: Car[]
  selectedId?: string
  onSelect: (id: string) => void
}) {
  if (mode === "bars") {
    const top = [...cars].sort((a, b) => b.r - a.r || a.rank - b.rank).slice(0, 20)
    const maxR = Math.max(...top.map((car) => car.r), 1)
    const H = Math.max(440, top.length * 21 + 28)
    return (
      <svg viewBox={`0 0 760 ${H}`} role="group" aria-label="按 R 指数从高到低排列的前 20 款车型柱状图">
        {top.map((car, index) => {
          const y = 16 + index * 21
          const width = Math.max(3, (car.r / maxR) * 455)
          const active = car.id === selectedId
          return (
            <g key={car.id} role="button" tabIndex={0} aria-label={`选择 ${car.name}，R ${car.r.toFixed(2)}`} onClick={() => onSelect(car.id)} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") onSelect(car.id) }}>
              <text x={8} y={y + 12} fontSize="11" fill="var(--vm-ink-3)">{shortCarName(car.name).slice(0, 18)}</text>
              <rect x="225" y={y + 2} width={width.toFixed(1)} height="13" rx="4" fill={active ? "var(--vm-cobalt)" : `var(--vm-band-${bandIndex(car.priceBandId)})`} opacity={active ? 1 : 0.66} />
              <text x={Math.min(740, 235 + width)} y={y + 13} fontSize="11" fontWeight="600" fill="var(--vm-ink-2)">{car.r.toFixed(2)}</text>
            </g>
          )
        })}
      </svg>
    )
  }

  const W = 760
  const H = 440
  const PL = 58
  const PR = 22
  const PT = 28
  const PB = 48
  const xs = cars.map((car) => car.p0)
  const ys = cars.map((car) => peerDelta(car) * 100)
  const xMin = Math.max(0, Math.floor(Math.min(...xs) / 5) * 5 - 5)
  const xMax = Math.ceil((Math.max(...xs) + 5) / 5) * 5
  const yMin = Math.floor((Math.min(...ys) - 3) / 5) * 5
  const yMax = Math.ceil((Math.max(...ys) + 3) / 5) * 5
  const xOf = (value: number) => PL + ((value - xMin) / Math.max(1, xMax - xMin)) * (W - PL - PR)
  const yOf = (value: number) => PT + ((yMax - value) / Math.max(1, yMax - yMin)) * (H - PT - PB)
  const xTicks = Array.from({ length: 6 }, (_, i) => xMin + ((xMax - xMin) * i) / 5)
  const yTicks = Array.from({ length: 5 }, (_, i) => yMin + ((yMax - yMin) * i) / 4)

  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="group" aria-label={`${cars.length} 款车型的官方指导价与比同价位典型水平散点图`}>
      {yTicks.map((tick) => (
        <g key={`y-${tick}`}>
          <line x1={PL} y1={yOf(tick)} x2={W - PR} y2={yOf(tick)} stroke="var(--vm-chart-grid)" strokeWidth="1" />
          <text x={PL - 9} y={yOf(tick) + 4} textAnchor="end" fontSize="11" fill="var(--vm-muted)">{Math.round(tick)}%</text>
        </g>
      ))}
      {xTicks.map((tick) => (
        <text key={`x-${tick}`} x={xOf(tick)} y={H - 20} textAnchor="middle" fontSize="11" fill="var(--vm-muted)">{Math.round(tick)} 万</text>
      ))}
      <line x1={PL} y1={yOf(0)} x2={W - PR} y2={yOf(0)} stroke="var(--vm-forest)" strokeWidth="1.8" strokeDasharray="6 4" />
      <line x1={PL} y1={H - PB} x2={W - PR} y2={H - PB} stroke="var(--vm-line-strong)" strokeWidth="1.2" />
      {cars.map((car) => {
        const active = car.id === selectedId
        return (
          <circle
            key={car.id}
            cx={xOf(car.p0)}
            cy={yOf(peerDelta(car) * 100)}
            r={active ? 6 : 3.6}
            fill={`var(--vm-band-${bandIndex(car.priceBandId)})`}
            fillOpacity={active ? 1 : 0.56}
            stroke={active ? "var(--vm-ink)" : "none"}
            strokeWidth={active ? 1.8 : 0}
            role="button"
            tabIndex={0}
            aria-label={`选择 ${car.name}，${car.p0.toFixed(2)} 万，比同价位典型水平 ${Math.round(peerDelta(car) * 100)}%`}
            onClick={() => onSelect(car.id)}
            onKeyDown={(event) => {
              if (event.key === "Enter" || event.key === " ") {
                event.preventDefault()
                onSelect(car.id)
              }
            }}
          >
            <title>{car.name}</title>
          </circle>
        )
      })}
      <text x={W - PR} y={H - 5} textAnchor="end" fontSize="11" fill="var(--vm-muted)">官方指导价（万元）</text>
      <text x={PL - 6} y={PT - 8} fontSize="11" fill="var(--vm-muted)">比同价位典型（%）</text>
    </svg>
  )
}

function RCard({ car }: { car: Car }) {
  const progress = Math.max(0, Math.min(1, car.r / 3))
  const angle = -90 + progress * 180
  return (
    <div className="metric-card metric-card--r">
      <div className="metric-card__top">
        <span className="metric-card__label">R 指数</span>
        <span className="metric-card__pill">{car.rBand}</span>
      </div>
      <div className="metric-card__row">
        <div>
          <div className="metric-card__value">{car.r.toFixed(2)}</div>
          <p className="metric-card__sub">0–3 市场锚点刻度 · 本站榜单 #{car.rank}</p>
        </div>
        <div className="r-dial" role="img" aria-label={`R 指数 ${car.r.toFixed(2)}，位于 0 到 3 刻度的 ${Math.round(progress * 100)}%`}>
          <svg viewBox="0 0 104 56" aria-hidden="true">
            <path className="r-dial__track" d="M 16 48 A 36 36 0 0 1 88 48" pathLength="100" />
            <path className="r-dial__fill" d="M 16 48 A 36 36 0 0 1 88 48" pathLength="100" strokeDasharray="100 100" strokeDashoffset={100 - progress * 100} />
            <line className="r-dial__needle" x1="52" y1="48" x2="52" y2="20" style={{ transformOrigin: "52px 48px", transform: `rotate(${angle}deg)` }} />
            <circle className="r-dial__hub" cx="52" cy="48" r="3.2" />
          </svg>
        </div>
      </div>
    </div>
  )
}

function EquivalentCard({ car }: { car: Car }) {
  const peers = CARS.filter((peer) => peer.priceBandId === car.priceBandId)
  const avg = peers.reduce((sum, peer) => sum + peer.equivalent, 0) / Math.max(1, peers.length)
  return (
    <div className="metric-card">
      <div className="metric-card__top">
        <span className="metric-card__label">配置当量</span>
        <span className="metric-card__pill">{energyOf(car.id) ?? "未披露"}</span>
      </div>
      <div className="metric-card__value metric-card__value--sm">{car.equivalent.toFixed(2)} 万</div>
      <p className="metric-card__sub">同价位均值 {avg.toFixed(2)} 万 · K {effectiveKLike(car).toFixed(2)}</p>
    </div>
  )
}

function PercentileCard({ car }: { car: Car }) {
  return (
    <div className="metric-card">
      <div className="metric-card__top">
        <span className="metric-card__label">同价位百分位</span>
        <span className="metric-card__pill">{car.priceBand}</span>
      </div>
      <div className="metric-card__value">{Math.round(car.pct ?? 0)}%</div>
      <p className="metric-card__sub">{car.priceBand} 内 {car.bandN ?? "—"} 款中的位置 · 仅展示</p>
    </div>
  )
}

function effectiveKLike(car: Car): number {
  return typeof car.kEffective === "number" ? car.kEffective : car.k
}
