# Valuemoto 阶段二多角色复评报告

- 日期：2026-12-31（本地时间）
- 范围：`app-live/`（`web/` 前端、`scoring/` 算法与发布、`deploy/` 平台脚本、`.github/workflows/`）
- 基线：`docs/implementation-architecture.md` v1.0（全员评审通过）
- 代码状态：detached HEAD `f1cb418851f1d247910bc07b647b72394b3b8084`，改动未 commit / push

## 1. 结论

**阶段二在本地与准生产模拟环境通过复评。** 附录 D 门禁 1–7 的本地等价执行全部通过，门禁 8 的候选发布、回滚与容灾演练 D1–D7 全部 PASS；生产环境（腾讯云）配置与真实 Actions 运行尚未执行，属于上线前外部依赖，不构成本轮代码侧遗留缺陷。

## 2. 执行过程与角色分工

流程：架构评审（v1.0 全员通过）→ 实现 → 测试 → 按角色复评。

本轮用户要求多角色协作，共派出 3 个团队成员 agent 与主线程并行：

| 角色 | 执行者 | 职责与产出 |
| --- | --- | --- |
| 后端 / 平台工程 | agent `backend_platform2` | 审阅 `deploy/` 加固项，修正回滚失败记录回归测试；`deploy/tests` 25 项通过 |
| 算法工程 | agent `algo_engineer2` | CRITIC 冻结指纹默认强制、provenance 刷新、`publish.py --verify` 失败关闭补强、v3.7 权重公式审计、阶段二契约测试重写；`scoring/tests` 68 项通过 |
| QA / 演练工程 | agent `qa_drills2` | 审阅并修复 `deploy/drill_phase2.py`，真实 Nginx 完成 D1–D7 演练并产出 `reports/phase2/drills/` |
| 前端 / UI、架构集成、CI | 主线程 | 修复 42 处无障碍问题直至 0；重写门禁 7 脚本的 LCP 采集与焦点/名称判定；接入 CI 门禁 7 与生产 smoke；汇总本报告 |

说明：首轮派出的 3 个角色 agent 因账号鉴权 401 未实际执行，重试派发后 3 席均正常完成；未影响交付范围。

## 3. 本轮修复清单

### 3.1 前端 / UI 无障碍（门禁 7 首轮 42 处 → 0）

- 根因：`styles/slate/design.css` 的 `html:root` 深色香槟金 token 优先级高于 `:root`，deck 奶油纸面上的 `text-foreground` / `text-muted-foreground` 解析成 `#F2EFE9` / `#A19C93`（对比度 1.06 / 2.22）。在 `styles/deck/tokens.css` 的 `[data-ui="deck"]` 作用域补 Tailwind/shadcn 语义色桥接与 slate 文本色重绑（muted 用 `--vm-ink-3`，各表面 ≥6:1）。
- `styles/deck/components.css` 重绑 `.chart-caption-note` 文本/链接颜色；对比槽位空位由 `<button>` 内嵌 `<Link>` 改为“卡片内按钮 + 独立链接行”，消除嵌套交互；`.picker` 由 `role="list"` 改为 `role="group"`。
- `pages/rankings.tsx`：`.r-dial` 补 `role="img"`；两张可交互 SVG 由 `role="img"` 改为 `role="group"`（子节点为可聚焦按钮）。
- `pages/method.tsx`：两个 `.table-wrap` 增加 `role="region"` + `aria-label` + `tabIndex={0}`，滚动区域可键盘访问。
- 焦点可见：三个输入框（`.pick__input` / `#site-q` / `#hero-q`）依赖包装层 `:focus-within` 焦点环；门禁改为“聚焦态 vs 失焦态”样式签名比对，避免误报并覆盖包装层焦点环。
- 门禁脚本 `deploy/quality_gate.py`：LCP/CLS 改用 Playwright `add_init_script` 注入（原 CDP 注入未生效，LCP 恒为 0）；可访问名称按 `aria-label` / `aria-labelledby` / `labels` / `title` / `textContent` / `alt` 计算，并用 `checkVisibility()` 排除闭合 `<details>` 内元素；`--write-budget` 仅在门禁全绿时写入基线。

### 3.2 算法与发布（agent `algo_engineer2`）

- `scoring/verification/critic-collinearity.py`：`--expect-*` 默认强制使用 `FROZEN_*` 四组摘要；仅 `--allow-unverified` 且未显式传参时可跳过；显式期望值不被吞掉；失败不写产物。重新生成 `scoring/verification/critic-v37-provenance.json`（`--check` 通过）。
- `scoring/release/publish.py --verify`：拒绝非零 `k3`；用发布内 `k-rules.yaml` 对快照执行 `validate_k_bindings`（删 `k_clause` 绑定即拒绝）；`k_effective` 校验 `k_clause` 一致性。
- 权重公式审计：v3.7 权重由 JSON 四位小数 `critic_weights` 重归一再按 70/30 与 v3.5 混合复现（最大误差 4.70e-5 个百分点，30 项 round(4) 全等）；用未舍入原始 CRITIC 权重混合最大误差 1.51e-3 个百分点，与 A.3 表述一致，已固化为审计用例。
- 重写 `scoring/tests/test_phase2_algo_contract.py`：337/16 覆盖与规范矩阵哈希、8 款 `k != 1` 条款绑定、5 类篡改失败、K3 不变性（353×5 注入 + `score.py` 全量批算）、权重与 K 规则摘要守恒。

### 3.3 平台与部署（agent `backend_platform2` 审阅确认）

- `rollback.py`：`build_id`（含 `previous` 文件来源）白名单 + 路径 containment + 符号链接校验；恢复失败记录 `restore_failed/restore_error`；锁仅关闭一次。
- `install_build.py`：首发 `nginx -t` 失败用占位配置并检查返回码；`site_conf` 临时文件 + `os.replace` 原子写；`TimeoutExpired` 走回滚；清理完整。
- `forced_deploy.py` / `unpack_artifact.py`：stdin 字节上限（默认 512MiB）与解压总字节/文件数上限，拒绝非普通文件、绝对路径、`..`、反斜杠、重复条目。
- `deploylib.py`：`safe_nginx_restore` 捕获链接/`nginx -t`/reload/版本轮询异常；`prune` 保护 `keep` 与上一版本并清理孤儿共享资产。
- 修复 `test_rollback_restore_failure_is_recorded_not_swallowed` 用例自身矛盾（假 nginx 恒失败）。

### 3.4 CI 接线（主线程）

- `.github/workflows/verify.yml`：新增门禁 7 job（真实 Nginx + Playwright + vendored axe-core），运行 `deploy/quality_gate.py --budget web/performance-budget.json`；PR、push main、`release.yml` 复用同一 `workflow_call`。
- `.github/workflows/release.yml`：部署后改为运行与候选相同的 `deploy/smoke.py --base-url ... --build-dir dist-artifact --expect-hsts`（门禁 8），不再仅比对 `build-info.json`。
- 三个 workflow 通过 YAML 解析校验（本地未在 GitHub 实际触发）。

### 3.5 QA 发布演练脚本（agent `qa_drills2`）

- `ensure_nginx_running`：首发前 `active.conf` 为空占位、端口不监听，改为以 Nginx master pid 存活为就绪条件。
- D4 自动回滚：期望旧版本改为“安装前活动构建”；新增 `OnlineFailureProxy`（透明转发真实 Nginx，仅在新构建在线时让 `/robots.txt` 返回 500），完整验证“候选通过 → 切流 → 在线 smoke 失败 → 自动回滚 → 复验通过”；修复代理端口字段冲突与请求头丢失（`Accept-Encoding: gzip`）。
- 仅改演练脚本，未改核心 deploy 脚本；临时沙箱已清理。

## 4. 门禁 1–8 复评矩阵（本地执行结果）

| # | 门禁 | 结果 | 证据 |
| --- | --- | --- | --- |
| 1 | 算法与 release 不可变性 | PASS | `scoring/tests` 68 tests OK；`publish.py --verify` 通过（353 款 / 84 车系 / 逐项明细 337 款）；`reconcile.py` 353 款逐车一致；CRITIC provenance `--check` 通过 |
| 2 | Web 数据契约 | PASS | `sync_release.mjs --check` 通过（dp-v3.7-freeze-r1；cars=353 trims=353）；`validate_data.mjs` 通过（cars=353 dims=7 items=30 leaderboard=58 specs=296）；`generate_site_model.py` 重生成前后哈希一致 |
| 3 | 静态质量 | PASS | `npm run lint`（仅既有 warning）；`tsc -b` 通过；`vitest` 23 文件 / 244 测试通过 |
| 4 | 完整构建与制品 | PASS | `build:site`：446 可索引页 + 404，496 文件，白名单 498 文件；`verify_artifact.py` 通过 |
| 5 | Nginx staging 静态爬取 | PASS | 446 规范页 / 925 内部链接 / 1133 重定向 / 2266 map 条目 / 12 条 404 路径 |
| 6 | 七类页 × 四视口 E2E | PASS | 8 页 × 4 视口 = 32 次；无 console/pageerror/hydration、失败资源、外网请求、横向溢出、重复 id；禁 JS 正文可见；键盘与 301/404 通过 |
| 7 | 无障碍与性能 | PASS | axe critical/serious = 0（7 页 × 2 视口 = 14 组合）；焦点/名称/reduced-motion 通过；移动端 LCP 312–432ms（≤2500）、CLS 0（≤0.1）、TTFB 1.3–2.1ms（≤500）；gzip 体积预算全部满足（首屏总量 309–339KB，最大单 JS chunk 164KB） |
| 8 | 发布 smoke 与回滚演练 | PASS（本地模拟） | `reports/phase2/drills/`：D1–D7 全部 PASS，含坏制品、错误配置、手动/自动回滚、flock 串行、keep/孤儿资产、备份恢复（2052 项逐文件校验 0 不符，本地 RTO 0.742s、RPO 窗口 0.001s）；生产环境 smoke 未执行 |

说明：附录 D 门禁 7 原文写 "Lighthouse mobile 基线"，本仓库未引入 Lighthouse CLI（避免额外依赖），由 `deploy/quality_gate.py` 通过 CDP 4x CPU + Fast 4G 模拟直接测 LCP/CLS/TTFB 与 gzip 预算，阈值与附录 D 一致。

### 4.1 发布与容灾演练结果（真实 Nginx，本机隔离沙箱）

| 场景 | 结果 | 耗时 (s) | 关键证据 |
| --- | --- | ---: | --- |
| D1 正常发布与切流 A→B | PASS | 0.85 | 首页/代表页 200、`/market` 301 保留 query、404/API 404、CSP/缓存/gzip、全量 smoke |
| D2 坏制品阻断 | PASS | 1.70 | 哈希篡改清理临时目录；模型版本剥离 / robots Allow All 被候选 smoke 拦截不切流；tar 路径穿越与符号链接被拒且无逃逸 |
| D3 错误 Nginx 配置阻断并恢复 | PASS | 1.30 | 生产 `nginx -t` 失败恢复旧构建并清理失败目录；候选 smoke 失败不切流 |
| D4 手动回滚 + 在线 smoke 失败自动回滚 | PASS | 2.89 | 手动回滚与自动回滚均复验回原构建 |
| D5 并发发布 flock 串行化 | PASS | 6.03 | 两真实进程临界区零重叠，均成功 |
| D6 `--keep=3` 与 30 天孤儿资产清理 | PASS | 6.50 | 6 次安装后保留 3 版，最老保留版仍可回滚；>31d 无引用资产清理、新鲜资产保留 |
| D7 备份与灾难恢复 | PASS | 2.64 | 2052 条目逐文件 SHA-256 零差异；本地 RTO 0.742s（目标 3600s）、RPO 窗口 0.001s（目标 86400s） |

## 5. 角色复评意见

| 角色 | 结论 | 意见摘要 |
| --- | --- | --- |
| 产品经理 | PASS | 7 类正式页与保留页均按原型口径落地（446 页）；release dp-v3.7-freeze-r1 353 款口径一致，不含 340 款/4 档旧口径；免责声明与方法披露可见；无 P0/P1 需求缺口 |
| UI 设计师 | PASS | 奶油纸面浅色主题在 7 页一致；本轮修复使正文/说明文字对比度达到 WCAG AA，不改变布局与视觉语言；空对比槽位结构变化不改变卡片样式；深色主题不在首期验收范围 |
| 架构师 | PASS | 静态优先、单一算法真源、不可变制品、原子切换与回滚、附录 A–D 契约均与实现一致；CI 已固化门禁 1–7 与生产随后 smoke；无新增运行时服务或额外费用 |
| 前端开发 | PASS | 无障碍 42→0；lint/tsc/244 项测试通过；重建确定性保持；其余交互回归由门禁 6/7 覆盖 |
| 后端 / 平台 | PASS | 发布脚本边界（路径穿越、回滚失败吞错、锁、stdin/解压上限、原子写、超时）已加固并有 25 项测试覆盖 |
| 算法工程师 | PASS | 冻结指纹默认强制、provenance 过期即失败、`--verify` 对 K3 与 K 条款绑定失败关闭、权重公式可复现并留有审计用例；68 项测试全绿 |
| QA / 测试 | PASS | 门禁 1–7 本地全绿；真实 Nginx 演练 D1–D7 全 PASS 且记录前后 build_id 与耗时；已记录未能本地覆盖的跨浏览器/真机/读屏器项 |
| 运维 / SRE | 有条件 PASS | 本地真实 Nginx 演练验证了切流、回滚、并发锁、保留策略与备份恢复；腾讯云生产机 SSH 强制命令、TLS/HSTS 证书、COS 备份桶/KMS、监控与外部探针须在上线前配置并复验 |

## 6. 未执行 / 待生产环境完成项

1. 未 commit / push 任何改动；工作区含本阶段全部新增与修改文件。
2. 未在 GitHub 实际触发 Actions；workflow 只完成本地 YAML 校验与等价命令执行。
3. 未部署腾讯云生产机：专用 SSH 部署/回滚账户与 `authorized_keys` 强制命令、安全组/防火墙、真实 TLS 证书自动续期与 HSTS 子域确认。
4. 未配置生产级备份与监控：COS 跨地域/跨账号私有备份桶、独立 KMS、30 日 + 12 月保留策略、25 小时无备份告警；腾讯云监控与外部 HTTPS 探针、告警联系人。
5. 跨浏览器（WebKit / Firefox）、读屏器与真机验收未执行，需在发布前补测或取得负责人书面豁免。

## 7. 相关产物索引

- `reports/phase2/quality-gate.json` — 门禁 7 明细（axe 计数、焦点/名称、LCP/CLS/TTFB、各页 gzip 体积）
- `web/performance-budget.json` — 冻结体积预算（首轮全绿构建锁定）
- `reports/phase2/drills/results.json` / `report.md` — D1–D7 演练结构化结果与报告
- `deploy/quality_gate.py` / `deploy/drill_phase2.py` — 门禁 7 与演练脚本
- `scoring/tests/test_phase2_algo_contract.py` / `scoring/tests/test_critic_provenance.py` — 阶段二算法契约与 provenance
- `.github/workflows/verify.yml` / `release.yml` — 门禁 1–7 与生产 smoke 接线
