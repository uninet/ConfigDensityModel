# 发布清单（RELEASE-CHECKLIST）· 每次 git push 前必须逐项核对

> **目的**：保证 **README、官网（sitegen 产物 `site/`）、仓库实际状态** 三者一致——版本号、计数、锚点表、标签、数据时点任何一处漂移都会直接暴露给用户。
> **效力**：v3.6（2026-12-10）起固化为发布纪律（Groot 指令「每次更新 GitHub 的时候，都需要在 README 文件和页面做对应的更新」）。**任何一项未 ✅ 不得 push**；核对结果在 commit message 中留痕（如 `release-check: A✅ B✅ C✅ D✅ E✅`）。
> **首次执行**：2026-12-10 发布同步审计（commit 记录见 [CHANGELOG](../CHANGELOG.md) v3.6「发布同步审计」节）——修正了 266 计数残留、3 款定版参考行误挂「新增版本」徽标、DATA_POINT 漂移、披露度分布过时等 7 处。

---

## A. 版本标识一致性（5 处同版）

- [ ] `README.md` badge：`release-vX.Y`（X.Y = CHANGELOG 最新定版节）；
- [ ] `CITATION.cff`：`version` 与 `date-released`；
- [ ] `docs/model-spec.md`：标题行与顶部版本注记；
- [ ] sitegen 页面标识：`scoring/generator/sitegen.py` 中页面 `<title>`（版本页/车系页/占位页为「密度选车 vX.Y」）与 `SERIES · V3.X` kicker；
- [ ] `CHANGELOG.md` 最新节版本号 = 上述全部位置。

```bash
grep -n "release-v" README.md && grep -n "^version" CITATION.cff \
  && grep -n "· v3" docs/model-spec.md | head -3 \
  && grep -n "密度选车 v3" scoring/generator/sitegen.py | head -4
```

## B. 计数口径一致性（README ↔ 官网 ↔ 仓库）

- [ ] **款数/车系数**：README「全库 **N** 款在售版本（**M** 车系）」= sitegen 输出「批量落分 **N** 款」= `site/index.html` 版本库区 lead 文案（该文案为动态 `{len(trims)}`，禁止写死数字）；
- [ ] **文件数**：sitegen 输出「生成 **N** 个文件（首页 1 + 车系目录 1 + 车系页 M + 版本页 N + 占位 P + CNAME/README）」与 commit 说明一致；
- [ ] **链接自检**：sitegen 输出「链接自检通过：**N** 个页面」；
- [ ] **复算 badge**：README「复算 **N** 款 0 失败」与 E 步实测一致；
- [ ] **数据时点**：`sitegen.py` 常量 `DATA_POINT` = README「数据口径」区 = `site-batch-inputs.yaml` 头部 `data_point`；
- [ ] **仓库导览篇数**：README「仓库导览」树中 docs/guides/data/evidence 篇数与实际目录一致（新增文件必须同步该树）。

## C. 展示层口径（锚点与标签）

- [ ] **星级映射表**：README「同价位百分位 → 星级映射表」= `score.py stars_from_pct()` 写死锚点 = `docs/r-index.md` 分布记录，三者一致；
- [ ] **R 参考列措辞**：R 分色图例保留「绝对水平参考列……星级按同价位百分位另列」口径；
- [ ] **信息披露度标签**：抽查 3 类版本页各 1 款——定版逐项行（如 零跑A05 405舒享）、分线 autofill 行（任一 D 线款）、dims 直录行（宋Pro DM-i 133进取限时 等 3 款，应显示「无逐项分底稿待补齐」）；
- [ ] **版本徽标**：定版 rank 行「v3.5 总榜第 N 名」；门槛 ❌ 行一律「门槛外参考行（❌ 不计推荐席）」（含定版参考行与分线 ❌ 行，新增标识由 🆕 前缀承担）；分线新增 ✅/⚠️ 行「官网版本库新增版本」；
- [ ] **旧锚点清零**：`grep -rn "R≥1.25\|1.10~\|0.95~" site/ scoring/generator/ README.md` 中不得出现「由 R 锚定星级」的旧口径表述（R 分色图例与 docs/r-index.md 的 R 解读区属合法保留）。

## D. 数据与产物同步

- [ ] `scoring/inputs/site-batch-inputs.yaml` 头部：`model_version` / `weights` 指向 / `data_point` / `source` 说明与现行口径一致；
- [ ] 改动过 inputs / facts / autofill 锚点 → **必须重跑** `audit-coverage-340.py` 并检查 `docs/coverage-audit-340.md` 与 `scoring/verification/coverage-340.yaml` 快照是否需要同步（TL;DR 数字、§3 矩阵、披露度分布、附 A 证据源标签）；
- [ ] README「数据覆盖审计」段数字 = 审计报告最新快照；
- [ ] `CHANGELOG.md` 新增对应条目（每版含「口径变化 / 榜单影响 / 数据时点」三要素）；
- [ ] 新增/删除 docs 文件 → `docs/README.md` 导航同步。

## E. 验证三件套（全绿才可 push）

- [ ] **清单命令必须当期实跑通过**：以下命令逐条复制执行，以当期实跑输出为准，不得沿用旧版结果或只跑其中一部分。

```bash
# ① 复算（全部必须 0 失败；现行用 v3.8 默认权重，历史版本挂对应权重表并加 --legacy-k）
python scoring/engine/score.py --input scoring/inputs/site-batch-inputs.yaml --verify   # v3.8 现行全库 340 款
python scoring/engine/score.py --input scoring/verification/v3.5-inputs.yaml \
       --weights scoring/config/weights/v3.5.yaml --legacy-k --verify          # v3.5 定版 50 款
python scoring/engine/score.py --input scoring/verification/v3.4-top50-inputs.yaml \
       --weights scoring/config/weights/v3.4.yaml --legacy-k --verify          # v3.4 终榜 50 款（历史复现）
python scoring/engine/score.py --input scoring/inputs/v3.5-pool-inputs.yaml \
       --weights scoring/config/weights/v3.5.yaml --legacy-k --verify          # v3.5 定版池 266 款（历史复现）
python scoring/verification/anchor-review.py                                 # 锚点年度复核校验
python -m unittest discover -s scoring/tests                                 # 单元测试（含 K/价格/段缓冲/❌/进榜资格/首页亮点/340 冻结基线）

# ② 全站重生成 + 链接自检（sitegen 自带 check_links；CI 会校验产物无未提交 diff）
python scoring/generator/sitegen.py
python scoring/generator/sitegen.py --check-only

# ③ 覆盖审计刷新（本批发团 inputs/锚点有变动时必跑；幂等）
python scoring/generator/oneoff/audit-coverage-340.py
```

## F. 提交与推送纪律

- [ ] `site/` 产物与源码改动放入**同一 commit**（产物 diff 可审）；
- [ ] commit message：`类型(范围): 摘要`＋核对结果留痕；
- [ ] push main 后：若发布官网，确认 gh-pages 推送与 GitHub Pages 构建成功；`cdm.lessgo.top` 有 CDN 缓存层，线上未更新时提醒 Purge Cache 而非重复推送；
- [ ] push 后抽查 1 款版本页线上渲染与本地一致。

---

## 历史执行记录

| 日期 | 范围 | 结果 |
|---|---|---|
| 2026-12-10 | v3.6 发布同步审计（清单首次执行） | 修复 7 处残留：版本库 lead 266→340、3 款定版参考行徽标误挂「新增版本」、DATA_POINT 11-30→12-05、证据引用区旧路径 ×2、披露度实时补算接线、coverage 快照全量刷新（70.0% / 90-215-32-3）、README 审计段数字同步；三套复算 0 失败 + 443 页链接自检通过 |
