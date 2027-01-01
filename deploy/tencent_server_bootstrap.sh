#!/usr/bin/env bash
# Valuemoto 腾讯云服务器一次性准备脚本（幂等，默认灰度回环监听，不接管现有 80/443 站点）。
# 用法（在目标服务器用 root 执行）：
#   sudo bash deploy/tencent_server_bootstrap.sh \
#     --pubkey-file /tmp/valuemoto_deploy.pub --repo-dir /opt/valuemoto-src \
#     [--domain cdm.lessgo.top] [--listen 127.0.0.1:18080] \
#     [--tls-cert /etc/valuemoto/ssl/fullchain.pem --tls-key /etc/valuemoto/ssl/privkey.pem] \
#     [--http-port 80] [--rollback-pubkey-file /tmp/valuemoto_rollback.pub]
set -euo pipefail

DOMAIN="cdm.lessgo.top"
LISTEN_ADDR="127.0.0.1:18080"
PUBKEY_FILE=""
ROLLBACK_PUBKEY_FILE=""
REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
TLS_CERT=""
TLS_KEY=""
HTTP_PORT=""

while [ $# -gt 0 ]; do
  case "$1" in
    --pubkey-file) PUBKEY_FILE="$2"; shift 2 ;;
    --rollback-pubkey-file) ROLLBACK_PUBKEY_FILE="$2"; shift 2 ;;
    --repo-dir) REPO_DIR="$2"; shift 2 ;;
    --domain) DOMAIN="$2"; shift 2 ;;
    --listen) LISTEN_ADDR="$2"; shift 2 ;;
    --tls-cert) TLS_CERT="$2"; shift 2 ;;
    --tls-key) TLS_KEY="$2"; shift 2 ;;
    --http-port) HTTP_PORT="$2"; shift 2 ;;
    *) echo "未知参数: $1" >&2; exit 2 ;;
  esac
done

[ "$(id -u)" -eq 0 ] || { echo "❌ 请以 root 运行（sudo）" >&2; exit 1; }
[ -n "$PUBKEY_FILE" ] && [ -s "$PUBKEY_FILE" ] || { echo "❌ 必须提供 --pubkey-file" >&2; exit 2; }
if [ -n "$TLS_CERT" ] || [ -n "$TLS_KEY" ]; then
  [ -n "$TLS_CERT" ] && [ -n "$TLS_KEY" ] && [ -f "$TLS_CERT" ] && [ -f "$TLS_KEY" ] || { echo "❌ TLS 证书路径无效" >&2; exit 2; }
fi
[[ "$DOMAIN" =~ ^[a-zA-Z0-9.-]+$ ]] || { echo "❌ 非法 --domain" >&2; exit 2; }
if [ -z "$TLS_CERT" ]; then
  [[ "$LISTEN_ADDR" =~ ^[0-9a-zA-Z.:-]+$ ]] || { echo "❌ 非法 --listen" >&2; exit 2; }
  LISTEN_DIRECTIVE="listen ${LISTEN_ADDR};"
else
  LISTEN_DIRECTIVE=""
fi

export DEBIAN_FRONTEND=noninteractive
if command -v apt-get >/dev/null 2>&1; then
  apt-get update -y
  apt-get install -y --no-install-recommends nginx python3 sudo ca-certificates openssh-client openssh-server
elif command -v yum >/dev/null 2>&1; then
  MISSING=""
  for bin_pkg in "nginx:nginx" "python3:python3" "sudo:sudo" "update-ca-trust:ca-certificates" "sshd:openssh-server" "ssh:openssh-clients"; do
    b="${bin_pkg%%:*}"
    p="${bin_pkg##*:}"
    if ! command -v "$b" >/dev/null 2>&1; then
      MISSING="$MISSING $p"
    fi
  done
  if [ -n "$MISSING" ]; then
    yum install -y $MISSING
  fi
fi

id valuemoto-deploy >/dev/null 2>&1 || useradd -m -s /bin/bash valuemoto-deploy
install -d -m 0755 -o root -g root /opt/valuemoto/deploy /opt/valuemoto/deploy/nginx
for f in deploylib.py install_build.py unpack_artifact.py verify_artifact.py smoke.py forced_deploy.py forced_rollback.py render_nginx.py rollback.py; do
  install -m 0644 "$REPO_DIR/deploy/$f" "/opt/valuemoto/deploy/$f"
done
install -m 0644 "$REPO_DIR"/deploy/nginx/*.template /opt/valuemoto/deploy/nginx/

install -d -m 0755 -o valuemoto-deploy -g valuemoto-deploy /run/valuemoto /srv/valuemoto /var/log/valuemoto
install -d -m 0755 -o valuemoto-deploy -g valuemoto-deploy /etc/valuemoto/nginx/sites
# 部署者需原子替换 active.conf 软链，父目录必须归部署用户所有
chown valuemoto-deploy:valuemoto-deploy /etc/valuemoto/nginx
chmod 0755 /etc/valuemoto/nginx

# 固定 forced_deploy wrapper（部署者不能传入自定义脚本参数）
python3 - "$DOMAIN" "$LISTEN_DIRECTIVE" "$TLS_CERT" "$TLS_KEY" "$HTTP_PORT" /usr/local/sbin/valuemoto-forced-deploy.sh <<'PY'
import sys
from pathlib import Path
domain, listen_directive, cert, key, http_port, out = sys.argv[1:7]
cmd = (
    "/usr/bin/python3 /opt/valuemoto/deploy/forced_deploy.py"
    " --root /srv/valuemoto --nginx-dir /etc/valuemoto/nginx --nginx-bin /usr/sbin/nginx"
    f" --server-name {domain}"
    " --reload-cmd '/usr/bin/sudo -n /usr/bin/systemctl reload valuemoto-nginx.service'"
    " --start-cmd '/usr/bin/sudo -n /usr/bin/systemctl restart valuemoto-nginx.service'"
)
if cert:
    cmd += f" --tls-cert {cert} --tls-key {key}"
    if http_port:
        cmd += f" --http-port {http_port}"
else:
    cmd += f" --listen '{listen_directive}'"
Path(out).write_text("#!/usr/bin/env bash\nset -euo pipefail\nexec " + cmd + "\n", encoding="utf-8")
PY
chmod 0755 /usr/local/sbin/valuemoto-forced-deploy.sh

cat > /etc/sudoers.d/valuemoto-deploy <<'SUDO'
valuemoto-deploy ALL=(root) NOPASSWD: \
  /usr/bin/systemctl reload valuemoto-nginx.service, \
  /usr/bin/systemctl restart valuemoto-nginx.service, \
  /usr/bin/systemctl start valuemoto-nginx.service, \
  /usr/bin/systemctl stop valuemoto-nginx.service
SUDO
chmod 0440 /etc/sudoers.d/valuemoto-deploy
visudo -cf /etc/sudoers.d/valuemoto-deploy

install -d -m 0700 -o valuemoto-deploy -g valuemoto-deploy /home/valuemoto-deploy/.ssh
PUBKEY="$(cat "$PUBKEY_FILE")"
ROLLBACK_PUBKEY=""
if [ -n "$ROLLBACK_PUBKEY_FILE" ]; then
  [ -s "$ROLLBACK_PUBKEY_FILE" ] || { echo "❌ --rollback-pubkey-file 不存在或为空" >&2; exit 2; }
  ROLLBACK_PUBKEY="$(cat "$ROLLBACK_PUBKEY_FILE")"
  [ "$ROLLBACK_PUBKEY" != "$PUBKEY" ] || { echo "❌ 回滚密钥必须与部署密钥分开" >&2; exit 2; }
fi
python3 - "$PUBKEY" "$ROLLBACK_PUBKEY" "$DOMAIN" "$TLS_CERT" "$LISTEN_ADDR" /home/valuemoto-deploy/.ssh/authorized_keys <<'PY'
import sys
from pathlib import Path
pubkey, rb_key, domain, cert, listen, target = sys.argv[1:7]
lines = [f'command="/usr/local/sbin/valuemoto-forced-deploy.sh",restrict {pubkey}']
if rb_key:
    smoke_url = f"https://{domain}" if cert else f"http://{listen}"
    rb_cmd = (
        "/usr/bin/python3 /opt/valuemoto/deploy/forced_rollback.py"
        " --root /srv/valuemoto --nginx-dir /etc/valuemoto/nginx --nginx-bin /usr/sbin/nginx"
        f" --reload-cmd '/usr/bin/sudo -n /usr/bin/systemctl reload valuemoto-nginx.service'"
        f" --start-cmd '/usr/bin/sudo -n /usr/bin/systemctl restart valuemoto-nginx.service'"
        f" --smoke-url {smoke_url}"
    )
    rb_path = Path("/usr/local/sbin/valuemoto-forced-rollback.sh")
    rb_path.write_text("#!/usr/bin/env bash\nset -euo pipefail\nexec " + rb_cmd + "\n", encoding="utf-8")
    rb_path.chmod(0o755)
    lines.append(f'command="/usr/local/sbin/valuemoto-forced-rollback.sh",restrict {rb_key}')
Path(target).write_text("\n".join(lines) + "\n", encoding="utf-8")
PY
chown valuemoto-deploy:valuemoto-deploy /home/valuemoto-deploy/.ssh/authorized_keys
chmod 0600 /home/valuemoto-deploy/.ssh/authorized_keys

# 独立 Nginx 主配置
python3 - <<'PY'
from pathlib import Path
tpl = Path("/opt/valuemoto/deploy/nginx/nginx.conf.template").read_text(encoding="utf-8")
for k, v in {
    "RUN_DIR": "/run/valuemoto",
    "LOG_DIR": "/var/log/valuemoto",
    "MIME_TYPES": "/etc/nginx/mime.types",
    "SITE_CONF": "/etc/valuemoto/nginx/active.conf",
}.items():
    tpl = tpl.replace(f"__{k}__", v)
Path("/etc/valuemoto/nginx/nginx.conf").write_text(tpl, encoding="utf-8")
PY
chown root:root /etc/valuemoto/nginx/nginx.conf
chmod 0644 /etc/valuemoto/nginx/nginx.conf

if [ ! -e /etc/valuemoto/nginx/active.conf ]; then
  printf '# no active build yet\n' > /etc/valuemoto/nginx/sites/inactive.placeholder.conf
  ln -sfn sites/inactive.placeholder.conf /etc/valuemoto/nginx/active.conf
fi

cat > /etc/systemd/system/valuemoto-nginx.service <<'UNIT'
[Unit]
Description=Valuemoto isolated Nginx instance
After=network.target

[Service]
Type=forking
User=valuemoto-deploy
Group=valuemoto-deploy
PIDFile=/run/valuemoto/nginx.pid
RuntimeDirectory=valuemoto
RuntimeDirectoryPreserve=yes
AmbientCapabilities=CAP_NET_BIND_SERVICE
CapabilityBoundingSet=CAP_NET_BIND_SERVICE
ExecStartPre=/usr/sbin/nginx -t -c /etc/valuemoto/nginx/nginx.conf
ExecStart=/usr/sbin/nginx -c /etc/valuemoto/nginx/nginx.conf
ExecReload=/usr/sbin/nginx -t -c /etc/valuemoto/nginx/nginx.conf
ExecReload=/usr/sbin/nginx -c /etc/valuemoto/nginx/nginx.conf -s reload
ExecStop=/usr/sbin/nginx -c /etc/valuemoto/nginx/nginx.conf -s quit
PrivateTmp=true

[Install]
WantedBy=multi-user.target
UNIT

systemctl daemon-reload
systemctl enable valuemoto-nginx.service
systemctl start valuemoto-nginx.service || systemctl restart valuemoto-nginx.service
systemctl is-active valuemoto-nginx.service
echo "✅ 服务器准备完成：独立 Nginx 实例已启动（listen ${LISTEN_ADDR}${TLS_CERT:+ + TLS}）。"
