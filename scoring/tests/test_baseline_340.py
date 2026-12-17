#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v3.8 全量 340 款冻结基线回归：复算 0 失败，星级/百分位/价位段与基线一致。"""
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scoring" / "engine"))
import score
from bands import band_percentiles, stars_from_pct
from k_rules import load_k_rules


class TestBaseline340(unittest.TestCase):
    def test_all_340_match_frozen_baseline(self):
        weights = score.load_weights(ROOT / "scoring/config/weights/v3.8.yaml")
        k_rules = load_k_rules()
        data = yaml.safe_load((ROOT / "scoring/inputs/site-batch-inputs.yaml").read_text(encoding="utf-8"))
        baseline = yaml.safe_load(
            (ROOT / "scoring/verification/v3.8-baseline-340.yaml").read_text(encoding="utf-8"))
        self.assertEqual(len(data["cars"]), 340)
        self.assertEqual(baseline["n_cars"], 340)
        base_by_name = {x["name"]: x for x in baseline["cars"]}
        results = [score.score_car(c, weights, k_rules=k_rules, strict_k=True)
                   for c in data["cars"]]
        pcts = band_percentiles(results)
        self.assertEqual(len(results), 340)
        for r, (pct, _bn) in zip(results, pcts):
            exp = base_by_name[r["name"]]
            self.assertAlmostEqual(r["equivalent"], exp["equivalent"], places=3, msg=r["name"])
            self.assertAlmostEqual(r["density"], exp["density"], places=4, msg=r["name"])
            self.assertAlmostEqual(r["r"], exp["r"], places=3, msg=r["name"])
            self.assertEqual(r["price_band"], exp["price_band"], r["name"])
            if r["gate"].startswith("❌"):
                self.assertIsNone(pct, r["name"])
                self.assertEqual(exp["stars"], "—", r["name"])
            else:
                stars, tier = stars_from_pct(pct)
                self.assertEqual(stars, exp["stars"], r["name"])
                self.assertEqual(tier, exp["tier"], r["name"])
            self.assertEqual(pct, exp["pct"], r["name"])
        self.assertTrue(all(c.get("expected") for c in data["cars"]))


if __name__ == "__main__":
    unittest.main()
