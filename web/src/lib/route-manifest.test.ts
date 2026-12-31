import { describe, expect, it } from "vitest"
import {
  canonPath,
  canonicalUrl,
  chunkKeyForRoute,
  redirectForPath,
  routeKeyForPath,
  ROUTE_MANIFEST,
  STATIC_ENTRY_PATHS,
} from "./route-manifest.mjs"

describe("route manifest (deep module)", () => {
  it("canonical always trailing-slash", () => {
    expect(canonPath("/")).toBe("/")
    expect(canonPath("/rankings")).toBe("/rankings/")
    expect(canonPath("/rankings/")).toBe("/rankings/")
    expect(canonicalUrl("/model")).toBe("https://cdm.lessgo.top/model/")
  })

  it("every declared route resolves to its own key and chunk", () => {
    const samples: Record<string, string> = {
      "/": "overview", "/rankings": "rankings", "/matrix": "matrix",
      "/search": "search", "/model": "model",
      "/k-rules": "kRules", "/method": "method", "/series": "seriesIndex",
      "/series/lafa5": "seriesDetail", "/cars/lafa5/515max": "carDetail",
      "/trim/old-slug": "trimDetail",
    }
    for (const [path, key] of Object.entries(samples)) expect(routeKeyForPath(path)).toBe(key)
    expect(routeKeyForPath("/cars/c171")).toBeNull()
    expect(routeKeyForPath("/no-such-page")).toBeNull()
    for (const r of ROUTE_MANIFEST) expect(chunkKeyForRoute(r.key)).toBe(r.chunk)
    expect(chunkKeyForRoute("notFound")).toBeNull()
  })

  it("keeps the nine indexable static entries in one manifest source", () => {
    expect(STATIC_ENTRY_PATHS).toHaveLength(9)
    expect(new Set(STATIC_ENTRY_PATHS).size).toBe(9)
    expect(STATIC_ENTRY_PATHS).toEqual(expect.arrayContaining([
      "/", "/rankings", "/matrix", "/search", "/compare", "/method", "/series", "/model", "/k-rules",
    ]))
  })

  it("declares /market as a fixed 301 redirect, not an indexable page", () => {
    expect(redirectForPath("/market")).toEqual({ from: "/market", to: "/rankings", status: 301 })
    expect(routeKeyForPath("/market")).toBeNull()
  })
})
