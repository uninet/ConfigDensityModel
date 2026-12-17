#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""K 条款制 unit 测试：条款乘积、禁止 K>1、下限 0.80 soft-veto、K3 档位绑定。"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from k_rules import load_k_rules, resolve_k


class TestKRules(unittest.TestCase):
    def setUp(self):
        self.rules = load_k_rules()

    def test_all_registered_in_use_match_clause_product(self):
        self.assertEqual(len(self.rules["in_use"]), 8)
        for name, entry in self.rules["in_use"].items():
            car = {"name": name, "k": entry["factor"], "k_clauses": entry["clauses"]}
            out = resolve_k(car, self.rules, strict=True)
            self.assertAlmostEqual(out["k"], entry["factor"], places=12, msg=name)
            self.assertFalse(out["k_soft_veto"], name)

    def test_reject_k_gt_1(self):
        with self.assertRaises(ValueError):
            resolve_k({"name": "x", "k": 1.05}, self.rules, strict=False)

    def test_reject_unregistered_k(self):
        with self.assertRaises(ValueError):
            resolve_k({"name": "未登记车", "k": 0.9}, self.rules, strict=True)

    def test_reject_k_not_equal_product(self):
        with self.assertRaises(ValueError):
            resolve_k({"name": "MG4 437智趣", "k": 0.90, "k_clauses": ["K1b"]},
                      self.rules, strict=True)

    def test_floor_soft_veto(self):
        rules = {
            "clauses": {"K1a": {"factor": 0.5}, "K2b": {"factor": 0.5}},
            "in_use": {"测试车": {"clauses": ["K1a", "K2b"], "factor": 0.25}},
            "synthesis": {"floor": 0.80, "k3_allowed": [0.0, -0.05, -0.15]},
        }
        out = resolve_k({"name": "测试车", "k": 0.25, "k_clauses": ["K1a", "K2b"]},
                        rules, strict=True)
        self.assertAlmostEqual(out["k"], 0.80, places=12)
        self.assertAlmostEqual(out["k_raw"], 0.25, places=12)
        self.assertTrue(out["k_soft_veto"])
        self.assertTrue(out["k_warnings"])

    def test_k3_restricted_and_bound(self):
        car = {"name": "t", "k": 1.0, "k3": -0.05, "k3_clause": "K3"}
        out = resolve_k(car, self.rules, strict=True)
        self.assertEqual(out["k3"], -0.05)
        self.assertEqual(out["k3_clause"], "K3")
        for bad in (-0.10, 0.05, -0.2):
            with self.assertRaises(ValueError):
                resolve_k({"name": "t", "k": 1.0, "k3": bad, "k3_clause": "K3"},
                          self.rules, strict=True)
        with self.assertRaises(ValueError):
            resolve_k({"name": "t", "k": 1.0, "k3": -0.05}, self.rules, strict=True)
        with self.assertRaises(ValueError):
            resolve_k({"name": "t", "k": 1.0, "k3": 0.0, "k3_clause": "K1a"},
                      self.rules, strict=True)


if __name__ == "__main__":
    unittest.main()
