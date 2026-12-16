import { useMemo } from "react"
import { useNavigate } from "react-router-dom"
import { CARS, carDetailHref } from "@/lib/data"
import { COMPARE_LIMIT, useCompare } from "@/lib/use-compare"
import { showToast } from "@/components/toast"

/** id → Car 的静态索引（与 car-compare.tsx 的 candidates 同源，构建期一次）。 */
const CAR_BY_ID = new Map(CARS.map((car) => [car.id, car]))

/**
 * CF-14 吸底对比条：4 个槽位 + 角标 + 加入/移除/清空 + ≥2 台可跳对比台。
 *
 * 状态来自 useCompare()（localStorage["cdm:compare:v1"]、上限 4），跨页持久化；
 * 内容用 car.id 作标识，和 app 全站详情页 /models 的 id 体系一致（原型用 slug，
 * 迁移后统一为 app 的 id，不混用两套标识）。
 */
export function CompareDock() {
  const { ids, count, remove, clear } = useCompare()
  const navigate = useNavigate()
  const slots = useMemo(
    () => Array.from({ length: COMPARE_LIMIT }, (_, i) => CAR_BY_ID.get(ids[i] ?? "")),
    [ids],
  )

  return (
    <aside
      id="compare-dock"
      className={count > 0 ? "compare-dock show" : "compare-dock"}
      aria-label="对比条"
    >
      <div className="compare-dock-in">
        <span className="compare-dock-label">对比</span>
        <div className="slots">
          {slots.map((car, i) =>
            car ? (
              <span className="slot filled" key={car.id}>
                <button
                  type="button"
                  className="slot-name"
                  onClick={() => navigate(carDetailHref(car))}
                  title={`查看 ${car.name}`}
                >
                  {car.name.replace(/（限时）/g, "")}
                </button>
                <button
                  type="button"
                  data-rm={car.id}
                  aria-label={`移除 ${car.name}`}
                  title={`移除 ${car.name}`}
                  onClick={() => remove(car.id)}
                >
                  ×
                </button>
              </span>
            ) : (
              <span className="slot" key={`empty-${i}`}>
                空位
              </span>
            ),
          )}
        </div>
        {count > 1 ? (
          <button type="button" className="go-compare" onClick={() => navigate("/compare")}>
            对比台 →
          </button>
        ) : null}
        {count > 0 ? (
          <button
            type="button"
            data-clear
            className="dock-clear"
            onClick={() => {
              clear()
              showToast("已清空对比")
            }}
          >
            清空
          </button>
        ) : null}
      </div>
    </aside>
  )
}

/** 顶栏角标：跟随同一份对比集，与其它位置同步。 */
export function CompareBadge() {
  const { count } = useCompare()
  return <span className="badge-count" aria-hidden="true">{count}</span>
}

/**
 * 供任何页面直接调用的「加入对比」按钮。
 * 满 4 台时置灰（与原型一致，不静默挤掉已有车），重复加入给出 toast。
 */
export function AddToCompareButton({ carId, name }: { carId: string; name: string }) {
  const { add, has, full } = useCompare()
  const added = has(carId)
  const disabled = !added && full
  return (
    <button
      type="button"
      data-compare={carId}
      className="add-compare"
      disabled={disabled}
      aria-label={added ? `${name} 已在对比中` : `把 ${name} 加入对比`}
      title={disabled ? "最多对比 4 台，先移除一台" : added ? "已在对比中" : `把 ${name} 加入对比`}
      onClick={() => {
        const result = add(carId)
        if (result === "duplicate") showToast("已在对比中")
        else if (result === "full") showToast("最多对比 4 台")
        else if (result === "added") showToast("已加入对比")
      }}
    >
      {added ? "已加入" : "加入对比"}
    </button>
  )
}
