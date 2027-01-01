#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""局部基准 v1 参考实现（实施票 03）验收测试。

唯一接缝：运行发布流水线 CLI → 读发布产物（manifest.json / results.json）。
不 import 发布模块或局部基准模块，不锁定内部函数名或私有结构。
测试内的 `_oracle_*` 是按规格独立写出的参考算式，只用于产生期望值。
"""
import json
import math
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
PUBLISH = ROOT / "scoring" / "release" / "publish.py"
SCORE = ROOT / "scoring" / "engine" / "score.py"
WEIGHTS = ROOT / "scoring" / "config" / "weights" / "v3.7.yaml"
GOLDEN = ROOT / "scoring" / "tests" / "fixtures" / "online-golden-353.json"

BASELINE_VERSION = "local-baseline-v1"
TOL = 1e-6
LN_115 = math.log(1.15)
LN_16 = math.log(1.6)
NEIGHBORS = 15
DIM_ORDER = ("S", "D", "A", "C", "T", "P", "F")


def _js_round(x):
    "JS Math.round 语义（.5 向 +∞ 舍入）。"
    return math.floor(x + 0.5)


def _dims(v):
    return {d: v for d in DIM_ORDER}


def _raw_density(dims, p0, k, weights):
    w = weights["dimension_weights"]
    equiv = sum(float(dims[d]) * float(w[d]) for d in DIM_ORDER) / 100.0
    return equiv / float(p0) * float(k)


def _oracle_points(p0s, densities):
    return [(math.log(p0), math.log(max(d, 1e-9))) for p0, d in zip(p0s, densities)]


def _oracle_n(e, points):
    "按 |lp − e| 排序取第 15 个近邻的距离（样本不足 15 时取最远者）。"
    by = sorted(points, key=lambda p: abs(p[0] - e))
    return abs(by[min(NEIGHBORS, len(by)) - 1][0] - e)


def _oracle_fit(e, points, t=None):
    "局部基准 v1 独立算式：缺省带宽 t=min(max(n, ln1.15), ln1.6)。"
    ordered = sorted(points, key=lambda p: p[0])
    if t is None:
        t = min(max(_oracle_n(e, ordered), LN_115), LN_16)
    sw = sr = si = so = ss = 0.0
    for lp, ld in ordered:
        c = abs(lp - e)
        if c > t:
            continue
        l = c / t
        w = (1.0 - l ** 3) ** 3
        if w <= 0.0:
            continue
        sw += w
        sr += w * lp
        si += w * ld
        so += w * lp * lp
        ss += w * lp * ld
    if sw <= 0.0:
        return math.exp(points[0][1] if points else 0.0)
    det = sw * so - sr * sr
    if abs(det) < 1e-14:
        return math.exp(si / sw)
    slope = (sw * ss - sr * si) / det
    intercept = (si - slope * sr) / sw
    return math.exp(intercept + slope * e)


def _rmtree_readonly(path):
    for p in Path(path).rglob("*"):
        try:
            p.chmod(0o644 if p.is_file() else 0o755)
        except OSError:
            pass
    shutil.rmtree(path, ignore_errors=True)


class LocalBaselineV1Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="dp-baseline-test-"))
        cls.weights = yaml.safe_load(WEIGHTS.read_text(encoding="utf-8"))
        cls.golden = json.loads(GOLDEN.read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        _rmtree_readonly(cls.tmp)

    # ── helpers ──
    def _run(self, *args):
        return subprocess.run([sys.executable, str(PUBLISH), *map(str, args)], cwd=str(ROOT),
                              capture_output=True, text=True, timeout=300)

    def _publish(self, cars, tag, **cfg_overrides):
        snap = self.tmp / f"{tag}-snapshot.yaml"
        snap.write_text(yaml.safe_dump({"cars": cars}, allow_unicode=True, sort_keys=False), encoding="utf-8")
        cfg = {"release_id": f"test-baseline-{tag}", "baseline_version": BASELINE_VERSION,
               "data_snapshot_version": "test-snapshot-2026-12-16", "price_check_date": "2026-12-05"}
        cfg.update(cfg_overrides)
        cfg_path = self.tmp / f"{tag}-release.yaml"
        cfg_path.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
        out = self.tmp / f"{tag}-out"
        proc = self._run("--out", out, "--config", cfg_path, "--input", snap, "--allow-dirty")
        return proc, out, cfg

    def _publish_ok(self, cars, tag, **cfg_overrides):
        proc, out, cfg = self._publish(cars, tag, **cfg_overrides)
        self.assertEqual(proc.returncode, 0,
                         f"发布失败：\nSTDOUT:\n{proc.stdout[-1500:]}\nSTDERR:\n{proc.stderr[-1500:]}")
        return out / cfg["release_id"]

    def _manifest(self, rel):
        return json.loads((rel / "manifest.json").read_text(encoding="utf-8"))

    def _results(self, rel):
        return json.loads((rel / "results.json").read_text(encoding="utf-8"))

    def _golden_cars(self):
        return [{"name": r["name"], "p0": r["p0"], "k": r["k"], "dims": r["dims"], "series": r["series"],
                 **({"k_clause": r["k_clause"]} if r.get("k_clause") else {})}
                for r in self.golden["rows"]]

    def _raw_density(self, dims, p0, k):
        return _raw_density(dims, p0, k, self.weights)

    # ── ① 独立版本号 + 正常拟合路径：与官网 353 款逐车一致 ──
    def test_golden_353_matches_online_within_1e_6(self):
        rows = self.golden["rows"]
        rel = self._publish_ok(self._golden_cars(), "golden")
        m = self._manifest(rel)
        doc = self._results(rel)
        self.assertEqual(m["baseline_version"], BASELINE_VERSION)
        self.assertEqual(m["model_version"], "v3.7")
        self.assertNotEqual(m["baseline_version"], m["model_version"])
        self.assertEqual(doc["baseline_version"], BASELINE_VERSION)
        self.assertEqual(m["car_count"], 353)
        out = doc["results"]
        self.assertEqual(len(out), 353)
        max_typ = max_vs = 0.0
        for got, want in zip(out, rows):
            self.assertEqual(got["name"], want["name"])
            self.assertIn("local_typical_density", got)
            self.assertIn("vs_same_price", got)
            max_typ = max(max_typ, abs(got["local_typical_density"] - want["local_typical_density"]))
            max_vs = max(max_vs, abs(got["vs_same_price"] - want["vs_same_price"]))
        self.assertLessEqual(max_typ, TOL, f"局部典型密度最大差 {max_typ}")
        self.assertLessEqual(max_vs, TOL, f"比同价位最大差 {max_vs}")
        # 页面显示精度（比同价位按整数百分比展示）也一致
        for got, want in zip(out, rows):
            self.assertEqual(_js_round(got["vs_same_price"] * 100), _js_round(want["vs_same_price"] * 100))
        proc = self._run("--verify", rel)
        self.assertEqual(proc.returncode, 0, proc.stderr[-800:])

    # ── ② 带宽三种情况：下限 ln1.15 / 区间内取 n / 上限 ln1.6 ──
    def test_bandwidth_low_mid_high_clamps(self):
        rows = self.golden["rows"]
        p0s = [r["p0"] for r in rows]
        densities = [self._raw_density(r["dims"], r["p0"], r["k"]) for r in rows]
        points = _oracle_points(p0s, densities)
        cats = {"low": [], "mid": [], "high": []}
        for i, p0 in enumerate(p0s):
            n = _oracle_n(math.log(p0), points)
            if n < LN_115:
                cats["low"].append(i)
            elif n > LN_16:
                cats["high"].append(i)
            else:
                cats["mid"].append(i)
        self.assertEqual(len(cats["low"]), 330)
        self.assertEqual(len(cats["mid"]), 22)
        self.assertEqual(len(cats["high"]), 1)
        rel = self._publish_ok(self._golden_cars(), "bandwidth")
        out = self._results(rel)["results"]
        for i, row in enumerate(out):
            e = math.log(p0s[i])
            want = _oracle_fit(e, points)
            self.assertAlmostEqual(row["local_typical_density"], want, delta=1e-9, msg=row["name"])
        # 夹取确实生效：不夹取（直接用第 15 近邻距离）会在 low / high 分支给出不同结果
        for cat in ("low", "high"):
            diffs = []
            for i in cats[cat]:
                e = math.log(p0s[i])
                alt = _oracle_fit(e, points, t=_oracle_n(e, points))
                diffs.append(abs(alt - _oracle_fit(e, points)))
            self.assertGreater(max(diffs), 1e-6, f"{cat} 分支若带宽不夹取结果应不同")
        # mid 分支：n 在区间内取 n 本身；夹成上限或下限都会给出不同结果
        diffs_up, diffs_dn = [], []
        for i in cats["mid"]:
            e = math.log(p0s[i])
            want = _oracle_fit(e, points)
            diffs_up.append(abs(_oracle_fit(e, points, t=LN_16) - want))
            diffs_dn.append(abs(_oracle_fit(e, points, t=LN_115) - want))
        self.assertGreater(max(diffs_up), 1e-6)
        self.assertGreater(max(diffs_dn), 1e-6)

    # ── ③ 自身参与（权重 1，无 LOO） ──
    def test_self_participates_with_weight_one_no_loo(self):
        cars = [
            {"name": "远价 A", "p0": 10.0, "k": 1.0, "dims": _dims(4.0), "series": "s-a"},
            {"name": "远价 B", "p0": 20.0, "k": 1.0, "dims": _dims(2.0), "series": "s-b"},
        ]
        rel = self._publish_ok(cars, "self")
        out = self._results(rel)["results"]
        raw = [self._raw_density(c["dims"], c["p0"], c["k"]) for c in cars]
        for i in range(2):
            self.assertAlmostEqual(out[i]["local_typical_density"], raw[i], delta=1e-12)
            self.assertAlmostEqual(out[i]["vs_same_price"], 0.0, delta=1e-12)
        # 两台车相距 ln2 > ln1.6：各自带宽内只有自身。若做 LOO，第二台车邻域为空 →
        # 回退首条记录 log 密度（A 的密度），明显不同于自身密度。
        self.assertGreater(abs(raw[0] - raw[1]), 1e-3)
        self.assertGreater(abs(out[1]["local_typical_density"] - raw[0]), 1e-3)

    # ── ④ 无显式最小样本门槛、无固定价位段回退 ──
    def test_no_minimum_sample_threshold_and_no_price_band_fallback(self):
        p0s = [9.4, 9.6, 9.8, 10.0, 10.2, 10.4]
        vs = [1.6, 2.1, 2.6, 3.1, 3.6, 4.1]
        cars = [{"name": f"小样本 {i}", "p0": p0, "k": 1.0, "dims": _dims(v), "series": f"s-{i}"}
                for i, (p0, v) in enumerate(zip(p0s, vs))]
        rel = self._publish_ok(cars, "small-sample")
        out = self._results(rel)["results"]
        densities = [self._raw_density(c["dims"], c["p0"], c["k"]) for c in cars]
        points = _oracle_points(p0s, densities)
        self.assertLess(len(cars), NEIGHBORS)
        for i, row in enumerate(out):
            e = math.log(p0s[i])
            self.assertAlmostEqual(row["local_typical_density"], _oracle_fit(e, points),
                                   delta=1e-9, msg=row["name"])
        # 样本不足 15 仍做回归（非退化到自身密度/失败）
        self.assertTrue(any(abs(row["local_typical_density"] - d) > 1e-6
                            for row, d in zip(out, densities)))
        # 邻域跨旧价位段（<10 与 10-15 两段）；若回退到固定价位段拟合，结果会不同
        old_band = [0 if p < 10 else 1 for p in p0s]
        diffs = []
        for i in range(len(cars)):
            same = [j for j in range(len(cars)) if old_band[j] == old_band[i]]
            e = math.log(p0s[i])
            band_fit = _oracle_fit(e, [points[j] for j in same])
            diffs.append(abs(band_fit - _oracle_fit(e, points)))
        self.assertGreater(max(diffs), 1e-6, "固定价位段回退会给出不同结果，应确认未回退")

    # ── ⑤ 共线退化：|n·o − r²| < 1e-14 回退加权均值 ──
    def test_collinear_fallback_to_weighted_mean_and_single_car(self):
        vs = [2.0, 3.0, 4.0]
        cars = [{"name": f"同价 {v}", "p0": 12.0, "k": 1.0, "dims": _dims(v), "series": "s-same"}
                for v in vs]
        rel = self._publish_ok(cars, "collinear")
        out = self._results(rel)["results"]
        raw = [self._raw_density(c["dims"], c["p0"], c["k"]) for c in cars]
        geo = math.exp(sum(math.log(d) for d in raw) / len(raw))
        for i, row in enumerate(out):
            self.assertAlmostEqual(row["local_typical_density"], geo, delta=1e-12)
            self.assertAlmostEqual(row["vs_same_price"], raw[i] / geo - 1.0, delta=1e-12)
        # 单车：样本 1 < 15、方差为 0 → 回退加权均值（= 自身密度），比同价位 = 0
        single = [{"name": "单车", "p0": 12.0, "k": 1.0, "dims": _dims(3.0), "series": "s-one"}]
        rel1 = self._publish_ok(single, "single")
        row = self._results(rel1)["results"][0]
        raw1 = self._raw_density(single[0]["dims"], single[0]["p0"], single[0]["k"])
        self.assertAlmostEqual(row["local_typical_density"], raw1, delta=1e-12)
        self.assertAlmostEqual(row["vs_same_price"], 0.0, delta=1e-12)

    # ── ⑥ 版本绑定：基准版本来自基准模块，与模型版本分开绑定 ──
    def test_baseline_version_is_bound_separately(self):
        cars = [{"name": "版本 A", "p0": 10.0, "k": 1.0, "dims": _dims(3.0), "series": "s-v"}]
        proc, out, _cfg = self._publish(cars, "bad-version", baseline_version="local-baseline-v9")
        self.assertNotEqual(proc.returncode, 0, "baseline_version 与基准模块不一致应发布失败")
        self.assertTrue(not out.exists() or list(out.iterdir()) == [], "失败时不应留下可用产物")

    # ── ⑦ CDM 核心不吸收局部基准实现 ──
    def test_cdm_core_does_not_absorb_local_baseline(self):
        cars = [{"name": "核心 A", "p0": 10.0, "k": 1.0, "dims": _dims(3.0), "series": "s-ca"},
                {"name": "核心 B", "p0": 11.0, "k": 1.0, "dims": _dims(4.0), "series": "s-cb"}]
        snap = self.tmp / "core-snapshot.yaml"
        snap.write_text(yaml.safe_dump({"cars": cars}, allow_unicode=True, sort_keys=False), encoding="utf-8")
        core_json = self.tmp / "core.json"
        proc = subprocess.run([sys.executable, str(SCORE), "--input", str(snap), "--json", str(core_json)],
                              cwd=str(ROOT), capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr[-800:])
        text = core_json.read_text(encoding="utf-8")
        self.assertNotIn("local_typical_density", text)
        self.assertNotIn("vs_same_price", text)
        rel = self._publish_ok(cars, "core-separation")
        rows = self._results(rel)["results"]
        self.assertIn("local_typical_density", rows[0])
        self.assertIn("vs_same_price", rows[0])
        for path in sorted((ROOT / "scoring" / "engine").glob("*.py")):
            src = path.read_text(encoding="utf-8")
            for token in ("local_baseline", "local_typical_density", "vs_same_price"):
                self.assertNotIn(token, src, f"CDM 核心 {path.name} 不应引用 {token}")


if __name__ == "__main__":
    unittest.main()
