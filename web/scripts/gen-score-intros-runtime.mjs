#!/usr/bin/env node
/**
 * C4 / RULING-10(b)：从全量 score-intros.json 派生运行时瘦身投影。
 *
 * 背景：web/src/lib/score-intro.tsx 原先静态 import 984KiB 全量 JSON，
 * 其中 segments/dimensions/chain/topDimension 等字段在运行时零消费者
 * （仅 score-intros.test.ts 读全量做数值自洽断言、generate_score_intros.py 生成期使用）。
 * 全量 JSON 打进 score-intro chunk → 758kB raw > 500kB。
 *
 * 方案：只把运行时真正消费的 5 个字段 + 必要元信息投影成紧凑 JSON，
 * 供 score-intro.tsx 静态 import。全量 JSON 保留为构建期数据源，不改动。
 *
 * 本脚本必须幂等：重复运行产出逐字节一致的文件（字段顺序固定、紧凑无缩进）。
 * 不修改任何源数据；只写 web/src/data/score-intros.runtime.json。
 */
import { readFileSync, writeFileSync } from "node:fs"
import { fileURLToPath } from "node:url"
import { dirname, join } from "node:path"

const APP = join(dirname(fileURLToPath(import.meta.url)), "..")
const SRC = join(APP, "src", "data", "score-intros.json")
const OUT = join(APP, "src", "data", "score-intros.runtime.json")

// 运行时 score-intro.tsx 的关联键与渲染字段（一手核对：ScoreIntroSection 用 name/text/autohomeUrl，
// introForCarId 用 id，introForTrimSlug 用 slug+id+name）。
const FIELDS = ["id", "name", "slug", "text", "autohomeUrl"]

function fail(msg) {
  console.error(`❌ gen-score-intros-runtime: ${msg}`)
  process.exit(1)
}

let full
try {
  full = JSON.parse(readFileSync(SRC, "utf8"))
} catch (e) {
  fail(`读取 ${SRC} 失败：${e.message}`)
}

const intros = Array.isArray(full?.intros) ? full.intros : null
if (!intros) fail("全量 JSON 缺少 intros 数组")

const projected = []
for (let idx = 0; idx < intros.length; idx++) {
  const src = intros[idx]
  const row = {}
  for (const f of FIELDS) row[f] = src[f] ?? null
  if (typeof row.id !== "string" || !row.id) fail(`intros[${idx}].id 缺失`)
  if (typeof row.name !== "string" || !row.name) fail(`intros[${idx}].name 缺失`)
  if (typeof row.text !== "string" || !row.text) fail(`intros[${idx}].text 缺失`)
  projected.push(row)
}

// 条数以全量 JSON 自报的 count 为准（随车型库同步变化），不再写死 276。
// 仍然硬校验「投影条数 == 全量条数」，防止投影阶段静默丢行。
const expectedCount = typeof full?.count === "number" ? full.count : intros.length
if (expectedCount !== intros.length) {
  fail(`全量 JSON 自报 count=${expectedCount} 与 intros 实际 ${intros.length} 不一致`)
}
if (projected.length !== expectedCount) fail(`intro 条数应为 ${expectedCount}，实际 ${projected.length}`)
if (new Set(projected.map((i) => i.id)).size !== projected.length) fail("id 不唯一")

const out = {
  modelVersion: full.modelVersion,
  anchor: full.anchor,
  count: projected.length,
  source: full.source,
  intros: projected,
}
const bytes = Buffer.from(JSON.stringify(out), "utf8")
if (bytes.length >= 500_000) fail(`投影体积 ${bytes.length} B ≥ 500000 B，未瘦身达标`)
writeFileSync(OUT, bytes)

const checks = [
  [`投影 ${expectedCount} 条齐全`, projected.length === expectedCount, String(projected.length)],
  ["id 唯一", new Set(projected.map((i) => i.id)).size === expectedCount, String(expectedCount)],
  ["每条含 5 个运行时字段", projected.every((i) => FIELDS.every((f) => f in i)), FIELDS.join(",")],
  ["投影体积 < 500000 B", bytes.length < 500_000, `${bytes.length} B`],
]
console.log("=== gen-score-intros-runtime (C4/RULING-10(b)) ===")
let bad = 0
for (const [name, ok, detail] of checks) {
  console.log(`[${ok ? "PASS" : "FAIL"}] ${name} — ${detail}`)
  if (!ok) bad++
}
console.log(`生成文件：${OUT}（${bytes.length} B）`)
process.exit(bad ? 1 : 0)
