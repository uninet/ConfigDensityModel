import lbJson from "@/data/leaderboard.json"

export type LeaderboardEntry = {
  series: string
  sales: number
  powerNote: string
  powerType: string
  level: string | null
  priceStart: number
  priceEnd: number
  priceText: string
  bucket: string
  evalId: string | null
  evalName: string | null
  note: string | null
  source: string
}

export type LeaderboardBucket = {
  key: string
  label: string
  count: number
  top10: number
}

export type LeaderboardFile = {
  meta: {
    title: string
    month: string
    published: string
    retrieved: string
    coverage: string
    coverageNote: string
    bucketRule: string
    sources: string[]
    disclaimer: string
  }
  buckets: LeaderboardBucket[]
  entries: LeaderboardEntry[]
}

export const LEADERBOARD = lbJson as LeaderboardFile
export const LB_META = LEADERBOARD.meta
export const LB_BUCKETS = LEADERBOARD.buckets
export const LB_ENTRIES = LEADERBOARD.entries

/** 桶内条目：销量降序，取前 N（每桶展示前 10；证据不足的桶有多少展示多少） */
export function entriesInBucket(key: string, limit = 10): LeaderboardEntry[] {
  return LB_ENTRIES.filter((e) => e.bucket === key)
    .sort((a, b) => b.sales - a.sales)
    .slice(0, limit)
}

export function formatSales(n: number): string {
  return n.toLocaleString("zh-Hans-CN")
}
