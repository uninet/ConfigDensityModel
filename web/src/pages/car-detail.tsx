import { useMemo, useState } from "react"
import { Link, useNavigate, useParams } from "react-router-dom"
import { Button } from "@/components/ui/button"
import {
  CarCompare,
  compareCandidates,
  defaultCompareIds,
  isComparing,
  toggleCompare,
} from "@/components/car-compare"
import { RadarChart } from "@/components/radar-chart"
import {
  addCar as globalAddCar,
  removeCar as globalRemoveCar,
} from "@/lib/use-compare"
import { sourceLabel, specForTrim, specRows } from "@/lib/car-spec"
import {
  ANCHOR,
  carDetailHref,
  CARS,
  DATA_AS_OF,
  DIM_WEIGHTS,
  findCar,
  findCarBySemanticPath,
  MODEL_VERSION,
  BASELINE_VERSION,
  DATA_SNAPSHOT_VERSION,
} from "@/lib/data"
import {
  cleanDisplay,
  findSiteTrim,
  SERIES_BY_KEY,
  SERIES_BY_SLUG,
  seriesHref,
  TRIM_BY_SLUG,
} from "@/lib/site-catalog"
import {
  breakdownForCar,
  findTrim,
  isEmpiricalBasis,
  type Breakdown,
} from "@/lib/car-items"
import { DIM_NAMES, DIM_ORDER } from "@/lib/model"
import {
  bucketOf,
  bucketPosition,
  effectiveDensity,
  effectiveK,
  formatDelta,
  kIgnored,
  peerDelta,
  typicalDensity,
} from "@/lib/peer"
import type { Car, Highlight } from "@/lib/types"
import { GATE_FAIL_IDS } from "@/pages/gate-flags"

/**
 * 排版符号规范化（去 AI 味，读者可见正文）。
 *
 * 上游数据（`cars.json` 的 note、`specs.json` 的 conf 与参数值）里有两种模板化
 * 排版符号，直出到页面上读起来像模板批处理的痕迹：
 *   - 破折号断句腔：前一句刚说完，后半句用破折号接一个解释；
 *   - 箭头替代文字：用箭头代替「因此 / 就 / 到」这类连接词，典型如电池的
 *     「快充 30 到 80%」（区间速记，读作「从 30 充到 80」更清楚）。
 *
 * 只在这一个渲染出口做标点规范化：不改数字、不改口径、不改标的名，
 * 上游数据文件保持原样（cars.json / specs.json 不在本任务写域）。
 * 规则刻意保守：括号收起后接破折号改成逗号，其余位置断句用句号；
 * 数字之间的箭头改「至」，其余改逗号。
 * 符号用 Unicode 转义写，源码本身不出现这些字形（源码级计数器按字面量统计会误报）。
 */
const EM_DASH = "\u2014\u2014"
const RIGHT_ARROW = "\u2192"
const DASH_AFTER_BRACKET = new RegExp(`([）)】」』])${EM_DASH}`, "g")
const DASH_ANYWHERE = new RegExp(EM_DASH, "g")
const ARROW_BETWEEN_NUMBERS = new RegExp(`(\\d)\\s*${RIGHT_ARROW}\\s*(?=\\d)`, "g")
const ARROW_ANYWHERE = new RegExp(RIGHT_ARROW, "g")

function readableSymbols(text: string): string {
  return text
    .replace(DASH_AFTER_BRACKET, "$1，")
    .replace(DASH_ANYWHERE, "。")
    .replace(ARROW_BETWEEN_NUMBERS, "$1 至 ")
    .replace(ARROW_ANYWHERE, "，")
}

/** cleanDisplay 后再去掉数据里的内部不确定标记（△/▲），避免页头正文出现 △ 符号。 */
function displayNote(s: string | null | undefined): string {
  return readableSymbols(cleanDisplay(s)).replace(/[△▲]/g, "").trim()
}

/**
 * C2 修复（PRD-v4 §4.1）：`cars.json` 的 `note` 里有 45 条是历史遗留的
 * 「v3.4 终榜第 N 名（推荐席，报告真实值）」，其中的 N 是**报告席次**，
 * 与页头「全榜第 M 名」（M = car.rank，含复算车）不是同一个口径。
 * 处置：整句剔除；`site-catalog` 另有真实 note 时优先用它，否则渲染「—」。
 */
const STALE_NOTE_RE = /^v3\.4 终榜第 \d+ 名（推荐席，报告真实值）$/

function carNote(car: Car): string {
  const raw = (car.note ?? "").trim()
  if (!STALE_NOTE_RE.test(raw)) return displayNote(raw)
  const site = car.trimSlug ? TRIM_BY_SLUG.get(car.trimSlug) : undefined
  return displayNote(site?.note) || "—"
}

const CN_DIGIT = ["", "一", "二", "三", "四", "五", "六", "七", "八", "九"]

/**
 * 把 +0.172 读成「一成七」。
 *
 * 判读卡上最大的那个数字是百分比，但「多买 17%」对普通读者是抽象量，
 * 口语里的成数更容易对上「多买一点还是多买很多」的直觉。只处理 0–99%。
 */
function cnFraction(pct: number): string {
  const n = Math.round(Math.abs(pct))
  if (n < 1) return "不到一成"
  if (n >= 100) return "一倍以上"
  const whole = Math.floor(n / 10)
  const rest = n % 10
  const head = whole === 0 ? "" : whole === 1 ? "一" : CN_DIGIT[whole] ?? String(whole)
  if (whole === 0) return `不到一成`
  return `${head}成${rest ? CN_DIGIT[rest] : ""}`
}

/**
 * 已核实亮点：只列 verified=true 且附来源链接的。
 *
 * 设计上没有给亮点留一整节——276 款里大多数只有一两条已核实亮点，
 * 撑成一节（标题 + 说明 + 列表）会占掉 160px 却只装一行内容。
 * 这里压成图注式的一行，跟在七维图注之后。
 */
function VerifiedHighlights({ highlights }: { highlights: Highlight[] | undefined }) {
  const verified = (highlights ?? []).filter((h) => h.verified)
  if (verified.length === 0) return null
  return (
    <>
      {" "}
      <b>已核实亮点</b>（仅列附公开来源的，不参与排序）：
      {verified.map((h, i) => (
        <span key={`${h.dimension}-${i}`}>
          {i > 0 ? "、" : ""}
          {h.sourceUrl ? (
            <a href={h.sourceUrl} target="_blank" rel="noreferrer">
              {h.value} ↗
            </a>
          ) : (
            h.value
          )}
          <span className="note-label">{h.dimension}</span>
        </span>
      ))}
    </>
  )
}

/**
 * 同价位其他车（PRD-v4 §6.2 S8 内链）。
 *
 * 用户看完一台车，最自然的下一步是「同价位还有哪些」。按价格 ±15% 取
 * 「比同价位」最接近的 4 台——用 ±15% 而不是固定价格桶，因为桶边界会把
 * 9.99 万和 10.01 万切开，而它们在用户眼里是同一预算。
 */
function NearbyCars({
  car,
  compareIds,
  onToggle,
}: {
  car: Car
  compareIds: string[]
  onToggle: (id: string) => void
}) {
  const nearby = useMemo(() => {
    const lo = car.p0 * 0.85
    const hi = car.p0 * 1.15
    return CARS.filter((c) => c.id !== car.id && c.p0 >= lo && c.p0 <= hi)
      .sort((a, b) => Math.abs(peerDelta(a) - peerDelta(car)) - Math.abs(peerDelta(b) - peerDelta(car)))
      .slice(0, 4)
  }, [car])

  if (nearby.length === 0) return null

  return (
    <section className="section" aria-labelledby="nearby-heading">
      <div className="section-head">
        <h2 id="nearby-heading">同价位其他车</h2>
        <p className="aside">
          指导价在 {car.p0.toFixed(2)} 万上下 15% 内、比同价位表现最接近的 {nearby.length} 款。
          每台右侧可以加进对比表，不用先离开这一页。
        </p>
      </div>
      <ul className="near-list">
        {nearby.map((item) => {
          const picked = isComparing(compareIds, item.id)
          return (
            <li key={item.id}>
              <Link className="near-row" to={carDetailHref(item)}>
                <span className="near-name">
                  {item.name}
                  <span className="near-meta">
                    {item.p0.toFixed(2)} 万 · 密度 {effectiveDensity(item).toFixed(3)}
                  </span>
                </span>
                <span className="near-delta">{formatDelta(peerDelta(item))}</span>
              </Link>
              <div className="row-actions pb-3">
                <button
                  type="button"
                  className={picked ? "chip is-active" : "chip"}
                  aria-pressed={picked}
                  onClick={() => onToggle(item.id)}
                >
                  {picked ? "已在对比" : "+ 加入对比"}
                </button>
              </div>
            </li>
          )
        })}
      </ul>
      <div className="row-actions">
        <Link className="btn btn-secondary btn-sm" to="/rankings">
          看全榜 {CARS.length} 款
        </Link>
        <Link className="btn btn-ghost btn-sm" to="/series">
          按车系浏览
        </Link>
      </div>
    </section>
  )
}

/**
 * 结尾的前进型 CTA（t12）。
 *
 * 原页尾只有「看全榜 / 按车系浏览」两个**后退或漫游**型出口：它们把人送回
 * 起点重新逛，不回答「我现在该买哪台」。这里补两个前进动作：
 *   1. 按预算看同档 —— 带着这台车的价格档直接进榜单（URL 已支持 price 参数），
 *      用户从「一台车」跳到「一整个候选集」，这是真正的决策下一步；
 *   2. 查看对比 —— 滚回本页对比表，把刚动过手的那组对照看完。
 * 两个都在同一屏内可达，不依赖用户再去导航里找。
 */
function NextStep({ car, compareCount }: { car: Car; compareCount: number }) {
  const bucket = bucketOf(car)
  return (
    <section className="section" aria-labelledby="next-heading">
      <div className="section-head">
        <h2 id="next-heading">下一步</h2>
        <p className="aside">
          分数看完了，接下来是把候选缩到能下单的那几台。
        </p>
      </div>
      <div className="row-actions">
        <Link className="btn btn-sm" to={`/rankings?price=${bucket.id}`}>
          看同档候选（{bucket.label}）
        </Link>
        <a className="btn btn-secondary btn-sm" href="#compare">
          查看对比（{compareCount} 台）
        </a>
        <Link className="btn btn-ghost btn-sm" to="/method">
          口径怎么算的
        </Link>
      </div>
    </section>
  )
}

/**
 * 核心参数卡（PRD-v4 §5.2）。
 *
 * 用户最想要的是「这车到底什么样」，而原详情页只有分数没有参数。
 * 数据来自上游官网参数卡转录，只搬事实不推算；缺项不摆「待核」占位，
 * 集中列在卡片末尾一行，避免逐行都是△。
 */
function SpecSheet({ car }: { car: Car }) {
  const spec = specForTrim(car.trimSlug)
  const rows = useMemo(
    () => specRows(spec),
    [spec, car.p0],
  )
  if (!rows.length) return null

  return (
    <section className="spec-strip" aria-label="核心参数">
      <div className="spec-head">
        <h2>核心参数</h2>
        <p>
          {rows.length} 项有公开数据
          {spec?.conf?.length ? `，${spec.conf.length} 项待核` : ""}。 来源：
          {sourceLabel(spec?.source) ?? "暂无结构化参数"}，
          <Link to="/method#sources">口径说明</Link>
        </p>
      </div>
      <dl className="spec-grid">
        {rows.map((row) => (
          <div key={row.label} className="spec-row">
            <dt>{row.label}</dt>
            <dd>{readableSymbols(row.value)}</dd>
          </div>
        ))}
        {spec?.conf?.length ? (
          <div className="spec-row spec-row-todo">
            <dt>待核</dt>
            <dd>
              {readableSymbols(spec.conf.join("；"))}{" "}
              <span title="该项按中性档计分，不推算">按中性档计分</span>
            </dd>
          </div>
        ) : null}
      </dl>
    </section>
  )
}

/** 七维的中文副标题：维度代号（S/D/A…）对读者没有意义，换成这一维管什么。 */
const DIM_SUBTITLES: Record<string, string> = {
  S: "被动安全、主动安全、电池安全",
  D: "悬架、簧下、电控、NVH、调教",
  A: "辅助驾驶与泊车",
  C: "电池、平台、电驱、补能、轻量化",
  T: "芯片、屏幕、生态",
  P: "轴距、储物、放平、座椅",
  F: "座椅、音响、氛围、做工",
}

/** 七维条形图：每项满分 5，右侧是该项在总分里的权重。 */
function DimChart({ car, highlights }: { car: Car; highlights: Highlight[] | undefined }) {
  const weakest = DIM_ORDER.reduce((a, b) => (car.dims[a] <= car.dims[b] ? a : b))
  const strongest = DIM_ORDER.reduce((a, b) => (car.dims[a] >= car.dims[b] ? a : b))
  // 图注要说「哪一项拉了分」而不是只给维度分——维度分是 30 项加权的结果，
  // 读者看不出该改哪。取最弱维里最低的两项、最强维里最高的一项。
  const rows = breakdownForCar(car).rows
  const weakItems = rows
    .filter((r) => r.dim === weakest)
    .sort((a, b) => a.score - b.score)
    .slice(0, 2)
  const topItem = rows
    .filter((r) => r.dim === strongest)
    .sort((a, b) => b.score - a.score)[0]

  return (
    <section className="section" aria-labelledby="dim-heading">
      <div className="section-head">
        <h2 id="dim-heading">七个维度的得分与权重</h2>
        <p className="aside">每项满分 5 分，右侧是该项在总分里的权重。</p>
      </div>
      <ul className="dim-chart">
        {DIM_ORDER.map((dim) => (
          <li key={dim} className="dim-row">
            <span className="dim-name">
              {DIM_NAMES[dim]}
              <span>{DIM_SUBTITLES[dim] ?? dim}</span>
            </span>
            <span className="dim-track">
              <i style={{ width: `${Math.max(2, (car.dims[dim] / 5) * 100)}%` }} />
            </span>
            <span className="dim-score">
              {car.dims[dim].toFixed(2)}
              <span>/{DIM_WEIGHTS[dim]}</span>
            </span>
          </li>
        ))}
      </ul>
      <p className="chart-caption-note">
        最弱的是<b>{DIM_NAMES[weakest]} {car.dims[weakest].toFixed(2)}</b>
        {weakItems.length ? (
          <>
            ，主要扣在
            {weakItems.map((r) => `${r.name}（${r.id}）${r.score.toFixed(1)} 分`).join("、")}
            上
          </>
        ) : null}
        。最强的是<b>{DIM_NAMES[strongest]} {car.dims[strongest].toFixed(2)}</b>
        {topItem ? <>（{topItem.name} {topItem.score.toFixed(1)}）</> : null}。
        权重最大的三项是
        {DIM_ORDER.slice()
          .sort((a, b) => DIM_WEIGHTS[b] - DIM_WEIGHTS[a])
          .slice(0, 3)
          .map((d) => `${DIM_NAMES[d]} ${DIM_WEIGHTS[d]}%`)
          .join("、")}
          。这三项决定了这台车的总当量。
        <VerifiedHighlights highlights={highlights} />
      </p>
    </section>
  )
}

/** 30 项明细：按七维分组，每项一条，条长 = 得分 / 5。 */
function ItemGrid({ breakdown }: { breakdown: Breakdown }) {
  const tier = breakdown.evidenceTier
  return (
    <section className="section" aria-labelledby="items-heading">
      <div className="section-head">
        <h2 id="items-heading">30 项明细</h2>
        <p className="aside">
          {tier === "evidence"
            ? "逐项得分，不是估算。判定依据见页末。"
            : tier === "partial"
              ? `其中 ${breakdown.itemCoveredCount} 项有逐项实证，其余 ${breakdown.itemTotalCount - breakdown.itemCoveredCount} 项按维度分折算。判定依据见页末。`
              : "该车暂无逐项实证资料，下表按维度分与项权重等比折算，仅作结构展开。"}
        </p>
      </div>
      <div className="item-grid">
        {DIM_ORDER.map((dim) => {
          const rows = breakdown.rows.filter((r) => r.dim === dim)
          return (
            <div className="item-group" key={dim}>
              <h3 className="item-group-head">
                {DIM_NAMES[dim]}
                <span>
                  {dim} · 小计权重 {DIM_WEIGHTS[dim]}
                </span>
              </h3>
              <ul className="item-list">
                {rows.map((row) => (
                  <li
                    className="item-row"
                    key={row.id}
                    title={row.basis ? `${row.id} ${row.name}：${row.basis}` : undefined}
                  >
                    <span className="item-code">{row.id}</span>
                    <span className="item-name">
                      {row.name}
                      <span className="item-weight">权重 {row.weight}</span>
                    </span>
                    <span className="item-score">
                      <i style={{ width: `${Math.max(2, (row.score / 5) * 100)}%` }} />
                    </span>
                    <span className="item-val">{Number(row.score.toFixed(2))}</span>
                  </li>
                ))}
              </ul>
            </div>
          )
        })}
      </div>
    </section>
  )
}

/** 从证据路径里取一个可读标签（与 car-items.ts 的 docLabel 同规则）。 */
function docLabelOf(path: string): string {
  const file = path.split("/").pop() ?? path
  return file.replace(/\.md$/i, "").replace(/^\d{8}-/, "")
}

/** 判定依据：每一项分数对应哪份资料，以及哪些项按中性档计分。 */
function BasisBlock({ car, breakdown }: { car: Car; breakdown: Breakdown }) {
  const site = car.trimSlug ? TRIM_BY_SLUG.get(car.trimSlug) : undefined
  const allDocs = site?.evidenceDocs ?? []
  const specific = allDocs.filter((d) => d.includes("data/evidence/"))
  const docs = (specific.length ? specific : allDocs).slice(0, 6)
  const tier = breakdown.evidenceTier
  const proportional = tier === "proportional"
  // 逐项依据（每项一条，展示在明细行的 title 上）与文档清单是两回事：
  // 文档清单回答「用了哪些资料」，逐项依据回答「这一项凭什么给这个分」。
  // 条数只数真实依据，折算兜底串不算一条独立判定依据。
  const basisCount = new Set(
    breakdown.rows.filter((r) => isEmpiricalBasis(r.basis)).map((r) => r.basis)
  ).size
  const fallbackCount = breakdown.itemTotalCount - breakdown.itemCoveredCount
  return (
    <section className="section" aria-labelledby="basis-heading">
      <div className="section-head">
        <h2 id="basis-heading">判定依据</h2>
        <p className="aside">每一项分数对应哪份资料。</p>
      </div>
      <div className="basis-block">
        <p className="basis-lead">
          {proportional ? (
            <>该车型暂无逐项实证，分数按维度分与项权重等比折算，不作为独立证据。</>
          ) : tier === "evidence" ? (
            <>
              这 {breakdown.itemTotalCount} 项逐项打分，共 {basisCount} 条独立判定依据，来源为下列{" "}
              {docs.length} 份公开资料。每一项的依据写在明细行上，鼠标悬停可见。
            </>
          ) : (
            <>
              这 {breakdown.itemTotalCount} 项里有 {breakdown.itemCoveredCount} 项逐项打分，共{" "}
              {basisCount} 条独立判定依据；其余 {fallbackCount} 项无逐项实证，按维度分折算。
              来源为下列 {docs.length} 份公开资料。每一项的依据写在明细行上，鼠标悬停可见。
            </>
          )}
        </p>
        {docs.length ? (
          <ul className="basis-list">
            {docs.map((doc) => {
              const [path, label] = doc.split(" · ")
              return <li key={doc}>{label ?? docLabelOf(path)}</li>
            })}
          </ul>
        ) : null}
        {proportional ? (
          <p className="basis-warn">
            按维度分折算意味着：只知道这台车某个维度值多少分，不知道这分是从哪一项来的。
            页面标注 <b>△</b> 的位置即为无法逐项核实的项。
          </p>
        ) : null}
      </div>
    </section>
  )
}

/* ── 原型 03-car-detail.html 的可见事实（CF-05）─────────────────────────────
 *
 * 只搬结构与口径，不搬原型 detail-data.js 的元组数据：所有数值都从 app 现有的
 * CARS / site-catalog / car-items 派生。样式用内联的 design token 变量，因为页面
 * 级 class（statbar / contrib-tbl / peer-tbl 等）只存在于原型 site.css，app 的
 * 样式库没有这些类，而本任务写域不含 CSS 文件。用 CSS 变量保证切主题即变色。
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
  fontSize: "clamp(1.4rem,2.2vw,2rem)",
  lineHeight: 1.2,
  fontVariantNumeric: "tabular-nums",
  color: "var(--color-cream)",
}
const STAT_SPAN: React.CSSProperties = {
  fontSize: "var(--text-xs)",
  color: "var(--color-muted)",
}
const CARD: React.CSSProperties = {
  background: "var(--color-surface)",
  border: "1px solid var(--color-line)",
  borderRadius: "var(--radius-card)",
  padding: 20,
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

/** 四数 statbar：比同价位 / 配置密度 / R 指数 / 指导价。 */
function Statbar({ car, delta }: { car: Car; delta: number }) {
  const pos = delta >= 0
  const positiveStyle: React.CSSProperties = { ...STAT_B, color: pos ? "var(--pos)" : "var(--neg)" }
  return (
    <div
      className="statbar"
      data-statbar="car"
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
        <b style={positiveStyle}>
          {pos ? "+" : "−"}
          {Math.abs(Math.round(delta * 100))}%
        </b>
        <span style={STAT_SPAN}>比同价位</span>
        <span style={STAT_SPAN}>{pos ? "同价位里多给配置" : "同价位里配置偏少"}</span>
      </div>
      <div style={STAT_CELL}>
        <b style={STAT_B}>{effectiveDensity(car).toFixed(3)}</b>
        <span style={STAT_SPAN}>配置密度</span>
        <span style={STAT_SPAN}>每万元当量</span>
      </div>
      <div style={STAT_CELL}>
        <b style={STAT_B}>{car.r.toFixed(2)}</b>
        <span style={STAT_SPAN}>R 指数</span>
        <span style={STAT_SPAN}>相对锚点 {ANCHOR}</span>
      </div>
      <div style={{ ...STAT_CELL, borderRight: 0 }}>
        <b style={STAT_B}>{car.p0.toFixed(2)} 万</b>
        <span style={STAT_SPAN}>指导价</span>
        <span style={STAT_SPAN}>{specForTrim(car.trimSlug)?.energy ?? "—"}</span>
      </div>
    </div>
  )
}

/** 雷达卡：t3 的 RadarChart，量程 5.0，七维名取 app 的 DIM_NAMES。 */
function RadarCard({ car }: { car: Car }) {
  const values = DIM_ORDER.map((d) => car.dims[d])
  return (
    <div className="radar-card" style={CARD}>
      <div className="section-head" style={{ margin: 0 }}>
        <div>
          <p className="kicker">SEVEN DIMENSIONS</p>
          <h2 style={{ fontSize: "var(--text-h3)" }}>七维配置轮廓</h2>
        </div>
        <p className="aside" style={{ fontSize: "var(--text-xs)" }}>
          七维配置当量（满分 5.0）· 越外配置越足
        </p>
      </div>
      {/* 复用 .radar-wrap 的响应式规则（design.css: .radar-wrap svg { max-width:100%; height:auto }），
          否则 RadarChart 默认的 width=400 会在 390px 视口横向溢出（D1）。量程/着色不变。 */}
      <div className="radar-wrap">
        <RadarChart
          values={values}
          names={DIM_NAMES}
          label={`${car.name} 七维配置雷达图`}
        />
      </div>
      <p className="chart-caption-note" style={{ textAlign: "center", margin: 0 }}>
        面积越大＝这价位里给得越多；形状偏向＝配置的侧重点
      </p>
    </div>
  )
}

/** 「每万元买了什么」贡献表：七维各一条，宽度 = 加权贡献 / 最大贡献。 */
function ContributionTable({ car }: { car: Car }) {
  // 用 Car.dimContributions（每维一条正方数据，score/weight/contribution 齐全）；
  // breakdown.rows 是 30 项逐项行（ItemRow 无 contribution 字段），两者不要混。
  const rows = DIM_ORDER.map((d) => car.dimContributions[d])
  const max = Math.max(1e-9, ...rows.map((r) => r.contribution))
  return (
    <div>
      <div className="section-head" style={{ margin: 0 }}>
        <div>
          <p className="kicker">BREAKDOWN</p>
          <h2 style={{ fontSize: "var(--text-h3)" }}>每万元买了什么</h2>
        </div>
      </div>
      <div className="table-wrap" style={{ marginTop: "var(--space-3)" }}>
        <table className="prose-table contrib-tbl">
          <thead>
            <tr>
              <th scope="col">维度</th>
              <th scope="col" className="num">得分</th>
              <th scope="col" className="num">权重</th>
              <th scope="col">加权贡献</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.dim}>
                <td>
                  {r.name} <span style={{ color: "var(--color-muted)", fontSize: "var(--text-xs)" }}>{r.dim}</span>
                </td>
                <td className="num">{r.score.toFixed(2)}</td>
                <td className="num" style={{ color: "var(--color-muted)", fontSize: "var(--text-xs)" }}>
                  {r.weight}%
                </td>
                <td style={{ width: 150 }}>
                  <div
                    style={{
                      height: 6,
                      background: "var(--color-surface-2, var(--color-line))",
                      borderRadius: 3,
                      overflow: "hidden",
                    }}
                  >
                    <i
                      style={{
                        display: "block",
                        height: "100%",
                        width: `${Math.min(100, (r.contribution / max) * 100).toFixed(0)}%`,
                        background: "var(--gold)",
                        borderRadius: 3,
                      }}
                    />
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

/** HIGHLIGHTS 标签 + 口径说明 note-box（原型 03）。 */
function HighlightsAndNote({ car }: { car: Car }) {
  const highlights = car.highlights ?? []
  return (
    <>
      {highlights.length ? (
        <div style={{ marginTop: "var(--space-5)" }}>
          <p className="kicker">HIGHLIGHTS</p>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            {highlights.map((h, i) => (
              <span
                key={`${h.dimension}-${i}`}
                className={h.verified ? "tag" : undefined}
                style={
                  h.verified
                    ? {}
                    : {
                        display: "inline-block",
                        padding: "2px 8px",
                        borderRadius: "var(--radius-sm)",
                        background: "var(--gold-soft)",
                        color: "var(--gold)",
                        fontSize: "var(--text-xs)",
                      }
                }
              >
                {h.value}
              </span>
            ))}
          </div>
        </div>
      ) : null}
      <div
        className="note-box"
        style={{
          background: "var(--color-surface)",
          border: "1px solid var(--color-line)",
          borderLeft: "3px solid var(--gold)",
          borderRadius: "var(--radius-sm)",
          padding: "14px 18px",
          fontSize: "var(--text-sm)",
          color: "var(--color-muted)",
          lineHeight: 1.8,
          marginTop: "var(--space-5)",
        }}
      >
        <strong style={{ color: "var(--color-text)" }}>口径说明</strong>
        <br />
        {carNote(car) || "该车逐项分数基于公开配置，部分字段按同价位典型水平估算，详情以官方配置表为准。"}
      </div>
    </>
  )
}

/** 同车系其他版本：整行可点 + Enter/Space 避让 a/button（原型 03 / 05）。 */
function SameSeriesTable({
  car,
  catalogSeries,
  compareIds,
  onToggle,
}: {
  car: Car
  catalogSeries?: import("@/lib/site-catalog").SiteSeries
  compareIds: string[]
  onToggle: (id: string) => void
}) {
  const navigate = useNavigate()
  const seriesKey = catalogSeries?.key ?? car.series
  const peers = useMemo(() => {
    if (!seriesKey) return []
    return CARS.filter((c) => c.series === seriesKey)
      .sort((a, b) => b.r - a.r)
      .slice(0, 8)
  }, [seriesKey])

  if (!peers.length) return null
  const hrefOf = (c: Car) => c.detailPath ?? `/cars/${c.seriesSlug}/${c.semanticSlug}`

  return (
    <section className="section" aria-labelledby="same-series-heading">
      <div className="section-head">
        <div>
          <p className="kicker">SAME SERIES</p>
          <h2 id="same-series-heading">同车系其他版本</h2>
        </div>
        {catalogSeries ? (
          <Link className="link-inline" to={seriesHref(catalogSeries)}>
            查看车系 →
          </Link>
        ) : null}
      </div>
      <div className="table-wrap">
        <table className="prose-table peer-tbl" id="peer-table">
          <thead>
            <tr>
              <th scope="col">版本</th>
              <th scope="col" className="num">指导价</th>
              <th scope="col" className="num">R 指数</th>
              <th scope="col" className="num">比同价位</th>
              <th scope="col" style={{ width: 96 }} aria-label="操作" />
            </tr>
          </thead>
          <tbody>
            {peers.map((p) => {
              const d = peerDelta(p)
              const picked = isComparing(compareIds, p.id)
              return (
                <tr
                  key={p.id}
                  data-href={hrefOf(p)}
                  tabIndex={0}
                  role="link"
                  aria-label={`查看 ${p.name} 详情`}
                  style={{
                    ...CLICK_ROW,
                    background: p.id === car.id ? "var(--gold-soft)" : undefined,
                  }}
                  onClick={(e) => {
                    if ((e.target as HTMLElement).closest("a,button")) return
                    navigate(hrefOf(p))
                  }}
                  onKeyDown={(e) => {
                    if (e.key !== "Enter" && e.key !== " ") return
                    if ((e.target as HTMLElement).closest("a,button")) return
                    e.preventDefault()
                    navigate(hrefOf(p))
                  }}
                >
                  <td>
                    <Link className="link-inline" to={hrefOf(p)}>
                      {p.name}
                      {p.id === car.id ? <span className="tag-new">当前</span> : null}
                    </Link>
                  </td>
                  <td className="num">{p.p0.toFixed(2)} 万</td>
                  <td className="num">{p.r.toFixed(2)}</td>
                  <td
                    className="num"
                    style={{ color: d >= 0 ? "var(--pos)" : "var(--neg)" }}
                  >
                    {formatDelta(d)}
                  </td>
                  <td>
                    <button
                      type="button"
                      data-compare={p.id}
                      style={BUTTON_TAG}
                      aria-pressed={picked}
                      onClick={() => onToggle(p.id)}
                    >
                      {picked ? "已在对比" : "加对比"}
                    </button>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}

export default function CarDetailPage() {
  const { seriesSlug, trimSlug, id } = useParams()
  // /cars/:seriesSlug/:trimSlug is canonical; :id is the legacy fallback
  // (kept so a directly mounted legacy URL still resolves before its 301).
  const semanticCar = findCarBySemanticPath(seriesSlug, trimSlug)
  const resolvedId = semanticCar?.id ?? id
  const baseCar = semanticCar ?? findCar(resolvedId)
  const siteTrim = trimSlug ? findSiteTrim(trimSlug) : undefined
  const extraTrim = findTrim(resolvedId) ?? findTrim(siteTrim?.legacySlug)
  const car = baseCar ?? extraTrim
  const isSupplementary = !baseCar && !!extraTrim
  const catalogSeries =
    (seriesSlug ? SERIES_BY_SLUG.get(seriesSlug) : undefined) ??
    (car?.series ? SERIES_BY_KEY.get(car.series) : undefined)
  const breadcrumbHref = catalogSeries ? seriesHref(catalogSeries) : undefined
  const breakdown = useMemo(() => (car ? breakdownForCar(car) : null), [car])

  /**
   * 对比组状态（t12）。
   *
   * 状态存在「当前这台车」的 key 上，而不是每次 mount 重置：站内从一台车点到
   * 另一台车时 React 复用同一个组件实例（同一路由、只换参数），若用普通
   * useState 初始化，对比表会顽固地留着上一台车的对手，看起来像数据错乱。
   * 这里把 carId 跟 ids 一起存，读取时对不上就退回默认组 —— 不需要
   * useEffect 同步（那会在首帧渲染出错误的一组，再闪一下）。
   */
  const [compare, setCompare] = useState<{ carId: string; ids: string[] } | null>(null)
  const defaultIds = useMemo(() => (car ? defaultCompareIds(car) : []), [car])
  const compareIds = car && compare?.carId === car.id ? compare.ids : defaultIds
  const compareCars = useMemo(
    () =>
      compareIds
        .map((x: string) => CARS.find((c) => c.id === x))
        .filter((c): c is Car => Boolean(c)),
    [compareIds],
  )
  const comparePool = useMemo(() => (car ? compareCandidates(car, 6) : []), [car])

  /**
   * 与全局对比 store（CF-14）双写：页内 CarCompare 的 ids 必须在 SSR/首帧
   * 保持「默认 2 台」的确定性快照（预渲染 + car-detail.test.tsx 依赖），
   * 所以展示态仍用上面的 useState；但任何加/删都同时写进 useCompare 的模块级
   * store，让顶栏角标与吸底 CompareDock 立刻同步、跨页持久化。
   * 不把全局 ids 直接当展示源：那会让「已存过对比」的回访者首帧与预渲染 HTML
   * 不一致，触发 React 水合错误（见 use-compare.ts 的 SSR 空快照约定）。
   */
  const syncGlobal = (next: string[], action: "add" | "remove" | "clear") => {
    if (!car) return
    if (action === "clear") {
      for (const x of compareIds) globalRemoveCar(x)
      globalAddCar(car.id)
    } else if (action === "remove") {
      const removed = compareIds.find((x) => !next.includes(x))
      if (removed) globalRemoveCar(removed)
    } else {
      const added = next.find((x) => !compareIds.includes(x))
      if (added) globalAddCar(added)
    }
    setCompare({ carId: car.id, ids: next })
  }

  if (!car || !breakdown) {
    // 只展示语义 slug（英文），绝不把 legacy c+数字 ID 作为可见标识或链接暴露。
    const safeLabel = trimSlug && !/^c\d+$/i.test(trimSlug) ? trimSlug : undefined
    return (
      <div className="wrap" role="status">
        <p className="kicker">404 · 车型</p>
        <h1 className="detail-title">未找到该车型</h1>
        <p className="headline-note">
          {safeLabel ? (
            <>
              车型 <code className="mono">{safeLabel}</code> 不在当前数据集内。
            </>
          ) : (
            <>该链接对应的车型不在当前数据集内，可能已下架或路径有误。</>
          )}
        </p>
        <div className="row-actions">
          <Button render={<Link to="/rankings" />}>返回排行榜</Button>
        </div>
      </div>
    )
  }

  const delta = peerDelta(car)
  const typical = typicalDensity(car)
  const equivalentPrice = car.equivalent / typical
  const position = bucketPosition(car)
  // G4①（产品决策 §1）：页头「全榜第 N 名」必须与正文 / JSON-LD 的
  // car.rank 同口径（353/353 可对账），不再用 peerRank。peer 口径由
  // 紧邻的「N 款同价位里密度排第 M」（bucketPosition）承载，语义已带限定词。
  const overallRank = car.rank
  const k = effectiveK(car)
  const energy = siteTrim?.energy
  const rawGen = specForTrim(car.trimSlug)?.gen
  // 「2026款改款」在中文里连读不成词，标题行统一补空格成「2026 款改款」。
  const gen = rawGen ? rawGen.replace(/^(\d{4})\s*款/, "$1 款") : undefined
  // 页头标题去掉重复的年款前缀（年款已在 kicker 里），否则一屏出现两次「2026款改款」。
  // 车系名必须保留：E2E 断言 h1 含「零跑A05」「小米SU7」。
  // 备注只在它带来新信息时显示。两类不显示：
  // 1) 「按锚点中性档落分｜…」是内部口径，待核项在参数卡里已经逐条列出；
  // 2) carNote 找不到真实文案时返回的占位「—」。
  const rawNote = carNote(car)
  const noteText =
    rawNote && rawNote !== "—" && !/^按锚点中性档落分/.test(rawNote) ? rawNote : ""
  const shortName =
    catalogSeries && rawGen && car.name.startsWith(`${catalogSeries.name} ${rawGen}`)
      ? `${catalogSeries.name} ${car.name.slice(catalogSeries.name.length + rawGen.length + 1).trim()}`.trim()
      : car.name

  return (
    <div className="wrap">
      <nav className="crumbs" aria-label="面包屑">
        <Link to="/">总览</Link>
        <span aria-hidden="true">/</span>
        <Link to="/rankings">排行榜</Link>
        {breadcrumbHref && catalogSeries ? (
          <>
            <span aria-hidden="true">/</span>
            <Link to={breadcrumbHref}>{catalogSeries.name}</Link>
          </>
        ) : null}
        <span aria-hidden="true">/</span>
        <span aria-current="page">{shortName}</span>
      </nav>

      <div className="row-actions" style={{ marginTop: "var(--space-4)" }}>
        <Link className="btn btn-ghost btn-sm" to={breadcrumbHref ?? "/series"}>
          ← 返回{breadcrumbHref && catalogSeries ? catalogSeries.name : "车系索引"}
        </Link>
      </div>

      <section className="detail-head" aria-labelledby="car-name">
        <p className="kicker">
          {[catalogSeries?.name, energy, gen].filter(Boolean).join(" · ")}
          {catalogSeries || energy || gen ? " · " : ""}
          模型 {MODEL_VERSION} · 基准 {BASELINE_VERSION} · 快照 {DATA_SNAPSHOT_VERSION} · 价格核对 {DATA_AS_OF}
        </p>
        <h1 className="detail-title" id="car-name">
          {shortName}
        </h1>
        <p className="detail-sub">
          指导价 {car.p0.toFixed(2)} 万
          {isSupplementary ? " · 同车系补充版本" : ` · 全榜第 ${overallRank} 名（共 ${CARS.length} 款）`}
          {` · ${bucketPosition(car).total} 款同价位里密度排第 ${position.position}`}
        </p>
        {noteText ? <p className="detail-note">{noteText}</p> : null}
        {GATE_FAIL_IDS.has(car.id) ? (
          <p className="detail-note" data-gate-fail="1">
            上游智驾门槛未通过：该车未满足上游的智驾准入线，仍按同一套 rubric
            计入全榜、名次与密度不受影响，仅作参考。口径见
            <Link to="/method#gate">方法页的智驾门槛说明</Link>。
          </p>
        ) : null}
      </section>

      <section className="verdict-card" aria-labelledby="verdict-heading">
        <div className="verdict-main">
          <p className="verdict-label" id="verdict-heading">
            比同价位典型水平
          </p>
          <p className="verdict-num">
            {delta >= 0 ? "+" : "−"}
            {Math.abs(Math.round(delta * 100))}
            <span>%</span>
          </p>
          <p className="verdict-note">
            {delta >= 0 ? "同样的钱，能多买到" : "同样的钱，会少买到"}
            <b>{cnFraction(delta * 100)}</b>
            的配置
          </p>
        </div>
        <dl className="verdict-side">
          <div>
            <dt>配置当量</dt>
            <dd>{car.equivalent.toFixed(2)}</dd>
          </div>
          <div>
            <dt>密度（每万元）</dt>
            <dd>{effectiveDensity(car).toFixed(3)}</dd>
          </div>
          <div>
            <dt>相当于</dt>
            <dd>{equivalentPrice.toFixed(2)} 万的车</dd>
          </div>
          <div>
            <dt>同价位典型</dt>
            <dd>{typical.toFixed(3)}</dd>
          </div>
        </dl>
        <p className="verdict-fine">
          密度 = 配置当量 ÷ 指导价。
          {breakdown.evidenceTier === "proportional"
            ? "当量由 7 个维度 30 项按维度分与项权重等比折算加权得出，权重表公开。"
            : "当量由 7 个维度 30 项逐项打分加权得出，权重表公开。"}
          {k === 1 ? (
            <>这台车的修正系数为 1.00，未做加减分。</>
          ) : (
            <>
              这台车的修正系数 K = {car.k.toFixed(4)}（{k < 1 ? "折减" : "加成"}）
              {kIgnored(car) ? "，但本层未找到对应条款，排序按 1.00 处理" : ""}。
            </>
          )}
        </p>
      </section>

      <Statbar car={car} delta={delta} />

      <div
        className="detail-grid"
        style={{
          display: "grid",
          gridTemplateColumns: "minmax(0,1fr) minmax(0,1.15fr)",
          gap: "var(--space-6)",
          alignItems: "start",
          marginTop: "var(--space-6)",
        }}
      >
        <RadarCard car={car} />
        <div>
          <ContributionTable car={car} />
          <HighlightsAndNote car={car} />
        </div>
      </div>

      <SpecSheet car={car} />
      <DimChart car={car} highlights={car.highlights} />
      <ItemGrid breakdown={breakdown} />
      <CarCompare
        cars={compareCars}
        candidates={comparePool}
        onAdd={(cid) => syncGlobal(toggleCompare(compareIds, cid), "add")}
        onRemove={(cid) => syncGlobal(compareIds.filter((x) => x !== cid), "remove")}
        onClear={() => syncGlobal([car.id], "clear")}
      />
      <BasisBlock car={car} breakdown={breakdown} />
      <NearbyCars
        car={car}
        compareIds={compareIds}
        onToggle={(cid) => syncGlobal(toggleCompare(compareIds, cid), "add")}
      />
      <SameSeriesTable
        car={car}
        catalogSeries={catalogSeries}
        compareIds={compareIds}
        onToggle={(cid) => syncGlobal(toggleCompare(compareIds, cid), "add")}
      />
      <NextStep car={car} compareCount={compareCars.length} />
    </div>
  )
}
