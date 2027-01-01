#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bands 深模块 unit 测试：五档价位边界 + r_band 阈值 + 已退役五星函数 + 百分位。"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from bands import (PRICE_BANDS, PRICE_BAND_IDS, PRICE_BAND_SLUGS, R_BANDS, band_percentiles,
                   price_band, price_band_id, r_band, r_stars, stars_from_pct, stars_from_pct_level)


class TestPriceBand(unittest.TestCase):
    def test_boundaries(self):
        cases = [(6.39, "10 万以下"), (9.99, "10 万以下"), (10.0, "10 – 15 万"),
                 (14.99, "10 – 15 万"), (15.0, "15 – 20 万"), (19.99, "15 – 20 万"),
                 (20.0, "20 – 30 万"), (29.99, "20 – 30 万"), (30.0, "30 万以上"), (99.0, "30 万以上")]
        for p0, want in cases:
            self.assertEqual(price_band(p0), want, f"p0={p0}")

    def test_ids_match_online_buckets(self):
        cases = [(9.99, "lt10"), (10.0, "10to15"), (15.0, "15to20"), (20.0, "20to30"), (30.0, "gte30"), (62.99, "gte30")]
        for p0, want in cases:
            self.assertEqual(price_band_id(p0), want, f"p0={p0}")
        self.assertEqual([PRICE_BAND_IDS[b] for b in PRICE_BANDS], ["lt10", "10to15", "15to20", "20to30", "gte30"])

    def test_autofill_and_score_agree(self):
        # 回归：autofill.band_of 委托 bands.price_band，输出必须与 score 同一口径
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "generator"))
        from autofill import band_of
        for p0 in (6.39, 6.79, 8.98, 12.0, 17.0, 25.0, 32.0):
            self.assertEqual(band_of(p0), price_band(p0))

    def test_constants(self):
        self.assertEqual(PRICE_BANDS, ["10 万以下", "10 – 15 万", "15 – 20 万", "20 – 30 万", "30 万以上"])
        self.assertEqual(PRICE_BAND_SLUGS["10 万以下"], "under-100k")
        self.assertEqual(PRICE_BAND_SLUGS["20 – 30 万"], "200k-300k")
        self.assertEqual(PRICE_BAND_SLUGS["30 万以上"], "over-300k")


class TestRBand(unittest.TestCase):
    def test_r_band_thresholds_match_online(self):
        cases = [(2.0, "super", "超值区"), (1.25, "super", "超值区"), (1.2499, "excellent", "优秀"),
                 (1.10, "excellent", "优秀"), (1.0999, "normal", "正常"), (0.95, "normal", "正常"),
                 (0.9499, "low", "偏低"), (0.80, "low", "偏低"), (0.7999, "floor", "低配感"),
                 (0.1, "floor", "低配感")]
        for r, wid, wlabel in cases:
            band = r_band(r)
            self.assertEqual((band["id"], band["label"]), (wid, wlabel), f"r={r}")

    def test_r_band_ids_order(self):
        self.assertEqual([b["id"] for b in R_BANDS], ["super", "excellent", "normal", "low", "floor"])


class TestStars(unittest.TestCase):
    def test_thresholds(self):
        # 旧同价位百分位五星口径已退役，仅保留函数给历史报告复现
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
            {"price_band": "10 万以下", "r": 1.0},
            {"price_band": "10 万以下", "r": 2.0},
            {"price_band": "10 万以下", "r": 2.0},
            {"price_band": "10 – 15 万", "r": 1.5},
        ]
        out = band_percentiles(results)
        # 公式 (below + 0.5×ties)/n×100：与 score.py 原实现逐字一致
        self.assertEqual([pct for pct, _ in out], [17, 67, 67, 50])
        self.assertEqual([n for _, n in out], [3, 3, 3, 1])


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


if __name__ == "__main__":
    unittest.main()
