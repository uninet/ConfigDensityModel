#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阶段二本地端到端发布 / 容灾 / 回滚演练（仅依赖标准库与仓库 deploy 模块）。

用法（在 app-live 目录下执行；macOS 本机需允许启动 127.0.0.1 本地 Nginx）：
  python3.11 deploy/drill_phase2.py --artifact web/dist-artifact \
      --out-dir reports/phase2/drills --nginx-bin nginx --mime-types /opt/homebrew/etc/nginx/mime.types

输出：
  <out-dir>/results.json          机器可读逐场景结果、被测脚本 SHA-256、RPO/RTO 指标
  <out-dir>/report.md             中文汇总报告
  <out-dir>/deploy-log.jsonl      沙箱发布审计日志副本
  <out-dir>/nginx-error.log       主 Nginx error log 副本（如有）
"""
from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import deploylib  # noqa: E402
import render_nginx  # noqa: E402
import smoke as smoke_mod  # noqa: E402
import verify_artifact  # noqa: E402

TARGET_RTO_SECONDS = 60 * 60
TARGET_RPO_SECONDS = 24 * 60 * 60
SCRIPT_FILES = (
    "install_build.py",
    "rollback.py",
    "deploylib.py",
    "smoke.py",
    "verify_artifact.py",
    "unpack_artifact.py",
    "forced_deploy.py",
    "forced_rollback.py",
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def copy_tree(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(["cp", "-cR", str(src), str(dst)], capture_output=True)
    if proc.returncode != 0 or not dst.exists():
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst)


def rebuild_manifest(artifact: Path) -> None:
    rels = sorted(
        p.relative_to(artifact).as_posix()
        for p in artifact.rglob("*")
        if p.is_file() and p.name != "manifest.sha256"
    )
    (artifact / "manifest.sha256").write_text(
        "".join(f"{sha256_file(artifact / rel)}  {rel}\n" for rel in rels),
        encoding="utf-8",
    )


def make_artifact_variant(base: Path, work: Path, build_id: str, mutator=None) -> Path:
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$", build_id):
        raise ValueError(f"非法 build_id：{build_id}")
    dst = work / build_id
    if dst.exists():
        shutil.rmtree(dst)
    copy_tree(base, dst)
    info_path = dst / "build-info.json"
    info = json.loads(info_path.read_text(encoding="utf-8"))
    info["build_id"] = build_id
    info_path.write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if mutator is not None:
        mutator(dst)
    for rel, meta in list(info["files"].items()):
        file_path = dst / rel
        if file_path.is_file():
            meta["sha256"] = sha256_file(file_path)
            meta["bytes"] = file_path.stat().st_size
    info["file_count"] = len(info["files"])
    text = json.dumps(info, ensure_ascii=False, indent=2) + "\n"
    info_path.write_text(text, encoding="utf-8")
    site_info = dst / "site" / "build-info.json"
    site_info.write_text(text, encoding="utf-8")
    rebuild_manifest(dst)
    errors = verify_artifact.verify(dst)
    if errors:
        raise RuntimeError(f"构造测试制品 {build_id} 后未通过 verify_artifact：{errors[:3]}")
    return dst


def make_tar(src_dir: Path, tar_path: Path) -> Path:
    if tar_path.exists():
        tar_path.unlink()
    with tarfile.open(tar_path, "w:gz") as tf:
        for entry in sorted(src_dir.rglob("*")):
            arc = entry.relative_to(src_dir).as_posix()
            tf.add(entry, arcname=arc, recursive=False)
    return tar_path


def intervals_overlap(a_start: float, a_end: float, b_start: float, b_end: float) -> bool:
    return a_start < b_end and b_start < a_end


def tree_manifest(root: Path) -> dict:
    result = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if p.is_symlink():
            result[rel] = {"type": "symlink", "target": os.readlink(p)}
        elif p.is_file():
            result[rel] = {"type": "file", "sha256": sha256_file(p), "bytes": p.stat().st_size}
    return result


class OnlineFailureProxy:
    """转发到真实 Nginx 的本地代理：新构建在线时让 /robots.txt 返回 500（模拟切换后才暴露的线上故障），
    回滚到旧构建后自动恢复透明转发，从而可验证「切流后 smoke 失败 → 回滚 → 复验通过」全链路。"""

    def __init__(self, backend_url: str, new_build_id: str, old_build_id: str):
        parsed = urlsplit(backend_url)
        self.host = parsed.hostname or "127.0.0.1"
        self.backend_port = parsed.port or 80
        self.new_build_id = new_build_id
        self.old_build_id = old_build_id
        self.state = "old"
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                conn = http.client.HTTPConnection(outer.host, outer.backend_port, timeout=10)
                try:
                    fwd_headers = {"Host": f"{outer.host}:{outer.backend_port}"}
                    for key, value in self.headers.items():
                        if key.lower() in (
                            "host",
                            "connection",
                            "keep-alive",
                            "proxy-connection",
                            "transfer-encoding",
                            "content-length",
                        ):
                            continue
                        fwd_headers[key] = value
                    conn.request("GET", self.path, headers=fwd_headers)
                    resp = conn.getresponse()
                    status = resp.status
                    headers = resp.getheaders()
                    body = resp.read()
                except Exception as exc:  # noqa: BLE001
                    payload = f"proxy upstream error: {exc}".encode()
                    self.send_response(502)
                    self.send_header("Content-Type", "text/plain")
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
                    return
                finally:
                    conn.close()

                path_only = self.path.split("?")[0]
                if path_only == "/build-info.json" and status == 200:
                    try:
                        served = json.loads(body.decode("utf-8")).get("build_id")
                    except ValueError:
                        served = None
                    if served == outer.new_build_id:
                        outer.state = "new"
                    elif served == outer.old_build_id:
                        outer.state = "old"

                if outer.state == "new" and path_only == "/robots.txt" and status == 200:
                    body = b"# simulated online-only failure after switch\n"
                    status = 500
                    headers = [h for h in headers if h[0].lower() not in ("content-length", "content-encoding", "content-type")]
                    headers.append(("Content-Type", "text/plain; charset=utf-8"))

                self.send_response(status)
                for key, value in headers:
                    if key.lower() in ("transfer-encoding", "connection", "content-length"):
                        continue
                    self.send_header(key, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        class QuietServer(ThreadingHTTPServer):
            def handle_error(self, request, client_address):
                pass

        self.httpd = QuietServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)


class DrillRunner:
    def __init__(self, args):
        self.args = args
        self.artifact = Path(args.artifact).resolve()
        self.out_dir = Path(args.out_dir).resolve()
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.nginx_bin = shutil.which(args.nginx_bin) or args.nginx_bin
        self.mime_types = args.mime_types
        self.sandbox = Path(tempfile.mkdtemp(prefix=f"vm-p2-drill-{os.getpid()}-", dir="/private/tmp"))
        self.srv = self.sandbox / "srv"
        self.ngx = self.sandbox / "nginx"
        self.main_conf = self.ngx / "nginx.conf"
        self.port = deploylib.free_port()
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.artifacts_cache = {}
        self.variants_work = self.sandbox / "variant-src"
        self.variants_work.mkdir(parents=True, exist_ok=True)
        self.results = []
        self.observations = []
        self._seq = 0

    def next_tag(self, prefix: str) -> str:
        self._seq += 1
        return f"{prefix}{self._seq}-{int(time.time()) % 1000000}"

    @staticmethod
    def log_tail(text, limit=1200):
        text = (text or "").strip()
        return text if len(text) <= limit else "..." + text[-limit:]

    def run(self, args, timeout=180, env=None, check=False):
        proc = subprocess.run(
            [str(a) for a in args], capture_output=True, text=True, timeout=timeout, env=env
        )
        if check and proc.returncode != 0:
            raise AssertionError(
                f"命令失败 rc={proc.returncode}: {' '.join(str(a) for a in args)}\n{self.log_tail(proc.stderr)}"
            )
        return proc

    def variant(self, tag: str, fresh: bool = False) -> Path:
        if fresh or tag not in self.artifacts_cache:
            build_id = f"drill-{tag}-{self.next_tag(tag)}"[:120]
            self.artifacts_cache[tag] = make_artifact_variant(self.artifact, self.variants_work, build_id)
        return self.artifacts_cache[tag]

    def reload_cmd(self):
        return f"{self.nginx_bin} -c {self.main_conf} -s reload"

    def start_cmd(self):
        return f"{self.nginx_bin} -c {self.main_conf}"

    def install_base_args(self, art):
        return [
            sys.executable, str(HERE / "install_build.py"),
            "--artifact", str(art),
            "--root", str(self.srv),
            "--nginx-dir", str(self.ngx),
            "--nginx-bin", str(self.nginx_bin),
            "--mime-types", str(self.mime_types),
            "--reload-cmd", self.reload_cmd(),
            "--start-cmd", self.start_cmd(),
            "--listen", f"listen 127.0.0.1:{self.port};",
            "--smoke-url", self.base_url,
            "--server-name", "localhost",
        ]

    def install(self, art, extra=None, env=None, timeout=180, check=True, override_listen=None):
        args = self.install_base_args(art)
        if override_listen is not None:
            idx = args.index("--listen")
            args[idx + 1] = override_listen
        if extra:
            args.extend(extra)
        proc = self.run(args, timeout=timeout, env=env, check=False)
        if check and proc.returncode != 0:
            raise AssertionError(f"install_build 失败 rc={proc.returncode}\nSTDOUT:{proc.stdout}\nSTDERR:{self.log_tail(proc.stderr)}")
        return proc

    def rollback(self, build_id=None, extra=None, check=False):
        args = [
            sys.executable, str(HERE / "rollback.py"),
            "--root", str(self.srv),
            "--nginx-dir" if False else "--nginx-dir", str(self.ngx),
            "--nginx-bin", str(self.nginx_bin),
            "--reload-cmd", self.reload_cmd(),
            "--start-cmd", self.start_cmd(),
            "--smoke-url", self.base_url,
        ]
        if build_id:
            args += ["--build-id", build_id]
        if extra:
            args.extend(extra)
        return self.run(args, check=check)

    def active_target(self):
        active = self.ngx / "active.conf"
        if active.is_symlink():
            return Path(os.readlink(active)).name.removesuffix(".conf")
        return None

    def online_build_id(self):
        try:
            status, _, body = smoke_mod.request(self.base_url, "/build-info.json", timeout=3.0)
            if status != 200:
                return None
            return json.loads(body.decode("utf-8")).get("build_id")
        except Exception:
            return None

    def health_errors(self, expected_id):
        errors = []
        active_id = self.active_target()
        if active_id != expected_id:
            errors.append(f"active.conf 指向 {active_id}，期望 {expected_id}")
        served = self.online_build_id()
        if served != expected_id:
            errors.append(f"线上 build_id={served}，期望 {expected_id}")
        build_dir = self.srv / "web-builds" / expected_id
        if not build_dir.is_dir():
            errors.append(f"活动构建目录不存在：{build_dir}")
        else:
            smoke_errors = smoke_mod.run_smoke(self.base_url, build_dir, expect_hsts=False)
            if smoke_errors:
                errors.extend(f"smoke: {e}" for e in smoke_errors[:5])
        for bad in ("/api", "/api/score", "/definitely-missing-drill"):
            try:
                status, _, body = smoke_mod.request(self.base_url, bad, timeout=5)
            except Exception as exc:
                errors.append(f"{bad} 请求异常：{exc}")
                continue
            if status != 404 or b"noindex" not in body:
                errors.append(f"{bad} 未返回带 noindex 的 404（status={status}）")
        return errors

    def write_main_conf(self):
        for sub in ("run", "logs", "client_body", "proxy", "fastcgi", "uwsgi", "scgi"):
            (self.sandbox / sub).mkdir(parents=True, exist_ok=True)
        (self.ngx / "sites").mkdir(parents=True, exist_ok=True)
        active = self.ngx / "active.conf"
        if not active.exists() and not active.is_symlink():
            active.write_text("# initial empty config before first deploy\n", encoding="utf-8")
        self.main_conf.write_text(
            render_nginx.render(
                deploylib.MAIN_TEMPLATE,
                {
                    "RUN_DIR": str(self.sandbox / "run"),
                    "LOG_DIR": str(self.sandbox / "logs"),
                    "MIME_TYPES": self.mime_types,
                    "SITE_CONF": str(active),
                },
            ),
            encoding="utf-8",
        )

    def ensure_nginx_running(self):
        self.write_main_conf()
        if self.online_build_id() is not None:
            return
        pid_file = self.sandbox / "run" / "nginx.pid"
        if not pid_file.is_file():
            self.run([self.nginx_bin, "-t", "-c", str(self.main_conf)], check=True)
            self.run([self.nginx_bin, "-c", str(self.main_conf)], check=True)
        deadline = time.time() + 10
        while time.time() < deadline:
            # 首发前 active.conf 只有占位注释，Nginx 还没有监听端口但 master 已就绪；
            # 首个 install_build 的 reload 会打开监听，因此这里以 pid 存活为就绪条件。
            if pid_file.is_file():
                try:
                    os.kill(int(pid_file.read_text(encoding="utf-8").strip()), 0)
                    return
                except (OSError, ValueError):
                    pass
            try:
                with socket.create_connection(("127.0.0.1", self.port), timeout=0.3):
                    return
            except OSError:
                time.sleep(0.1)
        raise AssertionError("Nginx 启动后 master 未就绪")

    def stop_nginx(self):
        pid_file = self.sandbox / "run" / "nginx.pid"
        if pid_file.is_file():
            self.run([self.nginx_bin, "-c", str(self.main_conf), "-s", "stop"], timeout=10)
            deadline = time.time() + 8
            while time.time() < deadline and pid_file.exists():
                time.sleep(0.1)

    def scenario(self, code, title, fn, gate=True):
        prev = self.online_build_id()
        t0 = time.time()
        record = {"id": code, "title": title, "gate": gate, "before_build_id": prev}
        try:
            record["details"] = fn() or {}
            record["status"] = "PASS"
        except Exception as exc:
            record["status"] = "FAIL"
            record["error"] = str(exc)
            record["details"] = {"exception": str(exc)}
        record["after_build_id"] = self.online_build_id()
        record["seconds"] = round(time.time() - t0, 3)
        self.results.append(record)
        print(f"[{record['status']}] {code} {title} ({record['seconds']}s)", flush=True)
        return record["status"] == "PASS"

    # ---- D1 正常发布 ----
    def scenario_1(self):
        self.ensure_nginx_running()
        art_a = self.variant("A", fresh=True)
        build_id = json.loads((art_a / "build-info.json").read_text(encoding="utf-8"))["build_id"]
        self.install(art_a)
        errs = self.health_errors(build_id)
        assert not errs, errs
        assert verify_artifact.verify(self.srv / "web-builds" / build_id) == []
        return {
            "build_id": build_id,
            "active_conf_target": f"sites/{build_id}.conf",
            "assertions": ["首页与代表页 200", "/market 301 到 /rankings/ 且保留 query", "未知路径与 /api/* 真 404 noindex no-store", "CSP/安全头/缓存头/gzip 通过", "全量 smoke.run_smoke 通过"],
        }

    # ---- D2 坏制品阻断 ----
    def scenario_2(self):
        base_id = self.active_target()
        assert base_id
        evidence = {}

        # (a) 篡改文件字节、不重算哈希
        bad_a = make_artifact_variant_copy(self.artifact, self.variants_work, self.fix_id("bad-tamper"))
        def tinker(dst):
            (dst / "site" / "robots.txt").write_text("User-agent: *\nDisallow: /tampered\n", encoding="utf-8")
        # 直接修改文件而不走 make_artifact_variant 的重算哈希流程
        tinker(bad_a)
        bad_a_id = json.loads((bad_a / "build-info.json").read_text(encoding="utf-8"))["build_id"]
        proc = self.install(bad_a, check=False)
        assert proc.returncode != 0, "篡改字节不改 manifest 的制品居然发布成功"
        assert not (self.srv / "web-builds" / bad_a_id).exists(), "失败制品目录未清理"
        evidence["a_tampered_bytes"] = {"rc": proc.returncode, "cleaned": True, "stderr_tail": self.log_tail_text(proc.stderr, 300)}

        # (b1) 首页 HTML 去掉模型版本号但重算所有哈希：必须被候选 smoke 拦截
        def break_home(dst):
            mver = json.loads((dst / "build-info.json").read_text(encoding="utf-8"))["model_version"]
            idx = dst / "site" / "index.html"
            txt = idx.read_text(encoding="utf-8")
            assert mver in txt, f"首页未包含模型版本 {mver}"
            idx.write_text(txt.replace(mver, "v0.0-untrusted"), encoding="utf-8")
        bad_b1 = make_artifact_variant(self.artifact, self.variants_work, self.fix_id("bad-home"), mutator=break_home)
        proc = self.install(bad_b1, check=False)
        assert proc.returncode != 0, "首页模型版本被破坏但候选 smoke 放行上线"
        assert self.active_target() == base_id, "候选 smoke 失败却切换了线上指针"
        evidence["b1_home_model_version_stripped"] = {"rc": proc.returncode, "rejected_before_switch": True, "stderr_tail": self.log_tail_text(proc.stderr, 400)}

        # (b2) robots.txt 改成 Allow All 且重算哈希：探测门禁边界（记录是否拦截）
        def break_robots(dst):
            (dst / "site" / "robots.txt").write_text("User-agent: *\nAllow: /\n", encoding="utf-8")
        bad_b2 = make_artifact_variant( self.artifact, self.variants_work, self.fix_id("bad-robots"), mutator=break_robots)
        proc = self.install(bad_b2, check=False)
        active_after_b2 = self.active_target()
        evidence["b2_robots_allow_all"] = {
            "rc": proc.returncode,
            "active_after": active_after_b2,
            "stderr_tail": self.log_tail_text(proc.stderr, 400),
        }
        if proc.returncode == 0 and active_after_b2 != base_id:
            self.observations.append({
                "severity": "P2",
                "title": "robots.txt 被改为 Allow All（移除 Disallow: /api/ 与 Sitemap）但哈希自洽时未被 smoke 拦截",
                "evidence": "verify_artifact 只检查文件存在与哈希自洽；smoke 检查运行态 robots 含 'Disallow: /api/'，坏内容先被切到线上才在 online smoke 触发失败并自动回滚（或者跑通则未回滚）。建议把 robots 关键规则纳入 verify_artifact.py 在候选切流前阻断。",
            })
            if self.online_build_id() != base_id:
                rb = self.rollback(base_id)
                assert rb.returncode == 0, f"恢复 base 失败：{rb.stderr}"
            base_id = self.active_target()

        # (c1) tar.gz 路径穿越条目
        tar_traverse = self.sandbox / "evil-traverse.tar.gz"
        with tarfile.open(tar_traverse, "w:gz") as tf:
            ti = tarfile.TarInfo("../evil.txt")
            payload = b"pwned"
            ti.size = len(payload)
            import io
            tf.addfile(ti, io.BytesIO(payload))
        web_builds_evil = self.srv / "web-builds" / "evil.txt"
        proc_t = self.install(tar_traverse, check=False)
        assert proc_t.returncode != 0, "路径穿越 tar.gz 未被拒绝"
        assert not web_builds_evil.exists(), "路径穿越文件被写入 web-builds"

        # (c2) tar.gz 含符号链接逃逸条目
        outside_target = self.sandbox / "outside-marker.txt"
        outside_target.write_text("outside-intact", encoding="utf-8")
        tar_sym = self.sandbox / "evil-sym.tar.gz"
        with tarfile.open(tar_sym, "w:gz") as tf:
            ti = tarfile.TarInfo("site/linked.txt")
            ti.type = tarfile.SYMTYPE
            ti.linkname = str(outside_target)
            tf.addfile(ti)
        proc_s = self.install(tar_sym, check=False)
        assert proc_s.returncode != 0, "含 symlink 的 tar.gz 未被拒绝"
        assert outside_target.read_text(encoding="utf-8") == "outside-intact"
        evidence["c_archive_attacks"] = {
            "path_traversal_rc": proc_t.returncode,
            "symlink_rc": proc_s.returncode,
            "no_escape_written": True,
        }

        errs = self.health_errors(base_id)
        assert not errs, errs
        return evidence

    @staticmethod
    def fix_id(prefix):
        return f"{prefix}-{int(time.time()*1000) % 100000000}"

    @staticmethod
    def log_tail_text(text, n):
        return DrillRunner.log_tail(text, n)

    # ---- D3 错误 Nginx 配置阻断 ----
    def scenario_3(self):
        base_id = self.active_target()
        art_b = self.variant("B", fresh=True)
        b_id = json.loads((art_b / "build-info.json").read_text(encoding="utf-8"))["build_id"]
        # --listen 写入生产 sites/<build_id>.conf；候选 smoke 用独立临时端口不受影响，切换后 nginx -t 失败并自动恢复
        proc = self.install(art_b, check=False, override_listen="listen 127.0.0.1:99999;")
        assert proc.returncode != 0, f"非法 listen 99999 未被 nginx -t 拦截：{proc.stdout}"
        errs = self.health_errors(base_id)
        assert not errs, f"非法 Nginx 配置失败后未健康恢复原版本 {base_id}：{errs}"
        cleaned = not (self.srv / "web-builds" / b_id).exists()
        assert cleaned, f"失败构建目录未清理：{b_id}"
        assert not (self.ngx / "sites" / f"{b_id}.conf").exists(), "失败站点配置未清理"

        # 额外测试：候选阶段 nginx 配置直接语法错误（通过 --server-name 注入非法字符或 --http-port 非法）
        # 将 server-name 设为带空格+分号+非法指令名，render_nginx 直接替换，导致 candidate_smoke 的 nginx 启动失败
        art_cand = self.variant("CAND", fresh=True)
        proc_cand = self.install(art_cand, check=False, extra=["--server-name", "bad;\ninvalid_directive_xyz"])
        assert proc_cand.returncode != 0, "候选 Nginx 语法错误未被候选 smoke 拦截"
        assert self.active_target() == base_id
        return {
            "production_nginx_t_failure": {"rc": proc.returncode, "restored_to": base_id, "failed_dir_cleaned": cleaned},
            "candidate_smoke_syntax_failure": {"rc": proc_cand.returncode, "active_still": base_id},
        }

    # ---- D4 切换后回滚 ----
    def scenario_4(self):
        base_now = self.active_target()
        art_a = self.variant("A", fresh=False)
        art_b = self.variant("B", fresh=True)
        a_id = json.loads((art_a / "build-info.json").read_text(encoding="utf-8"))["build_id"]
        b_id = json.loads((art_b / "build-info.json").read_text(encoding="utf-8"))["build_id"]

        # 确保 A 已在 web-builds 中：若 A 之前未被部署或已被清理，先部署 A 再部署 B
        if not (self.srv / "web-builds" / a_id).is_dir():
            self.install(art_a)
        elif self.active_target() != a_id:
            # A 目录在但不是活动版，用 rollback 或直接部署恢复；直接部署可能因 build_id 已存在被拒，改走 rollback
            rb0 = self.rollback(a_id)
            assert rb0.returncode == 0, f"预置切回 A 失败：{rb0.stderr}"
        assert self.online_build_id() == a_id, f"前置 A 未在线：{self.online_build_id()} vs {a_id}"

        # 1) 手动回滚：A -> B -> rollback --build-id A
        self.install(art_b)
        assert self.online_build_id() == b_id
        rb = self.rollback(a_id)
        assert rb.returncode == 0, f"手动 rollback 失败：{rb.stderr}"
        errs = self.health_errors(a_id)
        assert not errs, errs
        prev_file = (self.srv / "previous").read_text(encoding="utf-8").strip()
        assert prev_file == b_id, f"回滚后 previous 应更新为 B ({b_id})，实际 {prev_file}"

        # 2) 自动回滚：A 在线时部署全新构建 A2；线上 smoke 经由代理在新版本在线时让 /robots.txt 返回 500
        #    （候选 smoke 走独立临时 Nginx 仍通过），触发「切换后线上 smoke 失败，已自动回滚」并恢复到 A。
        art_a2 = self.variant("A2-auto", fresh=True)
        a2_id = json.loads((art_a2 / "build-info.json").read_text(encoding="utf-8"))["build_id"]
        proxy = OnlineFailureProxy(self.base_url, new_build_id=a2_id, old_build_id=a_id)
        try:
            proc = self.install(art_a2, extra=["--smoke-url", proxy.url], check=False)
        finally:
            proxy.close()
        assert proc.returncode != 0, "线上 smoke 失败时发布居然成功"
        assert "切换后线上 smoke 失败" in proc.stderr, f"未走到切换后 smoke 失败分支：{self.log_tail_text(proc.stderr, 600)}"
        assert "回滚后复验通过" in proc.stderr, f"回滚后复验未通过：{self.log_tail_text(proc.stderr, 600)}"
        errs = self.health_errors(a_id)
        assert not errs, f"自动回滚后线上不是健康的 A ({a_id})：{errs}\n{self.log_tail_text(proc.stderr, 600)}"
        assert not (self.srv / "web-builds" / a2_id).exists(), "自动回滚后失败的新构建目录未清理"
        return {
            "manual_rollback": f"{b_id} -> {a_id} 通过（previous={b_id}）",
            "auto_rollback": f"切换后线上 smoke 失败（代理令 /robots.txt 返回 500）后，自动从 {a2_id} 切回 {a_id} 并复验通过",
            "auto_rc": proc.returncode,
            "before_scenario_active": base_now,
        }

    # ---- D5 并发 flock 实测 ----
    def write_nginx_wrapper(self):
        wrapper = self.sandbox / "wrap-nginx.py"
        real = self.nginx_bin
        events_file = self.sandbox / "test-events.jsonl"
        wrapper.write_text(
            f"#!{sys.executable}\n"
            "import json, os, subprocess, sys, time\n"
            f"REAL = {real!r}\n"
            f"EVENTS = {str(events_file)!r}\n"
            "if len(sys.argv) > 1 and sys.argv[1] == '-t':\n"
            "    with open(EVENTS, 'a', encoding='utf-8') as f:\n"
            "        f.write(json.dumps({'kind': 'begin', 'pid': os.getpid(), 'ts': time.time()}) + '\\n')\n"
            "    time.sleep(1.2)\n"
            "    proc = subprocess.run([REAL] + sys.argv[1:], capture_output=True)\n"
            "    time.sleep(0.8)\n"
            "    with open(EVENTS, 'a', encoding='utf-8') as f:\n"
            "        f.write(json.dumps({'kind': 'end', 'pid': os.getpid(), 'ts': time.time()}) + '\\n')\n"
            "    sys.stdout.buffer.write(proc.stdout)\n"
            "    sys.stderr.buffer.write(proc.stderr)\n"
            "    sys.exit(proc.returncode)\n"
            f"os.execv({real!r}, [{real!r}] + sys.argv[1:])\n",
            encoding="utf-8",
        )
        wrapper.chmod(0o755)
        return wrapper, events_file

    def scenario_5(self):
        wrapper, events_file = self.write_nginx_wrapper()
        if events_file.exists():
            events_file.unlink()
        art_c = self.variant("C", fresh=True)
        art_d = self.variant("D", fresh=True)
        c_id = json.loads((art_c / "build-info.json").read_text(encoding="utf-8"))["build_id"]
        d_id = json.loads((art_d / "build-info.json").read_text(encoding="utf-8"))["build_id"]

        procs = []
        for art in (art_c, art_d):
            args = [
                sys.executable, str(HERE / "install_build.py"),
                "--artifact", str(art),
                "--root", str(self.srv), "--nginx-dir", str(self.ngx),
                "--nginx-bin", str(wrapper), "--mime-types", str(self.mime_types),
                "--reload-cmd", self.reload_cmd(), "--start-cmd" if False else "--start-cmd", self.start_cmd(),
                "--listen", f"listen 127.0.0.1:{self.port};", "--smoke-url", self.base_url,
            ]
            procs.append(subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True))
        results_p = []
        for p in procs:
            out, err = p.communicate(timeout=180)
            results_p.append((p.returncode, out, self.log_tail_text(err, 400)))
        assert all(rc == 0 for rc, _, _ in results_p), f"并发发布存在失败进程：{results_p}"

        events = [json.loads(line) for line in events_file.read_text(encoding="utf-8").splitlines() if line.strip()]
        intervals, open_starts = [], {}
        for ev in events:
            if ev["kind"] == "begin":
                open_starts.setdefault(ev["pid"], []).append(ev["ts"])
            elif ev["kind"] == "end" and open_starts.get(ev["pid"]):
                intervals.append((open_starts[ev["pid"]].pop(0), ev["ts"], ev["pid"]))
        overlaps = [
            (intervals[i], intervals[j])
            for i in range(len(intervals))
            for j in range(i + 1, len(intervals))
            if intervals[i][2] != intervals[j][2]
            and intervals_overlap(intervals[i][0], intervals[i][1], intervals[j][0], intervals[j][1])
        ]
        assert not overlaps, f"不同进程的 nginx -t 临界区重叠（flock 未生效）：{overlaps}"
        assert len({iv[2] for iv in intervals}) == 2, f"事件文件未捕获两个不同进程的临界区：{events[:5]}"

        parsed = [json.loads(line) for line in (self.srv / "deploy-log.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
        online = self.online_build_id()
        assert online in (c_id, d_id), f"并发结束后线上 {online} 不是 C/D 之一"
        errs = self.health_errors(online)
        assert not errs, errs
        return {
            "both_rc": [rc for rc, _, _ in results_p],
            "winner_build_id": online,
            "distinct_pids_observed": len({iv[2] for iv in intervals}),
            "critical_intervals_recorded": len(intervals),
            "critical_section_overlaps": len(overlaps),
            "deploy_log_records": len(parsed),
        }

    # ---- D6 保留与回滚 ----
    def scenario_6(self):
        keep = 3
        tags = [f"RET{i}" for i in range(1, 7)]
        base_ids = []
        for tag in tags:
            art = self.variant(tag, fresh=True)
            self.install(art, extra=["--keep", str(keep)])
            base_ids.append(json.loads((art / "build-info.json").read_text(encoding="utf-8"))["build_id"])
        active_now = self.active_target()
        prev_now = (self.srv / "previous").read_text(encoding="utf-8").strip()
        dirs = sorted(p.name for p in (self.srv / "web-builds").iterdir() if p.is_dir() and not p.name.startswith("."))
        assert active_now in dirs and prev_now in dirs, f"active/previous 被误清理：dirs={dirs}"
        assert len(dirs) <= keep + 2, f"保留目录超出 keep+protected 上限：{dirs}"

        # 回滚到保留的最老构建（dirs 按字典序排序，用 mtime 最早的保留构建）
        oldest = min(
            dirs,
            key=lambda name: (self.srv / "web-builds" / name / "build-info.json").stat().st_mtime,
        )
        if oldest == active_now:
            oldest = sorted(dirs, key=lambda name: (self.srv / "web-builds" / name / "build-info.json").stat().st_mtime)[1]
        rb = self.rollback(oldest)
        assert rb.returncode == 0, f"回滚到保留构建 {oldest} 失败：{self.log_tail_text(rb.stderr)}"
        errs = self.health_errors(oldest)
        assert not errs, errs

        assets_dir = self.srv / "assets"
        old_orphan = assets_dir / "old-unreferenced-test.txt"
        fresh_orphan = assets_dir / "fresh-unreferenced-test.txt"
        old_orphan.write_text("old", encoding="utf-8")
        ts = time.time() - 31 * 86400
        os.utime(old_orphan, (ts, ts))
        fresh_orphan.write_text("fresh", encoding="utf-8")
        art_next = self.variant("PRUNE-NEXT", fresh=True)
        self.install(art_next, extra=["--keep", str(keep)])
        assert not old_orphan.exists(), "超过 30 天且无人引用的资产未被 prune 清理"
        assert fresh_orphan.exists(), "30 天缓冲期内的孤儿资产被误删"
        return {
            "keep_param": keep,
            "retained_after_6_installs": len(dirs),
            "retained_dirs": dirs,
            "oldest_retained_rollback_target": oldest,
            "orphan_asset_30d_rule": "verified (>31d unreferenced removed; fresh preserved)",
        }

    # ---- D7 备份恢复 ----
    def scenario_7(self):
        cur_before = self.active_target()
        assert cur_before
        errs = self.health_errors(cur_before)
        assert not errs, errs
        backup_root = self.sandbox_backup_dir()
        backup_root.mkdir(parents=True, exist_ok=True)
        srv_manifest = tree_manifest(self.srv)
        ngx_manifest = tree_manifest(self.ngx)
        (backup_root / "srv-files.json").write_text(json.dumps(srv_manifest, indent=2), encoding="utf-8")
        (backup_root / "nginx-files.json").write_text(json.dumps(ngx_manifest, indent=2), encoding="utf-8")
        tar_srv = backup_root / "srv-backup.tar.gz"
        tar_ngx = backup_root / "nginx-backup.tar.gz"
        make_tar(self.srv, tar_srv)
        make_tar(self.ngx, tar_ngx)
        (backup_root / "backup-meta.json").write_text(json.dumps({
            "created_at_epoch": time.time(),
            "active_build_id": cur_before,
            "srv_archive_sha256": sha256_file(tar_srv),
            "ngx_archive_sha256": sha256_file(tar_ngx),
        }, indent=2), encoding="utf-8")
        t_backup_done = time.time()
        meta_dir = self.out_dir / "last-backup-manifests"
        if meta_dir.exists():
            shutil.rmtree(meta_dir)
        meta_dir.mkdir(parents=True)
        for fn in ("srv-files.json", "nginx-files.json", "backup-meta.json"):
            shutil.copyfile(backup_root / fn, meta_dir / fn)

        # 灾难：停止 Nginx 并整体移走原目录
        t_disaster = time.time()
        self.stop_nginx()
        os.rename(self.srv, self.sandbox / "disaster-lost-srv")
        os.rename(self.ngx, self.sandbox / "disaster-lost-ngx")

        # 按架构写死的绝对 root 约束，在原路径恢复
        self.srv.mkdir(parents=True, exist_ok=True)
        self.ngx.mkdir(parents=True, exist_ok=True)
        self.run(["tar", "-xzf", str(tar_srv), "-C", str(self.srv)], check=True)
        self.run(["tar", "-xzf", str(tar_ngx), "-C", str(self.ngx)], check=True)
        restored_srv = tree_manifest(self.srv)
        restored_ngx = tree_manifest(self.ngx)
        srv_diff = [k for k, v in srv_manifest.items() if restored_srv.get(k) != v]
        ngx_diff = [k for k, v in ngx_manifest.items() if restored_ngx.get(k) != v]
        assert not srv_diff and not ngx_diff, f"恢复文件哈希/软链接不一致：srv={srv_diff[:3]} ngx={ngx_diff[:3]}"

        self.write_main_conf()
        self.run([self.nginx_bin, "-t", "-c", str(self.main_conf)], check=True)
        self.run([self.nginx_bin, "-c", str(self.main_conf)], check=True)
        deadline = time.time() + 10
        while time.time() < deadline and self.online_build_id() != cur_before:
            time.sleep(0.1)
        t_restored = time.time()
        build_dir = self.srv / "web-builds" / cur_before
        verify_errs = verify_artifact.verify(build_dir)
        smoke_errs = smoke_mod.run_smoke(self.base_url, build_dir, expect_hsts=False)
        rto = round(t_restored - t_disaster, 3)
        window = round(t_disaster - t_backup_done, 3)
        assert not verify_errs, verify_errs[:3]
        assert not smoke_errs, smoke_errs[:5]
        assert rto < TARGET_RTO_SECONDS and window < TARGET_RPO_SECONDS
        return {
            "scope": "本地单节点模拟备份/恢复（非腾讯云跨地域/跨账号对象存储异地备份）",
            "restored_build_id": cur_before,
            "entries_verified": len(srv_manifest) + len(ngx_manifest),
            "hash_mismatches": 0,
            "rto_seconds_measured": rto,
            "rto_target_seconds": TARGET_RTO_SECONDS,
            "rpo_window_after_backup_seconds": window,
            "rpo_target_seconds": TARGET_SCRIPT_RPO if False else TARGET_RPO_SECONDS,
            "rto_pass": rto < TARGET_RTO_SECONDS,
            "rpo_pass": window < TARGET_RPO_SECONDS,
        }

    def sandbox_backup_dir(self):
        return self.sandbox / "backup-store"


def make_artifact_variant_copy(base: Path, work: Path, build_id: str) -> Path:
    """复制制品目录但故意不更新 manifest（供篡改负向用例）。"""
    assert re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$", build_id)
    dst = work / build_id
    if dst.exists():
        shutil.rmtree(dst)
    copy_tree(base, dst)
    info_path = dst / "build-info.json"
    info = json.loads(info_path.read_text(encoding="utf-8"))
    info["build_id"] = build_id
    text = json.dumps(info, ensure_ascii=False, indent=2) + "\n"
    info_path.write_text(text, encoding="utf-8")
    (dst / "site" / "build-info.json").write_text(text, encoding="utf-8")
    return dst


def render_report_md(payload: dict) -> str:
    lines = [
        "# Valuemoto 阶段二发布与容灾演练报告（本地真实 Nginx）",
        "",
        f"- 演练时间：{payload['started_at']} ~ {payload['finished_at']}",
        f"- 总体结论：**{payload['summary']['overall']}**（{payload['summary']['passed']}/{payload['summary']['total']} 通过）",
        f"- Git HEAD：`{payload['environment']['git_head']}`；deploy/ 未提交变更文件数：{len(payload['environment']['deploy_working_tree_dirty'])}",
        "- 演练性质：本机临时沙箱中运行真实 `nginx` 与仓库 `install_build.py` / `rollback.py` / `smoke.py` / `verify_artifact.py`，非模拟控制流。",
        "",
        "## 1. 场景结果",
        "",
        "| 编号 | 场景 | 结果 | 前 build_id | 后 build_id | 耗时(s) |",
        "| --- | --- | --- | --- | --- | ---: |",
    ]
    for s in payload["scenarios"]:
        lines.append(f"| {s['id']} | {s['title']} | **{s['status']}** | `{str(s.get('before_build_id'))[:22]}` | `{str(s.get('after_build_id'))[:22]}` | {s['seconds']} |")
    lines += ["", "## 2. 逐场景证据明细", ""]
    for s in payload["scenarios"]:
        lines.append(f"### {s['id']} {s['title']} — {s['status']}")
        lines.append("")
        lines.append("```json")
        lines.append(json.dumps(s.get("details", {}), ensure_ascii=False, indent=2)[:6000])
        if s.get("error"):
            lines.append(f"ERROR: {s['error']}")
        lines.append("```")
        lines.append("")
    obs = payload.get("observations") or []
    lines += ["## 3. 演练发现的缺口与观察", ""]
    if not obs:
        lines.append("本次演练范围内未发现额外未拦截缺陷；全部硬准出断言通过。")
    else:
        for item in obs:
            lines.append(f"- **[{item['severity']}] {item['title']}**：{item['evidence']}")
    lines += ["", "## 4. 本地演练无法替代的腾讯云生产上线项", ""]
    lines += [f"- {item}" for item in payload["cloud_only_items"]]
    lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Valuemoto 阶段二发布与容灾本地演练")
    parser.add_argument("--artifact", default="web/dist-artifact")
    parser.add_argument("--out-dir", default="reports/phase2/drills")
    parser.add_argument("--nginx-bin", default="nginx")
    parser.add_argument("--mime-types", default="/opt/homebrew/etc/nginx/mime.types")
    parser.add_argument("--keep-sandbox", action="store_true")
    args = parser.parse_args(argv)

    runner = DrillRunner(args)
    print(f"[drill] 沙箱目录：{runner.sandbox}", flush=True)
    start_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    script_hashes = {name: sha256_file(HERE / name) for name in SCRIPT_FILES if (HERE / name).is_file()}
    git_head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=HERE.parent, capture_output=True, text=True).stdout.strip()
    git_dirty = subprocess.run(["git", "status", "--porcelain", "deploy/"], cwd=HERE.parent, capture_output=True, text=True).stdout.strip().splitlines()

    try:
        runner.scenario("D1", "正常发布与切流（真实 Nginx 主实例）", runner.scenario_1)
        runner.scenario("D2", "坏制品阻断（篡改/内容损坏/路径穿越与 symlink）", runner.scenario_2)
        runner.scenario("D3", "错误 Nginx 配置阻断与自动恢复", runner.scenario_3)
        runner.scenario("D4", "切换后回滚（手动回滚 + 线上 smoke 失败自动回滚）", runner.scenario_4)
        runner.scenario("D5", "并发发布串行化（flock 临界区重叠实测）", runner.scenario_5)
        runner.scenario("D6", "历史构建保留与 30 天孤儿资产清理保护", runner.scenario_6)
        runner.scenario("D7", "备份与灾难恢复演练（RPO/RTO 实测）", runner.scenario_7)
    finally:
        try:
            runner.stop_nginx()
        except Exception as exc:
            print(f"[drill] 停止 Nginx 警告：{exc}", file=sys.stderr)
        for name, src in (
            ("deploy-log.jsonl", runner.srv / "deploy-log.jsonl"),
            ("nginx-error.log", runner.sandbox / "logs" / "error.log"),
        ):
            if src.is_file():
                shutil.copyfile(src, runner.out_dir / name)
        if args.keep_sandbox:
            print(f"[drill] 保留沙箱：{runner.sandbox}")
        elif runner.sandbox.exists():
            shutil.rmtree(runner.sandbox, ignore_errors=True)

    failed = [r for r in runner.results if r["status"] != "PASS"]
    payload = {
        "started_at": start_iso,
        "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "environment": {
            "platform": sys.platform,
            "python": sys.version.split()[0],
            "nginx_bin": runner.nginx_bin,
            "git_head": git_head,
            "deploy_working_tree_dirty": git_dirty,
            "tested_script_sha256": script_hashes,
            "source_artifact": str(runner.artifact),
        },
        "summary": {
            "total": len(runner.results),
            "passed": len(runner.results) - len(failed),
            "failed": len(failed),
            "overall": "PASS" if not failed else "FAIL",
        },
        "scenarios": runner.results,
        "observations": runner.observations,
        "cloud_only_items": [
            "腾讯云生产机专用 SSH 部署用户、authorized_keys 强制命令 + restrict 选项、禁止密码/shell/端口转发与防火墙规则实测",
            "GitHub production Environment 审批保护、DEPLOY_SSH_KEY / ROLLBACK_SSH_KEY / DEPLOY_KNOWN_HOSTS 真实下发与轮换测试",
            "腾讯云 COS 跨地域/跨账号私有备份桶、KMS 独立托管密钥、备份保留策略（30 日 + 12 月）与 25 小时未备份告警",
            "真实 TLS 证书自动续期（30/14/7/1 天告警）、HSTS 子域确认与腾讯云监控/外部 HTTPS 探针联通",
        ],
    }
    runner.out_dir.mkdir(parents=True, exist_ok=True)
    (runner.out_dir / "results.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (runner.out_dir / "report.md").write_text(render_report_md(payload), encoding="utf-8")
    print(f"\n[drill] 汇总：{payload['summary']['passed']}/{payload['summary']['total']} PASS → {payload['summary']['overall']}")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
