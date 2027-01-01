import { useEffect, useMemo, useState } from "react"
import { Link, useParams } from "react-router-dom"
import { AddToCompareButton } from "@/components/compare-dock"
import { VehicleSpecs } from "@/components/vehicle-specs"
import { energyOf } from "@/components/filter-bar"
import { CARS, findCarBySemanticPath } from "@/lib/data"
import { bandCode, bandStyle, gateInfo, shortCarName } from "@/lib/deck-view"
import { breakdownForCar } from "@/lib/car-items"
import { ITEM_DEFINITIONS } from "@/lib/item-definitions"
import { cleanDisplay, SERIES_BY_KEY, TRIM_BY_SLUG } from "@/lib/site-catalog"
import { DIM_NAMES, DIM_ORDER, DIM_SHORT_NAMES } from "@/lib/model"
import { SILHOUETTE_PATH, radarPoint, radarPolygon, silhouetteOf } from "@/lib/visuals"
import { useCompare } from "@/lib/use-compare"
import type { Car, DimId } from "@/lib/types"

function CarShape({ bodyType }: { bodyType?: string }) {
  return (
    <svg viewBox="0 0 100 44" aria-hidden="true" focusable="false">
      <path d={SILHOUETTE_PATH[silhouetteOf(bodyType)]} fill="currentColor" />
      <circle cx="27" cy="34" r="6" fill="var(--vm-cream)" stroke="currentColor" strokeWidth="2.5" />
      <circle cx="75" cy="34" r="6" fill="var(--vm-cream)" stroke="currentColor" strokeWidth="2.5" />
    </svg>
  )
}

const STALE_NOTE_RE = /[^。；]*(?:推荐席|历史席次|报告名次)[^。；]*[。；]?/g

function carNote(car: Car): string {
  const raw = cleanDisplay(car.note || "")
    .replace(STALE_NOTE_RE, "")
    .replace(/[△▲]/g, "")
    .replace(/\s+/g, " ")
    .trim()
  return raw || "—"
}

function publicDocLabel(doc: string): string {
  const label = doc.split(" · ").slice(1).join(" · ").replace(/（[^）]*）/g, "").trim()
  return label || "公开证据文档"
}

function effectiveKLike(car: Car): number {
  return typeof car.kEffective === "number" ? car.kEffective : car.k
}

function DeckRadar({ car, avg }: { car: Car; avg: Record<DimId, number> }) {
  const cx = 260
  const cy = 204
  const radius = 138
  const values = DIM_ORDER.map((dim) => Math.max(0, Math.min(1, car.dims[dim] / 5)))
  const avgValues = DIM_ORDER.map((dim) => Math.max(0, Math.min(1, avg[dim] / 5)))
  const rings = [1, 2, 3, 4, 5]
  return (
    <svg viewBox="0 0 520 410" role="img" aria-label={`${car.name} 七维得分图`}>
      {rings.map((ring) => (
        <polygon
          key={ring}
          points={radarPolygon(Array(7).fill(ring / 5), cx, cy, radius)}
          fill="none"
          stroke={ring === 5 ? "var(--vm-line-strong)" : "var(--vm-chart-grid)"}
          strokeWidth={ring === 5 ? 1.4 : 1}
        />
      ))}
      {DIM_ORDER.map((dim, index) => {
        const point = radarPoint(index, 7, 1, cx, cy, radius)
        const label = radarPoint(index, 7, 1.23, cx, cy, radius)
        return (
          <g key={dim}>
            <line x1={cx} y1={cy} x2={point.x} y2={point.y} stroke="var(--vm-chart-grid)" strokeWidth="1" />
            <text x={label.x} y={label.y + 4} textAnchor="middle" fontSize="12" fill="var(--vm-ink-3)">
              {DIM_SHORT_NAMES[dim]}
            </text>
          </g>
        )
      })}
      <polygon points={radarPolygon(avgValues, cx, cy, radius)} fill="none" stroke="var(--vm-ink-3)" strokeWidth="1.8" strokeDasharray="5 4" />
      <polygon points={radarPolygon(values, cx, cy, radius)} fill="var(--vm-cobalt)" fillOpacity="0.17" stroke="var(--vm-cobalt)" strokeWidth="2.4" />
      {values.map((value, index) => {
        const point = radarPoint(index, 7, value, cx, cy, radius)
        return <circle key={DIM_ORDER[index]} cx={point.x} cy={point.y} r="3.4" fill="var(--vm-cobalt)" />
      })}
    </svg>
  )
}

export default function CarDetailPage() {
  const { seriesSlug, trimSlug } = useParams<{ seriesSlug: string; trimSlug: string }>()
  const car = findCarBySemanticPath(seriesSlug, trimSlug)
  const { count: compareCount } = useCompare()
  const [dimMode, setDimMode] = useState<"radar" | "bars">("radar")
  const [isMobile, setIsMobile] = useState(false)
  const [evidenceReady, setEvidenceReady] = useState(false)
  useEffect(() => {
    const media = window.matchMedia("(max-width: 720px)")
    const sync = () => setIsMobile(media.matches)
    sync()
    media.addEventListener("change", sync)
    return () => media.removeEventListener("change", sync)
  }, [])
  useEffect(() => setEvidenceReady(true), [])

  const averageDims = useMemo(() => {
    if (!car) return Object.fromEntries(DIM_ORDER.map((dim) => [dim, 0])) as Record<DimId, number>
    const peers = CARS.filter((peer) => peer.priceBandId === car.priceBandId)
    return Object.fromEntries(
      DIM_ORDER.map((dim) => [
        dim,
        peers.reduce((sum, peer) => sum + peer.dims[dim], 0) / Math.max(1, peers.length),
      ]),
    ) as Record<DimId, number>
  }, [car])

  if (!car) {
    return (
      <div className="container container--wide">
        <section className="panel table-empty" role="status">
          <strong>没找到这辆车</strong>
          <p>链接可能已失效，或这辆车没有进入本次发布结果。</p>
          <div className="row-actions">
            <Link className="btn btn--primary" to="/search">搜索车型</Link>
            <Link className="btn btn--ghost" to="/rankings">去市场对比</Link>
          </div>
        </section>
      </div>
    )
  }

  const trim = car.trimSlug ? TRIM_BY_SLUG.get(car.trimSlug) : undefined
  const series = car.series ? SERIES_BY_KEY.get(car.series) : undefined
  const gate = gateInfo(car.gateLabel)
  const energy = energyOf(car.id) ?? trim?.energy ?? "未披露"
  const brand = series?.brand ?? "品牌未标注"
  const breakdown = breakdownForCar(car)
  const hasItems = breakdown.source === "evidence"
  const peers = CARS.filter((peer) => peer.priceBandId === car.priceBandId)
  const avgEquivalent = peers.reduce((sum, peer) => sum + peer.equivalent, 0) / Math.max(1, peers.length)
  const eqDelta = ((car.equivalent - avgEquivalent) / Math.max(0.0001, avgEquivalent)) * 100

  return (
    <div className="container container--wide">
      <div className="page-head">
        <div className="page-head__row">
          <nav className="crumbs" aria-label="面包屑">
            <Link to="/">首页</Link><span className="crumbs__sep" aria-hidden="true">/</span>
            <Link to="/rankings">市场对比</Link><span className="crumbs__sep" aria-hidden="true">/</span>
            <span>{shortCarName(car.name)}</span>
          </nav>
          <div className="section__action">
            <Link className="btn btn--ghost btn--sm" to={`/rankings?price=${car.priceBandId}`}>返回本价位</Link>
          </div>
        </div>
      </div>

      <section className="detail-hero" style={bandStyle(car.priceBandId)} aria-labelledby="detail-title">
        <div className="detail-hero__band">
          <b>{bandCode(car.priceBandId)} / 05</b>
          <span className="dot" aria-hidden="true" />
          <span>{car.priceBand}</span>
          <span>{brand}</span>
          <span className={gate.badgeClass}>{gate.label}</span>
        </div>
        <div className="detail-hero__main">
          <div className="detail-hero__copy">
            <p className="kicker"><span className="kdots" aria-hidden="true"><i /><i /><i /><i /><i /></span>车型详情 · 本站榜单 #{car.rank}</p>
            <h1 className="detail-hero__title" id="detail-title">{shortCarName(car.name)}</h1>
            <div className="detail-hero__tags">
              <span className="chip">{energy}</span>
              <span className="chip">{car.priceBand}</span>
              <span className="chip">{car.rBand}</span>
              <span className="chip chip--soft">本站榜单名次 #{car.rank}</span>
            </div>
            <div className="detail-hero__actions">
              <AddToCompareButton carId={car.id} name={car.name} className="btn--primary btn--lg" />
              <Link
                className="btn btn--ghost btn--lg"
                to="/compare"
                aria-disabled={!compareCount}
                onClick={(event) => {
                  if (!compareCount) event.preventDefault()
                }}
              >
                去对比
              </Link>
            </div>
            <div className="detail-hero__car"><CarShape bodyType={car.bodyType} /></div>
          </div>
          <div className="detail-hero__metrics">
            <div className="detail-metric">
              <div className="detail-metric__label">官方指导价</div>
              <div className="detail-metric__value">{car.p0.toFixed(2)}<span className="detail-metric__unit"> 万元</span></div>
              <div className="detail-metric__note">{car.priceBand} · 发布快照指导价</div>
            </div>
            <div className="detail-metric">
              <div className="detail-metric__label">配置当量</div>
              <div className="detail-metric__value detail-metric__value--sm">{car.equivalent.toFixed(2)} 万</div>
              <div className={`detail-metric__sub ${eqDelta >= 0 ? "detail-metric__sub--pos" : "detail-metric__sub--neg"}`}>
                比同价位均值 {eqDelta >= 0 ? "+" : ""}{eqDelta.toFixed(1)}%
              </div>
            </div>
            <div className="detail-metric">
              <div className="detail-metric__label">R 指数</div>
              <div className="detail-metric__value">{car.r.toFixed(2)}</div>
              <div className="detail-metric__note">{car.rBand} · K {effectiveKLike(car).toFixed(2)}</div>
            </div>
            <div className="detail-metric">
              <div className="detail-metric__label">同价位百分位</div>
              <div className="detail-metric__value">{Math.round(car.pct ?? 0)}<span className="detail-metric__unit">%</span></div>
              <div className="detail-metric__note">同价位 {car.bandN ?? "—"} 款内</div>
            </div>
          </div>
        </div>
      </section>

      <section className="detail-grid" aria-label="七维得分与同价位对比">
        <div className="panel">
          <div className="panel__head">
            <div>
              <h2 className="panel__title">七维得分，和同价位比</h2>
              <p className="panel__sub">0–5 分。实线是这辆车的七维得分，虚线是它所在价位档的平均值。</p>
            </div>
            <div className="segmented radar-toggle" role="group" aria-label="七维图类型">
              <button type="button" className="segmented__btn" aria-pressed={dimMode === "radar"} onClick={() => setDimMode("radar")}>雷达</button>
              <button type="button" className="segmented__btn" aria-pressed={dimMode === "bars"} onClick={() => setDimMode("bars")}>条形</button>
            </div>
          </div>
          <div className="panel__body">
            {dimMode === "radar" && !isMobile ? (
              <div className="radar-wrap"><DeckRadar car={car} avg={averageDims} /></div>
            ) : (
              <div className="category-summary">
                {DIM_ORDER.map((dim) => (
                  <div className="cat-card" key={dim}>
                    <div className="cat-card__name">{DIM_SHORT_NAMES[dim]}</div>
                    <div className="cat-card__value">{car.dims[dim].toFixed(2)}</div>
                    <div className="cat-card__bar"><span style={{ width: `${(car.dims[dim] / 5) * 100}%` }} /></div>
                    <div className="cat-card__sub">同价位 {averageDims[dim].toFixed(2)}</div>
                  </div>
                ))}
              </div>
            )}
            <div className="radar-mobile-bars">
              {DIM_ORDER.map((dim) => (
                <div key={dim}>
                  <div className="radar-mobile-row__top">
                    <span className="radar-mobile-row__name">{DIM_NAMES[dim]}</span>
                    <span className="radar-mobile-row__value">{car.dims[dim].toFixed(2)}</span>
                  </div>
                  <div className="radar-mobile-row__track">
                    <span style={{ width: `${(car.dims[dim] / 5) * 100}%` }} />
                    <i style={{ left: `${(averageDims[dim] / 5) * 100}%` }} aria-hidden="true" />
                  </div>
                  <p className="radar-mobile-row__meta">同价位平均 {averageDims[dim].toFixed(2)}</p>
                </div>
              ))}
            </div>
            <ul className="radar-legend">
              <li><i className="swatch" />本车七维</li>
              <li><i className="swatch swatch--hollow" />同价位平均</li>
            </ul>
            <p className="chart-note">七维得分按维度权重加权合成配置当量，七项权重见 <Link to="/method#weights">方法披露</Link>。</p>
          </div>
        </div>
      </section>

      <VehicleSpecs trimSlug={car.trimSlug} />

      <section className="section" aria-labelledby="items-title">
        <div className="section__head">
          <div>
            <p className="section__eyebrow section--cobalt">逐项打分</p>
            <h2 className="section__title" id="items-title">每一项给了几分，按公开口径拆开看。</h2>
            <p className="section__desc">30 项配置的 0–5 分、各项权重和公开说明；没有逐项证据的车型不会用比例折算补造。</p>
          </div>
        </div>
        {hasItems ? (
          <>
            {evidenceReady ? (
              <p className="chart-note ev-legend">
                证据等级只说明依据强弱、不改分数：<b>A 强</b>（官方配置表/工信部/权威实测）、<b>B 中</b>（单源或保守推定）、<b>△ 弱</b>（弱或未披露）·{" "}
                <Link to="/method#evidence">查看口径</Link>
              </p>
            ) : null}
            <div className="panel items-table-scroll">
              <div className="table-scroll">
                <table className="data-table item-table">
                  <thead>
                    <tr>
                      <th scope="col">维度 / 配置项</th>
                      <th scope="col" className="is-numeric">权重</th>
                      <th scope="col" className="is-numeric">0–5 分</th>
                      <th scope="col">得分条</th>
                      <th scope="col">这项看什么</th>
                    </tr>
                  </thead>
                  <tbody>
                    {DIM_ORDER.map((dim) => (
                      <ItemGroup key={dim} dim={dim} evidenceReady={evidenceReady} rows={breakdown.rows.filter((row) => row.dim === dim)} />
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
            <div className="items-mobile-list">
              {breakdown.rows.map((row) => (
                <article className="item-mobile-card" key={row.id}>
                  <div className="item-mobile-card__top">
                    <div>
                      <span className="item-code">{row.id} · {DIM_SHORT_NAMES[row.dim]}</span>
                      <h3 className="item-mobile-card__name">{row.name}</h3>
                    </div>
                    <div className="item-mobile-card__score">
                      <b data-g={evidenceReady ? row.evidence ?? undefined : undefined}>
                        {row.score.toFixed(1)}
                      </b>
                    </div>
                  </div>
                  <span className="item-mobile-card__bar"><span style={{ width: `${(row.score / 5) * 100}%` }} /></span>
                  <p className="item-mobile-card__meta">权重 {row.weight.toFixed(2)} · {rowBasisText(row, evidenceReady)}</p>
                </article>
              ))}
            </div>
          </>
        ) : (
          <div className="panel table-empty">
            <strong>这辆车没有逐项评分</strong>
            <p>当前发布结果只给出了七维总分，没有 30 项逐项证据。这里不按维度比例折算，也不把折算值伪装成逐项得分。</p>
          </div>
        )}
      </section>

      <section className="section" aria-labelledby="vehicle-note-title">
        <div className="panel">
          <div className="panel__head">
            <div>
              <h2 className="panel__title" id="vehicle-note-title">这辆车的数据备注</h2>
              <p className="panel__sub">只展示公开备注、证据文档与核对状态。</p>
            </div>
          </div>
          <div className="panel__body vehicle-note">
            <p><b>公开备注：</b>{carNote(car)}</p>
            <p>
              <b>智驾资料门槛：</b>{gate.label}{car.gateLabel ? `（发布标注 ${car.gateLabel}）` : "（发布结果未给出标注）"}
              {" · "}
              <Link to="/method#gate">只评价资料是否达到收录门槛，不代表安全或合规认证 · 查看口径</Link>
            </p>
            <p>
              <b>逐项依据来源：</b>
              {trim?.itemBasisSource === "car-items"
                ? "专项参数底稿"
                : trim?.itemBasisSource === "batch-yaml"
                  ? "批次参数卡"
                  : trim?.itemBasisSource === "autohome-params"
                    ? "汽车之家公开配置页（2027-01-01）"
                    : "未标注"}
            </p>
            <div>
              <b>公开证据文档：</b>
              {trim?.evidenceDocs?.length ? (
                <ul>
                  {trim.evidenceDocs.slice(0, 4).map((doc) => (
                    <li key={doc}>{publicDocLabel(doc)}</li>
                  ))}
                </ul>
              ) : <span className="muted">未收录公开证据文档</span>}
            </div>
          </div>
        </div>
      </section>
    </div>
  )
}

function ItemGroup({
  dim,
  rows,
  evidenceReady,
}: {
  dim: DimId
  rows: ReturnType<typeof breakdownForCar>["rows"]
  evidenceReady: boolean
}) {
  return (
    <>
      <tr className="item-row--group">
        <th colSpan={5} scope="colgroup">{dim} · {DIM_NAMES[dim]}（{rows.length} 项）</th>
      </tr>
      {rows.map((row) => {
        return (
          <tr key={row.id}>
            <td>
              <span className="item-code">{row.id}</span>
              <strong className="item-name">{row.name}</strong>
            </td>
            <td className="is-numeric">{row.weight.toFixed(2)}</td>
            <td className="is-numeric item-ev" data-g={evidenceReady ? row.evidence ?? undefined : undefined}>
              {row.score.toFixed(1)}
            </td>
            <td><span className="mini-bar"><span style={{ width: `${(row.score / 5) * 100}%` }} /></span></td>
            <td>{rowBasisText(row, evidenceReady)}</td>
          </tr>
        )
      })}
    </>
  )
}

function rowBasisText(row: ReturnType<typeof breakdownForCar>["rows"][number], withDefinitions: boolean): string {
  if (!withDefinitions) return "公开口径"
  if (row.basis && !row.basis.startsWith("依据见：")) return row.basis
  return ITEM_DEFINITIONS[row.id] ?? row.basis ?? "公开口径"
}
