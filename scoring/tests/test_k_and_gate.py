#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""K 修正与智驾门槛按官网行为冻结（实施票 04）验收测试。

唯一接缝：运行发布流水线 CLI → 读发布产物（results.json / manifest.json / k-rules.yaml）。
不 import publish / engine 内部函数；期望值取自线上夹具或独立算式。
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
PUBLISH = ROOT / "scoring" / "release" / "publish.py"
SNAPSHOT = ROOT / "scoring" / "inputs" / "production-353.yaml"
K_RULES = ROOT / "scoring" / "config" / "k-rules.yaml"
FIXTURE = ROOT / "scoring" / "tests" / "fixtures" / "online-k-and-gate.json"

BASELINE_VERSION = "local-baseline-v1"
K3_CLAUSE = "K3"


def _rmtree_readonly(path):
    for p in Path(path).rglob("*"):
        try:
            p.chmod(0o644 if p.is_file() else 0o755)
        except OSError:
            pass
    shutil.rmtree(path, ignore_errors=True)


class KAndGateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="dp-k-gate-test-"))
        cls.fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
        cls.snapshot = yaml.safe_load(SNAPSHOT.read_text(encoding="utf-8"))
        cls.k_rules_src = yaml.safe_load(K_RULES.read_text(encoding="utf-8"))
        cls._n = 0

    @classmethod
    def tearDownClass(cls):
        _rmtree_readonly(cls.tmp)

    # ── helpers ──
    def _run(self, *args):
        return subprocess.run([sys.executable, str(PUBLISH), *map(str, args)], cwd=str(ROOT),
                              capture_output=True, text=True, timeout=300)

    def _publish(self, cars=None, k_rules=None):
        type(self)._n += 1
        tag = f"{self._testMethodName[:28]}-{self._n}"
        snap_src = self.tmp / f"{tag}-snapshot.yaml"
        snap_src.write_text(yaml.safe_dump({"cars": cars if cars is not None else self.snapshot["cars"]},
                                            allow_unicode=True, sort_keys=False), encoding="utf-8")
        cfg = {"release_id": f"test-kgate-{tag}", "baseline_version": BASELINE_VERSION,
               "data_snapshot_version": "test-snapshot-2026-12-16", "price_check_date": "2026-12-05"}
        cfg_path = self.tmp / f"{tag}-release.yaml"
        cfg_path.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
        extra = ()
        if k_rules is not None:
            kr_path = self.tmp / f"{tag}-k-rules.yaml"
            kr_path.write_text(yaml.safe_dump(k_rules, allow_unicode=True, sort_keys=False), encoding="utf-8")
            extra = ("--k-rules", str(kr_path))
        out = self.tmp / f"{tag}-out"
        proc = self._run("--out", out, "--config", cfg_path, "--input", snap_src, "--allow-dirty", *extra)
        return proc, out / cfg["release_id"]

    def _publish_ok(self, **kw):
        proc, rel = self._publish(**kw)
        self.assertEqual(proc.returncode, 0,
                         f"发布失败：\nSTDOUT:\n{proc.stdout[-1500:]}\nSTDERR:\n{proc.stderr[-1500:]}")
        return rel

    def _results(self, rel):
        return json.loads((rel / "results.json").read_text(encoding="utf-8"))["results"]

    def _manifest(self, rel):
        return json.loads((rel / "manifest.json").read_text(encoding="utf-8"))

    def _by_name(self, rows):
        return {r["name"]: r for r in rows}

    # ── ① 8 台小数 k 逐车按快照值复算，修正后密度与官网一致 ──
    def test_eight_frozen_k_values_recompute_to_online_density(self):
        rel = self._publish_ok()
        rows = self._by_name(self._results(rel))
        k_cars = self.fixture["k_cars"]
        self.assertEqual(len(k_cars), 8)
        for want in k_cars:
            got = rows.get(want["snapshot_name"])
            self.assertIsNotNone(got, f"发布产物缺车：{want['snapshot_name']}")
            self.assertAlmostEqual(got["k"], want["k"], delta=1e-12, msg=want["name"])
            self.assertEqual(got["k_clause"], want["clause"], want["name"])
            self.assertEqual(got["gate"], want["gate_label"], want["name"])
            # 页面显示精度更严者（density 5 位、r 4 位）与官网一致
            self.assertAlmostEqual(got["density"], round(want["density"], 5), delta=1e-9, msg=want["name"])
            self.assertAlmostEqual(got["r"], round(want["r"], 4), delta=1e-9, msg=want["name"])
        # manifest 逐车 k 生效值表含 8 台条款绑定
        m = self._manifest(rel)
        eff = {e["name"]: e for e in m["k_effective"]}
        for want in k_cars:
            self.assertAlmostEqual(eff[want["snapshot_name"]]["k"], want["k"], delta=1e-12)
            self.assertEqual(eff[want["snapshot_name"]]["k_clause"], want["clause"])
        proc = self._run("--verify", rel)
        self.assertEqual(proc.returncode, 0, proc.stderr[-800:])

    # ── ② K 规则表有显式 status；K3 not_landed 不参与计算 ──
    def test_k3_is_not_landed_and_never_enters_density(self):
        rel = self._publish_ok()
        kr = yaml.safe_load((rel / "k-rules.yaml").read_text(encoding="utf-8"))
        clauses = kr["clauses"]
        self.assertTrue(clauses, "k-rules 缺 clauses")
        for cid, spec in clauses.items():
            self.assertIn(spec.get("status"), ("active", "not_landed"), f"条款 {cid} 缺合法 status")
        self.assertEqual(clauses[K3_CLAUSE]["status"], "not_landed")
        for cid in ("K1a", "K1b", "K2b", "K2c", "K4a", "K4b"):
            self.assertEqual(clauses[cid]["status"], "active", cid)

        # 注入 K3 扣减字段：density / r 一字不变（K3 不入公式）
        cars = [dict(c) for c in self.snapshot["cars"]]
        targets = {c["name"] for c in cars[:3]} | {"MG4 437智趣", "银河E8 两驱龙腾（先享）"}
        for c in cars:
            if c["name"] in targets:
                c["k3"] = -0.15
            elif c.get("k"):
                c["k3"] = 0.2  # 正数也不应进入公式
        rel2 = self._publish_ok(cars=cars)
        base = self._results(rel)
        mod = self._results(rel2)
        self.assertEqual(len(base), len(mod))
        for a, b in zip(base, mod):
            self.assertEqual(a["name"], b["name"])
            for key in ("paper_density", "density", "r", "pct", "band_n", "r_band_id", "r_band", "rank",
                        "price_band_id", "local_typical_density", "vs_same_price"):
                self.assertEqual(a[key], b[key], f"{a['name']} 的 {key} 受 K3 影响")

    def test_k_rules_without_status_fails_publication(self):
        bad = yaml.safe_load(yaml.safe_dump(self.k_rules_src, allow_unicode=True))
        del bad["clauses"][K3_CLAUSE]["status"]
        proc, rel = self._publish(k_rules=bad)
        self.assertNotEqual(proc.returncode, 0, "缺 status 的 K 规则表不应发布成功")
        self.assertFalse(rel.exists() and any(rel.iterdir()), "失败时不应留下可用产物")
        # 篡改发布产物 k-rules.yaml 去掉 status 后 --verify 非零
        rel_ok = self._publish_ok()
        kpath = rel_ok / "k-rules.yaml"
        kr = yaml.safe_load(kpath.read_text(encoding="utf-8"))
        kr["clauses"][K3_CLAUSE].pop("status", None)
        rel_ok.chmod(0o755)
        kpath.chmod(0o644)
        kpath.write_text(yaml.safe_dump(kr, allow_unicode=True, sort_keys=False), encoding="utf-8")
        proc2 = self._run("--verify", rel_ok)
        self.assertNotEqual(proc2.returncode, 0, "k-rules 缺 status 应让 --verify 失败")

    # ── ③ factor 只作说明，不作乘数 ──
    def test_factor_is_documentation_not_a_multiplier(self):
        base = self._results(self._publish_ok())
        alt = yaml.safe_load(yaml.safe_dump(self.k_rules_src, allow_unicode=True))
        for cid, spec in alt["clauses"].items():
            if spec.get("status") == "active":
                spec["factor"] = 0.5  # 极端改写说明值
        in_use = alt.get("in_use", {})
        if isinstance(in_use, dict):
            for item in in_use.values():
                item["factor"] = 0.5
        else:
            for item in in_use:
                item["factor"] = 0.5
        mod = self._results(self._publish_ok(k_rules=alt))
        for a, b in zip(base, mod):
            self.assertEqual(a["density"], b["density"], f"{a['name']} 的密度受 factor 影响")
            self.assertEqual(a["r"], b["r"], f"{a['name']} 的 R 受 factor 影响")
            self.assertEqual(a["k"], b["k"], f"{a['name']} 的 k 生效值受 factor 影响")
        rows = self._by_name(mod)
        for want in self.fixture["k_cars"]:
            self.assertAlmostEqual(rows[want["snapshot_name"]]["density"], round(want["density"], 5), delta=1e-9)

    # ── ④ 智驾门槛只标注：计数一致、不改分、不改排序、❌ 仍占名次 ──
    def test_gate_is_annotation_only_with_online_counts(self):
        rows = self._results(self._publish_ok())
        cnt = Counter(r["gate"] for r in rows)
        want = self.fixture["gate_counts"]
        self.assertEqual(cnt["✅"], want["✅"])
        self.assertEqual(cnt["⚠️"], want["⚠️"])
        self.assertEqual(cnt["❌"], want["❌"])
        self.assertEqual(want["✅"], 233)
        self.assertEqual(want["⚠️"], 89)
        self.assertEqual(want["❌"], 18)
        self.assertEqual(cnt[None], self.fixture["gate_unlabelled_count"])
        self.assertEqual(sum(cnt.values()), len(rows))
        self.assertEqual(len([r for r in rows if r["gate"] == "❌"]), 18)
        self.assertEqual(len(rows), self.fixture["online_car_count"])

        # 把所有 gate 改成同一个值：分数、k 生效值、局部基准逐行完全一致（gate 不改分）
        cars = [dict(c) for c in self.snapshot["cars"]]
        for c in cars:
            c["gate"] = "✅"
        rows2 = self._results(self._publish_ok(cars=cars))
        self.assertEqual([r["gate"] for r in rows2], ["✅"] * len(rows2))
        for a, b in zip(rows, rows2):
            self.assertEqual(a["name"], b["name"])
            for key in ("density", "r", "paper_density", "equivalent", "pct", "band_n", "r_band_id", "r_band",
                        "rank", "price_band", "price_band_id", "k", "local_typical_density", "vs_same_price"):
                self.assertEqual(a[key], b[key], f"{a['name']} 的 {key} 受 gate 影响")

        # ❌ 行仍带完整分数与名次序位：按 R 降序，第 1 名是 ❌ 车（全榜名次 rank 1..353 不剔除任何 ❌ 车）
        ordered = sorted(rows, key=lambda r: (-r["r"], r["id"]))
        self.assertEqual(ordered[0]["gate"], "❌")
        self.assertGreater(ordered[0]["r"], 2.0)
        by = self._by_name(rows)
        for want in self.fixture["k_cars"]:
            self.assertEqual(by[want["snapshot_name"]]["gate"], want["gate_label"])

    def test_missing_gate_does_not_change_scores(self):
        # gate 仅透传：某车 gate 缺失时不影响自身与其余车分数
        base = self._by_name(self._results(self._publish_ok()))
        cars = [dict(c) for c in self.snapshot["cars"]]
        dropped = cars[0]["name"]
        cars[0].pop("gate", None)
        rel = self._publish_ok(cars=cars)
        rows = self._by_name(self._results(rel))
        self.assertFalse(rows[dropped].get("gate"))
        for name, row in rows.items():
            for key in ("density", "r", "paper_density", "equivalent", "pct", "r_band_id", "rank"):
                self.assertEqual(base[name][key], row[key], f"{name} 的 {key} 受 gate 缺失影响")

    def test_k_binding_requires_active_clause_for_non_unit_k(self):
        # 缺 k_clause 或引用了 not_landed 条款的车带小数 k → 发布失败
        cars = [dict(c) for c in self.snapshot["cars"]]
        target = next(c for c in cars if c.get("k_clause") == "K1b")
        target.pop("k_clause")
        proc, rel = self._publish(cars=cars)
        self.assertNotEqual(proc.returncode, 0, "k≠1 缺条款绑定不应发布")
        self.assertFalse(rel.exists() and any(rel.iterdir()))

        cars2 = [dict(c) for c in self.snapshot["cars"]]
        target2 = next(c for c in cars2 if c.get("k_clause"))
        target2["k_clause"] = K3_CLAUSE
        proc2, rel2 = self._publish(cars=cars2)
        self.assertNotEqual(proc2.returncode, 0, "not_landed 条款不得绑定生效")
        self.assertFalse(rel2.exists() and any(rel2.iterdir()))


if __name__ == "__main__":
    unittest.main()
