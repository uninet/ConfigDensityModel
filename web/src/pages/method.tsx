import { useEffect, useState } from "react"
import { Link, useLocation } from "react-router-dom"
import {
  ANCHOR,
  BASELINE_VERSION,
  CARS,
  DATA_AS_OF,
  DATA_SNAPSHOT_DATE,
  DATA_SNAPSHOT_VERSION,
  DIM_WEIGHTS,
  K_CLAUSES,
  MODEL_VERSION,
  RELEASE_ID,
  WEIGHT_ITEMS,
} from "@/lib/data"
import { DIM_NAMES, DIM_ORDER, PRICE_BUCKETS } from "@/lib/model"
import { ITEMS_COVERED } from "@/lib/peer"

const TOTAL = CARS.length
const ITEM_GAP_COUNT = TOTAL - ITEMS_COVERED
const ACTIVE_K_CLAUSES = K_CLAUSES.filter((clause) => clause.id !== "K3")
const K3_CLAUSE = K_CLAUSES.find((clause) => clause.id === "K3")
const K_NOT_ONE = CARS.filter(
  (car) => Math.abs((car.kEffective ?? car.k) - 1) > 1e-9,
).length

const GATE_OK = CARS.filter((car) => car.gateLabel === "✅").length
const GATE_REVIEW = CARS.filter((car) => car.gateLabel === "⚠️").length
const GATE_FAIL = CARS.filter((car) => car.gateLabel === "❌").length
const GATE_NULL = CARS.filter((car) => car.gateLabel == null).length

const R_BANDS = [
  { label: "超值区", rule: "R ≥ 1.25" },
  { label: "优秀", rule: "1.10–1.25" },
  { label: "正常", rule: "0.95–1.10" },
  { label: "偏低", rule: "0.80–0.95" },
  { label: "低配感", rule: "R < 0.80" },
].map((band) => ({
  ...band,
  count: CARS.filter((car) => car.rBand === band.label).length,
}))

const PRICE_BAND_TEXT = PRICE_BUCKETS.map((bucket) => {
  const count = CARS.filter((car) => car.priceBandId === bucket.id).length
  return `${bucket.label.replace(/\s/g, "")} ${count} 款`
}).join(" / ")

const FAQS = [
  {
    q: "配置当量高，说明这台车更好吗？",
    a: "不说明。配置当量只回答同等价格下，这台车给出的配置折算成钱是多少。驾驶质感、可靠性、售后、保值率和品牌偏好都不在这个模型里。",
  },
  {
    q: "R 指数和同价位百分位有什么区别？",
    a: "R 指数是修正后密度除以市场锚点，决定本站榜单名次和五档 R 档。同价位百分位只描述该车在本价格带中的相对位置，仅在页面展示，不反过来重排名次。",
  },
  {
    q: "为什么都是 30 项配置，当量却不一样？",
    a: "因为当量不是数配置个数。30 项各自打 0–5 分，每项权重不同，七个维度还会再按维度权重加权；同样是“有”一项配置，达到 3 分还是 5 分，对结果的影响并不相同。",
  },
  {
    q: "智驾资料门槛和数据完整度是一回事吗？",
    a: "不是。智驾资料门槛只检查高速 ACC、并线辅助等上游资料是否达到本站收录要求，不参与打分、K 修正或排序，也不代表车辆通过安全、合规或智驾认证。数据完整度则看有没有 30 项逐项评分，两者不能混用。",
  },
]

export default function MethodPage() {
  const { hash } = useLocation()
  const [evidenceReady, setEvidenceReady] = useState(false)
  useEffect(() => setEvidenceReady(true), [])

  useEffect(() => {
    if (!hash) return
    const id = decodeURIComponent(hash.replace(/^#/, ""))
    if (!id) return
    const target = document.getElementById(id)
    if (!target) return
    target.scrollIntoView({ block: "start" })
  }, [hash, evidenceReady])

  return (
    <div className="container container--wide">
      <div className="page-head">
        <nav className="crumbs" aria-label="面包屑">
          <Link to="/">首页</Link>
          <span className="crumbs__sep" aria-hidden="true">/</span>
          <span>方法披露</span>
        </nav>
        <div className="page-hero">
          <div className="page-hero__copy">
            <p className="kicker">
              <span className="kdots" aria-hidden="true"><i /><i /><i /><i /><i /></span>
              公开口径 · {MODEL_VERSION}
            </p>
            <h1 className="page-title">
              30 项配置，<br />怎么变成<span className="paint-pill">一个数</span>。
            </h1>
            <p className="page-lede">
              这里写清楚配置当量、R 指数、同价位百分位和 R 档是怎么算的，也写清楚这套方法看不出什么。
            </p>
          </div>
          <div className="page-hero__art">
            <div className="formula-poster" aria-label="核心公式">
              <span className="formula-poster__label">三个式子</span>
              <span><b>E</b> = Σ(w<sub>d</sub> × S<sub>d</sub>) ÷ 100</span>
              <span>密度 = E ÷ P₀ × K</span>
              <span>R = 密度 ÷ {ANCHOR}</span>
            </div>
          </div>
        </div>
        <div className="method-note" role="note">
          <svg width="16" height="16" viewBox="0 0 20 20" aria-hidden="true" fill="none">
            <circle cx="10" cy="10" r="7.5" stroke="currentColor" strokeWidth="1.5" />
            <path d="M10 9v5M10 6.2v.2" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
          </svg>
          <span>
            <strong>本站榜单名次</strong>按发布结果的 R 指数降序生成，同分按固定车型编号稳定排序；它不是厂商或第三方排名。同价位百分位只展示，不参与重排。
            当前发布共 <b>{TOTAL}</b> 款，其中 <b>{ITEMS_COVERED}</b> 款有 30 项逐项评分，<b>{ITEM_GAP_COUNT}</b> 款缺逐项证据。
          </span>
        </div>
      </div>

      <div className="method-grid">
        <section className="panel" id="anchor" aria-labelledby="steps-title">
          <div className="panel__head">
            <div>
              <h2 className="panel__title" id="steps-title">配置当量怎么算</h2>
              <p className="panel__sub">从 30 项配置打分到 R 指数和 R 档，共 8 步。</p>
            </div>
            <span className="chip chip--soft">{MODEL_VERSION}</span>
          </div>
          <div className="panel__body">
            <ol className="step-list">
              <li className="step">
                <div>
                  <h3 className="step__title">逐项配置打分（0–5 分）</h3>
                  <p className="step__desc">
                    对 {WEIGHT_ITEMS.length} 个配置项逐项打 0–5 分。没有逐项证据的车型保持缺项，不按维度比例补造。
                  </p>
                </div>
              </li>
              <li className="step">
                <div>
                  <h3 className="step__title">维内加权得到七维分</h3>
                  <p className="step__desc">
                    安全、驾控底盘、智能驾驶、三电平台与补能、智能座舱、空间实用性、舒适做工分别按项权重汇总为 0–5 的维度分。
                  </p>
                </div>
              </li>
              <li className="step">
                <div>
                  <h3 className="step__title">配置当量（万元）</h3>
                  <p className="step__desc">七维分再按维度权重加权并除以 100，得到配置当量 E。</p>
                  <code className="step__formula">E = Σ(wd × Sd) ÷ 100</code>
                </div>
              </li>
              <li className="step">
                <div>
                  <h3 className="step__title">每万元车价换到多少当量</h3>
                  <p className="step__desc">配置当量除以官方指导价 P₀，得到原始密度。</p>
                  <code className="step__formula">原始密度 = E ÷ P₀</code>
                </div>
              </li>
              <li className="step">
                <div>
                  <h3 className="step__title">修正后密度</h3>
                  <p className="step__desc">
                    在原始密度上乘生效系数 K。当前有 {ACTIVE_K_CLAUSES.length} 条生效条款、{K_NOT_ONE} 款车的生效 K≠1；
                    K3“{K3_CLAUSE?.name ?? "技术代差"}”暂未落地，不进入计算。
                  </p>
                  <code className="step__formula">修正后密度 = E ÷ P₀ × K</code>
                </div>
              </li>
              <li className="step" id="r-index">
                <div>
                  <h3 className="step__title">R 指数</h3>
                  <p className="step__desc">
                    修正后密度除以市场锚 {ANCHOR}。本站榜单名次按 R 指数降序生成。
                  </p>
                  <code className="step__formula">R = 修正后密度 ÷ {ANCHOR}</code>
                </div>
              </li>
              <li className="step">
                <div>
                  <h3 className="step__title">同价位百分位（五档价格带）</h3>
                  <p className="step__desc">
                    在本车所属价格带内计算相对位置，直接读取上游发布值并仅作展示。当前五档样本为：{PRICE_BAND_TEXT}。
                  </p>
                </div>
              </li>
              <li className="step">
                <div>
                  <h3 className="step__title">R 档（直接读发布结果）</h3>
                  <p className="step__desc">
                    发布结果按 R 指数切成五档：超值区、优秀、正常、偏低、低配感，页面直接展示，不用同价位百分位重新映射。
                  </p>
                </div>
              </li>
            </ol>
          </div>
        </section>

        <div className="method-side">
          <section className="panel panel--forest is-in" id="weights" aria-labelledby="weights-title">
            <div className="panel__head">
              <div>
                <h2 className="panel__title" id="weights-title">七维权重（{MODEL_VERSION}）</h2>
                <p className="panel__sub">七项权重合计 100，所有车型和榜单共用这一套权重。</p>
              </div>
              <span className="chip chip--soft">合计 100</span>
            </div>
            <div className="panel__body">
              <div className="formula">
                <div>
                  <div className="formula__label">配置当量（万元）</div>
                  <div className="formula__eq">E = Σ(S<sub>d</sub> × w<sub>d</sub>) ÷ 100</div>
                </div>
                <span className="formula__tag">{MODEL_VERSION}</span>
              </div>
              {DIM_ORDER.map((dim, index) => {
                const weight = DIM_WEIGHTS[dim]
                const names = WEIGHT_ITEMS
                  .filter((item) => item.id.startsWith(dim))
                  .map((item) => item.name)
                  .join(" · ")
                return (
                  <div className="wbar" key={dim} style={{ "--d": `${index * 60}ms` } as React.CSSProperties}>
                    <div className="wbar__top">
                      <span className="wbar__id">{dim}</span>
                      <span className="wbar__name">
                        {DIM_NAMES[dim]}
                        <small>{names}</small>
                      </span>
                      <span className="wbar__pct">{weight.toFixed(2)}%</span>
                    </div>
                    <div className="wbar__track">
                      <i style={{ width: `${weight}%`, transform: "scaleX(1)" }} />
                    </div>
                  </div>
                )
              })}
              <p className="chart-note">权重以 {MODEL_VERSION} 为准。以后调整权重会另起版本，不改历史发布结果。</p>
            </div>
          </section>

          <section className="panel" id="sources" aria-labelledby="sources-title">
            <div className="panel__head">
              <div>
                <h2 className="panel__title" id="sources-title">数据来源与核验</h2>
                <p className="panel__sub">快照、权重、公式和代码都在公开仓库里。</p>
              </div>
            </div>
            <div className="panel__body">
              <div className="prose">
                <ul>
                  <li>
                    模型与规则见
                    <a href="https://github.com/uninet/ConfigDensityModel" target="_blank" rel="noopener noreferrer">
                      公开仓库（CDM）
                    </a>
                    ；本站只消费版本化快照，不在浏览器重算评分链。
                  </li>
                  <li>
                    模型 {MODEL_VERSION} · 数据日期 {DATA_SNAPSHOT_DATE}。
                  </li>
                  <li>
                    输入、权重、K 条款、门槛与逐项结果随发布包固化。价格核对日为 {DATA_AS_OF}。
                  </li>
                </ul>
              </div>
              <details className="dev-note">
                <summary>给开发者：具体文件和字段</summary>
                <ul className="prose">
                  <li>
                    <code>{RELEASE_ID}</code> / <code>{BASELINE_VERSION}</code> / <code>{DATA_SNAPSHOT_VERSION}</code>
                  </li>
                  <li><code>scoring/inputs/site-batch-inputs.yaml</code>：车型、30 项分值、K、gate、来源与备注。</li>
                  <li><code>scoring/config/weights/v3.7.yaml</code>：七维与 30 项权重。</li>
                  <li><code>releases/{RELEASE_ID}/results.json</code>：本站榜单名次、R、价带、R 档与百分位。</li>
                </ul>
              </details>
              <div className="method-note">
                <svg width="16" height="16" viewBox="0 0 20 20" aria-hidden="true" fill="none">
                  <path d="M10 2.5 16.5 5v4.7c0 3.7-2.6 6.5-6.5 7.8-3.9-1.3-6.5-4.1-6.5-7.8V5L10 2.5Z" stroke="currentColor" strokeWidth="1.5" />
                  <path d="m7.3 10 1.8 1.8 3.7-4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
                <span>
                  配置当量和 R 指数只描述“配置值多少钱、相对车价贵不贵”，不评价整车质量、可靠性、售后或保值率。
                </span>
              </div>
            </div>
          </section>
        </div>
      </div>

      {evidenceReady ? (
        <section className="section" id="evidence" aria-labelledby="evidence-title">
          <div className="panel">
            <div className="panel__head">
              <div>
                <h2 className="panel__title" id="evidence-title">逐项证据等级：A / B / △</h2>
                <p className="panel__sub">等级说明这一项分数背后的依据强弱，只用于展示，不参与任何计算。</p>
              </div>
            </div>
            <div className="panel__body">
              <div className="category-summary">
                <div className="cat-card">
                  <span className="cat-card__name">A · 强证据</span>
                  <p className="chart-note">官方配置表、工信部申报、权威实测等可核查依据。</p>
                </div>
                <div className="cat-card">
                  <span className="cat-card__name">B · 中等证据</span>
                  <p className="chart-note">单源、经销商口径或保守推定，已做折价。</p>
                </div>
                <div className="cat-card">
                  <span className="cat-card__name">△ · 弱或未披露</span>
                  <p className="chart-note">弱证据或来源未披露，按保守口径落分。</p>
                </div>
              </div>
              <p className="chart-note">
                等级来自逐项打分底稿对每一项来源的标注：当前 {ITEMS_COVERED} 款有逐项分的车型都有等级，并显示在配置矩阵的每个分数旁和车型详情的每一行；没有逐项分的 {ITEM_GAP_COUNT} 款显示「—」，不借用他车等级。等级不改变分数、权重、K 修正、R 指数或榜单名次。
              </p>
            </div>
          </div>
        </section>
      ) : null}

      <section className="section" aria-label="K 条款与智驾门槛">
        <div className="method-grid">
          <section className="panel" id="k" aria-labelledby="k-title">
            <div className="panel__head">
              <div>
                <h2 className="panel__title" id="k-title">K 修正条款</h2>
                <p className="panel__sub">
                  {ACTIVE_K_CLAUSES.length} 条生效条款参与折减；K3 只留档，不进入公式。
                </p>
              </div>
              <span className="chip chip--soft">生效条款 {ACTIVE_K_CLAUSES.length}</span>
            </div>
            <div className="panel__body">
              <div className="table-wrap" role="region" aria-label="K 修正条款表" tabIndex={0}>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th scope="col">编号</th>
                      <th scope="col">条款</th>
                      <th scope="col">系数</th>
                      <th scope="col">状态</th>
                    </tr>
                  </thead>
                  <tbody>
                    {K_CLAUSES.map((clause) => {
                      const active = clause.id !== "K3"
                      return (
                        <tr key={clause.id}>
                          <td className="num">{clause.id}</td>
                          <td>{clause.name}</td>
                          <td className="num">{clause.factor === null ? "—" : `× ${clause.factor}`}</td>
                          <td>{active ? "生效" : "未落地"}</td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
              <p className="chart-note">
                只有命中生效条款的车型才启用 K，当前 {K_NOT_ONE} 款车的生效 K≠1。条款解除后只影响新 release，不修改历史记录。
              </p>
            </div>
          </section>

          <section className="panel" id="gate" aria-labelledby="gate-title">
            <div className="panel__head">
              <div>
                <h2 className="panel__title" id="gate-title">智驾资料收录门槛</h2>
                <p className="panel__sub">只评价上游智驾资料是否达到本站收录要求，不改分，也不是数据完整度。</p>
              </div>
            </div>
            <div className="panel__body">
              <div className="category-summary" aria-label="发布结果 gate 计数">
                <div className="cat-card">
                  <span className="cat-card__name">✅ 资料符合门槛</span>
                  <strong className="num">{GATE_OK}</strong>
                </div>
                <div className="cat-card">
                  <span className="cat-card__name">⚠️ 资料待复核</span>
                  <strong className="num">{GATE_REVIEW}</strong>
                </div>
                <div className="cat-card">
                  <span className="cat-card__name">❌ 资料未达门槛</span>
                  <strong className="num">{GATE_FAIL}</strong>
                </div>
                <div className="cat-card">
                  <span className="cat-card__name">未提供资料</span>
                  <strong className="num">{GATE_NULL}</strong>
                </div>
              </div>
              <p className="chart-caption-note">
                门槛来自上游发布字段，只说明智驾资料是否达到本站收录要求，<b>不参与打分、K 修正与排序，也不代表车辆通过安全、合规或智驾能力认证</b>。没有上游资料显示“未提供智驾资料”，不写成缺项。
              </p>
              <div className="table-wrap" role="region" aria-label="R 档分布表" tabIndex={0}>
                <table className="data-table">
                  <caption>R 档五档均直接读取发布结果</caption>
                  <thead>
                    <tr>
                      <th scope="col">R 档</th>
                      <th scope="col">R 区间</th>
                      <th scope="col" className="num">款数</th>
                    </tr>
                  </thead>
                  <tbody>
                    {R_BANDS.map((band) => (
                      <tr key={band.label}>
                        <td>{band.label}</td>
                        <td>{band.rule}</td>
                        <td className="num">{band.count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </section>
        </div>
      </section>

      <section className="section" id="limitations" aria-labelledby="faq-title">
        <div className="section__head">
          <div>
            <p className="section__eyebrow section--coral">算法有边界</p>
            <h2 className="section__title" id="faq-title">常被问到的几件事</h2>
            <p className="section__desc">看分数之前，先弄清楚这四件事。</p>
          </div>
        </div>
        <div className="faq" id="faq">
          {FAQS.map((item, index) => (
            <details key={item.q} open={index === 0}>
              <summary>{item.q}</summary>
              <p>{item.a}</p>
            </details>
          ))}
        </div>
      </section>

      <section className="section" id="changelog" aria-labelledby="release-title">
        <div className="section__head">
          <div>
            <p className="section__eyebrow">版本记录</p>
            <h2 className="section__title" id="release-title">只展示这一份发布快照。</h2>
            <p className="section__desc">跨版本口径不可直接比较；修改权重、K 条款或数据范围会另起版本。</p>
          </div>
        </div>
        <div className="panel row-actions">
          <span className="chip">模型 {MODEL_VERSION}</span>
          <span className="chip">数据日期 {DATA_SNAPSHOT_DATE}</span>
          <span className="chip">价格核对 {DATA_AS_OF}</span>
        </div>
      </section>

      <section className="section" aria-labelledby="next-title">
        <div className="section__head">
          <div>
            <p className="section__eyebrow">继续看</p>
            <h2 className="section__title" id="next-title">把口径带回车型。</h2>
          </div>
          <div className="section__action row-actions">
            <Link className="btn btn--ink btn--sm" to="/rankings">去看全榜 →</Link>
            <Link className="btn btn--ghost btn--sm" to="/">返回首页</Link>
            <Link className="btn btn--ghost btn--sm" to="/series">按车系浏览</Link>
          </div>
        </div>
      </section>
    </div>
  )
}
