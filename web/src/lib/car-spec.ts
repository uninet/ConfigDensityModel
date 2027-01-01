import raw from "@/data/specs.json"

/**
 * 车型参数卡数据（PRD-v4 §5）。
 *
 * 来源：上游 `ConfigDensityModel/scoring/site_facts*.py` 的官网参数卡结构化转录，
 * 由 `scripts/generate_specs.py` 生成。**只搬事实，不推算**：缺字段为 null，
 * 前端显示「待核」或不显示该行，绝不用车系均值填充。
 *
 * 覆盖：353 款中 296 款有结构化参数；其余 57 款显示「参数待补」。
 * 其中 219 款来自上游 `site_facts*.py`（A 级转录），47 款来自汽车之家车系配置页
 * （二手转录，`source` 为 `autohome-2026-12-04`，由 `scripts/merge_staged_specs.py` 并入）。
 */
export interface CarSpec {
  energy: string | null
  band: string | null
  gen: string | null
  source: string
  p0Note: string | null
  conf: string[]
  wheelbase: number | null
  suspension: string | null
  damping: string | null
  wheels: string | null
  chip: string | null
  screen: string | null
  speakers: number | null
  seats: number | null
  airbags: number | null
  trunkL: number | null
  frunkL: number | null
  v2lKw: number | null
  consumption: number | null
  winterRange: number | null
  curbWeight: number | null
  zeroTo100: number | null
  volts: number | null
  ambientLight: number | null
  driveIntegration: string | null
  rwd: number | null
  batterySupplier: string | null
  batteryChem: string | null
  bedMode: string | null
  range: number | null
  batteryKwh: number | null
  motorKw: number | null
  chargeMin: number | null
}

interface SpecsDoc {
  meta: {
    generatedBy: string
    sourceModules: string[]
    carCount: number
    covered: number
    uncovered: number
    coverage: Record<string, number>
  }
  specs: Record<string, CarSpec>
}

export const SPECS_DOC = raw as unknown as SpecsDoc
export const SPEC_COVERAGE = SPECS_DOC.meta

export function specForTrim(trimSlug: string | null | undefined): CarSpec | null {
  if (!trimSlug) return null
  return SPECS_DOC.specs[trimSlug] ?? null
}

/** 电池供应商档位的中文名。上游用 ningde/first/mix/second/unknown 编码。 */
const SUPPLIER_LABEL: Record<string, string> = {
  ningde: "宁德时代",
  first: "一线厂商",
  mix: "一线+二线混配",
  second: "二线厂商",
  unknown: "未标注",
}

/**
 * 参数来源的展示名。上游转录与二手转录混在一张卡里，读者需要知道手里这份是哪一档。
 * 未登记的 source 原样显示，避免新来源被静默隐藏。
 */
const SOURCE_LABEL: Record<string, string> = {
  "autohome-2026-12-04": "汽车之家配置页（B 级）",
  "autohome-2027-01-01": "汽车之家公开配置页（2027-01-01）",
}

export function sourceLabel(source: string | null | undefined): string | null {
  if (!source) return null
  if (SOURCE_LABEL[source]) return SOURCE_LABEL[source]
  // 上游转录的 source 是模块名（site_facts_c1 之类），统一显示为 A 级转录。
  if (source.startsWith("site_facts")) return "厂商官网 / 工信部转录（A 级）"
  return source
}

export function supplierLabel(code: string | null): string | null {
  if (!code) return null
  return SUPPLIER_LABEL[code] ?? code
}

/**
 * 参数卡的一行。`value` 已含单位；`note` 用于「待核」等限定语。
 * 返回 null 表示该车没有这个字段，整行不渲染（不留空白占位）。
 */
export interface SpecRow {
  label: string
  value: string
  note?: string
}

function num(value: number | null, unit: string, digits = 0): string | null {
  if (value === null || value === undefined) return null
  const text = digits > 0 ? value.toFixed(digits) : String(Math.round(value))
  return `${text} ${unit}`
}

/**
 * 组装参数卡。分三组，与 PRD-v4 §5.2 的草图一致：
 * 续航与补能 → 车身与动力 → 座舱与舒适。
 *
 * 设计取舍：**只列有值的行**。参数缺失时宁可不显示，也不写「待核」占位——
 * 因为总会有几款完全没有参数，如果每款都列 12 行「待核」，
 * 页面会被无效信息填满，反而降低可信感。空态由调用方统一处理。
 *
 * 价格不在这里列：页头的 `.detail-sub` 已经写了指导价与限时价，
 * 参数卡再重复一遍只会让「核心参数」这块显得凑数。
 */
export function specRows(spec: CarSpec | null): SpecRow[] {
  if (!spec) return []
  const rows: SpecRow[] = []

  const push = (label: string, value: string | null, note?: string) => {
    if (value) rows.push({ label, value, note })
  }

  // 续航 / 电池 / 补能
  push("CLTC 续航", num(spec.range, "km"))
  const batteryCore = [num(spec.batteryKwh, "kWh", 1), spec.batteryChem]
    .filter(Boolean)
    .join(" · ")
  const supplier = supplierLabel(spec.batterySupplier)
  // 只有供应商、没有容量和化学体系时，行名写「电池供应商」——
  // 否则会渲染成「电池 二线厂商」，读者以为电池本身就叫这个。
  push(
    batteryCore ? "电池" : "电池供应商",
    [batteryCore, supplier].filter(Boolean).join(" · ") || null,
  )
  push("快充", spec.chargeMin ? `30→80% 约 ${spec.chargeMin} 分钟` : null)
  push("平台电压", spec.volts ? `${spec.volts} V` : null)
  push("百公里电耗", num(spec.consumption, "kWh", 1))

  // 车身 / 动力
  push("轴距", num(spec.wheelbase, "mm"))
  push("电机功率", num(spec.motorKw, "kW"))
  push("零百加速", num(spec.zeroTo100, "s", 2))
  push("驱动", spec.rwd === null ? null : spec.rwd ? "后驱" : "前驱")
  push("整备质量", num(spec.curbWeight, "kg"))
  push("悬架", spec.suspension)
  push("底盘电控", spec.damping)
  push("轮毂", spec.wheels)
  push("外放电", spec.v2lKw ? `${spec.v2lKw} kW` : null)

  // 座舱 / 空间
  push("座舱芯片", spec.chip)
  push("屏幕", spec.screen)
  push("扬声器", spec.speakers ? `${spec.speakers} 个` : null)
  push("座位", spec.seats ? `${spec.seats} 座` : null)
  push("气囊", spec.airbags ? `${spec.airbags} 个` : null)
  push("后备箱", spec.trunkL ? `${spec.trunkL} L` : null)
  // 0 L 是「确认没有前备箱」，和「数据缺失」不是一回事，写「无」比不写更有信息量。
  push("前备箱", spec.frunkL === null ? null : spec.frunkL > 0 ? `${spec.frunkL} L` : "无")
  push("氛围灯", spec.ambientLight ? `${spec.ambientLight} 色` : null)

  return rows
}
