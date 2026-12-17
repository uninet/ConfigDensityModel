#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bands 深模块 unit 测试：价档边界 + 分叉回归 + 百分位/星级。"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from bands import (PRICE_BANDS, PRICE_BAND_SLUGS, band_percentiles,
                   price_band, r_stars, stars_from_pct, stars_from_pct_level)


class TestPriceBand(unittest.TestCase):
    def test_boundaries(self):
        cases = [(6.39, "10万以下"), (9.99, "10万以下"), (10.0, "10-15万"),
                 (14.99, "10-15万"), (15.0, "15-20万"), (19.99, "15-20万"),
                 (20.0, "20万+"), (99.0, "20万+")]
        for p0, want in cases:
            self.assertEqual(price_band(p0), want, f"p0={p0}")

    def test_autofill_and_score_agree(self):
        # 回归：autofill.band_of 曾漏掉 <10 分支，而真源输入确有 p0=6.39/6.79/8.98
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "generator"))
        from autofill import band_of
        for p0 in (6.39, 6.79, 8.98, 12.0, 17.0, 25.0):
            self.assertEqual(band_of(p0), price_band(p0))

    def test_constants(self):
        self.assertEqual(PRICE_BANDS, ["10万以下", "10-15万", "15-20万", "20万+"])
        self.assertEqual(PRICE_BAND_SLUGS["10万以下"], "under-100k")


class TestStars(unittest.TestCase):
    def test_thresholds(self):
        for pct, want in ((95, 5), (90, 5), (89, 4), (75, 4), (74, 3),
                          (50, 3), (49, 2), (25, 2), (24, 1), (0, 1)):
            self.assertEqual(stars_from_pct_level(pct), want, f"pct={pct}")
            self.assertEqual(len(stars_from_pct(pct)[0]), want)

    def test_legacy_r_stars_preserved(self):
        self.assertEqual(r_stars(1.3), ("★★★★★", "超值"))
        self.assertEqual(r_stars(0.5), ("★", "低配感"))


class TestPercentiles(unittest.TestCase):
    def test_ties_and_groups(self):
        results = [
            {"price_band": "10万以下", "r": 1.0},
            {"price_band": "10万以下", "r": 2.0},
            {"price_band": "10万以下", "r": 2.0},
            {"price_band": "10-15万", "r": 1.5},
        ]
        out = band_percentiles(results)
        # 公式 (below + 0.5×ties)/n×100：
        # R=1 → (0+0.5×1)/3=17；R=2（两款）→ (1+0.5×1)/3=50（两者并列各算 0.5 平局）→ 67；
        # 单款组 → (0+0.5×1)/1=50。与 score.py 历史实现逐字一致。
        self.assertEqual([pct for pct, _ in out], [17, 67, 67, 50])
        self.assertEqual([n for _, n in out], [3, 3, 3, 1])


if __name__ == "__main__":
    unittest.main()


class TestSeriesRegistry(unittest.TestCase):
    def test_generators_share_one_registry(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "generator"))
        from sitegen import SERIES
        from autofill import SERIES_NAMES as AF
        from series_registry import SERIES as REG, name_of
        self.assertIs(SERIES, REG)
        self.assertEqual(set(AF), set(REG))
        for k, (name, _brand) in REG.items():
            self.assertEqual(AF[k], name, k)
            self.assertEqual(name_of(k), name, k)

    def test_no_known_drift(self):
        from series_registry import SERIES
        self.assertEqual(SERIES["titan7"][0], "钛7")
        self.assertEqual(SERIES["nx8"][0], "日产NX8纯电")
        self.assertEqual(SERIES["n70"][0], "澎程N70")


class TestSiteRankingFilter(unittest.TestCase):
    def _trim(self, **kw):
        base = dict(display="t", p0=8.0, r=1.0, density=0.3, pct=50,
                    stars="★★★", tier="良好", energy="纯电",
                    gate="✅", reference_area=False)
        base.update(kw)
        return base

    def test_rank_eligible_filters_gate_and_reference_area(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "generator"))
        from sitegen import rank_eligible, pick_band_top, pick_band_best
        no_gate = self._trim(display="❌车", gate="❌", r=2.0)
        ref = self._trim(display="参考区", gate="✅", reference_area=True, r=1.9)
        ok = self._trim(display="进榜", gate="⚠️", r=1.5)
        self.assertFalse(rank_eligible(no_gate))
        self.assertFalse(rank_eligible(ref))
        self.assertTrue(rank_eligible(ok))
        self.assertEqual([t["display"] for t in pick_band_top([no_gate, ref, ok])], ["进榜"])
        self.assertIs(pick_band_best([no_gate, ref, ok]), ok)

    def test_highlights_derived_excluding_veto_and_reference(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "generator"))
        from sitegen import build_highlights
        veto = self._trim(display="门槛❌", gate="❌", density=0.9, r=3.0)
        ref = self._trim(display="参考区", gate="✅", reference_area=True, density=0.8, r=2.5)
        overall = self._trim(display="全场王", gate="⚠️", density=0.5, r=1.8, pct=80)
        phev = self._trim(display="插混王", gate="✅", density=0.4, r=1.5, energy="插混")
        b1015 = self._trim(display="10-15段王", gate="✅", density=0.3, r=1.2, pct=100)
        b20 = self._trim(display="20万王", gate="✅", density=0.2, r=0.8, pct=99)
        band_info = {"10-15万": {"best": b1015}, "20万+": {"best": b20}}
        cards = build_highlights([veto, ref, overall, phev, b1015, b20], band_info)
        rendered = str(cards)
        self.assertIn("全场王", rendered)
        self.assertIn("插混王", rendered)
        self.assertNotIn("门槛❌", rendered)
        self.assertNotIn("参考区", rendered)
