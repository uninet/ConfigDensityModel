# scoring/ · 计算工具（分层结构）

> 报告中「权重合计 100% 经脚本验算」的脚本本体。本目录为开源版相对原素材的最大增量。
> 自目录重组起按「**数据与代码分离**」原则分层：引擎归引擎、数据归数据，语义与公式链零变化。

## 分层导览

| 层 | 目录 | 内容 |
|---|---|---|
| ① 引擎 | `engine/` | `score.py` 打分主脚本：项分→维度分→当量→密度→R 全流水线（`--json` 可导出机器可读结果） |
| ② 事实库 | `facts/` | `line_*.py` ×5：三线参数卡结构化转录 + 池内映射，**纯事实不含分数** |
| ③ 生成器 | `generator/` | `sitegen.py` 静态官网生成、`autofill.py` 全量落分引擎；`oneoff/` 收纳一次性定版脚本 |
| ④ 规则配置 | `config/` | `k-rules.yaml` K 条款机器可读化 + `weights/` 各版本机器可读权重表 |
| ⑤ 批次输入 | `inputs/` | 全量池输入、官网版本库打分输入、待补版本登记表、单车示例 |
| ⑥ 复算底稿与验证层 | `verification/` | 定版总榜真实输入（含 expected）、历史终榜输入、新旧分数对比数据 + 验证层三件套（CRITIC 共线 / MC 权重扰动 / 外部效度） |
| ⑦ 发布流水线 | `release/` | `publish.py` 一次运行产出版本化结果 JSON + 发布清单（manifest）到 `releases/<release_id>/`（只读归档）；`release.yaml` 发布绑定配置 |
| ⑧ 局部基准 | `baseline/` | `local_baseline_v1.py` 局部基准 v1 参考实现（独立版本号 `local-baseline-v1`，CDM 核心不吸收）；只吃「P0 + 修正后密度」两列，由发布流水线调用并写入发布产物 |

## 文件清单（全量登记）

> 覆盖本目录全部 tracked 文件（README 本体除外；2026-12-09 覆盖审计新增 2 件、2026-12-11 验证层新增 6 件、2026-12-16 发布流水线新增 3 件）。`v3.5-inputs.yaml` 已改名 `inputs/v3.5-pool-inputs.yaml`，消除与 `verification/v3.5-inputs.yaml` 的同名歧义（前者=v3.5 定版池输入 266 条，后者=定版总榜 50 款复算底稿）。

| 文件 | 说明 |
|---|---|
| `engine/score.py` | 打分主脚本：项分→维度分→当量→密度→R 全流水线（`--json` 可导出机器可读结果） |
| `generator/sitegen.py` | 静态官网生成器：批量多版本落分 → `site/` 首页/车系页/版本页 + CNAME |
| `generator/autofill.py` | 官网全量落分引擎：事实库（facts/line_*.py）→ 按 docs/model-spec 锚点规则逐版落 30 项分 + 证据级 → 历史 340 款批口径落分工具（不参与生产发布；运行必须显式传 `--legacy-output <PATH>`，默认拒绝写回生产/归档路径；`--line A/B/ALL` 分批） |
| `generator/oneoff/v35_final.py` | v3.5 定版收官脚本（一次性留档）：池内 50 款新阶梯重估 → `inputs/v3.5-pool-inputs.yaml` + `verification/` 两件 |
| `generator/oneoff/audit-coverage-340.py` | 全库覆盖审计脚本（一次性留档）：《全库覆盖审计报告》（`docs/coverage-audit-340.md`）与 `verification/coverage-340.yaml` 的生成源；扩库/补采落库后重跑即刷新矩阵 |
| `facts/line_a.py` | 事实库 · A 线基座（20万+ 档 12 车系 + Lafa5；SERIES/ADAS/COMFORT 定义处） |
| `facts/line_b.py` | 事实库 · B 线（15-20 万档 6 车系） |
| `facts/line_c1.py` | 事实库 · C 线-1（10-15 万档 11 车系） |
| `facts/line_c2.py` | 事实库 · C 线-2（10-15 万档 17 车系 + A00 参考区底账 + 池内标注） |
| `facts/pool_map.py` | 事实库 · 池内 50 款映射表（v3.4 池行 → 车系事实库键 + 版本级覆盖） |
| `inputs/v3.5-pool-inputs.yaml` | v3.5 定版池打分输入（266 条，含门槛外参考行；原 `v3.5-inputs.yaml` 改名消歧） |
| `inputs/production-353.yaml` | **现行生产快照**（353 款 / 84 车系：340 款快照 + 13 款待补补评分，逐项明细 337 款 + 维度分 3 款 + 待补 13 款；按官网全榜名次顺序；发布流水线与 sitegen 默认输入） |
| `archive/v3.7-340/site-batch-inputs.yaml` | 旧 340 款 / 83 车系 / 四段价位快照（**只读归档，不参与生产计算**；字节与归档前一致，见 `archive/v3.7-340/legacy-manifest.json`） |
| `release/publish.py` | 发布流水线：一次运行产出版本化发布产物（results.json / snapshot.yaml / weights.yaml / k-rules.yaml）与 manifest.json 到 `releases/<release_id>/`；强制绑定版本/commit/哈希/计数/逐车 k 生效值表；结果 JSON 含全榜名次 `rank`（未舍入 R 降序、R 相等按 id）、五档价位 `price_band_id/price_band`、R 档 `r_band_id/r_band`（替代旧五星 stars/tier）、局部典型密度与比同价位；主排序 `primary_sort=vs_same_price`，`pct/band_n` 为纯展示；**数值字段保存未舍入原值**；生产发布前自动跑 golden 全量对账门禁（失败阻断发布、不留产物）；`--verify` 重算全字段校验；`--golden` 可指定夹具；只读归档、拒绝覆盖 |
| `release/reconcile.py` | golden 全量对账入口（发布前 CI 硬门槛）：读取发布目录或 results.json，与官网 353 款 golden 逐车比对纸面密度/修正后密度/局部典型密度/比同价位/R/当量（容差 min(1e-6, 显示精度)=1e-6）及名次/价位档/R 档/门槛标注（精确）；目录模式校验 results.json 哈希与 manifest 一致；通过退出码 0，任一不一致逐条报字段与车型、退出码 1 |
| `release/release.yaml` | 发布绑定配置：release_id / baseline_version / data_snapshot_version / price_check_date（缺任一则发布失败） |
| `inputs/site-trims-pending.yaml` | 官网待补版本登记表（在售未入池版本 → 自动生成占位页） |
| `inputs/cars.example.yaml` | 打分输入示例：单车 30 项参数卡 |
| `config/weights/v3.0~v3.7.yaml` | 各版本机器可读权重表（**v3.7 定版主用**：主观 × CRITIC 70/30 逐项混合，头注含构造公式与 α 定案依据；历史版仅供复现） |
| `config/k-rules.yaml` | K 系数条款机器可读化（在用条款与挂账项分列） |
| `requirements.txt` | 依赖清单（仅 PyYAML，零重依赖） |
| `verification/v3.5-inputs.yaml` | v3.5 定版总榜 50 款真实输入（含 expected 值） |
| `verification/v3.4-top50-inputs.yaml` | v3.4 终榜 50 款真实输入（历史复现） |
| `verification/v3.5-compare.json` | v3.4 → v3.5 新旧分数对比数据（升降位/分数变化，报告页生成用） |
| `verification/coverage-340.yaml` | 全库 340 款覆盖审计矩阵（2026-12-09 快照：权重表/K 系数/门槛核验 + 30 项逐项证据存在性 + 逐款 7 维覆盖与补采清单） |
| `verification/critic-collinearity.py` | CRITIC 共线诊断脚本（P0-1）：337 款 × 30 项相关矩阵 + 客观权重参考，只披露不改编排（产物 critic-collinearity.json） |
| `verification/monte-carlo-weights.py` | 蒙特卡洛权重扰动脚本（P0-2）：项权重 ±15% ×1000 次全流程重算（seed=20261211），Top10/Top50 稳定率与星级翻转率（产物 mc-weights.json） |
| `verification/external-validity.py` | 外部效度脚本（P0-3）：车系密度 × 懂车帝 2026-10 销量 Spearman 分层检验（产物 validity.json） |
| `verification/critic-collinearity.json` | 30×30 项间相关矩阵 + CRITIC 权重参考 + 冗余度排名（机器可读） |
| `verification/mc-weights.json` | 340 款逐款 MC 产物：base_rank / R 95% 区间 / p_top10 / p_top50 / 翻转概率（基线与 score.py 逐款对齐 0 偏差） |
| `verification/validity.json` | 31 车系匹配明细 + 总体/分层 Spearman 结果 + 边界声明（机器可读） |
| `tests/test_release_publish.py` | 发布流水线验收测试（唯一接缝：运行 CLI → 读发布产物） |
| `tests/test_k_and_gate.py` | K 修正与智驾门槛冻结验收（8 台小数 k、K3 not_landed、factor 仅说明、门槛只标注不改分不改排序） |
| `tests/test_production_caliber.py` | 生产口径统一验收（353/84/五档 55/149/69/52/28、主排序比同价位、337 头注、旧 340 只读归档、与官网 353 逐车对账） |
| `tests/fixtures/online-production-353.json` | 官网现行 353 款生产口径 golden 夹具（全榜名次、五档、R 档、逐车数值、权重逐项值） |
| `baseline/local_baseline_v1.py` | 局部基准 v1 参考实现（独立版本号 `local-baseline-v1`）：log-log 空间 tricube 核加权线性回归、近邻 15、带宽 t=min(max(n, ln1.15), ln1.6)、自身参与无 LOO、无最小样本门槛、无固定价位段回退；空邻域/共线退化回退；不 import CDM 核心 |
| `tests/test_baseline_v1.py` | 局部基准 v1 验收测试（唯一接缝：运行发布流水线 CLI → 读发布产物；含官网 353 款 golden 夹具回归） |
| `tests/fixtures/online-golden-353.json` | 官网现行输出夹具（2026-12-16 抓取线上 `peer-BekbPs3h.js` 对 353 款逐车求得的局部典型密度与比同价位；仅结构化数值，不含底稿原文与截图） |

## 用法（在仓库根目录执行）

```bash
pip install -r scoring/requirements.txt

# 单车打分
python scoring/engine/score.py --input scoring/inputs/cars.example.yaml

# v3.5 定版复算验证（总榜 50 款，0 失败承诺；注意显式指定 v3.5 权重表）
python scoring/engine/score.py --input scoring/inputs/production-353.yaml --verify   # v3.7 现行生产池 353 款（默认权重；逐项明细 337 款）
python scoring/engine/score.py --input scoring/verification/v3.5-inputs.yaml --weights scoring/config/weights/v3.5.yaml --verify   # v3.5 定版 50 款历史复现

# 打分结果导出 JSON（供下游管线使用）
python scoring/engine/score.py --input scoring/verification/v3.4-top50-inputs.yaml --json out.json

# 生成/更新静态官网（批量多版本打分 → site/，含车系占位页）
python scoring/generator/sitegen.py

# 历史口径复现（如 v3.1）
python scoring/engine/score.py --input my.yaml --weights scoring/config/weights/v3.1.yaml
```

### 发布流水线（release/publish.py）

- **一次运行**：`python scoring/release/publish.py`（缺省读 `release/release.yaml`，输入/权重/K 规则取缺省路径，发布到 `releases/<release_id>/`）；`--out` 指定发布根目录，`--input` / `--weights` / `--k-rules` 覆盖源文件，`--config` 覆盖发布配置；`--golden` 指定 golden 夹具路径（缺省 `scoring/tests/fixtures/online-production-353.json`）；
- **golden 全量对账门禁（发布前 CI 硬门槛，实施票 06）**：生产发布按发布配置的 `data_snapshot_version` 判定（缺省 `production-353-2026-12-05`），不依赖快照自报字段；生产快照必须显式声明 `snapshot_id` 且与配置一致，缺 `snapshot_id` 即失败（不能改名绕过）；生产发布**自动**以官网 353 款全量输出 `scoring/tests/fixtures/online-production-353.json` 为 golden 逐车比对，未通过即退出码非零、不留下可用产物（落盘之前完成对账，门禁失败不进入暂存区、不产出任何文件）；**golden 夹具摘要固定绑定**为 `OFFICIAL_GOLDEN_SHA256`（写在 `scoring/release/reconcile.py`，并记入生产 manifest 的 `golden_sha256`）；夹具被改动、换用伪造夹具或摘要不一致一律门禁失败；`--golden` 只能指向官方夹具的逐字节副本，不能用作绕过 oracle 的入口；夹具路径纳入脏树检查（`scoring/tests/fixtures`）；比对字段：纸面密度 `paper_density`、修正后密度 `density`、局部典型密度 `local_typical_density`、比同价位 `vs_same_price`、R `r`、当量 `equivalent`、指导价 `p0` 与 k `k`（数值），全榜名次 `rank`（逐车名次比对，须为 JSON 整数且是 1..N 排列，bool/float 不放行）、五档价位 `price_band_id`/`price_band`、R 档 `r_band_id`/`r_band`（官网现行分级，星级口径）、车型名 `name` 与门槛标注 `gate`（类型与取值精确比对；缺车/多车/id 重复均失败）；数值容差取 `min(1e-6, 页面显示精度)`：页面按指导价 2 位、当量 2 位、密度 3 位、R 2 位、比同价位按整数百分比显示（存储为小数，步长 0.01，即等效 2 位小数），均粗于 1e-6，故实际阈值为 **1e-6**（比页面显示更严者）；`results.json` 存**未舍入原值**（只在页面展示层舍入）；非生产快照（`--input` 指向开发期合成快照）只能在 `--allow-dirty` 下发布且不跑 golden 门槛，若同时显式传 `--golden` 仍受门禁约束，不能被绕过；
- **单独对账入口**：`python scoring/release/reconcile.py --release releases/<release_id>` 或 `--release <results.json 路径>`，`--golden <夹具路径>` 缺省读 `scoring/tests/fixtures/online-production-353.json`；无论传发布目录还是 `results.json` 文件，都必须在其所在目录找到 `manifest.json`，并校验 `results.json` 的 SHA-256 与 manifest 的 `results_sha256` 一致（manifest 缺失/不可解析/哈希不一致即失败，不能被文件模式跳过）；全部通过打印「✅ 对账通过：N 款逐车一致」退出码 0，任一字段不一致逐条打印 `id 车型 的 字段不一致：发布 …，官网 …` 到 stderr 并退出码 1；`--verify` 与对账互相独立（`--verify` 重算全字段校验产物，`reconcile.py` 对官网 golden）；
- **产物（全部只读）**：`manifest.json`（release_id、model_version、baseline_version、data_snapshot_version、model_commit、weights_sha256、k_rules_sha256、dataset_snapshot_sha256、results_sha256、golden_sha256（生产发布绑定官方 golden 夹具摘要，开发合成快照为 null）、car_count、series_count、item_detail_car_count、price_check_date、generated_at、generator_version、k_effective）、`results.json`、`snapshot.yaml`、`weights.yaml`、`k-rules.yaml`；
- **强制绑定**：任一必需绑定缺失/非法、哈希不一致、代码路径有未提交改动（开发期可加 `--allow-dirty`）→ 退出码非零且不留可用产物；同名 `release_id` 已存在 → 拒绝覆盖；旧发布目录只读归档，新版本不改历史归档；
- **校验**：`python scoring/release/publish.py --verify releases/<release_id>` 重算哈希与计数（含 k_effective 与快照逐车比对、全字段重算比对），失败退出码非零；
 - **局部基准 v1（独立版本号）**：发布流水线调用 `scoring/baseline/local_baseline_v1.py`（`BASELINE_VERSION = local-baseline-v1`），`results.json` 每行新增 `local_typical_density`（局部典型密度）与 `vs_same_price`（比同价位 = 修正后密度 ÷ 局部典型密度 − 1）；manifest / results 的 `baseline_version` 来自基准模块并与 `release.yaml` 的 `baseline_version` 一致（不一致发布失败）；`--verify` 会重算局部基准并与产物逐车比对；CDM 核心（`engine/`）不含局部基准实现；
- **测试**：`.venv/bin/python -m unittest discover -s scoring/tests -v`（`tests/test_release_publish.py` / `tests/test_reconcile.py` 走 CLI → 发布产物接缝；`test_reconcile.py` 覆盖 353 全量通过、容差边界、逐字段/名次篡改、缺车多车、门禁阻断发布与不产出产物）。

### 官网生成（generator/sitegen.py）

- **批量多版本**：同一车系多版本写进同一输入 YAML 即并行落分，自动归组到 `/series/<车系>/` 页；
- **URL 约定**：`/series/lafa5/`、`/trim/lafa5-515max/`；车系 slug 需在 `sitegen.py` 的 `SERIES` 表登记；
- **版本页内容**：七维分条 + 当量/密度/R 卡 + 30 项参数卡（有 `items` 即点亮，否则渲染「待补△」占位）+ 报告备注优｜劣分段 + K 条款卡 + 复算对齐表 + 证据引用；
- **占位机制**：`inputs/site-trims-pending.yaml` 登记在售未打分版本 → 生成 `/trim/<slug>/` 占位页并在车系页挂 ⏳；补齐后迁入打分输入 YAML 重跑即自动转正；
- **自检**：生成后自动校验站内链接完整性（断裂即退出码 1），`--check-only` 可单独执行。

## 复算声明与对齐结果

- **同源验证**：`verification/v3.5-inputs.yaml` 的 30 项逐项分、当量、密度、R 取自 v3.5 定版总榜 50 款底稿（新阶梯＋新权重全量重估口径）；
- **对齐结果**：50 款全量复算，当量 / 密度 / R 与底稿 expected 值偏差均在容差内（密度 ≤ 0.001、R ≤ 0.01），**0 失败**；全库 353 款生产快照同样 0 失败（353 款均带 `expected`，取自官网现行输出；逐项明细 337 款参与矩阵）；
- 公式链：`当量 = Σ(维度分×维度权重)÷100` → `密度 = 当量÷P0×K总` → `R = 密度÷0.27`，与 [docs/model-spec.md](../docs/model-spec.md) 完全一致；
- K 总来自报告口径（如 MG4 K1b×0.95），条款明细见 [config/k-rules.yaml](config/k-rules.yaml)；
- **覆盖审计**（2026-12-09 初审，2026-12-10 发布同步审计刷新）：全库 340 款逐款核对权重落位与 30 项证据存在性（有证据 70.0%、缺证据→中性 29.1%、冻结无逐项 0.9%），两处 v3.4 遗留 K>1.0（B10/H10）已于 v3.6 撤销清零（p0 指导价口径重落，榜单值不变）——详见 [《全库覆盖审计报告》](../docs/coverage-audit-340.md) 与 `verification/coverage-340.yaml`。

### 口径速查（计数统一，2026-12-07 按数据实数核对）

| 数字 | 口径 | 出处 |
|---|---|---|
| **353 款** | 现行生产池记录数（badge「复算 353 款 0 失败」即此口径；含 13 款待补补评分） | `inputs/production-353.yaml` cars 计数 |
| **337 款** | 有 30 项逐项明细、实际入 CRITIC 矩阵的车型数（v3.7 权重头注样本数） | manifest `item_detail_car_count` |
| 50 条 | 全量池中带 expected 的对齐记录（47 条有 rank + 3 条门槛参考行；2026-12-10 发布同步审计回归后口径） | 同上 |
| **50 款** | v3.5 定版总榜（全部带 expected 对齐校验） | `verification/v3.5-inputs.yaml` |
| 340 页 + 13 页 | 官网车型详情页数 + 待补占位页数（sitegen 产物口径） | site/ 与 CHANGELOG |
| 4 款 | A00 参考区底账行（reference_area，仅登记底账；门槛标注只标注、不改分不改排序） | 同上 pool 输入 |
| **70.0%** | 全库 30 项证据覆盖率（2026-12-10 刷新：有证据 A/B 计分格 7144/10200；最低维 D 54.7%、C 58.8%；需补采 51 款） | `verification/coverage-340.yaml`（报告见 [docs/coverage-audit-340.md](../docs/coverage-audit-340.md)） |

> 注意：`- name:` 文本行数 ≠ cars 记录数（353）——差额为 pending/参考区条目，请以 YAML 解析计数为准。

## 设计约定

- **零重依赖**：仅 PyYAML；
- **分层兼容垫片**：`generator/` 三个脚本头部通过 `sys.path` 注入 `facts/` 与 `engine/`（标准库 pathlib 实现），使 `import line_a`、`from score import …` 等导入语句与直接脚本调用方式保持不变——垫片勿删；
- 权重表加载时强制校验「合计 100%」；
- 输入支持 `items`（30 项逐项分）或 `dims`（七维分）两种粒度，互斥；
- `expected` 字段用于对齐校验，`--verify` 模式任一超容差即退出码 1（可接入 CI）；
- `oneoff/` 内为一次性定版脚本（如 v35_final.py），硬编码定版时点路径，仅供沿革复现，不随常规迭代维护。
