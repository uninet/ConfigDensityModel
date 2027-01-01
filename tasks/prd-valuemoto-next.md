# PRD · 算法对比、新车更新器与英文版车辆

## 非目标
- 不 push 到 GitHub、不部署腾讯云、不发布对外内容、不修改生产 secrets。
- 不合并远端 `v3.8` 未合入实验分支改变本站 v3.7 评分口径。
- 不抓取需要登录、滑块/验证码绕过或非公开接口的数据。

## 用户故事与验收标准

### US-1 修复 release 对账与 CI 本地可闭环
- 非生产快照的 `reconcile` 执行：manifest/artifact 哈希完整 + 按发布绑定权重和 K 规则重算逐车字段一致 + 基线 353 款输入的 `(id, p0, k, items/dims, k_clause)` 与冻结基线完全一致。
- `golden_sha256=None` 为非生产快照合法状态，篡改该值仍为硬失败。
- `verify.yml` 对全库 release 跑 `reconcile.py` 可通过；`reconcile.py --release releases/dp-v3.7-freeze-r1` 仍执行官方 golden 逐车对账。

### US-2 GitHub 上游算法对比
- 提供脚本 `scoring/comparison/compare_upstream.py`：通过 `git archive`（或本地缓存目录）把指定 git ref（默认 `origin/main`）的 `scoring/engine`、`scoring/baseline` 提取到临时目录隔离加载，与本地引擎对同一快照并行打分。
- 支持同时对比 `origin/merge/v3.8-main-verify`（可选第三列），报告权重是否相同、K3 公式、K 范围、门槛语义、价位档数、星级映射、R 锚点、排序键与局部基准差异。
- 输出 `docs/algorithm-comparison-github-2027-01-01.md` 和机器可读 JSON（存 `reports/algorithm-comparison-2027-01-01.json`）；含同输入 Top10/Top50 重合、名次 Spearman、最大名次位移、分组迁移矩阵、公式示例车差异。

### US-3 新车定期更新器
- CLI：`python3.11 scoring/updater/car_updater.py`。
- 发现源：Bing News RSS、Google News RSS（查询词覆盖“新车 正式上市”“新能源 上市 售价”）、汽车之家新车频道 `__NEXT_DATA__`、汽车之家品牌目录车系列表（可选开启）。
- 解析与匹配：从标题/正文抽取候选车系关键词，与汽车之家全品牌目录车系名（缓存于 `data/updater/series-directory.json`）匹配出 `seriesid`；与当前快照已覆盖车系和 `data/updater/registry.json` 状态去重。
- 拉取与转换：对新车系调用公开 `getParamConf`，只取在售状态（specstatus=20）版本，原始响应固化 `data/sources/autohome/<date>/<series_id>.json`；复用 `autofill.score_items` 与单位规则，不手写评分公式。
- 增量产出：以当前锁定快照为基线，保留全部既有车型不变，追加新车（新 id `c<max+1>`、英文语义 slug、英文名），产出新快照、新 `releases/<release_id>`（通过 `publish.py`）、seed 元数据合并、完整参数表与英文名称/标签字典；更新器 `registry.json` 记录已处理/忽略/失败车系与证据 URL。
- 幂等与安全：同一候选集合重复运行不产生重复车系/版本；无新车时不生成空 release；支持 `--fixtures` 离线模式（测试与 CI 无网可跑）、`--discover-only`、`--limit`、`--dry-run`；生成报告到 `reports/updater/`。
- 定时入口：提供 GitHub Actions 定时 workflow 模板（默认 `workflow_dispatch` + cron 仅做 discover/PR 草案或生成 artifact，不直接改生产），以及本地 cron/launchd 命令文档。

### US-4 英文版车辆与国际化适配
- 生成 `web/src/data/i18n-en.json`：覆盖全部车型/车系英文名（品牌英译映射 + 既有英文语义 slug 组合成可读 Trim 名，避免拼音难读；保留中文原名辅助对照）、七维名、30 项名、R 档名、价位档名、分组名、参数标签和常见枚举词（标配/选装/无/未标注/纯电/插混/增程等）英译。
- 纯函数模块 `web/src/lib/i18n.ts`：翻译维度、项名、R 档、参数标签与常见值；缺失英译时有确定性可读回退，不输出 `{{...}}` 或空串；数值与单位（万元→万元 CNY 或换算 CNY/USD 明确标注口径）不混用，默认展示 `RMB 10.99万` / `¥109,900` 清晰口径。
- 新增路由 `/en/`（首页）、`/en/rankings`、`/en/cars/:seriesSlug/:trimSlug`（每款英文车页）、`/en/method`（英文方法与口径说明），并在 `AppTree` 同一棵树支持预渲染。
- 英文页面有独立英文 `title/description/canonical/OG/JSON-LD`，`html lang="en"`（静态文档）、`<link rel="alternate" hreflang="zh-CN" ...>` 与 `hreflang="en"`，中英文页面互链；sitemap 收录英文页（`verify_site`、`prerender`、staging/browser/quality 门禁同步适配）。
- 顶栏加 `EN / 中文` 切换链接；英文页有英文导航和语言切换。

## 优先级与顺序
1. US-1（本地门禁基线保护）
2. US-2（GitHub 算法对比脚本与报告）
3. US-4（英文数据 + 路由/预渲染 + 测试）
4. US-3（更新器 TDD + 真实 dry-run/discover 运行验证 + 定时配置与文档）
5. 全量本地门禁 1–8、Chromium/WebKit、截图验证与本地提交。
