#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""非生产快照（含扩库与定期新车更新 release）的对账与 CI 遍历门禁。"""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RECONCILE = ROOT / "scoring" / "release" / "reconcile.py"
PUBLISH = ROOT / "scoring" / "release" / "publish.py"
NON_GOLDEN = ROOT / "releases" / "production-396-2027-01-01"
GOLDEN_RELEASE = ROOT / "releases" / "dp-v3.7-freeze-r1"


def run_cli(script: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script), *map(str, args)],
                          cwd=str(ROOT), capture_output=True, text=True, timeout=180)


class NonGoldenReconcileTest(unittest.TestCase):
    def test_non_golden_release_reconciles_via_recompute_and_baseline_lock(self):
        proc = run_cli(RECONCILE, "--release", NON_GOLDEN)
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("重算", proc.stdout)

    def test_golden_release_still_reconciles_against_official_golden(self):
        proc = run_cli(RECONCILE, "--release", GOLDEN_RELEASE)
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("353 款逐车一致", proc.stdout)

    def test_verify_all_releases_used_by_ci_passes(self):
        for directory in sorted((ROOT / "releases").iterdir()):
            if not directory.is_dir() or directory.name.startswith("."):
                continue
            with self.subTest(release=directory.name):
                self.assertEqual(run_cli(PUBLISH, "--verify", directory).returncode, 0)
                self.assertEqual(run_cli(RECONCILE, "--release", directory).returncode, 0)

    def test_forge_non_null_golden_digest_still_fails(self):
        import tempfile
        import shutil
        with tempfile.TemporaryDirectory(prefix="vm-rec-test-") as td:
            target = Path(td) / NON_GOLDEN.name
            shutil.copytree(NON_GOLDEN, target)
            for p in target.rglob("*"):
                p.chmod(0o755 if p.is_dir() else 0o644)
            target.chmod(0o755)
            manifest_path = target / "manifest.json"
            m = json.loads(manifest_path.read_text(encoding="utf-8"))
            m["golden_sha256"] = "a183c80600810aa99ec6a35adc8a7e38c42597b19047a3cee1784ff77dcd5f99"
            manifest_path.write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            proc = run_cli(RECONCILE, "--release", target)
            self.assertNotEqual(proc.returncode, 0, proc.stdout)


if __name__ == "__main__":
    unittest.main()
