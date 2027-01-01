import { useState } from "react"
import { Link } from "react-router-dom"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { HighlightBadge } from "@/components/band-badge"
import {
  LB_BUCKETS,
  LB_META,
  entriesInBucket,
  formatSales,
} from "@/lib/leaderboard"
import { CAR_BY_ID, carDetailHref } from "@/lib/data"
import { formatPrice } from "@/lib/model"

/**
 * 新能源销量榜（懂车帝/乘联会 2026-10，四价格段 tab）。
 * 口径红线：覆盖以证据为界（不凑「前100」）；分桶按起售指导价；桶内按10月零售销量降序取前10。
 */
export function SalesLeaderboard() {
  const [activeBucket, setActiveBucket] = useState(LB_BUCKETS[0]?.key ?? "under10")
  const active = LB_BUCKETS.find((b) => b.key === activeBucket) ?? LB_BUCKETS[0]
  const activeRows = active ? entriesInBucket(active.key, 10) : []
  return (
    <div>
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
        <div className="min-w-0">
          <p className="overline">销量 · 2026 年 10 月</p>
          <h2 className="mt-2.5 font-heading text-[clamp(1.25rem,2.2vw,1.625rem)] leading-tight font-semibold tracking-[-0.02em]">
            新能源销量榜
          </h2>
        </div>
        <p className="max-w-[46ch] text-[0.75rem] leading-[1.6] text-muted-foreground">
          {LB_META.coverage}。分桶规则：{LB_META.bucketRule}。{LB_META.coverageNote}
        </p>
      </div>

      <div className="mt-5">
        <Tabs value={activeBucket} onValueChange={setActiveBucket}>
          <TabsList variant="line" className="w-full flex-wrap gap-x-6 border-b border-border pb-0">
            {LB_BUCKETS.map((b) => (
              <TabsTrigger
                key={b.key}
                value={b.key}
                className="min-h-11 gap-1.5 px-0 text-[0.875rem] sm:min-h-9"
              >
                {b.label}
                <span className="tabular text-[0.75rem] text-muted-foreground">{b.count}</span>
              </TabsTrigger>
            ))}
          </TabsList>

          {/* NFR9-A3：每桶「共 N 款 / 展示前 M 款」与「查看全部」入口同屏可见，紧跟 tab 栏，无需滚到表尾 */}
          {active ? (
            <div className="mt-3 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1.5 border-b border-border pb-2 text-[0.75rem] text-muted-foreground">
              <span>
                本桶共 <b className="tabular text-foreground">{active.count}</b> 款有据车型，按 10 月零售销量降序展示前{" "}
                <b className="tabular text-foreground">{activeRows.length}</b> 款。
              </span>
              <Link
                to="/rankings"
                className="inline-flex min-h-9 items-center font-medium text-foreground underline decoration-border-strong underline-offset-4 hover:decoration-foreground"
              >
                查看全部 {active.count} 款
              </Link>
            </div>
          ) : null}

          {LB_BUCKETS.map((b) => {
            const rows = entriesInBucket(b.key, 10)
            return (
              <TabsContent key={b.key} value={b.key} className="mt-0">
                {rows.length === 0 ? (
                  <p className="py-6 text-[0.875rem] text-muted-foreground">
                    该价格段暂无可核数据。
                  </p>
                ) : (
                  <SalesTable rows={rows} />
                )}
              </TabsContent>
            )
          })}
        </Tabs>
      </div>

      <div className="mt-5 max-w-[72ch] border-l-2 border-[var(--color-line-strong)] pl-4">
        <p className="overline">数据来源与口径</p>
        <ul className="mt-2 space-y-1 text-[0.75rem] leading-[1.7] text-muted-foreground">
          {LB_META.sources.map((s) => (
            <li key={s} className="flex gap-2">
              <span aria-hidden="true" className="shrink-0 text-muted-foreground/60">
                ·
              </span>
              <span className="min-w-0">{s}</span>
            </li>
          ))}
        </ul>
        <p className="mt-2 text-[0.75rem] leading-[1.7] text-muted-foreground">{LB_META.disclaimer}</p>
        <p className="mt-2 border-t border-border pt-2 text-[0.75rem] leading-[1.7] text-muted-foreground">
          热度 × 密度：销量榜看「大家买什么」，密度榜看「每万元买到什么」；
          两榜交叉阅读更快锁定「既热又值」的候选，密度只衡量价格效率，不代表整车综合最优。
        </p>
      </div>
    </div>
  )
}

function SalesTable({
  rows,
}: {
  rows: ReturnType<typeof entriesInBucket>
}) {
  return (
    <div>
      <p className="py-1.5 text-[0.6875rem] tracking-[0.08em] text-muted-foreground uppercase lg:hidden" aria-hidden="true">
        ← 左右滑动查看更多列
      </p>
      <div role="region" aria-label="新能源销量榜明细，可横向滚动" tabIndex={0} className="overflow-x-auto">
        <table className="w-full border-collapse text-[0.8125rem]">
          <thead>
            <tr className="border-t-2 border-b border-t-foreground border-b-border text-left">
              <th scope="col" className="px-3 py-2 align-bottom text-[0.6875rem] font-medium tracking-[0.1em] whitespace-nowrap text-muted-foreground uppercase">
                桶内名次
              </th>
              <th scope="col" className="px-3 py-2 align-bottom text-[0.6875rem] font-medium tracking-[0.1em] text-muted-foreground uppercase">
                车系
              </th>
              <th scope="col" className="px-3 py-2 align-bottom text-[0.6875rem] font-medium tracking-[0.1em] whitespace-nowrap text-muted-foreground uppercase">
                10月零售
              </th>
              <th scope="col" className="px-3 py-2 align-bottom text-[0.6875rem] font-medium tracking-[0.1em] whitespace-nowrap text-muted-foreground uppercase">
                价格
              </th>
              <th scope="col" className="px-3 py-2 align-bottom text-[0.6875rem] font-medium tracking-[0.1em] whitespace-nowrap text-muted-foreground uppercase">
                动力
              </th>
              <th scope="col" className="px-3 py-2 align-bottom text-[0.6875rem] font-medium tracking-[0.1em] text-muted-foreground uppercase">
                密度评估
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row, i) => {
              const car = row.evalId ? CAR_BY_ID.get(row.evalId) : undefined
              return (
                <tr key={row.series} className="border-b border-border transition-colors hover:bg-[var(--color-surface-2)]">
                  <td className="tabular px-3 py-2 align-top text-muted-foreground">
                    {String(i + 1).padStart(2, "0")}
                  </td>
                  <td className="max-w-52 px-3 py-2 align-top font-medium">
                    {car ? (
                      <Link
                        to={carDetailHref(car)}
                        className="link-inline underline-offset-4 hover:underline"
                      >
                        {row.series}
                      </Link>
                    ) : (
                      row.series
                    )}
                    {row.note ? (
                      <span
                        className="mt-0.5 block text-[0.75rem] font-normal text-muted-foreground"
                        title={row.powerNote}
                      >
                        {row.note}
                      </span>
                    ) : null}
                  </td>
                  <td className="tabular px-3 py-2 align-top">{formatSales(row.sales)}</td>
                  <td className="tabular px-3 py-2 align-top whitespace-nowrap text-muted-foreground">
                    {row.priceText}
                  </td>
                  <td className="px-3 py-2 align-top text-muted-foreground">{row.powerType}</td>
                  <td className="px-3 py-2 align-top">
                    {car ? (
                      <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
                        <HighlightBadge highlights={car.highlights} max={1} />
                        <span className="tabular text-[0.8125rem] font-semibold">
                          R {car.r.toFixed(2)}
                        </span>
                        <span className="tabular text-[0.75rem] text-muted-foreground">
                          {formatPrice(car.p0)}
                        </span>
                      </span>
                    ) : (
                      <span className="text-[0.75rem] text-muted-foreground">未入评估池</span>
                    )}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}
