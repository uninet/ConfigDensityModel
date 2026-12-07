# 配置密度模型（Config Density Model）

> 用一把「每万元买到多少配置当量」的尺子，横评在售车型——口径公开、证据可查、可申诉、可复算。

[![Release](https://img.shields.io/badge/release-v3.5-blue)](CHANGELOG.md)
[![复算](https://img.shields.io/badge/%E5%A4%8D%E7%AE%97-266%E6%AC%BE%200%E5%A4%B1%E8%B4%A5-success)](scoring/verification/v3.5-inputs.yaml)
[![License](https://img.shields.io/badge/license-MIT%20%2B%20CC%20BY%20%2B%20CC%20BY--NC-green)](LICENSE)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen)](CONTRIBUTING.md)

## 这是什么

**配置密度 = 每一万元官方指导价「买到多少配置当量」**，再经 K 系数条款化修正后与市场基准锚（0.27）对比得出 R 指数。它不回答「哪台车好」，只回答「这台车的价格里装了多少配置」。

- 官方在线版：**密度选车 DensityPick** — [hhttps://cdm.lessgo.top/](https://cdm.lessgo.top/)（车系页横比全版本，车型页看 30 项参数卡与证据底稿）；
- 官网由 `scoring/generator/sitegen.py` 从事实库一键重建，本仓库不含生成产物（见[快速开始](#快速开始)）。

## 模型架构：7 维 30 项 + 五步公式链

```
逐项打分(0-5锚点) → 维度分 → 配置当量 → ÷ 官方指导价 P0 → × K系数 → 修正后密度 → R指数(÷0.27基准锚)
```

| 维度 | S 安全 | D 驾控 | A 智驾 | C 三电 | T 座舱 | P 空间 | F 舒适 |
|---|---|---|---|---|---|---|---|
| 权重 | 19% | 21% | 6% | 27% | 7% | 11% | 9% |

30 个计分项覆盖被动结构/AEB/电池安全（S）、悬架与簧下/底盘电控（D）、ACC+并线/NOA/泊车（A）、电池与电驱/能耗/补能（C）、芯片与交互（T）、轴距/储物/放平（P）、座椅/音响/用料（F）；权重源自**消费者调研 × 权威评测体系 × 用户画像**三源交叉，机器可读权重表见 [scoring/config/weights/v3.5.yaml](scoring/config/weights/v3.5.yaml)（合计 100% 脚本强制验算）。

**v3.5 五阶梯锚点**（核心硬件从「有无」细化为「代际档位」）：

| 项 | 阶梯走向（低 → 高） |
|---|---|
| D3 悬挂电控 | 机械 → FSD/CDC → 电磁 → 空悬单腔 → 双腔 → 全封闭双腔 → 磁流变（1.2~4.8） |
| C2 电压代际 | 400V → 换电对冲 → 800V 倍率子档 → 900V → 1000V（兆瓦闪充 A 级 5.0） |
| C3 电驱集成度 | 三合一 → 六/七合一 → 八至十合一 → 12-15 合一 → 16/18 合一（单调递增） |
| A2 智驾硬件 | 接入算力/激光雷达引擎：≥200TOPS 或激光 +0.2、≤128TOPS −0.2，4.8 封顶 |
| T1 座舱芯片 | 按芯片代际分档（8155 → 8295 → 8295P → D9000/第三代骁龙8 → 华为系单列） |

配套机制：**K 系数条款化修正**（宣传兑现/质量口碑/技术代差/持有结构四类折扣，每条折扣有条款号、可查询、可申诉、可解除）；**硬门槛前置过滤**（高速 ACC＋并线辅助为推荐席准入线，密度再高门槛不过不进榜）；**证据分级纪律**（官方实锤 > 车主口碑 > 推定 △，缺证据不赋分）。

> 完整权重表、打分锚点、K 条款、五阶梯细则见 [docs/model-spec.md](docs/model-spec.md)。

## 快速开始

```bash
# 1. 安装依赖（仅 PyYAML，零重依赖）
pip install -r scoring/requirements.txt

# 2. 复算 v3.5 定版总榜 50 款（含 expected 对齐校验，0 失败承诺）
python scoring/engine/score.py --input scoring/verification/v3.5-inputs.yaml --weights scoring/config/weights/v3.5.yaml --verify

# 3. 给一台新车打分（按 docs/guides/quickstart.md 走查清单填 30 项参数卡）
python scoring/engine/score.py --input scoring/inputs/cars.example.yaml

# 4. 从事实库重建静态官网（输出 site/，含车系页/版本页/占位页与链接自检）
python scoring/generator/sitegen.py
```

历史口径复现：`python scoring/engine/score.py --input <yaml> --weights scoring/config/weights/v3.1.yaml`。

## 数据口径与版本

- **现行版本 v3.5（2026-12-05 定版）**：五阶梯落地 + 权重维内微调（C2 3.5 / C6 3.5 / D3 3.0 / D4 2.0，合计 100% 守恒）+ 全库 266 款复算 **0 失败**；
- **v3.5 定版前三**：零跑A05 405舒享（密度 0.441 / R 1.64）、零跑A10 403悦享（0.417）、秦PLUS DM-i 三代（0.394）；位次跃升最大：深蓝L06 560Max（14→6，磁流变档生效）；深蓝S07 600智行 P0=15.59 正式生效；
- 全部价格为 **P0 官方指导价口径**（限时价带时效戳，过期自动转清库行阅读）；数据时点 2026-11-10 ~ 12-05（懂车帝 2026-10 零售榜基准 + 行情核查 + 三线补采）；
- **复算承诺**：榜单上每一个数字都能用上面第 2 条命令从逐项分底稿复现，偏差超容差即算失败；跨版本口径不可直比；
- 历史版本（v1.x~v3.4）报告 HTML 以 **Git Tag + Release 资产**为存档口径，口径沿革见 [CHANGELOG.md](CHANGELOG.md)。

## 数据目录

```
docs/     方法论宪法：模型规格 / 打分规则 / K系数 / 硬门槛 / 价格口径 / R指数 / 实操指南
scoring/  计算工具：engine/ 打分引擎 + facts/ 事实库 + generator/ 生成器 + config/ 权重与 K 条款 + inputs/ 批次输入 + verification/ 复算底稿
data/     事实库：车型统一口径证据（YAML）+ 证据截图 + 权重依据调研 + 销量榜底稿
reports/  版本导读与方法论文档（报告 HTML 原件见 Tag / Release）
archive/  历史口径沿革（v3.1 说明原件、案例索引；原始 HTML 存 Git 历史）
```

## 方法论声明

- 本项目为**个人研究性质的开源评价模型**，**不构成任何购车建议或投资建议**；
- 密度只衡量「买到什么」，不代表整车质量、可靠性与综合产品力；
- 数据存在时点滞后，实际配置与价格请以官方渠道实时信息为准；
- 第三方数据（懂车帝、汽车之家等）仅作研究性引用，来源与时点见各底稿文件头；文中品牌与车型名称商标权归各自所有者所有。

## 许可

分层许可——`scoring/` 代码 **MIT**；`docs/` `reports/` `archive/` 文档 **CC BY-SA 4.0**；`data/` 证据底稿 **CC BY-NC-SA 4.0**。速查见 [LICENSE](LICENSE)，细则见 [LICENSES/](LICENSES/)。

## 参与贡献

欢迎数据纠错、打分申诉、新车入池提案与口径讨论 → [CONTRIBUTING.md](CONTRIBUTING.md)；安全漏洞请勿公开提 Issue → [SECURITY.md](SECURITY.md)。
