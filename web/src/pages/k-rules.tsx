import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion"
import { Link } from "react-router-dom"
import {
  CARS,
  carDetailHref,
  findCarByName,
  K_CLAUSES,
  K_IN_USE,
  K_ON_PROBATION,
} from "@/lib/data"
import { TRIM_BY_SLUG } from "@/lib/site-catalog"
import type { KClause, KProbation } from "@/lib/types"

/**
 * C3 口径统一（队长拍板）：「在用系数」展示落地 K 总（与排行榜 K 列及上游 yaml 一致），
 * 名义条款系数（如 K1b 名义 0.95）只保留在条款解释文字里。
 * 落地值以 cars.json 的实算 k 为准；车↔K 关联按唯一 ID 解析（LG-14），
 * 名称仅用于展示；无唯一命中时回退 JSON 原值，绝不按名称前缀猜测。
 *
 * t9 逐页核对：K 系数 < 1 是折减（danger），>= 1 是加成/不折减（success），
 * 统一走语义色 token；所有展示值都做 null/undefined 兜底，绝不渲染 "undefined"。
 */
function finiteNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value)
}

function textOr(value: string | null | undefined, fallback = "—"): string {
  return typeof value === "string" && value.trim().length > 0 ? value : fallback
}

/**
 * C5 修复（PRD-v4 §4.1）：`k-rules.json` 的 `inUse` 只有 1 条（MG4 437智趣），
 * 但 `cars.json` 里实际 K ≠ 1 的车型有 **12 台**。页面写着「在用系数 1 条」，
 * 与车型页的 K 值自相矛盾。
 *
 * 这里以 cars.json 为真源，列出全部 K ≠ 1 的车型，并标注其条款是否已收录：
 * - 命中条款 → 显示条款号 + 名义系数
 * - 未命中条款 → 显示「条款未收录」，且不写「加成」（8 条条款无一 factor > 1）
 */
type AppliedK = {
  car: string
  k: number
  clauseId: string
  clauseName: string
  clauseFactor: number | null
  documented: boolean
}

function appliedKs(): AppliedK[] {
  return CARS.filter((c) => Math.abs(c.k - 1) > 1e-9)
    .map((c) => {
      const site = c.trimSlug ? TRIM_BY_SLUG.get(c.trimSlug) : undefined
      const raw = site?.kClause
      const id = raw ? (typeof raw === "string" ? raw : raw.id) : ""
      const hit = id ? K_CLAUSES.find((k) => k.id === id) : undefined
      return {
        car: c.name,
        k: Number(c.k.toFixed(4)),
        clauseId: id || "—",
        clauseName: hit?.name ?? "—",
        clauseFactor: typeof hit?.factor === "number" ? hit.factor : null,
        documented: Boolean(hit),
      }
    })
    .sort((a, b) => a.k - b.k)
}

/** 车名展示：仅当能唯一解析且有英文语义 detailPath 时链接，否则纯文本（不产生数字 ID 链接）。 */
function CarName({ name }: { name: string }) {
  const car = findCarByName(name)
  if (!car?.detailPath) {
    return <span className="min-w-0 font-medium break-words">{name}</span>
  }
  return (
    <Link
      to={carDetailHref(car)}
      className="link-inline min-w-0 font-medium break-words underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
    >
      {name}
    </Link>
  )
}

/** K 值展示：折减 < 1 用 danger 色、加成 >= 1 用 success 色；tabular 等宽避免数字跳动。 */
function FactorMark({
  value,
  prefix = "",
  digits = 3,
}: {
  value: number
  prefix?: string
  digits?: number
}) {
  if (!finiteNumber(value)) return null
  return (
    <span
      className={
        "tabular shrink-0 font-heading text-[0.875rem] font-semibold " +
        (value >= 1 ? "text-[var(--color-success)]" : "text-[var(--color-danger)]")
      }
    >
      {prefix}
      {value.toFixed(digits)}
    </span>
  )
}

/** 小标签：方角发丝线，不做胶囊。 */
function Mark({ children, tone = "neutral" }: { children: React.ReactNode; tone?: "neutral" | "warn" }) {
  return (
    <span
      className={
        "tabular inline-flex shrink-0 items-center border px-1.5 py-0.5 text-[0.6875rem] leading-none tracking-[0.06em] uppercase " +
        (tone === "warn"
          ? "border-[var(--color-warning)] text-[var(--color-warning)]"
          : "border-border-strong text-muted-foreground")
      }
    >
      {children}
    </span>
  )
}

function EmptyState({ message }: { message: string }) {
  return (
    <p
      role="status"
      className="border-t border-border py-6 text-[0.875rem] text-muted-foreground"
    >
      {message}
    </p>
  )
}

/** 数据尚未就绪时的加载态：骨架与最终版式同形，避免布局抖动。 */
export function KRulesSkeleton() {
  return (
    <div
      role="status"
      aria-busy="true"
      aria-label="K 系数规则加载中"
      className="mx-auto w-full max-w-[var(--content-max)] px-[var(--content-pad)] py-10"
    >
      <div className="h-9 w-56 animate-pulse bg-muted motion-reduce:animate-none" />
      <div className="mt-8 grid gap-8 border-t border-border pt-6 lg:grid-cols-2">
        <div className="h-32 animate-pulse bg-muted/60 motion-reduce:animate-none" />
        <div className="h-32 animate-pulse bg-muted/60 motion-reduce:animate-none" />
      </div>
      <div className="mt-10 h-56 animate-pulse bg-muted/60 motion-reduce:animate-none" />
    </div>
  )
}

export default function KRulesPage() {
  // 数据由 JSON 静态导入；若模块尚未就绪（极端分包/热更场景）显示加载骨架。
  if (!K_CLAUSES || !K_IN_USE || !K_ON_PROBATION) return <KRulesSkeleton />

  const clauses: KClause[] = Array.isArray(K_CLAUSES) ? K_CLAUSES : []
  const applied: AppliedK[] = appliedKs()
  const probation: KProbation[] = Array.isArray(K_ON_PROBATION) ? K_ON_PROBATION : []

  return (
    <div className="mx-auto w-full max-w-[var(--content-max)] px-[var(--content-pad)] pb-20">
      <header className="border-b-2 border-foreground pt-10 pb-8 sm:pt-14">
        <p className="overline">修正系数 · {clauses.length} 条条款</p>
        <h1
          className="mt-3 font-heading text-[clamp(1.875rem,4vw,2.75rem)] leading-[1.06] font-semibold tracking-[-0.03em] text-balance"
        >
          K 系数规则
        </h1>
        <p className="mt-4 max-w-[62ch] text-[0.9375rem] leading-[1.75] text-muted-foreground">
          K 是修正后密度相对纸面密度的修正系数：修正后密度 = 纸面密度 × K。
          条款按「宣传兑现 / 质量口碑 / 技术代差 / 持有结构 / 能耗负担」分组，
          分子分母约定见页末说明。
        </p>
      </header>

      {/* 在用系数与挂账条款：两栏横排，行式呈现，不用卡片框 */}
      <section
        aria-labelledby="k-in-use-title"
        className="mt-10 grid gap-x-16 gap-y-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]"
      >
        <div className="min-w-0">
          <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-b border-border-strong pb-2">
            <h2
              id="k-in-use-title"
              className="font-heading text-[0.9375rem] font-semibold tracking-[-0.008em]"
            >
              在用系数
            </h2>
            <span className="tabular text-[0.75rem] text-muted-foreground">
              {applied.length} 台
            </span>
          </div>
          <p className="mt-2 text-[0.75rem] leading-[1.6] text-muted-foreground">
            全榜中 K ≠ 1 的车型，共 {applied.length} 台；按 K 值升序。条款号标「—」表示该 K
            取值暂无对应条款记录。
          </p>
          {applied.length === 0 ? (
            <EmptyState message="当前无在用系数记录。" />
          ) : (
            <ul className="mt-1">
              {applied.map((item) => (
                <li
                  key={`${item.car}-${item.k}`}
                  className="min-w-0 border-b border-border py-3"
                >
                  <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1.5">
                    <CarName name={item.car} />
                    <div className="flex min-w-0 flex-wrap items-center gap-2">
                      {item.documented ? (
                        <Mark>{item.clauseId}</Mark>
                      ) : (
                        <Mark tone="warn">条款未收录</Mark>
                      )}
                      <FactorMark value={item.k} prefix="K " />
                    </div>
                  </div>
                  <p className="mt-1.5 max-w-[58ch] text-[0.75rem] leading-[1.65] break-words text-muted-foreground">
                    {item.documented
                      ? `${item.clauseName}（名义 ×${item.clauseFactor?.toFixed(2) ?? "—"}）`
                      : "该 K 取值来自上游批次输入，本页条款库暂无对应记录；数值未改动。"}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="min-w-0">
          <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-b border-border-strong pb-2">
            <h2
              id="k-probation-title"
              className="font-heading text-[0.9375rem] font-semibold tracking-[-0.008em]"
            >
              挂账条款
            </h2>
            <span className="tabular text-[0.75rem] text-muted-foreground">
              {probation.length} 条
            </span>
          </div>
          <p className="mt-2 text-[0.75rem] leading-[1.6] text-muted-foreground">
            已触发但待证据核实，暂不计入。
          </p>
          {probation.length === 0 ? (
            <EmptyState message="当前无挂账条款。" />
          ) : (
            <ul className="mt-1">
              {probation.map((item) => (
                <li
                  key={`${textOr(item.car)}-${textOr(item.clause)}`}
                  className="min-w-0 border-b border-border py-3"
                >
                  <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1.5">
                    <CarName name={textOr(item.car, "未标注车型")} />
                    {textOr(item.clause, "") !== "—" ? (
                      <Mark tone="warn">{textOr(item.clause)}</Mark>
                    ) : null}
                  </div>
                  <p className="mt-1.5 max-w-[58ch] text-[0.75rem] leading-[1.65] break-words text-muted-foreground">
                    待核实：{textOr(item.pending, "证据待补")}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      <section aria-labelledby="k-clauses-title" className="mt-12">
        <div className="border-t-2 border-foreground pt-5">
          <p className="overline">条款</p>
          <h2
            id="k-clauses-title"
            className="mt-2.5 font-heading text-[clamp(1.25rem,2.2vw,1.625rem)] leading-tight font-semibold tracking-[-0.02em]"
          >
            条款全文
          </h2>
          <p className="mt-2.5 max-w-[60ch] text-[0.875rem] leading-[1.7] text-muted-foreground">
            共 {clauses.length} 条，展开查看触发条件与撤销路径。
          </p>
        </div>

        {clauses.length === 0 ? (
          <EmptyState message="当前无可展示的条款。" />
        ) : (
          <Accordion className="mt-4 w-full">
            {clauses.map((clause) => (
              <AccordionItem
                key={textOr(clause.id)}
                value={textOr(clause.id)}
                className="border-b border-border"
              >
                <AccordionTrigger className="min-w-0 py-3.5 hover:no-underline">
                  <span className="flex min-w-0 flex-wrap items-baseline gap-x-3 gap-y-1.5 pr-3 text-left">
                    <span className="tabular shrink-0 font-heading text-[0.75rem] font-semibold tracking-[0.06em] text-muted-foreground uppercase">
                      {textOr(clause.id)}
                    </span>
                    <span className="min-w-0 text-[0.9375rem] font-medium break-words">
                      {textOr(clause.name, "未命名条款")}
                    </span>
                    {finiteNumber(clause.factor) ? (
                      <FactorMark value={clause.factor} prefix="×" digits={2} />
                    ) : Array.isArray(clause.molecularDeduction) &&
                      clause.molecularDeduction.length > 0 ? (
                      <Mark tone="warn">
                        分子扣减 {clause.molecularDeduction.map((d) => d.toFixed(2)).join(" / ")}
                      </Mark>
                    ) : (
                      <Mark tone="warn">否决线预审</Mark>
                    )}
                  </span>
                </AccordionTrigger>
                <AccordionContent>
                  <dl className="grid gap-x-12 gap-y-4 pb-2 sm:grid-cols-2">
                    <div className="min-w-0">
                      <dt className="overline">触发条件</dt>
                      <dd className="mt-1.5 text-[0.8125rem] leading-[1.7] break-words text-muted-foreground">
                        {textOr(clause.trigger, "暂无触发条件说明")}
                      </dd>
                    </div>
                    <div className="min-w-0">
                      <dt className="overline">撤销路径</dt>
                      <dd className="mt-1.5 text-[0.8125rem] leading-[1.7] break-words text-muted-foreground">
                        {textOr(clause.relief, "暂无撤销路径说明")}
                      </dd>
                    </div>
                    {Array.isArray(clause.cases) && clause.cases.length > 0 ? (
                      <div className="min-w-0 sm:col-span-2">
                        <dt className="overline">历史案例</dt>
                        <dd className="mt-1.5 flex flex-wrap gap-x-2 gap-y-1.5">
                          {clause.cases.map((c) => (
                            <span
                              key={c}
                              className="max-w-full border border-border px-2 py-1 text-[0.75rem] leading-snug break-words text-muted-foreground"
                            >
                              {c}
                            </span>
                          ))}
                        </dd>
                      </div>
                    ) : null}
                  </dl>
                </AccordionContent>
              </AccordionItem>
            ))}
          </Accordion>
        )}

        <p className="prose-measure prose-measure-muted mt-6">
          条款说明：「×系数」表示对整条纸面密度做乘法折减；「分子扣减」表示只扣减配置当量的分子部分，
          不影响密度分母；「否决线预审」表示触线车移入出局名单，保留当量、不发布密度。
        </p>
      </section>
    </div>
  )
}
