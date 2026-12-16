import { useMemo, useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import { Input } from "@/components/ui/input"
import { carDetailHref, CARS } from "@/lib/data"
import { carHaystack } from "@/lib/search"
import { SITE_CATALOG } from "@/lib/site-catalog"
import { HighlightBadge } from "@/components/band-badge"
import { compareSearchHits, formatPrice } from "@/lib/model"
import type { Highlight } from "@/lib/types"

type Hit = {
  id: string
  href: string
  name: string
  p0: number
  rank: number
  highlights: Highlight[]
  r: number
  /** 命中说明，如「零跑」品牌命中 */
  matchedBy?: string
}

/**
 * 搜索索引（PRD-v4 §1.3 断 2）。
 *
 * 原实现只匹配 `car.name`，所以搜「比亚迪」「特斯拉」「MG」全部 0 条——
 * 20 个品牌里 11 个搜不到，而用户最自然的动作就是搜品牌。
 * 这里预建一份带品牌 / 车系英文名 / 版本英文名的索引，每车只建一次。
 */
const SEARCH_INDEX = (() => {
  const brandBySeries = new Map<string, string>()
  for (const s of SITE_CATALOG.series) brandBySeries.set(s.key, s.brand)
  const trimBySlug = new Map(SITE_CATALOG.trims.map((t) => [t.slug, t]))

  return CARS.map((car) => {
    const trim = car.trimSlug ? trimBySlug.get(car.trimSlug) : undefined
    const brand = trim ? brandBySeries.get(trim.series) ?? "" : ""
    return {
      car,
      // 单一真源：与排行榜 /rankings?q= 用同一份索引，避免两份过滤逻辑漂移。
      haystack: carHaystack(car),
      brand,
    }
  })
})()

const MAX_HITS = 8

export function CarSearch() {
  const [query, setQuery] = useState("")
  const [open, setOpen] = useState(false)
  const [activeIndex, setActiveIndex] = useState(0)
  const navigate = useNavigate()

  const hits = useMemo<Hit[]>(() => {
    const q = query.trim().toLowerCase()
    if (!q) return []
    const matched = SEARCH_INDEX.filter((entry) => entry.haystack.includes(q))
      .map((entry) => entry.car)
      .sort(compareSearchHits)
    // 全量名次统一排序：rank 升序 → R 降序，前 MAX_HITS 条直接展示
    return matched.slice(0, MAX_HITS)
      .map((c) => ({
        id: c.id,
        href: carDetailHref(c),
        name: c.name,
        p0: c.p0,
        rank: c.rank,
        highlights: c.highlights,
        r: c.r,
      }))
  }, [query])

  function go(hit: Hit) {
    setOpen(false)
    setQuery("")
    navigate(hit.href)
  }

  return (
    <div className="relative">
      <Input
        type="search"
        role="combobox"
        aria-expanded={open && !!query.trim()}
        aria-controls="car-search-listbox"
        aria-autocomplete="list"
        aria-activedescendant={
          open && hits.length > 0 ? `car-search-option-${activeIndex}` : undefined
        }
        aria-label="按车型名或品牌搜索车型"
        placeholder="搜车型或品牌，如「小米SU7」「零跑」「比亚迪」…"
        className="h-11 rounded-xl bg-background text-base sm:h-10 sm:text-sm"
        value={query}
        onChange={(e) => {
          setQuery(e.target.value)
          setActiveIndex(0)
          setOpen(true)
        }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") {
            // 循环下移；无结果时忽略
            e.preventDefault()
            if (hits.length > 0)
              setActiveIndex((i) => (i + 1 + hits.length) % hits.length)
          } else if (e.key === "ArrowUp") {
            // 循环上移
            e.preventDefault()
            if (hits.length > 0)
              setActiveIndex((i) => (i - 1 + hits.length) % hits.length)
          } else if (e.key === "Enter") {
            // 进当前高亮项（默认高亮第 0 条）
            const hit = hits[activeIndex] ?? hits[0]
            if (hit) go(hit)
          } else if (e.key === "Escape") {
            setOpen(false)
          }
        }}
        onBlur={() => window.setTimeout(() => setOpen(false), 120)}
        onFocus={() => setOpen(true)}
      />

      {open && query.trim() ? (
        <div
          id="car-search-listbox"
          role="listbox"
          aria-label="车型搜索结果"
          className="absolute inset-x-0 top-full z-30 mt-1.5 overflow-hidden rounded-xl border border-border bg-card shadow-lg"
        >
          {hits.length === 0 ? (
            <p className="px-3 py-4 text-sm text-muted-foreground">
              未找到「{query}」——评估池只收录已建证据的 {CARS.length} 款，试试品牌（如「零跑」「比亚迪」）或简称（如「SU7」「元PLUS」）
            </p>
          ) : (
            <ul>
              {hits.map((hit, i) => (
                <li key={hit.id} role="none">
                  <button
                    type="button"
                    id={`car-search-option-${i}`}
                    role="option"
                    aria-selected={i === activeIndex}
                    className="flex w-full items-center justify-between gap-3 border-b border-border/60 px-3 py-2.5 text-left text-sm transition-colors last:border-b-0 hover:bg-muted/70 focus-visible:bg-muted/70 focus-visible:outline-none"
                    onMouseDown={(e) => {
                      // 在 input blur 之前抢点击
                      e.preventDefault()
                      go(hit)
                    }}
                  >
                    <span className="min-w-0 flex-1 truncate">
                      <span className="font-medium">{hit.name}</span>
                      <span className="ml-2 tabular text-xs text-muted-foreground">
                        {formatPrice(hit.p0)}
                      </span>
                    </span>
                    <span className="flex shrink-0 items-center gap-2">
                      <span className="tabular text-xs text-muted-foreground">
                        第 {hit.rank} 名
                      </span>
                      <HighlightBadge highlights={hit.highlights} max={1} />
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      ) : null}

      {/* 空态引导：聚焦未输入时提示可选范围 */}
      {open && !query.trim() ? (
        <p className="absolute inset-x-0 top-full z-30 mt-1.5 rounded-xl border border-border bg-card px-3 py-3 text-sm text-muted-foreground shadow-lg">
          支持车型名、品牌、英文车系名模糊匹配（评估池 {CARS.length} 款）；也可以直接在下方销量榜点选。
        </p>
      ) : null}
    </div>
  )
}

/** 池内快速直达 chips：搜索框下方的热门车型入口 */
export function QuickPicks() {
  const picks = useMemo(
    () => CARS.filter((c) => c.r >= 1.0).sort((a, b) => a.rank - b.rank).slice(0, 6),
    [],
  )
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-xs text-muted-foreground">热门直达：</span>
      {picks.map((c) => (
        <Link
          key={c.id}
          to={carDetailHref(c)}
          className="inline-flex min-h-11 items-center rounded-full border border-border bg-card px-4 py-2 text-xs font-medium transition-colors hover:bg-muted"
        >
          {c.name}
        </Link>
      ))}
    </div>
  )
}
