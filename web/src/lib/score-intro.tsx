/**
 * 得分介绍（A 项）前端只读消费层。
 *
 * 数据源：src/data/score-intros.runtime.json —— 由全量 score-intros.json
 * （backend-dev 从 cars.json 的 dimContributions / 当量 / 纸面密度 / K /
 * 修正密度 / R / highlights 逐字段派生）经 scripts/gen-score-intros-runtime.mjs
 * 投影出运行时真正消费的 5 字段瘦身副本；全量 JSON 仍为构建期数据源，
 * 文案不含编造数值；本模块只做「关联 + 语义化展示」，不改写任何评分字段。
 * C4/RULING-10(b)：segments/dimensions/chain 等字段仅测试与生成期使用，
 * 运行时零消费，故不进入本项目产物（解决 758kB 大 chunk）。
 *
 * 关联口径（实测 276/276 覆盖）：
 *   1) intro.slug === car.trimSlug（精确匹配）
 *   2) 无 trimSlug 的车型：先经 car.trimSlug 反查，再用去括号/去内部标记/
 *      去「限时|权益|先享|指导|单版本」尾缀的唯一化车型名匹配 site-catalog trim。
 *   3) car-detail 页直接用 car.id → intro.id（276/276 精确）。
 * 唯一化名若命中 0 或多个候选，一律返回 undefined，绝不猜测（LG-14 口径）。
 */
import scoreIntrosJson from "@/data/score-intros.runtime.json"
import carsJson from "@/data/cars.json"
import { findSiteTrim, TRIM_BY_SLUG } from "@/lib/site-catalog"

/**
 * 运行时瘦身投影的 intro 形状（C4/RULING-10(b)）。
 * 只保留关联键（id/slug/name）与展示字段（text/autohomeUrl）。
 * 全量 ScoreIntro 的 segments/dimensions/chain/topDimension/rank/
 * hasCompleteData 在运行时与展示中均无消费者，已裁出投影，
 * 故本 interface 不再声明它们（避免 TS 残留对不存在字段的强依赖）。
 */
export interface ScoreIntro {
  id: string
  name: string
  slug: string | null
  text: string
  autohomeUrl: string
}

type IntroDoc = {
  modelVersion: string
  anchor: number
  count: number
  intros: ScoreIntro[]
}
type CarLink = { id: string; trimSlug?: string | null }

const doc = scoreIntrosJson as unknown as IntroDoc
const cars = (carsJson as unknown as { cars: CarLink[] }).cars

export const SCORE_INTROS: ScoreIntro[] = doc.intros
export const SCORE_INTRO_ANCHOR = doc.anchor

const BY_ID = new Map(SCORE_INTROS.map((i) => [i.id, i]))
const BY_SLUG = new Map(
  SCORE_INTROS.filter((i): i is ScoreIntro & { slug: string } => !!i.slug).map((i) => [i.slug, i]),
)
const CAR_BY_TRIM_SLUG = new Map(
  cars.filter((c) => !!c.trimSlug).map((c) => [c.trimSlug as string, c]),
)

/** 与 site-catalog.cleanDisplay 同口径，另去括号备注与促销尾缀，仅用于关联键。 */
export function normalizeIntroName(value: string): string {
  return value
    .replace(/[（(][^）)]*[）)]/g, "")
    .replace(/[△▲]/g, "")
    .replace(/(限时|权益|先享|指导|单版本)$/u, "")
    .replace(/\s+/g, " ")
    .trim()
}

const BY_NAME: Map<string, ScoreIntro> = (() => {
  const groups = new Map<string, ScoreIntro[]>()
  for (const intro of SCORE_INTROS) {
    const key = normalizeIntroName(intro.name)
    const group = groups.get(key) ?? []
    group.push(intro)
    groups.set(key, group)
  }
  const unique = new Map<string, ScoreIntro>()
  for (const [key, group] of groups) {
    if (group.length === 1) unique.set(key, group[0])
  }
  return unique
})()

/** car-detail 页：按 car.id 精确取介绍（276/276）。 */
export function introForCarId(id: string | undefined): ScoreIntro | undefined {
  return id ? BY_ID.get(id) : undefined
}

/**
 * trim/series 页：按 trim slug 取介绍。
 * 精确 slug → car.trimSlug 反查 → 唯一化名称兜底；不命中即不展示，绝不猜测。
 */
export function introForTrimSlug(slug: string | undefined): ScoreIntro | undefined {
  if (!slug) return undefined
  const direct = BY_SLUG.get(slug)
  if (direct) return direct

  // Semantic slugs supersede legacy scoring slugs; resolve back through the
  // car's preserved legacyTrimSlug so pre-existing score-intro JSON still links.
  const legacy = findSiteTrim(slug)?.legacySlug
  const car = CAR_BY_TRIM_SLUG.get(slug) ?? (legacy ? CAR_BY_TRIM_SLUG.get(legacy) : undefined)
  if (car) {
    const viaCar = BY_ID.get(car.id)
    if (viaCar) return viaCar
  }

  const trim = TRIM_BY_SLUG.get(slug)
  if (trim) {
    const viaName = BY_NAME.get(normalizeIntroName(trim.name))
    if (viaName) return viaName
  }
  return undefined
}

/**
 * 语义化「得分介绍」区块：正文与数列全部来自数据文件，页面中为可抓取的
 * 可见文本（非 title/aria-label 悬浮、非图片），对 SSR 预渲染同样成立。
 */
export function ScoreIntroSection({
  intro,
  headingId,
}: {
  intro: ScoreIntro
  headingId?: string
}) {
  const id = headingId ?? `score-intro-${intro.id}`
  return (
    <section
      aria-labelledby={id}
      className="space-y-3 rounded-lg border-l-2 border-primary/40 bg-muted/20 py-3 pl-4 pr-3 sm:py-4 sm:pl-5 sm:pr-4"
    >
      <div className="space-y-1">
        <h2 id={id} className="font-heading text-base font-semibold sm:text-lg">
          {intro.name} · 得分介绍
        </h2>
        <p className="text-xs leading-relaxed text-muted-foreground">
          以下解读由评分数据逐字段生成（七维得分/权重/贡献 → 当量 → 纸面密度 → K →
          修正密度 → R），非人工撰写；数值口径与页面评分链一致。
        </p>
      </div>

      <p
        data-testid="score-intro-text"
        className="text-sm leading-7 text-foreground sm:leading-8"
      >
        {intro.text}
      </p>

      <p className="text-xs leading-relaxed text-muted-foreground">
        公开参数核对：
        <a
          href={intro.autohomeUrl}
          target="_blank"
          rel="nofollow noopener noreferrer"
          className="link-inline underline underline-offset-4 hover:text-foreground"
        >
          在汽车之家查询 {intro.name}
        </a>
      </p>
    </section>
  )
}
