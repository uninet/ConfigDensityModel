# site/ · 配置密度模型官网（纯静态）

> 本目录由 `scoring/generator/sitegen.py` 自动生成，**请勿手改页面**（重新生成会覆盖）。
> 域名：`cdm.lessgo.top`（`CNAME` 已内置，适配 GitHub Pages）。

## 结构

```
site/
├── index.html                  首页：项目简介 + v3.5 定版总榜 50 款（340 款）
├── CNAME                       GitHub Pages 自定义域名
├── robots.txt                  抓取规则（允许抓取并指向 sitemap.xml）
├── sitemap.xml                 全站 URL 索引（首页 / series / bands / trim）
├── series/index.html           车系总目录（83 车系，按品牌分组）
├── series/<slug>/index.html    车系详情页：车系概览 + 该系全部版本列表与分数 + 待补占位
├── bands/index.html            价位段分榜目录（10万以下 / 10-15万 / 15-20万 / 20万+）
├── bands/<slug>/index.html     价位段 Top10 分榜（按 R 指数降序）
└── trim/<slug>/index.html      车型详情页：七维分 + 当量/密度/R + 星级/档位词 + 同价位百分位 + 30 项参数卡 + 备注分段 + 证据引用 + 复算对齐
```

URL 约定：`/series/lafa5/`、`/trim/lafa5-515max/`、`/bands/100k-150k/`（车系 slug 见 `scoring/engine/series_registry.py` 的 SERIES 表）。

## 重新生成

```bash
python scoring/generator/sitegen.py                # 默认读 scoring/inputs/site-batch-inputs.yaml（autofill 全量产物）
python scoring/generator/sitegen.py --check-only   # 只校验站内链接完整性
```

## 新增一个版本页

1. 在打分输入 YAML 的 `cars:` 下追加一款（`items` 30 项逐项分或 `dims` 七维分，格式见 `scoring/inputs/cars.example.yaml`）；
   可选字段：`series:`（车系 slug）、`trim_slug:`（版本 slug）、`evidence:`（车系级证据路径列表）；
2. 新车系先在 `scoring/engine/series_registry.py` 的 `SERIES` 表登记；
3. 运行 `python scoring/generator/sitegen.py`，首页 / 车系页 / 版本页自动重排；
4. `git commit`（站点页全量再生成，diff 可审）。

## 待补占位机制

`scoring/inputs/site-trims-pending.yaml` 登记在售但未打分的版本 → 生成 `/trim/<slug>/` 占位页并在车系页挂 ⏳；
数据补齐后把该条目迁入打分输入 YAML 并重跑生成器，占位页自动转为正式页。

## 部署（GitHub Pages）

仓库 Settings → Pages → Build and deployment → Deploy from a branch，
分支选 `gh-pages`（或 main 的 `/site` 目录），自定义域填 `cdm.lessgo.top` 并保持强制 HTTPS。
