#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sitegen 一致性测试：进榜资格过滤、首页亮点实时派生、版本号与权重渲染。"""
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scoring" / "engine"))
sys.path.insert(0, str(REPO / "scoring" / "generator"))

import sitegen  # noqa: E402


def _highlight_section(html: str) -> str:
    start = html.index("HIGHLIGHTS")
    end = html.index("VERIFICATION", start)
    return html[start:end]


def _trim(name, gate="✅", reference_area=False, r=1.0, density=0.3,
          energy="纯电", band="10-15万", is_new_trim=True):
    return {
        "name": name, "display": name, "slug": re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "x",
        "series": "a05", "energy": energy, "gate": gate, "reference_area": reference_area,
        "r": r, "density": density, "equivalent": 3.0, "p0": 10.0, "k": 1.0,
        "pct": 50, "stars": "★★★", "tier": "良好", "band": band, "price_band": band,
        "price": "", "price_display": "P0 10.00 万（官方指导价）", "note": "",
        "rank": None, "ref": False, "is_new": False, "is_new_trim": is_new_trim,
        "dims": {d: 3.0 for d in "SDACT PF".replace(" ", "")},
    }


class TestEligibility(unittest.TestCase):
    def test_rank_eligible_excludes_gate_fail_and_reference_area(self):
        bad_gate = _trim("门槛外", gate="❌", r=9, density=9)
        ref = _trim("A00参考", gate="✅", reference_area=True, r=8, density=8)
        ok1 = _trim("合格1", gate="⚠️", r=1, density=1)
        ok2 = _trim("合格2", gate="✅", r=2, density=2)
        self.assertFalse(sitegen.rank_eligible(bad_gate))
        self.assertFalse(sitegen.rank_eligible(ref))
        self.assertTrue(sitegen.rank_eligible(ok1))
        self.assertTrue(sitegen.rank_eligible(ok2))
        pool = [bad_gate, ref, ok1, ok2]
        self.assertEqual([t["name"] for t in sitegen.pick_band_top(pool, 10)], ["合格2", "合格1"])
        self.assertEqual(sitegen.pick_band_best(pool)["name"], "合格2")
        self.assertIsNone(sitegen.pick_band_best([bad_gate, ref]))
        self.assertIsNone(sitegen.pick_series_best([bad_gate, ref]))

    def test_derive_home_highlights_filters_ineligible(self):
        bad_gate = _trim("门槛外", gate="❌", r=9, density=9)
        ref = _trim("A00参考", reference_area=True, r=8, density=8)
        ev = _trim("纯电合格", r=2, density=0.4)
        phev = _trim("插混合格", r=1.5, density=0.5, energy="插混")
        band20 = _trim("20万段王", r=0.7, density=0.2, band="20万+")
        band_info = {
            "10-15万": {"n": 2, "best": ev, "top": [ev]},
            "20万+": {"n": 1, "best": band20, "top": [band20]},
        }
        hl = sitegen.derive_home_highlights([bad_gate, ref, ev, phev, band20], band_info)
        self.assertEqual(hl["overall"]["name"], "插混合格")  # 密度最高且合格
        self.assertEqual(hl["phev"]["name"], "插混合格")
        self.assertEqual(hl["band_15"]["name"], "纯电合格")
        self.assertEqual(hl["band_20"]["name"], "20万段王")
        for key in ("overall", "phev", "band_15", "band_20"):
            self.assertTrue(sitegen.rank_eligible(hl[key]), key)


class TestHomeHighlights(unittest.TestCase):
    def test_highlights_are_derived_not_hardcoded(self):
        self.assertEqual(sitegen.MODEL_VERSION, "v3.8")
        weights = sitegen.load_weights(REPO / "scoring/config/weights/v3.8.yaml")
        bad = _trim("旧硬编码车", gate="❌", r=1.9, density=0.9)
        ref = _trim("A00参考车", reference_area=True, r=1.8, density=0.8)
        best = _trim("实时密度王", r=1.5, density=0.45, energy="纯电")
        phev = _trim("实时插混王", r=1.3, density=0.39, energy="插混")
        b15 = _trim("实时段王15", r=1.2, density=0.35, band="10-15万")
        b20 = _trim("实时段王20", r=0.7, density=0.2, band="20万+")
        band_info = {
            "10万以下": {"n": 1, "best": best, "top": [best]},
            "10-15万": {"n": 1, "best": b15, "top": [b15]},
            "15-20万": {"n": 0, "best": None, "top": []},
            "20万+": {"n": 1, "best": b20, "top": [b20]},
        }
        ctx = {
            "trims": [bad, ref, best, phev, b15, b20], "weights": weights,
            "series_info": {}, "by_brand": {}, "band_info": band_info,
        }
        html = sitegen.render_home(ctx)
        hl_html = _highlight_section(html)
        for name in ("实时密度王", "实时插混王", "实时段王15", "实时段王20"):
            self.assertIn(name, hl_html)
        for name in ("旧硬编码车", "A00参考车"):
            self.assertNotIn(name, hl_html)
        for old in ("零跑A05 0.441", "钛7EV 755闪充版", "R1.64", "R1.21"):
            self.assertNotIn(old, html)
        self.assertIn("v3.8 现行口径", re.search(r"<title>(.*?)</title>", html).group(1))
        self.assertIn("配置密度模型 v3.8", html)
        self.assertIn("<th>S<br>16.86%</th>", html)
        self.assertIn("<th>C<br>25.50%</th>", html)


class TestGeneratedSite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        out = Path(cls.tmp.name) / "site"
        pending = Path(cls.tmp.name) / "pending.yaml"
        subprocess.run(
            [sys.executable, str(REPO / "scoring/generator/sitegen.py"),
             "--out", str(out), "--pending", str(pending)],
            cwd=REPO, check=True, capture_output=True, text=True,
        )
        cls.out = out

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_all_pages_version_unified(self):
        pages = list(self.out.rglob("*.html"))
        self.assertGreater(len(pages), 400)
        for f in pages:
            s = f.read_text(encoding="utf-8")
            title = re.search(r"<title>(.*?)</title>", s)
            kicker = re.search(r'class="kicker">(.*?)</div>', s)
            footer = re.search(r"<footer>\s*(.*?)\s*<br>", s, re.S)
            self.assertTrue(title and "v3.8" in title.group(1), f"title version: {f}")
            self.assertTrue(kicker and "V3.8" in kicker.group(1), f"kicker version: {f}")
            self.assertTrue(footer and "配置密度模型 v3.8" in footer.group(1), f"footer version: {f}")

    def test_band_pages_exclude_gate_fail_and_reference_area(self):
        ref_names = {
            "宏光MINIEV五代 205km 臻享款", "宏光MINIEV五代 第五代 301km 臻享款",
            "奇瑞QQ3 EV 2026款 310 热爱版", "奇瑞QQ3 EV 2026款 420 热爱版", "奇瑞QQ3 EV 2026款 420 摩登版",
            "奔腾小马五门版 五门版 222km 悦享", "奔腾小马五门版 五门版 328km 悦享",
            "缤果Pro 330 尊享", "缤果Pro 403 旗舰",
        }
        for band in ("under-100k", "100k-150k", "150k-200k", "200k-plus"):
            html = (self.out / "bands" / band / "index.html").read_text(encoding="utf-8")
            rows = re.findall(r'<tr><td class="ctr rank">\d+</td>.*?</tr>', html, re.S)
            self.assertEqual(len(rows), 10, band)
            for row in rows:
                self.assertNotIn('<span class="no">', row, f"{band} 分榜混入 ❌ 车")
                for n in ref_names:
                    self.assertNotIn(n, row, f"{band} 分榜混入 A00 参考区车 {n}")
        # 10万以下 Top1 由合格池派生（不再是被过滤的 ❌/参考区车）
        html = (self.out / "bands" / "under-100k" / "index.html").read_text(encoding="utf-8")
        self.assertIn("东风纳米01 2026款 330 智趣版", html)
        self.assertNotIn("奇瑞QQ3 EV 2026款 310 热爱版", html)

    def test_home_highlights_match_derived_and_band_pages(self):
        html = (self.out / "index.html").read_text(encoding="utf-8")
        hl = _highlight_section(html)
        for name in ("东风纳米01 2026款 330 智趣版", "海豹06 2027款 530KM舒享",
                     "秦PLUS DM-i 三代（限时）", "小鹏P7 2026款 702 Max"):
            self.assertIn(name, hl)
        for old in ("零跑A05 0.441", "钛7EV 755闪充版", "R1.64", "R1.21", "海豹06 530舒享"):
            self.assertNotIn(old, hl)
        for n in ("宏光MINIEV", "奔腾小马", "奇瑞QQ3 EV", "缤果Pro"):
            self.assertNotIn(n, hl)
        # 首页段王与分榜页段王一致
        for band_slug, name in (("100k-150k", "海豹06 2027款 530KM舒享"),
                                ("200k-plus", "小鹏P7 2026款 702 Max")):
            band_html = (self.out / "bands" / band_slug / "index.html").read_text(encoding="utf-8")
            self.assertIn(f"段内密度王 {name}", band_html)
            self.assertIn(name, hl)


if __name__ == "__main__":
    unittest.main()
