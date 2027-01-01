import { Link } from "react-router-dom"
import { CARS, carDetailHref, DIM_WEIGHTS } from "@/lib/data"
import { DIM_NAMES, DIM_ORDER } from "@/lib/model"
import { bucketOf, bucketPosition, effectiveDensity, peerDelta } from "@/lib/peer"
import type { Car } from "@/lib/types"

/**
 * 并排对比（t12）。
 *
 * 详情页原来只有「一个分数 + 一段解释」，读者看完不知道下一步该干什么：
 * 分数没有参照系，也没有把两台候选放在一起的办法。这里补的是旅程的
 * 「比较」这一环 —— 把当前车与同价位候选放进同一张表，逐行对齐关键维度。
 *
 * 三条刻意的设计决定：
 *
 * 1. **默认就并排两台**，而不是先给空表等用户点。落地页的第一屏回答的
 *    应该是「它和谁比」，让用户先看到一组对照、再决定要不要换对手。
 *    默认对手取同档内价格最接近且**不同车系**的那台（同车系的两个配置
 *    差异太小，放在一起比不出决策信息）。
 * 2. **上限 4 台**（CF-14 原型真源）。四台是并排阅读的可控上限，再多就要
 *    横向滚动、比较反而失效。到上限时按钮 disabled 并说明原因，不静默
 *    丢掉用户已经选好的车。
 * 3. **不写进 URL**。对比是「此刻在看的这一组」，没有分享语义；写进 URL
 *    反而会让用户刷新后看到一台意料之外的车。这是刻意省略，不是遗漏。
 */

/** 同时最多并排 4 台（与原型 cdm:compare:v1 上限一致）。 */
export const COMPARE_MAX = 4

/** 当前车与对手同属一个车系时，只是配置差异，比较价值低——默认对手要跨车系。 */
export function compareCandidates(car: Car, n = 6): Car[] {
  const bucket = bucketOf(car)
  return CARS.filter((c) => c.id !== car.id && c.series !== car.series && c.priceBandId === bucket.id)
    .sort(
      (a, b) =>
        Math.abs(a.p0 - car.p0) - Math.abs(b.p0 - car.p0) ||
        Math.abs(peerDelta(a) - peerDelta(car)) - Math.abs(peerDelta(b) - peerDelta(car)) ||
        a.rank - b.rank,
    )
    .slice(0, n)
}

/** 首次进入时的对比组：当前车 + 同档内最接近的另一车系那一台。 */
export function defaultCompareIds(car: Car): string[] {
  const first = compareCandidates(car, 1)[0]
  return first ? [car.id, first.id] : [car.id]
}

export function isComparing(ids: string[], id: string): boolean {
  return ids.includes(id)
}

/**
 * 加入对比。已在本组或已满时原样返回（调用方据此把按钮置灰），
 * 不做「挤掉最早那台」——静默替换会让用户失去刚选的车。
 */
export function addToCompare(ids: string[], id: string): string[] {
  if (ids.includes(id) || ids.length >= COMPARE_MAX) return ids
  return [...ids, id]
}

export function removeFromCompare(ids: string[], id: string): string[] {
  return ids.filter((x) => x !== id)
}

export function toggleCompare(ids: string[], id: string): string[] {
  return ids.includes(id) ? removeFromCompare(ids, id) : addToCompare(ids, id)
}

/**
 * 对比行定义。
 *
 * `better` 决定该行能不能标「本行最佳」：指导价没有优劣（预算是约束不是分数），
 * 名次类越低越好，其余越高越好。缺了这条区分就会在「指导价」上给最贵的车
 * 标一个绿色高亮，读者会以为是推荐。
 */
type CompareRow = {
  key: string
  label: string
  better: "high" | "low" | "none"
  value: (car: Car) => number
  format: (v: number) => string
}

const ROWS: CompareRow[] = [
  {
    key: "price",
    label: "指导价",
    better: "none",
    value: (c) => c.p0,
    format: (v) => `${v.toFixed(2)} 万`,
  },
  {
    key: "equivalent",
    label: "配置当量",
    better: "high",
    value: (c) => c.equivalent,
    format: (v) => v.toFixed(2),
  },
  {
    key: "density",
    label: "密度（每万元）",
    better: "high",
    value: (c) => effectiveDensity(c),
    format: (v) => v.toFixed(3),
  },
  {
    key: "delta",
    label: "比同价位",
    better: "high",
    value: (c) => peerDelta(c),
    format: (v) => `${v >= 0 ? "+" : "−"}${Math.abs(Math.round(v * 100))}%`,
  },
  {
    key: "rank",
    // G4①（产品决策 §1）：与页头 / 正文 / JSON-LD 同口径，取全量榜名次 car.rank。
    // peer 口径由紧邻的「同价位内排名」行（bucketPosition）承载，不再冒充「全榜名次」。
    label: `全榜名次（共 ${CARS.length} 款）`,
    better: "low",
    value: (c) => c.rank,
    format: (v) => `第 ${v} 名`,
  },
  {
    key: "bucketRank",
    label: "同价位内排名",
    better: "low",
    value: (c) => bucketPosition(c).position,
    format: (v) => `第 ${v} 名`,
  },
  {
    key: "r",
    label: "R 指数",
    better: "high",
    value: (c) => c.r,
    format: (v) => v.toFixed(4),
  },
]

const DIM_ROWS: CompareRow[] = DIM_ORDER.map((dim) => ({
  key: `dim-${dim}`,
  label: `${DIM_NAMES[dim]}（权重 ${DIM_WEIGHTS[dim]}%）`,
  better: "high" as const,
  value: (c: Car) => c.dims[dim],
  format: (v: number) => v.toFixed(2),
}))

export const COMPARE_ROWS: CompareRow[] = [...ROWS, ...DIM_ROWS]

/** 该行在多台车里的极值下标集合（并列全标，不虚构唯一冠军）。 */
function bestIndexes(row: CompareRow, cars: Car[]): Set<number> {
  if (row.better === "none" || cars.length < 2) return new Set()
  const values = cars.map((c) => row.value(c))
  const target = row.better === "high" ? Math.max(...values) : Math.min(...values)
  // 浮点相等容差：密度这类比值在 1e-15 量级上的抖动不该被读成「两台并列」以外的差异。
  const hit = new Set<number>()
  values.forEach((v, i) => {
    if (Math.abs(v - target) <= 1e-9) hit.add(i)
  })
  // 全员相同时没有「最佳」，否则每一格都被高亮，反而没有信息。
  return hit.size === cars.length ? new Set() : hit
}

export type CarCompareProps = {
  cars: Car[]
  candidates?: Car[]
  onAdd?: (id: string) => void
  onRemove?: (id: string) => void
  onClear?: () => void
}

/**
 * 并排对比表。纯展示 + 回调，状态留在页面层：
 * 这个组件要能在 `renderToStaticMarkup` 下渲染出完整表格（预渲染需要），
 * 所以不在这里读 history、不在这里自己存 state。
 */
export function CarCompare({ cars, candidates = [], onAdd, onRemove, onClear }: CarCompareProps) {
  const full = cars.length >= COMPARE_MAX
  const removable = cars.length > 1
  const pending = candidates.filter((c) => !cars.some((x) => x.id === c.id))

  return (
    <section className="section" id="compare" aria-labelledby="compare-heading">
      <div className="section-head">
        <h2 id="compare-heading">并排对比</h2>
        <p className="aside">
          同一张表里逐行对齐关键维度，已经选 {cars.length} 台
          {full ? `（最多 ${COMPARE_MAX} 台，先移除一台才能再加）` : ""}。
        </p>
      </div>

      {/* relative 不能省：表内每行最优格里的 .sr-only 是 position:absolute，
          若滚动容器仍为 static，它们的包含块落在容器之外，overflow-x 裁不住，
          390px 下会把这 1px 的文字撑成整页横向滚动（实测 scrollWidth 375→536）。 */}
      <div className="table-wrap relative">
        <table className="prose-table">
          <caption>
            默认对手是同价档里价格最接近的另一车系；表内每行最优的格子加粗并标注「本行最佳」。
          </caption>
          <thead>
            <tr>
              <th scope="col">维度</th>
              {cars.map((car) => (
                <th scope="col" key={car.id}>
                  <Link className="link-inline" to={carDetailHref(car)}>
                    {car.name}
                  </Link>
                  <span className="note-label block">{car.p0.toFixed(2)} 万</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {COMPARE_ROWS.map((row) => {
              const best = bestIndexes(row, cars)
              return (
                <tr key={row.key}>
                  <th scope="row">{row.label}</th>
                  {cars.map((car, i) => {
                    const isBest = best.has(i)
                    return (
                      <td
                        className={isBest ? "num font-semibold" : "num"}
                        data-best={isBest ? "1" : undefined}
                        key={car.id}
                      >
                        {isBest ? <span className="sr-only">本行最佳：</span> : null}
                        {row.format(row.value(car))}
                      </td>
                    )
                  })}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      <div className="row-actions">
        {cars.map((car) => (
          <button
            type="button"
            className="chip"
            key={car.id}
            onClick={() => onRemove?.(car.id)}
            disabled={!removable}
            title={removable ? `从对比中移除 ${car.name}` : "至少保留一台"}
            aria-label={`移除 ${car.name}`}
          >
            移除 {car.name}
          </button>
        ))}
        {cars.length > 1 ? (
          <button type="button" className="chip" onClick={() => onClear?.()}>
            清空对比
          </button>
        ) : null}
      </div>

      {pending.length ? (
        <div className="row-actions mt-3">
          <span className="kicker kicker-muted shrink-0 self-center">加入对比</span>
          {pending.map((car) => (
            <button
              type="button"
              className="chip"
              key={car.id}
              onClick={() => onAdd?.(car.id)}
              disabled={full}
              title={
                full
                  ? `最多同时对比 ${COMPARE_MAX} 台，先移除一台`
                  : `把 ${car.name} 加入对比`
              }
            >
              + {car.name}
              <span className="tabular">{car.p0.toFixed(2)} 万</span>
            </button>
          ))}
        </div>
      ) : null}
    </section>
  )
}

export default CarCompare
