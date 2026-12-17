# 配置密度模型（Config Density Model）· 密度选车 DensityPick

> **每万元买到多少配置当量？** 我们用一把「配置密度」尺子横评全部在售新能源车型——口径完全公开、证据逐项可查、可申诉、**任何人 30 秒可复算**。

[![Release](https://img.shields.io/badge/release-v3.8-blue)](CHANGELOG.md)
[![复算](https://img.shields.io/badge/%E5%A4%8D%E7%AE%97-340%E6%AC%BE%200%E5%A4%B1%E8%B4%A5-success)](scoring/verification/v3.8-baseline-340.yaml)
[![License](https://img.shields.io/badge/license-MIT%20%2B%20CC%20BY%20%2B%20CC%20BY--NC-green)](LICENSE)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen)](CONTRIBUTING.md)
[![verify](https://github.com/uninet/config-density-model/actions/workflows/verify.yml/badge.svg)](https://github.com/uninet/config-density-model/actions/workflows/verify.yml)

<details>
<summary><b>English Abstract</b></summary>
<br>

The **Config Density Model (CDM)** answers one question with a single ruler: *how much configuration equivalence does a car deliver per ¥10,000 of MSRP?* It scores 30 items across 7 dimensions, applies clause-based K-factors, gates results behind hard ADAS-entry thresholds, and normalizes everything into an **R Index**. Scores are presented for humans — **weights blending subjective priors with CRITIC objective information-content weights (70/30, v3.7), 5-star ratings derived from same-price-band percentiles, information-disclosure badges, and Top-10 leaderboards per price band** — while remaining fully reproducible: `score.py --verify` recomputes the official Top-50 from item-level evidence with zero mismatches. All weights, anchors, K-clauses and evidence-grading rules are open under MIT / CC BY-SA / CC BY-NC-SA.

</details>

## 这是什么

**配置密度 = 每一万元官方指导价「买到多少配置当量」**。30 项逐项打分 → 七维加权 → 除以 P0 → K 系数修正 → 与市场基准锚（v3.8 起 0.30；v3.7 及更早 0.27）相除得到 **R 指数**。它不回答「哪台车好」，只回答「这个价格里装了多少配置」——但你不需要看懂 0.441 这种小数，我们把它翻译成人话：

- **★ 星级 + 档位词**：由**同价位百分位**映射（超值=段内前 10%）——「超过同价位 51%」就绝不会标五星，星级与百分位永远自洽（v3.6；v3.8 阈值单源化于 display-rules.yaml，❌ 门槛外不参与星级与百分位）；
- **同价位百分位**：每款车都告诉你「超过同价位 XX% 的车型」；
- **四段价位分榜**：10万以下 / 10-15万 / 15-20万 / 20万+ 各出 Top10——同价位才公平；分榜 Top10、段内密度王与首页亮点统一排除 ❌ 门槛外与 A00 参考区车型（9 个 A00 版本标 `reference_area: true`，不进榜）。

官方在线版：**密度选车 DensityPick** — https://cdm.lessgo.top/ （车系页横比全版本，版本页看 30 项参数卡、星级、百分位与证据底稿）。

### 定版总榜 · Top 5（v3.8 现行口径）

| # | 车型 | P0（万元） | 密度 | R 指数 | 星级（同价位百分位口径） |
|---|---|---|---|---|---|
| 1 | 零跑A05 405舒享 | 6.39 | 0.440 | 1.47 | ★★★★★ 超值（超同价位 93%） |
| 2 | 零跑A10 403悦享 | 6.98 | 0.416 | 1.39 | ★★★★★ 超值（超同价位 91%） |
| 3 | 秦PLUS DM-i 三代（限时） | 7.99 | 0.391 | 1.30 | ★★★★ 优秀（超同价位 85%） |
| 4 | 海狮05 DM-i 220启航 | 9.79 | 0.333 | 1.11 | ★★ 偏低（超同价位 45%） |
| 5 | 海豹06 DM-i 入门 | 9.68 | 0.317 | 1.06 | ★ 落后（超同价位 23%） |

> P0/密度/R 为 **v3.8 算法口径修复后现行值**（权重沿用 v3.7 70/30 混合；锚点 0.27→0.30 年度复核换锚）；星级列为同价位百分位口径（全库 340 款中 ✅/⚠️ 有效池 322 款批内、❌ 门槛外不参与星级，与官网版本页一致）——星级看「同价位段内相对表现」，R 保留为绝对水平参考列，两者相互独立。v3.8 变更：K 收回条款制（8 款按条款重核）、❌ 退出星级与百分位、P0 统一官方指导价（10 款修正、限时价降展示列）、价位段 0.15 万临界带缓冲、锚点年度复核 0.27→0.30。v3.7 历史口径与产物保留（[v37-compare.json](scoring/verification/v37-compare.json)、`weights/v3.7.yaml`），**跨版本分数不可直接比较**。全榜单与逐项分底稿见 [scoring/inputs/site-batch-inputs.yaml](scoring/inputs/site-batch-inputs.yaml)；v3.8 全量冻结基线见 [scoring/verification/v3.8-baseline-340.yaml](scoring/verification/v3.8-baseline-340.yaml)。四段价位 Top10 分榜见官网 `/bands/`。

## 30 秒上手（3 步）

```bash
# 0. 环境：Python ≥ 3.10，依赖仅 PyYAML
pip install -r scoring/requirements.txt

# 1. 复算 v3.8 现行全库 340 款（默认权重 v3.8，含全量对齐校验，0 失败承诺）
python scoring/engine/score.py --input scoring/inputs/site-batch-inputs.yaml --verify

# 1′. 历史版本复现：v3.5 定版总榜 50 款（挂对应历史权重表；历史 K 用 --legacy-k）
python scoring/engine/score.py --input scoring/verification/v3.5-inputs.yaml \
       --weights scoring/config/weights/v3.5.yaml --legacy-k --verify

# 1″. 锚点年度复核校验
python scoring/verification/anchor-review.py
```

```text
权重表 v3.8（维度合计 100% ✅，R 基准锚 0.3）｜星级口径 v3.6-pct-v1｜价位段口径 v3.8-buffer-v1｜输入 340 款
── 对齐校验（与报告值比对）──
  ✅ 零跑A05 405舒享（舒享） R: 计算 0.0000 容差内对齐
  …（全量 340 款 × 当量/密度/R 共 1020 项逐项对齐）
复算 340 款，对齐校验失败 0 项
```

```bash
# 2. 给一台新车打分（按 docs/guides/quickstart.md 填 30 项参数卡）
python scoring/engine/score.py --input scoring/inputs/cars.example.yaml

# 3. 从事实库一键重建静态官网（含车系页/版本页/价位段分榜/链接自检）
python scoring/generator/sitegen.py
```

## 算法架构：7 维 30 项 + 五步公式链

![五步公式链](docs/assets/formula-chain.svg)

| 维度 | S 安全 | D 驾控 | A 智驾 | C 三电 | T 座舱 | P 空间 | F 舒适 |
|---|---|---|---|---|---|---|---|
| 权重（v3.8 沿用 v3.7 混合） | 16.86% | 19.83% | 7.12% | 25.50% | 8.95% | 11.72% | 10.01% |

![七维权重](docs/assets/weights-7d.svg)

30 个计分项覆盖被动结构/AEB/电池安全（S）、悬架与簧下/底盘电控（D）、ACC+并线/NOA/泊车（A）、电池与电驱/能耗/补能（C）、芯片与交互（T）、轴距/储物/放平（P）、座椅/音响/用料（F）；权重源自**消费者调研 × 权威评测体系 × 用户画像**三源交叉（主观层），v3.7 起与 **CRITIC 客观信息量权重按 70/30 逐项混合**（客观层；v3.7 稳健性依据为 α=0.05→1.00 全程 21 点扫描，见 [docs/weighting-basis.md §v3.7](docs/weighting-basis.md)），v3.8 沿用该权重表并更新锚点为 0.30，机器可读权重表见 [scoring/config/weights/v3.8.yaml](scoring/config/weights/v3.8.yaml)（合计 100% 脚本强制验算）。注意：`sensitivity.md` 的 ±15%×1000 次实验是 **v3.5 项级口径**，不覆盖维度权重层与 v3.7 混合权重层，不能作为 v3.7/v3.8 加权层的稳健性背书。

**v3.5 五阶梯锚点**（核心硬件从「有无」细化为「代际档位」）：

| 项 | 阶梯走向（低 → 高） |
|---|---|
| D3 悬挂电控 | 机械 → FSD/CDC → 电磁 → 空悬单腔 → 双腔 → 全封闭双腔 → 磁流变（1.2~4.8） |
| C2 电压代际 | 400V → 换电对冲 → 800V 倍率子档 → 900V → 1000V（兆瓦闪充 A 级 5.0） |
| C3 电驱集成度 | 三合一 → 六/七合一 → 八至十合一 → 12-15 合一 → 16/18 合一（单调递增） |
| A2 智驾硬件 | 接入算力/激光雷达引擎：≥200TOPS 或激光 +0.2、≤128TOPS −0.2，4.8 封顶 |
| T1 座舱芯片 | 按芯片代际分档（8155 → 8295 → 8295P → D9000/第三代骁龙8 → 华为系单列） |

![硬门槛与K条款](docs/assets/gate-k-flow.svg)

配套机制：**K 系数条款化修正**（宣传兑现/质量口碑/技术代差/持有结构四类折扣，每条折扣有条款号、可查询、可申诉、可解除；v3.8 起 K 必须等于 `k-rules.yaml` 已登记条款乘积、禁止 K>1、落地下限 0.80 并显式 soft-veto、K3 仅 0/−0.05/−0.15 且绑定 K3）；**硬门槛前置过滤**（高速 ACC＋并线辅助为推荐席准入线，密度再高门槛不过不进榜；❌ 门槛外不参与百分位与星级）；**证据分级纪律**（官方实锤 > 车主口碑 > 推定 △，缺证据不赋分）。

> 完整权重表、打分锚点、K 条款、五阶梯细则见 [docs/model-spec.md](docs/model-spec.md)。

### 同价位百分位 → 星级映射表（v3.6-pct-v1；v3.8 单源化随版本记录）

星级映射源自 v3.6 起**由 R 绝对锚改为「比同价位百分位」**（v3.8 起阈值唯一真源为 `scoring/config/display-rules.yaml`，随版本记录，`bands.py` 只加载不再各自写死；只影响展示、不影响公式链）；R 指数保留为**绝对水平参考列**（v3.8 起 ÷0.30 基准锚，v3.7 及更早 ÷0.27）。❌ 门槛外不参与百分位与星级（计算池与展示池分离，展示「— 门槛外」）。修复 v3.5.1 的「超同价位 51% 拿五星、超 89% 只拿四星」价格偏置——星级与百分位永远自洽：

| 同价位百分位 | 星级 | 档位词 | 含义 |
|---|---|---|---|
| ≥ 90% | ★★★★★ | 超值 | 同价位段头部（10% 以内） |
| ≥ 75% | ★★★★ | 优秀 | 段内前 1/4 |
| ≥ 50% | ★★★ | 良好 | 段内中游偏上 |
| ≥ 25% | ★★ | 偏低 | 段内中游偏下 |
| < 25% | ★ | 落后 | 段内后 1/4 |

同一派生层还输出 `price_band`（四价位段）、信息披露度（披露义务 8 项沉默计数三档：全披露/部分披露/未披露，口径见 [docs/scoring-rules.md §3.2](docs/scoring-rules.md)）；官网由 sitegen 渲染并生成 `/bands/` 四段 Top10 分榜页。

## 成果榜

- **v3.8 现行定版总榜**：懂车帝热销榜 TOP50 扩池口径（纯电＋插混＋增程），Top5 见上表（v3.8 算法口径修复后全量重算，权重沿用 v3.7 70/30 混合）；
- **全库 340 款在售版本（83 车系）**：全部落分并复算 0 失败；有效展示池 322 款（18 款 ❌ 门槛外不参与百分位/星级）；其中宏光MINIEV/奔腾小马/QQ3 EV/缤果Pro 共 9 个 A00 版本标 `reference_area: true`（仅作参考区底账，不进分榜/段王/首页亮点，分榜有效进榜 318 款）；全量冻结基线 [v3.8-baseline-340.yaml](scoring/verification/v3.8-baseline-340.yaml)；
- **四段价位 Top10 分榜**（有效池密度王，已剔除 ❌ 门槛外与 A00 参考区）：10万以下（东风纳米01 330智趣版 · R1.50）/ 10-15万（海豹06 530舒享 · R1.08）/ 15-20万（宋Ultra EV 605领先 · R0.86）/ 20万+（小鹏P7 702 Max · R0.63），见官网 `/bands/`；
- 历史版本（v1.x~v3.7）报告 HTML 与对照产物以 **Git Tag + Release 资产**为存档口径（v3.7 对照 [v37-compare.json](scoring/verification/v37-compare.json)），口径沿革见 [CHANGELOG.md](CHANGELOG.md)。

## 数据口径

- 全部价格为 **P0 官方指导价口径**（v3.8 起结构化 `p0_basis` / `promo_price` / `promo_until`：限时/权益价仅展示列，期限早于校验日标 `promo_expired` 并告警；`p0_basis` 非 `guide` 显式告警）；P1 终端价受地区/时点影响不可复现，只作辅助参考；
- 数据时点 2026-11-10 ~ 12-05（懂车帝 2026-10 零售榜基准 + 行情核查 + 三线补采）；
- **复算承诺**：榜单上每一个数字都能用上面第 1 步命令从逐项分底稿复现，偏差超容差即算失败；跨版本口径不可直比（五阶梯等口径升级会重排历史分数）；
- 证据分级：官方实锤 > 车主口碑 > 推定 △；缺证据取中性档不赋证据档（[docs/scoring-rules.md §3](docs/scoring-rules.md)），未披露条款分类治理见 §3.2（披露义务类沉默按最低自证档保守推定，时间性缺失类维持中性——不奖励沉默、不错杀新车爬坡期）；
- **数据覆盖审计（2026-12-09，2026-12-10 发布同步审计刷新）**：全库 340 款逐款核对 30 项计分项证据存在性——有证据赋分 **70.0%**（7144/10200），覆盖率最低维度为 D 驾控底盘 54.7%（D4 NVH / D6 口碑两项实测依赖项拖累）与 C 三电 58.8%（C7 整备官方未披露为主）；需补采重点版本 51 款。逐款覆盖矩阵、K 系数核验与补采清单见 [《全库覆盖审计报告》](docs/coverage-audit-340.md)，机器可读矩阵见 [scoring/verification/coverage-340.yaml](scoring/verification/coverage-340.yaml)；发布纪律见 [docs/RELEASE-CHECKLIST.md](docs/RELEASE-CHECKLIST.md)。
- **验证层自检（2026-12-11，只诊断不改公式链；v3.8 口径澄清）**：①敏感性——**v3.5 主观权重项级** ±15% ×1000 次蒙特卡洛全流程重算，Top10 席位稳定率 99.8% / Top50 99.6% / 星级翻转率 2.71%（**不覆盖维度权重层与 v3.7 混合权重层，不作为 v3.7/v3.8 加权层背书**；v3.7 验证为 α 21 点扫描）；②共线——CRITIC 法 30×30 项间相关矩阵公开，「C/A/T 三重计分」质疑实测仅在 A 维智驾成立（维内均 ρ=+0.83）、C/T 维接近全库基线；③外部效度——懂车帝 2026-10 零售销量 × 车系密度 Spearman ρ=+0.183（n=31，段内分层 −0.20~+0.30，不显著）。全部口径、数字与诚实边界见 [docs/sensitivity.md](docs/sensitivity.md) 与 [docs/validity.md](docs/validity.md)，机器可读产物与复算脚本落 [scoring/verification/](scoring/verification/)。

## 仓库导览

<details open>
<summary><b>目录速览</b></summary>

```
scoring/
├── engine/        打分引擎 score.py（公式链全流水线 + 展示层派生 r_stars/price_band）
├── facts/         事实库 line_*.py ×5（纯事实不含分数）
├── generator/     sitegen.py 官网生成 · autofill.py 全量落分 · oneoff/ 一次性定版
├── config/        k-rules.yaml K 条款 + display-rules.yaml 展示规则（星级/段缓冲/锚点复核）+ weights/ v3.0~v3.8 权重表（v3.8 沿用 v3.7 70/30 混合，锚点 0.30）
├── inputs/        v3.5-pool-inputs / site-batch-inputs / site-trims-pending / cars.example
└── verification/  复算底稿（定版总榜 50 款 · v3.4 终榜 · v3.7 新旧对照 v37-compare.json · v3.8 全量冻结基线 v3.8-baseline-340.yaml · 锚点年度复核脚本）+ 验证层（CRITIC 共线 / MC 权重扰动 / 外部效度脚本与产物）
docs/              方法论宪法 8 篇 + guides/ 4 篇 + RELEASE-CHECKLIST 发布清单 + sensitivity/validity 验证层披露 + assets/（图表）
data/              evidence/ 50 份底稿 + screenshots/ + reference/ + sales-ranking/ + market/
reports/           v3.4/ v3.5/ 版本导读（报告 HTML 原件见 Tag / Release）
archive/           历史口径沿革（v1.x~v3.3 · Tag / Release 溯源索引）
```

</details>

## FAQ

**1. 为什么燃油车不在打分范围？**
模型的配置代际锚点（800V / 智驾硬件 / 座舱芯片）以新能源为前提，燃油车不在同一口径内，硬拉对比会破坏锚点公允性。

**2. P0 和 P1 有什么区别？为什么主分母只用 P0？**
P0=官方指导价（限时价带时效戳），P1=终端入手价。P1 受地区/时点/谈判影响不可复现，只作辅助参考——三重检验（时点戳/地区范围/可复制性）不过关不入主榜。

**3. 为什么跨版本榜单不能直接对比？**
五阶梯等口径升级会重排历史分数，每个版本的榜单只在该版本口径内有效（各版「口径变化」见 [CHANGELOG.md](CHANGELOG.md)）。

**4. 我对某车的分数不服怎么办？**
走打分申诉：写明 K 条款号（K1a/K1b/K2a/K2b/K2c/K3/K4a/K4b）＋附证据，用 [Issue 模板](.github/ISSUE_TEMPLATE/score-appeal.md)提交；宣传兑现可解除折扣、密度上调，全程留痕。

**5. △ 是什么意思？影响可信度吗？**
△=推定/待核实项，一律按保守档赋分；缺证据只取中性档、不赋证据档（[docs/scoring-rules.md §3](docs/scoring-rules.md)）。v3.6 起「未披露」分类治理：电压/芯片/NOA 等 8 项客观参数官网必载（披露义务类），沉默按最低自证档保守推定——**沉默不再比诚实披露低配得分更高**；新车爬坡期的实测/口碑缺失属时间性缺失，维持中性不算缺陷。

**6. 为什么我的车配置更高却排名靠后？**
密度是「每万元」口径，且高速 ACC＋并线是推荐席硬门槛——门槛不过，密度再高也只进参考区、不进榜。

**7. 权重是怎么来的？会不会拍脑袋？**
三源交叉（消费者调研 × 权威评测体系 × 用户画像），v3.7 起与 CRITIC 客观权重 70/30 混合（v3.8 沿用）；调权必须附敏感性自检；权重表合计 100% 由脚本强制验算（[scoring/config/weights/v3.8.yaml](scoring/config/weights/v3.8.yaml)）。**敏感性自检（2026-12-11）**：30 项项权重 ±15% 均匀扰动 ×1000 次全流程重算——Top10 席位稳定率 **99.8%**、Top50 **99.6%**、星级翻转率仅 **2.71%**、Top1 保持率 100%（seed 固定可复算）——注意该实验基于 **v3.5 主观权重项级口径**，维度权重固定、不覆盖 v3.7 混合权重层与 v3.8 口径修复，**不作为 v3.7/v3.8 加权层稳健性背书**；v3.7 验证为 α 21 点扫描，v3.8 回归以全量冻结基线为准；同页附 CRITIC 共线诊断（「C/A/T 三重计分」仅在 A 维智驾成立、维内均 ρ=+0.83）——见 [docs/sensitivity.md](docs/sensitivity.md)。

**8. 星级和百分位是拍脑袋的吗？**
星级映射源＝同价位百分位（≥90% 五星 / ≥75% 四星 / ≥50% 三星 / ≥25% 两星 / <25% 一星），阈值唯一真源 `scoring/config/display-rules.yaml`（`rule_version: v3.6-pct-v1`，随版本记录，分布记录见 [docs/r-index.md](docs/r-index.md)）；❌ 门槛外不参与百分位与星级（计算池与展示池分离，展示「— 门槛外」）；百分位由同价位段有效池真实排名计算——均为展示层派生，不改变任何公式链与复算结果。

**9. 可以商用吗？**
分层许可：`scoring/` 代码 MIT、文档 CC BY-SA 4.0、数据底稿 CC BY-NC-SA 4.0——商用前请看 [LICENSES/](LICENSES/) 细则。

**10. 评分能预测销量吗？**
不能，也从未如此主张。外部效度检验（懂车帝 2026-10 零售销量 × 车系聚合密度，n=31 车系）：总体 Spearman ρ=+0.183（p=0.33）不显著，按价位段分层后 ρ 在 −0.20~+0.30——**弱正相关方向、无统计显著性**，结论是「未观察到评分与市场现实背离」，而非「评分可预测销量」；全部口径与诚实边界声明见 [docs/validity.md](docs/validity.md)。

## 贡献

欢迎数据纠错、打分申诉、新车入池提案与口径讨论 → [CONTRIBUTING.md](CONTRIBUTING.md)；安全漏洞请勿公开提 Issue → [SECURITY.md](SECURITY.md)。

## 方法论声明

- 本项目为**个人研究性质的开源评价模型**，**不构成任何购车建议或投资建议**；
- 密度只衡量「买到什么」，不代表整车质量、可靠性与综合产品力；
- 数据存在时点滞后，实际配置与价格请以官方渠道实时信息为准；
- 第三方数据（懂车帝、汽车之家等）仅作研究性引用，来源与时点见各底稿文件头；文中品牌与车型名称商标权归各自所有者所有。

## 许可

分层许可——`scoring/` 代码 **MIT**；`docs/` `reports/` `archive/` 文档 **CC BY-SA 4.0**；`data/` 证据底稿 **CC BY-NC-SA 4.0**。速查见 [LICENSE](LICENSE)，细则见 [LICENSES/](LICENSES/)。
