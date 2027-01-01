# Valuemoto 上线前验收记录（2027-01-01）

## 范围与结论

- 本记录只包含本地可核验结果；**未 push、未部署腾讯云、未发布、未对外发送**。
- 分支：`release/phase2-preflight`；本地提交包含本轮源码、测试与验收文档，工作区最终应为干净状态。
- 结论：**本地门禁 1–8、Chromium 145 与 WebKit 26 双引擎检查、human-craft-ui 第 5 轮最终盲测全部通过。** 两款制品对三位最终隔离审查员均达到 **P0=0、P1=0、分数 ≥9.0**。
- 第 5 轮完整协议、修复轨迹、最终评分与 P2 清单见 [`docs/ui-review-2027-01-01-round5-human-craft.md`](ui-review-2027-01-01-round5-human-craft.md)。
- 仍未闭环的是本机 macOS 的 Firefox headless 限制、真实 GitHub Actions、腾讯云与 GitHub production 配置、真机/读屏器人工验收、真实用户任务测试和 72 小时观察；这些不是本地通过项。

## 1. human-craft-ui 第 5 轮最终盲测

最终轮 R5o 使用全新、相互隔离的三位审查员，只提供匿名 A/B 静态 PNG。每人亲自查看 A 32 张、B 28 张，共 60 张；未接触仓库、旧修复、他人评分或站点。

| 审查角色 | A 分数 | A P0/P1/P2 | A 判定 | B 分数 | B P0/P1/P2 | B 判定 |
|---|---:|---|---|---:|---|---|
| 视觉品质与第一印象 | 9.2 | 0 / 0 / 3 | PASS | 9.1 | 0 / 0 / 3 | PASS |
| 交互、语义与移动人体工学 | 9.1 | 0 / 0 / 4 | PASS | 9.3 | 0 / 0 / 4 | PASS |
| 像素一致性、完成度与可读性 | 9.1 | 0 / 0 / 2 | PASS | 9.2 | 0 / 0 / 2 | PASS |

最终剩余只有 P2 打磨项（例如小号辅助文字、近似车辆插画、矩阵筛选/分组、移动对比第三列提示、名称范围就近解释与 B 的散点分类色）；没有任何 P0/P1，也没有为通过而放宽严重度或分数门槛。

## 2. 已完成并复验的本地门禁

最终生产制品：`app-live/web/dist-artifact/site`，构建 `dp-v3.7-freeze-r1-b8878d06216a-20270101035059`（497 个文件、446 个可索引页面、白名单制品 499 个文件）。

1. **门禁 1**：`scoring/tests` 68 项 OK；全部 release 的 `publish.py --verify` 与 `reconcile.py --release` 通过（353 款 / 84 车系 / 337 逐项明细）；`deploy/tests` 25 项 OK。
2. **门禁 2–4**：`sync_release.mjs --check`、`validate_data.mjs`、`generate_site_model.py` 通过；ESLint 0 error（44 项既有 warning）、`tsc -b` 通过、Vitest 24 文件 / 251 测试通过；逐项证据校验 337 款一致；`build:site` 与制品校验通过。
3. **门禁 5**：真实 Nginx 静态爬取通过：446 规范页 / 926 内链 / 1133 重定向 / 2266 map 条目 / 12 条 404 路径。
4. **门禁 6**：真实 Nginx + Chromium 8 页 × 4 视口 = 32 次通过；WebKit 同组 32 次也通过（严格断言、无记录豁免）：无控制台/页面错误、失败资源、外网请求、横向溢出或重复 ID；禁 JS 可见、键盘导航与 301/404 通过。
5. **门禁 7**：axe critical/serious=0（14 个页面×视口组合）；焦点/名称/reduced-motion、移动 LCP/CLS/TTFB 与 gzip 预算全部达标；`web/performance-budget.json` 未放宽，全部页面与冻结预算为负差（最大项 −3）。
6. **门禁 8**：`deploy/drill_phase2.py` 在隔离沙箱用真实 Nginx 跑通 D1–D7 7/7：正常切流、坏制品/错误配置阻断与恢复、手动/自动回滚、flock 并发串行、keep/prune、备份恢复。
7. **交互补证**：生产制品 `vm_final_interaction_probe.py` 105/105；对比/矩阵在 A/B 的 390 三车、390 四车、1440 三车下页面溢出均为 0，横向滚动后固定首列/表头保持。
8. **原型补证**：`vm_review_flows.py` 47/47；7 页 × 4 视口 = 28 组合无脚本错误、坏图、重复 ID、页面溢出，内链 0 坏链；CSP 已随原型脚本刷新。原型位于仓库外 `design/`，不随应用仓库提交，是否独立版本化仍待授权。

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

## 5. 待授权的外部动作（精确清单）

1. **代码托管授权**：授权后在 `/Users/yelon/Documents/Valuemoto/app-live` 执行 `git push -u origin release/phase2-preflight`，在 GitHub 开 PR，并实跑 `verify.yml`（含 Linux Firefox）与 `release.yml` 的 `verify` job。
2. **GitHub production secrets/vars**：配置 `DEPLOY_SSH_KEY`、`DEPLOY_KNOWN_HOSTS`、`DEPLOY_HOST`、`DEPLOY_USER`、`DEPLOY_PORT`、`SITE_BASE_URL`；按最小权限审批环境。
3. **腾讯云**：配置 CVM/轻量应用服务器上的 Nginx、强制命令 SSH 与最小权限发布账户、TLS/HSTS 及自动续期、COS 备份桶与 KMS、监控告警和外部 HTTPS 探针；由负责人确认费用与资源归属。
4. **生产发布授权**：仅在上述配置完成且真实 CI 全绿后，审批触发 `release.yml` 生产切换与发布后 `smoke`；异常走 `rollback.yml`。本次没有执行任何生产切换。
5. **人工体验验收**：真机 Safari/Firefox、iOS/Android、VoiceOver/NVDA，3–5 名目标用户任务测试与 72 小时观察；如发现 P0/P1 仍按修复、重建、全套复验、新隔离盲测的流程处理。
6. **原型归属决策**：授权是否将 `design/` 纳入独立 Git 仓库或其他版本控制；当前不得把仓库外原型误认为已提交制品。
