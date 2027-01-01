#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""2027-01-01 扩库（396 款）回归：30 项权重、缺项规则、确定性与排名一致性。"""
import copy
import hashlib
import json
import sys
import unittest
from decimal import Decimal
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
OLD_SNAPSHOT = ROOT / "scoring" / "inputs" / "production-353.yaml"
NEW_SNAPSHOT = ROOT / "scoring" / "inputs" / "production-396-2027-01-01.yaml"
WEIGHTS = ROOT / "scoring" / "config" / "weights" / "v3.7.yaml"
OLD_RELEASE = ROOT / "releases" / "dp-v3.7-freeze-r1"
NEW_RELEASE = ROOT / "releases" / "production-396-2027-01-01"
FROZEN_WEIGHTS_SHA256 = "4c08a29d3f69fa1f3f4a5107406ca012ce6d61e5887b6797e441819039305a4b"

sys.path.insert(0, str(ROOT / "scoring" / "engine"))
from score import load_weights, score_car  # noqa: E402

sys.path.insert(0, str(ROOT / "scoring" / "generator"))
from autofill import score_items  # noqa: E402


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Expansion396Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = yaml.safe_load(OLD_SNAPSHOT.read_text(encoding="utf-8"))
        cls.new = yaml.safe_load(NEW_SNAPSHOT.read_text(encoding="utf-8"))
        cls.weights_raw = yaml.safe_load(WEIGHTS.read_text(encoding="utf-8"))
        cls.weights = load_weights(WEIGHTS)
        cls.old_results = json.loads((OLD_RELEASE / "results.json").read_text(encoding="utf-8"))["results"]
        cls.new_results = json.loads((NEW_RELEASE / "results.json").read_text(encoding="utf-8"))["results"]
        cls.new_manifest = json.loads((NEW_RELEASE / "manifest.json").read_text(encoding="utf-8"))
        cls.old_manifest = json.loads((OLD_RELEASE / "manifest.json").read_text(encoding="utf-8"))
        cls.old_by_id = {str(car["id"]): car for car in cls.old["cars"]}
        cls.new_by_id = {str(car["id"]): car for car in cls.new["cars"]}
        cls.old_row_by_id = {str(row["id"]): row for row in cls.old_results}
        cls.new_row_by_id = {str(row["id"]): row for row in cls.new_results}

    # ── 30 项权重口径冻结 ──
    def test_v37_weights_frozen_at_30_items(self):
        self.assertEqual(self.weights_raw["model_version"], "v3.7")
        self.assertEqual(Decimal(str(self.weights_raw["anchor"])), Decimal("0.27"))
        self.assertEqual(len(self.weights_raw["item_weights"]), 30)
        self.assertEqual(sha256_file(WEIGHTS), FROZEN_WEIGHTS_SHA256)
        self.assertEqual(self.old_manifest["weights_sha256"], FROZEN_WEIGHTS_SHA256)
        self.assertEqual(self.new_manifest["weights_sha256"], FROZEN_WEIGHTS_SHA256)
        self.assertEqual(
            self.new_manifest["weights_sha256"],
            sha256_file(NEW_RELEASE / "weights.yaml"),
        )
        dim_weights = self.weights_raw["dimension_weights"]
        self.assertEqual(len(dim_weights), 7)
        self.assertEqual(sum(Decimal(str(v)) for v in dim_weights.values()), Decimal("100"))
        for dim, total in dim_weights.items():
            items = [
                item
                for code, item in self.weights_raw["item_weights"].items()
                if code.startswith(dim)
            ]
            self.assertEqual(
                sum(Decimal(str(item["weight"])) for item in items),
                Decimal(str(total)),
                f"{dim} 维内 30 项权重合计漂移",
            )

    # ── 缺失值沿用既有中性/披露义务规则 ──
    def test_missing_fields_follow_existing_neutral_and_disclosure_rules(self):
        items, evs = score_items({"bags": None})
        self.assertEqual(len(items), 30)
        self.assertEqual(set(items), set(self.weights_raw["item_weights"]))
        expected = {
            "S1": (3.0, "△"),
            "S2": (2.8, "△"),
            "C1": (2.6, "△"),
            "C2": (1.5, "△"),
            "C3": (2.8, "△"),
            "C6": (2.6, "△"),
            "T1": (2.2, "△"),
            "D3": (1.2, "△"),
            "A2": (1.8, "△"),
            # 时间性缺失类保留中性档，不把缺第三方实测当作产品缺陷
            "C4": (3.0, "△"),
            "D4": (3.5, "△"),
            "D6": (3.0, "△"),
            "F4": (3.5, "△"),
            "P3": (3.0, "△"),
        }
        for code, (value, evidence) in expected.items():
            self.assertEqual(items[code], value, f"{code} 缺失档位被改变")
            self.assertEqual(evs[code], evidence, f"{code} 缺失证据等级被改变")
        for value in items.values():
            self.assertGreaterEqual(value, 0.0)
            self.assertLessEqual(value, 5.0)

    # ── 确定性 ──
    def test_score_items_and_score_car_are_deterministic(self):
        first_items, first_ev = score_items({"bags": None})
        second_items, second_ev = score_items({"bags": None})
        self.assertEqual(first_items, second_items)
        self.assertEqual(first_ev, second_ev)

        car = self.new_by_id["c401"]
        first = score_car(copy.deepcopy(car), self.weights)
        second = score_car(copy.deepcopy(car), self.weights)
        for key in ("equivalent", "paper_density", "density", "r"):
            self.assertEqual(first[key], second[key], f"{key} 重复计算不一致")
        self.assertEqual(first["dims"], second["dims"])

    # ── 原 353 款分数不变，仅总排名因 43 款加入而重排 ──
    def test_existing_353_scores_unchanged_in_396_snapshot(self):
        self.assertEqual(len(self.old["cars"]), 353)
        self.assertEqual(len(self.new["cars"]), 396)
        self.assertTrue(set(self.old_by_id) <= set(self.new_by_id))
        for car_id, old_car in self.old_by_id.items():
            new_car = self.new_by_id[car_id]
            for key in ("trim_slug", "series_slug", "p0", "k", "gate", "items", "ev", "k_clause"):
                self.assertEqual(old_car.get(key), new_car.get(key), f"{car_id}.{key} 被改动")
            old_scored = score_car(copy.deepcopy(old_car), self.weights)
            new_scored = score_car(copy.deepcopy(new_car), self.weights)
            for key in ("equivalent", "paper_density", "density", "r"):
                self.assertEqual(old_scored[key], new_scored[key], f"{car_id}.{key} 扩库后漂移")
            self.assertEqual(old_scored["dims"], new_scored["dims"], f"{car_id} 维度分漂移")

            old_row = self.old_row_by_id[car_id]
            new_row = self.new_row_by_id[car_id]
            for key in ("equivalent", "density", "r"):
                self.assertAlmostEqual(
                    old_row[key], new_row[key], places=12, msg=f"{car_id} release {key} 漂移"
                )
            for dim, value in old_row["dims"].items():
                self.assertAlmostEqual(
                    value,
                    new_row["dims"][dim],
                    places=12,
                    msg=f"{car_id} release {dim} 维度分漂移",
                )

    def test_full_ranking_is_1_to_396_by_r_desc_then_id(self):
        rows = self.new_results
        self.assertEqual(len(rows), 396)
        self.assertEqual(len({str(row["id"]) for row in rows}), 396)
        ranks = sorted(int(row["rank"]) for row in rows)
        self.assertEqual(ranks, list(range(1, 397)))
        expected_order = [
            str(row["id"])
            for row in sorted(rows, key=lambda row: (-row["r"], str(row["id"])))
        ]
        actual_order = [str(row["id"]) for row in sorted(rows, key=lambda row: row["rank"])]
        self.assertEqual(actual_order, expected_order)
        # 名次与 R 降序一致（同 R 时由 id 字典序破平局）
        by_rank = sorted(rows, key=lambda row: row["rank"])
        for previous, current in zip(by_rank, by_rank[1:]):
            self.assertGreaterEqual(previous["r"], current["r"])
            if previous["r"] == current["r"]:
                self.assertLess(str(previous["id"]), str(current["id"]))

    def test_new_43_trims_are_complete_and_sourced(self):
        added = [car for car in self.new["cars"] if str(car["id"]) not in self.old_by_id]
        self.assertEqual(len(added), 43)
        self.assertEqual({str(car["id"]) for car in added}, {f"c{n}" for n in range(401, 444)})
        self.assertEqual(len({car["series_slug"] for car in added}), 9)
        old_series = {car["series_slug"] for car in self.old["cars"]}
        self.assertFalse({car["series_slug"] for car in added} & old_series)
        weight_keys = set(self.weights_raw["item_weights"])
        for car in added:
            self.assertEqual(set(car["items"]), weight_keys, f"{car['id']} 未覆盖 30 项")
            self.assertEqual(set(car["ev"]), weight_keys, f"{car['id']} 缺证据等级")
            for value in car["items"].values():
                self.assertGreaterEqual(value, 0.0)
                self.assertLessEqual(value, 5.0)
            self.assertEqual(car["data_point"], "2027-01-01")
            self.assertTrue(any(
                str(url).startswith("https://car.autohome.com.cn/config/series/")
                for url in car["evidence"]
            ), f"{car['id']} 缺少公开配置页来源")
            self.assertTrue(any(
                "data/sources/autohome/2027-01-01/" in str(url) for url in car["evidence"]
            ), f"{car['id']} 缺少原始响应快照")
            self.assertIn(str(car["id"]), self.new_row_by_id)

        self.assertEqual(self.new_manifest["car_count"], 396)
        self.assertEqual(self.new_manifest["series_count"], 93)
        self.assertEqual(self.new_manifest["item_detail_car_count"], 380)


if __name__ == "__main__":
    unittest.main()
