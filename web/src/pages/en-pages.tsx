import { useMemo, useState } from "react"
import { Link, useLocation, useParams } from "react-router-dom"
import releaseResults from "@/data/release.results.json"
import weightsJson from "@/data/weights.json"
import catalogJson from "@/data/site-catalog.json"
import paramsJson from "@/data/vehicle-params.json"
import { ANCHOR, CARS, MODEL_VERSION } from "@/lib/data"
import {
  buildEnCatalog,
  dimLabelEn,
  priceBandLabelEn,
  specGroupLabelEn,
  specLabelEn,
  specSubgroupLabelEn,
  specValueEn,
} from "@/lib/i18n"
import { VehicleSpecs, type FullSpecSheet, type SpecTranslator } from "@/components/vehicle-specs"
import type { DimId } from "@/lib/types"

type ReleaseRow = Parameters<typeof buildEnCatalog>[0][number] & {
  dims: Record<DimId, number>
  equivalent: number
  k: number
  pct: number
  vs_same_price: number
}

const ROWS = (releaseResults as unknown as { results: ReleaseRow[] }).results
const EN_CATALOG = buildEnCatalog(ROWS, (catalogJson as unknown as { trims: Parameters<typeof buildEnCatalog>[1] }).trims)
const EN_BY_PATH = new Map(EN_CATALOG.map((c) => [c.detailPathEn, c]))
const CARS_BY_ID = new Map(CARS.map((c) => [c.id, c]))
const PARAMS = paramsJson as unknown as { params: Record<string, FullSpecSheet> }
const DIM_WEIGHT = weightsJson.dimensions as Array<{ id: string; weight: number }>
const SPEC_TRANSLATOR: SpecTranslator = {
  groupLabel: specGroupLabelEn,
  subgroupLabel: specSubgroupLabelEn,
  itemLabel: specLabelEn,
  itemValue: specValueEn,
}

function Crumbs({ items }: { items: Array<{ label: string; to?: string }> }) {
  return (
    <nav className="crumbs" aria-label="Breadcrumb">
      {items.map((it, i) => (
        <span key={`${it.label}-${i}`}>
          {i > 0 ? <span className="crumbs__sep" aria-hidden="true" style={{ margin: "0 8px" }}>/</span> : null}
          {it.to ? <Link to={it.to}>{it.label}</Link> : <span>{it.label}</span>}
        </span>
      ))}
    </nav>
  )
}

export function EnOverviewPage() {
  const top = useMemo(() => [...EN_CATALOG].sort((a, b) => b.r - a.r).slice(0, 20), [])
  const leaders = useMemo(() => {
    const ids = ["lt10", "10to15", "15to20", "20to30", "gte30"]
    return ids
      .map((band) => {
        const inBand = EN_CATALOG.filter((c) => c.priceBandId === band).sort((a, b) => b.r - a.r)
        return inBand[0] ? { band, car: inBand[0], count: inBand.length } : null
      })
      .filter((x): x is NonNullable<typeof x> => x !== null)
  }, [])

  return (
    <div className="container container--wide">
      <div className="page-head">
        <Crumbs items={[{ label: "Home" }]} />
        <div className="page-hero">
          <div className="page-hero__copy">
            <p className="kicker">
              <span className="kdots" aria-hidden="true"><i /><i /><i /><i /><i /></span>
              Public specification density · {MODEL_VERSION}
            </p>
            <h1 className="page-title">
              What equipment does <span className="paint-pill">¥100,000</span> buy?
            </h1>
            <p className="page-lede">
              Valuemoto compares <strong>{EN_CATALOG.length} on-sale car versions in China</strong> by converting 30 equipment items across 7 dimensions into a value-equivalent score, then dividing by the official MSRP. Every score comes from the locked release file — nothing is re-computed in your browser.
            </p>
            <div className="detail-hero__actions">
              <Link className="btn btn--primary btn--lg" to="/en/rankings">Browse all rankings</Link>
              <Link className="btn btn--ghost btn--lg" to="/en/method">Read the methodology</Link>
            </div>
          </div>
          <div className="page-hero__art">
            <div className="formula-poster" aria-label="Core formulas">
              <span className="formula-poster__label">Four transparent steps</span>
              <span><b>E</b> = Σ(w<sub>d</sub> × S<sub>d</sub>) ÷ 100</span>
              <span>Density = E ÷ P₀ × K</span>
              <span>R = Density ÷ {ANCHOR}</span>
            </div>
          </div>
        </div>
      </div>

      <section className="section" aria-labelledby="en-band-leaders">
        <div className="section__head">
          <div>
            <p className="section__eyebrow section--cobalt">Price band leaders</p>
            <h2 className="section__title" id="en-band-leaders">Best R index in each price band</h2>
          </div>
          <Link className="btn btn--ghost btn--sm" to="/en/rankings">Full {EN_CATALOG.length}-model table →</Link>
        </div>
        <div className="panel">
          <div className="panel__body" style={{ overflowX: "auto" }}>
            <table className="data-table">
              <thead>
                <tr><th>Price band (MSRP)</th><th>Models</th><th>Leader</th><th>Energy</th><th>Price</th><th>R index</th><th>Value band</th></tr>
              </thead>
              <tbody>
                {leaders.map(({ band, car, count }) => (
                  <tr key={band}>
                    <td>{priceBandLabelEn(band)}</td>
                    <td>{count}</td>
                    <td><Link to={car.detailPathEn}>{car.nameEn}</Link></td>
                    <td>{car.energyEn}</td>
                    <td>{car.p0Text}</td>
                    <td><strong>{car.r.toFixed(3)}</strong></td>
                    <td>{car.rBandEn}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      <section className="section" aria-labelledby="en-top20">
        <div className="section__head">
          <div>
            <p className="section__eyebrow section--cobalt">Overall top 20 by R</p>
            <h2 className="section__title" id="en-top20">Highest R index across all prices</h2>
          </div>
        </div>
        <div className="panel">
          <div className="panel__body" style={{ overflowX: "auto" }}>
            <table className="data-table">
              <thead><tr><th>Rank</th><th>Model (English)</th><th>Chinese name</th><th>Price</th><th>Density</th><th>R</th><th>Value band</th></tr></thead>
              <tbody>
                {top.map((car) => (
                  <tr key={car.slug}>
                    <td>{car.rank}</td>
                    <td><Link to={car.detailPathEn}>{car.nameEn}</Link></td>
                    <td>{car.nameZh}</td>
                    <td>{car.p0Text}</td>
                    <td>{car.density.toFixed(4)}</td>
                    <td><strong>{car.r.toFixed(3)}</strong></td>
                    <td>{car.rBandEn}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>
    </div>
  )
}

export function EnRankingsPage() {
  const [query, setQuery] = useState("")
  const [band, setBand] = useState("all")
  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    return EN_CATALOG.filter((c) => {
      if (band !== "all" && c.priceBandId !== band) return false
      if (!q) return true
      return c.nameEn.toLowerCase().includes(q) || c.nameZh.toLowerCase().includes(q) || c.seriesEn.toLowerCase().includes(q)
    })
  }, [query, band])

  return (
    <div className="container container--wide">
      <div className="page-head">
        <Crumbs items={[{ label: "Home", to: "/en" }, { label: "Rankings" }]} />
        <div className="page-hero__copy">
          <h1 className="page-title">Car value rankings in China</h1>
          <p className="page-lede">
            {EN_CATALOG.length} published versions ranked by R index (adjusted configuration density ÷ {ANCHOR} market anchor). RMB prices are official MSRP in China, converted as 1 万元 = ¥10,000 CNY.
          </p>
        </div>
      </div>
      <div className="panel">
        <div className="panel__body">
          <div className="filter-bar" style={{ display: "flex", gap: 12, flexWrap: "wrap", marginBottom: 16 }}>
            <label className="field" style={{ flex: "1 1 260px" }}>
              <span className="kicker">Search English or Chinese name</span>
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="e.g. BYD Seal, Model 3, Xiaomi SU7"
                style={{ width: "100%", minHeight: 40 }}
              />
            </label>
            <label className="field">
              <span className="kicker">Price band</span>
              <select value={band} onChange={(e) => setBand(e.target.value)} style={{ minHeight: 40 }}>
                <option value="all">All five price bands</option>
                {["lt10", "10to15", "15to20", "20to30", "gte30"].map((id) => (
                  <option key={id} value={id}>{priceBandLabelEn(id)}</option>
                ))}
              </select>
            </label>
          </div>
          <p className="muted">Showing {filtered.length} of {EN_CATALOG.length} models</p>
          <div style={{ overflowX: "auto" }}>
            <table className="data-table">
              <thead>
                <tr><th>Rank</th><th>Model</th><th>Energy</th><th>Price (RMB)</th><th>Price band</th><th>Density</th><th>R</th><th>Band</th></tr>
              </thead>
              <tbody>
                {filtered.map((car) => (
                  <tr key={car.slug}>
                    <td>{car.rank}</td>
                    <td><Link to={car.detailPathEn}>{car.nameEn}</Link><div className="muted" style={{ fontSize: 12 }}>{car.nameZh}</div></td>
                    <td>{car.energyEn}</td>
                    <td>{car.p0Text}</td>
                    <td>{car.priceBandEn}</td>
                    <td>{car.density.toFixed(4)}</td>
                    <td><strong>{car.r.toFixed(3)}</strong></td>
                    <td>{car.rBandEn}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  )
}

export function EnCarDetailPage() {
  const params = useParams()
  return <EnCarDetailInner seriesSlug={params.seriesSlug} trimSlug={params.trimSlug} />
}

function EnCarDetailInner({ seriesSlug, trimSlug }: { seriesSlug?: string; trimSlug?: string }) {
  const enPath = `/en/cars/${seriesSlug}/${trimSlug}`
  const entry = EN_BY_PATH.get(enPath)
  const car = entry ? CARS_BY_ID.get(entry.id) : undefined
  if (!entry || !car) {
    return (
      <div className="container">
        <section className="panel" style={{ margin: "40px 0", padding: 32 }}>
          <h1>Vehicle not found</h1>
          <p className="page-lede">This vehicle does not exist in the current release.</p>
          <Link className="btn btn--primary" to="/en/rankings">Back to English rankings</Link>
        </section>
      </div>
    )
  }
  const row = ROWS.find((r) => r.id === entry.id)!
  const fullSheet = PARAMS.params[entry.slug]
  return (
    <div className="container container--wide">
      <div className="page-head">
        <Crumbs items={[{ label: "Home", to: "/en" }, { label: "Rankings", to: "/en/rankings" }, { label: entry.nameEn }]} />
      </div>
      <section className="detail-hero" aria-labelledby="en-detail-title">
        <div className="detail-hero__band">
          <b>{entry.energyEn}</b>
          <span className="dot" aria-hidden="true" />
          <span>{entry.priceBandEn}</span>
          <Link to={entry.detailPathZh}>中文版 →</Link>
        </div>
        <div className="detail-hero__main">
          <div className="detail-hero__copy">
            <p className="kicker">Model #{entry.rank} by R · {MODEL_VERSION}</p>
            <h1 className="detail-hero__title" id="en-detail-title">{entry.nameEn}</h1>
            <p className="muted">{entry.nameZh}</p>
            <div className="detail-hero__tags">
              <span className="chip">{entry.energyEn}</span>
              <span className="chip">{entry.rBandEn}</span>
              <span className="chip chip--soft">MSRP {entry.p0Text}</span>
            </div>
          </div>
          <div className="detail-hero__metrics">
            <div className="detail-metric">
              <div className="detail-metric__label">Official MSRP (RMB)</div>
              <div className="detail-metric__value">{entry.p0Text}</div>
              <div className="detail-metric__note">{entry.priceBandEn}</div>
            </div>
            <div className="detail-metric">
              <div className="detail-metric__label">Configuration equivalent</div>
              <div className="detail-metric__value detail-metric__value--sm">{(row.equivalent * 10000).toFixed(0)} CNY</div>
            </div>
            <div className="detail-metric">
              <div className="detail-metric__label">R index</div>
              <div className="detail-metric__value">{entry.r.toFixed(2)}</div>
              <div className="detail-metric__note">{entry.rBandEn}</div>
            </div>
            <div className="detail-metric">
              <div className="detail-metric__label">Price-band percentile</div>
              <div className="detail-metric__value">{Math.round(car.pct ?? 0)}%</div>
            </div>
          </div>
        </div>
      </section>

      <section className="panel" style={{ marginTop: 24 }} aria-labelledby="en-dims-title">
        <div className="panel__head">
          <div>
            <h2 className="panel__title" id="en-dims-title">Seven-dimension scores (0–5)</h2>
            <p className="panel__sub">Published scores for each dimension; weights are public and fixed.</p>
          </div>
        </div>
        <div className="panel__body" style={{ overflowX: "auto" }}>
          <table className="data-table">
            <thead><tr><th>Dimension</th><th>Score</th><th>Weight</th><th>Weighted share</th></tr></thead>
            <tbody>
              {DIM_WEIGHT.map((w) => {
                const score = row.dims[w.id as DimId] ?? 0
                return (
                  <tr key={w.id}>
                    <td>{dimLabelEn(w.id)}</td>
                    <td>{score.toFixed(2)}</td>
                    <td>{(w.weight / 100).toFixed(1)}%</td>
                    <td>{(score * w.weight / 100).toFixed(2)}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </section>

      <VehicleSpecs trimSlug={entry.slug} initialSheet={fullSheet} locale="en" translator={SPEC_TRANSLATOR} />
    </div>
  )
}

export function EnMethodPage() {
  return (
    <div className="container container--wide">
      <div className="page-head">
        <Crumbs items={[{ label: "Home", to: "/en" }, { label: "Methodology" }]} />
        <div className="page-hero__copy">
          <h1 className="page-title">How Valuemoto calculates value</h1>
          <p className="page-lede">
            This page explains the frozen {MODEL_VERSION} model in English. Scores are computed offline by the Python engine and read from the signed release artifact.
          </p>
        </div>
      </div>
      <div className="method-grid">
        <section className="panel">
          <div className="panel__head"><h2 className="panel__title">Formula chain</h2></div>
          <div className="panel__body">
            <ol className="step-list">
              <li className="step"><div><h3 className="step__title">1. Item scores (0–5) and dimension weights</h3><p className="step__desc">Thirty equipment items are scored 0–5. Models without item-level evidence are shown without fabricated item scores.</p></div></li>
              <li className="step"><div><h3 className="step__title">2. Equivalent score E</h3><code className="step__formula">E = Σ(w_d × S_d) ÷ 100</code><p className="step__desc">Dimension weights: {DIM_WEIGHT.map((w) => `${dimLabelEn(w.id)} ${(w.weight / 100).toFixed(1)}%`).join(" · ")}.</p></div></li>
              <li className="step"><div><h3 className="step__title">3. Adjusted density</h3><code className="step__formula">Density = E ÷ P₀ × K</code><p className="step__desc">P₀ is the official MSRP in 10,000 CNY (万元). K is a documented correction factor bound to active clauses.</p></div></li>
              <li className="step"><div><h3 className="step__title">4. R index and value bands</h3><code className="step__formula">R = Density ÷ {ANCHOR}</code><p className="step__desc">Best Value ≥ 1.25 · Excellent ≥ 1.10 · Fair ≥ 0.95 · Below Par ≥ 0.80 · Low Value &lt; 0.80.</p></div></li>
            </ol>
          </div>
        </section>
        <section className="panel">
          <div className="panel__head"><h2 className="panel__title">What this model does not measure</h2></div>
          <div className="panel__body">
            <ul className="step-list">
              <li className="step"><div><h3 className="step__title">Reliability, resale value and after-sales service</h3><p className="step__desc">Equipment content is only one part of car ownership quality.</p></div></li>
              <li className="step"><div><h3 className="step__title">Real transaction discounts</h3><p className="step__desc">MSRP and verified terminal discounts differ; check local dealer quotes before purchasing.</p></div></li>
              <li className="step"><div><h3 className="step__title">Data provenance</h3><p className="step__desc">The 30-item itemized scores come from public manufacturer specifications; full vehicle spec tables come from public Autohome configuration data and are single-source transcriptions.</p></div></li>
            </ul>
          </div>
        </section>
      </div>
    </div>
  )
}

export default function EnRoute({ pathOverride }: { pathOverride?: string }) {
  const { pathname } = useLocation()
  const p = (pathOverride ?? pathname).replace(/\/+$/, "") || "/"
  if (p === "/en/method") return <EnMethodPage />
  if (p === "/en/rankings") return <EnRankingsPage />
  if (p.startsWith("/en/cars/")) return <EnCarDetailByPath path={p} />
  return <EnOverviewPage />
}

function EnCarDetailByPath({ path }: { path: string }) {
  const parts = path.replace(/^\/en\/cars\//, "").split("/")
  return <EnCarDetailInner seriesSlug={parts[0]} trimSlug={parts[1]} />
}
