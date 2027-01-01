#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""部署链契约测试：制品校验、安全解包、安装/切换/回滚、锁与发布绑定。

仅依赖标准库与仓库内脚本；真实 Nginx 的 301/404/缓存头/压缩由 smoke 演练覆盖。
这里用一个只响应 `-t` 的假 nginx 验证控制流（失败回滚、重复 build_id、assets 冲突）。
"""
from __future__ import annotations

import fcntl
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEPLOY = ROOT / "deploy"
WEB = ROOT / "web"
ARTIFACT = WEB / "dist-artifact"

if str(DEPLOY) not in sys.path:
    sys.path.insert(0, str(DEPLOY))

import forced_deploy  # noqa: E402
import forced_rollback  # noqa: E402
import smoke  # noqa: E402
import unpack_artifact  # noqa: E402
import verify_artifact  # noqa: E402


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def rebuild_manifest(artifact: Path) -> None:
    rels = sorted(
        p.relative_to(artifact).as_posix()
        for p in artifact.rglob("*")
        if p.is_file() and p.name != "manifest.sha256"
    )
    (artifact / "manifest.sha256").write_text(
        "".join(f"{sha256_bytes((artifact / rel).read_bytes())}  {rel}\n" for rel in rels),
        encoding="utf-8",
    )


def rewrite_build_info(artifact: Path, info: dict) -> None:
    text = json.dumps(info, ensure_ascii=False, indent=2) + "\n"
    (artifact / "build-info.json").write_text(text, encoding="utf-8")
    (artifact / "site" / "build-info.json").write_text(text, encoding="utf-8")


def add_file(artifact: Path, rel: str, data: bytes, *, register: bool = False) -> None:
    target = artifact / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    info = json.loads((artifact / "build-info.json").read_text(encoding="utf-8"))
    if rel in info["files"] or register:
        info["files"][rel] = {"sha256": sha256_bytes(data), "bytes": len(data)}
        rewrite_build_info(artifact, info)
    rebuild_manifest(artifact)


def clone_artifact(base: Path, dst: Path, build_id: str | None = None) -> Path:
    shutil.copytree(base, dst)
    if build_id:
        info = json.loads((dst / "build-info.json").read_text(encoding="utf-8"))
        info["build_id"] = build_id
        rewrite_build_info(dst, info)
        rebuild_manifest(dst)
    return dst


def make_tar(path: Path, entries) -> Path:
    with tarfile.open(path, "w:gz") as tf:
        for name, kind, payload in entries:
            ti = tarfile.TarInfo(name)
            if kind == "file":
                ti.size = len(payload)
                tf.addfile(ti, io.BytesIO(payload))
            elif kind == "symlink":
                ti.type = tarfile.SYMTYPE
                ti.linkname = payload
                tf.addfile(ti)
    return path


class DeployContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not ARTIFACT.is_dir():
            raise unittest.SkipTest(f"缺少制品目录：{ARTIFACT}（先运行 npm run build:site）")
        cls.base_tmp = Path(tempfile.mkdtemp(prefix="vm-deploy-base-"))
        cls.base_artifact = cls.base_tmp / "artifact"
        shutil.copytree(ARTIFACT, cls.base_artifact)
        cls.node = shutil.which("node")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.base_tmp, ignore_errors=True)

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="vm-deploy-test-"))
        self.root = self.tmp / "srv"
        self.nginx_dir = self.tmp / "nginx"
        self.fake = self.tmp / "fake-nginx"
        self.fake.write_text(
            '#!/bin/sh\nif [ "$1" = "-t" ]; then exit "${FAKE_NGINX_TEST_RC:-0}"; fi\nexit 0\n',
            encoding="utf-8",
        )
        self.fake.chmod(0o755)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ---- helpers ----
    def install(self, artifact: Path, *extra: str, env: dict | None = None):
        full_env = os.environ.copy()
        if env:
            full_env.update(env)
        return subprocess.run(
            [
                sys.executable, str(DEPLOY / "install_build.py"),
                "--artifact", str(artifact),
                "--root", str(self.root),
                "--nginx-dir", str(self.nginx_dir),
                "--nginx-bin", str(self.fake),
                "--reload-cmd", "true",
                "--no-smoke",
                "--listen", "listen 127.0.0.1:18099;",
                *extra,
            ],
            capture_output=True, text=True, env=full_env,
        )

    def rollback(self, *extra: str):
        return subprocess.run(
            [
                sys.executable, str(DEPLOY / "rollback.py"),
                "--root", str(self.root),
                "--nginx-dir", str(self.nginx_dir),
                "--nginx-bin", str(self.fake),
                "--reload-cmd", "true",
                *extra,
            ],
            capture_output=True, text=True,
        )

    def active_id(self):
        link = self.nginx_dir / "active.conf"
        if not link.is_symlink():
            return None
        return Path(os.readlink(link)).name.removesuffix(".conf")

    def log_records(self):
        log = self.root / "deploy-log.jsonl"
        if not log.is_file():
            return []
        return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]

    # ---- ① verify_artifact ----
    def test_verify_accepts_good_artifact(self):
        art = clone_artifact(self.base_artifact, self.tmp / "good")
        self.assertEqual(verify_artifact.verify(art), [])

    def test_verify_rejects_hash_mismatch(self):
        art = clone_artifact(self.base_artifact, self.tmp / "bad-hash")
        (art / "site" / "robots.txt").write_text("tampered\n", encoding="utf-8")
        errors = verify_artifact.verify(art)
        self.assertTrue(any("摘要不符" in e for e in errors), errors)

    def test_verify_rejects_missing_required(self):
        art = clone_artifact(self.base_artifact, self.tmp / "missing")
        (art / "nginx" / "hsts.conf").unlink()
        errors = verify_artifact.verify(art)
        self.assertTrue(any("缺少必需文件：nginx/hsts.conf" in e for e in errors), errors)

    def test_verify_rejects_forbidden_and_unauthorized_files(self):
        art = clone_artifact(self.base_artifact, self.tmp / "forbidden")
        add_file(art, "site/.env", b"SECRET=1\n")
        add_file(art, "site/secret.html", b"<html></html>\n")
        add_file(art, "site/assets/leak.js.map", b"{}")
        errors = verify_artifact.verify(art)
        joined = "\n".join(errors)
        self.assertIn("白名单外/禁止文件：site/.env", joined)
        self.assertIn("未授权 HTML 路径：site/secret.html", joined)
        self.assertIn("白名单外/禁止文件：site/assets/leak.js.map", joined)

    def test_verify_rejects_csp_unsafe_inline_and_generic_hsts(self):
        art = clone_artifact(self.base_artifact, self.tmp / "unsafe-csp")
        sec = (art / "nginx" / "security-headers.conf").read_text(encoding="utf-8")
        sec = sec.replace("script-src 'self' 'sha256-", "script-src 'self' 'unsafe-inline' 'sha256-")
        sec += 'add_header Strict-Transport-Security "max-age=31536000" always;\n'
        (art / "nginx" / "security-headers.conf").write_text(sec, encoding="utf-8")
        info = json.loads((art / "build-info.json").read_text(encoding="utf-8"))
        rel = "nginx/security-headers.conf"
        data = (art / rel).read_bytes()
        info["files"][rel] = {"sha256": sha256_bytes(data), "bytes": len(data)}
        rewrite_build_info(art, info)
        rebuild_manifest(art)
        errors = verify_artifact.verify(art)
        joined = "\n".join(errors)
        self.assertIn("CSP script-src 不得包含 'unsafe-inline'", joined)
        self.assertIn("不得包含 HSTS", joined)

    # ---- ② unpack_artifact ----
    def test_unpack_accepts_normal_and_rejects_unsafe(self):
        good = make_tar(
            self.tmp / "good.tar.gz",
            [("a/b.txt", "file", b"ok"), ("c.txt", "file", b"hi")],
        )
        out = self.tmp / "out"
        unpack_artifact.extract(good, out)
        self.assertEqual((out / "a" / "b.txt").read_bytes(), b"ok")

        cases = {
            "traversal": [("../evil.txt", "file", b"x")],
            "absolute": [("/etc/evil", "file", b"x")],
            "symlink": [("link", "symlink", "/etc/passwd")],
            "duplicate": [("a/b.txt", "file", b"1"), ("a/b.txt", "file", b"2")],
        }
        for name, entries in cases.items():
            with self.subTest(case=name):
                archive = make_tar(self.tmp / f"{name}.tar.gz", entries)
                with self.assertRaises(SystemExit):
                    unpack_artifact.extract(archive, self.tmp / f"out-{name}")

    def test_unpack_rejects_appledouble_dot_underscore_entries(self):
        archive = make_tar(
            self.tmp / "appledouble.tar.gz",
            [("./build-info.json", "file", b"{}"), ("./._build-info.json", "file", b"AppleDouble")],
        )
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; sys.path.insert(0, sys.argv[1]); import unpack_artifact; "
                "unpack_artifact.extract(sys.argv[2], sys.argv[3])",
                str(DEPLOY),
                str(archive),
                str(self.tmp / "out-appledouble"),
            ],
            capture_output=True, text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("AppleDouble", result.stderr)

    # ---- ③ 发布锁绑定 ----
    def test_generate_data_rejects_release_outside_lock(self):
        proc = subprocess.run(
            [
                sys.executable, str(WEB / "scripts" / "generate_data.py"),
                "--release", str(ROOT / "releases" / "not-the-locked-release"),
                "--out", str(self.tmp / "out"),
            ],
            capture_output=True, text=True,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("发布锁", proc.stderr)

    def test_sync_release_check_passes_and_detects_tamper(self):
        if not self.node:
            self.skipTest("需要 node")
        data_dir = self.tmp / "data"
        shutil.copytree(WEB / "src" / "data", data_dir)
        script = str(WEB / "scripts" / "sync_release.mjs")

        ok = subprocess.run(
            [self.node, script, "--check", "--data-dir", str(data_dir)],
            capture_output=True, text=True,
        )
        self.assertEqual(ok.returncode, 0, ok.stderr)

        tampered = data_dir / "release.results.json"
        tampered.write_bytes(tampered.read_bytes() + b" ")
        bad = subprocess.run(
            [self.node, script, "--check", "--data-dir", str(data_dir)],
            capture_output=True, text=True,
        )
        self.assertNotEqual(bad.returncode, 0)

        mismatch = subprocess.run(
            [self.node, script, "--check", "--release", str(ROOT / "releases" / "other"),
             "--data-dir", str(data_dir)],
            capture_output=True, text=True,
        )
        self.assertNotEqual(mismatch.returncode, 0)
        self.assertIn("发布锁", mismatch.stderr)

    # ---- ④ 安装、重复 build_id、assets 冲突、Nginx 失败回滚 ----
    def test_install_then_reject_duplicate_build_id(self):
        art = clone_artifact(self.base_artifact, self.tmp / "a", "verify-build-a")
        first = self.install(art)
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(self.active_id(), "verify-build-a")
        self.assertTrue((self.root / "web-builds" / "verify-build-a").is_dir())
        self.assertTrue(any((self.root / "assets").rglob("*.js")))
        self.assertEqual(self.log_records()[-1]["status"], "success")

        second = self.install(art)
        self.assertNotEqual(second.returncode, 0)
        self.assertIn("build_id 已存在", second.stderr)
        self.assertEqual(self.active_id(), "verify-build-a")

    def test_shared_asset_conflict_blocks_switch(self):
        art_a = clone_artifact(self.base_artifact, self.tmp / "a", "verify-build-a")
        self.assertEqual(self.install(art_a).returncode, 0)

        art_b = clone_artifact(self.base_artifact, self.tmp / "b", "verify-build-b")
        asset = sorted((art_b / "site" / "assets").iterdir())[0]
        add_file(art_b, asset.relative_to(art_b).as_posix(), b"conflicting-bytes")
        blocked = self.install(art_b)
        self.assertNotEqual(blocked.returncode, 0)
        self.assertIn("共享 assets 冲突", blocked.stderr)
        self.assertEqual(self.active_id(), "verify-build-a")
        self.assertFalse((self.root / "web-builds" / "verify-build-b").exists())

    def test_nginx_test_failure_rolls_back_and_cleans_up(self):
        art_a = clone_artifact(self.base_artifact, self.tmp / "a", "verify-build-a")
        self.assertEqual(self.install(art_a).returncode, 0)

        art_b = clone_artifact(self.base_artifact, self.tmp / "b", "verify-build-b")
        failed = self.install(art_b, env={"FAKE_NGINX_TEST_RC": "1"})
        self.assertNotEqual(failed.returncode, 0)
        self.assertEqual(self.active_id(), "verify-build-a")
        self.assertFalse((self.root / "web-builds" / "verify-build-b").exists())
        self.assertFalse((self.nginx_dir / "sites" / "verify-build-b.conf").exists())
        self.assertEqual(self.log_records()[-1]["status"], "failed")

    # ---- ⑤ 回滚 ----
    def test_rollback_switches_and_rejects_same_or_tampered_target(self):
        art_a = clone_artifact(self.base_artifact, self.tmp / "a", "verify-build-a")
        art_b = clone_artifact(self.base_artifact, self.tmp / "b", "verify-build-b")
        self.assertEqual(self.install(art_a).returncode, 0)
        self.assertEqual(self.install(art_b).returncode, 0)
        self.assertEqual(self.active_id(), "verify-build-b")

        rb = self.rollback("--build-id", "verify-build-a")
        self.assertEqual(rb.returncode, 0, rb.stderr)
        self.assertEqual(self.active_id(), "verify-build-a")
        self.assertEqual((self.root / "previous").read_text(encoding="utf-8").strip(), "verify-build-b")
        self.assertEqual(self.log_records()[-1]["action"], "rollback")

        same = self.rollback("--build-id", "verify-build-a")
        self.assertNotEqual(same.returncode, 0)

        tampered = self.root / "web-builds" / "verify-build-b" / "site" / "robots.txt"
        tampered.write_text("tampered\n", encoding="utf-8")
        bad = self.rollback("--build-id", "verify-build-b")
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("目标构建校验失败", bad.stderr)
        self.assertEqual(self.active_id(), "verify-build-a")

    # ---- ⑥ 并发锁 ----
    def test_deploy_lock_is_exclusive(self):
        lock = self.tmp / "deploy.lock"
        code = (
            "import fcntl, os, sys\n"
            "fd = os.open(sys.argv[1], os.O_CREAT | os.O_RDWR)\n"
            "fcntl.flock(fd, fcntl.LOCK_EX)\n"
            "print('locked', flush=True)\n"
            "sys.stdin.readline()\n"
        )
        holder = subprocess.Popen(
            [sys.executable, "-c", code, str(lock)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
        )
        try:
            self.assertEqual(holder.stdout.readline().strip(), "locked")
            fd = os.open(str(lock), os.O_CREAT | os.O_RDWR)
            try:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                os.close(fd)
        finally:
            holder.stdin.write("\n")
            holder.stdin.flush()
            holder.stdin.close()
            holder.wait(timeout=5)
            holder.stdout.close()

    # ---- ⑦ smoke 负向断言 ----
    def test_smoke_security_headers_negative_and_positive(self):
        good = {
            "x-content-type-options": "nosniff",
            "referrer-policy": "strict-origin-when-cross-origin",
            "x-frame-options": "DENY",
            "permissions-policy": "geolocation=(), microphone=(), camera=()",
            "content-security-policy": (
                "default-src 'self'; script-src 'self' 'sha256-abc'; script-src-attr 'none'; "
                "object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
            ),
            "server": "nginx",
        }
        errors = []
        smoke.check_security_headers(dict(good), "/", False, errors)
        self.assertEqual(errors, [])

        def check(overrides, expect_hsts=False):
            headers = dict(good)
            headers.update(overrides)
            found = []
            smoke.check_security_headers(headers, "/", expect_hsts, found)
            return "\n".join(found)

        self.assertIn("缺少 Content-Security-Policy", check({"content-security-policy": ""}))
        self.assertIn(
            "不得包含 'unsafe-inline'",
            check({"content-security-policy": "default-src 'self'; script-src 'self' 'unsafe-inline' 'sha256-x'; script-src-attr 'none'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"}),
        )
        self.assertIn("HSTS", check({}, expect_hsts=True))
        self.assertIn("非 TLS 环境不应返回 HSTS", check({"strict-transport-security": "max-age=31536000"}))
        self.assertIn("Server 头泄露版本号", check({"server": "nginx/1.31.0"}))

    # ---- ⑧ 强制回滚命令白名单 ----
    def test_forced_rollback_parses_only_whitelisted_commands(self):
        self.assertEqual(forced_rollback.parse_original("rollback"), "")
        self.assertEqual(forced_rollback.parse_original("rollback verify-build-a"), "verify-build-a")
        for bad in ("", "deploy x", "rollback a b", "rollback ../x", "rollback; rm -rf /", "rollback 'a b'"):
            self.assertIsNone(forced_rollback.parse_original(bad), bad)

    # ---- ⑨ 强制部署命令白名单 ----
    def test_forced_deploy_parses_only_deploy_command(self):
        self.assertEqual(forced_deploy.parse_original("deploy"), "deploy")
        self.assertEqual(forced_deploy.parse_original("  deploy  "), "deploy")
        for bad in ("", "rollback", "deploy x", "deploy; rm -rf /", "deploy 'a b'", "deploy && id"):
            self.assertIsNone(forced_deploy.parse_original(bad), bad)

    def test_tencent_server_bootstrap_security_contract(self):
        script = DEPLOY / "tencent_server_bootstrap.sh"
        self.assertTrue(script.is_file(), "缺少腾讯云服务器准备脚本")
        text = script.read_text(encoding="utf-8")
        proc = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn('command="/usr/local/sbin/valuemoto-forced-deploy.sh",restrict', text)
        self.assertIn('command="/usr/local/sbin/valuemoto-forced-rollback.sh",restrict', text)
        self.assertIn("chown valuemoto-deploy:valuemoto-deploy /etc/valuemoto/nginx", text)
        self.assertIn("AmbientCapabilities=CAP_NET_BIND_SERVICE", text)
        self.assertNotIn("systemctl disable nginx.service", text)
        self.assertNotIn("/etc/nginx/sites-enabled", text)
        self.assertNotIn("systemctl restart nginx.service", text)
        self.assertNotIn("systemctl stop nginx.service", text)


if __name__ == "__main__":
    unittest.main()
