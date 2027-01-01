# 实施架构基线（Implementation Architecture Baseline）

> 状态：全员评审通过 v1.0。产品、UI、架构、前端、后端、算法、测试、运维八类角色均已二次签收 PASS。  
> 权威顺序：`0.1 评审冻结决议` 优先于本文其他章节；附录 A–D 是冻结决议的可执行展开。  
> 范围：`app-live/` 中的 React/Vite 站点、Python 评分与发布管线、`releases/` 数据产物、GitHub 协作与腾讯云部署边界。  
> 评审原则：以仓库现状和共同确认的部署目标为依据；把“已有事实”“推荐决策”“待确认问题”分开写，不假设存在尚未建设的业务后端。

## 0. 结论摘要

1. **保持静态优先。** 上线形态是预渲染 HTML + 客户端 hydration 的静态站点，由腾讯云上的 Nginx 直接提供文件；不建设常驻应用服务器、数据库、Redis、账号系统或 API 网关。
2. **评分只有一个真源。** 所有分数、官方名次、价位档、R 档、门槛和“比同价位”只由 `scoring/` 生成；`web/` 只做搬运、展示、筛选、展示排序和格式化。展示层只读派生必须列入附录 B，禁止回写评分字段。
3. **发布单位不可变。** 评分发布以 `releases/<release_id>/` 为不可变单元；站点构建固定消费一个 `release_id`，并把该 release 的校验值、版本和页面 HTML/JS/CSS 一起打包。
4. **基线阶段不新增 API。** 站点数据随构建打入静态产物，没有运行时评分接口，也没有 `/api` 代理。将来若确需 API，必须单独过 ADR，不得在页面中先埋隐式依赖。
5. **GitHub 管代码与构建，腾讯云管运行与分发。** GitHub 是源码、评审、CI 和构建产物的来源；腾讯云 CVM/轻量应用服务器运行 Nginx，保存当前与历史静态构建并输出访问日志。生产服务器不拉源码构建，也不持有 GitHub 写入凭据。
6. **先把发布链做可靠，再考虑 CDN。** 初期以 Nginx 原子切换 + 不可变哈希资产缓存为主；COS/EdgeOne 或腾讯云 CDN 是流量与地域覆盖需要时的演进项，不阻塞首期上线。
7. **生产化组件已在仓库落地，真实 CI 与生产运行仍待外部验证。** `.github/workflows/`、`deploy/` 的 Nginx/部署/演练脚本已收编并在本地准生产环境通过门禁 1–8；GitHub Actions 与腾讯云生产环境尚未真实运行。

## 0.1 评审冻结决议

本节是全员评审后形成的执行决议。后文若与本节不一致，以本节为准。

| 决议项 | 冻结结论 |
| --- | --- |
| 产品范围 | 以 `design/` 的 7 个正式原型为本次迁移范围：首页、市场对比、车型详情、配置对比、方法披露、配置矩阵、搜索。`design/home-v6/` 仅作探索稿，不进入本次验收。 |
| 页面与路由 | `/`、`/rankings`（导航文案“市场对比”）、`/cars/:seriesSlug/:trimSlug`、`/compare`、`/method`、新增 `/matrix`、新增 `/search`。`/market` 301 到 `/rankings`；`/model`、`/k-rules`、`/series*` 继续保留并进入 sitemap，品牌统一为 Valuemoto。 |
| 数据口径 | 唯一生产 release 为 `dp-v3.7-freeze-r1`：353 款、84 车系、337 款有当前 30 项明细、16 款缺项，5 个价格带，5 个 R 档。价格带计数为 55 / 149 / 69 / 52 / 28；门槛为 ✅233 / ⚠️89 / ❌18 / null 13。原型中的 340 款、4 档、星级、推荐席字段不得进入 Web 生产数据。 |
| 算法边界 | Python `scoring/` 是评分唯一真源；K3 为 `not_landed` 且不影响分数、密度、R、名次和 R 档；8 款 `k != 1` 必须绑定 active 条款。前端只允许展示层只读派生（维度贡献、展示排序、同价位位置等），不得回写评分字段。 |
| 矩阵数据 | 矩阵直接消费生成期投影的 337 款逐项值；16 款缺项显示 `— / 无逐项证据`，不得在浏览器中按维度比例填充，也不得把展示折算表述为逐项实证。 |
| 技术路线 | 保留 React 19 + TypeScript + Vite 8 + React Router 7；不以 Astro 重写。客户端与预渲染共用同一 `AppTree`，以 `renderToString` 预渲染并 `hydrateRoot`。 |
| 设计系统 | 新视觉以 `design/assets/deck.css` 为真源，新增 `styles/deck/*`，在 `[data-ui="deck"]` 作用域及 `vm-*` 组件名前缀内生效；保留旧 Slate 测试和未迁移页，禁止直接全局覆盖。首期只验收奶油纸面浅色主题。 |
| 静态站点 | 首期不建设业务后端、数据库、账号或在线评分 API。站点构建期消费 release，腾讯云运行 Nginx 静态站点；`/api/*` 明确 404。 |
| 运行与发布 | GitHub 负责代码、CI 与制品；腾讯云单机 CVM/轻量服务器运行 Nginx。首期用 GitHub-hosted runner 构建，经 GitHub `production` Environment 显式批准后，以专用 SSH 用户和强制部署命令发布；不在生产机拉源码构建。COS 仅作为后续备选，不进入首期必选链路。 |
| 原子性 | GitHub Actions 使用发布并发组，生产机使用 `flock`；构建与回滚共用同一把锁。完整构建写入新 `build_id`，每版 Nginx server 配置直接引用本版绝对 `root` 并包含本版 CSP/重定向。以“临时链接 + 原子 rename”切换活动配置链接，随后 `nginx -t`、reload；旧 worker 保持旧配置旧构建，新 worker 使用新配置新构建。回滚切换同一活动配置链接并复验。 |
| 构建入口 | 新增 `npm run build:site`，按 `validate_data → Vite build → prerender → 冲突即失败的合并 → 产物/路由/SEO/哈希校验` 执行。当前 7 个目标页和保留业务页加入后应有 446 个可索引 HTML（353 车型 + 84 车系 + 9 个静态入口）与 1 个真实 `404.html`。 |
| 路由真源 | `route-manifest.mjs` 作为页面集合与 canonical 的单源；`App.tsx`、`router.ts`、`prerender.mjs`、`app-shell.tsx`、sitemap 与路由一致性测试必须全部从它派生或与它逐项对账。 |
| 重定向真源 | `web/scripts/generated/slug-redirects.tsv` 作为旧 slug 重定向权威数据，构建时生成 `_redirects` 与 Nginx `map/include`；生成器必须修复 8 条自环、压平链式跳转并拒绝重复源/空目标。未知路径返回真实 404，`/api/*` 404，目录 URL 统一尾斜杠规范。 |
| 版本绑定 | `sync_release.mjs` 必须显式接收 release 或读取受版本控制的 release lock，不得静默回退到硬编码 ID。构建时同时校验 manifest、results、weights、K 规则、snapshot、golden 摘要以及前端投影文件；部署 commit 与 release 的 `model_commit` 分开记录。 |
| CI 门禁 | PR 必过：算法单测、`publish.py --verify`、`reconcile.py`、数据校验与重生成无 diff、lint/类型/单测、`build:site`、446 路由/SEO/404/hydration 断言、静态爬取、七类页 E2E 与 axe。生产发布另必过：跨浏览器/真机或书面豁免、Lighthouse 预算、候选与切换后 smoke、回滚演练。 |
| 发布制品 | 制品采用白名单：HTML、哈希资源、sitemap、robots、redirect include、`build-info.json`；排除源码、source map、环境文件、仓库元数据、内部审计字段。`build-info.json` 记录 build/release/model/baseline/snapshot 版本、两部分 commit、构建时间、路由数和逐文件 SHA-256。 |
| 安全与隐私 | 首期移除 `a7s.ai` 第三方运行时脚本，E2E 断言无非预期外网请求；采用构建时生成的 CSP、HSTS、`X-Content-Type-Options`、`Referrer-Policy`、`frame-ancestors` 与权限策略。访问日志使用自定义 `log_format`，不记录 query string、Cookie、Authorization 或请求体。 |
| 可用性与恢复 | 单机首期承诺 best-effort 月度可用性 99.5%，恢复目标 RTO ≤ 60 分钟、RPO ≤ 24 小时；不宣称 99.9%。release 与构建可由 GitHub 重建，服务器配置与账单/监控配置纳入仓库或每日加密备份；保留最近 5 个已验证构建。 |
| 监控与成本 | 腾讯云监控 + 外部 HTTPS 探针覆盖首页、市场、代表车系/车型、方法、矩阵、搜索、301、404、TLS、磁盘、5xx 与版本一致性；证书在 30/14/7/1 天告警。首期月度基础设施预算上限设为 ¥300，超限需负责人批准。 |
| 运维制度 | Nginx/OpenSSL/OS 每月补丁窗口，严重 CVE 24 小时内修复；证书自动续期并双告警；日志 rotation 14 天、部署记录保留 180 天；资产清理按所有保留构建引用并集执行；上线前至少完成一次备份恢复、坏制品、错误配置和并发发布回滚演练。 |

### 0.2 首期实施顺序

1. 建立 `deck` token 与公共壳层，保持旧路由可构建。
2. 落 `build:site`、route manifest parity、重定向生成器和发布锁/部署脚本骨架。
3. 迁移首页、市场对比、详情、对比、方法五页。
4. 新增矩阵与搜索，完成 446 路由、sitemap、canonical、404 与移动视图。
5. 跑完 PR 门禁、生产发布门禁、备份恢复与回滚演练，再进入腾讯云灰度/上线。

## 1. 现状约束

### 1.1 已确认事实

| 领域 | 现状 | 对架构的约束 |
| --- | --- | --- |
| 前端 | `web/` 使用 React 19、TypeScript、Vite 8、React Router 7、Tailwind CSS 4；Vitest 覆盖数据契约与页面/组件逻辑 | 继续演进现有前端，不以 Astro/Next/SSR 框架重写；如未来更换渲染栈须单独立项 |
| 构建与预渲染 | `npm run build` 执行 `tsc -b && vite build`；随后运行 `web/scripts/prerender.mjs` 把各路由渲染到 `dist-prerender/`，与 `dist/` 合并；Nginx 的 `error_page 404 /404.html` 是预留的部署约定 | 发布产物不是单一 `dist/index.html`；CI 必须显式编排构建、预渲染、合并、校验和打包 |
| 静态资源与路由 | 页面内有预渲染 HTML、canonical、OG、JSON-LD、sitemap 和 404；旧 `/cars/:id`、`/trim/:legacySlug` 等重定向维护在 `web/public/_redirects` | `_redirects` 不是 Nginx 原生配置，发布时必须生成或校验等价的 Nginx 规则；不能把未知路由一律用 SPA fallback 返回 200 |
| 数据消费 | `web/src/lib/data.ts` 在构建期导入 `release.results.json`、`release.manifest.json` 和投影数据；当前没有浏览器端 `fetch`、后端接口或服务端数据库 | 站点运行时不依赖 API；release 数据与 JS 一起进入构建产物，回滚必须是“整站构建回滚”，不能只替换一份 JSON |
| 评分管线 | `scoring/engine/`、`scoring/baseline/`、`scoring/config/` 与 `scoring/release/publish.py` 负责计算、对账、绑定与发布；当前已产出 `releases/dp-v3.7-freeze-r1/` | Python 是评分唯一实现；Web 侧禁止恢复公式链、局部回归或手工派生表 |
| 发布门禁 | `publish.py` 校验工作树干净、版本绑定、哈希、计数、同名 release 拒绝覆盖，并内置官网 353 款 golden 全量对账；`--verify` 可重算校验 | CI 必须复用上述 CLI 作为硬门禁，不能另写一套“看起来等价”的检查 |
| 静态数据契约检验 | `web/scripts/sync_release.mjs` 校验 manifest 与 `results_sha256` 后原样拷入；`validate_data.mjs` 再核对 schema、投影值和发布原件；`release-consumption.test.ts` 断言前端不存在第二份评分实现 | 数据链条可以分层校验，但任何投影不得覆盖评分字段为另一套计算值 |
| 协作与托管 | 代码托管在 GitHub；`.github/workflows/{verify,release,rollback}.yml` 与 `deploy/` 脚本已收编；`site/` 仅作历史静态归档 | 待 push 后验证真实 CI/CD；`web/` 是唯一目标官网，`site/` 不再发布 |
| 文档口径 | `docs/architecture-design.md` 中的 Astro、在线 `/data/releases/` 拉取等属于设计建议；`docs/RELEASE-CHECKLIST.md` 已同步到 `web/` + 腾讯云口径 | 本草案吸收其“静态优先、单一评分真源、版本化、不可变发布”的原则，以当前 React/Vite、打包进站和腾讯云目标为准 |
| 安全与状态 | 站点现有持久状态只涉及浏览器本地主题/对比名单；公开页面不含用户账号或服务端个人数据；内部审计备注不能直接进入公开发布物 | 不需要会话、鉴权和业务数据库；内容脱敏与发布物白名单是安全边界的一部分 |

### 1.2 明确不存在的组件

下列组件当前不存在，也不在本草案首期中默认建设：

- 常驻业务后端、GraphQL/REST 服务、在线评分服务；
- 用户数据库、Redis、消息队列、对象存储业务桶；
- 登录注册、支付、在线询价、线索收集、评论社区；
- Kubernetes、容器编排、服务网格；
- 运行时动态拉取某个历史 release 并现场重算的“数据服务”。

任何一项若被提为新需求，应说明用户价值、数据合规和运维成本，并按新 ADR 评审。

## 2. 推荐运行架构

### 2.1 静态优先的服务形态

**推荐：腾讯云单台 CVM/轻量应用服务器 + Nginx 静态站点**，静态产物由 GitHub Actions 构建并受控发布。该方案满足当前规模、没有会话与实时写操作、运维面小。

运行边界如下：

| 层 | 选择 | 职责 |
| --- | --- | --- |
| 用户入口 | 域名 + TLS | 只开放 443（80 仅重定向 HTTPS） |
| 边缘层 | 首期不做强制 CDN | 域名 DNS 指向腾讯云；有跨地域访问或大流量证据后再引入 CDN |
| Web 服务 | Nginx | 提供预渲染 HTML、哈希静态资源、重定向、404、缓存头和访问日志 |
| 应用进程 | **无** | 不运行 Node/Python Web 进程 |
| 数据服务 | **无运行时服务** | 数据在构建期打包；发布归档保存在制品库/仓库，不要求公众可枚举访问 |
| 部署目录 | 腾讯云本机不可变构建目录 + 当前指针 | 新构建与旧构建共存，可原子切换与秒级回滚 |

`web/` 是带客户端 hydration 的预渲染应用，不应把它描述为“完全无 JavaScript”。首屏正文与 SEO 元信息来自静态 HTML，筛选、对比、主题、懒加载路由仍由浏览器执行；但不产生业务 API 请求。

### 2.2 部署拓扑

```mermaid
flowchart LR
    Dev["开发/算法/内容提交"] --> GH["GitHub 仓库<br/>代码、文档、releases 归档"]
    GH --> PR["Pull Request<br/>评审 + 必需检查"]
    PR --> CI["GitHub Actions<br/>评分测试/发布校验<br/>前端测试/构建/预渲染/打包"]
    CI --> ART["不可变构建制品<br/>校验和 + build metadata"]
    ART --> DEPLOY["受控发布任务<br/>人工批准生产"]
    DEPLOY -->|"受限 SSH / 强制部署命令"| HOST["腾讯云 CVM/轻量服务器"]

    subgraph TENCENT["腾讯云运行边界"]
        HOST --> NGINX["Nginx<br/>TLS / 路由 / 缓存头 / 日志"]
        NGINX --> HTML["活动配置绑定的 build_id<br/>预渲染 HTML + sitemap + 404"]
        NGINX --> ASSETS["共享不可变 assets<br/>带 content hash"]
        HOST --> BUILDS["历史 web-builds<br/>保留最近 N 版"]
        NGINX -.->|"可选演进"| CDN["CDN / EdgeOne<br/>同缓存策略"]
        HOST --> OBS["腾讯云监控 + 日志<br/>外部黑盒探测"]
    end

    CDN -.-> NGINX
    USER["访客浏览器"] -->|"HTTPS"| NGINX
    USER -.->|"启用 CDN 后"| CDN

    CI -->|"构建失败/门禁失败：阻断"| GH
```

发布传输基线已经冻结：GitHub-hosted runner 在 `production` Environment 获批后，经固定主机指纹的 SSH 连接调用专用部署用户的强制命令，从 stdin 接收白名单 tar 制品到暂存区，不开放 `scp`/`rsync`/sftp/端口转发；禁止 root、密码和交互式 shell，不向服务器发放 GitHub Token。COS 仅作为后续备选，不进入首期部署链路。

### 2.3 目录布局、原子发布与回滚

生产机布局固定如下。每次构建必须自包含 HTML、哈希资源、重定向/CSP 片段、Nginx 版本配置和构建元数据；Nginx 从共享内容寻址资产根服务 `/assets/`，以兼容切换前已打开页面的旧 chunk。共享资产只能安装已通过构建清单校验且摘要一致的文件，同名不同内容立即阻断：

```text
/srv/valuemoto/
├── web-builds/
│   └── <build_id>/
│       ├── site/                 # 完整站点副本（HTML、assets、sitemap、robots、404）与清单一致
│       ├── nginx/                # 本版本重定向 map/include、CSP/安全头和站点 server 片段
│       ├── manifest.sha256       # 逐文件 SHA-256
│       └── build-info.json       # 构建/发布/版本/路由/commit 元数据
├── assets/                       # Nginx 实际提供的共享 content-hash 资源根
├── previous                       # 上一个已验证 build_id，仅作回滚审计
└── backups/                      # 本地暂存，不作为唯一备份

/etc/valuemoto/nginx/
├── sites/<build_id>.conf         # 不可变生产 server 配置，直接绑定本版 root 与片段
├── active.conf -> sites/<build_id>.conf
└── nginx.conf                    # include active.conf 的主配置
```

**发布原子性：**

1. 在发布锁内把白名单制品解压到全新的 `web-builds/<build_id>/`，拒绝路径穿越，校验逐文件 SHA-256、必需文件、`build-info.json` 和 `release_id`。
2. 把构建内哈希资源写入 `/srv/valuemoto/assets/`；目标已存在时逐字节校验摘要，冲突即失败。随后在隔离 Nginx 实例上用同一模板的候选 root 和 `127.0.0.1:<port>` 执行候选 smoke；任何 301/404、SEO、资源、版本或 hydration 断言失败则不切流。
3. 将生产 server 配置安装到新的不可变路径 `/etc/valuemoto/nginx/sites/<build_id>.conf`；该配置直接写死本版 `root /srv/valuemoto/web-builds/<build_id>/site`，并 include 本版 CSP、安全头和重定向片段。它不引用 `current` 或可变的相邻构建配置。
4. 创建临时活动配置链接，再以原子 rename 切换到 `/etc/valuemoto/nginx/active.conf`。执行 `nginx -t`；失败则原子恢复上一链接且不 reload。成功后 reload，使 Nginx 新旧 worker 分别完整持有旧/新配置及对应 root。
5. 执行与候选相同的线上 smoke；失败时在锁内原子切回上一活动配置链接，`nginx -t`、reload 并复验。禁止用非原子的 `ln -sfn`，禁止先 reload 再切单独的内容指针。

**回滚：**

- 回滚对象是活动配置链接所绑定的完整站点构建，包括 HTML、assets、重定向/CSP/Nginx 片段和元数据，不是单独编辑某个 HTML 或 JSON；旧/新 worker 不会混用两版配置；
- 保留最近 5 个已验证构建及关联 release 元数据；资源只有在不被任何保留构建引用、且超过 30 天客户端缓冲期后才能清理，清理必须持同一发布锁；
- 评分回滚不修改旧 `release_id` 目录，而是重新部署曾引用该 release 的旧站点构建；
- 回滚后同样执行路由、重定向、404、资源、版本标识与页面 smoke test。

### 2.4 数据发布与站点构建的关系

数据发布和站点发布分开，但生产站点发布必须绑定数据发布：

1. `scoring/release/publish.py` 产出不可变 `releases/<release_id>/`；
2. 站点同步脚本按该目录校验并投影展示数据；
3. `vite build` 和 `prerender.mjs` 消费同一份构建期数据；
4. 部署制品写入 `release_id`、`model_version`、`baseline_version`、`data_snapshot_version`、Git commit、构建时间、制品哈希；
5. Nginx 不做数据拼接，也不会在同一 HTML 中混用两个 release 的结果。

由此产生的取舍是：**改数据必然重新构建并发布站点**。当前体量和更新频率下这可接受，而且比运行时跨文件加载更容易保证一致性与回滚。若未来采用拆分的版本化静态 JSON，须先补充“HTML 与 JSON 如何原子绑定、缓存如何失效”的 ADR。

### 2.5 是否需要轻量 API

**首期结论：不需要，不建设。**

当前查询、筛选、对比都在浏览器内对随包数据执行，页面没有写操作，也没有个性化服务端状态。引入轻量 API 会新增进程守护、限流、缓存失效、证书、日志脱敏和可用性责任，却不改善离线可发布性。

满足以下任一条件时才重新评估 API，并单独写 ADR：

- 数据集增大到首屏静态包不可接受，且静态分片 JSON 无法解决；
- 出现需要服务端保密的搜索、推荐或实时价格数据；
- 出现账号、收藏同步、线索或其他写操作；
- 静态数据发布无法满足合规隔离或访问控制。

如果只是搜索/筛选规模问题，优先顺序是：按 route/系列拆分静态 chunks → 预生成索引 JSON → 最后才是有边界的只读 API。首期 `robots.txt` 中的 `/api/`、`/admin/` 禁用声明可保留为防御性规则，但不得因此默建对应的服务。

### 2.6 Nginx、缓存与 CDN

**推荐 Nginx 基线规则：**

| 对象 | 缓存策略 | 原因 |
| --- | --- | --- |
| 带内容哈希的 `/assets/*` | `Cache-Control: public, max-age=31536000, immutable` | 从共享内容寻址根提供；文件内容变则文件名变，历史引用按保留构建并集与 30 天缓冲期清理 |
| 预渲染 HTML、`/`、车系/车型/方法页 | `Cache-Control: no-cache` 或短 `max-age` + ETag/Last-Modified，发布时配合 CDN purge | 必须及时指向包含同一 release 的新 HTML/JS；避免旧 HTML 配新资源语义漂移 |
| `sitemap.xml`、`robots.txt` | 短缓存，发布后刷新 | 与站内路由和规范域名保持一致 |
| `404.html` | 不缓存或短缓存，返回真实 404 状态 | 禁止软 404 被索引；保留 `noindex` |
| `/api/*` | 明确 404（或其他非代理拒绝） | 告知没有后端，避免误配代理或 SPA fallback 返回 200 |

**路由与重定向：**

- 权威源是 `web/scripts/generated/slug-redirects.tsv`；`npm run build:site` 从它生成 `_redirects` 和 Nginx `map/include`，并做“源路径 → 目标路径/状态码”全量对账。生成器必须拒绝自环、重复源和空目标，将可解析链压平为单跳 301，并保留查询串。
- 站内合法 HTML 优先按精确文件或目录索引命中；未知路径最终返回真实 404 与 `/404.html`。
- 规范域名、尾斜杠、canonical、sitemap 和重定向目标必须指向同一 HTTPS 域名；不在 Nginx、前端和 sitemap 中出现三套不同域名。
- Nginx 开启 HTTPS、HTTP/2、合理的压缩、安全响应头、访问日志与错误日志；CSP 在构建期生成，若使用内联脚本哈希，须在预渲染变动后自动刷新并与同版本 Nginx 片段一起校验和切换。

**CDN 结论：**

- 首期不做强制前置，Nginx 直接服务即可；腾讯云 CDN/EdgeOne 作为后续优化选项。
- 启用时沿用上表缓存策略；HTML/重定向/404 发布后执行 purge，哈希资源不 purge。
- 旧构建资源必须在回源侧保留，防止 CDN 边缘或用户标签页引用到已被删除的哈希文件。
- 如在中国大陆使用 CDN/自定义域名，需确认 ICP 备案、域名实名和证书归属；这是上线前置条件，不是技术自动完成项。

### 2.7 CI/CD、发布审批与回滚

已落地的最小 workflow 集合（push 后需在 GitHub Actions 实跑验证）：

| Workflow | 触发 | 门禁/动作 | 产物 |
| --- | --- | --- | --- |
| `verify.yml` | PR、push main | 评分单元/对账/发布校验；前端 lint、类型/单测、数据校验、构建、预渲染、链接与产物检查 | CI 日志；无生产访问权限 |
| `release.yml` | 手动 `workflow_dispatch` 或版本标签 | 在干净 checkout 重建并复验；打包不可变制品与校验和；经 GitHub `production` Environment 批准后部署 | 带 `build_id`/`release_id`/commit/校验和的制品 |
| `rollback.yml` | 手动、紧急 | 在共用发布锁内校验并原子切换到指定历史 `build_id`，同时恢复对应 Nginx/CSP/重定向片段，重载并做 smoke test；不重新构建 | 切换记录、耗时与验证结果 |

- 生产发布必须由 GitHub `production` Environment 显式人工批准，不采用默认通过，也不做“每次 push main 自动上线”；模型/数据变更必须经过显式 `release_id` 与批准。
- CI 构建在 GitHub，生产机不运行 `npm install`、不执行评分脚本；部署用户只拥有部署目录写权限与切换脚本权限。
- 切换前必须通过候选 smoke；切换后验证失败即自动回滚并告警；保留部署日志、GitHub run 链接、制品 SHA-256、前后 `build_id` 与 on-call 交接记录。

### 2.8 可观测性与安全基线

**可观测性（无业务后端，因此没有应用 APM/链路追踪）：**

- **外部可用性：** 腾讯云云监控或独立黑盒探测访问 `/`、`/rankings`、一个代表车系、一个代表车型、`/method`、一个 301、`/404` 和 `robots.txt`；触发 5xx、超时、TLS 证书到期告警。
- **Nginx 指标与日志：** 请求量、2xx/3xx/4xx/5xx、TTFB/响应时间、缓存命中（启用 CDN 后）、异常扫描；自定义 `log_format` 只记录 `$uri`，不记录 query string、Cookie、Authorization、请求体或不可信 `X-Forwarded-For` 链中的敏感值。访问日志保留 14 天，部署记录保留 180 天。
- **发布事件：** 每次发布记录 `build_id`、`release_id`、commit、操作者、approval、开始/结束时间、smoke 结果、回滚指针；通过 GitHub run 与服务器记录双向可追。
- **前端错误：** 首期不默认引入第三方埋点。需要时优先采用隐私最小化的错误聚合，先过数据合规评审；不得采集用户画像或本地对比内容。
- **指标目标：** 单机 best-effort 月度可用性 99.5%；RTO ≤ 60 分钟、RPO ≤ 24 小时；首页与七类目标页由外部 HTTPS 探针连续探测；证书在 30/14/7/1 天告警；候选和切换后 smoke 均须 100% 通过。

**安全：**

- 公网只开放 80/443 和受限 TCP 22。22 的安全组只允许固定的运维堡垒地址，以及由定时任务从 GitHub Meta API `actions` IPv4 出口段同步的最小地址集；同步失败保持旧表并使 GitHub 部署失败关闭，紧急部署走固定堡垒。SSH 仅接受强制部署连接：固定主机指纹、专用非 root 用户、`authorized_keys` 强制命令、命令白名单、最小 sudo、禁用 PTY/端口转发与密码登录；生产机不持 GitHub 写权限，密钥按周期轮换。
- 构建与发布凭据仅存 GitHub Environment secrets 或云侧最小权限角色；不进入仓库、不进前端 bundle、不写 `VITE_*`。
- 部署密钥按环境隔离、定期轮换；部署用户命令和目录权限最小化；主机密钥固定校验。
- 所有公开发布内容先经过“公开内容白名单/脱敏”检查，尤其要防止内部底稿、审计注记、未授权第三方原文进入预渲染 HTML 或 JSON。
- 使用锁文件和固定运行时主版本；OS、Nginx、OpenSSL 每月补丁窗口，严重 CVE 24 小时内响应，升级前快照并按本文件流程回退。
- 构建期生成 CSP、HSTS、`X-Content-Type-Options`、`Referrer-Policy`、`frame-ancestors` 与权限策略；关闭版本号与目录列表，禁止隐藏文件暴露。

## 3. 职责边界与数据契约

### 3.1 唯一职责矩阵

| 能力 | 唯一负责方 | 允许的消费者 | 禁止的重复实现 |
| --- | --- | --- | --- |
| 评分公式、权重、K 规则、门槛、局部基准、档位、全榜排序 | `scoring/`（Python） | 发布产物、测试、文档 | TypeScript 或浏览器重算评分 |
| 发布元数据、哈希与 golden 对账 | `scoring/release/` | 站点构建、CI、审计 | 手工改 manifest、覆盖旧 release |
| 站点展示元数据（名称、亮点、可公开备注、slug、seed 等） | `web/scripts/seeds/` 与生成器 | `web/` | 在 seed 中写另一套评分字段 |
| 预渲染、路由、SEO 元信息、筛选/排序展示 | `web/src/`、`web/scripts/` | 静态构建 | 在生产机或 Nginx 运行时计算评分 |
| 制品打包、Nginx、发布、回滚、探测 | 部署配置与 CI/CD（待建） | 运维 | 直接编辑线上构建目录或手改 HTML |

### 3.2 Release 数据契约

`releases/<release_id>/` 至少包含并对外可引用的不可变文件：`manifest.json`、`results.json`、`snapshot.yaml`、`weights.yaml`、`k-rules.yaml`。发布以以下字段建立可追溯链：

| 类别 | 字段示例 | 契约 |
| --- | --- | --- |
| 发布身份 | `release_id` | 唯一、不可复用；目录名与结果内值一致；站点构建只能引用一个 |
| 版本绑定 | `model_version`、`baseline_version`、`data_snapshot_version`、`price_check_date`、`model_commit`、`generator_version` | manifest、results、weights、snapshot 与投影文件一致；部署 commit 另记 build-info。当前 frozen release 的 `anchor` 不在 manifest/results 中：权威值来自 release `weights.yaml` 的 `0.27`，由 `weights_sha256` 绑定，并要求 `cars-slim.json`、`score-intros.json` 与方法页读取同一值；不得因 manifest 无 anchor 而拒绝该合法 release |
| 完整性 | `results_sha256`、`weights_sha256`、`k_rules_sha256`、`dataset_snapshot_sha256`、`golden_sha256`、计数 | 站点同步和 CI 重新校验；`weights.json`、`cars-slim.json`/`score-intros.json` 的 anchor 与 `k-rules.json` 必须追溯本项目 release |
| 行身份 | `id`、`trim_slug`、`series_slug`、`name` | `id`/`trim_slug` 唯一，能与站点展示 seed 对齐 |
| 输入与计算展示 | `p0`、`k`、`k_effective`、`k_clause`、`dims`、`equivalent`、`paper_density`、`density`、`r` | 直接使用发布数值；保留未舍入原值，只在展示层按规则舍入 |
| 派生与分类 | `local_typical_density`、`vs_same_price`、`rank`、`price_band*`、`r_band*`、`gate` | 发布端定义口径；Web 只读不改，不复算并列或档位 |

**契约规则：**

1. **只消费产物。** 站点构建的数值来源是 release 文件；生成器只能搬运、投影、补齐展示元数据，不能产生第二套分值。
2. **兼容演进。** 新字段优先增量添加；改名、删除或语义改变要有契约版本/兼容窗口，并同步 Python、投影脚本、TypeScript 类型和测试。当前手写 TS 类型作为首期实现；schema 生成类型列为后续演进项。
3. **版本一体。** 页面显示的版本、方法页权重/K 规则、预渲染与客户端运行数据必须来自同一 `release_id`；验收以 manifest 与页面版本标识逐项一致为准。
4. **不可变归档。** 修数必须发布新 `release_id`，不覆盖旧记录；回滚通过引用旧构建/旧 release，不篡改历史。
5. **公开内容最小化。** 面向用户的版本注意与内部审计注记必须在数据/生成阶段分离；静态发布无访问控制，任何进入 HTML/JSON 的内容都视为公开。
6. **不绑定单版常量。** `generate_site_catalog.py`、`validate_data.mjs`、`gate-flags.ts` 等不得以固定 353/84/337/233/89/18 拒绝合法的下一版 release；阈值、ID 集合和展示统计必须从当前 manifest/results 派生，或作为显式按 `release_id` 绑定的 verifier fixture。

## 4. 目录与模块边界、环境变量与发布流程

### 4.1 目录职责

```text
app-live/
├── scoring/
│   ├── engine/          # 唯一评分公式/门槛/K 核心
│   ├── baseline/        # 局部基准独立实现
│   ├── config/          # 权重与 K 规则
│   ├── inputs/          # 输入快照与待补登记
│   ├── tests/           # Python 单元、golden、发布/对账测试
│   ├── verification/    # 验证脚本与产物
│   └── release/         # 不可变发布、reconcile、release.yaml
├── releases/            # 只读发布归档；发布产物真源
├── web/
│   ├── src/             # 页面、组件、路由、数据消费与展示逻辑
│   ├── scripts/         # 同步/校验/预渲染/种子投影；禁止评分实现
│   ├── public/          # 静态种子与必要静态资源；生成的 robots/sitemap/redirect 不以此处手写副本为准
│   └── package.json     # 前端构建与测试入口
├── site/                # 历史静态站，只读归档，不作为第二线上官网
├── docs/                # 方法、发布清单、架构与本草案
├── .github/             # 模板与 workflows（verify/release/rollback，真实 CI 待 push 后验证）
└── deploy/              # 待建：Nginx 模板、打包、强制部署、原子切换与回滚脚本
```

模块规则：

- `scoring/` 不依赖 `web/`；`web/` 不得 import `scoring/engine`；
- 只有发布产物的公开副本进入 `web/src/data/`，生成文件应可重复生成并在 diff 中可审；
- 页面/组件不自行拼接 release 路径或复制评分规则；统一经数据层与生成器；
- 部署配置、Nginx 模板和回滚脚本必须进仓库并可代码评审，不能继续只存在于某台服务器或本机临时目录；
- `site/` 与 `docs/coverage-audit-340.md` 标记为历史归档，不作为当前发布或覆盖真源；首期不删除历史资料。

### 4.2 环境变量与密钥策略

| 名称/类别 | 使用位置 | 是否保密 | 策略 |
| --- | --- | --- | --- |
| 站点规范域名/基础 URL | 构建期（当前在 `src/lib/route-manifest.mjs` 中定义） | 否 | 受校验的单一构建配置，驱动 canonical/sitemap/robots/OG；域名变更须同步校验 |
| `NODE_ENV` 等构建运行参数 | CI/本地 | 否 | 固定版本，不承载秘密 |
| GitHub Actions `production` Environment | GitHub | 否（审批边界） | 生产发布需审批；部署凭据只绑定该环境 |
| 腾讯云主机地址、部署用户名、已知主机指纹 | GitHub secrets/vars | 地址可按环境管理；指纹/密钥按秘密 | 不写入前端；不输出到公开日志 |
| SSH 部署私钥、主机与固定指纹 | GitHub `production` Environment secrets/vars | 是 | 最小权限、专用用户、强制命令、按环境隔离、可轮换；禁止复用个人密钥 |
| 评分/生成脚本 | 本地或 CI | 当前无业务密钥 | 评分不调用外部付费 API；若未来接入，凭据另设 Environment 且不进入 release 公开文件 |

硬规则：任何以 `VITE_` 暴露给客户端的内容都按公开信息处理，禁止放密钥；发布制品中不得包含 `.env`、私钥、内部底稿或服务器路径信息。

### 4.3 目标发布流程

```mermaid
sequenceDiagram
    participant A as 算法/数据维护者
    participant G as GitHub PR + Actions
    participant W as Web 维护者
    participant P as 生产审批人
    participant T as 腾讯云 Nginx

    A->>G: 提交评分/配置/输入变更
    G->>G: scoring 测试 + publish --verify + reconcile
    A->>G: 合并新不可变 releases/<release_id>
    W->>G: 站点固定 --release 并生成/校验/测试/构建/预渲染
    G->>G: 校验数据契约、路由、链接、重定向映射、制品 SHA-256
    G->>P: 提交制品与发布说明（build_id + release_id + commit）
    P-->>G: 批准生产发布
    G->>T: 经强制部署命令上传白名单制品
    G->>T: 解包到新 build_id、校验清单并跑候选 smoke
    G->>T: 安装版本化 assets 与该 build_id 的 Nginx 配置
    G->>T: 原子 rename 活动配置链接、nginx -t、reload
    G->>T: 线上 smoke；失败则持锁切回上一活动配置并复验
```

关键点：

- 发布说明至少写明 `build_id`、`release_id`、`model_version`、`baseline_version`、`data_snapshot_version`、代码 commit、测试结果、变更摘要；
- 评分变更与站点构建可以分两个 PR 完成，但生产部署只能引用已经通过校验且已归档的 release；
- 重跑构建必须指向同一 release 和同一 commit；任何数据/展示差异都要可解释；
- 生产切换前确认候选构建自包含全部 assets，且保留窗口内的旧构建仍完整；清理候选时只处理不在任何保留构建引用中的资源。

## 5. 分阶段计划与准出条件

### 阶段 0：架构决策与边界冻结

**工作**

- 产品、UI、架构、前端、后端、算法、测试、运维八类角色评审 `0.1` 与本文件；
- 逐项签收附录 A–D 的数据、制品、CI 与运维边界；
- 指定算法发布人、前端发布人、生产审批人与回滚决策人（角色可兼任，但审批记录必须可追）。

**准出条件**

- 八类角色全部 PASS，文档状态改为“全员评审通过”，无未关闭架构阻断项；
- 生产域名、腾讯云账号/地域、部署凭据等上线输入单列在上线检查表中，不反向阻塞代码实施；
- 所有角色同意首期“无业务后端、无 API、静态发布”和冻结的 SSH 发布基线。

### 阶段 1：前端迁移与构建生产化

**工作**

- 将运行口径从旧 `site/`/演示页面收口到 `web/`；保留并校验必要旧 URL 301；
- 把 release 同步 → 生成 → 测试 → Vite build → prerender → 合并 → 打包串成一条可重复执行的命令；
- 将页面中硬编码的版本/域名/计数改为从 manifest 或构建配置读取；
- 保证公开备注与内部审计内容分离，清理构建产物中的内部信息。

**准出条件**

- 在干净环境可按文档一键构建；同一 commit + release 产生相同页面路由集合与资源清单（构建时间戳可排除）；
- `dist/` + `dist-prerender/` 合并规则明确，无缺页、重复 `index.html` 覆盖或错误 200 fallback；
- 所有预渲染页有且只有一个 canonical、正确 title/OG/JSON-LD；404 为真实 404 且 noindex；
- 数据契约测试、生成器校验与版本标识全部通过；站点源码中无第二份评分实现；
- 旧 URL 重定向清单与 Nginx 生成规则可逐项对账。

### 阶段 2：服务端与算法验证

**前置：** 阶段 0 架构已全员通过。先实现、再测试、再按角色复评；架构未批准时不得编写服务端、算法或部署实现。

**工作**

- 算法侧补齐 release schema/权重与 K 规则摘要、CRITIC provenance、K3 不变性、缺项集合和展示派生契约的实现与负向测试；
- 平台侧实现白名单制品、`build-info.json`、固定指纹 SSH 强制部署、`flock`、原子 rename、Nginx/CSP/redirect 随版本切换和回滚；
- 在准生产环境搭建 Nginx、TLS、目录布局、发布用户、防火墙、日志和监控，完成备份恢复演练；
- CI 运行 Python 全部测试、`publish.py --verify`、`reconcile.py` 与发布门禁；
- 验证 Python 唯一真源与 Web 消费值逐车一致、版本字段一致；
- 演练跨目录发布、历史资源保留、回滚与失败构建阻断。

**准出条件**

- 准生产环境不暴露数据库/应用进程/管理入口，`/api/*` 返回 404；
- 所有活动与历史 release 通过 `publish.py --verify` 和 `reconcile.py --release`；旧 release diff 必须为空；哈希不符/缺车/篡改数据会阻断；
- K3 注入不变性、8 款 K 条款、权重/K 规则摘要、CRITIC 复现与 337/16 覆盖断言全绿；
- Nginx 缓存头、重定向、压缩、安全头与 404 行为通过自动检查；
- 至少完成一次备份恢复、坏制品、错误 Nginx 配置、并发发布和“切换后回滚”演练；
- 发布机无 GitHub 写权限，密钥最小权限并通过轮换测试。

**实施状态（2026-12-31，本地与准生产模拟验证）：**

- 算法契约与发布真源：`scoring/tests` 68 项全绿（含 CRITIC provenance 7 项、阶段二契约 7 项）；`publish.py --verify` 与 `reconcile.py --release` 通过（353 款 / 84 车系 / 337 逐项明细）。
- 平台与门禁：`deploy/tests` 25 项全绿；真实 Nginx 静态爬取（门禁 5）、Playwright 8 页 × 4 视口（门禁 6）、axe + 移动端 LCP/CLS/TTFB + gzip 预算（门禁 7）全部通过；`web/performance-budget.json` 已按真实构建冻结。
- 发布演练：`deploy/drill_phase2.py` 在隔离沙箱用真实 Nginx 跑通 D1–D7（正常切流、坏制品阻断、错误配置阻断并恢复、手动与自动回滚、flock 并发串行、`--keep` 与孤儿资产保护、备份恢复 RTO/RPO 实测），见 `reports/phase2/drills/`。
- CI：`.github/workflows/verify.yml` 已含门禁 1–7（门禁 6 覆盖 Chromium/WebKit/Firefox 三引擎）；`release.yml` 切换后复用与候选相同的 `deploy/smoke.py --build-dir dist-artifact`（门禁 8）；`rollback.yml` 保留。
- human-craft-ui 第 5 轮采用匿名 A/B、3 位隔离审查员逐轮复测；最终结果、完整修复轨迹与验证边界见 `docs/ui-review-2027-01-01-round5-human-craft.md`，验收状态与本轮本地复验结果见 `docs/PRELAUNCH-ACCEPTANCE-2027-01-01.md`。
- 尚未执行（需生产环境 / 审批 / 额外资源）：腾讯云生产机 SSH 强制命令与最小权限账户、真实 TLS/HSTS 证书、COS 跨地域/跨账号备份桶与 KMS、腾讯云监控与外部 HTTPS 探针、GitHub Actions 真实运行、真机/读屏器人工验收。

### 阶段 3：测试分层与上线前验收

**工作**

- 固化附录 D 的八道 CI/发布门禁，明确 PR 必过与生产发布必过；
- 浏览器覆盖 7 类目标页与保留路由：首页、市场对比、车型详情、配置对比、方法披露、配置矩阵、搜索，另加车系/旧路由、404/301；
- 覆盖 1440×900、1024×768、768×1024、390×844 四视口，以及移动端/键盘/焦点可见、粗指针 44px 热区、可访问名称、对比 URL 本地状态和横向溢出；
- 检查主要报告中的 P1 回归项与内部备注脱敏样本；
- 固化性能预算（首屏体积、LCP/CLS/TTFB）与无障碍/链接门禁。

**准出条件**

- 八道门禁按附录 D 分级全绿；任何评分/契约/构建门禁失败不得合并或发布；
- 关键流程 E2E 通过，控制台错误、坏图、断链、非预期重定向为 0；
- 已确认的 P1 问题关闭并有自动化或固定样本回归；
- Chromium PR 必过；WebKit/Firefox、读屏器与真机在发布前通过，或将负责人书面豁免归档，不得只写“抽检”而无判定；
- 备份与回滚演练结果、性能报告、无障碍结果随发布评审归档。

### 阶段 4：上线与观察

**工作**

- 预热/配置 DNS 与 TLS，按低 TTL 切换流量；先部署候选再切生产；
- 执行生产 smoke、探测、日志与监控巡检；
- 发布上线说明、回滚入口、责任人和故障沟通模板；
- 观察期结束后复盘并决定是否引入 CDN、RUM 或进一步自动化。

**准出条件**

- 主要路由、代表车型、旧 URL 301、404、sitemap、robots 线上全部通过；
- 发布制品版本与线上版本标识一致，无 5xx/证书/缓存异常；
- 监控与告警可达责任人，回滚在演练时限内可完成；
- 连续观察窗（建议至少 72 小时）无 P0/P1 回归，发布记录与 runbook 完整。

## 6. 架构决策记录（ADR）

### ADR-01：静态优先，预渲染 + hydration

- **状态：** 已通过（Accepted）。
- **背景：** 内容以公开数据阅读/比较为主，无登录、交易、实时写操作；已有 React/Vite 实现与预渲染脚本。
- **决策：** 继续使用 `web/` 的 Vite 构建与 `prerender.mjs` 预渲染，Nginx 提供静态 HTML/资源；客户端只处理交互状态和展示。
- **后果：** 运维面小、可审计、易回滚；数据变更需整站重建；旧的“纯 SPA 空 HTML”与“Astro 重写”均不作为首期方案。
- **被否决方案：** 常驻 Node SSR（无收益且增攻击面）、迁移 Astro（成本大且与现成实现冲突）、运行时动态取数（缓存和版本一致性复杂）。

### ADR-02：评分数据版本化且不可变

- **状态：** 已通过（Accepted）。
- **决策：** Python `scoring/` 是评分唯一实现；每次发布生成新的不可变 `releases/<release_id>/`，以 manifest + 哈希 + golden 对账固定；站点构建只引用一个 release，修数必须发新 release。
- **后果：** 可复现、可追溯、可审计；历史归档占用存储；发布流程有额外步骤但能阻止静默漂移。
- **被否决方案：** 在 `web/src/data` 原地改数、DB 覆盖更新、多份 TS/Python 评分实现。

### ADR-03：API 边界——首期零业务 API

- **状态：** 已通过（Accepted）。
- **决策：** 不建业务后端、不建 `/api`、不做运行时评分；浏览器只读构建期打包的数据。引入 API 必须有新需求证据、独立 ADR、认证/限流/观测/合规方案。
- **后果：** 首期简单、低成本；数据更新是构建周期而非实时；未来若扩展，API 必须与静态层清晰解耦，不能偷偷成为页面运行前提。
- **被否决方案：** 先建“轻量 API”备用、把对比/收藏存云端、前端直连评分服务。

### ADR-04：部署平台边界——GitHub 构建、腾讯云运行

- **状态：** 已通过（Accepted）。
- **决策：** 代码、PR、CI、制品与审批在 GitHub；运行由腾讯云单机 CVM 或轻量服务器上的 Nginx 承载，服务器不构建、不持 GitHub 写权限；首期经 `production` 人工批准后使用固定指纹 SSH 与专用用户的强制部署命令，COS/CDN 不进入首期必选链路。
- **后果：** 责任边界清晰，构建可重放；平台需维护受限 SSH 通道、密钥轮换、`flock` 原子切换和回滚。单机只承诺 best-effort 99.5%，不宣称 99.9%。
- **被否决方案：** 生产机 `git pull && build`（不可审计且依赖漂移）、只依赖 GitHub Pages（与腾讯云目标不符）、直接上 K8s（过度设计）。

### ADR-05：测试分层与发布门禁

- **状态：** 已通过（Accepted）。
- **决策：** 固定附录 D 的八道门禁：算法与 release 不可变性、Web 数据契约、静态质量、完整构建产物、Nginx 静态爬取、七类页四视口 E2E、axe/性能、候选/切换后 smoke 与回滚演练。PR 必过 1–7，生产发布必过 1–8。
- **后果：** 反馈清晰、能定位问题在算法、数据契约、前端还是部署；测试维护成本上升，需按风险分层而不是堆重复用例。不能以截图、构建成功或单个 `vite preview` 代替真实 Nginx 门禁。
- **被否决方案：** 只靠人工截图、只测构建成功、用 E2E 替代数据对账、跳过回滚验证。

### ADR-06：可观测性以黑盒可用性 + 日志 + 发布元数据为主

- **状态：** 已通过（Accepted）。
- **决策：** 无后端 APM/链路追踪；以腾讯云监控、Nginx 日志、外部关键路由探测、证书告警、GitHub Actions 发布记录和 `build_id`/`release_id` 对照作为基线。第三方 RUM/错误平台须单独评估隐私与合规后再启用。
- **后果：** 成本低、隐私风险小、能覆盖静态站主要故障；前端白屏/JS 错误只能通过 smoke/E2E 和后续受控错误上报覆盖，需承认这一盲区。
- **被否决方案：** 默认全量客户端埋点、部署日志不落盘、只看服务器是否 ping 通而不检查内容与版本。

## 7. 已冻结决定与上线输入

原 12 个架构问题已经关闭；下表不再要求团队重新选型。上线所需的账号、域名和凭据属于部署输入，不阻塞前端或服务端代码实施。

| # | 已冻结决定 | 责任角色 |
| --- | --- | --- |
| 1 | `web/` 是唯一目标官网；`site/` 和 340/83/四档审计只读归档 | 产品/前端 |
| 2 | 单台腾讯云 CVM 或轻量服务器 + Nginx；首期 CDN/COS 非必选 | 架构/运维 |
| 3 | GitHub Actions 构建，`production` Environment 人工批准，固定指纹 SSH 强制部署 | 架构/运维/安全 |
| 4 | 首期零业务后端、零 API、零数据库；release 随站点构建打包 | 产品/架构/后端 |
| 5 | 唯一生产 release 为 `dp-v3.7-freeze-r1`，绑定模型 `v3.7` 与 `local-baseline-v1` | 算法/产品 |
| 6 | 保留最近 5 个已验证构建；旧 release 不可变且永久留档；资源清理按保留构建引用并集 | 算法/运维 |
| 7 | PR 必过附录 D 门禁 1–7；生产发布另过门禁 8 和切换后 smoke | QA/架构 |
| 8 | 首期只验收奶油纸面浅色主题，七类原型页和旧保留路由均可访问 | 产品/UI |
| 9 | 单机 best-effort 99.5%、RTO ≤ 60 分钟、RPO ≤ 24 小时；月度预算上限 ¥300 | 产品/运维 |
| 10 | 首期无第三方运行时脚本/RUM；使用腾讯云监控、Nginx 日志与外部黑盒探测 | 安全/运维 |
| 11 | 重定向以 `slug-redirects.tsv` 为源；未知路径真实 404；`/api/*` 404 | 前端/运维 |
| 12 | 公开备注与内部审计字段分离，制品采用白名单；任何 HTML/JSON 均视为公开 | 内容/算法/安全 |

上线前仍须由运维/负责人向 CI 提供、但不需要改架构的事实输入：生产规范域名、腾讯云账号与地域、实例规格、DNS/ICP 与证书归属、固定主机指纹和部署密钥、告警联系人。无法取得这些输入时，代码、测试和准生产演练仍继续，只有生产发布被阻断。

## 8. 评审与实施准出

八类角色已完成二次签收，架构基线生效。现按 `0.2` 顺序实施；任何范围变化、技术路线变化或新增服务必须追加 ADR，不得在实现中静默偏离本基线。

## 附录 A：算法与发布数据冻结矩阵

本附录绑定 `releases/dp-v3.7-freeze-r1/`，是 `0.1` 中数据口径的验收清单。

### A.1 Release 身份与完整性

| 字段 | 冻结值 / 规则 |
| --- | --- |
| release / model / baseline | `dp-v3.7-freeze-r1` / `v3.7` / `local-baseline-v1` |
| snapshot | `production-353-2026-12-05`，价格核验日 `2026-12-05` |
| `model_commit` | `f6a2047bd0043525a90561c52b9948f44f97c242`；build-info 另记实际部署 commit |
| `results_sha256` | `aeb24f670957b798a838b9dce9a1d239ea41c3b34cd1fdf3434614a808dffc8e` |
| `weights_sha256` | `4c08a29d3f69fa1f3f4a5107406ca012ce6d61e5887b6797e441819039305a4b` |
| `k_rules_sha256` | `49c9ffb79dd67e59b4f89e5dac24c2fbe2a4e30a87b4e4bd841e0b7a217f2a7f` |
| `dataset_snapshot_sha256` | `2525e60f46b1a06bbf629c9e024dc4e9fd3f170206dbd963b10f4f3d49e06308` |
| `golden_sha256` | `a183c80600810aa99ec6a35adc8a7e38c42597b19047a3cee1784ff77dcd5f99` |
| 生成器 | `0.6.0`；发布校验不得使用 `--allow-dirty` |

### A.2 规模与分类

- 规模：353 款、84 车系；337 款有当前 v3.7 三十项逐项明细，16 款缺项。
- 五档价位（左闭右开）：`lt10` `p0<10`「10 万以下」55；`10to15` `10≤p0<15`「10 – 15 万」149；`15to20` `15≤p0<20`「15 – 20 万」69；`20to30` `20≤p0<30`「20 – 30 万」52；`gte30` `p0≥30`「30 万以上」28。
- 五档 R：`super` 超值区 `R≥1.25` 32；`excellent` 优秀 `1.10≤R<1.25` 37；`normal` 正常 `0.95≤R<1.10` 79；`low` 偏低 `0.80≤R<0.95` 89；`floor` 低配感 `R<0.80` 116。
- 门槛：`✅` 233；`⚠️` 89；`❌` 18；`null` 13。❌ 只标注，不改分、不改官方名次，18 款均须保留连续有效的 `rank`。
- 官方 `rank` 为 1–353 唯一连续排名：按未舍入 `r` 降序，`r` 完全相等时按行 `id`（缺省 `trim_slug`，再缺省 `name`）字典序升序破平局；`pct`、`band_n` 是发布端明确标注的 `display_only`。当前 frozen release 中 `primary_sort=vs_same_price` 是历史兼容元数据，不能用于重排官方名次；后续 release schema 须修正该字段语义，读取当前 release 时以 `rank` 与 R 排序断言为准。
- `k != 1` 共 8 款，每款必须有 active `k_clause`；实际生效值使用逐车 `k_effective`，不得从条款说明 factor 重新合成。
- `K3=not_landed`、`k3=0`，不得进入乘法链或 `molecularDeduction`；向 K3 注入不同测试值后，`paper_density`、`density`、`r`、`rank` 和 `r_band` 必须完全不变。

### A.3 公式、权重与基准

`30 项分 → 维度分 → 配置当量 ÷ P0 → ×K 生效值 → ÷0.27 → R`；锚点固定为 `0.27`，不随 v3.7 权重重标。

| 维度 | 权重 | 对应 30 项权重（见 release `weights.yaml`） |
| --- | ---: | --- |
| S 安全 | 16.8587 | S1 6.0552 + S2 6.3682 + S3 4.4353 |
| D 驾控底盘 | 19.8340 | D1 4.4122 + D2 2.9252 + D3 3.2672 + D4 2.1141 + D5 3.0332 + D6 4.0821 |
| A 智能驾驶 | 7.1227 | A1 3.2752 + A2 2.3463 + A3 1.5012 |
| C 三电平台与补能 | 25.4983 | C1 4.9351 + C2 3.8453 + C3 3.1982 + C4 4.2321 + C5 3.7392 + C6 3.3382 + C7 2.2102 |
| T 智能座舱 | 8.9538 | T1 3.1783 + T2 2.9873 + T3 2.7882 |
| P 空间实用性 | 11.7237 | P1 2.9912 + P2 2.6122 + P3 3.9972 + P4 2.1231 |
| F 舒适做工 | 10.0088 | F1 4.0112 + F2 2.3752 + F3 2.2123 + F4 1.4101 |

维度合计与 30 项合计均须为 Decimal `100`；项权重以 `weights/v3.7.yaml` 和 release `weights.yaml` 为权威。v3.7 口径为主观 v3.5 权重与 CRITIC 客观权重按 70/30 逐项混合，CRITIC 输入为 337×30、min-max 归一化、`C_j = σ_j × Σ(1-ρ_jk)`；JSON 四位小数原始合计 0.9998 必须重归一到 100 后再混合，v3.7 结果按 `5e-5` 舍入容差复核。

CRITIC 冻结来源为 `archive/v3.7-340/site-batch-inputs.yaml`，其 SHA-256 为 `3ca0da74f70dc999c1a1b0d384b95695bf8ad107f3741c619491a1ea07c825ef`；筛出有 30 项的 337 行后，按规范名归一：先将 `MG4/MG4X MG4X ` 替换为 `MG4X `，再将 `MG4/MG4X ` 替换为 `MG4 `，最后删除名称末尾重复的 `（舒享）`/`（悦享）`。归一后的 337 行必须与 `production-353` 的 337 款逐车、逐项完全相等。规范矩阵定义为“按行 id 升序，每行 `[id, [item values in v3.7 key order]]` 的紧凑 JSON”，其 SHA-256 冻结为 `e0e6dc218b3ef6142003ae2d93107bc7b6bb513b07f9a51da9a65ad2549b1903`。现有 `critic-collinearity.json`（SHA-256 `7bd8d6…`）保留为历史诊断，但不得作为发布证明；实现阶段必须让脚本接收显式输入/输出路径，并把 `model_version=v3.7`、`weights_version=v3.5`、输入文件 hash、337 行矩阵 hash 和生成器 hash 写入新产物后再过 CI。

`local-baseline-v1`：全库样本且目标车参与；近邻 15；带宽 `min(max(n, ln(1.15)), ln(1.6))`；邻域 `|lnP0-e| ≤ t`；tricube `(1-(|Δ|/t)^3)^3`；log-log 加权线性回归；`vs_same_price = density / local_typical_density - 1`。退化回退保持 `local_baseline_v1.py` 冻结实现。

### A.4 337/16 覆盖清单

3 款上游 dims-only：`songpro-133jinqu`、`galaxy-e8-2wd-longteng`、`lafa5-515max`。

13 款 `research-pending-scores`：`xingyuan-310xiangwang`、`xingyuan-310chengfeng`、`xingyuan-410xiangwang`、`xingyuan-480tansuo`、`xingyuan-480tansuojia`、`shenlan-l06-670max`、`shenlan-l06-560ultra-laser`、`shenlan-l06-670ultra-laser2`、`shenlan-l06-560ultrajia-laser`、`yuanplus-2025-zhijia-clearance`、`mg4-2026-clearance-batch`、`shenlan-s05-520changxiang`、`galaxy-e5-2026-clearance`。

不得用 `car-items.json` 的旧 key 数量替代当前 30 项集合；`c04` 虽保留旧项，但不算 current-30 完整覆盖。

## 附录 B：前端只读派生边界

| 派生项 | 公式 / 规则 | 允许用途与限制 |
| --- | --- | --- |
| `dimContributions` | `dimScore × dimWeight ÷ 100` | 维度贡献图；只读、按显示精度舍入，不可回写 `dims` |
| `equivalentPrice` | `equivalent ÷ local_typical_density` | 详情页“相当于多少钱”；典型密度缺失时回退 `p0`，仅展示 |
| `PEER_RANK` | 按 `vs_same_price` 降序，`1e-12` 内同值按 `trim_slug`/`id` 升序 | 展示排序；标签须与官方 `rank` 区分，不能写入 release |
| `bucketPosition` | 同 `price_band_id` 内按未舍入 `density` 降序，同值按 `id` 升序 | 档内位置文案；`position / total` 仅展示 |
| `PEER_STATS` | 对 release 行按价位聚合计数及展示统计 | 仅作筛选/说明；统计口径须有单测 |
| `TOP_SPREAD` | 先每价位取最优，再按 `vs_same_price` 补足，按 id 去重 | 首页代表席选择；不是官方榜单或评分 |
| 逐项归一化 / `settleDimScores` | 仅已有 `items` 的逐项值按权重聚合 | 详情拆解展示；不得修改 release 的分值 |
| 比例 fallback | `car-items.ts` 对缺项按维度分做显示折算时必须标注“非逐项实证” | 仅允许详情拆解使用；矩阵与覆盖率文本禁止出现，16 款矩阵必须显示 `— / 无逐项证据` |

这些派生只读、应可重复计算并有逐车回归测试；任何一项若成为正式业务指标，应先进入 release schema，而不是在浏览器中默默转正。展示排序的破平局规则不得覆盖 release 官方名次。

## 附录 C：构建制品与路由契约

- `web/scripts/route-manifest.mjs` 为静态路由、动态路由 pattern、canonical 和 chunk key 的单源；`App.tsx`、`router.ts`、`prerender.mjs`、`app-shell.tsx`、sitemap 和 parity 测试均须与它一致。
- 当前目标的 9 个静态入口：`/`、`/rankings`、`/compare`、`/method`、`/matrix`、`/search`、`/model`、`/k-rules`、`/series`；加 84 车系和 353 车型，共 446 个可索引 HTML，另有真实 `404.html`。`/market` 等 301 不占可索引页面。
- `npm run build:site` 顺序固定：`sync/validate_data → tsc/vite build → renderToString prerender → 冲突即失败合并 → route/SEO/404/hydration 断言 → redirects/CSP/sitemap 生成 → 白名单打包与哈希`。
- `public/sitemap.xml`、手写 robots 副本和旧 `dist` 同名文件不得覆盖预渲染产物；最终 sitemap/robots/canonical/OG URL 由 route manifest 与构建域名生成。
- `404.html` 必须返回 HTTP 404、`noindex` 且无 canonical；未知详情 URL 不得返回 200；`/api/*` 返回 404；`/index.html` 规范化到 `/`，目录 URL 的单跳/尾斜杠规则由生成器和 Nginx staging 共同断言。
- 预渲染和客户端共用 `AppTree`：服务端 `renderToString`，客户端 `hydrateRoot`；E2E 将 React #418/#423/#425 视为失败。
- 制品白名单只含 HTML、哈希 assets、sitemap、robots、由重定向源生成的 Nginx 片段、CSP/安全头片段和 `build-info.json`；排除源码、source map、`.env`、私钥、Git 元数据、测试夹具、内部审计与未公开备注。
- `build-info.json` 必含：`build_id`、`release_id`、`model_version`、`baseline_version`、`data_snapshot_version`、`release_model_commit`、`deploy_commit`、构建时间、`route_count=446`、`not_found_count=1`、构建器版本和逐文件 SHA-256；`deploy_commit` 与 release 的 `model_commit` 分开。
- 确定性要求：同一 commit + release + lockfile 产生相同路由集合、映射后的资源清单和打包文件摘要；时间戳只允许出现在 `build-info.json`。

## 附录 D：CI、发布与运行门禁

PR 必过门禁 1–7；生产发布必过 1–8。表中任一红色即阻断，不允许以人工目测替代。

| # | 门禁 | 最小必跑断言 | 责任 |
| --- | --- | --- | --- |
| 1 | 算法与 release 不可变性 | `python3 -m unittest discover -s scoring/tests -p 'test_*.py'`；遍历全部 `releases/*` 执行 `publish.py --verify` 与 `reconcile.py --release`；PR 禁止改动旧 release；篡改哈希/缺车/改字段负向测试非零退出；验证 K3 不变、8 款 K 条款、权重/项合计、CRITIC 口径与 337/16 覆盖 | 算法/QA |
| 2 | Web 数据契约 | `sync_release.mjs --release dp-v3.7-freeze-r1` 显式绑定；`validate_data.mjs`；重生成后 `git diff --exit-code`（CI 用生成前后哈希比较）；`release.*` 与 release 原件字节哈希一致；`weights.json`、anchor、`k-rules.json` 摘要匹配 | 前端/算法 |
| 3 | 静态质量 | `npm ci`；`npm run lint`；`tsc -b --pretty false`；`npm test`；硬编码 release 计数/版本/域名/旧 276/340 口径扫描；Slate token 哈希测试保持通过 | 前端 |
| 4 | 完整构建与制品 | `npm run build:site`；446 个 HTML + 404 集合与 route manifest 完全一致；sitemap 恰好 446 URL；每页唯一 canonical/title/description、404 noindex；合并冲突失败；hydration 断言；`build-info.json`、逐文件 SHA-256、白名单、体积预算与无秘密扫描 | 前端/QA |
| 5 | Nginx staging 静态爬取 | 用真实 Nginx 服务构建而非仅 `vite preview`；爬全站内部链接；`slug-redirects.tsv` 全量对账；0 自环、0 链、单跳 301、保留 query、所有目标 200；未知路径与 `/api/*` 真 404；尾斜杠与 `/index.html` 规则 | QA/运维 |
| 6 | 七类页 × 四视口 E2E | Playwright 覆盖 `/`、`/rankings`、车型详情、`/compare`、`/method`、`/matrix`、`/search`，以及车系、旧路由、404/301；1440×900 / 1024×768 / 768×1024 / 390×844；横向溢出、重复 ID、console/pageerror、失败资源、非预期外网请求、hydration 错误均为 0；禁 JS 正文可见；对比与主题本地状态可恢复；键盘主流程和粗指针 44px 热区通过 | QA/前端 |
| 7 | 无障碍与性能 | axe critical/serious = 0，WCAG 2.1 AA 目标，焦点可见、可访问名称、reduced-motion；Lighthouse mobile 基线为 LCP ≤2.5s、CLS ≤0.1、TTFB ≤0.5s，路由 JS/CSS/HTML gzip 预算由首轮真实构建锁定并由产品/前端/QA 批准；Chromium 为 PR 必过 | QA/前端 |
| 8 | 发布 smoke 与回滚演练 | 候选与切换后同一脚本；七类代表页、301、404、robots、sitemap、assets/HTML 缓存头、安全头、release/build 版本一致；演练坏制品、错 release、缺资源、错误 Nginx 配置、并发发布与切换后回滚；每项记录前后 build_id、耗时和复验 | 运维/QA/审批人 |

运行制度：

- 发布串行由 GitHub Actions concurrency group 与主机 `flock` 双重约束；配置、指针切换和回滚共用锁。
- 每日至少一次加密备份到生产账号/地域之外的私有备份桶或跨账号备份库，包含构建、release 归档、Nginx/部署配置、证书恢复材料和监控/账单配置；保留 30 个日备份与 12 个逐月备份，RPO ≤ 24 小时、RTO ≤ 60 分钟。备份密钥由独立 KMS/密钥管理员托管，部署角色只有写备份权限、无删除/改保留权限；备份成功、失败、超时和 25 小时无新备份均告警。上线前完成一次恢复演练，之后每季度演练并校验恢复文件哈希。
- 证书自动续期；到期前 30/14/7/1 天告警，续期失败立即告警；TLS 仅 1.2/1.3，私钥最小权限。HSTS 在证书与所有子域确认后启用。
- OS/Nginx/OpenSSL 每月补丁窗口，严重 CVE 24 小时内评估/修复；升级前快照并保留回滚步骤。日志 rotation 14 天、部署记录 180 天；发布前检查剩余空间，80% 磁盘告警，保留压缩源和临时解包清理任务。
- 腾讯云监控 + 外部 HTTPS 探针覆盖首页、市场、代表车系/车型、方法、矩阵、搜索、301/404、TLS、磁盘、5xx 和页面版本；监控自身失联也告警；通知到主备联系人。
- 首期月度预算上限 ¥300，费用达到 80% 告警；超限需负责人书面批准。无第三方运行时脚本/RUM，访问日志不落 query string、Cookie、Authorization、请求体。

