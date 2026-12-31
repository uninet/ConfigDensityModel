# Valuemoto 上线前验收记录（2027-01-01）

## 范围与结论

- 本记录基于本地可核验结果；未 push、未部署腾讯云、未发布、未对外发送。
- 分支：`release/phase2-preflight`（从 detached HEAD `f1cb418` 收编，已无冲突合入 `origin/main` 的 `7bc8e57`）。
- 结论：**本地/准生产模拟门禁（含 Chromium + WebKit 26 双引擎）全绿；仅 Firefox 因本机 macOS headless 限制未实测（需 ubuntu-latest CI），生产上线与真实 GitHub Actions 仍待外部授权与配置。**

## 1. 已完成（本地验证）

1. **Git 收编与分叉清理**：`6e6bf8e` 收编 92 个文件（含 `.github/workflows/`、`deploy/`、`reports/phase2/`、deck 样式与脚本）；`a492e35` 无冲突合入 `origin/main`。
2. **门禁 1–7（在当前合并后的工作区逐项复跑）**：
   - 门禁 1：`scoring/tests` 68 tests OK；`publish.py --verify` 353 款 / 84 车系 / 337 逐项明细；`reconcile.py` 353 款逐车一致；`deploy/tests` 25 tests OK。
   - 门禁 2–4：`sync_release.mjs --check`、`validate_data.mjs`、`generate_site_model.py` 重生成无 diff；`npm run lint`（仅既有 warning）、`tsc -b`、Vitest 23 文件 / 244 测试；`npm run build:site`（446 可索引页 + 1 真 404、496 文件、白名单制品 498 文件）；`verify_artifact.py` 通过。
   - 门禁 5：`deploy/staging_check.py` 446 规范页 / 925 内链 / 1133 重定向 / 12 条 404 路径通过。
   - 门禁 6：`deploy/browser_check.py` 真实 Nginx + Chromium，8 页 × 4 视口 = 32 次，无 console/pageerror/hydration、失败资源、外网请求、横向溢出、重复 ID；禁 JS 正文可见、键盘与 301/404 通过。
   - 门禁 7：`deploy/quality_gate.py` axe critical/serious = 0（14 组合）、焦点/名称/reduced-motion、移动端 LCP 300–376ms / CLS 0 / TTFB 1–2.4ms、gzip 体积预算全部满足；`web/performance-budget.json` 已按当前构建冻结。
3. **门禁 8（本地真实 Nginx 沙箱演练）**：`deploy/drill_phase2.py` D1–D7 7/7 PASS（切流、坏制品/错配置阻断、手动与自动回滚、flock 并发、keep/prune、备份恢复）；`reports/phase2/drills/results.json`。
4. **原型第 4 轮盲测 P0/P1 修复与复验**（`docs/ui-review-2026-12-31-human-craft.md`、`docs/prototype-review-2026-12-31.md`）：
   - `design/assets/deck.css`：390 图表默认折叠、摘要可见、SVG 文字实际渲染 22px、表格显式滚动提示、`.dot-grid` 与 `.matrix-scroll-hint` 正常显示、移动端对比托盘移除按钮 44×44px、`.m-compare-card__name` 44px 热区。
   - 复验：`vm_review_flows.py` 47/47、`vm_review_scan.py` 28 组合 0 失败、`audit_ui_craft.py` 0 Error；390 实测可见 SVG 文字 ≥22px、可见链接/按钮 <44px 为 0、页面横向溢出为 0。
5. **生产制品移动端视觉复验**（`app-live/web/dist-artifact/site`，390×844 真实 Chromium）：
   - `rankings`：散点图默认折叠，展开后 328px 容器内横滚 760px，SVG 文字实际 22px，无页面溢出。
   - `car-detail`：默认七维条形图（`.radar-mobile-bars` 显示，SVG 雷达不显示），无 5–6px 文字。
   - `compare` / `matrix` / `items` / `market`：移动端专用重排视图生效，`matrix` 滚动提示可见，`dot-grid` 390 已隐藏（不出现塌陷空框）。
   - 代码：`web/src/pages/car-detail.tsx`、`web/src/pages/rankings.tsx`、`web/src/styles/deck/components.css`。
6. **浏览器门禁扩展与 WebKit 26 键盘 P1 修复**：`deploy/browser_check.py` 新增 `--engine chromium|webkit|firefox`，并移除 WebKit 专项“记录问题”豁免，恢复严格断言。`web/src/components/app-shell.tsx` 首页为 `a[href]` 显式 `tabIndex = 0`（WebKit 26 在 `<main tabindex="-1">` 前会跳过隐式可聚焦链接，导致 `#pick-input` ↔ `BODY` 循环）。实测 Chromium 145 与 WebKit 26 `browser_check` 8 页 × 4 视口 = 32 次、门禁 1–8 全通过。
7. **旧文档口径同步**：`docs/RELEASE-CHECKLIST.md` 重写为 `web/` 唯一官网 + `dp-v3.7-freeze-r1` 353/84/337/五档 + 腾讯云 Nginx 发布 + 门禁 1–8；`docs/implementation-architecture.md:16,:66,:222,:309,:425` 已同步为“workflow 与部署脚本已落地，真实 Actions 待 push 后验证”。
8. **CI 三引擎配置**：`.github/workflows/verify.yml` 门禁 6 已安装 `chromium webkit firefox` 并顺序执行三引擎 `browser_check`（尚未在 GitHub 实跑）。

## 2. 仍未闭环（阻断上线或有条件项）

1. **Firefox 本机 headless 无法启动（P1 环境限制，非代码问题）**：Playwright Firefox 146.0.1 在本机 macOS 以 100% CPU 挂起；实测 `MOZ_DISABLE_*_SANDBOX=1`、`MOZ_HEADLESS=1`、`LIBGL_ALWAYS_SOFTWARE=1`、`GALLIUM_DRIVER=llvmpipe`、`MOZ_WEBRENDER=0/1`、`firefox_user_prefs`（禁用硬件加速/软件 WebRender）及直接 `firefox --headless --screenshot` 均复现 `sandbox_extension_issue_file_to_process failed ... plugin-container.app: 1 (Operation not permitted)` 与 `RenderCompositorSWGL failed mapping default framebuffer`，启动超时。本机不能伪造 Firefox 通过；由 CI `ubuntu-latest` 执行：
   ```bash
   python -m playwright install --with-deps chromium webkit firefox
   python deploy/browser_check.py --artifact web/dist-artifact --nginx-bin "$(command -v nginx)" --engine firefox
   ```
   （`.github/workflows/verify.yml` 门禁 6 已配置上述命令，push 后在真实 Actions 验收；亦可真机 Firefox 补测。）
3. **human-craft-ui 第 5 轮盲测**：已修第 4 轮全部 2 P0 + 7 P1 并完成自动化复验，但尚未安排 3 位新隔离审查员复测（目标 0 P0/0 P1、综合 ≥9.0）。
4. **真实 CI 与生产外部依赖**：未 push 到远端，`.github/workflows/verify.yml`、`release.yml`、`rollback.yml` 未在 GitHub Actions 实际运行；腾讯云生产机 SSH 强制命令/最小权限账户、TLS/HSTS 证书与自动续期、COS 备份桶/KMS、监控与 HTTPS 探针、`production` Environment secrets/vars 均未配置验证。
5. **其他发布前补充验证**：VoiceOver/NVDA 实读、iOS/Android 真机、3–5 名目标用户任务测试、72 小时观察窗。
6. **真实 CI 与 iOS/Android Safari/Firefox 真机差异**：WebKit 26 桌面引擎已过门禁，仍建议真机复核键盘与读屏器表现。

## 3. 下一步（需授权的外部动作）

1. 由负责人授权后 `cd /Users/yelon/Documents/Valuemoto/app-live && git status --short --branch && git push -u origin release/phase2-preflight`，在 GitHub 开 PR 并触发 `verify.yml` 与 `release.yml` 的 `verify` job（含 Firefox `browser_check`），记录真实 CI 结果。
2. 真机 Safari/Firefox、VoiceOver/NVDA 与 3 位隔离审查员第 5 轮视觉盲测，3–5 名目标用户任务测试及 72 小时观察窗。
3. 配 `production` Environment（`DEPLOY_SSH_KEY`、`DEPLOY_KNOWN_HOSTS`、`DEPLOY_HOST`、`DEPLOY_USER`、`DEPLOY_PORT`、`SITE_BASE_URL`）与腾讯云 CVM/轻量 Nginx（强制命令 SSH、TLS/HSTS、COS/KMS 备份、监控与外部 HTTPS 探针），审批后触发 `release.yml` 执行门禁 8 生产发布与切换后 smoke；异常走 `rollback.yml`。
