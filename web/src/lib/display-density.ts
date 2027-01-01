/**
 * DisplayDensity —— 展示密度的唯一 read model（架构审查候选 #4）
 *
 * 背景：同一个事实「这台车的密度」以前有三种写法散在页面上：
 *   - car.density         原始 cars.json 值（乘过 K，无条款的 K 一律应视为 1.00）
 *   - effectiveDensity()  peer.ts 的展示层口径（当量 ÷ P0 × effectiveK）
 *   - trim.density        site-catalog 生成期密度（生成器自己的 K 口径）
 * method 页写明「无条款的 K 按 1.00、不做隐藏加减分」，因此页面显示必须用
 * effectiveDensity，不能用 car.density。rankings 页已经写过警告注释却又在行内
 * 用了 car.density——本模块把「用哪个 K / 显示哪个数」收敛为一处。
 *
 * read model 输出：
 *   density      展示密度（保留 3 位，供页面直接 .toFixed(3) 的地方改为读本值）
 *   k            生效 K（有条款原值，无条款 1.00）
 *   kIgnored     原始 K 被本层忽略（k≠1 且无条款）
 *   kNote        可直接放进 title / 说明文案的 K 口径提示，空串表示无异常
 */
import type { Car } from "@/lib/types"
import { effectiveDensity, effectiveK, kIgnored } from "@/lib/peer"

export interface DisplayDensity {
  /** 生效密度（当量 ÷ 指导价 × 生效 K），未截断原值。 */
  density: number
  /** 页面展示用的 3 位小数字符串。 */
  densityText: string
  /** 生效 K：有条款原值，无条款 1.00。 */
  k: number
  /** 原始 K 是否被忽略。 */
  kIgnored: boolean
  /** K 口径提示（无异常为空串）。 */
  kNote: string
}

/** 从 Car 派生展示密度 read model — 所有页面只走这一条 seam。 */
export function displayDensity(car: Car): DisplayDensity {
  const k = effectiveK(car)
  const density = effectiveDensity(car)
  const ignored = kIgnored(car)
  return {
    density,
    densityText: density.toFixed(3),
    k,
    kIgnored: ignored,
    kNote: ignored
      ? `原始 K = ${car.k.toFixed(2)} 无条款依据，展示按 1.00 处理`
      : "",
  }
}
