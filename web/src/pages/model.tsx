import {
  Table,
  TableBody,
  TableCaption,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { ANCHOR, BASELINE_VERSION, DATA_AS_OF, DATA_SNAPSHOT_VERSION, DIMENSIONS, MODEL_VERSION, RELEASE_ID, WEIGHT_ITEMS } from "@/lib/data"
import { chainExpr, CHAIN_STEPS } from "@/lib/model"

const DIM_ITEMS = WEIGHT_ITEMS.reduce<Record<string, typeof WEIGHT_ITEMS>>(
  (acc, item) => {
    const dim = item.id.charAt(0)
    ;(acc[dim] ??= []).push(item)
    return acc
  },
  {}
)

/**
 * t13 逐页核对：统一百分比精度——整数不带小数、非整数保留 1 位，
 * 避免「19%」与「19.0%」混排造成精度不一致的观感。
 */
function formatPercent(value: number): string {
  const rounded = Math.round(value * 10) / 10
  return `${Number.isInteger(rounded) ? rounded : rounded.toFixed(1)}%`
}

/**
 * 占比可视化条：数值文本已是唯一可访问真源，条本身是冗余装饰 → aria-hidden，
 * 不叠加 progressbar/meter 语义。填充用 --color-primary、轨道用 --color-primary-soft，
 * 两者对比度 5.69:1 ≥ 非文本图形 3:1（AA）。方角细条，与刊物式排版一致。
 */
function WeightBar({ percent }: { percent: number }) {
  const width = Math.max(0, Math.min(100, percent))
  return (
    <span
      aria-hidden="true"
      className="mt-1.5 block h-[3px] w-full overflow-hidden bg-[var(--color-primary-soft)]"
    >
      <span className="block h-full bg-[var(--color-primary)]" style={{ width: `${width}%` }} />
    </span>
  )
}

export default function ModelPage() {
  const totalWeight = DIMENSIONS.reduce((s, d) => s + d.weight, 0)

  return (
    <div className="mx-auto w-full max-w-[var(--content-max)] px-[var(--content-pad)] pb-20">
      <header className="border-b-2 border-foreground pt-10 pb-8 sm:pt-14">
        <p className="overline">
          评价模型 · {MODEL_VERSION} · 数据时点 {DATA_AS_OF}
          <span data-testid="release-versions" style={{ display: "block" }}>
            基准 {BASELINE_VERSION} · 数据快照 {DATA_SNAPSHOT_VERSION} · 发布 {RELEASE_ID}
          </span>
        </p>
        <h1
          id="model-heading"
          className="mt-3 font-heading text-[clamp(1.875rem,4vw,2.75rem)] leading-[1.06] font-semibold tracking-[-0.03em] text-balance"
        >
          模型权重
        </h1>
        <p className="mt-4 max-w-[62ch] text-[0.9375rem] leading-[1.75] text-muted-foreground">
          密度选车 DensityPick {MODEL_VERSION} 的 {DIMENSIONS.length} 维权重与{" "}
          {WEIGHT_ITEMS.length} 项条目权重。维度权重合计 {formatPercent(totalWeight)}，
          条目权重按所属维度汇总。
        </p>
        <p className="tabular mt-3 max-w-[62ch] text-[0.8125rem] leading-[1.7] text-muted-foreground">
          {chainExpr(CHAIN_STEPS[0], ANCHOR)} · 基准锚 {ANCHOR}
        </p>
      </header>

      <section aria-labelledby="weights-table-heading" className="mt-10">
        <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
          <div>
            <p className="overline">维度</p>
            <h2
              id="weights-table-heading"
              className="mt-2.5 font-heading text-[clamp(1.25rem,2.2vw,1.625rem)] leading-tight font-semibold tracking-[-0.02em]"
            >
              七维权重
            </h2>
          </div>
          <p className="tabular text-[0.75rem] text-muted-foreground">
            合计 {formatPercent(totalWeight)} · {WEIGHT_ITEMS.length} 项条目
          </p>
        </div>
        <div className="mt-5">
          <Table label="七维权重表：维度、权重、占比与条目数">
            <TableCaption>
              七个维度权重合计 {formatPercent(totalWeight)}；条形为该维度权重在合计中的份额，条目数为该维度下的条目数量。
            </TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead className="w-14">代号</TableHead>
                <TableHead>维度</TableHead>
                <TableHead className="w-[42%]">权重</TableHead>
                <TableHead className="w-20 text-right">条目数</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {DIMENSIONS.map((dim) => {
                const share = (dim.weight / totalWeight) * 100
                return (
                  <TableRow key={dim.id}>
                    <th
                      scope="row"
                      className="tabular px-3 py-2 text-left align-middle font-heading text-[0.875rem] font-semibold"
                    >
                      {dim.id}
                    </th>
                    <TableCell className="text-[0.875rem] font-medium">{dim.name}</TableCell>
                    {/* T13：原「权重」与「占比」两列在七行里数值完全相同——因为
                        weights.json 的 dimensions 权重合计就是 100，
                        share = weight/totalWeight*100 恒等于 weight。
                        用户看到「19% | 19%」会以为算重了。合并为一列 + 条形直观表达。 */}
                    <TableCell>
                      <span className="tabular block text-[0.875rem] font-semibold">
                        {formatPercent(dim.weight)}
                      </span>
                      <WeightBar percent={share} />
                    </TableCell>
                    <TableCell className="tabular text-right text-muted-foreground">
                      {DIM_ITEMS[dim.id]?.length ?? 0}
                    </TableCell>
                  </TableRow>
                )
              })}
            </TableBody>
          </Table>
        </div>
      </section>

      <section aria-labelledby="weight-items-heading" className="mt-12">
        <div className="border-t-2 border-foreground pt-5">
          <p className="overline">条目</p>
          <h2
            id="weight-items-heading"
            className="mt-2.5 font-heading text-[clamp(1.25rem,2.2vw,1.625rem)] leading-tight font-semibold tracking-[-0.02em]"
          >
            条目权重明细
          </h2>
          <p className="mt-2.5 max-w-[60ch] text-[0.875rem] leading-[1.7] text-muted-foreground">
            {WEIGHT_ITEMS.length} 项条目按维度归组，条目分加权平均得到维度分。
          </p>
        </div>

        <div className="mt-6 grid gap-x-16 gap-y-10 lg:grid-cols-2">
          {DIMENSIONS.map((dim) => (
            <section key={dim.id} aria-labelledby={`dim-${dim.id}`}>
              <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-b border-border-strong pb-2">
                <h3
                  id={`dim-${dim.id}`}
                  className="font-heading text-[0.9375rem] font-semibold tracking-[-0.008em]"
                >
                  <span className="tabular mr-2 text-muted-foreground">{dim.id}</span>
                  {dim.name}
                </h3>
                <span className="tabular text-[0.75rem] text-muted-foreground">
                  维度权重 {formatPercent(dim.weight)} · {DIM_ITEMS[dim.id]?.length ?? 0} 项
                </span>
              </div>
              <ul className="mt-1">
                {(DIM_ITEMS[dim.id] ?? []).map((item) => (
                  <li
                    key={item.id}
                    className="flex items-baseline justify-between gap-4 border-b border-border py-2"
                  >
                    <span className="min-w-0 text-[0.8125rem]">
                      <span className="tabular mr-1.5 text-[0.75rem] text-muted-foreground">
                        {item.id}
                      </span>
                      {item.name}
                    </span>
                    <span className="tabular shrink-0 text-[0.8125rem] text-muted-foreground">
                      {item.weight}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      </section>

      <section aria-labelledby="weight-source-heading" className="mt-12">
        <div className="border-t-2 border-foreground pt-5">
          <p className="overline">来源</p>
          <h2
            id="weight-source-heading"
            className="mt-2.5 font-heading text-[clamp(1.25rem,2.2vw,1.625rem)] leading-tight font-semibold tracking-[-0.02em]"
          >
            权重来源与更新
          </h2>
        </div>
        <div className="prose-measure prose-measure-muted mt-4 space-y-3">
          <p>
            本页 {DIMENSIONS.length} 个维度、{WEIGHT_ITEMS.length} 项条目及其权重来自评价模型的权重配置，
            页面随配置一同更新，不单独维护另一份文案；维度权重合计 {formatPercent(totalWeight)}。
          </p>
          <p>
            权重来自个人研究性质的开源评价模型，按「用密度这把尺子选车」的目的设定，
            非官方标准；每条证据的来源与分级见「方法与口径」页，版本随 {MODEL_VERSION} 数据时点{" "}
            {DATA_AS_OF} 一并发布。
          </p>
        </div>
      </section>
    </div>
  )
}
