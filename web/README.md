# 密度选车 DensityPick

> 用密度这把尺子选车。

把「每万元买到多少配置当量」折算成单一可比数值，用 R 指数对照市场基准锚，直读比市场平均多买或少买多少。

## 概览

- 收录 **353 款车型 / 84 车系 / 5 档价位**（数据来自公开算法仓库 `ConfigDensityModel/` 发布的版本化结果 JSON + manifest）。本站**只消费发布产物**：`src/data/release.results.json` 与 `src/data/release.manifest.json` 是构建期拷入的发布原件，`src/data/cars.json`、`site-catalog.json` 等由 `scripts/sync_release.mjs` 与 `scripts/generate_site_model.py` 从发布产物投影而来，**站点源码与运行时不含任何评分实现**（纸面密度、修正后密度、局部典型密度、比同价位、名次、R、价位档、R 档、门槛标注全部直接读发布字段）。
- **核心参数卡**：296 款车型接入续航、电池、轴距、电机功率、快充等结构化参数；缺参数的 57 款不渲染参数区，不推算、不占位。
- **十个路由**：总览 `/`、排行榜 `/rankings`、车系目录 `/series`、车系详情 `/series/:key`、车型详情 `/cars/:series/:trim`、模型权重 `/model`、K 系数规则 `/k-rules`、方法与口径 `/method`、404。
- **排序口径**：主排序是「**比同价位**」——修正后密度 ÷ 局部典型密度 − 1（`vs_same_price`）；局部典型密度是局部基准 v1 的 log-log tricube 核加权线性回归，参数见方法页与 `scoring/baseline/local_baseline_v1.py`（公开仓库）。全榜名次 `rank` 按 R 降序，R 档 `r_band` 五档（超值区/优秀/正常/偏低/低配感）。K 系数 8 台有条款生效值，K3 `not_landed` 不参与计算。
- **门槛标注**：智驾门槛只标注、不改分、不改排序（✅ 233 / ⚠️ 89 / ❌ 18，❌ 仍占全榜名次；13 款待补车无门槛标注）。
- **版本标注**：全站页脚与总览/排行/方法/模型页标注当前发布所用的模型版本（`model_version`）、基准版本（`baseline_version`）、数据快照版本（`data_snapshot_version`）与发布号（`release_id`）。

## 开发

```bash
npm install
npm run dev       # 本地开发服务器
npm run lint      # Oxlint
npm run build     # tsc -b && vite build，产物在 dist/（prebuild 先跑 validate_data.mjs）
npm test          # vitest run
```

## 数据流：只消费发布产物

唯一真源是公开仓库 `ConfigDensityModel/` 的 `scoring/release/publish.py`：它按快照/权重/K 规则产出 `releases/<release_id>/{manifest.json,results.json,snapshot.yaml,weights.yaml,k-rules.yaml}`（只读归档）。本站的生成器源码收编在本目录 `scripts/` 下，但**它们不再计算任何分数**：

```bash
# 0) 先在公开仓库发布（示例；产物已随仓库放在 releases/ 下）
#    ../ConfigDensityModel/.venv/bin/python scoring/release/publish.py

# 1) 把发布产物同步进站点数据目录（按 id / trim_slug 回写，并拷入发布原件）
node scripts/sync_release.mjs --release ../releases/dp-v3.7-freeze-r1 --data-dir src/data

# 2) 由发布产物重建整站模型（唯一推荐入口）：
#    generate_data.py → generate_site_catalog.py → generate_semantic_slugs.py
#    → generate_score_intros.py → gen-score-intros-runtime.mjs
python3.11 scripts/generate_site_model.py --release ../releases/dp-v3.7-freeze-r1
```

- `scripts/generate_data.py`：读 `manifest.json` + `results.json`（校验 16 项必需字段、`results_sha256`、版本一致、353 行、id/trim_slug 唯一）→ 写 `cars.json`（每车含 `equivalent/paperDensity/density/r/localTypicalDensity/vsSamePrice/priceBand/priceBandId/rBand/rBandId/rank/gateLabel/k/kEffective`）、`weights.json`、`k-rules.json`（含 K3 `not_landed` 状态）、`cars-slim.json`（运行时投影，仅元数据列）。展示元数据（高亮、备注、bodyType、语义 slug 等）来自 `scripts/seeds/cars-meta.json` 与 `scripts/seeds/catalog-meta.json`（随包入库的展示层 seed，不含分数）。
- `scripts/generate_site_catalog.py`：读同一发布目录 + seeds → 写 `site-catalog.json` 与运行时瘦身投影 `catalog-slim.json`（v3，不再携带数值列；数值全部由 `src/lib/site-catalog.ts` 从 `CARS` 取）。车系数、trim 数、门槛计数、`bestDensity=round(max density,6)` 均由发布结果校验。
- `scripts/generate_semantic_slugs.py`：只校验并导出语义字段映射（`scripts/generated/slug-map.json`、`slug-redirects.tsv`），不改数值。
- `scripts/generate_score_intros.py`：读 `cars.json` 生成 353 条得分介绍，末尾校验「链路字段与 `release.results.json` 逐项相等（站点不复算）」；`scripts/gen-score-intros-runtime.mjs` 投影出运行时五字段。
- 运行期数据层：`src/lib/data.ts` 直接读 `release.results.json` + `release.manifest.json`；`src/lib/peer.ts` 的 `effectiveDensity/typicalDensity/peerDelta/effectiveK` 直接返回发布字段（`density/localTypicalDensity/vsSamePrice/kEffective`）；`src/lib/site-catalog.ts` 与 `src/lib/car-items.ts` 也不再复算；`src/lib/derivation.mjs` 与 `model.ts` 的 `recompute` 已删除——评分只有公开仓库一份实现。

## 数据口径校验

```bash
node scripts/validate_data.mjs   # 数据 schema + 一致性断言 + 与发布产物对账（C8-b）
```

当前输出 `✅ 数据 schema 门禁 PASS：cars=353 dims=7 items=30 leaderboard=58 specs=296`。C8-b 读 `release.results.json`/`release.manifest.json`：校验 `results_sha256`、版本字段、行数；对 `cars.json` 逐车按 id 核对数值（容差 1e-9）与 `gateLabel`、`rank`；对 `site-catalog.json` 逐 trim 按 `trim_slug` 核对（容差 1e-6）。其余断言：车系 `bestDensity` 等于该车系最大修正后密度（round 6）、K 条款 id 存在于条款库、30 项明细覆盖、`itemBasisSource` 至少两种、specs 无孤儿 slug 且轴距覆盖 ≥80%、门槛计数 ✅233/⚠️89/❌18。

## 构建与部署

```bash
npm run build                  # tsc -b && vite build（prebuild: validate_data.mjs + gen-antd-css.mjs）
node scripts/prerender.mjs     # 生成每路由静态 HTML + 404.html
```

预渲染产物在 `dist-prerender/`，与 `dist/` 合并后即完整站点。部署脚本（`deploy/`）不随仓库收编；上线后验收按部署环境执行。

## 文档索引

- 需求与规格：仓库根 `.scratch/production-caliber-freeze/spec.md` 与 `issues/07-…`；方法页披露见 `src/pages/method.tsx` 与仓库 `docs/`。
- 前端实现说明见 `src/lib/data.ts`、`src/lib/peer.ts`、`src/lib/site-catalog.ts` 顶部注释。

## 技术栈

React 19 + TypeScript + Vite 8 + Tailwind CSS 4 + shadcn 风格组件 + React Router 7 + Oxlint。
