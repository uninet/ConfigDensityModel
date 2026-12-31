import type { CSSProperties } from "react"

export const PRICE_BAND_ORDER = ["lt10", "10to15", "15to20", "20to30", "gte30"] as const

export function bandIndex(priceBandId: string | null | undefined): number {
  const index = PRICE_BAND_ORDER.indexOf(priceBandId as (typeof PRICE_BAND_ORDER)[number])
  return index >= 0 ? index + 1 : 1
}

export function bandCode(priceBandId: string | null | undefined): string {
  return `VM-0${bandIndex(priceBandId)}`
}

export function bandClass(priceBandId: string | null | undefined): string {
  return `vm-band-${bandIndex(priceBandId)}`
}

export function bandStyle(priceBandId: string | null | undefined): CSSProperties {
  const index = bandIndex(priceBandId)
  return {
    "--tc": `var(--vm-band-${index})`,
    "--tf": `var(--vm-band-${index}-on)`,
    "--ti": `var(--vm-band-${index}-ink)`,
    "--tier": `var(--vm-band-${index})`,
    "--tier-ink": `var(--vm-band-${index}-ink)`,
  } as CSSProperties
}

export type GateTone = "pos" | "warn" | "neg" | "none"

export function gateInfo(label: string | null | undefined): {
  label: string
  tone: GateTone
  badgeClass: string
} {
  if (label === "✅") return { label: "门槛通过", tone: "pos", badgeClass: "badge badge--pos" }
  if (label === "⚠️") return { label: "需复核", tone: "warn", badgeClass: "badge badge--warn" }
  if (label === "❌") return { label: "门槛未通过", tone: "neg", badgeClass: "badge badge--neg" }
  return { label: "未标注", tone: "none", badgeClass: "badge" }
}

export function shortCarName(name: string): string {
  return name.replace(/（限时）/g, "").replace(/\s+/g, " ").trim()
}

export function formatWan(value: number): string {
  return `${value.toFixed(2)} 万`
}
