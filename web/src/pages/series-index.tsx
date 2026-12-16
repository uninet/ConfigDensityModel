import { useEffect, useMemo, useState } from "react"
import { Link, useSearchParams } from "react-router-dom"
import ElectricTypeGuide from "@/components/electric-type-guide"
import {
  SITE_CATALOG,
  seriesHref,
  trimsForSeries,
  type SiteSeries,
} from "@/lib/site-catalog"
import { BASELINE_VERSION, CARS, DATA_SNAPSHOT_VERSION, MODEL_VERSION } from "@/lib/data"
import type { Car } from "@/lib/types"

const CAR_BY_SLUG = new Map<string, Car>(
  CARS.filter((c) => c.trimSlug).map((c) => [c.trimSlug as string, c]),
)

/**
 * CF-07 车系索引的单一数据视图：在模块装载期从真源派生一次。
 *
 * 只消费 site-catalog 已解析好的语义字段（brand / name / detailPath）与 cars.json
 * 的 p0 / r / bodyType；84 车系、353 版本的任何一次数据更新都会自动反映在这里，
 * 页面里不会出现第二份写死的清单。
 */
type SeriesCardData = {
  key: string
  name: string
  brand: string
  body: string
  href: string
  lo: number
  hi: number
  count: number
  maxR: number
  topTrims: string[]
}

const SERIES_CARDS: SeriesCardData[] = SITE_CATALOG.series
  .map((s: SiteSeries) => {
    const cars = trimsForSeries(s.key)
      .map((t) => (t.slug ? CAR_BY_SLUG.get(t.slug) : undefined))
      .filter((c): c is Car => Boolean(c))
    if (!cars.length) return null
    const prices = cars.map((c) => c.p0)
    const byR = [...cars].sort((a, b) => b.r - a.r)
    return {
      key: s.key,
      name: s.name,
      brand: s.brand,
      body: cars.find((c) => Boolean(c.bodyType))?.bodyType ?? "",
      href: seriesHref(s),
      lo: Math.min(...prices),
      hi: Math.max(...prices),
      count: cars.length,
      maxR: byR[0].r,
      topTrims: byR.slice(0, 3).map((c) => c.name),
    }
  })
  .filter((v): v is SeriesCardData => Boolean(v))

/** 品牌与车身选项同样从派生视图来，保证每个筛选项都有命中结果。 */
const BRANDS = Array.from(new Set(SERIES_CARDS.map((s) => s.brand))).sort((a, b) =>
  a.localeCompare(b, "zh-Hans-CN"),
)
const BODY_TYPES = Array.from(new Set(SERIES_CARDS.map((s) => s.body).filter(Boolean))).sort(
  (a, b) => a.localeCompare(b, "zh-Hans-CN"),
)

/**
 * 车系目录：原型 04-series.html 的 React 迁移。
 *
 * 可观察行为与原型逐条对齐：
 *  - 自适应卡片网格（auto-fill / minmax(300px, 1fr)）；
 *  - 车系搜索 + 品牌 + 车身三档筛选，实时命中数；
 *  - 按最低价升序（原型 x[4] − y[4]）；
 *  - 桌面 #q 与移动 .mobile-search 双向同步，并与 URL ?q= 双向同步；
 *  - 空态「清空筛选」一次清空三档；
 *  - 卡片整块链到车系详情（seriesHref 的英文 canonical 路径）。
 */
export default function SeriesIndexPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const qParam = searchParams.get("q") ?? ""
  const [mobileQ, setMobileQ] = useState(qParam)
  const [brand, setBrand] = useState("")
  const [body, setBody] = useState("")

  // URL 是桌面搜索的单一真源：外部深链 /series?q=MG4 会同步进两个输入框。
  useEffect(() => {
    setMobileQ(qParam)
  }, [qParam])

  function updateQuery(next: string) {
    setMobileQ(next)
    const params = new URLSearchParams(searchParams)
    if (next) params.set("q", next)
    else params.delete("q")
    setSearchParams(params, { replace: true })
  }

  const visible = useMemo(() => {
    const kw = qParam.trim().toLowerCase()
    return SERIES_CARDS.filter((s) => {
      if (kw && !s.name.toLowerCase().includes(kw) && !s.brand.toLowerCase().includes(kw)) {
        return false
      }
      if (brand && s.brand !== brand) return false
      if (body && s.body !== body) return false
      return true
    }).sort((a, b) => a.lo - b.lo || a.name.localeCompare(b.name, "zh-Hans-CN"))
  }, [qParam, brand, body])

  const { meta } = SITE_CATALOG
  const clearAll = () => {
    updateQuery("")
    setBrand("")
    setBody("")
  }

  return (
    <div className="wrap">
      <section className="page-head" aria-labelledby="headline">
        <p className="kicker">
          {meta.seriesCount} 个车系 · {meta.trimCount} 个版本 · {meta.brandCount} 个品牌 · 模型{" "}
          {MODEL_VERSION} · 基准 {BASELINE_VERSION} · 快照 {DATA_SNAPSHOT_VERSION}
        </p>
        <h1 className="headline" id="headline">
          {meta.seriesCount} 个车系，按品牌翻
        </h1>
        <div className="headline-note">
          <p>
            同一车系的不同版本挤在一起比，才看得出哪个配置值得上。先选车系，再看每一款的具体分数。
          </p>
        </div>
      </section>

      {/* 移动搜索：原型 .site-nav .mobile-search 迁到页面内（外壳由 shell-infra 所有，
          不在本任务写域内）。与桌面 #q、URL ?q= 共用同一个 q 状态，天然双向同步。 */}
      <div className="mt-6 block md:hidden">
        <label className="mb-1.5 block text-xs text-[var(--color-muted)]" htmlFor="q-mobile">
          搜索车系
        </label>
        <input
          id="q-mobile"
          className="mobile-search w-full rounded-[var(--radius-sm)] border border-[var(--color-line-strong)] bg-[var(--color-surface)] px-3 py-2 text-sm text-[var(--color-text)]"
          type="search"
          placeholder="如：MG4、银河、理想"
          aria-label="搜索车系（移动端）"
          value={mobileQ}
          onChange={(e) => updateQuery(e.target.value)}
        />
      </div>

      <div
        className="filter-bar series-filter mt-6 grid gap-3 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)_auto] sm:items-end"
        role="search"
      >
        <div className="field">
          <label className="mb-1.5 block text-xs text-[var(--color-muted)]" htmlFor="q">
            车系搜索
          </label>
          <input
            id="q"
            className="search w-full rounded-[var(--radius-sm)] border border-[var(--color-line-strong)] bg-[var(--color-surface)] px-3 py-2 text-sm text-[var(--color-text)]"
            type="search"
            placeholder="如：MG4、银河、理想"
            aria-label="搜索车系"
            value={qParam}
            onChange={(e) => updateQuery(e.target.value)}
          />
        </div>
        <div className="field">
          <label className="mb-1.5 block text-xs text-[var(--color-muted)]" htmlFor="f-brand">
            品牌
          </label>
          <select
            id="f-brand"
            className="w-full rounded-[var(--radius-sm)] border border-[var(--color-line-strong)] bg-[var(--color-surface)] px-3 py-2 text-sm text-[var(--color-text)]"
            aria-label="按品牌筛选车系"
            value={brand}
            onChange={(e) => setBrand(e.target.value)}
          >
            <option value="">全部品牌</option>
            {BRANDS.map((b) => (
              <option key={b} value={b}>
                {b}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label className="mb-1.5 block text-xs text-[var(--color-muted)]" htmlFor="f-body">
            车身
          </label>
          <select
            id="f-body"
            className="w-full rounded-[var(--radius-sm)] border border-[var(--color-line-strong)] bg-[var(--color-surface)] px-3 py-2 text-sm text-[var(--color-text)]"
            aria-label="按车身筛选车系"
            value={body}
            onChange={(e) => setBody(e.target.value)}
          >
            <option value="">全部</option>
            {BODY_TYPES.map((b) => (
              <option key={b} value={b}>
                {b}
              </option>
            ))}
          </select>
        </div>
        <span className="count pb-2 text-sm tabular text-[var(--color-muted)]" id="hit-count" aria-live="polite">
          共 {visible.length} 车系
        </span>
      </div>

      <h2 className="sr-only">全部车系</h2>
      <div className="series-grid mt-6 grid gap-4 [grid-template-columns:repeat(auto-fill,minmax(300px,1fr))]">
        {visible.length ? (
          visible.map((s) => (
            <Link
              key={s.key}
              className="series-card block rounded-[var(--radius)] border border-[var(--color-line)] bg-[var(--color-surface)] p-5 transition duration-150 hover:-translate-y-0.5 hover:border-[var(--gold)]"
              to={s.href}
            >
              <div className="brand-tag text-[length:var(--fs-xs)] tracking-[0.08em] text-[var(--gold)]">
                {s.brand} · {s.body}
              </div>
              <h2 className="series-title my-2.5 font-[family-name:var(--serif)] text-[length:var(--fs-h3)] text-[var(--color-cream)]">
                {s.name}
              </h2>
              <div className="price font-mono text-[length:var(--fs-lg)] text-[var(--color-cream)]">
                {s.lo.toFixed(2)} – {s.hi.toFixed(2)} 万
              </div>
              <div className="meta mt-2.5 flex flex-wrap gap-3 text-[length:var(--fs-sm)] text-[var(--color-muted)]">
                <span>{s.count} 款在榜</span>
                <span>最高 R {s.maxR.toFixed(2)}</span>
              </div>
              <div className="trims mt-3 border-t border-[var(--color-line)] pt-3 text-xs leading-[1.7] text-[var(--color-muted)]">
                {s.topTrims.join(" · ")}
                {s.count > 3 ? " …" : ""}
              </div>
            </Link>
          ))
        ) : (
          <div className="empty col-span-full rounded-[var(--radius)] border border-[var(--color-line)] bg-[var(--color-surface)] p-10 text-center">
            <span className="ico text-2xl text-[var(--color-muted)]" aria-hidden="true">
              ⌕
            </span>
            <h2 className="mt-2 text-lg font-semibold">没有匹配的车系</h2>
            <p className="mt-1 text-sm text-[var(--color-muted)]">换一个品牌或关键词试试。</p>
            <button
              type="button"
              className="clear-filter mt-4 min-h-9 rounded-[var(--radius-sm)] border border-[var(--color-primary)] px-4 text-sm text-[var(--color-primary)] hover:bg-[var(--color-primary-soft)]"
              onClick={clearAll}
            >
              清空筛选
            </button>
          </div>
        )}
      </div>

      <ElectricTypeGuide idPrefix="evtype-series" />

      {/* 收录范围要主动说明：用户找不到某个品牌时，第一反应是「这站不全」而不是
          「那个品牌没有好车」。把缺口写在目录页底部，比藏在方法页有用。 */}
      <section className="section">
        <div className="section-head">
          <h2>还缺什么</h2>
          <p className="aside">这些品牌暂时没收录，不是没有好车。</p>
        </div>
        <p className="chart-caption-note">
          目前收录 {meta.brandCount} 个品牌、{meta.trimCount} 个在售版本，以 2026
          年在售的纯电与插混、增程为主。 鸿蒙智行（问界 / 智界 / 享界）、蔚来主品牌、理想 L
          系、小鹏 G 系、哈弗 / 坦克 / 魏牌、奇瑞 / 星途 / 捷途、荣威、岚图 / 阿维塔 /
          智己、极狐尚未收录，下一版按销量补齐。
          <Link to="/method#limitations">收录范围与已知局限</Link>
        </p>
      </section>
    </div>
  )
}
