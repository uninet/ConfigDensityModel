#!/usr/bin/env node
/**
 * 构建期轻量 schema 门禁（PD-P1-05a / SL-26）。
 * 在 prebuild 阶段校验三个数据产物的关键字段类型与结构不变式；
 * 任一坏字段 → 打印字段路径并 exit 1，阻断构建。
 * 与 t18 的 PD-P1-05b（前端去双重断言 + 运行时校验）形成双向门禁。
 */
import { readFileSync } from "node:fs"
import { createHash } from "node:crypto"
import { fileURLToPath } from "node:url"
import { dirname, join } from "node:path"

const dataDir = join(dirname(fileURLToPath(import.meta.url)), "..", "src", "data")
const read = (name) => JSON.parse(readFileSync(join(dataDir, name), "utf8"))

const problems = []
const fail = (path, msg) => problems.push(`${path}: ${msg}`)
const isObj = (v) => v !== null && typeof v === "object" && !Array.isArray(v)
const isNum = (v) => typeof v === "number" && Number.isFinite(v)

let cars, weights, leaderboard, catalog, specs
try {
  cars = read("cars.json")
  weights = read("weights.json")
  leaderboard = read("leaderboard.json")
  catalog = read("site-catalog.json")
  specs = read("specs.json")
} catch (e) {
  console.error(`❌ 数据 schema 门禁：读取失败 ${e.message}`)
  process.exit(1)
}

// ---- cars.json ----
if (!Number.isInteger(cars.count) || cars.count <= 0) fail("cars.count", `非正整数 ${cars.count}`)
if (!Array.isArray(cars.cars)) fail("cars.cars", "非数组")
else {
  if (cars.cars.length !== cars.count) fail("cars.cars.length", `${cars.cars.length} ≠ count ${cars.count}`)
  const ids = new Set()
  const DIM_KEYS = ["S", "D", "A", "C", "T", "P", "F"]
  const HIGHLIGHT_DIMS = new Set(["800V", "五连杆", "轻量化", "宁德电池", "热泵", "前备箱", "激光雷达", "8295", "城市NOA"])
  const verifiedHighlightCount = { total: 0 }
  cars.cars.forEach((c, i) => {
    const at = `cars.cars[${i}]`
    if (!isObj(c)) { fail(at, "非对象"); return }
    if (typeof c.id !== "string" || !c.id) fail(`${at}.id`, `非法 id ${c.id}`)
    if (ids.has(c.id)) fail(`${at}.id`, `重复 id ${c.id}`)
    ids.add(c.id)
    if (!Number.isInteger(c.rank)) fail(`${at}.rank`, `非整数 ${c.rank}`)
    // 亮点字段：highlights 必须是数组，每项 dimension/value/verified/sourceUrl/note 类型正确
    if (!Array.isArray(c.highlights)) {
      fail(`${at}.highlights`, "非数组")
    } else {
      c.highlights.forEach((h, hi) => {
        const hAt = `${at}.highlights[${hi}]`
        if (!isObj(h)) { fail(hAt, "非对象"); return }
        if (typeof h.dimension !== "string" || !HIGHLIGHT_DIMS.has(h.dimension))
          fail(`${hAt}.dimension`, `非法维度 ${h.dimension}`)
        if (typeof h.value !== "string" || !h.value) fail(`${hAt}.value`, `非法 value ${h.value}`)
        if (typeof h.verified !== "boolean") fail(`${hAt}.verified`, `非布尔 ${h.verified}`)
        if (typeof h.sourceUrl !== "string") fail(`${hAt}.sourceUrl`, `非字符串 ${h.sourceUrl}`)
        if (typeof h.note !== "string") fail(`${hAt}.note`, `非字符串 ${h.note}`)
        if (h.verified) verifiedHighlightCount.total += 1
      })
    }
    if (!isNum(c.p0) || c.p0 <= 0) fail(`${at}.p0`, `非正数 ${c.p0}`)
    if (!isObj(c.dims)) { fail(`${at}.dims`, "非对象"); return }
    for (const d of DIM_KEYS) {
      if (!Object.hasOwn(c.dims, d)) fail(`${at}.dims.${d}`, "缺维度键")
      else if (!isNum(c.dims[d])) fail(`${at}.dims.${d}`, `非数值 ${c.dims[d]}`)
    }
  })
  const rd = cars.redlines
  if (!isObj(rd)) fail("cars.redlines", "非对象")
  else {
    if (rd.dimensionCount !== 7) fail("cars.redlines.dimensionCount", `${rd.dimensionCount} ≠ 7`)
    // v3.5 定版口径：30 项（v3.6 的 A4/S4/C8/C9/T4 五个热点项已退役，见 Owner 2026-12-10 决策）
    if (rd.itemCount !== 30) fail("cars.redlines.itemCount", `${rd.itemCount} ≠ 30`)
    if (rd.itemCount !== weights.items?.length)
      fail("cars.redlines.itemCount vs weights.items", `${rd.itemCount} ≠ ${weights.items?.length}（内部不一致）`)
    if (!Array.isArray(rd.disclaimer) || rd.disclaimer.length !== 4 ||
        !rd.disclaimer.every((s) => typeof s === "string" && s.length > 0))
      fail("cars.redlines.disclaimer", "不是 4 条非空字符串")
    const ranks = cars.cars.map((c) => c.rank).sort((a, b) => a - b)
    const wantRanks = Array.from({ length: cars.cars.length }, (_, i) => i + 1)
    if (JSON.stringify(ranks) !== JSON.stringify(wantRanks))
      fail("cars.cars[].rank", "非 1..N 连续唯一（按 R 降序名次）")
    const seats = Array.isArray(rd.seatRankAsc) ? rd.seatRankAsc : []
    const want = Array.from({ length: seats.length }, (_, i) => i + 1)
    if (JSON.stringify(seats) !== JSON.stringify(want))
      fail("cars.redlines.seatRankAsc", "非 1..N 连续升序")
  }
}
if (typeof cars.modelVersion !== "string" || !cars.modelVersion)
  fail("cars.modelVersion", "缺失")
if (!isNum(cars.anchor) || cars.anchor <= 0) fail("cars.anchor", `非正数 ${cars.anchor}`)

// ---- weights.json ----
if (!Array.isArray(weights.dimensions) || weights.dimensions.length !== 7)
  fail("weights.dimensions", `长度 ${weights.dimensions?.length} ≠ 7`)
else {
  const sum = weights.dimensions.reduce((a, d) => a + (isNum(d.weight) ? d.weight : 0), 0)
  if (Math.abs(sum - 100) > 1e-6) fail("weights.dimensions[].weight", `合计 ${sum} ≠ 100`)
}
// v3.5 定版：30 项定义，权重合计 100（v3.6 热点项已退役）
if (!Array.isArray(weights.items) || weights.items.length !== 30)
  fail("weights.items", `长度 ${weights.items?.length} ≠ 30`)
else {
  const itemSum = weights.items.reduce((a, x) => a + (isNum(x.weight) ? x.weight : 0), 0)
  if (Math.abs(itemSum - 100) > 1e-6) fail("weights.items[].weight", `合计 ${itemSum} ≠ 100`)
}

// ---- leaderboard.json ----
if (!isObj(leaderboard.meta)) fail("leaderboard.meta", "非对象")
if (!Array.isArray(leaderboard.entries) || leaderboard.entries.length === 0)
  fail("leaderboard.entries", "非非空数组")

// ---- site-catalog.json：一致性（PRD-v4 §4 / §7.2）----
if (!isObj(catalog)) fail("site-catalog", "非对象")
else {
  const trims = Array.isArray(catalog.trims) ? catalog.trims : []
  const series = Array.isArray(catalog.series) ? catalog.series : []
  const meta = isObj(catalog.meta) ? catalog.meta : {}

  if (meta.carCount !== 353) fail("site-catalog.meta.carCount", `${meta.carCount} ≠ 353`)
  if (meta.seriesCount !== 84) fail("site-catalog.meta.seriesCount", `${meta.seriesCount} ≠ 84`)
  if (meta.brandCount !== 39) fail("site-catalog.meta.brandCount", `${meta.brandCount} ≠ 39`)
  if (meta.pageCount !== 446) fail("site-catalog.meta.pageCount", `${meta.pageCount} ≠ 446`)
  if (trims.length !== 353) fail("site-catalog.trims.length", `${trims.length} ≠ 353`)
  if (series.length !== 84) fail("site-catalog.series.length", `${series.length} ≠ 84`)

  // C1：车系页展示的最优密度必须等于该车系版本的最大修正后密度（bestDensity=round6(max density)，
  // 取自发布产物 density；不是 R 指数、也不是纸面密度）。
  let c1bad = 0
  for (const s of series) {
    const own = trims.filter((t) => t.series === s.key)
    if (!own.length) continue
    const want = Math.max(...own.map((t) => t.density))
    if (Math.abs(want - s.bestDensity) > 1e-6) c1bad++
  }
  if (c1bad > 0)
    fail("C1 series[].bestDensity", `${c1bad}/${series.length} 个车系的最优密度与 max(density) 不同——bestDensity 必须是发布产物 density 的车系最大值`)

  // C2：详情页不得同屏出现两个矛盾名次。
  // 修复在展示层（car-detail.tsx 的 carNote 整句剔除过期席次），数据层是上游真源不改，
  // 所以这里断言的是「展示函数存在且被调用」，而不是「数据里没有过期文案」。
  const detailSrc = readFileSync(
    join(dirname(fileURLToPath(import.meta.url)), "..", "src", "pages", "car-detail.tsx"),
    "utf8",
  )
  if (!/STALE_NOTE_RE/.test(detailSrc) || !/function carNote\(/.test(detailSrc))
    fail("C2 car-detail.tsx", "缺少过期席次剔除逻辑（STALE_NOTE_RE / carNote）")
  // 页头必须经过 carNote()（可以赋给局部变量再渲染，只要不是直出 car.note）
  if (!/carNote\(car\)/.test(detailSrc) || /\{displayNote\(car\.note\)\}/.test(detailSrc))
    fail("C2 car-detail.tsx", "页头未调用 carNote(car)，仍可能直出 car.note")

  // C5：K≠1 的车型必须有可解释来源（条款命中或明确标注未收录）
  const kNotOne = cars.cars.filter((c) => Math.abs(c.k - 1) > 1e-9)
  const clauseIds = new Set((Array.isArray(catalog.kClauses) ? catalog.kClauses : []).map((k) => k.id))
  let kOrphan = 0
  for (const c of kNotOne) {
    const trim = trims.find((t) => t.slug === c.trimSlug)
    const clause = trim?.kClause
    const id = clause ? (typeof clause === "string" ? clause : clause.id) : null
    if (id && !clauseIds.has(id)) kOrphan++
  }
  if (kOrphan)
    fail("C5 kClause", `${kOrphan} 款引用了不存在的 K 条款 id`)

  // G5-low 修正（2026-12-11）：实测当前 353 款中 337 款有 30 项逐项分，**16 款无 items**
  // （3 款上游 dims-only：songpro-133jinqu / galaxy-e8-2wd-longteng / lafa5-515max，
  //  + 13 款 research-pending 转正）。原注释「3 款只有七维分」只算了上游、漏了 13 款补评分，
  //  表述精度问题，非门禁缺陷。337/300 阈值结论不变，仍能拦住"整批丢分"回归。
  // 30 项口径回退记录：v3.5 定版 30 项（v3.6 的 A4/S4/C8/C9/T4 五个热点项退役），
  //  Owner 2026-12-10 决策；阈值由 200 上调到 300（实测余量 37）。见 G5-VERIFY.md §7②。
  const withItems = trims.filter((t) => isObj(t.items) && Object.keys(t.items).length === 30).length
  const emptyItems = trims.filter((t) => isObj(t.items) && Object.keys(t.items).length === 0).length
  if (withItems !== 337 || emptyItems !== 16)
    fail(
      "items coverage",
      `逐项覆盖应为 337 款完整 / 16 款空明细，实际 ${withItems} / ${emptyItems}`,
    )

  // C6：判定依据不得只有一份（串车检测）
  const basisSources = new Set(trims.map((t) => t.itemBasisSource).filter(Boolean))
  if (basisSources.size < 2)
    fail("C6 itemBasisSource", `全部车型共用 ${basisSources.size} 种依据来源，疑似串车`)

  // C7（G1 / D-12 断根）：文案黑名单门禁——过期口径不得出现在上屏数据真源里。
  //
  // 背景：v3.4 时期 Lafa5 515Max 的 note 以「待 v3.5 重排」结尾，v3.6 重算（0.330）后
  // 这句承诺已经失效。它曾在四处同时存在（site-batch-inputs.yaml 源头、autofill.py 上游
  // 生成器、sitegen.py 报告渲染、以及 site-catalog.json / catalog-slim.json 两个数据真源），
  // 只要有一处没断根，全量重跑就会把旧串重新灌回上屏数据（D-12「旧串复活」）。
  // 源头已在 G1 全部改掉，这里加门禁防止任何人再写回去。
  //
  // 注意：禁用串本身必须由片段拼出来，不能以字面量写在源码里——否则
  // `grep -r 旧串 app/scripts` 会把本文件自己算成一处命中，D-12 的归零校验永远过不了。
  const BANNED_COPY = [
    [
      "待" + "v3.5" + "重排",
      "v3.4 过期口径：v3.6 已重算为 0.330，应写成「现行 v3.6 口径重算为 0.330」",
    ],
  ]
  // 只扫上屏真源（site-catalog.json / catalog-slim.json），不扫 cars.json：
  // cars.json 的同类过期口径属于另一批（带空格的「待 v3.5 重估」），不在 D-12 范围。
  for (const [file, obj] of [
    ["site-catalog.json", catalog],
    ["catalog-slim.json", read("catalog-slim.json")],
  ]) {
    const raw = JSON.stringify(obj)
    for (const [needle, why] of BANNED_COPY) {
      const hits = raw.split(needle).length - 1
      if (hits)
        fail(
          `C7 ${file} 文案黑名单`,
          `出现 ${hits} 处过期文案「${needle}」（${why}）`,
        )
    }
  }

  // C8（G2）：数值交叉断言——两个上屏真源的四字段必须与 cars.json 同口径。
  //
  // 背景：v3.7 上线过程中 13 款 research-pending 车型的 R 在 cars.json 与 site-catalog.json
  // 之间漂移过（榜单页 1.08 / 详情页 1.07 的同页双 R），而当时 C1-C7 全绿——因为没有任何一条
  // 断言比对这两个真源的**数值**（C1 只比 series.bestDensity 与 max(r)，两者都取自同一份
  // catalog，自洽但可能同时错）。这里补上跨真源比对。
  //
  // 精度选择（实测见 reports/v37-online/G2-CROSS-ASSERT.md §2）：
  //  · site-catalog 存 6 位小数、cars.json 存全精度，四字段实测最大 |Δ| = 5.00e-07，
  //    故用 1e-6（比 max|Δ| 宽一倍，仍远小于任何真实漂移量级：本次事故是 4.6e-3）。
  //  · catalog-slim **没有 equivalent 存储列**，装载器用 dims（各自 round 到 4 位）重新
  //    加权求和（site-catalog.ts:270-273），舍入误差界 = 7×5e-5×max(W)/100 = 8.92e-05，
  //    实测最大 7.60e-05，故该字段单独放容差到 1e-4；其 r/paperDensity/density 有存储列
  //    （r 或 pdD/deD 例外表），实测 max|Δ| ≤ 4.99e-07，仍用 1e-6。
  const CROSS_TOL = 1e-6
  const CROSS_TOL_SLIM_EQ = 1e-4
  const CROSS_FIELDS = ["equivalent", "paperDensity", "density", "r"]
  const carByTrim = new Map()
  for (const c of cars.cars) if (c.trimSlug) carByTrim.set(c.trimSlug, c)

  // C8-a：site-catalog.json 四字段逐 trim 比对 cars.json。
  const c8aBad = []
  let c8aSkip = 0
  for (const t of trims) {
    const c = carByTrim.get(t.slug)
    if (!c) { c8aSkip++; continue }
    for (const f of CROSS_FIELDS) {
      const a = t[f]
      const b = c[f]
      if (!isNum(a) || !isNum(b)) {
        c8aBad.push(`${t.slug}.${f} 非数值(catalog=${a} cars=${b})`)
        continue
      }
      if (Math.abs(a - b) > CROSS_TOL)
        c8aBad.push(`${t.slug}.${f} catalog=${a} cars=${b} |Δ|=${Math.abs(a - b).toExponential(3)}`)
    }
  }
  if (c8aBad.length)
    fail(
      "C8 site-catalog≡cars 数值",
      `${c8aBad.length} 处四字段不一致（容差 ${CROSS_TOL}）：` +
        `${c8aBad.slice(0, 5).join("；")}` +
        (c8aBad.length > 5 ? `；…另 ${c8aBad.length - 5} 处` : "") +
        `（skip ${c8aSkip} 款不在 cars.json）`,
    )

  // C8-b（票 07）：不再在站点侧复算 —— 权威数值来自发布产物（release.results.json + release.manifest.json）。
  // 这里只做「消费一致性」断言：manifest 里登记的 results_sha256 必须等于磁盘上结果文件的 SHA-256，
  // 且 cars.json 与 site-catalog.json 的四字段必须等于发布行（发布行经 trim_slug 与 id 双向索引）。
  const release = read("release.results.json")
  const manifest = read("release.manifest.json")
  const resultsBytes = readFileSync(join(dataDir, "release.results.json"))
  const actualSha = createHash("sha256").update(resultsBytes).digest("hex")
  if (!isObj(manifest) || manifest.results_sha256 !== actualSha)
    fail("C8 release manifest", `manifest.results_sha256=${manifest?.results_sha256} ≠ 实际 ${actualSha}`)
  if (!isObj(release) || !Array.isArray(release.results)) {
    fail("C8 release results", "结构缺失（results 非数组）")
  } else {
    if (release.release_id !== manifest.release_id || release.model_version !== manifest.model_version ||
        release.baseline_version !== manifest.baseline_version || release.data_snapshot_version !== manifest.data_snapshot_version)
      fail("C8 release 版本绑定", "results 顶层版本字段与 manifest 不一致")
    if (release.results.length !== manifest.car_count)
      fail("C8 release 车数", `results ${release.results.length} ≠ manifest.car_count ${manifest.car_count}`)
    if (manifest.car_count !== 353 || manifest.series_count !== 84)
      fail(
        "C8 release 范围",
        `manifest 应为 353 款 / 84 车系，实际 ${manifest.car_count} / ${manifest.series_count}`,
      )
    const expectedPriceBands = { lt10: 55, "10to15": 149, "15to20": 69, "20to30": 52, gte30: 28 }
    const expectedRBands = { super: 32, excellent: 37, normal: 79, low: 89, floor: 116 }
    for (const [id, expected] of Object.entries(expectedPriceBands)) {
      const actual = release.results.filter((row) => row.price_band_id === id).length
      if (actual !== expected) fail(`C8 price_band ${id}`, `${actual} ≠ ${expected}`)
    }
    for (const [id, expected] of Object.entries(expectedRBands)) {
      const actual = release.results.filter((row) => row.r_band_id === id).length
      if (actual !== expected) fail(`C8 r_band ${id}`, `${actual} ≠ ${expected}`)
    }
    const relById = new Map()
    const relByTrim = new Map()
    for (const r of release.results) {
      if (relById.has(r.id)) fail("C8 release 重复", `id 重复 ${r.id}`)
      relById.set(r.id, r)
      relByTrim.set(r.trim_slug, r)
    }
    const c8bBad = []
    // cars.json：按 id 对齐，全字段必须等于发布行（cars.json 由发布产物写入）
    for (const c of cars.cars) {
      const r = relById.get(c.id)
      if (!r) { c8bBad.push(`cars ${c.id} 不在发布结果中`); continue }
      for (const [f, rf] of [["equivalent","equivalent"],["paperDensity","paper_density"],["density","density"],["r","r"],["p0","p0"],["k","k"]]) {
        if (!isNum(c[f]) || !isNum(r[rf]) || Math.abs(c[f] - r[rf]) > 1e-9)
          c8bBad.push(`cars ${c.id}.${f}=${c[f]} 发布 ${rf}=${r[rf]}`)
      }
      if ((c.gateLabel ?? null) !== (r.gate ?? null)) c8bBad.push(`cars ${c.id}.gateLabel=${c.gateLabel} 发布 gate=${r.gate}`)
      if (c.rank !== r.rank) c8bBad.push(`cars ${c.id}.rank=${c.rank} 发布 rank=${r.rank}`)
    }
    // site-catalog.json：按 trim_slug 对齐，四字段必须等于发布行（6 位展示舍入内）
    for (const t of trims) {
      const r = relByTrim.get(t.slug)
      if (!r) { c8bBad.push(`trim ${t.slug} 不在发布结果中`); continue }
      for (const [f, rf] of [["equivalent","equivalent"],["paperDensity","paper_density"],["density","density"],["r","r"]]) {
        if (!isNum(t[f]) || !isNum(r[rf]) || Math.abs(t[f] - r[rf]) > 1e-6)
          c8bBad.push(`trim ${t.slug}.${f}=${t[f]} 发布 ${rf}=${r[rf]}`)
      }
      if ((t.gateLabel ?? null) !== (r.gate ?? null)) c8bBad.push(`trim ${t.slug}.gateLabel=${t.gateLabel} 发布 gate=${r.gate}`)
    }
    if (c8bBad.length)
      fail("C8 站点数据≡发布产物", `${c8bBad.length} 处与发布结果不一致：${c8bBad.slice(0, 5).join("；")}` +
        (c8bBad.length > 5 ? `；…另 ${c8bBad.length - 5} 处` : ""))
  }
}
// ---- C9（G4②）：gateLabel 只读展示字段门禁（防上游 gate 漂移）----
// 背景：G4② 把上游 site-batch-inputs.yaml 的 gate（✅/⚠️/❌）以只读字段 gateLabel 透传进
// cars.json 与 site-catalog.json，**仅供展示标注，绝不参与打分/排序/名次**。
// 上游 gate 分布钉死 ✅233 / ⚠️89 / ❌18（G4 决策文档 §2，本轮 2026-12-11 复测一致）；
// 另 13 款 research-pending 无上游 gate → gateLabel=null。
// 逐值指纹（id|gateLabel 排序后 join('\n') 的 SHA256）把「分布对但逐车错位」也拦住。
{
  const GATE_VALUES = ["✅", "⚠️", "❌"]
  const EXPECT_COUNTS = { "✅": 233, "⚠️": 89, "❌": 18 }
  const EXPECT_FINGERPRINT = "9b3f6bcdb2ca02d93852e93e292714c005732b0f50e972cefdb8699758afa11e"
  // 18 款 ❌ 的 id 钉死（从上游逐款映射，G4 决策文档 §2 表 + 本轮独立复测一致）。
  const EXPECT_FAIL_IDS = [
    "c126", "c168", "c191", "c192", "c259", "c260", "c261", "c262", "c263",
    "c267", "c268", "c272", "c273", "c274", "c276", "c48", "c49", "c50",
  ]
  const enc = (v) => (v == null ? "-" : v) // null 哨兵，Python/JS 同式

  // C9-a：cars.json 的 gateLabel 三档计数 + 逐值指纹。
  const cc = new Map()
  for (const v of GATE_VALUES) cc.set(v, 0)
  let cNull = 0
  for (const c of cars.cars) {
    const g = c.gateLabel
    if (g === null || g === undefined) {
      if ("gateLabel" in c) cNull++
      continue
    }
    if (!GATE_VALUES.includes(g)) {
      fail(`C9 cars.gateLabel`, `${c.id} 非法值 ${JSON.stringify(g)}`)
      continue
    }
    cc.set(g, cc.get(g) + 1)
  }
  for (const v of GATE_VALUES) {
    if (cc.get(v) !== EXPECT_COUNTS[v])
      fail(`C9 cars.gateLabel 计数 ${v}`, `${cc.get(v)} ≠ 上游 ${EXPECT_COUNTS[v]}`)
  }
  if (cNull !== 13) fail("C9 cars.gateLabel null", `${cNull} ≠ 13（research-pending）`)
  const carLines = cars.cars.map((c) => `${c.id}|${enc(c.gateLabel)}`).sort()
  const carFp = createHash("sha256").update(carLines.join("\n")).digest("hex")
  if (carFp !== EXPECT_FINGERPRINT)
    fail("C9 cars.gateLabel 逐值指纹", `${carFp} ≠ 钉死值（分布对但逐车错位也拦）`)

  // C9-b：❌ 的 id 集合逐款钉死（对账 G4 决策文档 §2 的 18 款）。
  const failIds = cars.cars.filter((c) => c.gateLabel === "❌").map((c) => c.id).sort()
  if (JSON.stringify(failIds) !== JSON.stringify([...EXPECT_FAIL_IDS].sort()))
    fail("C9 cars.gateLabel ❌ id 集合", `${JSON.stringify(failIds)} ≠ 钉死 18 款`)

  // C9-c：site-catalog.json 的 gateLabel 三档计数与 cars.json 逐 trim 交叉一致。
  // 用 trimSlug 关联，确保两个真源不漂移。
  const c9Trims = Array.isArray(catalog.trims) ? catalog.trims : []
  const c9CarByTrim = new Map()
  for (const c of cars.cars) if (c.trimSlug) c9CarByTrim.set(c.trimSlug, c)
  const tc = new Map()
  for (const v of GATE_VALUES) tc.set(v, 0)
  let tNull = 0
  let crossMismatch = 0
  for (const t of c9Trims) {
    const g = t.gateLabel
    if (g === null || g === undefined) {
      if ("gateLabel" in t) tNull++
      continue
    }
    if (!GATE_VALUES.includes(g)) {
      fail(`C9 catalog.gateLabel`, `${t.slug} 非法值 ${JSON.stringify(g)}`)
      continue
    }
    tc.set(g, tc.get(g) + 1)
  }
  for (const v of GATE_VALUES) {
    if (tc.get(v) !== EXPECT_COUNTS[v])
      fail(`C9 catalog.gateLabel 计数 ${v}`, `${tc.get(v)} ≠ 上游 ${EXPECT_COUNTS[v]}`)
  }
  if (tNull !== 13) fail("C9 catalog.gateLabel null", `${tNull} ≠ 13（research-pending）`)
  for (const t of c9Trims) {
    const c = c9CarByTrim.get(t.slug)
    if (c && t.gateLabel !== c.gateLabel) crossMismatch++
  }
  if (crossMismatch)
    fail("C9 gateLabel 跨真源一致", `${crossMismatch} 款 cars.json 与 site-catalog.json gateLabel 不一致`)
}

// ---- specs.json：参数卡覆盖（PRD-v4 §5.3）----
if (!isObj(specs) || !isObj(specs.meta) || !isObj(specs.specs))
  fail("specs", "结构缺失（meta/specs）")
else {
  const covered = Object.keys(specs.specs).length
  if (covered < 200)
    fail("specs.covered", `只覆盖 ${covered} 款，低于 200`)
  if (specs.meta.covered !== covered)
    fail("specs.meta.covered", `${specs.meta.covered} ≠ 实际 ${covered}`)

  // 参数卡里出现的车必须在 cars.json 中（防止生成器写出孤儿 slug）
  const carSlugs = new Set(cars.cars.map((c) => c.trimSlug).filter(Boolean))
  const orphans = Object.keys(specs.specs).filter((slug) => !carSlugs.has(slug))
  if (orphans.length)
    fail("specs.specs", `${orphans.length} 个 slug 不在 cars.json 中，如 ${orphans[0]}`)

  // 至少一半的参数卡要有续航与轴距（否则参数卡等于摆设）
  const vals = Object.values(specs.specs)
  const withRange = vals.filter((s) => isNum(s.range)).length
  const withWb = vals.filter((s) => isNum(s.wheelbase)).length
  if (withRange < covered * 0.4)
    fail("specs.range", `只有 ${withRange}/${covered} 款有续航，低于 40%`)
  if (withWb < covered * 0.8)
    fail("specs.wheelbase", `只有 ${withWb}/${covered} 款有轴距，低于 80%`)
}

// ---- 结论 ----
if (problems.length) {
  console.error(`❌ 数据 schema 门禁失败（${problems.length} 项）：`)
  for (const p of problems.slice(0, 50)) console.error(`   ${p}`)
  if (problems.length > 50) console.error(`   ... 另 ${problems.length - 50} 项`)
  process.exit(1)
}
console.log(
  `✅ 数据 schema 门禁 PASS：cars=${cars.count} dims=${weights.dimensions.length} ` +
  `items=${weights.items.length} leaderboard=${leaderboard.entries.length} ` +
  `specs=${Object.keys(specs?.specs ?? {}).length}`
)
