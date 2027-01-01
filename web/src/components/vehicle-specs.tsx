import { useEffect, useState } from "react"
import { specForTrim, specRows, sourceLabel } from "@/lib/car-spec"
import {
  specGroupLabelEn,
  specLabelEn,
  specSubgroupLabelEn,
  specValueEn,
} from "@/lib/i18n"

export interface SpecItem {
  label: string
  value: string
}

export interface SpecSubgroup {
  label: string
  items: SpecItem[]
}

export interface SpecGroup {
  id: string
  label: string
  subgroups: SpecSubgroup[]
}

export interface FullSpecSheet {
  name: string
  source: string
  sourceLabel: string
  fetchedAt: string
  parameterCount: number
  groups: SpecGroup[]
}

interface ParamsDoc {
  params: Record<string, FullSpecSheet>
}

const GROUP_LABELS: Record<string, string> = {
  basic: "基本信息",
  dimensions: "尺寸",
  powertrain: "动力",
  energy: "电池 / 续航 / 能耗",
  "chassis-safety": "底盘 / 安全",
  "comfort-tech": "舒适 / 智能",
}

const LEGACY_GROUP: Record<string, string> = {
  "CLTC 续航": "energy",
  "电池": "energy",
  "电池供应商": "energy",
  "快充": "energy",
  "平台电压": "energy",
  "百公里电耗": "energy",
  "外放电": "energy",
  "轴距": "dimensions",
  "整备质量": "dimensions",
  "后备箱": "dimensions",
  "前备箱": "dimensions",
  "座位": "dimensions",
  "电机功率": "powertrain",
  "零百加速": "powertrain",
  "驱动": "powertrain",
  "悬架": "chassis-safety",
  "底盘电控": "chassis-safety",
  "轮毂": "chassis-safety",
  "气囊": "chassis-safety",
  "座舱芯片": "comfort-tech",
  "屏幕": "comfort-tech",
  "扬声器": "comfort-tech",
  "氛围灯": "comfort-tech",
}

function legacyGroups(trimSlug: string | null | undefined): SpecGroup[] {
  const spec = specForTrim(trimSlug)
  const rows = specRows(spec)
  const grouped: Record<string, SpecItem[]> = {}
  for (const row of rows) {
    const id = LEGACY_GROUP[row.label] ?? "basic"
    grouped[id] ??= []
    grouped[id].push({ label: row.label, value: row.value })
  }
  return ["basic", "dimensions", "powertrain", "energy", "chassis-safety", "comfort-tech"]
    .filter((id) => grouped[id]?.length)
    .map((id) => ({
      id,
      label: GROUP_LABELS[id],
      subgroups: [{ label: "已收录核心参数", items: grouped[id] }],
    }))
}

function openTarget(id: string) {
  const target = document.getElementById(`vehicle-specs-${id}`)
  if (target instanceof HTMLDetailsElement) target.open = true
}

export function VehicleSpecs({
  trimSlug,
  initialSheet,
  locale = "zh",
}: {
  trimSlug: string | null | undefined
  /** 测试与未来 SSR 预注入入口；正常运行时首屏不内联 1MB 全量参数。 */
  initialSheet?: FullSpecSheet
  locale?: "zh" | "en"
}) {
  const [loaded, setLoaded] = useState<{ trim: string; sheet: FullSpecSheet } | null>(() =>
    initialSheet && trimSlug ? { trim: trimSlug, sheet: initialSheet } : null,
  )
  useEffect(() => {
    if (!trimSlug?.startsWith("ah-")) return
    let alive = true
    void import("@/data/vehicle-params.json").then((mod) => {
      const doc = mod.default as unknown as ParamsDoc
      const sheet = doc.params[trimSlug]
      if (alive && sheet) setLoaded({ trim: trimSlug, sheet })
    })
    return () => {
      alive = false
    }
  }, [trimSlug])

  const isEn = locale === "en"
  const rawFull = loaded && loaded.trim === trimSlug ? loaded.sheet : undefined
  const toEnItems = (items: SpecItem[]): SpecItem[] =>
    isEn ? items.map((it) => ({ label: specLabelEn(it.label), value: specValueEn(it.value) })) : items
  const full: FullSpecSheet | undefined = rawFull
    ? {
        ...rawFull,
        groups: rawFull.groups.map((g) => ({
          ...g,
          label: isEn ? specGroupLabelEn(g.id, g.label) : g.label,
          subgroups: g.subgroups.map((sg) => ({
            label: isEn ? specSubgroupLabelEn(sg.label) : sg.label,
            items: toEnItems(sg.items),
          })),
        })),
      }
    : undefined
  const groups: SpecGroup[] = full
    ? full.groups
    : legacyGroups(trimSlug).map((g) => ({
        ...g,
        label: isEn ? specGroupLabelEn(g.id, g.label) : g.label,
        subgroups: g.subgroups.map((sg) => ({
          label: isEn ? specSubgroupLabelEn(sg.label) : sg.label,
          items: toEnItems(sg.items),
        })),
      }))
  const count =
    full?.parameterCount ??
    groups.reduce(
      (total, group) =>
        total + group.subgroups.reduce((sum, subgroup) => sum + subgroup.items.length, 0),
      0,
    )
  const fallbackSpec = specForTrim(trimSlug)

  const expandAll = () => {
    document.querySelectorAll<HTMLDetailsElement>("#vehicle-specs details").forEach((node) => {
      node.open = true
    })
  }

  return (
    <section className="section vehicle-specs" id="vehicle-specs" aria-labelledby="vehicle-specs-title">
      <div className="section__head">
        <div>
          <p className="section__eyebrow section--cobalt">{isEn ? "Specifications" : "车辆参数"}</p>
          <h2 className="section__title" id="vehicle-specs-title">{isEn ? "Vehicle specifications" : "参数表"}</h2>
          <p className="section__desc">
            {isEn ? "Grouped public specifications; missing values are never estimated." : "按用途分组，支持展开与跳转。"}
          </p>
        </div>
      </div>

      {groups.length ? (
        <div className="vm-card vehicle-specs__shell">
          <div className="vehicle-specs__meta muted mono">
            <span>
              {full
                ? (isEn ? "Full public spec sheet" : "完整公开配置表")
                : (isEn ? "Core published specs" : "已收录核心参数")} · {count} {isEn ? "items" : "项"}
            </span>
            {full ? (
              <a href={full.source} target="_blank" rel="noreferrer">
                {isEn ? "Autohome public configuration" : full.sourceLabel}
              </a>
            ) : (
              <span>{isEn ? "Published spec card" : (sourceLabel(fallbackSpec?.source) ?? "来源未标注")}</span>
            )}
          </div>
          <div className="vehicle-specs__toolbar">
            <nav aria-label={isEn ? "Specification groups" : "车辆参数分组"}>
              <ul className="vehicle-specs__jump">
                {groups.map((group) => (
                  <li key={group.id}>
                    <a
                      className="chip"
                      href={`#vehicle-specs-${group.id}`}
                      onClick={() => openTarget(group.id)}
                    >
                      {group.label}
                    </a>
                  </li>
                ))}
              </ul>
            </nav>
            <button type="button" className="btn btn--ghost btn--sm" onClick={expandAll}>
              {isEn ? "Expand all" : "展开全部"}
            </button>
          </div>
          <div className="vehicle-specs__groups">
            {groups.map((group, groupIndex) => {
              const groupCount = group.subgroups.reduce(
                (sum, subgroup) => sum + subgroup.items.length,
                0,
              )
              return (
                <details
                  key={group.id}
                  id={`vehicle-specs-${group.id}`}
                  className="vehicle-specs__group"
                  open={groupIndex === 0}
                >
                  <summary>
                    <span>{group.label}</span>
                    <span className="vehicle-specs__count">{groupCount} {isEn ? "items" : "项"}</span>
                  </summary>
                  <div className="vehicle-specs__group-body">
                    {group.subgroups.map((subgroup) => (
                      <div key={subgroup.label} className="vehicle-specs__subgroup">
                        <h3 className="kicker">{subgroup.label}</h3>
                        <dl>
                          {subgroup.items.map((item) => (
                            <div key={`${subgroup.label}-${item.label}`}>
                              <dt>{item.label}</dt>
                              <dd>{item.value}</dd>
                            </div>
                          ))}
                        </dl>
                      </div>
                    ))}
                  </div>
                </details>
              )
            })}
          </div>
        </div>
      ) : (
        <div className="panel table-empty" role="status">
          <strong>{isEn ? "No verified specifications available" : "这辆车暂未收录可核验参数"}</strong>
          <p>
            {isEn
              ? "We only display fields with a public source and never fill gaps with series averages."
              : "我们只展示有公开来源的字段，不用车系均值或猜测补齐。"}
          </p>
        </div>
      )}
    </section>
  )
}
