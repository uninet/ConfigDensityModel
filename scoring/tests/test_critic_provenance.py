#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CRITIC 溯源产物与 v3.7 主客观混合权重复现测试。

唯一接缝：运行 critic-collinearity.py CLI → 读取产物 JSON；权重复现直接读 YAML/JSON。
"""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scoring" / "verification" / "critic-collinearity.py"
INPUT = ROOT / "archive" / "v3.7-340" / "site-batch-inputs.yaml"
WEIGHTS_V35 = ROOT / "scoring" / "config" / "weights" / "v3.5.yaml"
WEIGHTS_V37 = ROOT / "scoring" / "config" / "weights" / "v3.7.yaml"
PRODUCTION = ROOT / "scoring" / "inputs" / "production-353.yaml"
COMMITTED_PROVENANCE = ROOT / "scoring" / "verification" / "critic-v37-provenance.json"

FROZEN_INPUT_SHA256 = "3ca0da74f70dc999c1a1b0d384b95695bf8ad107f3741c619491a1ea07c825ef"
FROZEN_MATRIX_SHA256 = "e0e6dc218b3ef6142003ae2d93107bc7b6bb513b07f9a51da9a65ad2549b1903"
ALPHA = Decimal("0.30")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class CriticProvenanceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="dp-critic-test-"))
        cls.out = cls.tmp / "critic.json"
        cls.proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--input",
                str(INPUT),
                "--weights",
                str(WEIGHTS_V35),
                "--production",
                str(PRODUCTION),
                "--out",
                str(cls.out),
                "--expect-input-sha256",
                FROZEN_INPUT_SHA256,
                "--expect-matrix-sha256",
                FROZEN_MATRIX_SHA256,
            ],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=180,
        )

    def setUp(self):
        self.assertEqual(
            self.proc.returncode,
            0,
            f"CRITIC 生成失败：\nSTDOUT:\n{self.proc.stdout[-1200:]}\nSTDERR:\n{self.proc.stderr[-1200:]}",
        )

    def _doc(self):
        return json.loads(self.out.read_text(encoding="utf-8"))

    def test_provenance_carries_all_frozen_hashes(self):
        doc = self._doc()
        self.assertEqual(doc["model_version"], "v3.7")
        self.assertEqual(doc["weights_version"], "v3.5")
        self.assertEqual(doc["n_cars"], 337)
        self.assertEqual(doc["n_items"], 30)
        prov = doc["provenance"]
        self.assertEqual(prov["model_version"], "v3.7")
        self.assertEqual(prov["weights_version"], "v3.5")
        self.assertEqual(prov["input_sha256"], FROZEN_INPUT_SHA256)
        self.assertEqual(prov["matrix_sha256"], FROZEN_MATRIX_SHA256)
        self.assertEqual(prov["matrix_rows"], 337)
        self.assertEqual(prov["matrix_items"], 30)
        self.assertEqual(prov["weights_sha256"], sha256_file(WEIGHTS_V35))
        self.assertEqual(prov["production_sha256"], sha256_file(PRODUCTION))
        self.assertEqual(prov["weights_sha256"], "7bbd54c264c7d031e656c1bc6d048b8d2c92d0abda7845b8884587b274d2e120")
        self.assertEqual(prov["production_sha256"], "2525e60f46b1a06bbf629c9e024dc4e9fd3f170206dbd963b10f4f3d49e06308")
        self.assertEqual(prov["generator_sha256"], sha256_file(SCRIPT))
        self.assertTrue(prov["archive_normalized_matches_production"])
        self.assertEqual(len(doc["items_order"]), 30)
        self.assertEqual(len(doc["critic_weights"]), 30)
        self.assertAlmostEqual(sum(doc["critic_weights"].values()), 0.9998, places=4)

    def test_v37_weights_reproduce_from_v35_and_critic(self):
        doc = self._doc()
        w35 = yaml.safe_load(WEIGHTS_V35.read_text(encoding="utf-8"))
        w37 = yaml.safe_load(WEIGHTS_V37.read_text(encoding="utf-8"))
        items = list(w37["item_weights"])

        critic_raw = {k: Decimal(str(doc["critic_weights"][k])) for k in items}
        critic_total = sum(critic_raw.values(), Decimal(0))
        subject_raw = {k: Decimal(str(w35["item_weights"][k]["weight"])) for k in items}
        subject_total = sum(subject_raw.values(), Decimal(0))

        for k in items:
            critic = critic_raw[k] / critic_total
            subject = subject_raw[k] / subject_total
            blended = ((Decimal(1) - ALPHA) * subject + ALPHA * critic) * Decimal(100)
            want = Decimal(str(w37["item_weights"][k]["weight"]))
            self.assertEqual(
                blended.quantize(Decimal("0.0001")),
                want,
                f"{k} 无法由 v3.5 × CRITIC α=0.30 复现：{blended} ≠ {want}",
            )

        for dim, want in w37["dimension_weights"].items():
            got = sum(
                Decimal(str(w37["item_weights"][k]["weight"]))
                for k in items
                if k.startswith(dim)
            )
            self.assertEqual(got, Decimal(str(want)), f"{dim} 维度权重不等于维内项权重合计")

    def test_v37_formula_audit_against_raw_and_rounded_critic_weights(self):
        """A.3 口径审计：官方复现基于 JSON 四位小数 CRITIC 权重重归一再 70/30 混合。

        独立从 337×30 规范矩阵重算未舍入原始 CRITIC 权重，确认：
        - JSON 四位小数权重 = 原始权重 round(4)，合计 0.9998，重归一后混合误差 ≤ 5e-5（达标）；
        - 若直接用未舍入原始权重混合，最大误差约 1.5e-3 个百分点（超 5e-5 容差），
          说明 v3.7 定版权重的真实来源是四位小数产物而非未舍入原始值，须在文档中如实表述。
        """
        doc = self._doc()
        w35 = yaml.safe_load(WEIGHTS_V35.read_text(encoding="utf-8"))
        w37 = yaml.safe_load(WEIGHTS_V37.read_text(encoding="utf-8"))
        prod = yaml.safe_load(PRODUCTION.read_text(encoding="utf-8"))
        items = list(w37["item_weights"])
        self.assertEqual(items, doc["items_order"])

        cars = [c for c in prod["cars"] if c.get("items")]
        self.assertEqual(len(cars), 337)
        matrix = np.array([[float(c["items"][k]) for k in items] for c in cars], dtype=float)
        norm = (matrix - matrix.min(axis=0)) / (matrix.max(axis=0) - matrix.min(axis=0))
        sigma = norm.std(axis=0, ddof=1)
        corr = np.corrcoef(norm, rowvar=False)
        np.fill_diagonal(corr, 1.0)
        conflict = (1.0 - corr).sum(axis=1)
        raw_c = sigma * conflict
        raw_w = raw_c / raw_c.sum()

        json_w = np.array([float(doc["critic_weights"][k]) for k in items], dtype=float)
        self.assertAlmostEqual(float(json_w.sum()), 0.9998, places=6)
        self.assertTrue(np.allclose(json_w, np.round(raw_w, 4), atol=1e-12), "JSON 四位小数权重 ≠ 原始 CRITIC 权重 round(4)")

        subject = np.array([float(w35["item_weights"][k]["weight"]) for k in items], dtype=float)
        subject = subject / subject.sum()
        want = np.array([float(w37["item_weights"][k]["weight"]) for k in items], dtype=float)
        alpha = float(ALPHA)

        json_norm = json_w / json_w.sum()
        blend_json = ((1.0 - alpha) * subject + alpha * json_norm) * 100.0
        json_err = float(np.max(np.abs(blend_json - want)))
        self.assertLessEqual(json_err, 5e-5, f"JSON 四位小数权重复现误差 {json_err} 超过 5e-5")

        blend_raw = ((1.0 - alpha) * subject + alpha * raw_w) * 100.0
        raw_err = float(np.max(np.abs(blend_raw - want)))
        self.assertGreater(raw_err, 5e-5, "未舍入原始权重复现误差意外 ≤ 5e-5，请复核 v3.7 权重来源说明")
        self.assertAlmostEqual(raw_err, 0.0015, places=3)

    def test_wrong_expected_hashes_fail_closed(self):
        for name, args in (
            ("input", ["--expect-input-sha256", "0" * 64]),
            ("matrix", ["--expect-matrix-sha256", "0" * 64]),
            ("weights", ["--expect-weights-sha256", "0" * 64]),
            ("production", ["--expect-production-sha256", "0" * 64]),
        ):
            with self.subTest(kind=name):
                out = self.tmp / f"bad-{name}.json"
                proc = subprocess.run(
                    [
                        sys.executable,
                        str(SCRIPT),
                        "--input",
                        str(INPUT),
                        "--weights",
                        str(WEIGHTS_V35),
                        "--production",
                        str(PRODUCTION),
                        "--out",
                        str(out),
                        *args,
                    ],
                    cwd=str(ROOT),
                    capture_output=True,
                    text=True,
                    timeout=180,
                )
                self.assertNotEqual(proc.returncode, 0, f"{name} 摘要不符仍成功")
                self.assertFalse(out.exists(), f"{name} 失败时不应写出产物")

    def test_missing_input_path_fails_closed(self):
        out = self.tmp / "missing.json"
        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--input",
                str(self.tmp / "no-such-input.yaml"),
                "--out",
                str(out),
            ],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse(out.exists())

    def test_committed_provenance_is_fresh_and_identical(self):
        """仓库提交的 provenance 必须与当前生成器重算结果深度相等且生成器摘要自洽。"""
        self.assertTrue(COMMITTED_PROVENANCE.is_file(), f"缺少提交产物：{COMMITTED_PROVENANCE}")
        committed = json.loads(COMMITTED_PROVENANCE.read_text(encoding="utf-8"))
        fresh = self._doc()
        self.assertEqual(committed, fresh, "已提交的 provenance 与重算结果不一致，请重跑 critic-collinearity.py 更新")
        self.assertEqual(
            committed["provenance"]["generator_sha256"],
            sha256_file(SCRIPT),
            "已提交 provenance 记录的 generator_sha256 与当前脚本文件摘要不符",
        )
        check = subprocess.run(
            [sys.executable, str(SCRIPT), "--check"],
            cwd=str(ROOT), capture_output=True, text=True, timeout=180,
        )
        self.assertEqual(check.returncode, 0, f"--check 校验失败：{check.stdout} {check.stderr}")

    def test_default_hash_guard_blocks_modified_input_and_preserves_existing_out(self):
        """不带 --allow-unverified 时，默认冻结摘要拦截非冻结输入，且不覆盖已存在输出。"""
        raw = INPUT.read_text(encoding="utf-8")
        mod_input = self.tmp / "modified-input.yaml"
        mod_input.write_text(raw + "\n# offline experimental edit (changes sha256 only)\n", encoding="utf-8")
        target_out = self.tmp / "protected-out.json"
        sentinel = '{"sentinel": "do-not-overwrite"}'
        target_out.write_text(sentinel, encoding="utf-8")

        proc = subprocess.run(
            [sys.executable, str(SCRIPT),
             "--input", str(mod_input),
             "--weights", str(WEIGHTS_V35),
             "--production", str(PRODUCTION),
             "--out", str(target_out)],
            cwd=str(ROOT), capture_output=True, text=True, timeout=180,
        )
        self.assertNotEqual(proc.returncode, 0, "默认模式未拦截哈希不符输入")
        self.assertEqual(target_out.read_text(encoding="utf-8"), sentinel, "失败时覆盖了已有输出文件")

        fresh_out = self.tmp / "should-not-exist.json"
        proc_new = subprocess.run(
            [sys.executable, str(SCRIPT), "--input", str(mod_input), "--out", str(fresh_out)],
            cwd=str(ROOT), capture_output=True, text=True, timeout=180,
        )
        self.assertNotEqual(proc_new.returncode, 0)
        self.assertFalse(fresh_out.exists(), "失败时写出了新文件")

        ok_proc = subprocess.run(
            [sys.executable, str(SCRIPT),
             "--input", str(mod_input),
             "--weights", str(WEIGHTS_V35),
             "--production", str(PRODUCTION),
             "--out", str(fresh_out),
             "--allow-unverified"],
            cwd=str(ROOT), capture_output=True, text=True, timeout=180,
        )
        self.assertEqual(ok_proc.returncode, 0, f"--allow-unverified 离线模式失败：{ok_proc.stderr[-400:]}")
        self.assertTrue(fresh_out.is_file())

        explicit_blocked = subprocess.run(
            [sys.executable, str(SCRIPT),
             "--input", str(mod_input), "--out", str(self.tmp / "explicit-blocked.json"),
             "--allow-unverified",
             "--expect-input-sha256", FROZEN_INPUT_SHA256],
            cwd=str(ROOT), capture_output=True, text=True, timeout=180,
        )
        self.assertNotEqual(explicit_blocked.returncode, 0, "--allow-unverified 不应吞掉显式期望哈希")
        self.assertFalse((self.tmp / "explicit-blocked.json").exists())


if __name__ == "__main__":
    unittest.main()
