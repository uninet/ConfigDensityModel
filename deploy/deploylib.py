#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""部署脚本共享助手：锁、原子切换、候选 smoke、重载、日志与清理。"""
from __future__ import annotations

import fcntl
import json
import re
import os
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import render_nginx
import smoke as smoke_mod
import verify_artifact

NGINX_TEMPLATE = HERE / "nginx" / "site.conf.template"
MAIN_TEMPLATE = HERE / "nginx" / "nginx.conf.template"
BUILD_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def run_cmd(cmd, input_bytes=None, timeout=120):
    return subprocess.run(cmd, input=input_bytes, capture_output=True, timeout=timeout)


def free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def acquire_lock(path):
    if not isinstance(path, Path):
        path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(path), os.O_CREAT | os.O_RDWR, 0o644)
    fcntl.flock(fd, fcntl.LOCK_EX)
    return fd


def atomic_symlink(link, target):
    if not isinstance(link, Path):
        link = Path(link)
    link.parent.mkdir(parents=True, exist_ok=True)
    tmp = link.with_name(f".{link.name}.tmp.{os.getpid()}")
    if tmp.exists() or tmp.is_symlink():
        tmp.unlink()
    os.symlink(target, tmp)
    os.replace(tmp, link)


def active_build_id(active):
    if not isinstance(active, Path):
        active = Path(active)
    if not active.is_symlink():
        return None
    name = Path(os.readlink(active)).name
    stem = name[:-5] if name.endswith(".conf") else Path(name).stem
    return stem if BUILD_ID_RE.fullmatch(stem) else None


def restore_link(active, previous_id):
    if previous_id:
        if not isinstance(previous_id, str) or not BUILD_ID_RE.fullmatch(previous_id):
            raise ValueError(f"previous_id 非法，拒绝拼接配置路径：{previous_id!r}")
        atomic_symlink(active, f"sites/{previous_id}.conf")
    else:
        active = Path(active)
        if active.is_symlink():
            active.unlink()


def safe_nginx_restore(
    active,
    previous_id,
    nginx_bin,
    main_conf,
    reload_cmd,
    start_cmd="",
    smoke_url="",
    insecure=False,
):
    """切回旧活动链接并验证配置、reload 与版本生效；任何失败都显式返回 False，绝不抛异常。"""
    try:
        restore_link(active, previous_id)
    except Exception as exc:  # noqa: BLE001
        return False, f"恢复 active.conf 软链接异常：{exc}"
    try:
        test = nginx_test(nginx_bin, main_conf)
    except Exception as exc:  # noqa: BLE001
        return False, f"回滚后 nginx -t 执行异常：{exc}"
    if test.returncode != 0:
        detail = test.stderr.decode("utf-8", "replace")[-500:]
        return False, f"回滚后 nginx -t 未通过：{detail}"
    try:
        reloaded, reload_proc = reload_nginx(reload_cmd, start_cmd)
    except Exception as exc:  # noqa: BLE001
        return False, f"回滚后 Nginx reload 执行异常：{exc}"
    if not reloaded:
        detail = reload_proc.stderr.decode("utf-8", "replace")[-500:]
        return False, f"回滚后 Nginx reload 失败：{detail}"
    if previous_id and smoke_url:
        try:
            ok = wait_for_build_id(smoke_url, previous_id, insecure=insecure)
        except Exception as exc:  # noqa: BLE001
            return False, f"回滚后版本轮询异常：{exc}"
        if not ok:
            return False, f"回滚后线上未恢复为原版本 {previous_id}"
    return True, ""


def install_assets(build_dir, assets_root):
    build_dir = Path(build_dir)
    assets_root = Path(assets_root)
    src_root = build_dir / "site" / "assets"
    if not src_root.is_dir():
        return
    assets_root.mkdir(parents=True, exist_ok=True)
    for src in sorted(p for p in src_root.rglob("*") if p.is_file()):
        rel = src.relative_to(src_root)
        dst = assets_root / rel
        digest = verify_artifact.sha256_file(src)
        if dst.exists():
            if not dst.is_file() or verify_artifact.sha256_file(dst) != digest:
                raise SystemExit(f"❌ 共享 assets 冲突（同名不同内容）：{rel}")
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_name(f".{dst.name}.tmp.{os.getpid()}")
        shutil.copyfile(src, tmp)
        os.replace(tmp, dst)


def tls_directives(cert, key):
    return "\n".join(
        [
            "    http2 on;",
            f"    ssl_certificate {cert};",
            f"    ssl_certificate_key {key};",
            "    ssl_protocols TLSv1.2 TLSv1.3;",
            "    ssl_session_cache shared:SSL:10m;",
            "    ssl_session_timeout 1d;",
        ]
    )


def render_site_conf(
    build_dir,
    assets_root,
    *,
    listen,
    server_name,
    extra_servers="",
    tls_directives_text="",
    hsts_include=""
):
    build_dir = Path(build_dir).resolve()
    assets_root = Path(assets_root).resolve()
    mapping = {
        "BUILD_DIR": str(build_dir),
        "EXTRA_SERVERS": extra_servers,
        "LISTEN": listen,
        "TLS_DIRECTIVES": tls_directives_text,
        "HSTS_INCLUDE": hsts_include,
        "SERVER_NAME": server_name,
        "SITE_ROOT": str(Path(build_dir) / "site"),
        "ASSETS_ROOT": str(assets_root),
    }
    return render_nginx.render(NGINX_TEMPLATE, mapping)


def production_rendering(args, build_dir, assets_root):
    listen = args.listen
    tls_text = ""
    hsts = ""
    extra = ""
    if args.tls_cert or args.tls_key:
        if not (args.tls_cert and args.tls_key):
            raise SystemExit("❌ --tls-cert 与 --tls-key 必须同时提供")
        listen = "listen 443 ssl;"
        tls_text = tls_directives(args.tls_cert, args.tls_key)
        hsts = f"include {Path(build_dir) / 'nginx' / 'hsts.conf'};"
        if args.http_port:
            extra = (
                "server {\n"
                f"    listen {args.http_port};\n"
                f"    server_name {args.server_name};\n"
                "    return 301 https://$host$request_uri;\n"
                "}\n"
            )
    return render_site_conf(
        build_dir,
        assets_root,
        listen=listen,
        server_name=args.server_name,
        extra_servers=extra,
        tls_directives_text=tls_text,
        hsts_include=hsts,
    )


def candidate_smoke(build_dir, assets_root, nginx_bin, mime_types):
    build_dir = Path(build_dir).resolve()
    assets_root = Path(assets_root).resolve()
    port = free_port()
    tmpdir = Path(tempfile.mkdtemp(prefix="vm-candidate-"))
    try:
        for sub in ("run", "logs", "client_body", "proxy", "fastcgi", "uwsgi", "scgi"):
            (tmpdir / sub).mkdir(parents=True, exist_ok=True)
        site_text = render_site_conf(
            build_dir,
            assets_root,
            listen=f"listen 127.0.0.1:{port};",
            server_name="localhost",
        )
        site_conf = tmpdir / "site.conf"
        site_conf.write_text(site_text, encoding="utf-8")
        conf = tmpdir / "nginx.conf"
        conf.write_text(
            render_nginx.render(
                MAIN_TEMPLATE,
                {
                    "RUN_DIR": str(tmpdir / "run"),
                    "LOG_DIR": str(tmpdir / "logs"),
                    "MIME_TYPES": str(mime_types),
                    "SITE_CONF": str(site_conf),
                },
            ),
            encoding="utf-8",
        )
        proc = run_cmd([nginx_bin, "-c", str(conf), "-p", str(tmpdir)])
        if proc.returncode != 0:
            raise SystemExit(
                "❌ 候选 Nginx 启动失败："
                + proc.stderr.decode("utf-8", "replace")[-1200:]
            )
        try:
            deadline = time.time() + 8
            ready = False
            while time.time() < deadline:
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                        ready = True
                        break
                except OSError:
                    time.sleep(0.1)
            if not ready:
                raise SystemExit("❌ 候选 Nginx 未在预期时间内就绪")
            return smoke_mod.run_smoke(f"http://127.0.0.1:{port}", build_dir, expect_hsts=False)
        finally:
            run_cmd([nginx_bin, "-c", str(conf), "-p", str(tmpdir), "-s", "stop"])
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def nginx_test(nginx_bin, main_conf):
    return run_cmd([nginx_bin, "-t", "-c", str(main_conf)])


def reload_nginx(reload_cmd, start_cmd=""):
    proc = run_cmd(shlex.split(reload_cmd))
    if proc.returncode == 0:
        return True, proc
    if start_cmd:
        proc = run_cmd(shlex.split(start_cmd))
        return proc.returncode == 0, proc
    return False, proc


def wait_for_build_id(base_url, build_id, timeout=15.0, insecure=False):
    """Nginx reload 是异步信号：轮询 /build-info.json 直到新 worker 生效。"""
    deadline = time.monotonic() + timeout
    last = "无响应"
    while time.monotonic() < deadline:
        try:
            status, _, body = smoke_mod.request(
                base_url, "/build-info.json", timeout=2.0, insecure=insecure
            )
            if status == 200:
                served = json.loads(body.decode("utf-8")).get("build_id")
                if served == build_id:
                    return True
                last = served
            else:
                last = f"HTTP {status}"
        except Exception as exc:  # noqa: BLE001 - reload 期间连接可能短暂失败
            last = str(exc)
        time.sleep(0.2)
    print(f"❌ reload 等待超时：期望 build_id={build_id}，最后看到 {last}", file=sys.stderr)
    return False


def append_log(root, record):
    log = Path(root) / "deploy-log.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def prune(root, keep, protected):
    root = Path(root)
    builds_dir = root / "web-builds"
    if not builds_dir.is_dir():
        return []
    mtimes = {}
    for directory in builds_dir.iterdir():
        if not directory.is_dir():
            continue
        info = directory / "build-info.json"
        mtimes[directory.name] = info.stat().st_mtime if info.is_file() else directory.stat().st_mtime
    ordered = sorted(mtimes, key=lambda name: (mtimes[name], name), reverse=True)
    retained = set(ordered[:keep]) | set(protected)
    removed = []
    for name in ordered:
        if name not in retained:
            shutil.rmtree(builds_dir / name, ignore_errors=True)
            removed.append(name)
    assets_root = root / "assets"
    if assets_root.is_dir():
        referenced = set()
        for name in retained:
            adir = builds_dir / name / "site" / "assets"
            if adir.is_dir():
                for path in adir.rglob("*"):
                    if path.is_file():
                        referenced.add(path.relative_to(adir).as_posix())
        cutoff = time.time() - 30 * 86400
        for path in list(assets_root.rglob("*")):
            if path.is_file():
                rel = path.relative_to(assets_root).as_posix()
                if rel not in referenced and path.stat().st_mtime < cutoff:
                    path.unlink()
    return removed


def add_render_args(parser):
    parser.add_argument("--server-name", default="cdm.lessgo.top")
    parser.add_argument("--listen", default="listen 80;", help="非 TLS 监听指令（如 'listen 127.0.0.1:8080;'）")
    parser.add_argument("--tls-cert", default="")
    parser.add_argument("--tls-key", default="")
    parser.add_argument("--http-port", default="", help="TLS 模式下 80 端口跳转 HTTPS 的监听端口，如 80")
