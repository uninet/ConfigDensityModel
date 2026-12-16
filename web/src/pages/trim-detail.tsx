import { Link, useParams } from "react-router-dom"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import NotFoundPage from "@/pages/not-found"
import { BandBadge, HighlightBadge } from "@/components/band-badge"
import { introForTrimSlug, ScoreIntroSection } from "@/lib/score-intro"
import { ANCHOR } from "@/lib/data"
import {
  DIM_META,
  ITEMS_BY_DIM,
  K_BY_ID,
  SITE_CATALOG,
  cleanDisplay,
  findSiteTrim,
  isScoredTrim,
  seriesHref,
  trimsForSeries,
  pendingForSeries,
  trimHref,
  SERIES_BY_KEY,
  SERIES_BY_SLUG,
  toFixed,
  type SiteDimId,
} from "@/lib/site-catalog"

/**
 * 返回车系链接：一律走 seriesHref() 的英文 detailPath（形如 /series/{english-slug}），
 * 绝不拼接 /series/{pinyin-key} 或数字 ID。语义 slug 与历史 key 都做解析。
 */
function backToSeriesHref(keyOrSlug: string | undefined): string {
  if (!keyOrSlug) return "/series"
  const s = SERIES_BY_SLUG.get(keyOrSlug) ?? SERIES_BY_KEY.get(keyOrSlug)
  return s ? seriesHref(s) : "/series"
}

/** cleanDisplay 后再去掉数据里的内部不确定标记（△/▲），避免正文出现 △ 符号。 */
function displayText(s: string | null | undefined): string {
  return cleanDisplay(s).replace(/[△▲]/g, "").trim()
}

/** 版本详情：承接静态站 276 个 trim 页——四步链 + 7 维 30 项拆解 + K 条款 + 证据链。 */
export default function TrimDetailPage() {
  const { id = "", seriesSlug, trimSlug } = useParams()
  const entry = findSiteTrim(trimSlug ?? id)
  if (!entry) return <NotFoundPage />
  const entrySeries =
    (seriesSlug ? (SERIES_BY_SLUG.get(seriesSlug) ?? SERIES_BY_KEY.get(seriesSlug)) : undefined) ??
    SERIES_BY_KEY.get(entry.series ?? "")
  const seriesBackHref = entrySeries ? seriesHref(entrySeries) : backToSeriesHref(entry.series)

  // T07-F1：待补版本页要有实质正文（台账验收 mainTextLen > 200），
  // 但每一句都必须来自 site-catalog.json 的既有字段，不得编造价格/参数缺口。
  if (!isScoredTrim(entry)) {
    const siblings = pendingForSeries(entry.series ?? "").filter((p) => p.slug !== entry.slug)
    const scored = entry.series ? trimsForSeries(entry.series) : []
    return (
      <div className="mx-auto w-full max-w-[var(--content-max)] px-[var(--content-pad)] pb-20">
        <nav aria-label="面包屑" className="pt-6">
          <ol className="flex flex-wrap items-center gap-1.5 text-[0.75rem] text-muted-foreground">
            <li>
              <Link to="/" className="link-inline hover:text-foreground hover:underline">
                总览
              </Link>
            </li>
            <li aria-hidden="true">/</li>
            <li>
              <Link to="/series" className="link-inline hover:text-foreground hover:underline">
                车系目录
              </Link>
            </li>
            <li aria-hidden="true">/</li>
            <li>
              <Link to={seriesBackHref} className="link-inline hover:text-foreground hover:underline">
                {entrySeries ? displayText(entrySeries.name) : "车系"}
              </Link>
            </li>
            <li aria-hidden="true">/</li>
            <li className="min-w-0 max-w-full truncate font-medium text-foreground" aria-current="page">
              {displayText(entry.name)}
            </li>
          </ol>
        </nav>

        <header className="mt-8 border-b-2 border-foreground pb-8">
          <p className="overline">
            待补版本 · 暂不评分{entrySeries ? ` · ${displayText(entrySeries.name)}` : ""}
          </p>
          <h1 className="mt-3 font-heading text-[clamp(1.75rem,3.8vw,2.75rem)] leading-[1.06] font-semibold tracking-[-0.03em] text-balance">
            {displayText(entry.name)}
          </h1>
          <p className="mt-5 max-w-[62ch] text-[0.9375rem] leading-[1.75] text-muted-foreground">
            {displayText(entry.name)}属于{entrySeries ? displayText(entrySeries.name) : displayText(entry.series)}车系，
            当前列为待补版本：{displayText(entry.note) || "参数尚未完全披露"}。
            由于官方配置表未逐项公布，该版本不参与配置密度评分、不进入任何排行榜，
            R 指数与已核实亮点均为空值，以免用不完整数据得出可比较的结论。
          </p>
          <p className="mt-3 max-w-[62ch] text-[0.9375rem] leading-[1.75] text-muted-foreground">
            补全所需的信息包括该版本完整的七维三十五项公开参数与官方指导价；
            数据回填后将按与其他版本完全相同的口径重新计算：当量加权求和、除以指导价得纸面密度、
            乘 K 系数得修正密度、再除以 ${ANCHOR} 的市场基准锚得 R 指数。评分口径与权重在
            <Link
              to="/method"
              className="link-inline mx-1 text-foreground underline decoration-border-strong underline-offset-4 hover:decoration-foreground"
            >
              方法与口径
            </Link>
            页完整披露，可自行复算。
          </p>
        </header>

        <section aria-labelledby="data-state-heading" className="mt-10">
          <div className="border-t-2 border-foreground pt-5">
            <p className="overline">数据状态</p>
            <h2
              id="data-state-heading"
              className="mt-2.5 font-heading text-[clamp(1.25rem,2.2vw,1.625rem)] leading-tight font-semibold tracking-[-0.02em]"
            >
              公开来源，未经官方配置表逐项核对
            </h2>
          </div>
          <dl className="mt-5 grid gap-x-12 gap-y-3 sm:grid-cols-2">
            <Field label="待补说明" value={displayText(entry.note) || "—"} />
            <Field label="信息来源" value={displayText(entry.source) || "—"} />
            <Field label="动力类型" value={displayText(entry.energy) || "—"} />
            <Field
              label="所属车系"
              value={
                entrySeries
                  ? `${displayText(entrySeries.name)}（${displayText(entrySeries.englishName)}）`
                  : displayText(entry.series)
              }
            />
          </dl>
        </section>

        {scored.length > 0 ? (
          <section aria-labelledby="siblings-scored-heading" className="mt-12">
            <div className="border-t-2 border-foreground pt-5">
              <p className="overline">横向参照</p>
              <h2
                id="siblings-scored-heading"
                className="mt-2.5 font-heading text-[clamp(1.25rem,2.2vw,1.625rem)] leading-tight font-semibold tracking-[-0.02em]"
              >
                同车系已评分版本
              </h2>
              <p className="mt-2.5 max-w-[60ch] text-[0.875rem] leading-[1.7] text-muted-foreground">
                该车系已有 {scored.length} 个版本完成评分，可作为横向参照：
                其中修正密度最高的为{" "}
                {displayText(scored.slice().sort((a, b) => b.density - a.density)[0]?.name)}。
              </p>
            </div>
            <ul className="mt-4 grid grid-cols-[minmax(0,1fr)] gap-x-10 sm:grid-cols-2">
              {scored
                .slice()
                .sort((a, b) => b.r - a.r)
                .map((t) => (
                  <li key={t.slug} className="border-b border-border">
                    <Link
                      to={trimHref(t)}
                      className="group flex items-baseline justify-between gap-4 py-2.5 focus-visible:rounded-sm focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
                    >
                      <span className="min-w-0 truncate text-[0.875rem] font-medium group-hover:underline group-hover:underline-offset-4">
                        {displayText(t.name)}
                      </span>
                      <span className="tabular shrink-0 text-[0.8125rem] text-muted-foreground">
                        R {toFixed(t.r, 2)}
                      </span>
                    </Link>
                  </li>
                ))}
            </ul>
          </section>
        ) : null}

        {siblings.length > 0 ? (
          <section aria-labelledby="siblings-pending-heading" className="mt-12">
            <div className="border-t-2 border-foreground pt-5">
              <p className="overline">同类进度</p>
              <h2
                id="siblings-pending-heading"
                className="mt-2.5 font-heading text-[clamp(1.25rem,2.2vw,1.625rem)] leading-tight font-semibold tracking-[-0.02em]"
              >
                同车系其他待补版本
              </h2>
              <p className="mt-2.5 max-w-[60ch] text-[0.875rem] leading-[1.7] text-muted-foreground">
                {entrySeries ? displayText(entrySeries.name) : "该"}车系还有 {siblings.length} 个版本同样待补，
                它们的参数披露进度不同，补全后会一并纳入评分。
              </p>
            </div>
            <ul className="mt-4 grid grid-cols-[minmax(0,1fr)] gap-x-10 sm:grid-cols-2">
              {siblings.map((p) => (
                <li key={p.slug} className="border-b border-border">
                  <Link
                    to={trimHref(p)}
                    className="group flex items-baseline justify-between gap-4 py-2.5 focus-visible:rounded-sm focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
                  >
                    <span className="min-w-0 truncate text-[0.875rem] font-medium group-hover:underline group-hover:underline-offset-4">
                      {displayText(p.name)}
                    </span>
                    <span className="shrink-0 text-[0.6875rem] tracking-[0.1em] text-muted-foreground uppercase">
                      待补
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        ) : null}
      </div>
    )
  }

  const trim = entry
  const kClauseId = typeof trim.kClause === "string" ? trim.kClause : trim.kClause?.id
  const kClause = kClauseId ? K_BY_ID.get(kClauseId) : null
  const dimIds = Object.keys(trim.dims) as SiteDimId[]
  const intro = introForTrimSlug(id)

  return (
    <div className="mx-auto w-full max-w-[var(--content-max)] px-[var(--content-pad)] pb-20">
      <nav aria-label="面包屑" className="pt-6">
        <ol className="flex flex-wrap items-center gap-1.5 text-[0.75rem] text-muted-foreground">
          <li>
            <Link to="/" className="link-inline hover:text-foreground hover:underline">
              总览
            </Link>
          </li>
          <li aria-hidden="true">/</li>
          <li>
            <Link to="/series" className="link-inline hover:text-foreground hover:underline">
              车系目录
            </Link>
          </li>
          <li aria-hidden="true">/</li>
          <li>
            <Link to={seriesBackHref} className="link-inline hover:text-foreground hover:underline">
              {entrySeries ? displayText(entrySeries.name) : "车系"}
            </Link>
          </li>
          <li aria-hidden="true">/</li>
          <li className="min-w-0 max-w-full truncate font-medium text-foreground" aria-current="page">
            {displayText(trim.name)}
          </li>
        </ol>
      </nav>

      <header className="mt-8 border-b-2 border-foreground pb-8">
        <p className="overline">
          {trim.energy} · 全榜第 {trim.rank ?? "—"} 名
          {entrySeries ? ` · ${displayText(entrySeries.name)}` : ""}
        </p>
        <h1 className="mt-3 font-heading text-[clamp(1.75rem,3.8vw,2.75rem)] leading-[1.06] font-semibold tracking-[-0.03em] text-balance">
          {displayText(trim.name)}
        </h1>
        <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-2">
          <BandBadge car={trim} />
          <HighlightBadge highlights={trim.highlights} max={2} />
        </div>
        <p className="mt-5 max-w-[62ch] text-[0.9375rem] leading-[1.75] text-muted-foreground">
          {displayText(trim.note)}
        </p>
      </header>

      {/* 四步评分链：横向四格，只留上墨线与左侧留白，不做卡片 */}
      <section aria-labelledby="chain-heading" className="mt-10">
        <h2 id="chain-heading" className="overline">
          四步评分链
        </h2>
        <ol className="mt-4 grid grid-cols-2 gap-x-8 gap-y-6 border-t border-border pt-5 sm:grid-cols-4">
          <ChainStep label="① 当量" value={toFixed(trim.equivalent, 2)} hint="7 维 30 项加权求和 ÷ 100" />
          <ChainStep
            label="② 纸面密度"
            value={toFixed(trim.paperDensity, 3)}
            hint={`当量 ÷ 指导价 ${toFixed(trim.p0, 2)} 万`}
          />
          <ChainStep
            label="③ 修正密度"
            value={toFixed(trim.density, 3)}
            hint={`乘 K ${toFixed(trim.k, 3)}（质量/兑现系数）`}
          />
          <ChainStep label="④ R 指数" value={toFixed(trim.r, 2)} hint={`修正密度 ÷ 基准锚 ${ANCHOR}`} accent />
        </ol>
      </section>

      {intro ? (
        <div className="mt-12">
          <ScoreIntroSection intro={intro} headingId="trim-score-intro-heading" />
        </div>
      ) : null}

      {kClause ? (
        <section aria-labelledby="k-clause-heading" className="mt-12">
          <div className="border-t-2 border-foreground pt-5">
            <p className="overline">系数依据</p>
            <h2
              id="k-clause-heading"
              className="mt-2.5 font-heading text-[clamp(1.25rem,2.2vw,1.625rem)] leading-tight font-semibold tracking-[-0.02em]"
            >
              适用的 K 系数条款
            </h2>
            <p className="mt-2 font-heading text-[1.0625rem] leading-snug font-semibold">
              {displayText(kClause.name)}
            </p>
          </div>
          <dl className="mt-5 grid gap-x-12 gap-y-3 sm:grid-cols-2">
            <Field label="触发条件" value={displayText(kClause.trigger)} />
            <Field label="豁免条款" value={displayText(kClause.relief)} />
          </dl>
        </section>
      ) : null}

      <section aria-labelledby="dims-heading" className="mt-12">
        <div className="border-t-2 border-foreground pt-5">
          <p className="overline">逐项拆解</p>
          <h2
            id="dims-heading"
            className="mt-2.5 font-heading text-[clamp(1.25rem,2.2vw,1.625rem)] leading-tight font-semibold tracking-[-0.02em] text-balance"
          >
            7 维 30 项逐项拆解
          </h2>
          <p className="mt-2.5 max-w-[60ch] text-[0.875rem] leading-[1.7] text-muted-foreground">
            每个维度的项目得分来自公开配置表，按维度权重加权后汇总为当量。项目得分为 0–10 分，括号内为该项目的评分依据。
          </p>
        </div>
        <div className="mt-6 grid gap-x-16 gap-y-8 lg:grid-cols-2">
          {dimIds.map((dim) => (
            <div key={dim}>
              <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-b border-border-strong pb-2">
                <h3 className="font-heading text-[0.9375rem] font-semibold tracking-[-0.008em]">
                  <span className="mr-2 text-muted-foreground">{dim}</span>
                  {DIM_META[dim]?.name ?? "维度"}
                </h3>
                <span className="tabular text-[0.75rem] text-muted-foreground">
                  权重 {DIM_META[dim]?.weight ?? "—"}% · 得分{" "}
                  <span className="font-semibold text-foreground">{toFixed(trim.dims[dim], 2)}</span>
                </span>
              </div>
              <Table label={`${dim} · ${DIM_META[dim]?.name ?? "维度"} 逐项得分`} density="compact">
                <TableHeader>
                  <TableRow>
                    <TableHead scope="col">项目</TableHead>
                    <TableHead scope="col" className="text-right">
                      得分
                    </TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {(ITEMS_BY_DIM.get(dim) ?? []).map((item) => {
                    const val = Array.isArray(trim.items)
                      ? (trim.items as { dim: string; value: number; source: string }[]).find(
                          (row) => row.dim === item.dim,
                        )?.value
                      : (trim.items as Record<string, number>)[item.id]
                    const basis = displayText(SITE_CATALOG.meta.itemBasis?.[item.id])
                    return (
                      <TableRow key={item.id}>
                        <TableCell className="whitespace-normal">
                          <span className="tabular mr-1.5 text-[0.75rem] text-muted-foreground">
                            {item.id}
                          </span>
                          <span className="text-[0.8125rem]">{item.name}</span>
                          {basis ? (
                            <span className="mt-0.5 block text-[0.75rem] leading-[1.5] text-muted-foreground">
                              {basis}
                            </span>
                          ) : null}
                        </TableCell>
                        <TableCell className="tabular text-right align-top">
                          {toFixed(val, 1)}
                        </TableCell>
                      </TableRow>
                    )
                  })}
                </TableBody>
              </Table>
            </div>
          ))}
        </div>
      </section>

      <section aria-labelledby="evidence-heading" className="mt-12">
        <div className="border-t-2 border-foreground pt-5">
          <p className="overline">来源</p>
          <h2
            id="evidence-heading"
            className="mt-2.5 font-heading text-[clamp(1.25rem,2.2vw,1.625rem)] leading-tight font-semibold tracking-[-0.02em] text-balance"
          >
            证据链
          </h2>
        </div>
        <ol className="mt-5">
          {trim.evidenceDocs.map((doc, i) => (
            <li
              key={i}
              className="flex gap-4 border-b border-border py-2.5 text-[0.8125rem] leading-[1.65] text-muted-foreground"
            >
              <span className="tabular shrink-0 text-[0.75rem] text-muted-foreground/70">
                {String(i + 1).padStart(2, "0")}
              </span>
              <span className="min-w-0">{displayText(doc)}</span>
            </li>
          ))}
        </ol>
      </section>
    </div>
  )
}

function ChainStep({
  label,
  value,
  hint,
  accent = false,
}: {
  label: string
  value: string
  hint: string
  accent?: boolean
}) {
  return (
    <li className="min-w-0">
      <p className="text-[0.75rem] text-muted-foreground">{label}</p>
      <p
        className={
          "tabular mt-1 font-heading text-[1.5rem] leading-none font-semibold tracking-[-0.02em] " +
          (accent ? "text-[var(--color-primary)]" : "")
        }
      >
        {value}
      </p>
      <p className="mt-2 text-[0.75rem] leading-[1.55] text-muted-foreground">{hint}</p>
    </li>
  )
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0 border-b border-border pb-2.5">
      <dt className="overline">{label}</dt>
      <dd className="mt-1.5 text-[0.875rem] leading-[1.65] text-foreground">{value}</dd>
    </div>
  )
}
