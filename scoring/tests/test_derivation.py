#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""公式链统一 seam：derive 与 score_car 逐位一致；验证脚本权重结构归一化后等价。"""
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scoring" / "engine"))
import score
from derivation import derive, items_to_dims


class TestDerivation(unittest.TestCase):
    def setUp(self):
        self.w = score.load_weights(ROOT / "scoring/config/weights/v3.5.yaml")

    def test_derive_matches_score_car(self):
        car = {"name": "t", "items": {k: 3 for k in self.w["items"]}, "p0": 15, "k": 1}
        a, b = derive(car, self.w), score.score_car(car, self.w)
        for f in ("equivalent", "paper_density", "density", "r"):
            self.assertAlmostEqual(a[f], b[f], places=12, msg=f)

    def test_items_to_dims_normalizes_within_dim(self):
        car = {"items": {k: 4 for k in self.w["items"]}, "p0": 10}
        res = derive(car, self.w)
        for d, v in res["dims"].items():
            self.assertAlmostEqual(v, 4.0, places=10, msg=d)

    def test_verification_weight_shape_equivalence(self):
        # verification 脚本直接读 YAML 的 dimension_weights / item_weights 结构；
        # score.load_weights 把它们归一成 dims/items —— 两条路径必须逐位一致。
        raw = yaml.safe_load((ROOT / "scoring/config/weights/v3.5.yaml").read_text())
        norm_w = {
            "dims": {d: float(raw["dimension_weights"][d]) for d in score.DIM_ORDER},
            "items": {k: v["weight"] for k, v in raw["item_weights"].items()},
            "anchor": float(raw["anchor"]),
        }
        car = {"name": "v", "dims": {d: 2.5 for d in score.DIM_ORDER}, "p0": 12, "k": 0.9}
        a, b = derive(car, self.w), derive(car, norm_w)
        for f in ("equivalent", "density", "r"):
            self.assertAlmostEqual(a[f], b[f], places=12, msg=f)


if __name__ == "__main__":
    unittest.main()
