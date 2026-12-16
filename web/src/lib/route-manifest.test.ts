import { describe, expect, it } from "vitest"
import { canonPath, canonicalUrl, chunkKeyForRoute, routeKeyForPath, ROUTE_MANIFEST } from "./route-manifest.mjs"

describe("route manifest (deep module)", () => {
  it("canonical always trailing-slash", () => {
    expect(canonPath("/")).toBe("/")
    expect(canonPath("/rankings")).toBe("/rankings/")
    expect(canonPath("/rankings/")).toBe("/rankings/")
    expect(canonicalUrl("/model")).toBe("https://cdm.lessgo.top/model/")
  })

  it("every declared route resolves to its own key and chunk", () => {
    const samples: Record<string, string> = {
      "/": "overview", "/rankings": "rankings", "/model": "model",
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
})
