#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GitHub 上游算法对比脚本契约测试。"""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scoring" / "comparison" / "compare_upstream.py"


class CompareUpstreamTest(unittest.TestCase):
    def test_compare_refs_produces_structured_metrics(self):
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "--refs", "d46ad85d4339c742b05be4e655b2f2569e3909dc", "--json", "/dev/stdout"],
            cwd=str(ROOT), capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
        start = proc.stdout.index("{")
        data = json.loads(proc.stdout[start:])
        self.assertEqual(data["local"]["model_version"], "v3.7")
        self.assertEqual(data["local"]["anchor"], 0.27)
        self.assertEqual(len(data["comparisons"]), 1)
        cmp = data["comparisons"][0]
        self.assertEqual(cmp["ref"], "d46ad85d4339c742b05be4e655b2f2569e3909dc")
        self.assertEqual(cmp["commit"][:12], "d46ad85d4339")
        self.assertTrue(cmp["weights_identical"])
        self.assertEqual(cmp["car_count"], 396)
        self.assertIn("五星", cmp["tier_rule"])
        self.assertIn("max_band_rank_move", cmp)
        self.assertGreaterEqual(cmp["top10_overlap"], 0)
        self.assertLessEqual(cmp["top10_overlap"], 10)
        self.assertGreater(cmp["spearman_r_rank"], 0.5)
        self.assertIn("max_band_rank_move", cmp)
        self.assertIn("price_band_transition", cmp)


if __name__ == "__main__":
    unittest.main()
