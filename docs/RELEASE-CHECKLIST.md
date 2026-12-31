# 发布清单（RELEASE-CHECKLIST）· 每次 push / 生产发布前必须逐项核对

> **目的**：保证 **README、`web/` 唯一官网、发布真源 `releases/dp-v3.7-freeze-r1`、仓库实际状态** 四者一致。
> **口径**：模型 `v3.7` / 权重 `v3.5` / 基准 `local-baseline-v1` / 快照 `production-353-2026-12-05`，353 款车型、84 车系、337 款有 30 项明细、5 个价格带、5 个 R 档；旧 `site/` + `sitegen.py` + gh-pages + 266/340 款口径已归档，不再用于发布。
> **效力**：任何一项未 ✅ 不得 push 或触发生产发布；核对结果在 commit message 中留痕（如 `release-check: A✅ B✅ C✅ D✅ E✅`）。

---

## A. 版本与单一官网标识一致性

- [ ] `README.md` 版本标识 = `CHANGELOG.md` 最新定版节 = `CITATION.cff` = `docs/model-spec.md`；
- [ ] `web/release-lock.json` 绑定 `dp-v3.7-freeze-r1`，`node web/scripts/sync_release.mjs --check` 通过；
- [ ] `web/dist-artifact/site/` 是唯一可发布静态站；根目录 `site/` 仅作历史归档，不进入发布包，无 gh-pages 自动上线；
- [ ] 规范域名 `https://cdm.lessgo.top/` 在 canonical、sitemap、Nginx 重定向与 CSP 中一致。

## B. 计数与数据口径一致性（README ↔ web ↔ 发布真源）

- [ ] `README.md`「353 款 / 84 车系 / 337 逐项明细 / 5 价格带 / 5 R 档」与 `web/src/data/` 生成结果一致，不得残留 266/340 款或四档/星级口径；
- [ ] `npm run validate:data` 与 `python3.11 web/scripts/generate_site_model.py` 通过（cars=353、dims=7、items=30、leaderboard=58、specs=296）；
- [ ] `python3.11 scoring/release/publish.py --verify releases/dp-v3.7-freeze-r1` 与 `python3.11 scoring/release/reconcile.py --release releases/dp-v3.7-freeze-r1` 通过；
- [ ] 价格核验时点 `2026-12-05` 与 README、页脚、`scoring/inputs/production-353.yaml` 一致。

## C. 展示层口径

- [ ] 五档价位（PRICE_BUCKETS）+ 5 个 R 档（R_BANDS）生效；五星 `stars/tier` 与四段价位为退役历史口径，不写入发布产物；
- [ ] 同价位百分位（`pct`/`band_n`）仅作展示，不参与官方 rank 排序；
- [ ] 门槛标注与 30 项披露度标签按发布真源展示；旧锚点不得出现「由 R 锚定星级」表述。

## D. 产物与源码同步

- [ ] 所有源码改动与重新生成的 `web/dist-artifact` 放入同一分支/提交序列，不提交未校验的构建产物；
- [ ] `npm run build:site` 生成 446 个可索引页 + 1 个真实 `404.html`，`python3.11 deploy/verify_artifact.py web/dist-artifact` 通过；
- [ ] `CHANGELOG.md` 与 `docs/README.md` 导航同步更新；`docs/coverage-audit-340.md` 等 340 款审计仅作只读归档。

## E. 上线前硬门禁（1–8，全绿才可 push / 发布）

```bash
# 门禁 1：评分契约、发布真源与部署脚本单测
python3.11 -m unittest discover -s scoring/tests -p 'test_*.py' -v
python3.11 scoring/release/publish.py --verify releases/dp-v3.7-freeze-r1
python3.11 scoring/release/reconcile.py --release releases/dp-v3.7-freeze-r1
python3.11 -m unittest discover -s deploy/tests -p 'test_*.py' -v

# 门禁 2–4：lint / 类型 / 单测 / 数据 / 站点模型 / 构建 / 产物
cd web
npm run lint && npx tsc -b --pretty false && npm test && npm run validate:data
python3.11 scripts/generate_site_model.py && npm run build:site
python3.11 ../deploy/verify_artifact.py dist-artifact
cd ..

# 门禁 5–8：真实 Nginx 静态爬取、三引擎浏览器、axe/性能/体积预算、切流演练
python3.11 deploy/staging_check.py --artifact web/dist-artifact --nginx-bin "$(command -v nginx)"
python3.11 deploy/browser_check.py --artifact web/dist-artifact --nginx-bin "$(command -v nginx)"
python3.11 deploy/browser_check.py --artifact web/dist-artifact --nginx-bin "$(command -v nginx)" --engine webkit
python3.11 deploy/browser_check.py --artifact web/dist-artifact --nginx-bin "$(command -v nginx)" --engine firefox
python3.11 deploy/quality_gate.py --artifact web/dist-artifact --nginx-bin "$(command -v nginx)" --budget web/performance-budget.json
python3.11 deploy/drill_phase2.py
```

CI 入口为 `.github/workflows/verify.yml`（门禁 1–7）与 `release.yml`（门禁 8 及切换后 `deploy/smoke.py`）；`rollback.yml` 用于紧急回滚。

## F. 提交、推送与腾讯云发布纪律

- [ ] commit message：`类型(范围): 摘要`＋核对结果留痕；
- [ ] push 由负责人显式授权；`main` 不由本地直推，走 `release/phase2-preflight` 与 PR；
- [ ] GitHub Actions `verify.yml` 全绿后，由 `production` Environment 人工批准并触发 `release.yml`；
- [ ] 腾讯云单机 CVM/轻量 Nginx 以固定指纹 SSH + 专用用户强制命令接收白名单 tar 制品，不在生产机拉源码构建；
- [ ] 切换后 `deploy/smoke.py` 与外部 HTTPS 探针通过；异常按 `rollback.yml` 原子回滚；
- [ ] 线上抽查首页、代表车系/车型页与 301/404；`cdm.lessgo.top` 有 CDN 缓存时按缓存策略 purge，不重复推送。
