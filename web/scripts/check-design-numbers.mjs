#!/usr/bin/env node
/**
 * 设计稿数值一致性校验（t7）。
 *
 * 为什么需要这个脚本：
 *   设计稿（design/densitypick/*.html）与 React 工程讲的是同一套口径，但两边的数字
 *   是各自手写的。v3.6 上线后「30 项 → 35 项」「−0.88 → −0.89」「高亮 11 款 → 6 款」
 *   这类改动只能靠人眼对一遍，改漏一处就出现「首页说 6 款、图例说 11 款」。
 *   本脚本把设计稿里的关键数字**逐个正则抽出来**，与 data 真源当场算出的值比对。
 *
 * 数据真源怎么取（这是脚本的关键）：
 *   不复制公式、不写第二份实现 —— 用 Vite 的 SSR 加载器直接 import 工程里的
 *   `src/lib/peer.ts`，拿到 PEER_STATS（t7 起「比同价位」口径的唯一来源）。
 *   于是本脚本校验的是「设计稿 vs 工程代码」，不是「设计稿 vs 另一份手抄常量」。
 *
 * 退出码语义（两段，别混）：
 *   · 数据侧不变式（--strict 无关，恒为 error）：itemBasis 覆盖、档内款数之和、
 *     明细覆盖数、slim 投影一致性。任一条坏 → exit 1。这些是 t7 的写域，必须绿。
 *   · 设计稿数字：缺失记为 skipped（文件被改到一半/删了不误红），
 *     与真源不符记为 drift，并标注该文件的归属任务（owner）。
 *     默认模式 exit 0 只表示「数据侧全绿」；drift 会全量打印，不会静默。
 *     `--strict` 让 drift 也变成 exit 1，用于别的任务改完设计稿后的复检。
 *
 * 用法：
 *   node scripts/check-design-numbers.mjs            # 数据侧门禁 + 设计稿全量报告
 *   node scripts/check-design-numbers.mjs --strict   # 设计稿也必须逐个对上
 */
import { readFileSync, existsSync } from "node:fs"
import { fileURLToPath } from "node:url"
import { dirname, join, resolve } from "node:path"
import { createServer } from "vite"

const APP_DIR = resolve(dirname(fileURLToPath(import.meta.url)), "..")
const REPO_DIR = resolve(APP_DIR, "..")
const DESIGN_DIR = join(REPO_DIR, "design", "densitypick")
const STRICT = process.argv.includes("--strict")

const readJson = (rel) => JSON.parse(readFileSync(join(APP_DIR, rel), "utf8"))

const problems = [] // 数据侧：必须为 0
const drifts = [] // 设计稿：归属别的任务
const passes = []
const skips = []
const err = (msg) => problems.push(msg)

/* ── 1. 数据侧不变式：t7 写域内的口径必须自洽 ──────────────────────────────── */

let catalog, slim
try {
  catalog = readJson("src/data/site-catalog.json")
  slim = readJson("src/data/catalog-slim.json")
} catch (e) {
  console.error(`❌ 数据读取失败：${e.message}`)
  process.exit(1)
}

const itemIds = catalog.items.map((i) => i.id)
const basis = catalog.meta.itemBasis ?? {}
const basisKeys = Object.keys(basis)
const NEW_ITEM_IDS = ["A4", "S4", "C8", "C9", "T4"]

// 1a. itemBasis 必须覆盖全部得分项（v3.6 起 35 项，不能停在 30 键）
const missingBasis = itemIds.filter((id) => !basis[id])
if (missingBasis.length)
  err(`site-catalog.json meta.itemBasis 缺 ${missingBasis.length} 项：${missingBasis.join(",")}`)
else passes.push(`itemBasis 覆盖全部 ${itemIds.length} 项得分项`)

// 1b. v3.6 新增 5 项必须有判定依据（可复算），且文案点名的来源项必须与真实推导一致。
//     只要求「写了某个来源项」不够：C9 写「与 C1 同值」也能骗过泛匹配，但 C9 实际取自 C4。
const REQUIRED_SOURCES = {
  A4: ["A2"],
  S4: ["S2", "S3"],
  C8: ["C4", "C5"],
  C9: ["C4"],
  T4: ["T1", "T2", "T3"],
}
for (const id of NEW_ITEM_IDS) {
  const text = basis[id]
  if (!text) {
    err(`v3.6 新增项 ${id} 无 itemBasis`)
    continue
  }
  const lacking = REQUIRED_SOURCES[id].filter((src) => !String(text).includes(src))
  if (lacking.length)
    err(`v3.6 新增项 ${id} 的 itemBasis 未写明来源项 ${lacking.join("/")}，不可复算：${text.slice(0, 40)}`)
}
if (NEW_ITEM_IDS.every((id) => basis[id])) passes.push(`v3.6 新增 5 项（${NEW_ITEM_IDS.join("/")}）均有 itemBasis`)

// 1c. 文案里不得残留 DEAI 黑名单符号（与 generate_site_catalog.py 的 deai_typography 同规则）
for (const [id, text] of Object.entries(basis)) {
  for (const sym of ["——", "→"]) {
    if (String(text).includes(sym)) err(`itemBasis[${id}] 含未登记符号「${sym}」`)
  }
}

// 1d. slim 投影必须与全量一致（catalog-slim 的 itemBasis 是按 items 序的数组）
const slimBasis = (slim.meta.find(([k]) => k === "itemBasis") ?? [])[1]
if (!Array.isArray(slimBasis)) err("catalog-slim.json meta.itemBasis 不是数组")
else {
  const slimMissing = itemIds.filter((_, i) => slimBasis[i] == null)
  if (slimMissing.length)
    err(`catalog-slim.json itemBasis 有 ${slimMissing.length} 个空位（${slimMissing.join(",")}），` +
      `请重跑 python3 scripts/generate_data.py --slim-only`)
  else passes.push("catalog-slim.json itemBasis 与 site-catalog.json 同长同序")
}

/* ── 2. 真源统计：直接 import 工程代码，不复制公式 ─────────────────────────── */

const server = await createServer({
  root: APP_DIR,
  server: { middlewareMode: true },
  appType: "custom",
  logLevel: "error",
})
let peer, dataMod, catalogMod
try {
  peer = await server.ssrLoadModule("/src/lib/peer.ts")
  dataMod = await server.ssrLoadModule("/src/lib/data.ts")
  catalogMod = await server.ssrLoadModule("/src/lib/site-catalog.ts")
} finally {
  await server.close()
}

const S = peer.PEER_STATS
const pct = (v, digits = 0) => peer.formatDelta(v, digits)
const corr = (v) => peer.formatCorrelation(v, 2)
const f3 = (v) => v.toFixed(3)

// 2a. 档内款数之和 = 全站款数（分档不能漏车，也不能重叠）
const bucketSum = S.buckets.reduce((a, b) => a + b.count, 0)
if (bucketSum !== S.carCount) err(`五档款数之和 ${bucketSum} ≠ 全站 ${S.carCount}`)
else passes.push(`五档款数之和 = ${S.carCount}，无漏无重`)

// 2b. 明细覆盖 = 有 + 缺
if (S.itemsCovered + S.itemsMissing !== S.carCount)
  err(`明细覆盖 ${S.itemsCovered} + 缺 ${S.itemsMissing} ≠ ${S.carCount}`)
if (peer.ITEMS_COVERED !== S.itemsCovered) err("ITEMS_COVERED 与 PEER_STATS.itemsCovered 不同值（又长出两套口径）")
else passes.push(`明细覆盖单一来源：${S.itemsCovered}/${S.carCount}（缺 ${S.itemsMissing}）`)

// 2c. 高亮款数必须来自同一阈值
const highs = peer.CARS_BY_PEER.filter((c) => peer.peerDelta(c) >= peer.HIGH_DELTA_THRESHOLD)
if (highs.length !== S.highDeltaCount)
  err(`HIGH_DELTA_THRESHOLD 命中 ${highs.length} 款 ≠ PEER_STATS.highDeltaCount ${S.highDeltaCount}`)
else passes.push(`高亮（Δ ≥ ${pct(peer.HIGH_DELTA_THRESHOLD)}）${S.highDeltaCount} 款，与图例/aria-label 同源`)

// 2d. 旧导出名必须是 PEER_STATS 的投影：任何一个自己再算一遍就会在这几条上破。
//     （这条同时是「统计值无重复硬编码」的门禁：页面/图例再写死一个 6 就与这里不符。）
const projections = [
  ["PEARSON_PRICE_R", peer.PEARSON_PRICE_R, S.pearsonPriceR],
  ["PEARSON_PRICE_DELTA", peer.PEARSON_PRICE_DELTA, S.pearsonPriceDelta],
  ["ITEMS_COVERED", peer.ITEMS_COVERED, S.itemsCovered],
]
for (const [name, actual, expected] of projections) {
  if (actual !== expected) err(`${name} 与 PEER_STATS 不同值（${actual} ≠ ${expected}），又长出第二套口径`)
}
for (const b of S.buckets) {
  if (peer.BUCKET_COUNTS[b.id] !== b.count) err(`BUCKET_COUNTS[${b.id}] 与 PEER_STATS 不同值`)
  if (peer.BUCKET_TYPICAL_MEDIAN[b.id] !== b.typical) err(`BUCKET_TYPICAL_MEDIAN[${b.id}] 与 PEER_STATS 不同值`)
}
if (!problems.length)
  passes.push("旧导出名（PEARSON_* / ITEMS_COVERED / BUCKET_*）全部是 PEER_STATS 的投影")

// 2e. 新增 5 项的 itemBasis 写了「可复算：X = ...」，就当场复算一遍。
//     文案与数据脱钩是这类「判定依据」最常见的腐坏方式：改了公式忘改文案。
//     有逐项分的 trim 必须逐个等式成立；没有逐项分的（按维度折算）本就不产出这 5 项。
const DERIVATIONS = [
  { id: "A4", expr: (i) => i.A2, text: "A4 = A2" },
  { id: "S4", expr: (i) => (i.S2 + i.S3) / 2, text: "S4 = (S2+S3)/2" },
  { id: "C8", expr: (i) => (i.C4 + i.C5) / 2, text: "C8 = (C4+C5)/2" },
  { id: "C9", expr: (i) => i.C4, text: "C9 = C4" },
  { id: "T4", expr: (i) => (i.T1 + i.T2 + i.T3) / 3, text: "T4 = (T1+T2+T3)/3" },
]
{
  const withItems = catalog.trims.filter((t) => t.items && t.items.A4 != null)
  for (const d of DERIVATIONS) {
    const broken = withItems.filter((t) => Math.abs(t.items[d.id] - d.expr(t.items)) > 1e-4)
    if (broken.length)
      err(
        `${d.id} 的 itemBasis 声称「${d.text}」，但 ${broken.length} 款对不上（首例 ${broken[0].slug}：` +
          `实际 ${broken[0].items[d.id]} vs 复算 ${d.expr(broken[0].items)}）`,
      )
  }
  if (!problems.length)
    passes.push(
      `新增 5 项判定依据可复算：${withItems.length} 款逐车核对 ${DERIVATIONS.map((d) => d.id).join("/")} 全成立`,
    )
}

/* ── 3. 设计稿逐项比对 ─────────────────────────────────────────────────── */

const OWNER = {
  "home.html": "T1",
  "method.html": "T2",
  "rankings.html": "T3",
  "car-detail.html": "T4",
  "series.html": "T5",
  "series-detail.html": "T5",
  "not-found.html": "—",
}

const cache = new Map()
function designText(file) {
  if (cache.has(file)) return cache.get(file)
  const p = join(DESIGN_DIR, file)
  const text = existsSync(p) ? readFileSync(p, "utf8") : null
  cache.set(file, text)
  return text
}

/**
 * 一条检查 = 在某个设计页里抽出「应该等于真源的值」。
 * re 必须带命名分组 value；抽不到 → skipped（不算失败）。
 */
const checks = []
const check = (file, label, re, expected) => checks.push({ file, label, re, expected })

// 首页：五档行「37 款 · 典型 0.338」
for (const b of S.buckets) {
  const label = b.label
  check(
    "home.html",
    `首页五档 ${label} 款数`,
    new RegExp(`${label}<span>(\\d+) 款 · 典型`),
    String(b.count),
  )
  check(
    "home.html",
    `首页五档 ${label} 典型密度`,
    new RegExp(`${label}<span>\\d+ 款 · 典型 ([0-9.]+)`),
    f3(b.typical),
  )
}
// 首页：图例与 aria-label 的高亮款数（同一阈值）
check("home.html", "首页图例「高 10% 以上（N 款）」", /比同价位高 10% 以上（(\d+) 款）/, String(S.highDeltaCount))
check(
  "home.html",
  "首页散点 aria-label 高亮款数",
  /aria-label="[^"]*?其中 (\d+) 款高出 10% 以上/,
  String(S.highDeltaCount),
)
check("home.html", "首页散点图注 r 值", /相关系数 r = ([+−][0-9.]+)/, corr(S.pearsonPriceDelta))
check("home.html", "首页「越贵越少」相关系数", /相关系数 ([−][0-9.]+)）/, corr(S.pearsonPriceR))
check("home.html", "首页得分项数", /7 个维度、(\d+) 项配置/, String(itemIds.length))
check("home.html", "首页全站款数", /(\d+) 款在售新能源车/, String(S.carCount))

// 方法页：五档表四列
S.buckets.forEach((b, i) => {
  const row = b.label.replace(" – ", " – ")
  check("method.html", `方法页五档表 ${row} 款数`, new RegExp(`<tr><td>${row}</td><td class="num">(\\d+)</td>`), String(b.count))
  check(
    "method.html",
    `方法页五档表 ${row} 典型密度`,
    new RegExp(`<tr><td>${row}</td><td class="num">\\d+</td><td class="num">([0-9.]+)</td>`),
    f3(b.typical),
  )
  check(
    "method.html",
    `方法页五档表 ${row} 档内最优`,
    new RegExp(`<tr><td>${row}</td><td class="num">\\d+</td><td class="num">[0-9.]+</td><td class="num">([+−]\\d+%)</td>`),
    pct(b.bestDelta),
  )
})
check("method.html", "方法页旧口径相关系数", /全站相关系数 <b>([−][0-9.]+)<\/b>/, corr(S.pearsonPriceR))
check("method.html", "方法页归一化后相关系数", /降到 <b>([+−][0-9.]+)<\/b>/, corr(S.pearsonPriceDelta))
check("method.html", "方法页缺明细款数", /<b>(\d+) 款车没有逐项明细/, String(S.itemsMissing))
check("method.html", "方法页有明细款数", /(\d+) 款有完整 35 项/, String(S.itemsCovered))
check("method.html", "方法页得分项总数", /7 个维度 (\d+) 项的权重表/, String(itemIds.length))
check("method.html", "方法页 delta 区间下界", /分布范围是 ([−+]\d+%)/, pct(S.deltaMin))
check("method.html", "方法页 delta 区间上界", /分布范围是 [−+]\d+% ~ ([−+]\d+%)/, pct(S.deltaMax))

// 榜单页：旧口径相关系数（归一化前的锚点说明）
check("rankings.html", "榜单页旧口径相关系数", /价格几乎决定了名次（相关系数 ([−][0-9.]+)）/, corr(S.pearsonPriceR))

// 详情页 / 车系页：得分项总数
check("car-detail.html", "详情页得分项总数", /7 个维度 (\d+) 项/, String(itemIds.length))

for (const c of checks) {
  const text = designText(c.file)
  if (text == null) {
    skips.push(`${c.file} · ${c.label}（文件不存在，跳过）`)
    continue
  }
  const m = c.re.exec(text)
  if (!m) {
    skips.push(`${c.file} · ${c.label}（设计稿未出现该写法，跳过）`)
    continue
  }
  if (m[1] === c.expected) passes.push(`${c.file} · ${c.label} = ${m[1]}`)
  else
    drifts.push(
      `${c.file} · ${c.label}：设计稿 ${m[1]} ≠ 真源 ${c.expected}` +
        `（owner ${OWNER[c.file] ?? "—"}${c.file === "rankings.html" && c.label.includes("旧口径") ? "；注：该页 -0.34 那句也需按新口径复核" : ""}）`,
    )
}

/* ── 3b. 逐行断言：列表页的每一行都必须与 peer.ts 逐字段相等 ─────────────────
 *
 * 为什么单点断言不够：t14 实测过，rankings.html 50 行里有 42 行密度错、
 * 36 行 Δ 错，而当时脚本只断言了「相关系数 −0.89」一个标量，--strict 仍然 exit 0。
 * 一个数字对不代表一张表对。所以这里把三屏的**每一行**都抽出来，
 * 用 effectiveDensity / peerDelta / peerRankOf 逐字段对账。
 *
 * 归属：这些是「设计稿 vs 工程代码」的差异，按本脚本既有语义记 drift（--strict 才失败）。
 */
const ROWS_ANCHOR = dataMod.ANCHOR
const { CARS } = dataMod
const SITE = catalogMod.SITE_CATALOG ?? catalogMod.default
const bySlug = new Map(CARS.map((c) => [c.trimSlug, c]))
const truthOf = (c) => ({
  dens: f3(peer.effectiveDensity(c)),
  delta: pct(peer.peerDelta(c)),
  r: (peer.effectiveDensity(c) / ROWS_ANCHOR).toFixed(2),
  rank: peer.peerRankOf(c),
})

// 逐行对账的通用执行器：rows = [{ file, where, slug, dens, delta, r }]
const rowDrifts = []
const rowCounts = { "rankings.html": 0, "home.html": 0, "series.html": 0 }
function reconcileRows(file, rows) {
  for (const row of rows) {
    rowCounts[file]++
    const car = bySlug.get(row.slug)
    if (!car) {
      rowDrifts.push(`${file} · ${row.where} · slug「${row.slug}」在 cars.json 里不存在`)
      continue
    }
    const t = truthOf(car)
    const bad = []
    if (row.dens != null && row.dens !== t.dens) bad.push(`密度 ${row.dens} ≠ ${t.dens}`)
    if (row.delta != null && row.delta !== t.delta) bad.push(`Δ ${row.delta} ≠ ${t.delta}`)
    if (row.r != null && row.r !== t.r) bad.push(`R ${row.r} ≠ ${t.r}`)
    if (bad.length) rowDrifts.push(`${file} · ${row.where} · ${car.name}：${bad.join("；")}`)
  }
}

// 3b-1 榜单页全部行
{
  const text = designText("rankings.html")
  if (text == null) skips.push("rankings.html · 逐行对账（文件不存在，跳过）")
  else {
    const ul = text.slice(text.indexOf('<ol class="rank-list">'))
    const body = ul.slice(0, ul.indexOf("</ol>"))
    const rows = []
    const re = /car-detail\.html\?car=([a-z0-9-]+)"[\s\S]*?密度\s+([\d.]+)[\s\S]*?rank-delta-num">([^<]+)<[\s\S]*?rank-r">R\s*([\d.]+)</g
    for (const m of body.matchAll(re)) {
      rows.push({ where: `第 ${rows.length + 1} 行`, slug: m[1], dens: m[2], delta: m[3].trim(), r: m[4] })
    }
    reconcileRows("rankings.html", rows)
  }
}

// 3b-2 首页前八
{
  const text = designText("home.html")
  if (text == null) skips.push("home.html · 逐行对账（文件不存在，跳过）")
  else {
    const sec = text.slice(text.indexOf('id="rank-heading"'))
    const ul = sec.slice(sec.indexOf('<ul class="rank-list">'))
    const body = ul.slice(0, ul.indexOf("</ul>"))
    const rows = []
    const re = /car-detail\.html\?car=([a-z0-9-]+)"[\s\S]*?密度\s+([\d.]+)[\s\S]*?rank-delta">([^<]+)<[\s\S]*?rank-r">R\s*([\d.]+)</g
    for (const m of body.matchAll(re)) {
      rows.push({ where: `第 ${rows.length + 1} 行`, slug: m[1], dens: m[2], delta: m[3].trim(), r: m[4] })
    }
    reconcileRows("home.html", rows)
    // 首页前八必须等于 peer.ts 的 TOP_SPREAD（同批同序）
    const expect = peer.TOP_SPREAD.map((c) => c.trimSlug)
    const actual = rows.map((r) => r.slug)
    if (expect.join() !== actual.join())
      rowDrifts.push(
        `home.html · 前八 ≠ peer.ts TOP_SPREAD：设计稿 [${actual.join(", ")}]，真源 [${expect.join(", ")}]`,
      )
  }
}

// 3b-3 车系目录 46 行（每行展示的是该车系 delta 最高的版本）
{
  const text = designText("series.html")
  if (text == null) skips.push("series.html · 逐行对账（文件不存在，跳过）")
  else {
    const slug2key = new Map(SITE.series.map((s) => [s.slug, s.key]))
    const bestOfSeries = new Map()
    for (const c of CARS) {
      const cur = bestOfSeries.get(c.series)
      if (!cur || peer.peerDelta(c) > peer.peerDelta(cur)) bestOfSeries.set(c.series, c)
    }
    const rows = []
    const re = /series-detail\.html\?series=([a-z0-9-]+)"[\s\S]*?<span class="series-best">[^<]*<span>[^<]*?密度\s+([\d.]+)<\/span><\/span>[\s\S]*?series-delta-cell">([+\u2212-]?\d+%)/g
    for (const m of text.matchAll(re)) {
      const key = slug2key.get(m[1])
      const car = key ? bestOfSeries.get(key) : null
      if (!car) {
        rowDrifts.push(`series.html · slug「${m[1]}」无法映射到车系最值车型（site-catalog.series 映射失败）`)
        rowCounts["series.html"]++
        continue
      }
      rows.push({ where: m[1], slug: car.trimSlug, dens: m[2], delta: m[3].trim(), r: null })
    }
    reconcileRows("series.html", rows)
  }
}

if (rowDrifts.length) drifts.push(...rowDrifts)
else
  passes.push(
    `逐行对账：rankings.html ${rowCounts["rankings.html"]} 行、home.html ${rowCounts["home.html"]} 行、` +
      `series.html ${rowCounts["series.html"]} 行，逐字段与 peer.ts 相等`,
  )

/* ── 4. 页面/组件里是否又长出第二套口径 ─────────────────────────────────── */

// peer.ts 已经导出 PEER_STATS / HIGH_DELTA_THRESHOLD / formatCorrelation，
// 页面再写一个 0.1、再 toFixed 拼一次「−0.89」，就是第二套实现。
// 这些文件不在 t7 写域 → 记为 drift（owner 见下），默认不失败、--strict 才失败。
const CODE_OWNER = {
  "components/peer-scatter.tsx": "T8",
  "pages/overview.tsx": "T8",
  "pages/method.tsx": "T10",
  "pages/rankings.tsx": "T3",
  "pages/car-detail.tsx": "T4",
  "pages/trim-detail.tsx": "T4",
}
const DUP_PATTERNS = [
  { re: /const\s+HIGHLIGHT_DELTA\s*=\s*(0?\.\d+)/, hint: (m) => `自定义高亮阈值 ${m[1]}，应改为 import HIGH_DELTA_THRESHOLD` },
  { re: /(?:^|[^\w.])0\.1\s*\)\s*\)?\s*(?:\/\/|$)/m, hint: () => "裸 0\.1 阈值出现在比较里，应改用 HIGH_DELTA_THRESHOLD" },
  { re: /Math\.abs\((\w*PEARSON\w*)\)\.toFixed\(2\)/, hint: (m) => `手工拼 ${m[1]} 文案，应改用 formatCorrelation()` },
  { re: /["'`]−0\.8[89]["'`]/, hint: () => "写死的相关系数文案（−0.88/−0.89），会与真源脱钩" },
  { re: /["'`][+−]0\.01["'`]/, hint: () => "写死的归一化后相关系数（±0.01），会与真源脱钩" },
]
for (const [rel, owner] of Object.entries(CODE_OWNER)) {
  const p = join(APP_DIR, "src", rel)
  if (!existsSync(p)) continue
  const text = readFileSync(p, "utf8")
  for (const { re, hint } of DUP_PATTERNS) {
    const m = re.exec(text)
    if (!m) continue
    const lineNo = text.slice(0, m.index).split("\n").length
    drifts.push(`src/${rel}:${lineNo} · ${hint(m)}（owner ${owner}）`)
  }
}

/* ── 5. 报告 ───────────────────────────────────────────────────────────── */

const line = (s) => console.log(s)
line(`设计稿数值一致性校验 · ${STRICT ? "strict" : "default"} 模式`)
line(`真源：src/lib/peer.ts PEER_STATS（carCount ${S.carCount} / itemsCovered ${S.itemsCovered} / ` +
  `pearsonR ${corr(S.pearsonPriceR)} / pearsonΔ ${corr(S.pearsonPriceDelta)} / 高亮 ${S.highDeltaCount} 款）`)
line("")
line(`✔ 通过 ${passes.length} 项`)
for (const p of passes) line(`   · ${p}`)
if (skips.length) {
  line("")
  line(`↷ 跳过 ${skips.length} 项（设计稿未命中写法或文件缺失，不计失败）`)
  for (const s of skips) line(`   · ${s}`)
}
if (drifts.length) {
  line("")
  line(`± 设计稿待改 ${drifts.length} 项（design/ 不在 t7 写域，由 owner 任务改）`)
  for (const d of drifts) line(`   · ${d}`)
}
if (problems.length) {
  line("")
  line(`❌ 数据侧不变式 ${problems.length} 项失败`)
  for (const p of problems) line(`   · ${p}`)
}

const failData = problems.length > 0
const failStrict = STRICT && drifts.length > 0
line("")
line(
  failData || failStrict
    ? `FAIL（数据侧失败 ${problems.length} 项，设计稿待改 ${drifts.length} 项）`
    : `OK（数据侧 0 失败；设计稿待改 ${drifts.length} 项，图形化页由 T1/T2/T3/T4 收口）`,
)
process.exit(failData || failStrict ? 1 : 0)
