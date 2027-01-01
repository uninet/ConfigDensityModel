import evidenceJson from "@/data/item-evidence.json"
import { SITE_CATALOG } from "./site-catalog"

export type EvidenceGrade = "A" | "B" | "△"

type EvidenceFile = {
  version: number
  grades: string
}

const FILE = evidenceJson as unknown as EvidenceFile
const ITEM_INDEX = new Map(SITE_CATALOG.items.map((item, index) => [item.id, index]))
const TRIM_INDEX = new Map<string, number>()
for (const trim of SITE_CATALOG.trims) {
  const items = trim.items
  if (!items || Array.isArray(items)) continue
  const full = SITE_CATALOG.items.every(
    (item) => typeof (items as Record<string, unknown>)[item.id] === "number"
  )
  if (full) TRIM_INDEX.set(trim.slug, TRIM_INDEX.size)
}
const WIDTH = SITE_CATALOG.items.length

export const EVIDENCE_META: Record<EvidenceGrade, { label: string; short: string; hint: string; tone: string }> = {
  A: {
    label: "A · 强证据",
    short: "A 强证据",
    hint: "官方配置表、工信部申报、权威实测等可核查依据",
    tone: "a",
  },
  B: {
    label: "B · 中等证据",
    short: "B 中等证据",
    hint: "单源、经销商口径或保守推定，已做折价",
    tone: "b",
  },
  "△": {
    label: "△ · 弱或未披露",
    short: "△ 弱或未披露",
    hint: "弱证据或来源未披露，按保守口径落分",
    tone: "d",
  },
}

/** 某车型某配置项的逐项证据等级；发布未带逐项分时返回 null。 */
export function evidenceGrade(trimSlug: string | undefined, itemId: string): EvidenceGrade | null {
  if (!trimSlug) return null
  const trimIndex = TRIM_INDEX.get(trimSlug)
  const itemIndex = ITEM_INDEX.get(itemId)
  if (trimIndex === undefined || itemIndex === undefined) return null
  const grade = FILE.grades[trimIndex * WIDTH + itemIndex]
  return grade === "A" || grade === "B" || grade === "△" ? grade : null
}

export function evidenceMeta(grade: EvidenceGrade | null | undefined) {
  return grade
    ? EVIDENCE_META[grade]
    : { label: "未提供证据等级", short: "未提供等级", hint: "该版本没有随发布提供逐项证据等级", tone: "none" }
}
