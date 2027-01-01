import { useCallback, useSyncExternalStore } from "react"

/**
 * CF-14 对比集的统一真源。
 *
 * 与原型 site.js 同源：localStorage["cdm:compare:v1"] 存 slug 数组，
 * 读写都截断到 4 台；顶栏角标、吸底条、各页的「加入对比」按钮共享这一份状态。
 * 用一个模块级 store + useSyncExternalStore，而不是每页自己 useState —— 这样
 * 加/删/清空会同步刷新所有已挂载的组件，且 SSR 首帧稳定（永远是空数组）。
 */
export const COMPARE_KEY = "cdm:compare:v1"
export const COMPARE_LIMIT = 4

/** 服务端与首帧共用的稳定空快照；不要修改它。 */
const EMPTY: readonly string[] = Object.freeze([]) as readonly string[]

let current: readonly string[] = EMPTY
let hydrated = false
const listeners = new Set<() => void>()

function sanitize(value: unknown): readonly string[] {
  if (!Array.isArray(value)) return EMPTY
  const seen = new Set<string>()
  const out: string[] = []
  for (const item of value) {
    if (typeof item !== "string" || !item || seen.has(item)) continue
    seen.add(item)
    out.push(item)
    if (out.length >= COMPARE_LIMIT) break
  }
  return out.length ? Object.freeze(out) : EMPTY
}

function hydrate(): void {
  if (hydrated || typeof window === "undefined") return
  hydrated = true
  try {
    current = sanitize(JSON.parse(localStorage.getItem(COMPARE_KEY) ?? "[]"))
  } catch {
    current = EMPTY
  }
}

function emit(): void {
  for (const listener of listeners) listener()
}

function commit(next: readonly string[]): void {
  current = next
  try {
    localStorage.setItem(COMPARE_KEY, JSON.stringify(next))
  } catch {
    // 存储不可用时保持内存态，不打断本次会话。
  }
  emit()
}

export type AddResult = "added" | "duplicate" | "full"

export function getCompareIds(): readonly string[] {
  hydrate()
  return current
}

export function addCar(id: string): AddResult {
  hydrate()
  if (current.includes(id)) return "duplicate"
  if (current.length >= COMPARE_LIMIT) return "full"
  commit(Object.freeze([...current, id]) as readonly string[])
  return "added"
}

export function removeCar(id: string): void {
  hydrate()
  const next = current.filter((x) => x !== id)
  if (next.length !== current.length) commit(Object.freeze(next) as readonly string[])
}

export function clearCompare(): void {
  hydrate()
  if (current.length) commit(EMPTY)
}

export function isComparing(id: string): boolean {
  return getCompareIds().includes(id)
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener)
  hydrate()
  return () => {
    listeners.delete(listener)
  }
}

/** SSR 必须返回与首帧相同的稳定快照，否则 useSyncExternalStore 会在水合时报错。 */
function getServerSnapshot(): readonly string[] {
  return EMPTY
}

export function useCompare(): {
  ids: readonly string[]
  count: number
  full: boolean
  add: (id: string) => AddResult
  remove: (id: string) => void
  clear: () => void
  has: (id: string) => boolean
} {
  const ids = useSyncExternalStore(subscribe, getCompareIds, getServerSnapshot)
  const add = useCallback((id: string) => addCar(id), [])
  const remove = useCallback((id: string) => removeCar(id), [])
  const clear = useCallback(() => clearCompare(), [])
  const has = useCallback((id: string) => ids.includes(id), [ids])
  return {
    ids,
    count: ids.length,
    full: ids.length >= COMPARE_LIMIT,
    add,
    remove,
    clear,
    has,
  }
}
