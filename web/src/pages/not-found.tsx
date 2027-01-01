import { Link } from "react-router-dom"
import { CARS } from "@/lib/data"
import { SITE_CATALOG } from "@/lib/site-catalog"

/**
 * 404：三件事——说明为什么没找到、给出三条都能走通的路、留一个反馈渠道。
 *
 * 三条路按「用户此刻可能想干什么」排，不是按信息架构排：
 * 已经在找车的人最可能是按名次或按品牌找，所以排行榜与车系目录排在前，
 * 「回到总览」放最后——它是放弃当前意图的退路，不是首选。
 */
export default function NotFoundPage() {
  const { meta } = SITE_CATALOG
  return (
    <div className="wrap">
      <section className="nf-block">
        <p className="kicker">404 · 未收录</p>
        <h1 className="nf-title">
          这个地址没有
          <br />
          对应的车或页面
        </h1>
        <p className="nf-lede">
          可能是链接拼错了，也可能是这个版本已经下架。全站现在收录 {CARS.length} 个在售版本，
          下面三条路都能找到你要的车。
        </p>

        <div className="nf-ways">
          <Link className="nf-way" to="/rankings">
            <span className="nf-way-label">按市场找</span>
            <span className="nf-way-title">市场对比</span>
            <span className="nf-way-note">{CARS.length} 款按 R 指数与同价位表现比较，带价格档筛选</span>
          </Link>
          <Link className="nf-way" to="/series">
            <span className="nf-way-label">按品牌找</span>
            <span className="nf-way-title">车系目录</span>
            <span className="nf-way-note">
              {meta.brandCount} 个品牌 {meta.seriesCount} 个车系，标出最值的版本
            </span>
          </Link>
          <Link className="nf-way" to="/">
            <span className="nf-way-label">先看结论</span>
            <span className="nf-way-title">回到首页</span>
            <span className="nf-way-note">每个价位最值的那一台，以及为什么</span>
          </Link>
        </div>

        <p className="nf-foot">
          如果你是从站内链接点进来的，那是我们的问题。 把地址发到{" "}
          <a href="mailto:hi@lessgo.top">hi@lessgo.top</a>，我们会补上跳转。
        </p>
      </section>
    </div>
  )
}
