# scoring/ · 计算工具

> 报告中「权重合计 100% 经脚本验算」的脚本本体。本目录为开源版相对原素材的最大增量。

## 文件清单（全量登记）

> 覆盖本目录全部 25 个 tracked 文件（README 本体除外）。`v3.5-inputs.yaml` 已改名 `inputs/v3.5-pool-inputs.yaml`，消除与 `verification/v3.5-inputs.yaml` 的同名歧义（前者=全量池输入 270 条，后者=定版总榜 50 款复算底稿）。

| 文件 | 说明 |
|---|---|
| `score.py` | 打分主脚本：项分→维度分→当量→密度→R 全流水线（`--json` 可导出机器可读结果） |
| `sitegen.py` | 静态官网生成器：批量多版本落分 → `site/` 首页/车系页/版本页 + CNAME |
| `autofill.py` | 官网全量落分引擎：事实库（site_facts*.py）→ 按 docs/model-spec 锚点规则逐版落 30 项分 + 证据级 → `site-batch-inputs.yaml`（`--line A/B/ALL` 分批） |
| `v35_final.py` | v3.5 定版收官脚本（一次性留档）：池内 50 款新阶梯重估 → `inputs/v3.5-pool-inputs.yaml` + `verification/` 两件 |
| `site_facts.py` | 事实库 · A 线基座（20万+ 档 12 车系 + Lafa5；SERIES/ADAS/COMFORT 定义处） |
| `site_facts_b.py` | 事实库 · B 线（15-20 万档 6 车系） |
| `site_facts_c1.py` | 事实库 · C 线-1（10-15 万档 11 车系） |
| `site_facts_c2.py` | 事实库 · C 线-2（10-15 万档 17 车系 + A00 参考区底账 + 池内标注） |
| `site_facts_pool.py` | 事实库 · 池内 50 款映射表（v3.4 池行 → 车系事实库键 + 版本级覆盖） |
| `inputs/v3.5-pool-inputs.yaml` | v3.5 全量池打分输入（270 条，含门槛外参考行；原 `v3.5-inputs.yaml` 改名消歧） |
| `site-batch-inputs.yaml` | 官网版本库打分输入（autofill 产物，267 条逐项分 + 证据级 + P0 + 时间戳） |
| `site-trims-pending.yaml` | 官网待补版本登记表（在售未入池版本 → 自动生成占位页） |
| `cars.example.yaml` | 打分输入示例：单车 30 项参数卡 |
| `weights/v3.0~v3.5.yaml` | 各版本机器可读权重表（v3.5 定版主用；历史版仅供复现） |
| `k-rules.yaml` | K 系数条款机器可读化（在用条款与挂账项分列） |
| `requirements.txt` | 依赖清单（仅 PyYAML，零重依赖） |
| `verification/v3.5-inputs.yaml` | v3.5 定版总榜 50 款真实输入（含 expected 值） |
| `verification/v3.4-top50-inputs.yaml` | v3.4 终榜 50 款真实输入（历史复现） |
| `verification/v3.5-compare.json` | v3.4 → v3.5 新旧分数对比数据（升降位/分数变化，报告页生成用） |

## 用法

```bash
pip install -r requirements.txt

# 单车打分
python score.py --input cars.example.yaml

# v3.5 定版复算验证（总榜 50 款，0 失败承诺；注意显式指定 v3.5 权重表）
python score.py --input verification/v3.5-inputs.yaml --weights weights/v3.5.yaml --verify

# 打分结果导出 JSON（供下游管线使用）
python score.py --input verification/v3.4-top50-inputs.yaml --json out.json

# 生成/更新静态官网（批量多版本打分 → site/，含车系占位页）
python sitegen.py

# 历史口径复现（如 v3.1）
python score.py --input my.yaml --weights weights/v3.1.yaml
```

### 官网生成（sitegen.py）

- **批量多版本**：同一车系多版本写进同一输入 YAML 即并行落分，自动归组到 `/series/<车系>/` 页；
- **URL 约定**：`/series/lafa5/`、`/trim/lafa5-515max/`；车系 slug 需在 `sitegen.py` 的 `SERIES` 表登记；
- **版本页内容**：七维分条 + 当量/密度/R 卡 + 30 项参数卡（有 `items` 即点亮，否则渲染「待补△」占位）+ 报告备注优｜劣分段 + K 条款卡 + 复算对齐表 + 证据引用；
- **占位机制**：`site-trims-pending.yaml` 登记在售未打分版本 → 生成 `/trim/<slug>/` 占位页并在车系页挂 ⏳；补齐后迁入打分输入 YAML 重跑即自动转正；
- **自检**：生成后自动校验站内链接完整性（断裂即退出码 1），`--check-only` 可单独执行。

## 复算声明与对齐结果

- **同源验证**：`verification/v3.5-inputs.yaml` 的 30 项逐项分、当量、密度、R 取自 v3.5 定版总榜 50 款底稿（新阶梯＋新权重全量重估口径）；
- **对齐结果**：50 款全量复算，当量 / 密度 / R 与底稿 expected 值偏差均在容差内（密度 ≤ 0.001、R ≤ 0.01），**0 失败**；全库 266 款复算同样 0 失败；
- 公式链：`当量 = Σ(维度分×维度权重)÷100` → `密度 = 当量÷P0×K总` → `R = 密度÷0.27`，与 [docs/model-spec.md](../docs/model-spec.md) 完全一致；
- K 总来自报告口径（如 MG4 K1b×0.95），条款明细见 [k-rules.yaml](k-rules.yaml)。

## 设计约定

- **零重依赖**：仅 PyYAML；
- 权重表加载时强制校验「合计 100%」；
- 输入支持 `items`（30 项逐项分）或 `dims`（七维分）两种粒度，互斥；
- `expected` 字段用于对齐校验，`--verify` 模式任一超容差即退出码 1（可接入 CI）。
