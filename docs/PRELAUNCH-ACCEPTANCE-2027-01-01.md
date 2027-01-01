# Valuemoto 上线前验收记录（2027-01-01）

## 范围与结论

- 本记录只包含本地可核验结果；**未 push、未部署腾讯云、未发布、未对外发送**。
- 分支：`release/phase2-preflight`；本地提交包含本轮源码、测试与验收文档，工作区最终应为干净状态。
- 结论：**本地门禁 1–8、Chromium/WebKit 双引擎检查与扩库后的本地 kiri 预览均通过。** 车型库已扩至 **396 款 / 93 车系 / 380 款含完整 30 项逐项分**，静态站点为 498 个可索引页面。
- human-craft-ui 第 5 轮最终盲测是**扩库前的设计基线**；本轮新增参数面板没有重新开隔离盲审，由门禁 7、双引擎常规验收和新车型参数专项探针补证，不把旧盲审冒充覆盖扩库后所有状态。
- 第 5 轮完整协议、修复轨迹、最终评分与 P2 清单见 [`docs/ui-review-2027-01-01-round5-human-craft.md`](ui-review-2027-01-01-round5-human-craft.md)。
- 仍未闭环的是本机 macOS 的 Firefox headless 限制、真实 GitHub Actions、腾讯云与 GitHub production 配置、真机/读屏器人工验收、真实用户任务测试和 72 小时观察；这些不是本地通过项。

## 1. human-craft-ui 第 5 轮最终盲测（扩库前设计基线）

最终轮 R5o 使用全新、相互隔离的三位审查员，只提供匿名 A/B 静态 PNG。每人亲自查看 A 32 张、B 28 张，共 60 张；未接触仓库、旧修复、他人评分或站点。

| 审查角色 | A 分数 | A P0/P1/P2 | A 判定 | B 分数 | B P0/P1/P2 | B 判定 |
|---|---:|---|---|---:|---|---|
| 视觉品质与第一印象 | 9.2 | 0 / 0 / 3 | PASS | 9.1 | 0 / 0 / 3 | PASS |
| 交互、语义与移动人体工学 | 9.1 | 0 / 0 / 4 | PASS | 9.3 | 0 / 0 / 4 | PASS |
| 像素一致性、完成度与可读性 | 9.1 | 0 / 0 / 2 | PASS | 9.2 | 0 / 0 / 2 | PASS |

最终剩余只有 P2 打磨项（例如小号辅助文字、近似车辆插画、矩阵筛选/分组、移动对比第三列提示、名称范围就近解释与 B 的散点分类色）；没有任何 P0/P1，也没有为通过而放宽严重度或分数门槛。

## 2. 已完成并复验的本地门禁

最终生产制品：`app-live/web/dist-artifact/site`，构建 `production-396-2027-01-01-6c3bb8dc8241-20270101045316`（550 个文件、498 个可索引页面、白名单制品 552 个文件）。

1. **门禁 1**：`scoring/tests` 74 项 OK；历史 353 款与新增 396 款两个 release 的 `publish.py --verify` 均通过；353 款历史 release 的 `reconcile.py --release` 逐车一致；`deploy/tests` 25 项 OK。
2. **门禁 2–4**：`sync_release.mjs --check`、`validate_data.mjs`、`generate_site_model.py` 通过；lint 0 error（仅既有 warning）、`tsc -b` 通过、Vitest 25 文件 / 259 测试通过；逐项证据校验 380 款一致；`build:site` 与制品校验通过。
3. **门禁 5**：真实 Nginx 静态爬取通过：498 规范页 / 1030 内链 / 1268 重定向 / 2536 map 条目 / 12 条 404 路径。
4. **门禁 6**：真实 Nginx + Chromium 8 页 × 4 视口 = 32 次通过；WebKit 同组 32 次也通过：无控制台/页面错误、失败资源、外网请求、横向溢出或重复 ID；禁 JS 可见、键盘导航与 301/404 通过。
5. **门禁 7**：axe critical/serious=0（14 个页面×视口组合）；焦点/名称/reduced-motion、移动 LCP/CLS/TTFB 与 gzip 预算全部达标；`web/performance-budget.json` 未改动或放宽。
6. **门禁 8**：`deploy/drill_phase2.py` 在隔离沙箱用真实 Nginx 跑通 D1–D7 7/7：正常切流、坏制品/错误配置阻断与恢复、手动/自动回滚、flock 并发串行、keep/prune、备份恢复。
7. **kiri 预览**：`valuemoto-local` 容器已用最终只读制品重建，`python3.11 deploy/smoke.py --base-url http://127.0.0.1:8099 --build-dir web/dist-artifact` 通过；Chromium 与 WebKit 在 390px 视口核验 `/cars/changan-lumin/2026-205km-76406/`：6 组、178 项、来源链接、展开全部、无横向溢出、无外网请求。
8. **历史设计补证**：扩库前的 `vm_final_interaction_probe.py` 105/105、`vm_review_flows.py` 47/47 与 R5o 盲测保留为设计基线；它们不计作扩库后新状态的人工审查。

## 3. 第 5 轮已修复的关键阻断

- 桌面市场散点空白与最终标题/纵轴/图例/读屏语义不一致（A，P1）：最终统一为“比同价位典型水平”，新增回归测试。
- 列表/榜单/矩阵重复红橙“资料门槛”告警（A，P1）：从列表移除重复告警，详情与方法页保留完整解释与主动筛选。
- 原型四档把 20 万以上 80 款合成一个“同价位”池（B，P1）：拆分五档并按同一公式重算档内百分位/星级，方法页披露。
- 原型维度缩写不可解、“数据完整”与 R 档词义串用（B，P1）：改中文短名并拆成独立标签。
- 原型方法页提及 K3/K 却不给条件、系数、状态与生效范围（B，P1）：补齐 K1a–K4b/K3 卡片、当前 340 款中 8 款 K≠1 与 K3 均为 0 的说明，并让车型页显示本车 K/K3。
- 移动端图表折叠、对比/矩阵长表、关键操作遮挡与可点击区域、重复车型串名、工程信息外露等跨轮修复见第 5 轮审查文档；每一轮修复后都重建并重新开全新隔离审查员。

## 4. 仍未闭环（阻断上线或有条件项）

1. **Firefox 本机未实测**：Playwright Firefox 在本机 macOS 因 `sandbox_extension_issue_file_to_process` / `RenderCompositorSWGL` 启动失败，多种环境变量与直接启动均复现。不能伪造通过；需真实 GitHub Actions `ubuntu-latest`（`.github/workflows/verify.yml` 已配置三引擎）或真机 Firefox 补测。
2. **真实 CI 未运行**：本地无 push；`.github/workflows/verify.yml`、`release.yml`、`rollback.yml` 尚未在 GitHub Actions 实跑。
3. **腾讯云/GitHub production 未配置**：生产机 SSH 强制命令与最小权限账户、TLS/HSTS 与续期、COS/KMS 备份、监控与外部 HTTPS 探针、`production` Environment secrets/vars 均待授权配置。
4. **人工/真机验收未完成**：VoiceOver/NVDA 实读、iOS/Android 真机、物理 Safari/Firefox、3–5 名目标用户任务测试与 72 小时观察窗。
5. **原型未纳入 Git**：`design/` 为仓库外文件，修改已本地可复验，但未包含在本次应用仓库提交中。
6. **静态截图边界**：盲测只覆盖 1440/390 的已捕获状态；动态交互由自动化探针补证，两者都不能替代真机、系统缩放、读屏器和真实用户验证。
7. **新增数据仍为单源**：43 款新车型来自汽车之家公开配置响应，易车/懂车帝未取得可用的第二源逐车交叉校验；不得把本轮描述为双源核验。
8. **新 release 为开发期扩库口径**：`production-396-2027-01-01` 的 `golden_sha256` 为空，没有 353 款历史 golden 的全量发布对账；已由 `publish.py --verify` 重算全部字段，并用扩库回归测试证明旧 353 款逐车评分与权重口径未漂移。
9. **参数完整度分层**：396 款中 339 款有参数摘要；其中仅本轮 43 款有六组完整公开配置表，旧车型是既有摘要，57 款显示“暂未收录可核验参数”空态，未用均值或推断补齐。

## 5. 待授权的外部动作（精确清单）

1. **代码托管授权**：授权后在 `/Users/yelon/Documents/Valuemoto/app-live` 执行 `git push -u origin release/phase2-preflight`，在 GitHub 开 PR，并实跑 `verify.yml`（含 Linux Firefox）与 `release.yml` 的 `verify` job。
2. **GitHub production secrets/vars**：配置 `DEPLOY_SSH_KEY`、`DEPLOY_KNOWN_HOSTS`、`DEPLOY_HOST`、`DEPLOY_USER`、`DEPLOY_PORT`、`SITE_BASE_URL`；按最小权限审批环境。
3. **腾讯云**：配置 CVM/轻量应用服务器上的 Nginx、强制命令 SSH 与最小权限发布账户、TLS/HSTS 及自动续期、COS 备份桶与 KMS、监控告警和外部 HTTPS 探针；由负责人确认费用与资源归属。
4. **生产发布授权**：仅在上述配置完成且真实 CI 全绿后，审批触发 `release.yml` 生产切换与发布后 `smoke`；异常走 `rollback.yml`。本次没有执行任何生产切换。
5. **人工体验验收**：真机 Safari/Firefox、iOS/Android、VoiceOver/NVDA，3–5 名目标用户任务测试与 72 小时观察；如发现 P0/P1 仍按修复、重建、全套复验、新隔离盲测的流程处理。
6. **原型归属决策**：授权是否将 `design/` 纳入独立 Git 仓库或其他版本控制；当前不得把仓库外原型误认为已提交制品。

## 6. 2027-01-01 车型扩库、参数表与本地 kiri

### 6.1 扩充结果

- 新增 9 个车系：长安Lumin、海鸥、小鹏G6、元UP、阿维塔07、乐道L60、宋L DM-i、海豹07、银河星舰7。
- 新增 43 个车型（`c401`–`c443`，指导价 4.69–25.48 万元）；43 款均有完整 30 项逐项分和六组公开配置表。
- 全库从 353 款 / 84 车系扩至 **396 款 / 93 车系 / 380 款含完整 30 项逐项分**；其余 16 款按既有缺失规则保留，不补造。

### 6.2 来源、单位与失败边界

- 9 个车系共 9 份原始响应固化在 `data/sources/autohome/2027-01-01/`，来自汽车之家公开 `getParamConf` 响应；每份车型记录保留 `source_url`、抓取日期 2027-01-01、原始规格 ID、原始单位和原始参数行。
- 转换脚本 `scoring/generator/expand_autohome.py` 只做字段解析、单位规范化与既有 `score_items` 调用；价格转万元、续航 km、轴距/长度 mm、整备质量 kg、功率 kW、电池 kWh、快充电量分钟、放电 kW，小时制快充时间乘 60。
- 去重键为车系 `series_slug` 与车型 `trim_slug`/`detail_path`；新 `ah-*` 语义键与既有车型不重叠，测试检查 9 车系与全榜 396 个唯一条目。
- 易车页面 JS challenge、懂车帝反爬未取得可用数据，未绕过登录/验证码，也未取得第二源逐车交叉校验；因此本轮只声明公开单源及原始快照，不声明双源。

### 6.3 30 项权重、缺失值与排名复算

- 30 项权重与 `weight_hash` 冻结不变；`score_items` / `score_car` 仅沿用既有锚点与缺失值规则，新增车型未另立公式或完整性门槛。
- 新增回归覆盖权重与哈希、缺失值中性/披露规则、评分确定性、旧 353 款评分不变、全榜 1–396 按未舍入 R 降序且同分按 id、43 款完整 30 项与来源字段齐全。
- 扩库后前三名为 c272 奔腾小马五门版（R 2.174）、c267 宏光MINIEV五代（R 2.078）、c401 长安Lumin 2026款 宝藏版 205km 纯爱米 国轩（R 2.054，第 3）；c402、c403、c404、c405 分别位列第 4、6、12、14。

### 6.4 参数页与访问

- 车型详情新增六组参数：基本信息、尺寸、动力、电池/续航/能耗、底盘/安全、舒适/智能；每组用原生 `<details>` 逐组展开，提供组锚点跳转与“展开全部”，来源链接可点击；车系页每个版本提供直达 `#vehicle-specs` 的参数链接。
- 首屏仅加载小型索引，完整参数表拆为按需 chunk；以 `vm-card`、`chip`、既有按钮与分组样式复用设计系统，并避免把全量参数表打进详情首屏。
- 本地 kiri 入口：<http://127.0.0.1:8099/>；新增车型示例：<http://127.0.0.1:8099/cars/changan-lumin/2026-205km-76406/>。
- 本地复验命令：

```bash
python3.11 deploy/smoke.py --base-url http://127.0.0.1:8099 --build-dir web/dist-artifact
python3.11 deploy/verify_artifact.py web/dist-artifact
python3.11 deploy/staging_check.py --artifact web/dist-artifact --nginx-bin "$(command -v nginx)"
python3.11 deploy/quality_gate.py --artifact web/dist-artifact --nginx-bin "$(command -v nginx)" --budget web/performance-budget.json
python3.11 deploy/browser_check.py --artifact web/dist-artifact --nginx-bin "$(command -v nginx)" --engine chromium
python3.11 deploy/browser_check.py --artifact web/dist-artifact --nginx-bin "$(command -v nginx)" --engine webkit
python3.11 deploy/drill_phase2.py --artifact web/dist-artifact --nginx-bin "$(command -v nginx)"
```

### 6.5 本地部署边界

- 容器名为 `valuemoto-local`，只绑定 `127.0.0.1:8099 -> 80`，只读挂载最终制品到 `/srv/valuemoto`，并使用仓库模板渲染的本地 Nginx 配置；没有 push、腾讯云生产部署、发布、对外发送或生产 secrets 变更。
