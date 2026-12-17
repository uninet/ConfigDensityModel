# scoring/ · 计算工具（分层结构）

> 报告中「权重合计 100% 经脚本验算」的脚本本体。本目录为开源版相对原素材的最大增量。
> 自目录重组起按「**数据与代码分离**」原则分层：引擎归引擎、数据归数据，语义与公式链零变化。

## 分层导览

| 层 | 目录 | 内容 |
|---|---|---|
| ① 引擎 | `engine/` | `score.py` 打分主脚本：项分→维度分→当量→密度→R 全流水线（`--json` 可导出机器可读结果） |
| ② 事实库 | `facts/` | `line_*.py` ×5：三线参数卡结构化转录 + 池内映射，**纯事实不含分数** |
| ③ 生成器 | `generator/` | `sitegen.py` 静态官网生成、`autofill.py` 全量落分引擎；`oneoff/` 收纳一次性定版脚本 |
| ④ 规则配置 | `config/` | `k-rules.yaml` K 条款机器可读化 + `display-rules.yaml` 展示层唯一真源（星级阈值/价位段缓冲/锚点复核）+ `weights/` 各版本机器可读权重表 |
| ⑤ 批次输入 | `inputs/` | 全量池输入、官网版本库打分输入、待补版本登记表、单车示例 |
| ⑥ 复算底稿与验证层 | `verification/` | 定版总榜真实输入（含 expected）、历史终榜输入、v3.8 全量 340 冻结基线、新旧分数对比数据 + 验证层（CRITIC 共线 / MC 权重扰动 / 外部效度 / 锚点年度复核） |

## 文件清单（全量登记）

> 覆盖本目录全部 52 个文件（README 本体除外；2026-12-17 v3.8 算法口径修复与 P0 一致性修复后计数）。`v3.5-inputs.yaml` 已改名 `inputs/v3.5-pool-inputs.yaml`，消除与 `verification/v3.5-inputs.yaml` 的同名歧义（前者=v3.5 定版池输入 266 条，后者=定版总榜 50 款复算底稿）。

| 文件 | 说明 |
|---|---|
| `engine/score.py` | 打分主脚本：项分→维度分→当量→密度→R 全流水线（`--json` 可导出机器可读结果） |
| `engine/derivation.py` | 五步公式链唯一实现（含 K 条款制/价格结构化/价位段缓冲派生） |
| `engine/bands.py` | 价位段、同价位百分位与星级映射（阈值唯一真源 display-rules.yaml；❌ 不参与） |
| `engine/k_rules.py` | K 条款强制校验（已登记乘积、禁止 K>1、下限 0.80 soft-veto、K3 限档绑定） |
| `engine/prices.py` | 价格口径校验（P0 官方指导价、限时价展示列、期限/非 guide 告警） |
| `tests/` | unittest 回归测试（K 条款/价格/段缓冲/❌ 排除/进榜资格/首页亮点/340 冻结基线/站点一致性） |
| `generator/sitegen.py` | 静态官网生成器：批量多版本落分 → `site/` 首页/车系页/版本页 + CNAME |
| `generator/autofill.py` | 官网全量落分引擎：事实库（facts/line_*.py）→ 按 docs/model-spec 锚点规则逐版落 30 项分 + 证据级 → `inputs/site-batch-inputs.yaml`（`--line A/B/ALL` 分批） |
| `generator/oneoff/v35_final.py` | v3.5 定版收官脚本（一次性留档）：池内 50 款新阶梯重估 → `inputs/v3.5-pool-inputs.yaml` + `verification/` 两件 |
| `generator/oneoff/audit-coverage-340.py` | 全库覆盖审计脚本（一次性留档）：《全库覆盖审计报告》（`docs/coverage-audit-340.md`）与 `verification/coverage-340.yaml` 的生成源；扩库/补采落库后重跑即刷新矩阵 |
| `facts/line_a.py` | 事实库 · A 线基座（20万+ 档 12 车系 + Lafa5；SERIES/ADAS/COMFORT 定义处） |
| `facts/line_b.py` | 事实库 · B 线（15-20 万档 6 车系） |
| `facts/line_c1.py` | 事实库 · C 线-1（10-15 万档 11 车系） |
| `facts/line_c2.py` | 事实库 · C 线-2（10-15 万档 17 车系 + A00 参考区底账 + 池内标注） |
| `facts/pool_map.py` | 事实库 · 池内 50 款映射表（v3.4 池行 → 车系事实库键 + 版本级覆盖） |
| `inputs/v3.5-pool-inputs.yaml` | v3.5 定版池打分输入（266 条，含门槛外参考行；原 `v3.5-inputs.yaml` 改名消歧） |
| `inputs/site-batch-inputs.yaml` | 官网版本库打分输入（autofill --line ALL 产物，340 条逐项分 + 证据级 + P0 + 时间戳；D线 2026-12-09 并库后口径，sitegen 默认输入） |
| `inputs/site-trims-pending.yaml` | 官网待补版本登记表（在售未入池版本 → 自动生成占位页） |
| `inputs/cars.example.yaml` | 打分输入示例：单车 30 项参数卡 |
| `config/weights/v3.0~v3.8.yaml` | 各版本机器可读权重表（**v3.8 现行主用**：权重沿用 v3.7 70/30 混合，锚点 0.30；v3.7 定版锚 0.27 保留；历史版仅供复现） |
| `config/display-rules.yaml` | 展示层派生唯一真源：星级阈值（v3.6-pct-v1）、价位段临界带缓冲（v3.8-buffer-v1）、价格结构枚举与锚点年度复核元数据 |
| `config/k-rules.yaml` | K 系数条款机器可读化（8 款在用条款均登记来源；engine 强制条款乘积、禁止 K>1、下限 0.80 soft-veto、K3 限档绑定） |
| `requirements.txt` | 依赖清单（仅 PyYAML，零重依赖） |
| `verification/v3.5-inputs.yaml` | v3.5 定版总榜 50 款真实输入（含 expected 值） |
| `verification/v3.8-baseline-340.yaml` | v3.8 全量 340 款冻结基线（K/价格结构/密度/R/价位段/百分位/星级，回归校验用） |
| `verification/anchor-review.py` | 锚点年度复核校验脚本（8-12 万中位密度、365 天时效、漂移声明与 effective_anchor 一致性） |
| `verification/v3.4-top50-inputs.yaml` | v3.4 终榜 50 款真实输入（历史复现） |
| `verification/v3.5-compare.json` | v3.4 → v3.5 新旧分数对比数据（升降位/分数变化，报告页生成用） |
| `verification/coverage-340.yaml` | 全库 340 款覆盖审计矩阵（2026-12-09 快照：权重表/K 系数/门槛核验 + 30 项逐项证据存在性 + 逐款 7 维覆盖与补采清单） |
| `verification/critic-collinearity.py` | CRITIC 共线诊断脚本（P0-1）：337 款 × 30 项相关矩阵 + 客观权重参考，只披露不改编排（产物 critic-collinearity.json） |
| `verification/monte-carlo-weights.py` | 蒙特卡洛权重扰动脚本（P0-2）：项权重 ±15% ×1000 次全流程重算（seed=20261211），Top10/Top50 稳定率与星级翻转率（产物 mc-weights.json） |
| `verification/external-validity.py` | 外部效度脚本（P0-3）：车系密度 × 懂车帝 2026-10 销量 Spearman 分层检验（产物 validity.json） |
| `verification/critic-collinearity.json` | 30×30 项间相关矩阵 + CRITIC 权重参考 + 冗余度排名（机器可读） |
| `verification/mc-weights.json` | 340 款逐款 MC 产物：base_rank / R 95% 区间 / p_top10 / p_top50 / 翻转概率（基线与 score.py 逐款对齐 0 偏差） |
| `verification/validity.json` | 31 车系匹配明细 + 总体/分层 Spearman 结果 + 边界声明（机器可读） |

## 用法（在仓库根目录执行）

```bash
pip install -r scoring/requirements.txt

# 单车打分
python scoring/engine/score.py --input scoring/inputs/cars.example.yaml

# v3.8 现行复算（全库 340 款含全量 expected 对齐校验，0 失败承诺）
python scoring/engine/score.py --input scoring/inputs/site-batch-inputs.yaml --verify   # v3.8 现行全库 340 款（默认 v3.8 权重/锚 0.30）
python scoring/engine/score.py --input scoring/verification/v3.5-inputs.yaml --weights scoring/config/weights/v3.5.yaml --legacy-k --verify   # v3.5 定版 50 款历史复现（历史 K 口径）
python scoring/verification/anchor-review.py   # 锚点年度复核与漂移声明校验

# 打分结果导出 JSON（供下游管线使用）
python scoring/engine/score.py --input scoring/verification/v3.4-top50-inputs.yaml --json out.json

# 生成/更新静态官网（批量多版本打分 → site/，含车系占位页）
python scoring/generator/sitegen.py

# 历史口径复现（如 v3.1）
python scoring/engine/score.py --input my.yaml --weights scoring/config/weights/v3.1.yaml
```

### 官网生成（generator/sitegen.py）

- **批量多版本**：同一车系多版本写进同一输入 YAML 即并行落分，自动归组到 `/series/<车系>/` 页；
- **URL 约定**：`/series/lafa5/`、`/trim/lafa5-515max/`；车系 slug 需在 `sitegen.py` 的 `SERIES` 表登记；
- **版本页内容**：七维分条 + 当量/密度/R 卡 + 30 项参数卡（有 `items` 即点亮，否则渲染「待补△」占位）+ 报告备注优｜劣分段 + K 条款卡 + 复算对齐表 + 证据引用；
- **占位机制**：`inputs/site-trims-pending.yaml` 登记在售未打分版本 → 生成 `/trim/<slug>/` 占位页并在车系页挂 ⏳；补齐后迁入打分输入 YAML 重跑即自动转正；
- **自检**：生成后自动校验站内链接完整性（断裂即退出码 1），`--check-only` 可单独执行。

## 复算声明与对齐结果

- **同源验证**：`verification/v3.5-inputs.yaml` 的 30 项逐项分、当量、密度、R 取自 v3.5 定版总榜 50 款底稿（新阶梯＋新权重全量重估口径）；
- **对齐结果**：50 款全量复算，当量 / 密度 / R 与底稿 expected 值偏差均在容差内（密度 ≤ 0.001、R ≤ 0.01），**0 失败**；全库 340 款复算同样 0 失败（D 线 2026 新车补充批并库后）；
- 公式链：`当量 = Σ(维度分×维度权重)÷100` → `密度 = 当量÷P0×K总` → `R = 密度÷0.30`（v3.8 年度复核新锚；v3.7 及更早 ÷0.27），与 [docs/model-spec.md](../docs/model-spec.md) 完全一致；
- K 总来自已登记条款乘积（如 MG4 K1b×0.95），8 款在用条款与来源见 [config/k-rules.yaml](config/k-rules.yaml)；K 强制条款制、禁止 K>1、下限 0.80 soft-veto、K3 限档绑定；
- **覆盖审计**（2026-12-09 初审，2026-12-10 发布同步审计刷新）：全库 340 款逐款核对权重落位与 30 项证据存在性（有证据 70.0%、缺证据→中性 29.1%、冻结无逐项 0.9%），两处 v3.4 遗留 K>1.0（B10/H10）已于 v3.6 撤销清零（p0 指导价口径重落，榜单值不变）——详见 [《全库覆盖审计报告》](../docs/coverage-audit-340.md) 与 `verification/coverage-340.yaml`。

### 口径速查（计数统一，2026-12-07 按数据实数核对）

| 数字 | 口径 | 出处 |
|---|---|---|
| **340 款** | v3.8 现行全库（340/340 带 expected 对齐校验 + 冻结基线；badge「复算 340 款 0 失败」即此口径） | `inputs/site-batch-inputs.yaml`、`verification/v3.8-baseline-340.yaml` |
| **50 款** | v3.5 定版总榜（全部带 expected 对齐校验；历史复算） | `verification/v3.5-inputs.yaml` |
| 340 页 + 13 页 | 官网车型详情页数 + 待补占位页数（sitegen 产物口径） | site/ 与 CHANGELOG |
| **9 款（4 车系）** | A00 参考区版本（`reference_area: true`，宏光MINIEV / 奔腾小马 / QQ3 EV / 缤果Pro；不进分榜 Top10、段王与首页亮点） | `inputs/site-batch-inputs.yaml` |
| **70.0%** | 全库 30 项证据覆盖率（2026-12-10 刷新：有证据 A/B 计分格 7144/10200；最低维 D 54.7%、C 58.8%；需补采 51 款） | `verification/coverage-340.yaml`（报告见 [docs/coverage-audit-340.md](../docs/coverage-audit-340.md)） |

> 注意：`- name:` 文本行数 ≠ cars 记录数（340）——差额为 pending/参考区条目，请以 YAML 解析计数为准。

## 设计约定

- **零重依赖**：仅 PyYAML；
- **分层兼容垫片**：`generator/` 三个脚本头部通过 `sys.path` 注入 `facts/` 与 `engine/`（标准库 pathlib 实现），使 `import line_a`、`from score import …` 等导入语句与直接脚本调用方式保持不变——垫片勿删；
- 权重表加载时强制校验「合计 100%」；
- 输入支持 `items`（30 项逐项分）或 `dims`（七维分）两种粒度，互斥；A00 参考区版本标 `reference_area: true`，分榜 Top10 / 段内密度王 / 首页亮点生成前统一按 `rank_eligible()` 剔除 ❌ 门槛外与参考区车型；
- `expected` 字段用于对齐校验，`--verify` 模式任一超容差即退出码 1（可接入 CI）；
- `oneoff/` 内为一次性定版脚本（如 v35_final.py），硬编码定版时点路径，仅供沿革复现，不随常规迭代维护。
