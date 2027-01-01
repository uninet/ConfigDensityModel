import { describe, expect, it } from "vitest"
import { createHash } from "node:crypto"
import { existsSync, readFileSync } from "node:fs"
import { fileURLToPath } from "node:url"

/**
 * 票 07：官网只消费公开仓库发布的版本化结果 JSON + manifest。
 * 这些断言全部站在「发布产物 → 站点消费」的接缝上：站点源码里不得再出现评分实现
 * （公式链复算、tricube 局部拟合、K3 分子扣减等），所有数值只来自 release 行。
 */
const here = (rel: string) => fileURLToPath(new URL(rel, import.meta.url))
const text = (rel: string) => readFileSync(here(rel), "utf8")

type Row = {
  id: string
  trim_slug: string
  series_slug: string
  name: string
  p0: number
  k: number
  k_effective: number
  k_clause: string | null
  k3: number
  gate: string | null
  dims: Record<string, number>
  equivalent: number
  paper_density: number
  density: number
  r: number
  price_band_id: string
  price_band: string
  r_band_id: string
  r_band: string
  rank: number
  pct: number
  band_n: number
  local_typical_density: number
  vs_same_price: number
}

const manifest = JSON.parse(text("../data/release.manifest.json")) as {
  release_id: string
  model_version: string
  baseline_version: string
  data_snapshot_version: string
  generator_version: string
  price_check_date: string
  results_sha256: string
  car_count: number
  k_effective: Array<{ id: string; name: string; k: number; k_clause: string | null }>
}
const release = JSON.parse(text("../data/release.results.json")) as {
  release_id: string
  model_version: string
  baseline_version: string
  data_snapshot_version: string
  results: Row[]
}

describe("票 07 · 发布产物消费契约", () => {
  it("release.results.json 的字节哈希与 manifest.results_sha256 一致，版本字段与 manifest 对齐", () => {
    const bytes = readFileSync(here("../data/release.results.json"))
    const sha = createHash("sha256").update(bytes).digest("hex")
    expect(sha).toBe(manifest.results_sha256)
    expect(release.release_id).toBe(manifest.release_id)
    expect(release.model_version).toBe(manifest.model_version)
    expect(release.baseline_version).toBe(manifest.baseline_version)
    expect(release.data_snapshot_version).toBe(manifest.data_snapshot_version)
    expect(release.results).toHaveLength(manifest.car_count)
  })

  it("结果 JSON 每车都含 纸面密度/修正后密度/局部典型密度/比同价位/名次/R/价位档/R 档/门槛标注/k 生效值", () => {
    const required = [
      "paper_density", "density", "local_typical_density", "vs_same_price", "rank", "r",
      "price_band", "price_band_id", "r_band", "r_band_id", "gate", "k_effective",
    ] as const
    for (const row of release.results) {
      for (const f of required) expect(row, `${row.id} 缺 ${f}`).toHaveProperty(f)
      expect(row.dims).toBeTypeOf("object")
      expect(Number.isFinite(row.local_typical_density)).toBe(true)
      expect(Number.isFinite(row.vs_same_price)).toBe(true)
    }
    // 逐车 k 生效值表与 manifest.k_effective 一致
    const byId = new Map(manifest.k_effective.map((k) => [k.id, k]))
    expect(byId.size).toBe(release.results.length)
    for (const row of release.results) {
      const k = byId.get(row.id)
      expect(k, `${row.id} 不在 k_effective`).toBeDefined()
      expect(k!.k).toBe(row.k_effective)
    }
    // 官方口径：五档、五档 R 档、门槛只标注不改排序（❌ 仍占名次）
    expect(new Set(release.results.map((r) => r.price_band_id))).toEqual(
      new Set(["lt10", "10to15", "15to20", "20to30", "gte30"]),
    )
    expect(new Set(release.results.map((r) => r.r_band_id))).toEqual(
      new Set(["super", "excellent", "normal", "low", "floor"]),
    )
    const failRows = release.results.filter((r) => r.gate === "❌")
    const sourceCars = JSON.parse(text("../data/cars.json")).cars as Array<{ gateLabel: string | null }>
    expect(failRows).toHaveLength(sourceCars.filter((c) => c.gateLabel === "❌").length)
    for (const r of failRows) expect(r.rank).toBeGreaterThan(0)
    // 全榜名次按 R 降序（并列按 id 破平局）
    const order = [...release.results].sort((a, b) => b.r - a.r || a.id.localeCompare(b.id))
    expect(order.map((r) => r.id)).toEqual(
      [...release.results].sort((a, b) => a.rank - b.rank).map((r) => r.id),
    )
  })

  it("站点运行库 src/lib 不再包含第二份评分实现（无局部拟合、无公式链复算）", () => {
    for (const f of ["data.ts", "peer.ts", "site-catalog.ts", "model.ts", "car-items.ts", "display-density.ts", "types.ts"]) {
      const src = text(`./${f}`)
      expect(src, `${f} 出现局部基准拟合`).not.toMatch(/tricube|typicalDensityAt|NEIGHBORS|MIN_BANDWIDTH|MAX_BANDWIDTH/)
      expect(src, `${f} 出现公式链复算`).not.toMatch(/function recompute\b|deriveScores/)
      expect(src, `${f} 出现当量复算`).not.toMatch(/DIMS\.reduce\([^)]*equivalent/i)
    }
    expect(existsSync(here("./derivation.mjs"))).toBe(false)
    expect(existsSync(here("./derivation.d.mts"))).toBe(false)
    // 站点数据层直接从发布产物取数
    expect(text("./data.ts")).toContain("release.results.json")
    expect(text("./data.ts")).toContain("release.manifest.json")
    // 站点数据装载不再使用 contrib/公式计算密度
    expect(text("./peer.ts")).toContain("car.localTypicalDensity")
    expect(text("./peer.ts")).toContain("car.vsSamePrice")
    expect(text("./peer.ts")).not.toContain("effectiveDensity(car) =")
  })

  it("生成器源码已收编在公开仓库（数据生成 / 站点目录 / 公式链常量 / 局部基准）", () => {
    const scripts = ["../../scripts/generate_data.py", "../../scripts/generate_site_catalog.py", "../../scripts/sync_release.mjs"]
    for (const s of scripts) expect(existsSync(here(s)), s).toBe(true)
    // 公式链常量与局部基准真源在公开仓库 scoring 侧（由同仓库 scoring/tests 覆盖）
    const chain = text("./model.ts")
    expect(chain).toContain("CHAIN_STEPS")
    expect(text("../../scripts/validate_data.mjs")).not.toContain("deriveScores")
    expect(text("../../scripts/generate_score_intros.py")).not.toContain("deriveScores")
    // 站点级同步脚本校验 manifest/results 的绑定
    expect(text("../../scripts/sync_release.mjs")).toContain("results_sha256")
    expect(text("../../scripts/sync_release.mjs")).toContain("REQUIRED_MANIFEST")
  })

  it("站点版本常量来自 manifest：模型 / 基准 / 数据快照 / 发布 ID", async () => {
    const data = await import("./data")
    expect(data.MODEL_VERSION).toBe(manifest.model_version)
    expect(data.BASELINE_VERSION).toBe(manifest.baseline_version)
    expect(data.DATA_SNAPSHOT_VERSION).toBe(manifest.data_snapshot_version)
    expect(data.DATA_SNAPSHOT_DATE).toBe(manifest.price_check_date)
    expect(data.RELEASE_ID).toBe(manifest.release_id)
    expect(data.GENERATOR_VERSION).toBe(manifest.generator_version)
    // 面向用户只展示模型与数据日期；内部标识仅用于开发者说明
    expect(text("../components/app-shell.tsx")).toContain("DATA_SNAPSHOT_DATE")
    expect(text("../components/app-shell.tsx")).not.toContain("BASELINE_VERSION")
    expect(text("../pages/method.tsx")).toContain("DATA_SNAPSHOT_DATE")
    expect(text("../pages/method.tsx")).toContain("RELEASE_ID")
    expect(text("../pages/model.tsx")).toContain("DATA_SNAPSHOT_DATE")
  })
})
