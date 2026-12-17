# docs/ · 方法论宪法导航

> 本目录是模型的「法律文本」：打分、申诉、权重调整的最终依据。任何 docs 与引擎行为不一致，以 docs 为准并提 Issue 对齐（历史勘误先例见 [CHANGELOG](../CHANGELOG.md)）。

## 核心方法论（8 篇）+ 验证层披露（2 篇）

| 文档 | 内容 | 一句话 |
|---|---|---|
| [model-spec.md](model-spec.md) | 模型总规格 | 7 维 30 项 + 五步公式链 + 五阶梯锚点，一切口径的母法 |
| [scoring-rules.md](scoring-rules.md) | 打分规则 | 锚点制、证据分级 A-B-C、△ 推定规则、缺证据取中性档、未披露分类治理（§3.2）|
| [k-coefficients.md](k-coefficients.md) | K 系数 | 四类折扣条款表（宣传兑现/质量口碑/技术代差/持有结构），可申诉可解除 |
| [gate-and-veto.md](gate-and-veto.md) | 硬门槛 | 推荐席准入线（高速 ACC＋并线辅助）与否决规则 |
| [weighting-basis.md](weighting-basis.md) | 权重依据 | 三源交叉（消费者调研 × 权威评测 × 用户画像）+ 敏感性自检 |
| [r-index.md](r-index.md) | R 指数 | 基准锚（v3.8 起 0.30；v3.7 及更早 0.27）、年度复核与漂移声明、星级百分位口径 |
| [price-denominators.md](price-denominators.md) | 价格口径 | P0 官方指导价 / P1 辅助列、结构化 p0_basis / promo_until 期限校验 |
| [limitations.md](limitations.md) | 边界声明 | 模型不适用的场景与已知局限 |
| [sensitivity.md](sensitivity.md) | **敏感性自检与共线诊断** | **v3.5 主观权重项级** ±15%×1000 次 Top10 稳定率 99.8%（不覆盖维度层与 v3.7 混合层，不作为 v3.7/v3.8 背书）+ CRITIC 共线实测（A 维智驾才是真共线簇），只披露不改公式 |
| [validity.md](validity.md) | **外部效度检验** | 密度 × 月度销量 Spearman ρ=+0.183（n=31，不显著）+ 诚实边界声明——密度分不是销量预测器 |

## 实操指南（guides/ 4 篇）

| 指南 | 用途 |
|---|---|
| [quickstart.md](guides/quickstart.md) | 新车打分走查清单（30 项参数卡怎么填） |
| [data-sourcing.md](guides/data-sourcing.md) | 数据采集与来源规范 |
| [evidence-grading.md](guides/evidence-grading.md) | 证据分级实操案例（含多源冲突处理） |
| [profile-templates.md](guides/profile-templates.md) | 画像模板 |

## 发布流程（1 篇）

| 文档 | 用途 |
|---|---|
| [RELEASE-CHECKLIST.md](RELEASE-CHECKLIST.md) | **每次 git push 前必须逐项核对**：README ↔ 官网 ↔ 仓库三一致（版本标识 / 计数口径 / 星级锚点与披露度标签 / 数据时点 / 验证三件套 / 提交纪律） |

## 配套资产

- [assets/](assets/)：README 引用的 SVG 图表（仓库架构 / 五步公式链 / 七维权重 / 门槛×K 流程），随仓库直接维护；
- 机器可读规则本体在 [scoring/config/](../scoring/config/)（权重表 + K 条款 + display-rules.yaml 展示层单源）；文档与引擎锚点一致性由复算对齐（`score.py --verify`）与锚点年度复核（`anchor-review.py`）守门；v3.8 全量冻结基线见 [scoring/verification/v3.8-baseline-340.yaml](../scoring/verification/v3.8-baseline-340.yaml)。
