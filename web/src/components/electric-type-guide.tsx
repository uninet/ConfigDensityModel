import { Link } from "react-router-dom"
import { carDetailHref, CARS } from "@/lib/data"
import { SITE_CATALOG } from "@/lib/site-catalog"
import { displayDensity } from "@/lib/display-density"
import type { Car } from "@/lib/types"

/** 库内实际 7 类车身（含 MPV；联网逐款核实，见 car-classification.json / series-bodytype.json）。 */
const BODY_TYPES = ["两厢车", "三厢车", "掀背轿车", "SUV", "轿跑SUV", "轿跑", "MPV"] as const

/**
 * 逐车能源类型：site-catalog.trims 逐款标注 energy，detailPath 与 cars.json 一一对应
 * （276/276 可匹配）。不按车系名猜，避免同车系内插混/纯电混排时误判。
 */
const ENERGY_BY_PATH = new Map<string, string>(
  SITE_CATALOG.trims
    .filter((t) => Boolean(t.detailPath))
    .map((t) => [t.detailPath as string, t.energy]),
)

function isElectric(c: Car): boolean {
  return ENERGY_BY_PATH.get(c.detailPath ?? "") === "纯电"
}

/** 纯电车型按车身类别分组（组内按配置密度降序）。 */
function electricGroups(): { type: string; cars: Car[] }[] {
  return BODY_TYPES.map((type) => ({
    type,
    cars: CARS.filter((c) => c.bodyType === type && isElectric(c)).sort(
      (a, b) => b.density - a.density || a.rank - b.rank,
    ),
  })).filter((g) => g.cars.length > 0)
}

/**
 * 纯电车型类别导览：只罗列纯电（插混、增程均不在此区块），按车身类别分组。
 * 三个页面（首页 / 排行榜 / 车型目录）共用同一口径，idPrefix 避免多页面 DOM id 冲突。
 */
export default function ElectricTypeGuide({ idPrefix = "evtype" }: { idPrefix?: string }) {
  const groups = electricGroups()
  const total = groups.reduce((n, g) => n + g.cars.length, 0)

  return (
    <section className="section" aria-labelledby={`${idPrefix}-heading`}>
      <div className="section-head">
        <h2 id={`${idPrefix}-heading`}>纯电车型 · 按车身类别</h2>
        <p className="aside">
          只列纯电 {total} 款；插混、增程不在此罗列。每类按配置密度列前三，点车名看详情。
        </p>
      </div>

      <div className="grid gap-x-12 gap-y-4 pb-2 sm:grid-cols-2">
        {groups.map((g) => (
          <div key={g.type}>
            <h3 className="font-heading text-lg font-semibold">
              {g.type} <span className="text-sm font-normal">（纯电 {g.cars.length} 款）</span>
            </h3>
            <ol className="rank-list">
              {g.cars.slice(0, 3).map((car, i) => (
                <li key={car.id}>
                  <Link className="rank-row" to={carDetailHref(car)}>
                    <span className="rank-no">{String(i + 1).padStart(2, "0")}</span>
                    <span className="rank-name">
                      {car.name}
                      {car.liftbackFlag ? (
                        <span className="tag-gap" title="掀背大开口后备箱">
                          掀背
                        </span>
                      ) : null}
                      <small>
                        {car.p0.toFixed(2)} 万 · 密度 {displayDensity(car).densityText}
                      </small>
                    </span>
                    <span className="rank-r">R {car.r.toFixed(2)}</span>
                  </Link>
                </li>
              ))}
            </ol>
          </div>
        ))}
      </div>

      <p className="chart-caption-note">
        本库无严格越野车 / 旅行车分类；钛7、长城H10 等方盒子承载式 SUV、理想 i6 均归入「SUV」
        （近似归类，未做硬派越野 / 纯旅行车核实）。「掀背」标记为大开口后备箱三厢车型。
      </p>
    </section>
  )
}
