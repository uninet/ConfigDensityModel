#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""后端/平台自审新增回归测试：路径穿越、防炸弹、回滚链与锁安全（不监听真实端口）。"""
from __future__ import annotations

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
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
DEPLOY = ROOT / "deploy"
if str(DEPLOY) not in sys.path:
    sys.path.insert(0, str(DEPLOY))

import forced_deploy  # noqa: E402
import install_build  # noqa: E402
import rollback  # noqa: E402
import unpack_artifact  # noqa: E402


def make_artifact(src_base: Path, dst: Path, build_id: str) -> Path:
    shutil.copytree(src_base, dst)
    info = json.loads((dst / "build-info.json").read_text(encoding="utf-8"))
    info["build_id"] = build_id
    text = json.dumps(info, ensure_ascii=False, indent=2) + "\n"
    (dst / "build-info.json").write_text(text, encoding="utf-8")
    (dst / "site" / "build-info.json").write_text(text, encoding="utf-8")
    rels = sorted(
        p.relative_to(dst).as_posix()
        for p in dst.rglob("*")
        if p.is_file() and p.name != "manifest.sha256"
    )
    import hashlib
    lines = [
        f"{hashlib.sha256((dst / rel).read_bytes()).hexdigest()}  {rel}\n" for rel in rels
    ]
    (dst / "manifest.sha256").write_text("".join(lines), encoding="utf-8")
    return dst


class BackendPlatformHardeningTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.artifact_base = ROOT / "web" / "dist-artifact"
        if not cls.artifact_base.is_dir():
            raise unittest.SkipTest("缺少 web/dist-artifact，先运行 npm run build:site")
        cls.shared_tmp = Path(tempfile.mkdtemp(prefix="vm-bp-shared-"))
        cls.base_copy = cls.shared_tmp / "base"
        shutil.copytree(cls.artifact_base, cls.base_copy)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.shared_tmp, ignore_errors=True)

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="vm-bp-test-"))
        self.root = self.tmp / "srv"
        self.nginx_dir = self.tmp / "nginx"
        self.sites = self.nginx_dir / "sites"
        self.sites.mkdir(parents=True)
        (self.nginx_dir / "nginx.conf").write_text(
            f"http {{ include {self.nginx_dir}/active.conf; }}\n", encoding="utf-8"
        )
        self.fake_nginx = self.tmp / "fake-nginx"
        self.fake_nginx.write_text(
            '#!/bin/sh\nif [ "$1" = "-t" ]; then exit "${FAKE_NGINX_RC:-0}"; fi\nexit 0\n',
            encoding="utf-8",
        )
        self.fake_nginx.chmod(0o755)
        self.art_a = make_artifact(self.base_copy, self.tmp / "art-a", "build-a")
        self.art_b = make_artifact(self.base_copy, self.tmp / "art-b", "build-b")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_install(self, art: Path, *extra: str):
        return subprocess.run(
            [
                sys.executable, str(DEPLOY / "install_build.py"),
                "--artifact", str(art),
                "--root", str(self.root),
                "--nginx-dir", str(self.nginx_dir),
                "--nginx-bin", str(self.fake_nginx),
                "--reload-cmd", "true",
                "--no-smoke",
                "--listen", "listen 127.0.0.1:18099;",
                *extra,
            ],
            capture_output=True, text=True,
        )

    def run_rollback(self, *extra: str):
        return subprocess.run(
            [
                sys.executable, str(DEPLOY / "rollback.py"),
                "--root", str(self.root),
                "--nginx-dir", str(self.nginx_dir),
                "--nginx-bin", str(self.fake_nginx),
                "--reload-cmd", "true",
                *extra,
            ],
            capture_output=True, text=True,
        )

    def active_id(self):
        link = self.nginx_dir / "active.conf"
        return Path(os.readlink(link)).stem if link.is_symlink() else None

    def records(self):
        log = self.root / "deploy-log.jsonl"
        return [
            json.loads(line)
            for line in log.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ] if log.is_file() else []

    def test_rollback_rejects_path_traversal_and_tampered_previous(self):
        self.assertEqual(self.run_install(self.art_a).returncode, 0)
        outside = self.tmp / "outside"
        shutil.copytree(self.art_b, outside)
        for bad in ("../outside", "a/b", "a\\b", "a;id", "A" * 200, ".."):
            with self.subTest(bad=bad):
                proc = self.run_rollback("--build-id", bad)
                self.assertNotEqual(proc.returncode, 0)
                self.assertEqual(self.active_id(), "build-a")
        (self.root / "previous").write_text("../outside\n", encoding="utf-8")
        proc = self.run_rollback()
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("非法 build_id", proc.stderr)
        self.assertEqual(self.active_id(), "build-a")

    def test_rollback_rejects_symlink_target_dir_and_conf(self):
        self.assertEqual(self.run_install(self.art_a).returncode, 0)
        external_dir = self.tmp / "external-a"
        shutil.copytree(self.art_a, external_dir)
        link_dir = self.root / "web-builds" / "symlink-build"
        os.symlink(external_dir, link_dir)
        os.symlink(self.nginx_dir / "sites" / "build-a.conf", self.nginx_dir / "sites" / "symlink-build.conf")
        proc = self.run_rollback("--build-id", "symlink-build")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("符号链接", proc.stderr)
        self.assertEqual(self.active_id(), "build-a")

    def test_install_cleans_up_new_build_dir_when_candidatesmoke_exits(self):
        self.assertEqual(self.run_install(self.art_a).returncode, 0)
        fake_py = self.fake_nginx
        # 通过 patch deploylib.candidate_smoke 直接在当前进程调用 install_build.main，验证 SystemExit 清理
        argv = [
            "--artifact", str(self.art_b),
            "--root", str(self.root),
            "--nginx-dir", str(self.nginx_dir),
            "--nginx-bin", str(fake_py),
            "--reload-cmd", "true",
            "--listen", "listen 127.0.0.1:18099;",
        ]
        with mock.patch.object(install_build.deploylib, "candidate_smoke", side_effect=SystemExit("模拟候选启动失败")):
            rc = install_build.main(argv)
        self.assertEqual(rc, 1)
        self.assertFalse((self.root / "web-builds" / "build-b").exists())
        self.assertEqual(self.active_id(), "build-a")
        self.assertFalse((self.nginx_dir / "sites" / "build-b.conf").exists())
        last = self.records()[-1]
        self.assertEqual(last["status"], "failed")

    def test_first_release_nginx_test_failure_restores_cleanly_without_crash(self):
        proc = subprocess.run(
            [
                sys.executable, str(DEPLOY / "install_build.py"),
                "--artifact", str(self.art_a),
                "--root", str(self.root),
                "--nginx-dir", str(self.nginx_dir),
                "--nginx-bin", str(self.fake_nginx),
                "--reload-cmd", "true",
                "--no-smoke",
                "--listen", "listen 127.0.0.1:18099;",
            ],
            capture_output=True, text=True,
            env={**os.environ, "FAKE_NGINX_RC": "1"},
        )
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(self.active_id(), "inactive.placeholder")
        self.assertTrue((self.nginx_dir / "sites" / "inactive.placeholder.conf").is_file())
        self.assertFalse((self.root / "web-builds" / "build-a").exists())
        last = self.records()[-1]
        self.assertEqual(last["status"], "failed")
        self.assertTrue(last.get("restore_failed"), "fake nginx 始终失败时 restore_failed 必须如实为 True")

    def test_switch_nginx_test_failure_restores_previous_and_cleans_conf(self):
        self.assertEqual(self.run_install(self.art_a).returncode, 0)
        smart_fake = self.tmp / "switch-fail-nginx"
        smart_fake.write_text(
            "#!/bin/sh\n"
            "if [ \"$1\" = \"-t\" ]; then\n"
            "  target=$(readlink \"" + str(self.nginx_dir) + "/active.conf\")\n"
            "  case \"$target\" in *build-b.conf) exit 1;; esac\n"
            "fi\nexit 0\n",
            encoding="utf-8",
        )
        smart_fake.chmod(0o755)
        proc = subprocess.run(
            [
                sys.executable, str(DEPLOY / "install_build.py"),
                "--artifact", str(self.art_b),
                "--root", str(self.root),
                "--nginx-dir", str(self.nginx_dir),
                "--nginx-bin", str(smart_fake),
                "--reload-cmd", "true",
                "--no-smoke",
                "--listen", "listen 127.0.0.1:18099;",
            ],
            capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(self.active_id(), "build-a")
        self.assertFalse((self.root / "web-builds" / "build-b").exists())
        self.assertFalse((self.nginx_dir / "sites" / "build-b.conf").exists())
        last = self.records()[-1]
        self.assertEqual(last["status"], "failed")
        self.assertFalse(last.get("restore_failed", False))

    def test_rollback_restore_failure_is_recorded_not_swallowed(self):
        self.assertEqual(self.run_install(self.art_a).returncode, 0)
        self.assertEqual(self.run_install(self.art_b).returncode, 0)
        # nginx -t 恒失败：回滚切到 build-a 后校验失败，恢复 build-b 后仍失败，必须如实记录 restore_failed
        smart_fake = self.tmp / "smart-nginx"
        smart_fake.write_text(
            "#!/bin/sh\nif [ \"$1\" = \"-t\" ]; then exit 1; fi\nexit 0\n",
            encoding="utf-8",
        )
        smart_fake.chmod(0o755)
        proc = self.run_rollback("--build-id", "build-a", "--nginx-bin", str(smart_fake))
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(self.active_id(), "build-b")
        last = self.records()[-1]
        self.assertEqual(last["status"], "failed")
        self.assertTrue(last.get("restore_failed"), last)

    def test_forced_deploy_rejects_oversized_and_empty_stdin(self):
        class FakeStdin:
            def __init__(self, payload: bytes):
                self.buffer = io.BytesIO(payload)

        before = set(Path(tempfile.gettempdir()).glob("valuemoto-*.tar.gz"))
        with mock.patch.object(sys, "stdin", FakeStdin(b"x" * 2048)):
            with mock.patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": "deploy"}):
                rc = forced_deploy.main(["--root", str(self.root), "--nginx-dir", str(self.nginx_dir), "--max-bytes", "1024"])
        self.assertEqual(rc, 2)
        with mock.patch.object(sys, "stdin", FakeStdin(b"")):
            with mock.patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": "deploy"}):
                rc2 = forced_deploy.main(["--root", str(self.root), "--nginx-dir", str(self.nginx_dir)])
        self.assertEqual(rc2, 2)
        after = set(Path(tempfile.gettempdir()).glob("valuemoto-*.tar.gz"))
        self.assertEqual(before, after)

    def test_unpack_limits_total_bytes_and_file_count(self):
        archive = self.tmp / "bomb.tar.gz"
        with tarfile.open(archive, "w:gz") as tf:
            for name, size in (("a.txt", 600), ("b.txt", 600)):
                info = tarfile.TarInfo(name)
                info.size = size
                tf.addfile(info, io.BytesIO(b"x" * size))
        with self.assertRaises(SystemExit):
            unpack_artifact.extract(archive, self.tmp / "out-bytes", max_total_bytes=1000)
        with self.assertRaises(SystemExit):
            unpack_artifact.extract(archive, self.tmp / "out-count", max_files=1)
        self.assertFalse((self.tmp / "out-bytes" / "b.txt").exists())
        self.assertFalse((self.tmp / "out-count").exists())

    def test_nonzero_subprocess_exception_after_switch_triggers_restore(self):
        self.assertEqual(self.run_install(self.art_a).returncode, 0)
        argv = [
            "--artifact", str(self.art_b),
            "--root", str(self.root),
            "--nginx-dir", str(self.nginx_dir),
            "--nginx-bin", str(self.fake_nginx),
            "--reload-cmd", "true",
            "--no-smoke",
            "--listen", "listen 127.0.0.1:18099;",
        ]
        real_nginx_test = install_build.deploylib.nginx_test
        state = {"calls": 0}

        def flaky_nginx_test(bin_path, conf):
            state["calls"] += 1
            if state["calls"] == 1:
                raise subprocess.TimeoutExpired(["nginx", "-t"], 120)
            return real_nginx_test(bin_path, conf)

        with mock.patch.object(install_build.deploylib, "nginx_test", side_effect=flaky_nginx_test):
            rc = install_build.main(argv)
        self.assertEqual(rc, 1)
        self.assertEqual(self.active_id(), "build-a")
        self.assertFalse((self.root / "web-builds" / "build-b").exists())


if __name__ == "__main__":
    unittest.main()
