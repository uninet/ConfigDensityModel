import { useState } from "react"
import { Link } from "react-router-dom"
import { PeerScatter } from "@/components/peer-scatter"
import { SalesLeaderboard } from "@/components/sales-leaderboard"
import ElectricTypeGuide from "@/components/electric-type-guide"
import { BASELINE_VERSION, CARS, CAR_COUNT, carDetailHref, DATA_AS_OF, DATA_AS_OF_MONTH, DATA_SNAPSHOT_VERSION, DIMENSIONS, MODEL_VERSION } from "@/lib/data"
import { SITE_CATALOG } from "@/lib/site-catalog"
import { specForTrim } from "@/lib/car-spec"
import { DIM_NAMES, PRICE_BUCKETS } from "@/lib/model"
import { BandLegend, DimRadar } from "@/components/visuals"
import {
  BUCKET_BEST,
  BUCKET_COUNTS,
  TOP_SPREAD,
  BUCKET_TYPICAL_MEDIAN,
  effectiveDensity,
  formatDelta,
  ITEMS_COVERED,
  peerDelta,
} from "@/lib/peer"

/** 有结构化参数的款数。 */
const SPEC_COVERED = SITE_CATALOG.trims.filter((t) => Boolean(specForTrim(t.slug))).length

/**
 * 档内最优最高的是哪一档：从 BUCKET_BEST + peerDelta 现算，不写死结论。
 * 实测 20–30 万档档内最优 +13.1%，反而高于 30 万以上档的 +10.4%，
 * 所以旧文案「最贵的那档最值」是错的，改为按实测算出领先档位再落文案。
 */
const BEST_BUCKET = PRICE_BUCKETS.map((bucket) => {
  const best = BUCKET_BEST[bucket.id]
  return { bucket, delta: best ? peerDelta(best) : Number.NEGATIVE_INFINITY }
}).reduce((a, b) => (b.delta > a.delta ? b : a))

const BEST_BUCKET_NOTE = `${PRICE_BUCKETS.length} 个价位里，档内最优最高的是${
  BEST_BUCKET.bucket.label
}（${formatDelta(BEST_BUCKET.delta)}），不是最贵的那一档。${
  PRICE_BUCKETS[PRICE_BUCKETS.length - 1]?.label ?? "最贵一档"
}只有 ${BUCKET_COUNTS[PRICE_BUCKETS[PRICE_BUCKETS.length - 1]?.id ?? ""] ?? 0} 款，选的人少，被认真做过配置的也少。`

/** 每档前三：按「比同价位」偏差降序，名次平局用全榜 rank 破；数据全部来自 CARS。 */
const TOP3_BY_BUCKET = PRICE_BUCKETS.map((bucket) => ({
  bucket,
  cars: CARS.filter((c) => c.priceBandId === bucket.id)
    .sort((a, b) => peerDelta(b) - peerDelta(a) || a.rank - b.rank)
    .slice(0, 3),
}))

/** 首屏 kicker 对齐原型的月粒度口径（DATA_AS_OF 是日精度，用于正文"价格核对至"）。 */
const DATA_MONTH = DATA_AS_OF_MONTH

export default function OverviewPage() {
  const top = TOP_SPREAD
  const [activeBucketId, setActiveBucketId] = useState(PRICE_BUCKETS[1]?.id ?? "10to15")
  const activeBucket = PRICE_BUCKETS.find((b) => b.id === activeBucketId) ?? PRICE_BUCKETS[1]
  const feature = BUCKET_BEST[activeBucket.id] ?? BUCKET_BEST[BEST_BUCKET.bucket.id]
  if (!feature) throw new Error("BUCKET_BEST 缺少档内最优数据，无法渲染本档最优卡")

  return (
    <>
      {/* ── 电影感 hero：栏目名 → 大标题 → 预算 pills → 本档最优卡 ─────────
          通栏铺满：原型 index.html 的 .hero 在 .wrap 之外，光晕与网格铺满整屏宽度；
          套进 .wrap 后只剩中间 1168px 一块，光晕被裁成矩形，电影感全丢。 */}
      <section
        className="hero"
        aria-labelledby="headline"
        style={{ position: "relative", minHeight: 600, display: "flex", alignItems: "center", overflow: "hidden" }}
      >
        <div
          aria-hidden="true"
          style={{
            position: "absolute",
            inset: 0,
            pointerEvents: "none",
            background:
              "radial-gradient(60% 80% at 78% 30%, var(--hero-glow), transparent 60%), radial-gradient(50% 60% at 15% 80%, var(--hero-glow-2), transparent 60%)",
          }}
        />
        <div
          aria-hidden="true"
          style={{
            position: "absolute",
            inset: 0,
            pointerEvents: "none",
            backgroundImage:
              "linear-gradient(var(--hero-grid) 1px, transparent 1px), linear-gradient(90deg, var(--hero-grid) 1px, transparent 1px)",
            backgroundSize: "64px 64px",
          }}
        />
        <div
          className="hero-in"
          style={{
            position: "relative",
            zIndex: 2,
            width: "100%",
            display: "grid",
            gridTemplateColumns: "1.05fr .95fr",
            gap: 56,
            alignItems: "center",
            padding: "100px 0 70px",
          }}
        >
          <div>
            <p className="kicker">
              {CAR_COUNT} MODELS · {SITE_CATALOG.meta.seriesCount} SERIES · {DATA_MONTH}
            </p>
            <h1 className="headline" id="headline">
              把配置，
              <br />
              放回它<em>该在的价格</em>里。
            </h1>
            <p className="lede">
              一辆车值不值，不看配置单有多长，看同样的钱能换来多少真实的配置。三十项配置、七个维度，折成每万元当量，再和同价位一一对照。
            </p>
            <div style={{ marginTop: 24 }}>
              <p className="kicker kicker-muted">选择预算 — 揭示这一档最值的车</p>
              <div role="group" aria-label="预算区间" className="pills" style={{ marginTop: 14 }}>
                {PRICE_BUCKETS.map((bucket) => (
                  <button
                    key={bucket.id}
                    type="button"
                    className="pill"
                    aria-selected={activeBucket.id === bucket.id}
                    onClick={() => setActiveBucketId(bucket.id)}
                  >
                    {bucket.label}
                  </button>
                ))}
              </div>
            </div>
            <div className="row-actions" style={{ marginTop: 18 }}>
              <Link className="btn btn-ghost btn-sm" to="/rankings">
                看完整榜单 →
              </Link>
            </div>
          </div>

          <div className="feature" aria-live="polite">
            <span className="tag">BAND BEST · 本档最优</span>
            <h2>
              <Link to={carDetailHref(feature)} style={{ color: "inherit" }}>
                {feature.name}
              </Link>
            </h2>
            <p className="marque">
              {activeBucket.label} · 指导价 {feature.p0.toFixed(2)} 万 · 全榜第 {feature.rank} 名
            </p>
            <div className="verdict">
              <b>{formatDelta(peerDelta(feature))}</b>
              <span>比同价位典型水平</span>
            </div>
            <div className="meta">
              <div>
                <span>每万元当量</span>
                <b className="tabular">{effectiveDensity(feature).toFixed(3)}</b>
              </div>
              <div>
                <span>
                  R 指数 · <Link to="/method#r-index">了解算法</Link>
                </span>
                <b className="tabular">{feature.r.toFixed(2)}</b>
              </div>
              <div>
                <span>全榜名次</span>
                <b className="tabular">{feature.rank}</b>
              </div>
            </div>
            <p className="foot">
              折算车型逐项分数为估算；「比同价位典型水平」为 ±15% 价格带局部拟合残差换算，非绝对评价。
            </p>
          </div>
        </div>
      </section>

      {/* ── 四数 statbar：通栏数据带（原型 .statbar > .wrap.statbar-in）───────── */}
      <div className="statbar">
        <div className="wrap statbar-in">
          {[
            { n: CAR_COUNT, label: "在售车型" },
            { n: SITE_CATALOG.meta.seriesCount, label: "车系" },
            { n: DIMENSIONS.length, label: "评分维度" },
            { n: SITE_CATALOG.meta.itemCount, label: "项配置折算" },
          ].map((s) => (
            <div key={s.label} className="stat">
              <b className="tabular">{s.n}</b>
              <span>{s.label}</span>
            </div>
          ))}
        </div>
      </div>

      <div className="wrap">
      {/* ── §01 五档最优卡 ───────────────────────────────────────────────── */}
      <section className="section section-lead" id="bands" aria-labelledby="bucket-heading">
        <div className="section-head">
          <div>
            <p className="kicker">BAND LEADERS · 01</p>
            <h2 id="bucket-heading">五个价位，五台最值的车</h2>
          </div>
          <Link className="link" to="/rankings">查看完整榜单 →</Link>
        </div>
        <div className="cards">
          {PRICE_BUCKETS.map((bucket) => {
            const best = BUCKET_BEST[bucket.id]
            if (!best) return null
            const delta = peerDelta(best)
            return (
              <Link key={bucket.id} to={carDetailHref(best)} className="card">
                <div className="band">
                  {bucket.label}
                  <span>
                    {BUCKET_COUNTS[bucket.id]} 款 · 典型 {(BUCKET_TYPICAL_MEDIAN[bucket.id] ?? 0).toFixed(3)}
                  </span>
                </div>
                <h3>{best.name}</h3>
                <div className="price">
                  {best.p0.toFixed(2)} 万 · 密度 {effectiveDensity(best).toFixed(3)}
                </div>
                <div className="row">
                  <span className={delta < 0 ? "pct is-neg" : "pct"}>{formatDelta(delta)}</span>
                  <span className="d">vs 同价位</span>
                </div>
              </Link>
            )
          })}
        </div>
        <details className="chart-caption-note is-collapsible">
          <summary>为什么不是最贵的那档最值？</summary>
          <p>{BEST_BUCKET_NOTE}</p>
        </details>
      </section>

      {/* ── §02 散点图：了解算法锚点 ─────────────────────────────────────── */}
      <figure className="figure-block">
        <div className="figure-head">
          <h2 className="figure-title">贵不等于少：比同价位，谁多买到了配置</h2>
          <p className="figure-meta">
            n = {CAR_COUNT} · 纵轴＝比同价位偏差 · <Link to="/method#r-index">了解算法</Link>
          </p>
        </div>
        <div className="chart-shell">
          <PeerScatter />
        </div>
        <BandLegend
          bucketIds={PRICE_BUCKETS.map((b) => b.id)}
          labels={Object.fromEntries(PRICE_BUCKETS.map((b) => [b.id, b.label]))}
        />
      </figure>

      {/* ── 七维雷达 ─────────────────────────────────────────────────────── */}
      <figure className="figure-block">
        <div className="figure-head">
          <h2 className="figure-title">七维强弱，一眼看清</h2>
          <p className="figure-meta">同价位领先档 · 满分 5 分</p>
        </div>
        <div className="radar-wrap">
          <DimRadar dims={BUCKET_BEST[BEST_BUCKET.bucket.id]!.dims} names={DIM_NAMES} size={260} />
          <div className="radar-copy">
            <p>
              这是{BEST_BUCKET.bucket.label}档内最优——{BUCKET_BEST[BEST_BUCKET.bucket.id]!.name}
              的七维分布。越靠外，这项配置越强；精确到每一维的读数，见该车的车型页。
            </p>
          </div>
        </div>
      </figure>

      {/* ── §03 每档前三表格 ─────────────────────────────────────────────── */}
      <section className="section" aria-labelledby="top3-heading">
        <div className="section-head">
          <div>
            <p className="kicker">TOP 3 PER BAND · 03</p>
            <h2 id="top3-heading">跨五个价位，最值的前三</h2>
          </div>
          <Link className="link" to="/rankings">进入全榜 →</Link>
        </div>
        <div className="table-wrap">
          <table className="top3-tbl">
            <thead>
              <tr>
                <th scope="col">档内名次</th>
                <th scope="col">车型</th>
                <th scope="col" className="num">指导价</th>
                <th scope="col" className="num">密度</th>
                <th scope="col" className="num">比同价位</th>
                <th scope="col" />
              </tr>
            </thead>
            <tbody>
              {TOP3_BY_BUCKET.flatMap(({ bucket, cars }) =>
                cars.map((car, i) => (
                  <tr key={car.id}>
                    <td>{bucket.label} · {i + 1}</td>
                    <td><Link to={carDetailHref(car)}>{car.name}</Link></td>
                    <td className="num tabular">{car.p0.toFixed(2)} 万</td>
                    <td className="num tabular">{effectiveDensity(car).toFixed(3)}</td>
                    <td className="num tabular">{formatDelta(peerDelta(car))}</td>
                    <td><Link to={carDetailHref(car)}>查看 →</Link></td>
                  </tr>
                )),
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* ── 跨五个价位，最值的前八 ───────────────────────────────────────── */}
      <section className="section" aria-labelledby="rank-heading">
        <div className="section-head">
          <h2 id="rank-heading">跨五个价位，最值的前八</h2>
          <p className="aside">
            先保证每个价位都有一台，再按「比同价位」补足到八台。所以这八台分布在五个价位里，不是价格排行榜。
          </p>
        </div>
        <ul className="rank-list">
          {top.map((car, i) => {
            const delta = peerDelta(car)
            const bucket = PRICE_BUCKETS.find((b) => b.id === car.priceBandId)
            return (
              <li key={car.id}>
                <Link className="rank-row" to={carDetailHref(car)}>
                  <span className="rank-no">{String(i + 1).padStart(2, "0")}</span>
                  <span className="rank-name">
                    <span className="rank-title">{car.name}</span>
                    <small>
                      {bucket?.label ?? "—"} · {car.p0.toFixed(2)} 万 · 密度{" "}
                      {effectiveDensity(car).toFixed(3)}
                    </small>
                  </span>
                  <span className={delta < 0 ? "rank-delta is-neg" : "rank-delta"}>
                    {formatDelta(delta)}
                  </span>
                  <span className="rank-r">R {car.r.toFixed(2)}</span>
                </Link>
              </li>
            )
          })}
        </ul>
        <div className="row-actions">
          <Link className="btn btn-secondary btn-sm" to="/rankings">
            查看全部 {CAR_COUNT} 款
          </Link>
          <Link className="btn btn-ghost btn-sm" to="/series">
            按车系浏览
          </Link>
        </div>
      </section>

      {/* ── 纯电车型按车身类别 ───────────────────────────────────────────── */}
      <ElectricTypeGuide idPrefix="evtype-home" />

      {/* ── §04 方法两栏 ─────────────────────────────────────────────────── */}
      <section className="section method" aria-labelledby="method-heading">
        <div
          className="mgrid"
          style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 48 }}
        >
          <div>
            <p className="kicker">THE METHOD · 04</p>
            <h2 id="method-heading">这把尺子怎么来的</h2>
            <p className="figure-meta">
              一条可展开核对的链，四步走完。每一步都能点开看细节，不把「值不值」藏进一个黑箱分数。
            </p>
            <ol className="steps">
              <li><b className="gold">Σ 打分</b><span>七维三十项按权重求和，得到配置当量</span></li>
              <li><b className="gold">÷ 价格</b><span>当量除以指导价，得到每万元配置量</span></li>
              <li><b className="gold">比同价位</b><span>±15% 价格带内局部拟合，取残差</span></li>
              <li><b className="gold">± N%</b><span>换算成「比同价位典型水平多 / 少多少」</span></li>
            </ol>
            <p className="chart-caption-note">
              R 指数口径见<Link to="/method#r-index">了解算法</Link>；完整推导见<Link to="/method">方法说明</Link>。
            </p>
          </div>
          <div>
            <p className="kicker">THE LIMIT</p>
            <h2>它量不到什么</h2>
            <p className="figure-meta">
              这一层只回答「在同价位里值不值」，不回答「绝对好不好」。驾驶质感、可靠性、售后和保值率不在三十项配置里；折算车型的逐项分数为估算，不能逐条复核。
            </p>
            <div className="row-actions" style={{ marginTop: 24 }}>
              <Link className="btn btn-secondary btn-sm" to="/method">读完整方法说明 →</Link>
            </div>
          </div>
        </div>
        <dl className="method-strip" style={{ marginTop: 24 }}>
          <div className="method-item">
            <dt>覆盖</dt>
            <dd>
              <b>{CAR_COUNT}</b> 款在售版本 / <b>{SITE_CATALOG.meta.seriesCount}</b> 个车系 /{" "}
              <b>{SITE_CATALOG.meta.brandCount}</b> 个品牌
            </dd>
          </div>
          <div className="method-item">
            <dt>维度</dt>
            <dd>
              <b>{DIMENSIONS.length}</b> 个维度 <b>{SITE_CATALOG.meta.itemCount}</b> 项逐项评分，权重表公开可查
            </dd>
          </div>
          <div className="method-item">
            <dt>完整度</dt>
            <dd>
              <b>{ITEMS_COVERED}</b> 款有逐项数据，其余按维度折算并标注 △
            </dd>
          </div>
          <div className="method-item">
            <dt>参数</dt>
            <dd>
              <b>{SPEC_COVERED}</b> 款有结构化参数（续航 / 电池 / 轴距 / 快充）
            </dd>
          </div>
          <div className="method-item">
            <dt>R 指数</dt>
            <dd>
              密度 ÷ 锚点，只用于同价位比较；<Link to="/method#r-index">了解算法</Link>
            </dd>
          </div>
        </dl>
        <p className="chart-caption-note">
          数据 {MODEL_VERSION} · 基准 {BASELINE_VERSION} · 快照 {DATA_SNAPSHOT_VERSION}，价格核对至 {DATA_AS_OF}。锚点每季度重算一次。
          <Link to="/method#changelog">更新日志</Link> ·{" "}
          <Link to="/method#limitations">这把尺子量不准的地方</Link>
        </p>
      </section>

      {/* ── 销量榜 ───────────────────────────────────────────────────────── */}
      <section className="section" aria-labelledby="sales-heading">
        <div className="section-head">
          <h2 id="sales-heading">谁在真的被买</h2>
          <p className="aside">
            销量与配置密度是两件事：这里只回答「卖得好不好」，不参与任何评分。
          </p>
        </div>
        <div className="mt-6">
          <SalesLeaderboard />
        </div>
      </section>
      </div>
    </>
  )
}
