import { useMemo } from "react"
import { Link } from "react-router-dom"
import { RadarChart } from "@/components/radar-chart"
import { showToast } from "@/components/toast"
import { CARS, CAR_BY_ID, carDetailHref } from "@/lib/data"
import { displayDensity } from "@/lib/display-density"
import { DIM_NAMES } from "@/lib/model"
import { formatDelta, peerDelta } from "@/lib/peer"
import { SITE_CATALOG } from "@/lib/site-catalog"
import type { Car } from "@/lib/types"
import { COMPARE_LIMIT, useCompare } from "@/lib/use-compare"
import { DIM_ORDER_FOR_RADAR } from "@/lib/visuals"

/**
 * CF-11 / CF-16 独立对比台。
 *
 * 对比集真源是 shell-infra 的全局 store（cdm:compare:v1，上限 4，car.id），
 * 本页只读 useCompare() 并调 addCar/removeCar/clearCompare，不自建状态、
 * 不重复实现吸底条与 toast。SSR 首帧 ids 恒为空，水合后才读 localStorage，
 * 因此服务端静态页与客户端首帧一致（React #418 水合门禁）。
 *
 * 数值口径与全站统一：密度走 displayDensity（有效 K），「比同价位」走 peerDelta
 * + formatDelta，能源走 site-catalog.trims[].energy（cars.json 无能源字段）。
 */

/** 逐车能源：cars.json 无能源字段，按 detailPath 从 site-catalog 取（与筛选栏同源）。 */
const ENERGY_BY_PATH = new Map<string, string>(
  SITE_CATALOG.trims
    .filter((t) => Boolean(t.detailPath))
    .map((t) => [t.detailPath as string, t.energy]),
)

type CompareRow = {
  label: string
  value: (car: Car) => string
  /** 返回可比较的数值；undefined = 该行不参与最优高亮（能源/车身）。 */
  score?: (car: Car) => number
  mode?: "min" | "max"
  /** 语义色（比同价位的正负）。 */
  tone?: (car: Car) => "pos" | "neg" | ""
}

const ROWS: CompareRow[] = [
  {
    label: "指导价",
    value: (car) => `${car.p0} 万`,
    score: (car) => car.p0,
    mode: "min",
  },
  {
    label: "比同价位",
    value: (car) => formatDelta(peerDelta(car)),
    score: (car) => peerDelta(car),
    mode: "max",
    tone: (car) => (peerDelta(car) >= 0 ? "pos" : "neg"),
  },
  {
    label: "配置密度",
    value: (car) => displayDensity(car).densityText,
    score: (car) => displayDensity(car).density,
    mode: "max",
  },
  {
    label: "R 指数",
    value: (car) => car.r.toFixed(2),
    score: (car) => car.r,
    mode: "max",
  },
  {
    label: "全榜名次",
    value: (car) => `#${car.rank}`,
    score: (car) => car.rank,
    mode: "min",
  },
  {
    label: "能源",
    value: (car) => ENERGY_BY_PATH.get(car.detailPath ?? "") || "—",
  },
  {
    label: "车身",
    value: (car) => car.bodyType || "—",
  },
]

/** 最优列索引集合；全平局时不高亮（与 CarCompare 的 bestIndexes 同一约定）。 */
function bestIndexes(row: CompareRow, cars: Car[]): Set<number> {
  if (!row.score || !row.mode) return new Set()
  const values = cars.map(row.score)
  if (values.some((v) => !Number.isFinite(v))) return new Set()
  const best = row.mode === "min" ? Math.min(...values) : Math.max(...values)
  const winners = values
    .map((v, i) => (Math.abs(v - best) <= 1e-9 ? i : -1))
    .filter((i) => i >= 0)
  return winners.length === cars.length ? new Set() : new Set(winners)
}

export default function ComparePage() {
  const { ids, count, add, remove, clear } = useCompare()

  // ids 是 car.id；无效/已下架 id 直接忽略，不让脏数据弄坏表格。
  const cars = useMemo(
    () => ids.map((id) => CAR_BY_ID.get(id)).filter((c): c is Car => Boolean(c)),
    [ids],
  )

  function handleAdd(id: string) {
    if (!id) return
    const result = add(id)
    if (result === "duplicate") showToast("已在对比中")
    else if (result === "full") showToast(`最多对比 ${COMPARE_LIMIT} 台`)
    else showToast(`已加入对比：${CAR_BY_ID.get(id)?.name ?? ""}`)
  }

  function handleClear() {
    clear()
    showToast("已清空对比")
  }

  return (
    <div className="wrap">
      <section className="page-head">
        <div className="kicker">对比台 · 最多 {COMPARE_LIMIT} 台</div>
        <h1 className="headline">横着比，才看得出差在哪</h1>
        <div className="headline-note">
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "flex-end",
              gap: 20,
              flexWrap: "wrap",
            }}
          >
            <p className="lede">
              最多四台车，比配置、比值不值、比每万元买到多少。
              先从榜单里「加对比」，再来这里看结果。
            </p>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              data-clear
              onClick={handleClear}
              disabled={count === 0}
            >
              清空对比
            </button>
          </div>
        </div>
      </section>

      <div className="compare-add-row">
        <label className="muted" htmlFor="compare-add-select">
          添加车型：
        </label>
        <select
          id="compare-add-select"
          className="select"
          aria-label="选择要添加的车型"
          defaultValue=""
          onChange={(event) => {
            handleAdd(event.currentTarget.value)
            event.currentTarget.value = ""
          }}
        >
          <option value="">选择一台车…</option>
          {CARS.map((car) => (
            <option key={car.id} value={car.id}>
              {car.name} · {car.p0}万
            </option>
          ))}
        </select>
        <Link className="link" to="/rankings">
          去全榜挑车 →
        </Link>
      </div>

      {cars.length < 2 ? (
        <div className="empty" style={{ marginTop: 40 }}>
          <div className="empty-art" aria-hidden="true">
            ⊞
          </div>
          <h3 className="empty-title">
            {cars.length ? "已选1台，再加1台即可开始对比" : "对比台还是空的"}
          </h3>
          <p className="empty-text">
            {cars.length ? (
              <>
                现在只有 <strong>{cars[0].name}</strong>，再去{" "}
                <Link className="link" to="/rankings">
                  全榜排名
                </Link>{" "}
                选一台，就能横着比。
              </>
            ) : (
              <>
                去{" "}
                <Link className="link" to="/rankings">
                  全榜排名
                </Link>{" "}
                或{" "}
                <Link className="link" to="/">
                  首页
                </Link>{" "}
                把感兴趣的车型「加对比」。
              </>
            )}
          </p>
        </div>
      ) : (
        <>
          <section className="section" aria-labelledby="compare-head-heading">
            <div className="section-head">
              <div>
                <p className="kicker">HEAD TO HEAD</p>
                <h2 id="compare-head-heading">关键数字</h2>
              </div>
              <p className="aside">金色＝该列最优（价格取最低，其余取最高）</p>
            </div>
            <div className="table-wrap" style={{ marginTop: 20 }}>
              <table className="table" id="compare-table">
                <thead>
                  <tr>
                    <th scope="col">指标</th>
                    {cars.map((car) => (
                      <th key={car.id} scope="col" style={{ textAlign: "center" }}>
                        <Link to={carDetailHref(car)}>{car.name}</Link>
                        <button
                          type="button"
                          className="btn btn-ghost btn-sm"
                          data-rm={car.id}
                          aria-label={`移除 ${car.name}`}
                          onClick={() => remove(car.id)}
                          style={{ marginLeft: 6 }}
                        >
                          ×
                        </button>
                        <div className="muted" style={{ fontSize: "var(--text-xs)", marginTop: 4, fontWeight: 400 }}>
                          {ENERGY_BY_PATH.get(car.detailPath ?? "") || "—"} · {car.p0}万
                        </div>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {ROWS.map((row) => {
                    const best = bestIndexes(row, cars)
                    return (
                      <tr key={row.label}>
                        <th scope="row" className="muted" style={{ whiteSpace: "nowrap" }}>
                          {row.label}
                        </th>
                        {cars.map((car, i) => {
                          const isBest = best.has(i)
                          const tone = row.tone?.(car) ?? ""
                          const toneColor = tone === "pos" ? "var(--pos)" : tone === "neg" ? "var(--neg)" : undefined
                          return (
                            <td
                              key={car.id}
                              data-best={isBest ? "true" : undefined}
                              style={{ textAlign: "center" }}
                            >
                              <span
                                className={isBest ? "best-val" : undefined}
                                style={{
                                  color: isBest ? "var(--gold)" : toneColor,
                                  fontWeight: isBest ? 700 : undefined,
                                }}
                              >
                                {row.value(car)}
                              </span>
                            </td>
                          )
                        })}
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </section>

          <section className="section" aria-labelledby="compare-radar-heading">
            <div className="section-head">
              <div>
                <p className="kicker">SHAPE</p>
                <h2 id="compare-radar-heading">七维配置当量（满分 5.0）</h2>
              </div>
              <p className="aside">金色越满配置越足</p>
            </div>
            <div
              className="compare-radar"
              style={{ display: "flex", gap: 16, flexWrap: "wrap", justifyContent: "center", marginTop: 16 }}
            >
              {cars.map((car) => (
                <div
                  key={car.id}
                  className="compare-radar-card"
                  style={{
                    flex: "1 1 260px",
                    maxWidth: 320,
                    background: "var(--color-surface)",
                    border: "1px solid var(--color-line)",
                    borderRadius: "var(--radius)",
                    padding: 16,
                  }}
                >
                  <h3 style={{ margin: "0 0 6px", textAlign: "center", fontFamily: "var(--font-heading)" }}>
                    {car.name}
                  </h3>
                  <RadarChart
                    size={300}
                    label={`${car.name} 七维配置当量`}
                    values={DIM_ORDER_FOR_RADAR.map((d) => car.dims[d])}
                    names={DIM_NAMES}
                  />
                  <Link
                    className="link"
                    to={carDetailHref(car)}
                    style={{ display: "block", textAlign: "center", marginTop: 6 }}
                  >
                    看七维详情 →
                  </Link>
                </div>
              ))}
            </div>
          </section>
        </>
      )}
    </div>
  )
}
