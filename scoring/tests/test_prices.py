#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""价格口径结构化 unit 测试：P0 官方指导价、限时价展示列、promo_until 期限校验。"""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from prices import validate_price


class TestPrices(unittest.TestCase):
    def test_guide_default(self):
        out = validate_price({"name": "t", "p0": 12.0})
        self.assertEqual(out["p0_basis"], "guide")
        self.assertIsNone(out["promo_price"])
        self.assertFalse(out["promo_expired"])

    def test_promo_expiry(self):
        out = validate_price({"name": "t", "p0": 12.0, "promo_price": 11.0,
                              "promo_until": "2026-11-30"}, as_of=date(2026, 12, 17))
        self.assertTrue(out["promo_expired"])
        self.assertTrue(any("过期" in w for w in out["price_warnings"]))
        out2 = validate_price({"name": "t", "p0": 12.0, "promo_price": 11.0,
                               "promo_until": "2026-12-31"}, as_of=date(2026, 12, 17))
        self.assertFalse(out2["promo_expired"])

    def test_invalid_basis_and_date(self):
        with self.assertRaises(ValueError):
            validate_price({"name": "t", "p0": 12.0, "p0_basis": "dealer"})
        with self.assertRaises(ValueError):
            validate_price({"name": "t", "p0": 12.0, "promo_price": 11.0,
                            "promo_until": "2026/12/31"})

    def test_non_guide_and_missing_until_warn(self):
        out = validate_price({"name": "t", "p0": 12.0, "p0_basis": "promo_pending_guide",
                              "promo_price": 11.0})
        self.assertTrue(any("非官方指导价" in w for w in out["price_warnings"]))
        self.assertTrue(any("缺少 promo_until" in w for w in out["price_warnings"]))


if __name__ == "__main__":
    unittest.main()
