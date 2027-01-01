#!/usr/bin/env node
/**
 * rankings.html 前 50 行与 React 真源的一致性校验（t15/t17 修复门禁 + t16 复核）。
 *
 * 为什么要这个脚本：
 *   check-design-numbers.mjs 对 rankings.html 只断言 1 个标量（相关系数 −0.89），
 *   于是前 50 行整列取自另一套数据（site-catalog.json 的 v3.4 证据批次旧值）时
 *   --strict 仍然 exit 0 —— 这是 t14 独立评审抓到的门禁盲区。
 *   本脚本改用工程真函数逐行对账，把「42 行密度错 / 36 行 Δ 错」这类整体漂移拦住。
 *
 * 真源（唯一）：peer.ts 的 effectiveDensity / peerDelta / peerRankOf，
 *   基于 cars.json → cars-slim.json → lib/data.ts CARS（React 运行时实际用的口径）。
 *   不要用 site-catalog.json 的 dims/p0/k —— 那是 v3.4-site-batch3 证据批次，
 *   与 cars.json 在 263/276 台不一致，只用于证据展示，不参与排序口径。
 *
 * 用法：cd app && node scripts/check-rankings-truth.mjs
 *   exit 0 = 前 50 行 (slug/名次/密度/Δ/R) 全部与真源一致，且无中位数旧措辞
 *   exit 1 = 有 mismatch（逐行打印）
 */
import { readFileSync } from "node:fs"
import { fileURLToPath } from "node:url"
import { dirname, join, resolve } from "node:path"
import { createServer } from "vite"

const APP_DIR = resolve(dirname(fileURLToPath(import.meta.url)), "..")
const REPO_DIR = resolve(APP_DIR, "..")
const HTML = join(REPO_DIR, "design", "densitypick", "rankings.html")

const server = await createServer({
  root: APP_DIR,
  server: { middlewareMode: true },
  appType: "custom",
  logLevel: "error",
})

let failures = 0
try {
  const peer = await server.ssrLoadModule("/src/lib/peer.ts")
  const { CARS } = await server.ssrLoadModule("/src/lib/data.ts")
  const { effectiveDensity, peerDelta, peerRankOf } = peer
  const anchor = 0.27

  const truth = [...CARS]
    .sort((a, b) => peerRankOf(a) - peerRankOf(b))
    .slice(0, 50)
    .map((c, i) => ({
      rank: String(i + 1).padStart(2, "0"),
      slug: c.trimSlug,
      dens: effectiveDensity(c).toFixed(3),
      delta: (peerDelta(c) >= 0 ? "+" : "−") + Math.abs(Math.round(peerDelta(c) * 100)) + "%",
      r: (effectiveDensity(c) / anchor).toFixed(2),
    }))

  const html = readFileSync(HTML, "utf8")

  // 逐 <li> 拆行；只取含 car-detail 链接的 rank-row 行
  const blocks = html.split(/<li>/).filter((b) => b.includes("car-detail.html?car="))
  const rows = blocks.slice(0, 50).map((b) => {
    const slug = (b.match(/car-detail\.html\?car=([a-z0-9-]+)/) || [])[1] ?? ""
    const dens = (b.match(/密度\s+([\d.]+)/) || [])[1] ?? ""
    const delta = (b.match(/rank-delta-num">([^<]+)</) || [])[1]?.trim() ?? ""
    const r = (b.match(/rank-r">R\s*([\d.]+)/) || [])[1] ?? ""
    return { slug, dens, delta, r }
  })

  if (rows.length < 50) {
    console.error(`❌ 只解析到 ${rows.length} 行 rank-row（期望 50）`)
    process.exit(1)
  }

  console.log(`校验 ${truth.length} 行 · 真源 peer.ts（cars.json 口径）`)
  const bad = []
  truth.forEach((t, i) => {
    const got = rows[i]
    const errs = []
    if (got.slug !== t.slug) errs.push(`slug ${got.slug}≠${t.slug}`)
    if (got.dens !== t.dens) errs.push(`密度 ${got.dens}≠${t.dens}`)
    if (got.delta !== t.delta) errs.push(`Δ ${got.delta}≠${t.delta}`)
    if (got.r !== t.r) errs.push(`R ${got.r}≠${t.r}`)
    if (errs.length) {
      bad.push(`  第 ${i + 1} 行: ${errs.join(" | ")}`)
    }
  })

  // 口径措辞：不得出现「中位数」（method.html:87 明确否定中位数口径）
  const midline = html.match(/比同价位中位数/g)
  if (midline) bad.push(`  旧口径措辞「比同价位中位数」残留 ${midline.length} 处`)

  /* ── 价位 chips 计数（t17 · R2-01 盲区） ──────────────────────────────────
   *
   * 为什么单独查：本脚本原来只对账 50 行榜单，而筛选条的 6 个 chip 计数
   * 是另一处独立手写的数字。t16 抓到的就是这里——rankings.html 的
   * 「10 – 15 万」还停在 v3.4 的 136、「15 – 20 万」停在 60，而真源是 135/61，
   * 50 行榜单本身却是对的，于是门禁全绿、错误照样上屏。
   * 用户把首页档位卡和榜单筛选条对着一看就能发现，所以必须纳入门禁。
   */
  const S = peer.PEER_STATS
  const chipTruth = new Map([
    ["all", S.carCount],
    ...S.buckets.map((b) => [b.id, b.count]),
  ])
  const chips = [...html.matchAll(/rankings\.html\?price=([a-z0-9]+)"[^>]*>([^<]*)<span class="tabular">(\d+)<\/span>/g)]
  if (chips.length !== chipTruth.size) {
    bad.push(`  价位 chips 只解析到 ${chips.length} 个（期望 ${chipTruth.size} 个）`)
  }
  for (const [, id, label, count] of chips) {
    const want = chipTruth.get(id)
    if (want == null) {
      bad.push(`  价位 chip「${label.trim()}」的 price=${id} 不在 PEER_STATS 里（口径多出一档？）`)
      continue
    }
    if (Number(count) !== want) bad.push(`  价位 chip「${label.trim()}」计数 ${count}≠${want}`)
  }
  if (!chips.length) bad.push("  价位 chips 一个都没解析到（选择器或结构变了，门禁已失效）")

  if (bad.length) {
    failures = bad.length
    console.error(`❌ ${failures} 处不一致：`)
    console.error(bad.join("\n"))
  } else {
    console.log(
      "✅ OK：前 50 行 slug/名次/密度/Δ/R 全部与真源一致，无中位数旧措辞，" +
        `${chips.length} 个价位 chip 计数与 PEER_STATS.buckets 一致`,
    )
  }
} finally {
  await server.close()
}
process.exit(failures ? 1 : 0)
