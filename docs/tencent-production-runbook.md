# Valuemoto 腾讯云生产上线与回滚手册

> 适用版本：`main` ≥ `0128387`（`production-399-2027-01-01`，399 款 / 94 车系，中文 502 + 英文 402 可索引页）。
> 原则：**先灰度回环验证、再人工审批切流、失败可秒级回滚**；生产机不拉源码、不跑 npm/评分脚本，只接收白名单 tar.gz。

## 1. 当前环境事实与阻塞边界（2027-01-01 只读核查）

| 项目 | 实测状态 | 说明 |
|---|---|---|
| 域名解析 | `cdm.lessgo.top` A → `43.156.130.207` | 现网为旧版「密度选车 DensityPick」（353 款 / 84 车系，页面约 190 KB，last-modified 2026-12-25） |
| 现网 Web | HTTPS 200、HTTP 301 → HTTPS（nginx/1.29.8） | 80/443 被现有系统 Nginx 占用 |
| SSH 22 | 端口开放；本机 `~/.ssh/id_ed25519` 登录 `root` / `ubuntu` 均 `Permission denied (publickey,...)` | **当前操作机没有生产机登录权限**，无法自行完成服务器准备 |
| 腾讯云 API | 本机未安装 `tccli`/`coscli`，无 `TENCENTCLOUD_SECRET_ID/KEY` 环境变量 | 云监控/COS/KMS/新购 CVM 需用户凭证或控制台配合 |
| GitHub | `uninet` 已登录（`repo`、`workflow` scope）；仓库仅有 `github-pages` environment，secrets=0、variables=0，**无 `production` environment** | `release.yml` 与 `rollback.yml` 当前不会自动触发，推送 `v*` tag 才会触发 tag 发布 |
| CI | `main` CI run `53123926727`（`0128387`）全绿：门禁 1、2–4、5、6（Chromium/WebKit/Firefox 三引擎）、7、部署契约全部 success | 合并 PR #4 修复了主线对比基线 SHA 写死与 `/search` 移动端 CLS |

### 已完成的真实环境预演（本机 Docker `ubuntu:24.04`，systemd + sshd 容器）

使用 `deploy/tencent_server_bootstrap.sh`（默认 `--listen 127.0.0.1:18080`）实测：

1. Bootstrap 幂等执行两次退出码均为 0；独立实例 `valuemoto-nginx.service` active（非 root `valuemoto-deploy` 运行，仅放行 `CAP_NET_BIND_SERVICE`），不影响系统默认 Nginx。
2. 部署密钥 `ssh ... deploy < dist-artifact.tar.gz` 返回 0，`install_build` 候选 smoke + 回环线上 smoke 全过，`/build-info.json` 为新 build_id。
3. 第二版真实构建再次 `deploy` 返回 0；独立回滚密钥发送 `rollback` 返回 0，线上切回第一版并更新 `previous`。
4. 负向契约：发送 `whoami` 返回 2（`仅允许 deploy`）；回滚密钥执行 `deploy` 返回 2；部署密钥执行 `rollback` 返回 2。

## 2. 架构与安全契约

- 部署账户：`valuemoto-deploy`（普通用户，家目录 `/home/valuemoto-deploy`）。
- 脚本目录：`/opt/valuemoto/deploy`（root 所有 0755，部署用户不可篡改发布逻辑）。
- 部署目录：`/srv/valuemoto`（`web-builds/<build_id>`、共享 `assets/`、`previous`、`deploy.lock`、`deploy-log.jsonl`）。
- Nginx 配置目录：`/etc/valuemoto/nginx`（`nginx.conf` root 所有；目录归 `valuemoto-deploy` 以便原子替换 `active.conf` 软链；版本配置在 `sites/`）。
- 独立 Nginx：`/etc/valuemoto/nginx/nginx.conf` + `valuemoto-nginx.service`，默认 `listen 127.0.0.1:18080;`。
  - **不修改** `/etc/nginx` 下任何现有站点，**不启动/停止**系统默认 `nginx.service`（脚本只 `disable` 其开机自启以防未来切 80/443 端口冲突，若系统默认 Nginx 正在跑现网，当前会话不会被停掉）。
  - 日志：`/var/log/valuemoto/access.log` / `error.log`（访问日志不记录 query、Cookie、Authorization）。
- SSH 强制命令（`authorized_keys` 使用 `restrict`）：
  - 部署公钥：`command="/usr/local/sbin/valuemoto-forced-deploy.sh",restrict`
  - 回滚公钥（可选，推荐独立密钥对）：`command="/usr/local/sbin/valuemoto-forced-rollback.sh",restrict`
  - `restrict` 禁止交互 shell、端口转发、agent 转发与 X11；灰度验证请在服务器本机执行 curl/smoke，或用普通运维账号登录后检查。
- `sudoers`（`/etc/sudoers.d/valuemoto-deploy`）仅允许 NOPASSWD 执行固定 `systemctl reload|restart|start|stop valuemoto-nginx.service`；`install_build.py` / `rollback.py` 均以 `valuemoto-deploy` 运行。

## 3. 待用户提供的前置输入

1. **服务器登录权限**：能登录 `43.156.130.207` 的账号与密钥（或授权本机公钥加入服务器，或指定另一台新的腾讯云 CVM）。确认该实例地域与 `cdm.lessgo.top` 的 ICP 备案接入是否符合中国大陆节点要求。
2. **TLS 证书方案**（二选一）：
   - 沿用现机已有证书文件路径（需确认有效期与自动续期不会随旧站切换失效）；或
   - Let's Encrypt 新签（切流窗口内完成，确保 `release.yml` 默认的 `smoke.py --expect-hsts` 公网严格证书校验通过）。
3. **GitHub `production` 环境审批人**：配置至少 1 名 required reviewer，避免合并代码后直接上线。
4. **明确维护窗口授权**：切换 `cdm.lessgo.top` 80/443 流量会影响正在访问的旧站。

## 4. 标准操作顺序与精确命令

以下命令均从本机（`app-live` 工作目录）与目标服务器配合执行；`<...>` 为待替换参数。

### 4.1 生成专用密钥对（本机，不要复用个人登录密钥）

```bash
mkdir -p /Users/yelon/Documents/Valuemoto/.secrets
cd /Users/yelon/Documents/Valuemoto/.secrets
ssh-keygen -t ed25519 -C valuemoto-deploy-prod -N '' -f deploy_ed25519
ssh-keygen -t ed25519 -C valuemoto-rollback-prod -N '' -f rollback_ed25519
chmod 600 deploy_ed25519 rollback_ed25519
# 切勿把私钥文件提交进 Git
```

### 4.2 上传部署脚本并在服务器跑灰度 Bootstrap

```bash
# 在仓库目录打包 deploy 目录（不含源码/密钥）
tar -czf /tmp/valuemoto-deploy-scripts.tar.gz deploy
scp -P 22 -i <管理私钥> /tmp/valuemoto-deploy-scripts.tar.gz \
  /Users/yelon/Documents/Valuemoto/.secrets/deploy_ed25519.pub \
  /Users/yelon/Documents/Valuemoto/.secrets/rollback_ed25519.pub \
  <管理用户>@43.156.130.207:/tmp/

# 登录服务器后执行（用真实登录用户替换 <管理用户>）
ssh -i <管理私钥> <管理用户>@43.156.130.207
sudo mkdir -p /tmp/vm-pkg && tar -xzf /tmp/valuemoto-deploy-scripts.tar.gz -C /tmp/vm-pkg
sudo bash /tmp/vm-pkg/deploy/tencent_server_bootstrap.sh \
  --pubkey-file /tmp/deploy_ed25519.pub \
  --rollback-pubkey-file /tmp/rollback_ed25519.pub \
  --repo-dir /tmp/vm-pkg \
  --domain cdm.lessgo.top \
  --listen 127.0.0.1:18080
```

### 4.3 先配置 GitHub `production` 环境（灰度 Secrets/Vars 已可写入）

在 GitHub 仓库 Settings → Environments → 新建 `production`，勾选 **Required reviewers**（设置负责人审批），然后配置：

```bash
# 在 GitHub 网页勾选审批保护后，用 gh 写入变量与密钥（production 环境）
gh variable set DEPLOY_HOST --repo uninet/ConfigDensityModel --env production --body "43.156.130.207"
gh variable set DEPLOY_USER --repo uninet/ConfigDensityModel --env production --body "valuemoto-deploy"
gh variable set DEPLOY_PORT --repo uninet/ConfigDensityModel --env production --body "22"
gh variable set SITE_BASE_URL --repo uninet/ConfigDensityModel --env production --body "https://cdm.lessgo.top"

# 固定已知主机指纹（务必先与服务器控制台/管理通道指纹核对，不要盲信公网首次 keyscan）
ssh-keyscan -p 22 43.156.130.207 > /tmp/vm_known_hosts
gh secret set DEPLOY_KNOWN_HOSTS --repo uninet/ConfigDensityModel --env production --body-file /tmp/vm_known_hosts
gh secret set DEPLOY_SSH_KEY --repo uninet/ConfigDensityModel --env production \
  --body-file /Users/yelon/Documents/Valuemoto/.secrets/deploy_ed25519
gh secret set ROLLBACK_SSH_KEY --repo uninet/ConfigDensityModel --env production \
  --body-file /Users/yelon/Documents/Valuemoto/.secrets/rollback_ed25519
```

### 4.4 维护窗口：灰度验收 → 切 80/443 + TLS → 触发 `release.yml`

> 注意：不要在旧站仍占用 80/443 时给 bootstrap 传 `--tls-cert`（wrapper 会渲染 `listen 443 ssl;`，端口冲突导致 Nginx reload 失败）。

1. **灰度验证**（在服务器上执行，确认 18080 站点完整可用）：
   ```bash
   # 本地手动经灰度密钥推一个测试制品（build_id 与 CI 制品不同，正式 CI 发布不会冲突）
   curl -fsS http://127.0.0.1:18080/ | head -5   # 首发前为 placeholder，发布 CI 后才渲染站点；也可在窗口内直接由 CI 首发
   ```
2. **切换独立 Nginx 到 443（并托管 80 → HTTPS 跳转）**：
   - 备份并停掉旧站占用 80/443 的配置（例如备份 `/etc/nginx` 后 `sudo systemctl stop nginx`）。
   - 重跑 bootstrap 改写 wrapper（务必同时传两个公钥文件，否则会覆盖回滚公钥）：
     ```bash
     sudo bash /tmp/vm-pkg/deploy/tencent_server_bootstrap.sh \
       --pubkey-file /tmp/deploy_ed25519.pub \
       --rollback-pubkey-file /tmp/rollback_ed25519.pub \
       --repo-dir /tmp/vm-pkg \
       --domain cdm.lessgo.top \
       --tls-cert <证书fullchain路径> \
       --tls-key <证书私钥路径> \
       --http-port 80
     ```
   - 校验：`curl -kI https://127.0.0.1`（Host 头为 `cdm.lessgo.top`）与 `systemctl status valuemoto-nginx.service`。
3. **触发正式发布（需 `production` 环境审批）**：
   ```bash
   gh workflow run release.yml --repo uninet/ConfigDensityModel --ref main -f reason="生产首发 production-399-2027-01-01"
   gh run watch --repo uninet/ConfigDensityModel
   ```
   - `release.yml` 会先跑 `verify.yml` 门禁 1–7 与部署契约，再由 `production` 审批后发布；线上 `smoke.py --expect-hsts` 严格验证公网 HTTPS/HSTS。
   - 若首发或线上 smoke 失败，`install_build.py` 会自动回退 `active.conf` 并 reload；也可手动用 `rollback.yml` 回滚。

### 4.5 生产回滚命令

```bash
# 回滚到上一版本（服务器 previous 记录）
gh workflow run rollback.yml --repo uninet/ConfigDensityModel --ref main -f reason="线上异常回退"
# 或指定 build_id：
gh workflow run rollback.yml --repo uninet/ConfigDensityModel --ref main -f build_id="<目标 build_id>" -f reason="回滚到指定版本"
```

## 5. 上线后观察与未闭环项

- 观察 72 小时：外部 HTTPS 探针、5xx/4xx 率、Nginx 错误日志、`/build-info.json` 一致性、TLS 证书有效期。
- 仍需单独排期的人工验收：iOS/Android 真机 Safari/Chrome、VoiceOver/NVDA 实读、3–5 名目标用户任务测试（本机 macOS Firefox headless 已由 GitHub `ubuntu-latest` Firefox 替代验证，不冒充真机读屏结论）。
