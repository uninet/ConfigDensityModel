import { useId, useMemo, useRef, useState, type FormEvent, type KeyboardEvent } from "react"
import { Link, useNavigate } from "react-router-dom"
import { AddToCompareButton } from "@/components/compare-dock"
import { ANCHOR, CAR_COUNT, CARS, DIM_WEIGHTS, carDetailHref } from "@/lib/data"
import { bandCode, bandStyle, gateInfo, shortCarName } from "@/lib/deck-view"
import { DIM_NAMES, DIM_ORDER, DIM_SHORT_NAMES, PRICE_BUCKETS } from "@/lib/model"
import { carHaystack } from "@/lib/search"
import { SILHOUETTE_PATH, silhouetteOf } from "@/lib/visuals"
import type { Car } from "@/lib/types"

const TIERS = PRICE_BUCKETS.map((bucket) => {
  const cars = CARS.filter((car) => car.priceBandId === bucket.id).sort((a, b) => a.rank - b.rank)
  return {
    bucket,
    cars,
    top: cars[0],
    avgR: cars.length ? cars.reduce((sum, car) => sum + car.r, 0) / cars.length : 0,
  }
}).filter((tier) => tier.top)

const AVG_EQUIVALENT = CARS.reduce((sum, car) => sum + car.equivalent, 0) / Math.max(1, CARS.length)
const AVG_R = CARS.reduce((sum, car) => sum + car.r, 0) / Math.max(1, CARS.length)
const DEFAULT_ACTIVE = Math.max(0, TIERS.findIndex((tier) => tier.bucket.id === "10to15"))

function CarShape({ bodyType }: { bodyType?: string }) {
  return (
    <svg viewBox="0 0 100 44" aria-hidden="true" focusable="false">
      <path d={SILHOUETTE_PATH[silhouetteOf(bodyType)]} fill="currentColor" opacity="0.2" />
    </svg>
  )
}

function HeroSearch() {
  const navigate = useNavigate()
  const [query, setQuery] = useState("")
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const listId = useId()
  const needle = query.trim().toLowerCase()
  const matches = useMemo(() => {
    const pool = needle ? CARS.filter((car) => carHaystack(car).includes(needle)) : CARS
    return [...pool].sort((a, b) => a.rank - b.rank).slice(0, 6)
  }, [needle])

  function choose(car: Car) {
    setOpen(false)
    navigate(carDetailHref(car))
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (needle && matches[active]) choose(matches[active])
    else navigate(needle ? `/search?q=${encodeURIComponent(query.trim())}` : "/search")
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "ArrowDown" && matches.length) {
      event.preventDefault()
      setOpen(true)
      setActive((index) => (index + 1) % matches.length)
    } else if (event.key === "ArrowUp" && matches.length) {
      event.preventDefault()
      setOpen(true)
      setActive((index) => (index <= 0 ? matches.length - 1 : index - 1))
    } else if (event.key === "Enter" && open && matches[active]) {
      event.preventDefault()
      choose(matches[active])
    } else if (event.key === "Escape") {
      setOpen(false)
    }
  }

  return (
    <form className="pick" role="search" autoComplete="off" onSubmit={submit}>
      <div className="pick__box">
        <span className="pick__icon" aria-hidden="true">
          <svg width="18" height="18" viewBox="0 0 20 20" fill="none">
            <circle cx="8.5" cy="8.5" r="5.5" stroke="currentColor" strokeWidth="1.6" />
            <path d="m12.7 12.7 4 4" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
          </svg>
        </span>
        <input
          className="pick__input"
          id="pick-input"
          type="search"
          placeholder="搜品牌、车系或车型，例如 宋 Ultra"
          role="combobox"
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={open && matches[active] ? `${listId}-${active}` : undefined}
          aria-label="搜索车型"
          value={query}
          onChange={(event) => {
            setQuery(event.target.value)
            setOpen(true)
            setActive(0)
          }}
          onFocus={() => setOpen(true)}
          onKeyDown={onKeyDown}
        />
        <button className="pick__go" type="submit" aria-label="搜索">
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path d="M3 8h9M8.5 3.5 13 8l-4.5 4.5" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
      </div>
      {open ? (
        <div className="pick__panel" id={listId} role="listbox" aria-label="车型搜索建议">
          <p className="pick__hint">{needle ? (matches.length ? "匹配结果" : "没有匹配结果") : "全榜前 6 款 · 也可直接输入关键词"}</p>
          {matches.length ? (
            matches.map((car, index) => (
              <Link
                key={car.id}
                id={`${listId}-${index}`}
                className={`pick__opt${index === active ? " is-active" : ""}`}
                role="option"
                aria-selected={index === active}
                to={carDetailHref(car)}
                onMouseEnter={() => setActive(index)}
                onClick={() => setOpen(false)}
              >
                <span>
                  <strong>{shortCarName(car.name)}</strong>
                  <small>{car.priceBand} · {car.rBand}</small>
                </span>
                <span className="num">¥{car.p0.toFixed(2)} 万</span>
              </Link>
            ))
          ) : (
            <p className="pick__empty">没有匹配「{query.trim()}」。按 Enter 进入搜索页查看全部筛选。</p>
          )}
        </div>
      ) : null}
    </form>
  )
}

export default function OverviewPage() {
  const [activeIndex, setActiveIndex] = useState(DEFAULT_ACTIVE)
  const dragStart = useRef<{ x: number; y: number } | null>(null)
  const activeTier = TIERS[activeIndex] ?? TIERS[0]
  const leaderboard = activeTier.cars.slice(0, 6)

  function move(direction: 1 | -1) {
    setActiveIndex((index) => (index + direction + TIERS.length) % TIERS.length)
  }

  return (
    <>
      <section className="hero" aria-labelledby="hero-title">
        <div className="container hero__grid">
          <div className="hero__copy">
            <p className="kicker">
              <span className="kdots" aria-hidden="true"><i /><i /><i /><i /><i /></span>
              配置当量 · R 指数 · {TIERS.length} 个价格带
            </p>
            <h1 className="title" id="hero-title">
              五张色卡，<br />
              一档一张<span className="paint-pill">头名</span>。
            </h1>
            <p className="lede">
              每个价格带翻出一张牌：按发布结果里的 <b>R 指数与本站榜单名次</b>展示该档头名。牌面写着配置当量、官方指导价、同价位百分位和七维得分。
              <span className="lede__more"> 点后面的牌翻到前面，或直接拖动色卡。</span>
            </p>
            <HeroSearch />
            <div className="facts" aria-label="快照数据概览">
              <span className="fact"><i style={{ background: "var(--vm-cobalt)" }} aria-hidden="true" /><b className="num">{CAR_COUNT}</b> 款车型</span>
              <span className="fact"><i style={{ background: "var(--vm-forest)" }} aria-hidden="true" />平均当量 <b className="num">{AVG_EQUIVALENT.toFixed(2)} 万</b></span>
              <span className="fact"><i style={{ background: "var(--vm-coral)" }} aria-hidden="true" />平均 R <b className="num">{AVG_R.toFixed(2)}</b></span>
            </div>
          </div>

          <div className="deck-wrap">
            <div
              className="deck-stage"
              role="group"
              aria-label={`${TIERS.length} 个价格带的车漆色卡叠牌`}
              onPointerDown={(event) => {
                if ((event.target as HTMLElement).closest("a,button")) return
                dragStart.current = { x: event.clientX, y: event.clientY }
              }}
              onPointerUp={(event) => {
                const start = dragStart.current
                dragStart.current = null
                if (!start) return
                const dx = event.clientX - start.x
                const dy = event.clientY - start.y
                if (Math.abs(dx) > 48 && Math.abs(dx) > Math.abs(dy)) move(dx < 0 ? 1 : -1)
              }}
              onPointerCancel={() => {
                dragStart.current = null
              }}
            >
              {TIERS.map((tier, index) => {
                const car = tier.top
                const rel = (index - activeIndex + TIERS.length) % TIERS.length
                const gate = gateInfo(car.gateLabel)
                const isFront = rel === 0
                return (
                  <article
                    key={tier.bucket.id}
                    className={`pcard${isFront ? " is-front" : ""}`}
                    data-rel={rel}
                    style={bandStyle(tier.bucket.id)}
                    aria-label={`${tier.bucket.label}头名 ${car.name}`}
                    onClick={() => {
                      if (!isFront) setActiveIndex(index)
                    }}
                  >
                    <div className="pcard__in">
                      <div className="pcard__gloss" aria-hidden="true" />
                      <div className="pcard__top">
                        <span className="pcard__tier">{bandCode(tier.bucket.id)} / 0{TIERS.length}</span>
                        <span className="mono">{String(index + 1).padStart(2, "0")}</span>
                      </div>
                      <div className="pcard__car">
                        <div>
                          <strong>{shortCarName(car.name)}</strong>
                          <span className="pcard__sub">
                            <span>{tier.bucket.label} · {tier.cars.length} 款</span>
                            <span className="pcard__rank" title="本站榜单名次，按 R 指数降序生成">本站榜单 #{car.rank}</span>
                          </span>
                        </div>
                        <CarShape bodyType={car.bodyType} />
                      </div>
                      <div className="pcard__spacer" />
                      <div className="pcard__cap">配置当量</div>
                      <div className="pcard__eqv num">{car.equivalent.toFixed(2)}<small>万</small></div>
                      <div className="pcard__price">
                        <span>¥{car.p0.toFixed(2)} 万</span>
                        <span>R {car.r.toFixed(2)}</span>
                      </div>
                      <div className="pcard__dims" aria-label="七维得分">
                        {DIM_ORDER.map((dim) => (
                          <span className="dcol" key={dim} title={`${DIM_NAMES[dim]} ${car.dims[dim].toFixed(2)}`}>
                            <i style={{ height: `${Math.max(6, (car.dims[dim] / 5) * 100)}%` }} />
                            <b>{DIM_SHORT_NAMES[dim].slice(0, 1)}</b>
                          </span>
                        ))}
                      </div>
                      <div className="pcard__foot">
                        <span className="pcard__gate"><i aria-hidden="true" />{gate.label}</span>
                        <span className="num">同价位 {Math.round(car.pct ?? 0)}%</span>
                      </div>
                      <div className="pcard__actions">
                        {isFront ? (
                          <Link className="pcard__link" to={carDetailHref(car)} onClick={(event) => event.stopPropagation()}>
                            看这款
                          </Link>
                        ) : (
                          <button
                            className="pcard__flip"
                            type="button"
                            onClick={(event) => {
                              event.stopPropagation()
                              setActiveIndex(index)
                            }}
                          >
                            翻到前面 ↻
                          </button>
                        )}
                      </div>
                    </div>
                  </article>
                )
              })}
            </div>
            <div className="deck-meta">
              <p className="deck-hint">拖动最前面的色卡 · 或点后面的牌翻到前面</p>
              <div className="deck-tabs" role="group" aria-label="选择价格带色卡">
                {TIERS.map((tier, index) => (
                  <button
                    key={tier.bucket.id}
                    className="dtab"
                    type="button"
                    style={bandStyle(tier.bucket.id)}
                    aria-pressed={index === activeIndex}
                    onClick={() => setActiveIndex(index)}
                  >
                    <i aria-hidden="true" />
                    <span>{tier.bucket.label}</span>
                    <span className="mono">{bandCode(tier.bucket.id)}</span>
                  </button>
                ))}
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="rank-sec rank-stage" aria-labelledby="rank-title">
        <div className="container">
          <div className="rank-head">
            <div>
              <p className="kicker">翻开之后</p>
              <h2 id="rank-title">{activeTier.bucket.label}，按本站榜单名次看前 6。</h2>
              <p className="rank-desc">
                名次只读发布结果的 rank，按 R 指数降序生成（同值按 id 稳定破平局），不是厂商或第三方排名。同价位百分位只用于展示，不会反过来重排榜单。
              </p>
            </div>
            <div className="rank-head__meta">
              <span className="rank-badge" style={bandStyle(activeTier.bucket.id)}>
                <i aria-hidden="true" />
                <span aria-live="polite" aria-atomic="true">
                  {activeTier.bucket.label} · {activeTier.cars.length} 款 · 前 6 名
                </span>
              </span>
              <Link className="rank-all" to={`/rankings?price=${activeTier.bucket.id}`}>查看全部 →</Link>
            </div>
          </div>
          <div className="rank-list" style={bandStyle(activeTier.bucket.id)}>
            {leaderboard.map((car, index) => (
              <article className="rank-row" key={car.id}>
                <span className={`rr-no num${index === 0 ? " rr-no--top" : ""}`}>{String(index + 1).padStart(2, "0")}</span>
                <div className="rr-car">
                  <Link to={carDetailHref(car)}>{shortCarName(car.name)}</Link>
                  <small>{car.priceBand} · 本站榜单 #{car.rank} · {car.rBand}</small>
                </div>
                <div className="rr-stats">
                  <span className="rr-cell"><span>配置当量</span><strong className="num">{car.equivalent.toFixed(2)} 万</strong></span>
                  <span className="rr-cell"><span>指导价</span><strong className="num">¥{car.p0.toFixed(2)} 万</strong></span>
                  <span className="rr-cell"><span>同价位</span><strong className="num"><em>{Math.round(car.pct ?? 0)}%</em></strong></span>
                  <span className="rr-cell"><span>R 指数</span><strong className="num">{car.r.toFixed(2)}</strong></span>
                </div>
                <div className="rr-act">
                  <AddToCompareButton carId={car.id} name={car.name} className="rr-btn" />
                  <Link className="rr-detail" to={carDetailHref(car)}>详情</Link>
                </div>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section className="how" aria-labelledby="how-title">
        <div className="container how__grid">
          <div className="how__copy">
            <p className="kicker kicker--cream">颜色是怎么调的</p>
            <h2 id="how-title">分数不是拍脑袋，是三段可复核的计算。</h2>
            <p>
              30 项配置先按公开权重组装成配置当量，再除以官方指导价得到密度，乘 K 修正后与 {ANCHOR} 的市场锚点比较。R 指数只描述每万元配置量，不代表整车质量。
            </p>
            <div className="formula" aria-label="配置密度三条公式">
              <span><b>E</b> = Σ(维度分 × 权重)</span>
              <span><b>d</b> = E ÷ P₀ × K</span>
              <span><b>R</b> = d ÷ {ANCHOR}</span>
            </div>
            <Link className="how-link" to="/method">看完整公式、权重和边界 →</Link>
          </div>
          <ul className="weights" aria-label="七维权重">
            {DIM_ORDER.map((dim) => {
              const weight = DIM_WEIGHTS[dim]
              return (
                <li key={dim}>
                  <div className="w__row">
                    <span className="w__id">{dim}</span>
                    <span className="w__name">{DIM_NAMES[dim]}</span>
                    <span className="w__pct">{weight}%</span>
                  </div>
                  <div className="w__bar"><i style={{ width: `${Math.min(100, weight * 4)}%` }} /></div>
                </li>
              )
            })}
          </ul>
        </div>
      </section>
    </>
  )
}
