import dictJson from "@/data/i18n-en.json"
import catalogJson from "@/data/site-catalog.json"
import type { DimId } from "./types"

type Dict = {
  dims: Record<string, string>
  items: Record<string, string>
  rBands: Record<string, string>
  priceBands: Record<string, string>
  energy: Record<string, string>
  specGroups: Record<string, string>
  specSubgroups: Record<string, string>
  specLabels: Record<string, string>
  specValues: Record<string, string>
  carNames: Record<string, string>
  carIdNames: Record<string, string>
}

const DICT = dictJson as unknown as Dict

const VALUE_PHRASES: Array<[RegExp, string]> = [
  [/前标配\/后标配/g, "Front std / Rear std"],
  [/主标配\/副标配/g, "Driver std / Passenger std"],
  [/主驾驶\+照明灯、副驾驶\+照明灯/g, "Driver + passenger with lights"],
  [/磷酸铁锂电池/g, "LFP battery"],
  [/三元锂电池/g, "NMC battery"],
  [/分钟/g, " min"],
  [/标配/g, "std"],
  [/选装/g, "opt"],
  [/比亚迪/g, "BYD"],
  [/宁德时代/g, "CATL"],
  [/中创新航/g, "CALB"],
  [/国轩高科/g, "Gotion"],
  [/欣旺达/g, "Sunwoda"],
  [/蜂巢能源/g, "SVOLT"],
  [/亿纬锂能/g, "EVE"],
  [/弗迪/g, "FinDreams"],
  [/高通/g, "Qualcomm"],
  [/英伟达/g, "NVIDIA"],
  [/地平线/g, "Horizon Robotics"],
  [/禾赛/g, "Hesai"],
  [/速腾聚创/g, "RoboSense"],
  [/华为/g, "Huawei"],
]

const SLUG_ACRONYMS = new Set(["ev", "dm", "phev", "bev", "erev", "awd", "rwd", "fwd", "suv", "gt"])

function fallbackFromSlug(slug: string): string {
  const cleaned = slug.replace(/[{}]/g, "").replace(/[^A-Za-z0-9-]/g, "-")
  const out = cleaned
    .split("-")
    .filter(Boolean)
    .map((word) =>
      SLUG_ACRONYMS.has(word.toLowerCase()) || /^\d/.test(word) ? word.toUpperCase() : word[0].toUpperCase() + word.slice(1),
    )
    .join(" ")
  return out || "Model"
}

function clean(value: string): string {
  return value.replace(/\{\{[^}]*\}\}/g, "").replace(/\s+/g, " ").trim()
}

export function carNameEn(slugOrId: string, fallbackSlug?: string): string {
  const hit = clean(DICT.carNames[slugOrId] ?? DICT.carIdNames[slugOrId] ?? "")
  return hit || fallbackFromSlug(fallbackSlug ?? slugOrId)
}

export function dimLabelEn(id: DimId | string): string {
  return DICT.dims[id] ?? `Dimension ${id}`
}

export function itemLabelEn(id: string): string {
  return DICT.items[id] ?? `Item ${id}`
}

export function rBandLabelEn(id: string, zhLabel?: string): string {
  if (DICT.rBands[id]) return DICT.rBands[id]
  const byZh: Record<string, string> = {
    超值区: "Best Value",
    优秀: "Excellent",
    正常: "Fair",
    偏低: "Below Par",
    低配感: "Low Value",
  }
  return (zhLabel && byZh[zhLabel]) || "Unrated"
}

export function priceBandLabelEn(id: string): string {
  return DICT.priceBands[id] ?? "All price bands"
}

export function energyLabelEn(value: string | null | undefined): string {
  if (!value) return "—"
  return DICT.energy[value] ?? value
}

export function formatPriceEn(p0Wan: number): string {
  const cny = Math.round(p0Wan * 10000)
  return `¥${cny.toLocaleString("en-US")}`
}

export function specGroupLabelEn(id: string, zhLabel?: string): string {
  if (DICT.specGroups[id]) return DICT.specGroups[id]
  return zhLabel ? specLabelEn(zhLabel) : "Specifications"
}

export function specSubgroupLabelEn(zh: string): string {
  return DICT.specSubgroups[zh] ?? specLabelEn(zh)
}

export function specLabelEn(zh: string): string {
  const hit = clean(DICT.specLabels[zh] ?? "")
  if (hit) return hit
  const latin = zh.match(/[A-Za-z0-9().%/·°+-]{2,}/g)?.join(" ").trim()
  return latin ? `${latin} (spec)` : `Vehicle specification ${zh.length}`
}

export function specValueEn(value: string): string {
  const raw = String(value ?? "").trim()
  if (!raw) return "—"
  if (DICT.specValues[raw]) return DICT.specValues[raw]
  let out = raw
  for (const [re, en] of VALUE_PHRASES) out = out.replace(re, en)
  return out || "—"
}

export function alternateZhPath(pathname: string): string {
  const p = pathname.replace(/\/+$/, "") || "/"
  if (!p.startsWith("/en")) return p
  if (p === "/en") return "/"
  if (p === "/en/rankings") return "/rankings"
  if (p === "/en/method") return "/method"
  if (p.startsWith("/en/cars/")) return p.slice(3)
  return "/"
}

export function alternateEnPath(pathname: string): string {
  const p = pathname.replace(/\/+$/, "") || "/"
  if (p === "/") return "/en"
  if (p === "/rankings") return "/en/rankings"
  if (p === "/method") return "/en/method"
  if (p.startsWith("/cars/")) return `/en${p}`
  return "/en"
}

export interface EnCatalogTrim {
  slug: string
  id: string
  nameEn: string
  nameZh: string
  seriesSlug: string
  seriesEn: string
  energyEn: string
  p0: number
  p0Text: string
  r: number
  density: number
  rBandId: string
  rBandEn: string
  priceBandId: string
  priceBandEn: string
  rank: number
  detailPathEn: string
  detailPathZh: string
  hasFullSpecs: boolean
}

type RawCatalogTrim = {
  slug: string
  name: string
  seriesSlug: string
  seriesEnglishName: string
  energy: string
  detailPath: string
}

type RawResultRow = {
  id: string
  trim_slug: string
  rank: number
  r: number
  density: number
  p0: number
  r_band_id: string
  price_band_id: string
}

export function buildEnCatalog(results: RawResultRow[]): EnCatalogTrim[] {
  const rawTrims = (catalogJson as unknown as { trims: RawCatalogTrim[] }).trims
  const bySlug = new Map(rawTrims.map((t) => [t.slug, t]))
  return results.map((row) => {
    const t = bySlug.get(row.trim_slug)
    const detailZh = t?.detailPath ?? `/cars/${row.trim_slug}`
    const seriesSlug = t?.seriesSlug ?? detailZh.split("/")[2] ?? ""
    const trimPart = detailZh.split("/").pop() ?? row.trim_slug
    const slug = t?.slug ?? row.trim_slug
    return {
      slug,
      id: row.id,
      nameEn: carNameEn(slug, trimPart),
      nameZh: t?.name ?? "",
      seriesSlug,
      seriesEn: t?.seriesEnglishName ?? seriesSlug,
      energyEn: energyLabelEn(t?.energy),
      p0: row.p0,
      p0Text: formatPriceEn(row.p0),
      r: row.r,
      density: row.density,
      rBandId: row.r_band_id,
      rBandEn: rBandLabelEn(row.r_band_id),
      priceBandId: row.price_band_id,
      priceBandEn: priceBandLabelEn(row.price_band_id),
      rank: row.rank,
      detailPathEn: `/en/cars/${seriesSlug}/${trimPart}`,
      detailPathZh: detailZh,
      hasFullSpecs: slug.startsWith("ah-"),
    }
  })
}
