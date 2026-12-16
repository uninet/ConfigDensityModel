export const SITE_BASE_URL: string
export const DETAIL_PATH_RE: RegExp
export const LEGACY_ID_PATH_RE: RegExp
export type RouteEntry = {
  key: string
  pattern: string
  chunk: string | null
  match: (path: string) => boolean
}
export const ROUTE_MANIFEST: RouteEntry[]
export function canonPath(p: string): string
export function canonicalUrl(p: string, base?: string): string
export function routeKeyForPath(pathname: string): string | null
export function chunkKeyForRoute(key: string | null): string | null
