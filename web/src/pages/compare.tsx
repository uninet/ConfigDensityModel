import { useEffect, useMemo, useRef, useState, type CSSProperties } from "react"
import { Link, useSearchParams } from "react-router-dom"
import { showToast } from "@/components/toast"
import { CAR_BY_ID, CARS, carDetailHref } from "@/lib/data"
import { energyOf } from "@/components/filter-bar"
import { bandStyle, gateInfo, shortCarName } from "@/lib/deck-view"
import { breakdownForCar } from "@/lib/car-items"
import { evidenceMeta } from "@/lib/item-evidence"
import { DIM_NAMES, DIM_ORDER, PRICE_BUCKETS } from "@/lib/model"
import { carHaystack } from "@/lib/search"
import { ITEMS_BY_DIM, SERIES_BY_KEY, TRIM_BY_SLUG } from "@/lib/site-catalog"
import type { Car } from "@/lib/types"
import { COMPARE_LIMIT, useCompare } from "@/lib/use-compare"

function brandOf(car: Car): string {
  const trim = car.trimSlug ? TRIM_BY_SLUG.get(car.trimSlug) : undefined
  return (trim ? SERIES_BY_KEY.get(trim.series)?.brand : undefined) ?? "品牌未标注"
}

function makeSamples(): Car[] {
  const picked: Car[] = []
  const brands = new Set<string>()
  for (const bucket of PRICE_BUCKETS) {
    const candidate = CARS
      .filter((car) => car.priceBandId === bucket.id && car.gateLabel === "✅")
      .sort((a, b) => a.rank - b.rank)
      .find((car) => !brands.has(brandOf(car)))
    if (candidate) {
      picked.push(candidate)
      brands.add(brandOf(candidate))
    }
  }
  return picked.slice(0, 3)
}

const SAMPLES = makeSamples()

type KeyRow = {
  label: string
  value: (car: Car) => string
  score?: (car: Car) => number
  mode?: "min" | "max"
}

const KEY_ROWS: KeyRow[] = [
  { label: "官方指导价", value: (car) => `¥${car.p0.toFixed(2)} 万`, score: (car) => car.p0, mode: "min" },
  { label: "配置当量", value: (car) => `${car.equivalent.toFixed(2)} 万`, score: (car) => car.equivalent, mode: "max" },
  { label: "R 指数", value: (car) => car.r.toFixed(2), score: (car) => car.r, mode: "max" },
  { label: "R 档", value: (car) => car.rBand ?? "—" },
  { label: "同价位百分位", value: (car) => `${Math.round(car.pct ?? 0)}%`, score: (car) => car.pct ?? 0, mode: "max" },
  { label: "智驾资料门槛", value: (car) => gateInfo(car.gateLabel).label },
]

function bestWorst(cars: Car[], row: KeyRow): { best: Set<number>; worst: Set<number> } {
  const best = new Set<number>()
  const worst = new Set<number>()
  if (cars.length < 2 || !row.score || !row.mode) return { best, worst }
  const scores = cars.map(row.score)
  if (scores.some((value) => !Number.isFinite(value))) return { best, worst }
  const bestValue = row.mode === "min" ? Math.min(...scores) : Math.max(...scores)
  const worstValue = row.mode === "min" ? Math.max(...scores) : Math.min(...scores)
  if (Math.abs(bestValue - worstValue) < 1e-10) return { best, worst }
  scores.forEach((value, index) => {
    if (Math.abs(value - bestValue) < 1e-10) best.add(index)
    if (Math.abs(value - worstValue) < 1e-10) worst.add(index)
  })
  return { best, worst }
}

function SlotSearch({
  currentId,
  onPick,
}: {
  currentId: string
  onPick: (car: Car) => void
}) {
  const [query, setQuery] = useState("")
  const [open, setOpen] = useState(false)
  const needle = query.trim().toLowerCase()
  const matches = useMemo(() => {
    if (!needle) return []
    return CARS
      .filter((car) => car.id !== currentId && carHaystack(car).includes(needle))
      .sort((a, b) => a.rank - b.rank)
      .slice(0, 5)
  }, [currentId, needle])

  return (
    <div className="pick-slot__searchwrap">
      <span className="pick-slot__searchicon" aria-hidden="true">
        <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
          <circle cx="6.8" cy="6.8" r="4.3" stroke="currentColor" strokeWidth="1.4" />
          <path d="m10 10 3.2 3.2" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
        </svg>
      </span>
      <input
        className="pick-slot__search"
        type="search"
        value={query}
        placeholder="换车：搜品牌或车型"
        aria-label="搜索替换车型"
        onFocus={() => setOpen(true)}
        onChange={(event) => {
          setQuery(event.target.value)
          setOpen(true)
        }}
        onKeyDown={(event) => {
          if (event.key === "Escape") setOpen(false)
          if (event.key === "Enter" && matches[0]) {
            event.preventDefault()
            onPick(matches[0])
            setQuery("")
            setOpen(false)
          }
        }}
      />
      {open && needle ? (
        <div className="search__results" role="listbox" aria-label="替换车型建议">
          {matches.length ? matches.map((car) => (
            <button
              key={car.id}
              type="button"
              className="search__item"
              role="option"
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => {
                onPick(car)
                setQuery("")
                setOpen(false)
              }}
            >
              <span>{shortCarName(car.name)}</span>
              <small>¥{car.p0.toFixed(2)} 万</small>
            </button>
          )) : <div className="search__empty">没有匹配车型</div>}
        </div>
      ) : null}
    </div>
  )
}

export default function ComparePage() {
  const [params, setParams] = useSearchParams()
  const compare = useCompare()
  const [ready, setReady] = useState(false)
  const [editing, setEditing] = useState(true)
  const initialised = useRef(false)

  useEffect(() => {
    if (initialised.current) return
    initialised.current = true
    const raw = params.get("ids")
    if (raw) {
      const values = raw.split(",").map((value) => value.trim()).filter(Boolean)
      const unique = [...new Set(values)]
      const valid = unique.filter((id) => CAR_BY_ID.has(id))
      if (unique.length > COMPARE_LIMIT) showToast("链接最多保留 4 款，已截断")
      if (valid.length !== unique.length) showToast("已跳过未知车型")
      for (const id of valid.slice(0, COMPARE_LIMIT)) compare.add(id)
    }
    setReady(true)
  }, [compare, params])

  useEffect(() => {
    if (!ready) return
    const expected = compare.ids.length ? compare.ids.join(",") : null
    if ((params.get("ids") ?? null) === expected) return
    const next = new URLSearchParams(params)
    if (expected) next.set("ids", expected)
    else next.delete("ids")
    setParams(next, { replace: true })
  }, [compare.ids, params, ready, setParams])

  useEffect(() => {
    if (compare.count) setEditing(false)
  }, [compare.count])

  const cars = compare.ids.map((id) => CAR_BY_ID.get(id)).filter((car): car is Car => Boolean(car))
  const itemData = cars.map((car) => ({ car, breakdown: breakdownForCar(car) }))
  const comparableItems = itemData.map(({ breakdown }) => breakdown.source === "evidence")

  function replaceAt(index: number, nextCar: Car) {
    const old = cars[index]
    if (old) compare.remove(old.id)
    const result = compare.add(nextCar.id)
    if (result === "full") showToast("最多对比 4 台")
  }

  function addSamples() {
    for (const car of SAMPLES) compare.add(car.id)
    setEditing(false)
  }

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(window.location.href)
      showToast("对比链接已复制")
    } catch {
      showToast("复制失败，请手动复制地址栏")
    }
  }

  return (
    <div className="container container--wide">
      <div className="page-head">
        <nav className="crumbs" aria-label="面包屑">
          <Link to="/">首页</Link><span className="crumbs__sep" aria-hidden="true">/</span><span>配置对比</span>
        </nav>
        <div className="page-hero page-hero--solo">
          <div className="page-hero__copy">
            <p className="kicker"><span className="kdots" aria-hidden="true"><i /><i /><i /><i /></span>配置对比 · 最多 {COMPARE_LIMIT} 台</p>
            <h1 className="page-title">把候选车并排放，先看关键数，再拆 30 项。</h1>
            <p className="page-lede">四张票根槽位共享全站对比名单。1–4 台都会渲染表格；空项显示 —，不做比例折算。</p>
          </div>
        </div>
      </div>

      {cars.length > 0 ? (
        <section className={`section${editing ? " is-editing" : ""}`} data-picker-section aria-labelledby="picker-title">
        <div className="section__head">
          <div>
            <h2 className="section__title" id="picker-title">选要对比的车</h2>
            <p className="section__desc">点「编辑车型」换车，搜品牌、车系或车型都行；和全站「加入对比」共用同一份名单。</p>
          </div>
          <div className="section__action">
            <button type="button" className="btn btn--ghost btn--sm picker-toggle" onClick={() => setEditing((value) => !value)}>
              {editing ? "收起编辑" : "编辑车型"}
            </button>
            <button type="button" className="btn btn--ghost btn--sm" onClick={copyLink}>复制链接</button>
            <button
              type="button"
              className="btn btn--ghost btn--sm"
              disabled={!compare.count}
              onClick={() => {
                if (window.confirm("清空全部已选车型？")) {
                  compare.clear()
                  showToast("已清空对比")
                }
              }}
            >
              清空全部
            </button>
          </div>
        </div>

        <div className="picker-chips" aria-label="已选车型摘要">
          {cars.map((car, index) => (
            <span key={car.id} className="picker-chip" style={bandStyle(car.priceBandId)}>
              <b>{String(index + 1).padStart(2, "0")}</b>
              {shortCarName(car.name)}
            </span>
          ))}
        </div>

        <div className={editing ? "picker is-open" : "picker"} role="group" aria-label="对比槽位">
          {Array.from({ length: COMPARE_LIMIT }, (_, index) => {
            const car = cars[index]
            if (!car) {
              return (
                <div
                  className="pick-slot pick-slot--empty"
                  key={`empty-${index}`}
                >
                  <span className="pick-slot__band"><span>{String(index + 1).padStart(2, "0")}</span></span>
                  <button
                    type="button"
                    className="pick-slot__emptybody pick-slot__emptybtn"
                    onClick={() => setEditing(true)}
                  >
                    <strong>空位 {String(index + 1).padStart(2, "0")}</strong>
                    <span>去市场或搜索页挑一辆</span>
                  </button>
                  <span className="pick-slot__emptylinks">
                    <Link to="/rankings">去市场</Link> · <Link to="/search">搜索</Link>
                  </span>
                </div>
              )
            }
            return (
              <article className="pick-slot" key={car.id} style={bandStyle(car.priceBandId)}>
                <div className="pick-slot__band">
                  <span>{String(index + 1).padStart(2, "0")}</span>
                  <span>{car.priceBand}</span>
                </div>
                <button
                  className="pick-slot__remove"
                  type="button"
                  aria-label={`移除 ${car.name}`}
                  onClick={() => compare.remove(car.id)}
                >
                  <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                    <path d="m4 4 8 8M12 4l-8 8" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
                  </svg>
                </button>
                <div className="pick-slot__car">
                  <div>
                    <Link className="pick-slot__name" to={carDetailHref(car)}>{shortCarName(car.name)}</Link>
                    <div className="pick-slot__meta">{brandOf(car)} · {energyOf(car.id) ?? "未披露"} · ¥{car.p0.toFixed(2)} 万</div>
                  </div>
                </div>
                <SlotSearch currentId={car.id} onPick={(next) => replaceAt(index, next)} />
              </article>
            )
          })}
        </div>
        </section>
      ) : null}

      {cars.length === 0 ? (
        <section className="compare-empty" aria-labelledby="compare-empty-title">
          <span className="compare-empty__icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none"><path d="M4 7h16M4 12h16M4 17h10" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" /></svg>
          </span>
          <h2 className="compare-empty__title" id="compare-empty-title">还没选车</h2>
          <p className="compare-empty__desc">先看一组派生示例：三款车的智驾资料都符合收录门槛，来自不同价格带和品牌。门槛只评价资料，不代表车辆安全或合规认证；也可以直接去市场或搜索页挑。</p>
          <div className="compare-empty__actions">
            <button type="button" className="btn btn--primary" onClick={addSamples}>对比这 {SAMPLES.length} 款</button>
            <Link className="btn btn--ghost" to="/rankings">去市场挑</Link>
          </div>
        </section>
      ) : (
        <>
          <section className="section compare-desktop" aria-labelledby="compare-key-title">
            <div className="section__head">
              <div>
                <p className="section__eyebrow section--cobalt">一列一辆</p>
                <h2 className="section__title" id="compare-key-title">先看几个关键数</h2>
                <p className="section__desc">最优/最弱用文字胶囊标记并保留颜色冗余。指导价越低越省；当量、R、百分位越高越好。</p>
              </div>
            </div>
            <div className="panel">
              <div className="table-scroll">
                <table className="data-table compare-table" style={{ "--cmp-cols": cars.length } as CSSProperties}>
                  <thead>
                    <tr>
                      <th scope="col">指标</th>
                      {cars.map((car) => (
                        <th key={car.id} scope="col" className="cmp-car-head" style={bandStyle(car.priceBandId)}>
                          <Link className="vehicle-cell" to={carDetailHref(car)}>
                            <strong className="vehicle-cell__name">{shortCarName(car.name)}</strong>
                            <span className="vehicle-cell__tags">{brandOf(car)} · {car.priceBand}</span>
                          </Link>
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {KEY_ROWS.map((row) => {
                      const { best, worst } = bestWorst(cars, row)
                      return (
                        <tr key={row.label}>
                          <td>{row.label}</td>
                          {cars.map((car, index) => (
                            <td key={car.id}>
                              <span>{row.value(car)}</span>
                              {best.has(index) ? <span className="chip chip--soft">最优</span> : worst.has(index) ? <span className="chip">最弱</span> : null}
                            </td>
                          ))}
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          </section>

          <section className="section compare-desktop" aria-labelledby="compare-items-title">
            <div className="section__head">
              <div>
                <p className="section__eyebrow section--green">逐项对比</p>
                <h2 className="section__title" id="compare-items-title">再拆开看 30 项配置</h2>
                <p className="section__desc">每项 0–5 分；蓝字是这一项的最高分，横条是得分条。无逐项证据的车型整列显示 —。</p>
              </div>
            </div>
            <div className="panel">
              <div className="table-scroll">
                <table className="data-table compare-table" style={{ "--cmp-cols": cars.length } as CSSProperties}>
                  <thead>
                    <tr>
                      <th scope="col">维度 / 配置项</th>
                      {cars.map((car) => (
                        <th key={car.id} scope="col" className="cmp-car-head" style={bandStyle(car.priceBandId)}>
                          <strong className="vehicle-cell__name">{shortCarName(car.name)}</strong>
                          <span className="cmp-note">{comparableItems[cars.indexOf(car)] ? "30 项逐项证据" : "无逐项证据"}</span>
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {DIM_ORDER.map((dim) => (
                      <CompareItemGroup
                        key={dim}
                        dim={dim}
                        itemData={itemData}
                      />
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </section>

          <section className="compare-mobile" aria-label="移动端对比">
            <div className="compare-mobile__section">
              <p className="section__eyebrow section--cobalt">一列一辆</p>
              <h2 className="compare-mobile__title">关键数对比</h2>
              <p className="compare-mobile__desc">左列指标固定，一屏并排两款；左右滑动对照全部车型，最优/最弱保留文字标记。</p>
              <div className="table-scroll compare-m-scroll" role="region" aria-label="关键数对照表" tabIndex={0}>
                <table className="compare-m-table" style={{ "--cmp-cols": cars.length } as CSSProperties}>
                  <thead>
                    <tr>
                      <th scope="col">指标</th>
                      {cars.map((car) => (
                        <th key={car.id} scope="col" style={bandStyle(car.priceBandId)}>
                          <Link to={carDetailHref(car)}>{shortCarName(car.name)}</Link>
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {KEY_ROWS.map((row) => {
                      const { best, worst } = bestWorst(cars, row)
                      return (
                        <tr key={row.label}>
                          <th scope="row">{row.label}</th>
                          {cars.map((car, index) => (
                            <td key={car.id} className={best.has(index) ? "is-best" : worst.has(index) ? "is-worst" : undefined}>
                              <span className="compare-m-val">
                                {row.label === "智驾资料门槛" ? gateInfo(car.gateLabel).label.replace("智驾资料", "") : row.value(car)}
                              </span>
                              {best.has(index) ? <span className="chip chip--soft">最优</span> : worst.has(index) ? <span className="chip">最弱</span> : null}
                            </td>
                          ))}
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="compare-mobile__section">
              <p className="section__eyebrow section--green">逐项对比</p>
              <h2 className="compare-mobile__title">30 项配置</h2>
              <p className="compare-mobile__desc">同一行是一辆车的一项得分；左列固定，一屏并排两款，左右滑动对照全部车型。</p>
              <div className="table-scroll compare-m-scroll" role="region" aria-label="30 项配置对照表" tabIndex={0}>
                <table className="compare-m-table compare-m-items-table" style={{ "--cmp-cols": cars.length } as CSSProperties}>
                  <thead>
                    <tr>
                      <th scope="col">配置项</th>
                      {cars.map((car) => (
                        <th key={car.id} scope="col" style={bandStyle(car.priceBandId)}>
                          <Link to={carDetailHref(car)}>{shortCarName(car.name)}</Link>
                        </th>
                      ))}
                    </tr>
                  </thead>
                  {DIM_ORDER.map((dim) => {
                    const items = ITEMS_BY_DIM.get(dim) ?? []
                    return (
                      <tbody key={dim}>
                        <tr className="compare-m-group">
                          <th colSpan={cars.length + 1} scope="colgroup">{dim} · {DIM_NAMES[dim]} · {items.length} 项</th>
                        </tr>
                        {items.map((item) => {
                          const rows = itemData.map(({ breakdown }, carIndex) =>
                            comparableItems[carIndex]
                              ? breakdown.rows.find((row) => row.id === item.id)
                              : undefined
                          )
                          const scores = rows.map((row) => row?.score ?? null)
                          const max = Math.max(...scores.filter((value): value is number => value !== null), Number.NEGATIVE_INFINITY)
                          return (
                            <tr key={item.id}>
                              <th scope="row">
                                <span className="compare-m-item-code">{item.id}</span>{item.name}
                              </th>
                              {itemData.map(({ car }, index) => {
                                const score = scores[index]
                                if (score === null) {
                                  return <td key={car.id}><span className="matrix-cell--none">—</span></td>
                                }
                                const isBest = Number.isFinite(max) && Math.abs(score - max) < 1e-9
                                return (
                                  <td key={car.id}>
                                    <span className={`matrix-cell__val compare-m-score${isBest ? " is-best" : ""}`} data-g={rows[index]?.evidence ?? undefined}>
                                      {score.toFixed(1)}
                                    </span>
                                    <span className={`matrix-cell__bar${isBest ? " is-best" : ""}`}>
                                      <span style={{ width: `${(score / 5) * 100}%` }} />
                                    </span>
                                  </td>
                                )
                              })}
                            </tr>
                          )
                        })}
                      </tbody>
                    )
                  })}
                </table>
              </div>
            </div>
          </section>
        </>
      )}
    </div>
  )
}

function CompareItemGroup({
  dim,
  itemData,
}: {
  dim: (typeof DIM_ORDER)[number]
  itemData: { car: Car; breakdown: ReturnType<typeof breakdownForCar> }[]
}) {
  const items = ITEMS_BY_DIM.get(dim) ?? []
  return (
    <>
      <tr className="item-row--group">
        <th colSpan={itemData.length + 1} scope="colgroup">{dim} · {DIM_NAMES[dim]}（{items.length} 项）</th>
      </tr>
      {items.map((item) => {
        const rows = itemData.map(({ breakdown }) =>
          breakdown.source === "evidence" ? breakdown.rows.find((row) => row.id === item.id) : undefined
        )
        const scores = rows.map((row) => row?.score ?? null)
        const max = Math.max(...scores.filter((value): value is number => value !== null), Number.NEGATIVE_INFINITY)
        return (
          <tr key={item.id}>
            <td>
              <span className="item-code">{item.id}</span>
              <strong className="item-name">{item.name}</strong>
            </td>
            {itemData.map(({ car }, index) => {
              const score = scores[index]
              if (score === null) return <td key={car.id}><span className="matrix-cell--none">—</span></td>
              const isBest = Number.isFinite(max) && Math.abs(score - max) < 1e-9
              const grade = evidenceMeta(rows[index]?.evidence)
              return (
                <td key={car.id}>
                  <div className="matrix-cell matrix-cell--score">
                    <span
                      className={`matrix-cell__val${isBest ? " is-best" : ""}`}
                      data-g={rows[index]?.evidence ?? undefined}
                      title={`${grade.label}：${grade.hint}`}
                    >
                      {score.toFixed(1)}
                    </span>
                    <span className={`matrix-cell__bar${isBest ? " is-best" : ""}`}>
                      <span style={{ width: `${(score / 5) * 100}%` }} />
                    </span>
                  </div>
                </td>
              )
            })}
          </tr>
        )
      })}
    </>
  )
}
