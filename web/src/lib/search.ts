import { SITE_CATALOG } from "./site-catalog"
import type { Car } from "./types"

/**
 * 全站唯一的车型搜索索引（单一真源）。
 *
 * 顶栏 NavSearch 提交后跳 /rankings?q=，由排行榜按 q 过滤；
 * 下拉 CarSearch（未挂载）也用同一份。原实现两处各写一份、且都漏了品牌，
 * 搜「比亚迪」「特斯拉」0 命中——20 个品牌里 11 个搜不到。
 * 这里把车名 / 品牌 / 车系英文名 / 版本英文名预拼成小写 haystack，276 台各建一次。
 */
const SERIES_BY_KEY = new Map(SITE_CATALOG.series.map((s) => [s.key, s]))
const TRIM_BY_SLUG = new Map(SITE_CATALOG.trims.map((t) => [t.slug, t]))

export function carHaystack(car: Car): string {
  const trim = car.trimSlug ? TRIM_BY_SLUG.get(car.trimSlug) : undefined
  const series = trim ? SERIES_BY_KEY.get(trim.series) : undefined
  return [car.name, series?.brand, series?.englishName, trim?.titleEn, trim?.englishName, car.englishName]
    .filter(Boolean)
    .join(" ")
    .toLowerCase()
}
