import { describe, expect, it } from "vitest"
import { renderToStaticMarkup } from "react-dom/server"
import { VehicleSpecs, type FullSpecSheet } from "./vehicle-specs"
import rawParams from "@/data/vehicle-params.json"
import rawSpecs from "@/data/specs.json"
import rawCatalog from "@/data/site-catalog.json"

interface ParamItem {
  label: string
  value: string
}

interface ParamGroup {
  id: string
  label: string
  subgroups: { label: string; items: ParamItem[] }[]
}

interface ParamSheet {
  name: string
  source: string
  sourceLabel: string
  fetchedAt: string
  parameterCount: number
  groups: ParamGroup[]
}

const PARAMS = rawParams as unknown as {
  meta: { trimCount: number; fetchedAt: string }
  params: Record<string, ParamSheet>
}

const GROUP_IDS = [
  "basic",
  "dimensions",
  "powertrain",
  "energy",
  "chassis-safety",
  "comfort-tech",
]
const NEW_TRIM = "ah-lumin-76406"

function render(trimSlug: string | null | undefined, sheet?: FullSpecSheet): string {
  return renderToStaticMarkup(<VehicleSpecs trimSlug={trimSlug} initialSheet={sheet} />)
}

describe("VehicleSpecs · 完整公开参数面板", () => {
  it("新增车型按六组渲染可展开参数、分组锚点与来源链接", () => {
    const sheet = PARAMS.params[NEW_TRIM]
    expect(sheet).toBeDefined()
    const html = render(NEW_TRIM, sheet as unknown as FullSpecSheet)
    for (const groupId of GROUP_IDS) {
      expect(html).toContain(`id="vehicle-specs-${groupId}"`)
      expect(html).toContain(`href="#vehicle-specs-${groupId}"`)
    }
    expect((html.match(/<details/g) ?? []).length).toBe(6)
    expect((html.match(/<details[^>]*open=""/g) ?? []).length).toBe(1)
    expect(html).toContain("完整公开配置表")
    expect(html).toContain(`${sheet.parameterCount} 项`)
    expect(html).toContain("展开全部")
    expect(html).toContain(`href="${sheet.source}"`)
    expect(html).toContain(sheet.sourceLabel)
    expect(html).toContain('aria-labelledby="vehicle-specs-title"')
    expect(html).toContain('aria-label="车辆参数分组"')
  })

  it("运行时首屏不内联 1MB 参数表：先渲染已收录核心参数，完整表在客户端按需补齐", () => {
    const html = render(NEW_TRIM)
    expect(html).toContain("已收录核心参数")
    expect(html).not.toContain("完整公开配置表")
    expect(html).not.toContain(`${PARAMS.params[NEW_TRIM].parameterCount} 项`)
  })

  it("旧车型回落到已收录核心参数分组，不冒充完整配置表", () => {
    const legacyKey = Object.keys(rawSpecs.specs).find((key) => !(key in PARAMS.params))
    expect(legacyKey).toBeTruthy()
    const html = render(legacyKey)
    expect(html).toContain("已收录核心参数")
    expect(html).not.toContain("完整公开配置表")
    expect(html).toContain("展开全部")
  })

  it("没有可核验参数的车型显示空态，不编造任何字段", () => {
    const html = render("a05-405shuxiang")
    expect(html).toContain("这辆车暂未收录可核验参数")
    expect(html).toContain("只展示有公开来源的字段")
    expect(html).not.toContain("<details")
    expect(html).not.toContain("展开全部")
  })
})

describe("vehicle-params.json · 数据契约", () => {
  it("覆盖 46 款完整参数车型，六组齐全且逐项数量自洽", () => {
    const keys = Object.keys(PARAMS.params)
    expect(keys).toHaveLength(PARAMS.meta.trimCount)
    expect(keys).toHaveLength(46)
    for (const key of keys) {
      const sheet = PARAMS.params[key]
      expect(sheet.groups.map((group) => group.id), key).toEqual(GROUP_IDS)
      const counted = sheet.groups.reduce(
        (total, group) =>
          total + group.subgroups.reduce((sum, subgroup) => sum + subgroup.items.length, 0),
        0,
      )
      expect(counted, key).toBe(sheet.parameterCount)
      expect(sheet.source, key).toMatch(/^https:\/\/car\.autohome\.com\.cn\/config\/series\/\d+\.html$/)
      expect(sheet.fetchedAt, key).toBe(PARAMS.meta.fetchedAt)
    }
  })

  it("每个完整参数键都对应站点目录中的在榜车型", () => {
    const catalogSlugs = new Set(
      (rawCatalog as unknown as { trims: { slug: string }[] }).trims.map((trim) => trim.slug),
    )
    for (const key of Object.keys(PARAMS.params)) {
      expect(catalogSlugs.has(key), key).toBe(true)
    }
  })
})
