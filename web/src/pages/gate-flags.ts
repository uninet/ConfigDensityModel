/**
 * G4② · 上游智驾资料未达收录门槛（gate=❌）的车型 id 常量。
 *
 * 【来源链条】
 *  1. 上游真源 ConfigDensityModel/scoring/inputs/site-batch-inputs.yaml 的 gate=❌
 *     （gate 分布 ✅233 / ⚠️89 / ❌18，另有 13 款 research-pending 无 gate）。
 *  2. app 侧由 t2 以只读展示字段 gateLabel 透传进 cars.json / site-catalog.json，
 *     并由 scripts/validate_data.mjs 的 C9 门禁钉死：三档计数 + 逐值指纹 +
 *     18 款 id 集合 + 跨真源一致，任一项漂移即 EXIT=1。
 *  3. 产品口径见 reports/v37-online/G4-PRODUCT-DECISION.md §2.1 的 18 款逐款映射表。
 *
 * 【为什么不 import 全量 cars.json】
 * 运行时 CARS 走 cars-slim.json 列式投影，不含 gateLabel；全量 cars.json gzip≈122KB，
 * 为 18 个 id 把它拉回首屏预取链，与 lib/data.ts 记载的 slim 瘦身红线相悖。
 * 这里用最小常量（18 个 id，gzip≈80B），并由 gate-flags.test.ts 的恒等断言
 * 「本集合 ≡ 从 cars.json 现场 filter(gateLabel==='❌') 的集合」锁死一致性。
 *
 * 【漂移处置】上游 gate 漂移时 C9 门禁会先失败；届时必须同步本常量，
 * 否则前端恒等断言（gate-flags.test.ts）会立即失败。二者构成前后双门禁。
 *
 * 【只标注、不改分】本集合仅用于榜单行 / 详情页 / 方法页的中性展示标注，
 * 不参与打分、K 修正、排序或名次计算。面向用户的文案用「智驾资料未达门槛」并说明不代表安全/合规认证，禁用「推荐席」。
 */
export const GATE_FAIL_IDS: ReadonlySet<string> = new Set<string>([
  "c126", "c168", "c191", "c192", "c259", "c260", "c261", "c262", "c263",
  "c267", "c268", "c272", "c273", "c274", "c276", "c48", "c49", "c50",
])

/** 门禁用：返回当前常量里的 ❌ id 数组（已排序），便于断言与报告取证。 */
export function gateFailIdList(): string[] {
  return [...GATE_FAIL_IDS].sort()
}
