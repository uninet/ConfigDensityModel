#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生产口径统一为 353 款 / 84 车系 / 五档价位 / 337 样本数（实施票 05）验收测试。

唯一接缝：运行发布流水线 CLI → 读发布产物（results.json / manifest.json / snapshot.yaml / weights.yaml / k-rules.yaml）。
不 import publish / engine 内部函数；期望值取自线上 golden 夹具（scoring/tests/fixtures/online-production-353.json）。
"""
import hashlib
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
PROD_SNAPSHOT = ROOT / "scoring" / "inputs" / "production-353.yaml"
LEGACY_ARCHIVE = ROOT / "archive" / "v3.7-340" / "site-batch-inputs.yaml"
LEGACY_MANIFEST = ROOT / "archive" / "v3.7-340" / "legacy-manifest.json"
WEIGHTS = ROOT / "scoring" / "config" / "weights" / "v3.7.yaml"
RELEASE_YAML = ROOT / "scoring" / "release" / "release.yaml"
FIXTURE = ROOT / "scoring" / "tests" / "fixtures" / "online-production-353.json"


def _rmtree_readonly(path):
    for p in Path(path).rglob("*"):
        try:
            p.chmod(0o644 if p.is_file() else 0o755)
        except OSError:
            pass
    shutil.rmtree(path, ignore_errors=True)


class ProductionCaliberTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="dp-production-test-"))
        cls.fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
        for p in cls.tmp.rglob("*"):
            if p.is_file():
                p.chmod(0o644)
        out = cls.tmp / "out"
        cfg = cls.tmp / "release.yaml"
        cfg.write_text(yaml.safe_dump({
            "release_id": "test-production-353",
            "baseline_version": "local-baseline-v1",
            "data_snapshot_version": "production-353-2026-12-05",
            "price_check_date": "2026-12-05",
        }, allow_unicode=True, sort_keys=False), encoding="utf-8")
        cls.proc = subprocess.run([sys.executable, str(PUBLISH), "--out", str(out), "--config", str(cfg),
                                   "--allow-dirty"], cwd=str(ROOT), capture_output=True, text=True, timeout=300)
        cls.out = out
        cls.rel = out / "test-production-353"

    @classmethod
    def tearDownClass(cls):
        _rmtree_readonly(cls.tmp)

    def setUp(self):
        self.assertEqual(self.proc.returncode, 0,
                         f"发布失败：\nSTDOUT:\n{self.proc.stdout[-1500:]}\nSTDERR:\n{self.proc.stderr[-1500:]}")

    def _results(self):
        return json.loads((self.rel / "results.json").read_text(encoding="utf-8"))

    def _manifest(self):
        return json.loads((self.rel / "manifest.json").read_text(encoding="utf-8"))

    # ── ① 生产口径 353 款 / 84 车系 / 五档价位计数 55/149/69/52/28 ──
    def test_production_caliber_counts(self):
        m = self._manifest()
        doc = self._results()
        rows = doc["results"]
        self.assertEqual(m["car_count"], 353)
        self.assertEqual(m["series_count"], 84)
        self.assertEqual(m["item_detail_car_count"], 337)
        self.assertEqual(len(rows), 353)
        self.assertEqual(len({r["id"] for r in rows}), 353)
        self.assertEqual(len({r["id"] for r in m["k_effective"]}), 353)
        bands = Counter(r["price_band_id"] for r in rows)
        self.assertEqual(dict(bands), {"lt10": 55, "10to15": 149, "15to20": 69, "20to30": 52, "gte30": 28})
        labels = Counter(r["price_band"] for r in rows)
        self.assertEqual(dict(labels), {"10 万以下": 55, "10 – 15 万": 149, "15 – 20 万": 69,
                                        "20 – 30 万": 52, "30 万以上": 28})
        self.assertEqual(sum(bands.values()), 353)

    # ── ② 主排序字段为「比同价位」；固定段百分位降级为纯展示 ──
    def test_primary_sort_is_vs_same_price_and_percentile_is_display_only(self):
        doc = self._results()
        rows = doc["results"]
        self.assertEqual(doc["primary_sort"], "vs_same_price")
        self.assertEqual(doc["display_only"], ["pct", "band_n"])
        # 每行都带主排序字段，且为未舍入数值
        self.assertTrue(all(isinstance(r["vs_same_price"], float) for r in rows))
        # 主排序降序（按比同价位）：线上 page 默认「比同价位 ↓」，与全榜名次 rank（按 R）不是同一顺序
        ordered = sorted(range(len(rows)), key=lambda i: -rows[i]["vs_same_price"])
        top = rows[ordered[0]]
        bottom = rows[ordered[-1]]
        self.assertGreaterEqual(top["vs_same_price"], bottom["vs_same_price"])
        # 首位「比同价位」不是全榜第 1 名（rank 1 是低价高密度车），证明主排序不是 rank/R 序
        self.assertNotEqual(top["rank"], 1)
        self.assertEqual(min(r["rank"] for r in rows), 1)
        # 主排序值等于 density / local_typical_density - 1（可复算）
        for r in rows[:50]:
            self.assertAlmostEqual(r["vs_same_price"], r["density"] / r["local_typical_density"] - 1, delta=1e-3)
        # pct / band_n 只是展示派生：不进入 rank（rank 顺序完全由未舍入 R 决定），且批内分组合法
        rank_order = sorted(rows, key=lambda r: r["rank"])
        for a, b in zip(rank_order, rank_order[1:]):
            self.assertGreaterEqual(a["r"] + 1e-4, b["r"], f"rank 顺序与 R 降序矛盾：{a['name']} / {b['name']}")
        # 同一价位档内 pct 存在与 rank 反向的样本（说明 pct 不能被用来重建 rank）
        self.assertTrue(any(a["rank"] < b["rank"] and a["pct"] < b["pct"] for a in rows[:40] for b in rows[:40]))
        for r in rows[:20]:
            self.assertIsInstance(r["pct"], int)
            self.assertGreaterEqual(r["pct"], 0)
            self.assertLessEqual(r["pct"], 100)
            self.assertIn(r["band_n"], (55, 149, 69, 52, 28))
        # 旧五星字段已退役
        for r in rows:
            self.assertNotIn("stars", r)
            self.assertNotIn("tier", r)

    # ── ③ v3.7 权重数值不变、与官网逐项一致；样本数 337，头注不再写 340 ──
    def test_weights_unchanged_match_online_and_337_in_header(self):
        fx = self.fixture["weights"]
        w = yaml.safe_load(WEIGHTS.read_text(encoding="utf-8"))
        self.assertEqual(w["model_version"], "v3.7")
        self.assertEqual(w["anchor"], 0.27)
        self.assertEqual(w["dimension_weights"], fx["dimensions"])
        self.assertEqual(len(w["item_weights"]), 30)
        for iid, spec in w["item_weights"].items():
            self.assertAlmostEqual(float(spec["weight"]), fx["items"][iid], delta=1e-12, msg=iid)
        self.assertEqual(set(w["item_weights"]), set(fx["items"]))
        # 发布产物内权重与官网逐项一致（版本化拷贝）
        rel_w = yaml.safe_load((self.rel / "weights.yaml").read_text(encoding="utf-8"))
        self.assertEqual(rel_w["dimension_weights"], fx["dimensions"])
        # 样本数 337 写入 manifest；头注写 337，不再写 340
        m = self._manifest()
        self.assertEqual(m["item_detail_car_count"], 337)
        text = WEIGHTS.read_text(encoding="utf-8")
        header = "".join(line for line in text.splitlines(keepends=True) if line.startswith("#"))
        self.assertIn("337", header)
        self.assertNotIn("340", header)
        self.assertNotIn("340 款", text)

    # ── ④ 340 / 83 / 四段只读归档，不参与生产计算 ──
    def test_legacy_340_archive_is_read_only_not_used_by_production(self):
        # 默认生产输入为 353 快照，旧 340 快照不在 scoring/inputs 下、不被默认发布读取
        self.assertEqual(yaml.safe_load(RELEASE_YAML.read_text(encoding="utf-8"))["data_snapshot_version"],
                         "production-353-2026-12-05")
        self.assertTrue(LEGACY_ARCHIVE.is_file())
        self.assertFalse((ROOT / "scoring" / "inputs" / "site-batch-inputs.yaml").exists())
        arc = yaml.safe_load(LEGACY_ARCHIVE.read_text(encoding="utf-8"))
        self.assertEqual(len(arc["cars"]), 340)
        legacy_manifest = json.loads(LEGACY_MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual(legacy_manifest["snapshot_sha256"], hashlib.sha256(LEGACY_ARCHIVE.read_bytes()).hexdigest())
        self.assertEqual(legacy_manifest["legacy_caliber"]["price_bands"], ["10万以下", "10-15万", "15-20万", "20万+"])
        self.assertEqual(legacy_manifest["legacy_caliber"]["car_count"], 340)
        self.assertEqual(legacy_manifest["legacy_caliber"]["series_count"], 83)
        # 生产发布产物与快照里没有任何四段旧标签/旧计数
        doc = self._results()
        rows = doc["results"]
        self.assertEqual(len(rows), 353)
        old_labels = set(legacy_manifest["legacy_caliber"]["price_bands"])
        for r in rows:
            self.assertNotIn(r["price_band"], old_labels)
        self.assertEqual(doc["price_band_version"], "online-price-buckets-5")
        # 归档快照只读：再发布一个新版本后，归档字节不变；生产发布产物快照不是归档文件，且 release 配置不指向归档
        before = hashlib.sha256(LEGACY_ARCHIVE.read_bytes()).hexdigest()
        out2 = self.tmp / "out2"
        cfg2 = self.tmp / "release2.yaml"
        cfg2.write_text(yaml.safe_dump({
            "release_id": "test-production-353-r2",
            "baseline_version": "local-baseline-v1",
            "data_snapshot_version": "production-353-2026-12-05",
            "price_check_date": "2026-12-05",
        }, allow_unicode=True, sort_keys=False), encoding="utf-8")
        proc = subprocess.run([sys.executable, str(PUBLISH), "--out", str(out2), "--config", str(cfg2),
                               "--allow-dirty"], cwd=str(ROOT), capture_output=True, text=True, timeout=300)
        self.assertEqual(proc.returncode, 0, proc.stderr[-800:])
        self.assertEqual(hashlib.sha256(LEGACY_ARCHIVE.read_bytes()).hexdigest(), before)
        self.assertNotEqual(self._manifest()["dataset_snapshot_sha256"], before)
        self.assertNotIn("v3.7-340", RELEASE_YAML.read_text(encoding="utf-8").split("data_snapshot_version")[1].splitlines()[0])
        # 归档快照不可被当作生产输入发布（版本号不匹配 → 发布失败退出码非零）
        out3 = self.tmp / "out3"
        proc = subprocess.run([sys.executable, str(PUBLISH), "--out", str(out3), "--config", str(cfg2),
                               "--input", str(LEGACY_ARCHIVE), "--allow-dirty"], cwd=str(ROOT),
                              capture_output=True, text=True, timeout=300)
        self.assertNotEqual(proc.returncode, 0, "归档 340 快照被生产发布接受")
        self.assertFalse(out3.exists() and any(out3.iterdir()))

    # ── ⑤ 发布产物价位档、R 档（星级替代口径）、名次与官网 353 款现行输出一致 ──
    def test_release_matches_online_353_output(self):
        doc = self._results()
        rows = doc["results"]
        fx = self.fixture["rows"]
        self.assertEqual(len(rows), len(fx))
        self.assertEqual(self.fixture["online_car_count"], 353)
        self.assertEqual(self.fixture["series_count"], 84)
        self.assertEqual(dict(Counter(r["price_band_id"] for r in rows)), self.fixture["price_band_counts"])
        self.assertEqual(dict(Counter(r["r_band_id"] for r in rows)), self.fixture["r_band_counts"])
        self.assertEqual(dict(Counter(r["r_band"] for r in rows)), {"超值区": 32, "优秀": 37, "正常": 79, "偏低": 89, "低配感": 116})
        for i, (row, want) in enumerate(zip(rows, fx)):
            self.assertEqual(row["id"], want["id"], f"row {i} id")
            self.assertEqual(row["name"], want["name"], f"row {i} name")
            self.assertEqual(row["rank"], want["rank"], f"{row['name']} rank")
            self.assertEqual(row["price_band_id"], want["price_band_id"], f"{row['name']} price_band_id")
            self.assertEqual(row["price_band"], want["price_band"], f"{row['name']} price_band")
            self.assertEqual(row["r_band_id"], want["r_band_id"], f"{row['name']} r_band_id")
            self.assertEqual(row["r_band"], want["r_band"], f"{row['name']} r_band")
            self.assertEqual(row["gate"], want["gate"], f"{row['name']} gate")
            # 发布产物保存未舍入原值：与官网 golden 数值按 1e-6 对账（票 06）
            for key in ("equivalent", "paper_density", "density", "r"):
                self.assertAlmostEqual(row[key], want[key], delta=1e-6, msg=f"{row['name']} {key}")
            self.assertAlmostEqual(row["local_typical_density"], want["local_typical_density"], delta=1e-6, msg=f"{row['name']} local")
            self.assertAlmostEqual(row["vs_same_price"], want["vs_same_price"], delta=1e-6, msg=f"{row['name']} vs")
        # 全榜名次按未舍入 R 降序、R 相等按 id 字典序；是 1..N 的排列
        # 注意：必须用夹具里未舍入的 r（发布产物 r 按 4 位小数展示会制造假并列）
        self.assertEqual([r["rank"] for r in rows], list(range(1, 354)))
        by_rank = sorted(rows, key=lambda r: r["rank"])
        for i, (a, b) in enumerate(zip(by_rank, by_rank[1:])):
            ra, rb = fx[i]["r"], fx[i + 1]["r"]
            if ra == rb:
                self.assertLess(a["id"], b["id"], f"R 并列未按 id 字典序破平局：{a['name']} / {b['name']}")
            else:
                self.assertGreater(ra, rb, f"名次与未舍入 R 降序不符：{a['name']} / {b['name']}")
        # 未舍入 R 完全相等的 4 组并列，按 id 字典序（与官网 cars.sort(key=(-r, id)) 一致）
        ties = [(fx[i]["r"], [r["id"] for r in by_rank[i:i + 2]]) for i in range(352) if fx[i]["r"] == fx[i + 1]["r"]]
        self.assertEqual(len(ties), 4, ties)
        for value, ids in ties:
            self.assertEqual(ids, sorted(ids), f"R={value} 并列组未按 id 字典序：{ids}")
        # 发布产物自校验通过
        proc = subprocess.run([sys.executable, str(PUBLISH), "--verify", str(self.rel)], cwd=str(ROOT),
                              capture_output=True, text=True, timeout=300)
        self.assertEqual(proc.returncode, 0, proc.stderr[-1200:])

    # ── 验证失败场景：篡改排序主字段 / 篡改价位档 / 篡改名次 → verify 非零 ──
    def test_verify_rejects_tampered_caliber_fields(self):
        cases = [("primary_sort", "r"), ("price_band_id", "20to30"), ("rank", 2), ("r_band_id", "super")]
        for i, (key, value) in enumerate(cases):
            with self.subTest(key=key):
                copy = self.tmp / f"tampered-{i}"
                shutil.copytree(self.rel, copy)
                rp = copy / "results.json"
                rp.chmod(0o644)
                doc = json.loads(rp.read_text(encoding="utf-8"))
                if key == "primary_sort":
                    doc[key] = value
                else:
                    doc["results"][0][key] = value
                rp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
                proc = subprocess.run([sys.executable, str(PUBLISH), "--verify", str(copy)], cwd=str(ROOT),
                                      capture_output=True, text=True, timeout=300)
                self.assertNotEqual(proc.returncode, 0, f"篡改 {key} 后 verify 仍通过")


if __name__ == "__main__":
    unittest.main()
