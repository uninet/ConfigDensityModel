export const SITE_BASE_URL: string
export const DETAIL_PATH_RE: RegExp
export const LEGACY_ID_PATH_RE: RegExp
export const STATIC_ENTRY_PATHS: string[]
export type LegacyRedirectEntry = {
  from: string
  to: string
  status: number
}
export const EN_DETAIL_PATH_RE: RegExp
export const EN_STATIC_ENTRY_PATHS: string[]
export const EN_DETAIL_PATTERN: string
export const LEGACY_REDIRECTS: LegacyRedirectEntry[]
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
export function redirectForPath(pathname: string): LegacyRedirectEntry | null
export function chunkKeyForRoute(key: string | null): string | null
