# 配置密度模型（Config Density Model）

> 用一把「每万元买到多少配置当量」的尺子，横评在售车型。
> 现行版本 **v3.4.1** ｜ 数据规模：**全在售版本建档——45 车系 / 263 款车型详情页** ｜ 数据时点：2026-11

[![CI](https://github.com/uninet/ConfigDensityModel/actions/workflows/ci.yml/badge.svg)](https://github.com/uninet/ConfigDensityModel/actions/workflows/ci.yml)
[![Release](https://img.shields.io/badge/release-v3.4.1-blue)](CHANGELOG.md)
[![License](https://img.shields.io/badge/license-MIT%20%2B%20CC%20BY--SA-green)](LICENSE)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen)](CONTRIBUTING.md)

---

## 官方在线版

**密度选车 DensityPick** — 🔗 [https://cdm.lessgo.top/](https://cdm.lessgo.top/)
一句话介绍：把 45 个在售车系、263 款车型的「每万元配置当量」算给你看——车系页看全版本横比，车型页看 30 项参数卡与证据底稿。

站点为两级结构（纯静态、零构建依赖）：

- **车系页** `/series/<车系>/`：车系概览 + 该系全部在售版本分数横比（示例：[/series/lafa5/](https://cdm.lessgo.top/series/lafa5/)）；
- **车型页** `/trim/<版本>/`：七维分 + 当量/密度/R 指数 + 30 项参数卡 + 证据引用（示例：[/trim/lafa5-630ultra/](https://cdm.lessgo.top/trim/lafa5-630ultra/)）。

## 这是什么

**配置密度 = 每一万元官方指导价「买到多少配置当量」**，再经 K 系数修正后与市场基准对比。
一套完全口径公开、证据可查、可申诉可复算的车型选购评价模型：

- **7 维 30 项权重体系**：安全 / 驾控底盘 / 智驾 / 三电 / 座舱 / 空间 / 舒适，权重源自消费者调研 × 权威评测体系 × 用户画像三源交叉；
- **K 系数条款化修正**：宣传兑现、质量口碑、技术代差、持有结构四类折扣，每个折扣有条款号、可查询、可申诉、可解除；
- **硬门槛前置过滤**：高速 ACC＋并线辅助为推荐席准入线，密度再高门槛不过不进榜；
- **证据分级纪律**：官方实锤 > 车主口碑 > 推定（标 △），缺证据不赋分。

## 模型原理速览

```
逐项打分(0-5锚点) → 维度分 → 配置当量 → ÷ 官方指导价 P0 → × K系数 → 修正后密度 → R指数(÷0.27基准锚)
```

| 维度 | S 安全 | D 驾控 | A 智驾 | C 三电 | T 座舱 | P 空间 | F 舒适 |
|---|---|---|---|---|---|---|---|
| 权重 | 19% | 21% | 6% | 27% | 7% | 11% | 9% |

> 完整 30 项权重表、打分锚点、K 条款详见 [docs/model-spec.md](docs/model-spec.md)。

## 快速开始

1. **读方法论**：[docs/model-spec.md](docs/model-spec.md)（10 分钟了解口径）
2. **跑一次打分**：
   ```bash
   pip install -r scoring/requirements.txt
   python scoring/score.py --input scoring/cars.example.yaml
   ```
3. **复算 v3.4 终榜**（与报告同源验证，误差 ≤ 0.001）：
   ```bash
   python scoring/score.py --input scoring/verification/v3.4-top50-inputs.yaml
   ```
4. **给一台新车打分**：按 [docs/guides/quickstart.md](docs/guides/quickstart.md) 的走查清单执行；
5. **提交你的评分**：参考 [CONTRIBUTING.md](CONTRIBUTING.md)，需附 A 级证据底稿。

## 最新榜单预览（v3.4 终榜 TOP10 · 真实数据）

| # | 车款 / 版本 | P0 指导价 | 当量 | 修正后密度 | R 指数 | 门槛 |
|---|---|---|---|---|---|---|
| 1 | 零跑A05 405舒享 | 6.39 万 | 3.06 | 0.479 | 1.77 | ⚠️ |
| 2 | 零跑A10 403悦享 | 6.98 万 | 3.10 | 0.444 | 1.64 | ⚠️ |
| 3 | 秦PLUS DM-i 三代 | 7.99 万（限时7.69） | 2.93 | 0.367 | 1.36 | ⚠️ |
| 4 | Lafa5 515Max | 9.78 万（清库行） | 3.25 | 0.333 | 1.23 | ✅ |
| 5 | 领克20 545Pro | 11.88 万 | 3.90 | 0.328 | 1.22 | ✅ |
| 6 | 海豹06 DM-i 入门 | 9.68 万 | 3.17 | 0.327 | 1.21 | ⚠️ |
| 7 | 海豹06EV 470尊荣 | 10.98 万 | 3.59 | 0.327 | 1.21 | ✅ |
| 8 | 海狮05 DM-i 220启航 | 9.79 万 | 3.20 | 0.326 | 1.21 | ⚠️ |
| 9 | MG4 437智趣 | 8.98 万 | 2.99 | 0.316 | 1.17 | ✅ |
| 10 | 宋Pro DM-i 133进取 | 9.98 万（限时） | 3.11 | 0.312 | 1.16 | ⚠️ |

> ⚠️ = 并线辅助等项待核实（半达标，不进前排推荐席）；完整 50 款榜单、三档分榜与口径警示见
> [reports/v3.4/index.html](reports/v3.4/index.html)。
> 一句话结论：**低价位买密度（每万元含金量），高价位买体验（绝对配置当量）**。

## 目录导览

```
docs/     方法论：模型规格 / 打分规则 / K系数 / 硬门槛 / 价格口径 / R指数 / 实操指南
scoring/  计算工具：打分脚本（支持 --json 导出）+ 批量多版本落分 + 官网生成器 + 待补登记表
site/     官网：纯静态 HTML，全在售版本建档（45 车系页 + 263 款车型详情页，30 项参数卡），CNAME=cdm.lessgo.top
data/     证据：权重依据调研 / 销量榜底稿 / 车型统一口径证据 / 证据截图
reports/  成品：v3.4 终榜报告（HTML）
archive/  历史：v1.x-v3.3 各版本报告 + 12 份专题案例（口径已冻结，仅供沿革）
```

> 官网由 `python scoring/sitegen.py` 一键生成：URL 约定 `/series/<车系>/`、`/trim/<版本>/`；
> 未入池的在售版本在 `scoring/site-trims-pending.yaml` 登记并自动生成占位页，数据补齐后自动转正。

## 数据与口径声明

- 全部价格为 **P0 官方指导价口径**（限时价带时效戳，过期自动转清库行阅读）；
- 第三方数据（懂车帝、汽车之家、各调研机构）仅作研究性引用，来源与时点见各底稿文件头；
- 参数以厂商官方配置表为准，欢迎携证据纠错（[Issue 模板](.github/ISSUE_TEMPLATE/)）。

## 免责声明

- 本项目为**个人研究性质的开源评价模型**，不构成任何购车建议或投资建议；
- 密度只衡量「买到什么」，不代表整车质量、可靠性与综合产品力；
- 数据存在时点滞后，实际配置与价格请以官方渠道实时信息为准；
- 文中提及的所有品牌与车型名称，商标权归各自所有者所有；
- 第三方数据版权归原平台所有，如有异议请联系仓库维护者处理。

## 许可

分层许可——不同目录适用不同条款：

- `scoring/` 代码与脚本：**MIT**；
- `docs/` `reports/` `archive/` 原创文档与报告：**CC BY-SA 4.0**；
- `data/` 自有整理的证据底稿：**CC BY-NC-SA 4.0**（第三方引用不主张权利）。

速查表见 [LICENSE](LICENSE) 分层说明；条款细则见 [LICENSES/](LICENSES/)（[文档许可](LICENSES/LICENSE-DOCS.md) / [数据声明](LICENSES/DATA-NOTICE.md)）。

## 参与贡献

欢迎数据纠错、打分申诉、新车入池提案与口径讨论 → [CONTRIBUTING.md](CONTRIBUTING.md)；
安全漏洞与敏感数据问题请勿公开提 Issue → [SECURITY.md](SECURITY.md)
