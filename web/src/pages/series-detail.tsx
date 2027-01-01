import { Link, useNavigate, useParams } from "react-router-dom"
import { DivergingBar, type DivergingBarDatum } from "@/components/diverging-bar"
import { showToast } from "@/components/toast"
import { addCar as globalAddCar } from "@/lib/use-compare"
import NotFoundPage from "@/pages/not-found"
import {
  SERIES_BY_BRAND,
  SERIES_BY_KEY,
  SERIES_BY_SLUG,
  seriesHref,
  trimsForSeries,
  type SiteTrim,
} from "@/lib/site-catalog"
import { CARS, DATA_SNAPSHOT_DATE, MODEL_VERSION, WEIGHT_ITEMS } from "@/lib/data"
import { bucketOf, effectiveDensity, effectiveK, formatDelta, kIgnored, lacksItems, peerDelta } from "@/lib/peer"
import { specForTrim } from "@/lib/car-spec"
import type { Car } from "@/lib/types"

const CAR_BY_SLUG = new Map<string, Car>(
  CARS.filter((c) => c.trimSlug).map((c) => [c.trimSlug as string, c]),
)

/* ── 原型 05-series-detail.html 的可见事实（CF-08）─────────────────────────
 * 与车型详情同口径：只搬结构与口径，数值全从 app 数据派生；样式用 CSS 变量
 * 内联，切主题即变色（页面级 class 只在原型 site.css，本任务写域不含 CSS）。
 */

const STAT_CELL: React.CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: 2,
  padding: "14px 18px",
  borderRight: "1px solid var(--color-line)",
}
const STAT_B: React.CSSProperties = {
  fontFamily: "var(--serif)",
  fontWeight: 500,
  fontSize: "clamp(1.3rem,2vw,1.75rem)",
  lineHeight: 1.2,
  fontVariantNumeric: "tabular-nums",
  color: "var(--color-cream)",
}
const STAT_SPAN: React.CSSProperties = {
  fontSize: "var(--text-xs)",
  color: "var(--color-muted)",
}
const CLICK_ROW: React.CSSProperties = { cursor: "pointer" }
const BUTTON_TAG: React.CSSProperties = {
  cursor: "pointer",
  border: 0,
  background: "var(--gold-soft)",
  color: "var(--gold)",
  borderRadius: "var(--radius-sm)",
  padding: "4px 10px",
  fontSize: "var(--text-xs)",
}

/** 四数 statbar：在榜版本数 / 价格区间 / 最值版本 / 最高 R。 */
function SeriesStatbar({
  count,
  lo,
  hi,
  best,
  topR,
}: {
  count: number
  lo: number
  hi: number
  best: string
  topR: number
}) {
  return (
    <div
      className="statbar"
      data-statbar="series"
      style={{
        display: "grid",
        gridTemplateColumns: "repeat(4,minmax(0,1fr))",
        marginTop: "var(--space-6)",
        background: "var(--color-surface)",
        border: "1px solid var(--color-line)",
        borderRadius: "var(--radius-card)",
        overflow: "hidden",
      }}
    >
      <div style={STAT_CELL}>
        <b style={STAT_B}>{count} 款</b>
        <span style={STAT_SPAN}>在榜版本</span>
      </div>
      <div style={STAT_CELL}>
        <b style={STAT_B}>
          {lo.toFixed(2)}–{hi.toFixed(2)} 万
        </b>
        <span style={STAT_SPAN}>指导价区间</span>
      </div>
      <div style={STAT_CELL}>
        <b style={{ ...STAT_B, fontSize: "clamp(1rem,1.6vw,1.3rem)" }}>{best}</b>
        <span style={STAT_SPAN}>最值版本（比同价位）</span>
      </div>
      <div style={{ ...STAT_CELL, borderRight: 0 }}>
        <b style={STAT_B}>{topR.toFixed(2)}</b>
        <span style={STAT_SPAN}>最高 R 指数</span>
      </div>
    </div>
  )
}

/**
 * 车系对照：同一车系所有在售版本放一张表，回答「同一个车，哪个版本最值」。
 *
 * 这一页存在的理由是「选版本」而不是「选车」：同车系里选错版本能差出二十几个点，
 * 比跨车系比较的差距还大。所以表格按 R 指数降序（版本内可比），
 * 「比同价位」那列才是跨车系才用的口径。
 */
export default function SeriesDetailPage() {
  const { key = "" } = useParams()
  const navigate = useNavigate()
  const series = SERIES_BY_SLUG.get(key) ?? SERIES_BY_KEY.get(key)
  if (!series) return <NotFoundPage />

  const trims = trimsForSeries(series.key)
  const rows = trims
    .map((t) => ({ trim: t, car: t.slug ? CAR_BY_SLUG.get(t.slug) : undefined }))
    .filter((r): r is { trim: SiteTrim; car: Car } => Boolean(r.car))
    .sort((a, b) => b.car.r - a.car.r)
  if (!rows.length) return <NotFoundPage />

  const prices = rows.map((r) => r.car.p0)
  const lo = Math.min(...prices)
  const hi = Math.max(...prices)
  const best = rows.reduce((a, b) => (peerDelta(b.car) > peerDelta(a.car) ? b : a))
  const worst = rows.reduce((a, b) => (peerDelta(b.car) < peerDelta(a.car) ? b : a))
  const spread = (peerDelta(best.car) - peerDelta(worst.car)) * 100

  const ranges = Array.from(
    new Set(rows.map((r) => specForTrim(r.trim.slug)?.range).filter((v): v is number => Boolean(v))),
  ).sort((a, b) => a - b)

  const kIgnoredRows = rows.filter((r) => kIgnored(r.car))
  const lackingRows = rows.filter((r) => lacksItems(r.car))

  const siblings =
    SERIES_BY_BRAND.get(series.brand)
      ?.filter((item) => item.key !== series.key)
      .map((item) => {
        const itemTrims = trimsForSeries(item.key)
          .map((t) => (t.slug ? CAR_BY_SLUG.get(t.slug) : undefined))
          .filter((c): c is Car => Boolean(c))
        const itemBest = itemTrims.length
          ? itemTrims.reduce((a, b) => (peerDelta(b) > peerDelta(a) ? b : a))
          : undefined
        return { series: item, best: itemBest, lo: Math.min(...itemTrims.map((t) => t.p0)), hi: Math.max(...itemTrims.map((t) => t.p0)) }
      })
      .filter((item) => item.best)
      .sort((a, b) => peerDelta(b.best as Car) - peerDelta(a.best as Car))
      .slice(0, 4) ?? []

  return (
    <div className="wrap">
      <nav className="crumbs" aria-label="面包屑">
        <Link to="/">总览</Link>
        <span aria-hidden="true">/</span>
        <Link to="/series">车系目录</Link>
        <span aria-hidden="true">/</span>
        <span aria-current="page">{series.name}</span>
      </nav>

      <div className="row-actions" style={{ marginTop: "var(--space-4)" }}>
        <Link className="btn btn-ghost btn-sm" to="/series">
          ← 返回车系索引
        </Link>
      </div>

      <section className="detail-head" aria-labelledby="series-name">
        <div className="detail-title">
          <p className="kicker">
            {series.brand} · {series.energy} · {rows.length} 个版本 · 模型 {MODEL_VERSION} · 数据日期 {DATA_SNAPSHOT_DATE}
          </p>
          <h1 id="series-name">{series.name}</h1>
          <p className="detail-sub">
            {lo.toFixed(2)} – {hi.toFixed(2)} 万
            {ranges.length > 1 ? ` · 续航 ${ranges.join(" / ")} km 两档` : ranges.length === 1 ? ` · 续航 ${ranges[0]} km` : ""}
            {" · 同车系最值 "}
            <b>{best.car.name}</b>（{formatDelta(peerDelta(best.car))}）
          </p>
        </div>
        <div className="verdict">
          <p className="verdict-label">全系最高与最低相差</p>
          <p className="verdict-num">
            {Math.round(spread)}
            <span style={{ fontSize: "0.4em" }}>pt</span>
          </p>
          <p className="verdict-note">
            最值 {formatDelta(peerDelta(best.car))} · 最差 {formatDelta(peerDelta(worst.car))}
          </p>
        </div>
      </section>

      <SeriesStatbar
        count={rows.length}
        lo={lo}
        hi={hi}
        best={best.car.name.replace(/\s.*$/, "")}
        topR={Math.max(...rows.map((r) => r.car.r))}
      />

      <section className="section" aria-labelledby="ver-heading">
        <div className="section-head">
          <h2 id="ver-heading">{rows.length} 个版本放在一起看</h2>
          <p className="aside">
            同一车系内贵的不一定更值。看「比同价位」这列，不要用 R 指数跨版本比。
          </p>
        </div>
        <div className="table-wrap">
          <table className="prose-table ver-table">
            <caption>
              按 R 指数降序。K 是口碑与兑现修正系数，1.00 表示无修正；「无条款」表示该修正没有规则依据，本页按 1.00 计算并标注。
            </caption>
            <thead>
              <tr>
                <th scope="col" style={{ width: 60 }}>
                  <span className="sr-only">最值</span>
                </th>
                <th scope="col">版本</th>
                <th scope="col" className="num">
                  指导价（万）
                </th>
                <th scope="col" className="num">
                  续航
                </th>
                <th scope="col" className="num">
                  电池
                </th>
                <th scope="col" className="num">
                  密度
                </th>
                <th scope="col" className="num">
                  比同价位
                </th>
                <th scope="col" className="num">
                  R 指数
                </th>
                <th scope="col" className="num">
                  K
                </th>
                <th scope="col" className="num">
                  逐项
                </th>
                <th scope="col" style={{ width: 96 }} aria-label="操作" />
              </tr>
            </thead>
            <tbody>
              {rows.map(({ trim, car }) => {
                const spec = specForTrim(trim.slug)
                const k = effectiveK(car)
                const ignored = kIgnored(car)
                const delta = peerDelta(car)
                const isBest = car.id === best.car.id
                const href = car.detailPath ?? `/cars/${trim.seriesSlug}/${trim.slug}`
                return (
                  <tr
                    key={trim.slug}
                    data-href={href}
                    tabIndex={0}
                    role="link"
                    aria-label={`查看 ${car.name} 详情`}
                    style={{
                      ...CLICK_ROW,
                      background: isBest ? "var(--gold-soft)" : undefined,
                    }}
                    onClick={(e) => {
                      if ((e.target as HTMLElement).closest("a,button")) return
                      navigate(href)
                    }}
                    onKeyDown={(e) => {
                      if (e.key !== "Enter" && e.key !== " ") return
                      if ((e.target as HTMLElement).closest("a,button")) return
                      e.preventDefault()
                      navigate(href)
                    }}
                  >
                    <td className={isBest ? "rank-medal" : undefined} style={isBest ? { color: "var(--gold)" } : undefined}>
                      {isBest ? "★" : ""}
                    </td>
                    <th scope="row">
                      <Link className="link-inline" to={href}>
                        {car.name}
                      </Link>
                      {trim.isNew ? <span className="tag-new">新增</span> : null}
                      <Link
                        className="link-inline vehicle-spec-link"
                        to={`${href}#vehicle-specs`}
                        aria-label={`查看 ${car.name} 的车辆参数`}
                      >
                        参数
                      </Link>
                    </th>
                    <td className="num">{car.p0.toFixed(2)}</td>
                    <td className="num">{spec?.range ? `${spec.range}km` : "—"}</td>
                    <td className="num">{spec?.batteryKwh ? `${spec.batteryKwh}kWh` : "—"}</td>
                    <td className="num">{effectiveDensity(car).toFixed(3)}</td>
                    <td className={`num series-delta${delta < 0 ? " is-neg" : ""}`}>
                      {formatDelta(delta)}
                    </td>
                    <td className="num">{car.r.toFixed(2)}</td>
                    <td className="num">
                      {ignored ? (
                        <>
                          {car.k.toFixed(2)} <span className="k-src k-warn">按 1.00 计</span>
                        </>
                      ) : (
                        k.toFixed(2)
                      )}
                    </td>
                    <td className="num">
                      {lacksItems(car) ? (
                        <>
                          —<span className="k-warn">△</span>
                        </>
                      ) : (
                        WEIGHT_ITEMS.length
                      )}
                    </td>
                    <td>
                      <button
                        type="button"
                        data-compare={car.id}
                        style={BUTTON_TAG}
                        onClick={() => {
                          const result = globalAddCar(car.id)
                          if (result === "duplicate") showToast("已在对比中")
                          else if (result === "full") showToast("最多对比 4 台")
                          else if (result === "added") showToast("已加入对比")
                        }}
                      >
                        加对比
                      </button>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
        <p className="chart-caption-note">
          同一个车系里，<b>{best.car.name}</b> 是性价比最高的一版；<b>{worst.car.name}</b> 最不划算， 两者相差{" "}
          <b>{Math.round(spread)} 个百分点</b>
          {worst.car.p0 > best.car.p0
            ? `。最贵的版本比最值的版本还多花 ${(worst.car.p0 - best.car.p0).toFixed(2)} 万，配置却没跟上。`
            : "。同样的车，选错版本相当于白花了钱。"}
        </p>
      </section>

      <section
        className="section"
        aria-labelledby="ser-chart-heading"
        style={{
          background: "var(--color-surface)",
          border: "1px solid var(--color-line)",
          borderRadius: "var(--radius-card)",
          padding: 20,
          marginTop: "var(--space-6)",
        }}
      >
        <div className="section-head" style={{ margin: 0 }}>
          <div>
            <p className="kicker">PRICE vs VALUE</p>
            <h2 id="ser-chart-heading" style={{ fontSize: "var(--text-h3)" }}>
              价格与「比同价位」
            </h2>
          </div>
        </div>
        <DivergingBar
          data={
            rows.map(
              ({ car }): DivergingBarDatum => ({
                id: car.id,
                name: car.name.replace(/\s.*$/, ""),
                price: car.p0,
                deltaPct: peerDelta(car) * 100,
                estimated: lacksItems(car) || kIgnored(car),
              }),
            )
          }
          label={`${series.name} 各版本价格与比同价位对照图`}
        />
        <p className="chart-caption-note" style={{ margin: 0 }}>
          金＝正 / 红＝负 / 虚线＝估算。横轴为车型，纵轴为比同价位残差百分比，量程固定 ±20%。
        </p>
      </section>

      {kIgnoredRows.length || lackingRows.length ? (
        <section className="section" aria-labelledby="gap-heading">
          <div className="section-head">
            <h2 id="gap-heading">两处要标出的数据问题</h2>
            <p className="aside">数据里的问题，不改数字，只标出来。</p>
          </div>
          <div className="basis-block">
            {kIgnoredRows.length ? (
              <p className="basis-lead">
                <b>
                  一、{kIgnoredRows.map((r) => r.car.name).join("、")} 的 K ={" "}
                  {kIgnoredRows[0].car.k.toFixed(2)} 没有规则依据。
                </b>
                这个值是上游数据直接给的，而全站 8 条修正条款里没有一条会加分。本页按 1.00 计算，
                所以它在全榜的名次不是原始数据里的名次。
              </p>
            ) : null}
            {lackingRows.length ? (
              <p className="basis-warn">
                <b>
                  二、{rows.length} 个版本里只有{" "}
                  {lackingRows.map((r) => r.car.name).join("、")} 缺逐项明细。
                </b>
                它的 30 项数据为空，得分按维度折算，标 △；其余 {rows.length - lackingRows.length}{" "}
                版有完整的 30 项。 缺数据的版本和满数据的版本放在一张表里比，要留出这个误差。
                <Link to="/method#limitations">逐项明细的覆盖率</Link>
              </p>
            ) : null}
          </div>
        </section>
      ) : null}

      {siblings.length ? (
        <section className="section" aria-labelledby="near-heading">
          <div className="section-head">
            <h2 id="near-heading">同价位里还有谁</h2>
            <p className="aside">{series.brand}自己的其他车系，和同档最接近的对手。</p>
          </div>
          <ul className="near-list">
            {siblings.map(({ series: item, best: itemBest }) => (
              <li key={item.key}>
                <Link className="near-row" to={seriesHref(item)}>
                  <span className="near-name">
                    {item.name}
                    <span className="near-meta">
                      {trimsForSeries(item.key).length} 个版本 · {bucketOf(itemBest as Car).label}
                    </span>
                  </span>
                  <span className="near-delta">{formatDelta(peerDelta(itemBest as Car))}</span>
                </Link>
              </li>
            ))}
          </ul>
          <div className="row-actions">
            <Link className="btn btn-secondary btn-sm" to={`/rankings?price=${bucketOf(best.car).id}`}>
              看{bucketOf(best.car).label}全部车型
            </Link>
            <Link className="btn btn-ghost btn-sm" to="/series">
              回车系目录
            </Link>
          </div>
        </section>
      ) : null}
    </div>
  )
}
