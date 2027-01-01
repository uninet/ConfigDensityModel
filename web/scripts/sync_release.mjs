#!/usr/bin/env node
/**
 * 票07 · 官网数据同步：只消费公开仓库发布的版本化结果（releases/<release_id>/）。
 *
 * 流程：
 *   1. 读 releases/<release_id>/manifest.json 与 results.json；
 *   2. 校验 manifest 必需字段、results_sha256 与 results.json 实际字节一致；
 *   3. 把两份发布产物原字节拷入 src/data/release.results.json / release.manifest.json（运行时唯一数值来源）；
 *   4. 把评分数值覆盖进 cars.json / site-catalog.json（只做搬运，不做任何评分计算）；
 *   5. 非评分元数据（备注、亮点、逐项明细、slug、证据文档）保持原样。
 *
 * 发布绑定：必须显式 --release，或读取受版本控制的 web/release-lock.json；
 * 不得静默回退到硬编码 release_id。显式 --release 也必须与锁文件一致。
 *
 * 用法：
 *   node scripts/sync_release.mjs [--release ../releases/<release_id>] [--data-dir src/data]
 */
import { createHash } from 'node:crypto'
import { existsSync, readFileSync, renameSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const HERE = dirname(fileURLToPath(import.meta.url))
const WEB = resolve(HERE, '..')
const REPO = resolve(WEB, '..')
const LOCK_PATH = join(WEB, 'release-lock.json')

function arg(name, fallback) {
  const i = process.argv.indexOf(`--${name}`)
  return i >= 0 ? process.argv[i + 1] : fallback
}

const dataDir = resolve(arg('data-dir', join(WEB, 'src', 'data')))
const checkOnly = process.argv.includes('--check')
const mismatches = []

const REQUIRED_MANIFEST = [
  'release_id', 'model_version', 'baseline_version', 'data_snapshot_version', 'model_commit',
  'weights_sha256', 'k_rules_sha256', 'dataset_snapshot_sha256', 'results_sha256',
  'car_count', 'series_count', 'item_detail_car_count', 'price_check_date', 'generated_at',
  'generator_version', 'k_effective',
]

function fail(msg) {
  console.error(`❌ sync_release: ${msg}`)
  process.exit(1)
}
function sha256(buf) {
  return createHash('sha256').update(buf).digest('hex')
}

if (!existsSync(LOCK_PATH)) fail(`缺少发布锁：${LOCK_PATH}`)
let lock
try {
  lock = JSON.parse(readFileSync(LOCK_PATH, 'utf8'))
} catch (error) {
  fail(`发布锁无法解析：${error.message}`)
}
if (!lock || typeof lock.release_id !== 'string' || !lock.release_id) fail('发布锁缺少 release_id')
for (const field of ['model_version', 'baseline_version', 'data_snapshot_version', 'results_sha256',
  'weights_sha256', 'k_rules_sha256', 'dataset_snapshot_sha256']) {
  if (typeof lock[field] !== 'string' || !lock[field]) fail(`发布锁缺少 ${field}`)
}

const explicitRelease = arg('release', null)
if (explicitRelease) {
  if (explicitRelease === 'true') fail('--release 需要提供目录路径')
  if (resolve(explicitRelease).split(/[\\/]/).pop() !== lock.release_id) {
    fail(`显式 --release 与发布锁不一致：${explicitRelease} ≠ ${lock.release_id}`)
  }
}
const releaseDir = explicitRelease
  ? resolve(explicitRelease)
  : join(REPO, 'releases', lock.release_id)

const manifestPath = join(releaseDir, 'manifest.json')
const resultsPath = join(releaseDir, 'results.json')
if (!existsSync(manifestPath) || !existsSync(resultsPath)) fail(`发布产物缺失：${releaseDir}`)

const manifest = JSON.parse(readFileSync(manifestPath, 'utf8'))
for (const field of REQUIRED_MANIFEST) {
  const v = manifest[field]
  const empty = v === undefined || v === null || v === '' ||
    (Array.isArray(v) && v.length === 0) ||
    (typeof v === 'object' && !Array.isArray(v) && Object.keys(v).length === 0)
  if (empty) fail(`manifest 缺必需字段：${field}`)
}
for (const field of ['release_id', 'model_version', 'baseline_version', 'data_snapshot_version',
  'results_sha256', 'weights_sha256', 'k_rules_sha256', 'dataset_snapshot_sha256']) {
  if (manifest[field] !== lock[field]) fail(`manifest.${field} 与发布锁不一致：${manifest[field]} ≠ ${lock[field]}`)
}
for (const [fname, key] of [
  ['weights.yaml', 'weights_sha256'],
  ['k-rules.yaml', 'k_rules_sha256'],
  ['snapshot.yaml', 'dataset_snapshot_sha256'],
]) {
  const file = join(releaseDir, fname)
  if (!existsSync(file)) fail(`发布产物缺失：${file}`)
  const actual = sha256(readFileSync(file))
  if (manifest[key] !== actual) fail(`${fname} 哈希与 manifest 不一致：${actual} ≠ ${manifest[key]}`)
}
if (manifest.golden_sha256) {
  const goldenPath = join(REPO, 'scoring', 'tests', 'fixtures', 'online-production-353.json')
  if (!existsSync(goldenPath)) fail(`golden 夹具缺失：${goldenPath}`)
  const actual = sha256(readFileSync(goldenPath))
  if (manifest.golden_sha256 !== actual) fail(`golden 夹具哈希与 manifest 不一致：${actual} ≠ ${manifest.golden_sha256}`)
}
const resultsBytes = readFileSync(resultsPath)
const actualSha = sha256(resultsBytes)
if (manifest.results_sha256 !== actualSha) fail(`results.json 哈希与 manifest 不一致：${actualSha} ≠ ${manifest.results_sha256}`)
const results = JSON.parse(resultsBytes.toString('utf8'))
if (results.release_id !== manifest.release_id) fail('results.release_id 与 manifest 不一致')
for (const key of ['model_version', 'baseline_version', 'data_snapshot_version']) {
  if (results[key] !== manifest[key]) fail(`results.${key} 与 manifest 不一致`)
}
if (!Array.isArray(results.results) || results.results.length !== manifest.car_count) fail('results 车型数与 manifest 不一致')
const byId = new Map(results.results.map((r) => [r.id, r]))
const bySlug = new Map(results.results.map((r) => [r.trim_slug, r]))
if (byId.size !== results.results.length || bySlug.size !== results.results.length) fail('results 的 id/trim_slug 存在重复或缺失')

const readData = (name) => JSON.parse(readFileSync(join(dataDir, name), 'utf8'))
// 先写临时文件再原子替换：目标可能是上次同步留下的只读 0444（发布原件），POSIX rename 只需目录可写。
const writeData = (name, obj) => {
  if (checkOnly) return
  const target = join(dataDir, name)
  const tmp = join(dataDir, `.sync-${name}.tmp`)
  writeFileSync(tmp, JSON.stringify(obj, null, 2) + '\n')
  renameSync(tmp, target)
}
const copyBytes = (from, name) => {
  const target = join(dataDir, name)
  if (checkOnly) {
    if (!existsSync(target) || !readFileSync(target).equals(readFileSync(from))) {
      mismatches.push(`${name} 与发布原件字节不一致`)
    }
    return
  }
  const tmp = join(dataDir, `.sync-${name}.tmp`)
  writeFileSync(tmp, readFileSync(from))
  renameSync(tmp, target)
}

// 1) 发布产物原字节进入站点数据层：运行时唯一数值真源
copyBytes(resultsPath, 'release.results.json')
copyBytes(manifestPath, 'release.manifest.json')

/** 发布行 → 站点数值字段（只做改名搬运，全量覆盖，不留旧版本残余）。 */
function numericFields(r) {
  return {
    rank: r.rank,
    p0: r.p0,
    k: r.k,
    dims: r.dims,
    equivalent: r.equivalent,
    paperDensity: r.paper_density,
    density: r.density,
    r: r.r,
    gateLabel: r.gate,
    kEffective: r.k_effective,
    localTypicalDensity: r.local_typical_density,
    vsSamePrice: r.vs_same_price,
    priceBand: r.price_band,
    priceBandId: r.price_band_id,
    rBand: r.r_band,
    rBandId: r.r_band_id,
  }
}

// 2) cars.json 只搬运评分输出字段（按 id 对齐）
const carsDoc = readData('cars.json')
let matchedCars = 0
for (const car of carsDoc.cars) {
  const r = byId.get(car.id)
  if (!r) fail(`cars.json 的 ${car.id} 不在发布结果中`)
  const fields = numericFields(r)
  if (!checkOnly) {
    Object.assign(car, fields)
  }
  matchedCars += 1
}
if (matchedCars !== results.results.length) fail(`cars.json 车型数 ${matchedCars} ≠ 发布 ${results.results.length}`)
const carVersion = {
  modelVersion: manifest.model_version,
  baselineVersion: manifest.baseline_version,
  dataSnapshotVersion: manifest.data_snapshot_version,
  releaseId: manifest.release_id,
  generatorVersion: manifest.generator_version,
  priceCheckDate: manifest.price_check_date,
}
if (checkOnly) {
  for (const [key, value] of Object.entries(carVersion)) {
    if (carsDoc[key] !== value) mismatches.push(`cars.json:${key}`)
  }
} else {
  Object.assign(carsDoc, carVersion)
  writeData('cars.json', carsDoc)
}

// 3) site-catalog.json 只搬运评分输出字段（按 trim_slug 对齐）
const catalogDoc = readData('site-catalog.json')
let matchedTrims = 0
for (const trim of catalogDoc.trims) {
  const r = bySlug.get(trim.slug)
  if (!r) fail(`site-catalog.json 的 ${trim.slug} 不在发布结果中`)
  const fields = numericFields(r)
  if (!checkOnly) {
    Object.assign(trim, fields)
  }
  matchedTrims += 1
}
if (matchedTrims !== results.results.length) fail(`site-catalog.json 车型数 ${matchedTrims} ≠ 发布 ${results.results.length}`)
if (catalogDoc.meta) {
  const metaVersion = {
    modelVersion: manifest.model_version,
    baselineVersion: manifest.baseline_version,
    dataSnapshotVersion: manifest.data_snapshot_version,
    releaseId: manifest.release_id,
    generatorVersion: manifest.generator_version,
  }
  if (checkOnly) {
    for (const [key, value] of Object.entries(metaVersion)) {
      if (catalogDoc.meta[key] !== value) mismatches.push(`site-catalog.json:meta.${key}`)
    }
  } else {
    Object.assign(catalogDoc.meta, metaVersion)
  }
}
writeData('site-catalog.json', catalogDoc)

if (checkOnly) {
  if (mismatches.length) {
    fail(`站点数据与发布 ${manifest.release_id} 不一致（${mismatches.length} 处，先运行 npm run generate:data）：${mismatches.slice(0, 5).join('；')}`)
  }
  console.log(`✅ sync_release --check: 发布锁、release 原件字节与版本字段一致（${manifest.release_id}；cars=${matchedCars} trims=${matchedTrims}；数值投影由 validate_data.mjs 继续校验）`)
  process.exit(0)
}

console.log(`✅ sync_release: ${manifest.release_id}（模型 ${manifest.model_version} / 基准 ${manifest.baseline_version} / 快照 ${manifest.data_snapshot_version}）→ ${dataDir}；cars=${matchedCars} trims=${matchedTrims}`)
