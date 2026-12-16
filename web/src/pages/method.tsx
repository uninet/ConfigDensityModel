import { useEffect } from "react"
import { Link, useLocation } from "react-router-dom"
import {
  ANCHOR,
  BASELINE_VERSION,
  CARS,
  DATA_AS_OF,
  DATA_SNAPSHOT_VERSION,
  DIM_WEIGHTS,
  K_CLAUSES,
  MODEL_VERSION,
  RELEASE_ID,
  WEIGHT_ITEMS,
} from "@/lib/data"
import { CHAIN_STEPS, chainExpr, DIM_NAMES, DIM_ORDER, PRICE_BUCKETS } from "@/lib/model"
import {
  formatCorrelation,
  ITEMS_COVERED,
  kIgnored,
  lacksItems,
  peerDelta,
  PEARSON_PRICE_DELTA,
  PEARSON_PRICE_R,
  PRICE_BUCKET_STATS,
} from "@/lib/peer"
import { SPECS_DOC, specForTrim } from "@/lib/car-spec"
import { SITE_CATALOG, ITEMS_BY_DIM } from "@/lib/site-catalog"
import { LB_ENTRIES, LB_META } from "@/lib/leaderboard"
import { GATE_FAIL_IDS } from "@/pages/gate-flags"

/** G4② · 方法页门槛口径：❌ 款数来自常量（其余档位由 t2 数据门禁 C9 钉死）。 */
const GATE_FAIL_COUNT = GATE_FAIL_IDS.size

const SPEC_COVERED = SITE_CATALOG.trims.filter((t) => Boolean(specForTrim(t.slug))).length
/** 二手转录（汽车之家）补进来的车型数，用来在数据来源里区分 A/B 级。 */
const STAGED_COUNT = Object.values(SPECS_DOC.specs).filter(
  (s) => s.source === "autohome-2026-12-04",
).length
const TOTAL = CARS.length
const NO_SPEC = TOTAL - SPEC_COVERED
const NO_ITEMS = TOTAL - ITEMS_COVERED
const K_NOT_ONE = CARS.filter((c) => Math.abs(c.k - 1) > 1e-9).length
const K_IGNORED = CARS.filter((c) => kIgnored(c)).length
const K_IGNORED_NAMES = CARS.filter((c) => kIgnored(c))
  .map((c) => c.name)
  .join("、")
const LACKING_TOP50 = [...CARS]
  .sort((a, b) => peerDelta(b) - peerDelta(a))
  .slice(0, 50)
  .filter((c) => lacksItems(c)).length
const NO_SPEC_TOP50 = [...CARS]
  .sort((a, b) => peerDelta(b) - peerDelta(a))
  .slice(0, 50)
  .filter((c) => !specForTrim(c.trimSlug)).length

const MIN_DELTA = Math.min(...CARS.map((c) => peerDelta(c)))
const MAX_DELTA = Math.max(...CARS.map((c) => peerDelta(c)))

const BUCKET_ROWS = PRICE_BUCKET_STATS
/** 档内残余相关的最大值与所在档：不写死，行情变化后自动跟着变。 */
const BUCKET_INNER_PEAK = PRICE_BUCKET_STATS.reduce((a, b) =>
  Math.abs(b.inner) > Math.abs(a.inner) ? b : a,
)

/**
 * 两个价格口径的样本量，各自从真源算：
 *  - 密度五档吃全量车池（CARS），用 PRICE_BUCKETS 切；
 *  - 销量四桶吃 leaderboard 的可核样本，分桶规则与车池不同（15~25 / ≥25 而非 15~20 / 20~30）。
 * 两者不可换算，同一个车可能落在不同的桶里。
 */
const DENSITY_SAMPLE = CARS.length
const SALES_SAMPLE = LB_ENTRIES.length
/** B 级（二手转录）车型数：A 级 = 有参数卡的总数 − B 级。 */
const A_LEVEL_COUNT = SPECS_DOC.meta.covered - STAGED_COUNT

/** 维度 → 该项目清单，用于权重表右列。 */
function itemsOfDim(dim: string) {
  return WEIGHT_ITEMS.filter((it) => it.id.startsWith(dim))
    .map((it) => it.name)
    .join("、")
}

/**
 * FAQ：原型 06-method.html 的四条原生 details 折叠。
 * 文案逐条照录原型，summary 的自定义 +/− 由 CSS「method-faq」类负责（details[open] 时显示 −）。
 */
const FAQS = [
  {
    q: "这个分数能直接当成购买建议吗？",
    a: "不能。它只衡量「配置量 ÷ 价格」这一个维度，不包含品牌偏好、设计、质保、保值率、充电网络、驾驶质感等无法量化的因素。它是选车清单的缩小器，不是决策的终点。",
    open: true,
  },
  {
    q: "数据是什么时候的？",
    a: `数据快照截至 ${DATA_AS_OF}，覆盖 ${SITE_CATALOG.meta.carCount} 款在售车型、${SITE_CATALOG.meta.seriesCount} 个车系。车市价格与配置变动频繁，购车时请以官方最新配置表与成交价为准。`,
    open: false,
  },
  {
    q: "为什么有些车型的配置看起来比分数少/多？",
    a: "逐项分数来自公开配置，但部分字段按同价位典型水平估算（标 △）。另外权重反映的是综合价值贡献，不等于配置项数量——一项关键配置（如 800V 平台）可能比若干舒适配置权重更高。",
    open: false,
  },
  {
    q: "「比同价位 +10%」到底是什么意思？",
    a: "意思是：这台车的配置密度，比与它同价位（±15% 价格带）的典型车高 10%。它是一个相对值，不代表绝对配置量，也不代表这台车「便宜了 10%」。",
    open: false,
  },
]

export default function MethodPage() {
  const { hash } = useLocation()

  // React Router 客户端导航不会触发浏览器原生 hash 滚动：首页「了解算法」等
  // 深链落到 /method#r-index 时，锚点虽在 DOM 里，视口仍停在页首。这里在
  // hash 变化（或带 hash 首次挂载）后把目标节滚进视口，让锚点真正可用。
  // id 用 getElementById 直取而非 querySelector，避免把 hash 当 CSS 选择器
  // 解析导致非法字符抛错。
  useEffect(() => {
    if (!hash) return
    const id = decodeURIComponent(hash.replace(/^#/, ""))
    if (!id) return
    const target = document.getElementById(id)
    if (!target) return
    target.scrollIntoView({ block: "start" })
  }, [hash])

  return (
    <div className="wrap prose-page method-page">
      {/* CF-10 的原型专属样式就地封装在本页：FAQ 的 +/− 依赖 details[open] 伪类，
          内联 style 做不到；共享 design.css 属 t0-foundation 写域，不在这里改。
          所有颜色/圆角/字号都引用双主题 token，深/浅两套自动跟随 html[data-theme]。 */}
      <style>{`
        .method-page .method-formula {
          margin: var(--space-5, 20px) 0 0;
          padding: var(--space-4, 16px) var(--space-5, 20px);
          background: var(--color-surface);
          border: 1px solid var(--color-line);
          border-left: 3px solid var(--gold, var(--color-primary));
          font-family: var(--mono, var(--font-mono, monospace));
          font-size: var(--fs-base, 15px);
          line-height: 2;
          color: var(--color-text);
        }
        .method-page .formula { border-left-color: var(--gold, var(--color-primary)); }
        .method-page .method-h {
          font-family: var(--serif, var(--font-serif, inherit));
          font-size: var(--fs-h2, var(--fs-xl, 20px));
          color: var(--color-cream, var(--color-text));
          margin: 44px 0 8px;
        }
        .method-page .method-p {
          color: var(--color-muted);
          line-height: 1.9;
          font-size: var(--fs-base, 15px);
          max-width: 72ch;
        }
        .method-page .dim-list {
          display: grid;
          grid-template-columns: repeat(auto-fill, minmax(210px, 1fr));
          gap: 10px;
          margin-top: 16px;
        }
        .method-page .dim-item {
          background: var(--color-surface);
          border: 1px solid var(--color-line);
          border-radius: var(--radius-sm, 4px);
          padding: 14px 16px;
        }
        .method-page .dim-item .k {
          font-family: var(--mono, var(--font-mono, monospace));
          color: var(--gold, var(--color-primary));
          font-size: var(--fs-xs, 12px);
        }
        .method-page .dim-item .n {
          margin: 4px 0;
          color: var(--color-cream, var(--color-text));
          font-weight: var(--weight-semibold, 600);
        }
        .method-page .dim-item .w { color: var(--color-muted); font-size: var(--fs-xs, 12px); }
        .method-page .dim-item .dim-items {
          margin-top: 8px;
          color: var(--color-muted);
          font-size: var(--fs-sm, 13px);
          line-height: 1.7;
        }
        .method-page .method-faq { margin-top: 16px; }
        .method-page .method-faq details {
          background: var(--color-surface);
          border: 1px solid var(--color-line);
          border-radius: var(--radius-sm, 4px);
          padding: 0 18px;
          margin-top: 10px;
        }
        .method-page .method-faq summary {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 12px;
          cursor: pointer;
          padding: 16px 0;
          min-height: 24px;
          font-weight: var(--weight-semibold, 600);
          color: var(--color-cream, var(--color-text));
          list-style: none;
        }
        .method-page .method-faq summary::-webkit-details-marker { display: none; }
        .method-page .method-faq .faq-sign {
          flex: none;
          color: var(--gold, var(--color-primary));
          font-family: var(--mono, var(--font-mono, monospace));
        }
        .method-page .method-faq .faq-sign::before { content: "+"; }
        .method-page .method-faq details[open] .faq-sign::before { content: "−"; }
        .method-page .method-faq .body {
          display: none;
          padding: 0 0 16px;
          color: var(--color-muted);
          font-size: var(--fs-sm, 13px);
          line-height: 1.9;
          max-width: 65ch;
        }
        .method-page .method-faq details[open] > .body { display: block; }
        .method-page .method-actions { margin-top: 28px; }
      `}</style>
      <section className="page-head">
        <p className="kicker">方法与口径 · 数据 {MODEL_VERSION}</p>
        <p className="kicker" data-testid="release-versions">
          模型 {MODEL_VERSION} · 基准 {BASELINE_VERSION} · 数据快照 {DATA_SNAPSHOT_VERSION} · 发布 {RELEASE_ID}
        </p>
        <h1 className="headline headline-sm">把「值不值」变成一道算术题</h1>
        <div className="headline-note">
          <p>
            下面完整披露密度选车的计算口径。它不神秘，也不完美——把局限写出来，你才知道哪些结论能信、哪些只能参考。
          </p>
        </div>
      </section>

      {/* CF-10 三条公式块：原型 06-method.html 的金色左边线公式区。
          既有 .formula 类名保留（design.css 双主题 token 已覆盖），金色左边线见
          method-page 局部样式；文案逐条对齐原型。 */}
      <div className="method-formula" role="group" aria-label="配置密度三条公式">
        <div>
          配置密度 = Σ(七维逐项分数 × 维度权重) ÷ 指导价（万元）
          <br />
          比同价位 = (实际密度 ÷ 同价位典型密度 − 1) × 100%
          <br />
          典型密度 = 指导价 ±15% 价格带内各车密度的局部拟合值
        </div>
      </div>

      <section className="prose-block" id="anchor">
        <h2>一、密度是怎么算的</h2>
        <p>
          先把一台车的配置拆成 <b>{DIM_ORDER.length} 个维度、{WEIGHT_ITEMS.length} 个项目</b>
          ，每一项按 0–5 分打分（5 分是同级标杆， 3 分是同级中位，1 分是明显落后）。每项有自己的权重，加权求和得到
          <b>配置当量</b>， 再除以指导价（万元），得到<b>密度</b>。
        </p>
        <div className="formula">
          {CHAIN_STEPS.map((step, i) => (
            <div key={step.key}>
              <span className="f-label">
                {i + 1}. {step.label}
              </span>
              <code className="f-code">{chainExpr(step, ANCHOR)}</code>
            </div>
          ))}
          <div>
            <span className="f-label">{CHAIN_STEPS.length + 1}. 比同价位</span>
            <code className="f-code">修正后密度 ÷ 同价位典型水平 − 1</code>
          </div>
        </div>
        <p>
          公式链与车型页的评分链路共用同一个真源（<code>model.ts</code> 的 <code>CHAIN_STEPS</code>），
          这里不另写一份。第 <b>3 步 K 修正</b>是关键：<b>纸面密度 × K = 修正后密度</b>，
          K 由第三节的条款决定；<b>无条款依据的 K 一律按 1.00 计算</b>，不做隐藏加减分。
          所以页面上展示的密度、R 指数、名次，用的都是修正后的值，不是纸面值。
        </p>
        <p>
          <b>R 指数</b>是为了跨期比较（今年的 0.3 和明年的 0.3 是同一水平）而乘的锚点系数，
          它<b>不适合跨价位排名</b>。原因见第二节。
        </p>
        <p>
          <b>比同价位</b>才是排序用的数。榜单、首页、车型页的主排序都按它排。 它的分母不是某一档的中位数，而是
          <b>以这台车为中心、前后各 15% 的价格邻域</b>里，用 log-log 加权线性拟合算出的典型密度，
          这样「同价位」是连续的，不是五个粗桶。
        </p>

        <h2 className="method-h">01 · 七维三十项</h2>
        <p className="method-p">
          我们把一台车的配置拆成七个维度。权重不是拍脑袋定的，而是按「这项配置对日常用车价值与成本的综合贡献」分配，七维权重合计 100%。
        </p>
        {/* 原型 site.js 用脚本把 MOCK.dimsMeta 注入 #dim-list，这里改成 React map；
            数字来自 app 的 DIMENSIONS / DIM_META 派生真源，不写死第二份维度清单。 */}
        <div className="dim-list">
          {DIM_ORDER.map((dim) => (
            <div className="dim-item" key={dim}>
              <div className="k">{dim}</div>
              <div className="n">{DIM_NAMES[dim]}</div>
              <div className="w">权重 {DIM_WEIGHTS[dim]}%</div>
              <div className="dim-items">
                {Array.from(ITEMS_BY_DIM.get(dim) ?? [])
                  .map((it) => it.name)
                  .join("、")}
              </div>
            </div>
          ))}
        </div>
        <h3>七维权重（含逐项明细）</h3>
        <table className="prose-table">
          <caption>权重合计 100%，每版重算后由脚本校验。</caption>
          <thead>
            <tr>
              <th scope="col">维度</th>
              <th scope="col" className="num">
                权重
              </th>
              <th scope="col">包含项目</th>
            </tr>
          </thead>
          <tbody>
            {DIM_ORDER.map((d) => (
              <tr key={d}>
                <th scope="row">{DIM_NAMES[d]}</th>
                <td className="num">{DIM_WEIGHTS[d]}%</td>
                <td>{itemsOfDim(d)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="prose-block" id="why-not-density">
        <h2 className="method-h">02 · 为什么不直接按密度排</h2>
        <p className="method-p">
          密度的分子是配置量，分母是价格——低价车的分母天然小，密度天然高。如果直接按密度排序，榜首会清一色是微型电动车，这没有意义。所以我们不按绝对密度排，而是看一台车相对「同价位典型水平」的残差：你花的钱在这一档里，是多买了配置，还是少买了。
        </p>
        <p>
          <b>原始密度</b>（每万元买到多少配置）和价格强负相关，全站相关系数{" "}
          <b>{formatCorrelation(PEARSON_PRICE_R)}</b>。这不是模型错了，是常识：
          车越贵，多堆一份配置带来的提升越小，每万元买到的东西越少。
        </p>
        <p className="chart-caption-note">
          （这里说的是<b>原始密度 R</b> 的规律；换成「和同价位比」之后，价格与偏差的相关性降到{" "}
          <b>{formatCorrelation(PEARSON_PRICE_DELTA)}</b>
          ，见首页散点图。两句话说的不是同一个量，别对着读成矛盾。）
        </p>
        <p>
          直接比密度会得出「越便宜越好」的结论，等于没说话。所以先看每台车在
          <b>它自己的价格邻域</b>里处于什么水平：
        </p>
        <table className="prose-table">
          <caption>
            密度五档 · 口径 A · 全量 {DENSITY_SAMPLE} 款入池，价格核对至 {DATA_AS_OF}。
            分档边界 {PRICE_BUCKETS.map((b) => b.label.replace(/\s/g, "")).join(" / ")}。
          </caption>
          <thead>
            <tr>
              <th scope="col">价格档</th>
              <th scope="col" className="num">
                款数
              </th>
              <th scope="col" className="num">
                典型密度
              </th>
              <th scope="col" className="num">
                档内最优
              </th>
            </tr>
          </thead>
          <tbody>
            {BUCKET_ROWS.map((b) => (
              <tr key={b.id}>
                <td>{b.label}</td>
                <td className="num">{b.count}</td>
                <td className="num">{b.typical.toFixed(3)}</td>
                <td className="num">+{Math.round(b.bestDelta * 100)}%</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p>
          归一化之后，「比同价位」的分布范围是 {Math.round(MIN_DELTA * 100)}% ~ +
          {Math.round(MAX_DELTA * 100)}%，正负基本对半。也就是说，贵车和便宜车里都既有超值的也有不值的。
        </p>
        <p>
          按价格邻域归一化之后，跨档偏差从 <b>{formatCorrelation(PEARSON_PRICE_R)}</b> 降到{" "}
          <b>{formatCorrelation(PEARSON_PRICE_DELTA)}</b>。价格基本不再决定名次。剩下的差别才是配置本身的差别。
        </p>
        <p>
          但<b>档内仍有残余偏差</b>（每一档内部，便宜的那头仍略偏高，档内相关系数最大
          <b>{Math.abs(BUCKET_INNER_PEAK.inner).toFixed(2)}</b>，出现在 {BUCKET_INNER_PEAK.label} 档），
          所以看数字时请记住：<b>只和价格相近的车比</b>，差价越大，这个百分比的参考价值越低。
        </p>

        <h3>两个价格口径，别混用</h3>
        <p>
          站内有两套按价格分段的口径，样本、时点、分桶边界都不一样，只能各自解释自己那一页，
          <b>不能互相换算</b>：
        </p>
        <div className="table-wrap">
          <table className="prose-table">
            <caption>同一件事的两种切法：密度比价用五档全样本，销量榜用四桶有据样本。</caption>
            <thead>
              <tr>
                <th scope="col">口径</th>
                <th scope="col">分档边界</th>
                <th scope="col">时点与用途</th>
                <th scope="col" className="num">
                  样本
                </th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row">密度五档</th>
                <td>{PRICE_BUCKETS.map((b) => b.label.replace(/\s/g, "")).join(" / ")}</td>
                <td>
                  配置与价格核对至 {DATA_AS_OF}；用于算「同价位典型密度」与档内排名
                </td>
                <td className="num">{DENSITY_SAMPLE}&nbsp;款</td>
              </tr>
              <tr>
                <th scope="row">销量四桶</th>
                <td>{LB_META.bucketRule.replace(/^按起售指导价分桶：/, "").split("；")[0]}</td>
                <td>
                  {LB_META.month.replace("-", " 年 ")} 月零售（{LB_META.published} 发布、
                  {LB_META.retrieved} 取数）；只回答「卖得好不好」，不参与任何打分
                </td>
                <td className="num">{SALES_SAMPLE}&nbsp;款</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p>
          销量四桶的 {SALES_SAMPLE} 款是有据可核的样本（乘联会零售逐车口径 50 款 + 补充 8 款），
          <b>不是</b>销量榜的前 100 名——底稿只覆盖到 {SALES_SAMPLE} 款可核数据，缺证据就不上榜。
          密度五档的 {DENSITY_SAMPLE} 款是全样本，所以同一台车在两个口径里可能落在不同的桶、
          甚至不同的档，<b>这不是矛盾，是两套切法各自回答不同的问题</b>。
        </p>
      </section>

      <section className="prose-block" id="local-fit">
        <h2 className="method-h">03 · 局部拟合怎么算</h2>
        <p className="method-p">
          对每台车，取指导价上下 15% 的价格带，把带内所有车的密度做局部回归，得到这条价格线上的「典型密度」。实际密度高于典型值就是正残差（多给配置），低于就是负残差。价格带随车移动，所以这是一条平滑的基准线，而不是各价位的简单平均。
        </p>
      </section>

      {/* CF-10 / 原型 06-method.html#r-index：首页与站内深链都指向这个锚点。
          新增 id 不改变 #anchor/#gate/#changelog/#limitations/#sources 任何一个旧锚点。 */}
      <section className="prose-block" id="r-index">
        <h2 className="method-h">04 · R 指数</h2>
        <p className="method-p">
          R 指数 = 该车密度 ÷ 全榜锚点 {ANCHOR}。它把密度换算成以锚点为 1 的相对倍数，方便在同一把尺子上看绝对配置量。R 越高，这台车给的绝对配置越多——但它同样偏好低价车，所以只作辅助参考。
        </p>
      </section>

      <section className="prose-block" id="k">
        <h2>三、K 修正系数：{K_CLAUSES.length} 条规则</h2>
        <p>
          配置表看不出的东西（宣传没兑现、质量口碑有硬伤、技术代差、持有成本）
          用一个乘在密度上的修正系数 K 来体现。<b>K 小于 1 表示往下修正，K 等于 1 表示无修正。</b>
        </p>
        <table className="prose-table">
          <caption>
            {K_CLAUSES.length} 条条款，没有一条大于 1。「不落地」表示该条款只做标注、不参与计算。
          </caption>
          <thead>
            <tr>
              <th scope="col">编号</th>
              <th scope="col">条款</th>
              <th scope="col" className="num">
                系数
              </th>
            </tr>
          </thead>
          <tbody>
            {K_CLAUSES.map((c) => (
              <tr key={c.id}>
                <td className="num">{c.id}</td>
                <td>{c.name}</td>
                <td className="num">{c.factor === null ? "不落地" : c.factor}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p>
          站内 {K_NOT_ONE} 台车的 K 不等于 1，其中 {K_NOT_ONE - K_IGNORED} 台有对应条款，
          另外 {K_IGNORED} 台（{K_IGNORED_NAMES}）
          <b>没有任何条款依据</b>。本站的处理是：<b>无条款的 K 一律按 1.00 计算</b>
          ，不做隐藏的加减分。 这些车在站内的名次因此与原始数据不同。
        </p>
        <p>
          条款可以申诉、可以解除。<Link to="/method#sources">申诉走数据来源渠道</Link>。
        </p>
      </section>

      <section className="prose-block" id="item-list">
        <h2>四、{WEIGHT_ITEMS.length} 项的完整清单</h2>
        <p>下表是全站打分用的 rubric。每一款车的每一项分数都能在车型页看到，附判定依据。</p>
        <div className="table-wrap">
          <table className="prose-table">
            <thead>
              <tr>
                <th scope="col">编号</th>
                <th scope="col">项目</th>
                <th scope="col" className="num">
                  权重
                </th>
                <th scope="col">所属维度</th>
              </tr>
            </thead>
            <tbody>
              {WEIGHT_ITEMS.map((it) => (
                <tr key={it.id}>
                  <td className="num">{it.id}</td>
                  <td>{it.name}</td>
                  <td className="num">{it.weight}</td>
                  <td>{DIM_NAMES[it.id[0] as keyof typeof DIM_NAMES]}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="prose-block" id="gate">
        <h2>智驾准入门槛：只标注，不改分</h2>
        <p>
          上游资料对每款车是否满足智驾准入门槛（高速 ACC 与并线辅助等）给了三档判定：
          <b>✅ 达标 233 款</b>、<b>⚠️ 待到店核实 89 款</b>、
          <b>❌ 未通过 {GATE_FAIL_COUNT} 款</b>。三档计数由数据管线的 C9 门禁钉死
          （与上游逐款对账），其中 ❌ 的 {GATE_FAIL_COUNT} 款 id 另由前端恒等断言锁定。
          这一档位来自上游的独立门槛判定，与本站「每万元买到多少配置」的密度打分是两件事。
        </p>
        <p>
          <b>门槛只作展示标注，不参与打分、K 修正与排序。</b>标「上游智驾门槛未通过」的车
          仍按同一套 rubric 计入全榜，名次、密度、R 指数都与门槛无关——门槛不改变任何一个数字，
          只是在榜单行与车型页多一行中性说明，提醒读者这台车在智驾准入线上有上游的未通过记录。
          13 款参数待补的车在上游没有门槛判定，因此不带任何门槛标注。
        </p>
        <p className="chart-caption-note">
          这是只读展示字段（数据真源 <code>cars.json</code> 的 <code>gateLabel</code>），
          上游判定的更新只改标注，不改历史分数与名次。
        </p>
      </section>

      <section className="prose-block" id="limitations">
        <h2>五、这把尺子量不准的地方</h2>
        <ul className="limit-list">
          <li>
            <b>只算配置，不算品质。</b>悬架质感、隔音、装配工艺这些靠主观感受的东西，
            只能靠「做工用料口碑」一项 1.5% 权重来代表，远不足以区分好坏。 两台密度相同的车，开起来可能差很远。
          </li>
          <li>
            <b>{NO_SPEC} 款车没有结构化参数。</b>续航、电池、轴距等 {SPEC_COVERED} 款有，其余{" "}
            {NO_SPEC} 款 只能按已知维度折算，页面上标 △。榜前 50 名里有 {NO_SPEC_TOP50} 款属于这一类。
          </li>
          <li>
            <b>{NO_ITEMS} 款车没有逐项明细。</b>{TOTAL} 款里 {ITEMS_COVERED} 款有完整 {WEIGHT_ITEMS.length}{" "}
            项打分， 其余按维度等比折算，明细页会写「按维度分等比折算（无逐项实证）」。
            榜前 50 名里有 {LACKING_TOP50} 款属于这一类。缺明细的车和满数据的车放在一张榜上，误差不可忽略。
          </li>
          <li>
            <b>价格用指导价，不用成交价。</b>限时优惠、地区差价、金融方案都没算进去。
            一台标 7.68 万、实际 7.38 万能提的车，密度会被低估约 4%。
          </li>
          <li>
            <b>只覆盖 {SITE_CATALOG.meta.brandCount} 个品牌。</b>
            鸿蒙智行、蔚来、理想、小鹏 G 系、哈弗/坦克/魏牌、奇瑞/星途/捷途、荣威、岚图/阿维塔/智己、极狐
            都还没进池，不是它们不好，是还没做完。
          </li>
          <li>
            <b>不预测保值率、故障率、售后成本。</b>这些是持有成本，不在「每万元买多少配置」
            的定义范围内。
          </li>
        </ul>
      </section>

      <section className="prose-block" id="changelog">
        <h2>六、版本与更新</h2>
        <table className="prose-table">
          <caption>跨版本口径不可直比。现行结论以 {MODEL_VERSION} 为准。</caption>
          <thead>
            <tr>
              <th scope="col">版本</th>
              <th scope="col">日期</th>
              <th scope="col">主要变化</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>v3.6</td>
              <td className="num">2026-12-10</td>
              <td>范围扩至 {TOTAL} 款 / 84 车系（D 线新增 77 款 38 车系）；星级改由同价位百分位映射，新增信息披露度三档；掀背大开口车型空间实用性 P 维 +0.05 当量；上线分价位/分车型「最值得买」榜单。打分内核沿用 v3.5 定版的 7 维 {WEIGHT_ITEMS.length} 项公式链，逐项分未增减</td>
            </tr>
            <tr>
              <td>v3.5</td>
              <td className="num">2026-12-06</td>
              <td>五阶梯调整（电压代际、底盘电控、电驱集成度、智驾硬件、座舱芯片），C2 3→3.5 / C6 4→3.5 / D3 2.5→3.0 / D4 2.5→2.0；池内 50 款重估生效，全库 266 款按权威底稿重算</td>
            </tr>
            <tr>
              <td>v3.4</td>
              <td className="num">2026-11-28</td>
              <td>扩池至 {TOTAL} 款，纯电与插混增程同榜；插混能量口径首次处理</td>
            </tr>
            <tr>
              <td>v3.3</td>
              <td className="num">2026-11-28</td>
              <td>舒适维度重构为四子项，权重从 7% 提高到 9%</td>
            </tr>
            <tr>
              <td>v3.2</td>
              <td className="num">2026-11-28</td>
              <td>新增底盘调教项目，八维 25 项调整为七维 30 项</td>
            </tr>
          </tbody>
        </table>
        <p>
          当前版本为 {MODEL_VERSION}。后续计划：重算锚点、补齐鸿蒙智行与蔚小理主品牌、 把剩下 {NO_SPEC}{" "}
          款缺参数的车补上（其中 3 款是清库聚合行，本身没有单一版本参数）。历史版本与完整改动记录随数据包一起发布。
        </p>
      </section>

      <section className="prose-block" id="sources">
        <h2>七、数据从哪来，谁做的</h2>
        <p>
          全部来自公开资料：厂商官网配置表、工信部申报信息、第三方实测（懂车帝、汽车之家等）、
          以及公开的碰撞测试成绩。每一条逐项打分都记录了来源文档，车型页底部能看到该车用的是哪份输入。
        </p>
        <p>
          参数卡按证据强度分两档，车型页的「数据来源」里标的是不同的来源名：
        </p>
        <ul className="limit-list">
          <li>
            <b>A 级 · {A_LEVEL_COUNT} 款。</b>厂商官网配置表与工信部申报信息的直接转录，
            有可回查的官方页面。这是站内的主证据。
          </li>
          <li>
            <b>B 级 · {STAGED_COUNT} 款。</b>来自汽车之家车系配置页的二手转录（采集于 2026-12-04）。
            二手转录可能滞后于厂商改款，所以如果采集页指导价与站内 P0 相差超过 3%，
            参数卡会单独列一条「待核」把差异写出来，<b>不擅自改价格</b>。
          </li>
          <li>
            <b>证据缺口 · {NO_SPEC} 款没有参数卡。</b>这 {NO_SPEC} 款只能按已知维度折算，
            页面上标 △；{A_LEVEL_COUNT} + {STAGED_COUNT} = {SPECS_DOC.meta.covered} 款有卡，
            其余 {NO_SPEC} 款是缺口。缺口不补、不猜，宁可在页面上标出来。
          </li>
        </ul>
        <p>
          两档的差别只在「参数从哪来」，<b>不打分上区别对待</b>：同一份 rubric、同一套锚点，
          B 级不因为来源弱而被系统性压低或抬高。唯一例外是上面那条价格差异待核——
          它只标注，不改分。
        </p>
        <p>
          无法从公开资料核实的项目，按<b>中性档</b>落分并在备注里标 △，不猜、不补。
          这也是为什么有些车的分数看起来「不高不低」。那是证据不足，不是车不好。
        </p>
        <p>
          <b>这是个人独立项目，不做导购、不接厂商投放、不卖排名。</b>
          分数与排序不受任何厂商影响；如果有厂商认为某条 K 条款不成立，
          可以指出具体的实测或通稿证据，条款会解除并记录在更新日志里。
        </p>
        <p>
          发现的错误请直接指出，会以同样的方式公开更正：{" "}
          <a href="mailto:hi@lessgo.top">hi@lessgo.top</a>。
        </p>
      </section>

      <section className="prose-block" id="estimated-models">
        <h2 className="method-h">05 · △ 估算车型</h2>
        <p className="method-p">
          部分车型的逐项分数无法逐条从公开配置表复核（如悬架形式未公布、整备质量未披露、电耗未公布等），我们按同价位典型水平落分，并在车型名后标 △。带 △ 的结论可信度低于可逐项复核的车型，请结合实车配置表判断。
        </p>
      </section>

      <section className="prose-block" id="faq">
        <h2 className="method-h">常见问题</h2>
        <div className="method-faq">
          {FAQS.map((item) => (
            <details key={item.q} open={item.open}>
              <summary>
                <span>{item.q}</span>
                {/* +/− 完全由 CSS details[open] 切换，原生 details 的展开/收起
                    不被 React 受控属性重新渲染，避免水合后图标卡在初始态。 */}
                <span className="faq-sign" aria-hidden="true" />
              </summary>
              <div className="body">{item.a}</div>
            </details>
          ))}
        </div>
      </section>

      <section className="prose-block">
        <h2>接着看</h2>
        <div className="row-actions method-actions">
          {/* CF-10 双按钮：去看全榜 / 返回首页（原型 06-method.html 末尾）。
              第三颗「按车系浏览」原有站内链接保留，不挤掉旧入口。 */}
          <Link className="btn btn-secondary btn-sm" to="/rankings">
            去看全榜 →
          </Link>
          <Link className="btn btn-ghost btn-sm" to="/">
            返回首页
          </Link>
          <Link className="btn btn-ghost btn-sm" to="/series">
            按车系浏览
          </Link>
        </div>
      </section>
    </div>
  )
}
