#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阶段二算法准出契约测试（对照 docs/implementation-architecture.md 附录 A）。

接缝：全部经公开入口（publish.py --verify、score.py CLI、engine.score_car 公共函数）
与已提交 release / provenance 产物校验；不改动仓库内不可变 release。

覆盖：
1. 冻结 release 身份哈希、lock 对齐与 --verify 通过；
2. 337/16 精确缺项名单与 rank 连续性、16 款结果行不伪造逐项分、CRITIC 337 行 id 集合逐车一致；
3. 8 款 k!=1 绑定 active 条款、K3=not_landed 且 k3 恒为 0；
4. --verify 对删除条款绑定 / 停用条款 / 激活 K3 / 注入一致 k3 / 哈希篡改五类篡改失败关闭；
5. K3 在 engine score_car 逐车注入与 score.py CLI 全量批算下密度/R/维度/R 档完全不变；
6. 权重/K 规则摘要与维度合计守恒（Decimal 精确 100、anchor 0.27 冻结）。
"""
import hashlib
import json
import math
import shutil
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
PUBLISH = ROOT / "scoring" / "release" / "publish.py"
SCORE_CLI = ROOT / "scoring" / "engine" / "score.py"
RELEASE_DIR = ROOT / "releases" / "dp-v3.7-freeze-r1"
PROVENANCE_PATH = ROOT / "scoring" / "verification" / "critic-v37-provenance.json"
SNAPSHOT_PATH = ROOT / "scoring" / "inputs" / "production-353.yaml"
K_RULES_PATH = ROOT / "scoring" / "config" / "k-rules.yaml"
W37_PATH = ROOT / "scoring" / "config" / "weights" / "v3.7.yaml"

sys.path.insert(0, str(ROOT / "scoring" / "engine"))
import score as engine_score  # noqa: E402

# 本组契约冻结的是 353 快照发布（历史只读 release）。web/release-lock.json 会随
# 新快照推进（当前已指向 production-396-2027-01-01），因此这里固定历史锁，
# 避免“新快照上线后旧契约跟着漂移”的伪通过。新快照由 test_expansion_396 守住。
LOCK = {
    "release_id": "dp-v3.7-freeze-r1",
    "baseline_version": "local-baseline-v1",
    "data_snapshot_version": "production-353-2026-12-05",
    "results_sha256": "aeb24f670957b798a838b9dce9a1d239ea41c3b34cd1fdf3434614a808dffc8e",
    "weights_sha256": "4c08a29d3f69fa1f3f4a5107406ca012ce6d61e5887b6797e441819039305a4b",
    "k_rules_sha256": "49c9ffb79dd67e59b4f89e5dac24c2fbe2a4e30a87b4e4bd841e0b7a217f2a7f",
    "dataset_snapshot_sha256": "2525e60f46b1a06bbf629c9e024dc4e9fd3f170206dbd963b10f4f3d49e06308",
}
RELEASE_ID = LOCK["release_id"]

FROZEN_RESULTS_SHA256 = "aeb24f670957b798a838b9dce9a1d239ea41c3b34cd1fdf3434614a808dffc8e"
FROZEN_MATRIX_SHA256 = "e0e6dc218b3ef6142003ae2d93107bc7b6bb513b07f9a51da9a65ad2549b1903"

EXPECTED_16_MISSING = {
    "songpro-133jinqu",
    "galaxy-e8-2wd-longteng",
    "lafa5-515max",
    "xingyuan-310xiangwang",
    "xingyuan-310chengfeng",
    "xingyuan-410xiangwang",
    "xingyuan-480tansuo",
    "xingyuan-480tansuojia",
    "shenlan-l06-670max",
    "shenlan-l06-560ultra-laser",
    "shenlan-l06-670ultra-laser2",
    "shenlan-l06-560ultrajia-laser",
    "yuanplus-2025-zhijia-clearance",
    "mg4-2026-clearance-batch",
    "shenlan-s05-520changxiang",
    "galaxy-e5-2026-clearance",
}

EXPECTED_NON_UNIT_K_IDS = {"c09", "c17", "c18", "c21", "c25", "c29", "c32", "c48"}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run_verify(release_dir: Path):
    return subprocess.run(
        [sys.executable, str(PUBLISH), "--verify", str(release_dir)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=120,
    )


def copy_release_for_tamper(tmp: Path, case: str) -> Path:
    """复制到 <case>/<release_id>：目录名必须等于 release_id，避免因目录名不符而误判通过。"""
    dest = tmp / case / RELEASE_ID
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(RELEASE_DIR, dest)
    for p in dest.rglob("*"):
        try:
            p.chmod(0o755 if p.is_dir() else 0o644)
        except OSError:
            pass
    return dest


def sync_manifest_hashes(release_dir: Path) -> None:
    mpath = release_dir / "manifest.json"
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    manifest["results_sha256"] = sha256_file(release_dir / "results.json")
    manifest["dataset_snapshot_sha256"] = sha256_file(release_dir / "snapshot.yaml")
    manifest["weights_sha256"] = sha256_file(release_dir / "weights.yaml")
    manifest["k_rules_sha256"] = sha256_file(release_dir / "k-rules.yaml")
    mpath.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


class Phase2AlgoContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot = yaml.safe_load(SNAPSHOT_PATH.read_text(encoding="utf-8"))
        cls.w37_raw = yaml.safe_load(W37_PATH.read_text(encoding="utf-8"))
        cls.engine_w = engine_score.load_weights(W37_PATH)
        cls.manifest = json.loads((RELEASE_DIR / "manifest.json").read_text(encoding="utf-8"))
        cls.results_doc = json.loads((RELEASE_DIR / "results.json").read_text(encoding="utf-8"))
        cls.rows = cls.results_doc["results"]
        cls.prov = json.loads(PROVENANCE_PATH.read_text(encoding="utf-8"))
        cls.k_rules = yaml.safe_load(K_RULES_PATH.read_text(encoding="utf-8"))

    def setUp(self):
        self.__class__.tmp = Path(tempfile.mkdtemp(prefix="phase2-algo-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ── 1. 冻结身份与发布锁对齐 ────────────────────────────────────────────
    def test_frozen_release_hashes_and_lock_alignment(self):
        m = self.manifest
        self.assertEqual(m["release_id"], RELEASE_ID)
        self.assertEqual(m["model_version"], "v3.7")
        self.assertEqual(m["baseline_version"], LOCK["baseline_version"])
        self.assertEqual(m["data_snapshot_version"], LOCK["data_snapshot_version"])
        self.assertEqual(m["release_id"], RELEASE_DIR.name)
        for key in ("results_sha256", "weights_sha256", "k_rules_sha256", "dataset_snapshot_sha256"):
            self.assertEqual(m[key], LOCK[key], f"manifest.{key} 与 web/release-lock.json 不一致")
        actual_results_sha = sha256_file(RELEASE_DIR / "results.json")
        self.assertEqual(actual_results_sha, m["results_sha256"])
        self.assertEqual(actual_results_sha, FROZEN_RESULTS_SHA256)
        proc = run_verify(RELEASE_DIR)
        self.assertEqual(proc.returncode, 0, f"publish.py --verify 失败：{proc.stderr[-800:]}")

    # ── 2. 337/16 覆盖与规范矩阵 ───────────────────────────────────────────
    def test_337_and_16_coverage_and_exact_id_set_alignment(self):
        cars = self.snapshot["cars"]
        self.assertEqual(len(cars), 353)
        ids_all = {str(c["id"]) for c in cars}
        self.assertEqual(len(ids_all), 353, "353 款 id 存在重复")

        with_items = {str(c["id"]) for c in cars if c.get("items")}
        missing_ids = {str(c["id"]) for c in cars if not c.get("items")}
        missing_slugs = {str(c["trim_slug"]) for c in cars if not c.get("items")}
        self.assertEqual(len(with_items), 337)
        self.assertEqual(len(missing_ids), 16)
        self.assertEqual(missing_slugs, EXPECTED_16_MISSING, f"16 款缺项名单漂移：{missing_slugs ^ EXPECTED_16_MISSING}")

        rows_meta = {str(r["id"]): r for r in self.rows}
        self.assertEqual(set(rows_meta.keys()), ids_all)
        for car in cars:
            row = rows_meta[str(car["id"])]
            if not car.get("items"):
                self.assertNotIn("items", row, f"缺项车型 {car['id']} 在 results 中被伪造了逐项分")
                self.assertEqual(row["k3"], 0.0, f"缺项车型 {car['id']} 的 k3 应为 0")
            else:
                self.assertEqual(len(car["items"]), 30, f"{car['id']} 逐项数≠30")
        self.assertEqual(self.manifest["car_count"], 353)
        self.assertEqual(self.manifest["item_detail_car_count"], 337)

        # CRITIC 规范矩阵：按 id 升序、30 项 v3.7 顺序，独立重算哈希并对齐冻结常量
        doc = self.prov
        self.assertEqual(doc["n_cars"], 337)
        self.assertEqual(doc["n_items"], 30)
        items_order = doc["items_order"]
        self.assertEqual(len(items_order), 30)
        matrix_rows = []
        for car in sorted((c for c in cars if c.get("items")), key=lambda c: str(c["id"])):
            vals = [float(car["items"][k]) for k in items_order]
            self.assertTrue(all(math.isfinite(v) and 1.0 <= v <= 5.0 for v in vals), f"{car['id']} 含非有限或越界值")
            matrix_rows.append([str(car["id"]), vals])
        payload = json.dumps(matrix_rows, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        matrix_sha = hashlib.sha256(payload).hexdigest()
        self.assertEqual(matrix_sha, FROZEN_MATRIX_SHA256)
        self.assertEqual(matrix_sha, doc["provenance"]["matrix_sha256"])
        row_ids = {r[0] for r in matrix_rows}
        self.assertEqual(len(row_ids), 337)
        self.assertEqual(row_ids, with_items, "CRITIC 337 行 id 集合 ≠ 带逐项分明细车型 id 集合")
        self.assertEqual(ids_all - row_ids, missing_ids)

        ranks = [r["rank"] for r in self.rows]
        self.assertEqual(sorted(ranks), list(range(1, 354)))
        for row in self.rows:
            self.assertIn("k3", row)
            self.assertEqual(row["k3"], 0.0, f"{row['id']} 的 k3 必须为 0（K3 not_landed）")

    # ── 3. 8 款 k != 1 条款绑定 ────────────────────────────────────────────
    def test_eight_non_unit_k_bound_to_active_clauses(self):
        eff = self.manifest["k_effective"]
        self.assertEqual(len(eff), 353)
        clauses = self.k_rules["clauses"]
        non_unit = [e for e in eff if abs(float(e["k"]) - 1.0) > 1e-12]
        self.assertEqual({e["id"] for e in non_unit}, EXPECTED_NON_UNIT_K_IDS, "8 款 k≠1 名单漂移")
        self.assertEqual(len(non_unit), 8)
        for entry in non_unit:
            clause_id = entry.get("k_clause")
            self.assertIsNotNone(clause_id, f"{entry['id']} 缺 k_clause 绑定")
            self.assertIn(clause_id, clauses)
            self.assertEqual(clauses[clause_id].get("status"), "active", f"{entry['id']} 的条款 {clause_id} 非 active")

        for car in self.snapshot["cars"]:
            k = float(car.get("k", 1.0) or 1.0)
            clause_id = car.get("k_clause")
            if clause_id is not None:
                self.assertIn(clause_id, clauses, f"{car['id']} 绑定未知条款 {clause_id}")
            if abs(k - 1.0) > 1e-12:
                self.assertTrue(clause_id, f"{car['id']} k={k} 但缺少 k_clause")
                self.assertEqual(clauses[clause_id].get("status"), "active", f"{car['id']} 条款未生效")
        self.assertEqual(clauses["K3"].get("status"), "not_landed", "K3 必须保持 not_landed")

        rel_kr = yaml.safe_load((RELEASE_DIR / "k-rules.yaml").read_text(encoding="utf-8"))
        self.assertEqual(rel_kr["clauses"]["K3"]["status"], "not_landed")
        self.assertEqual(sha256_file(RELEASE_DIR / "k-rules.yaml"), self.manifest["k_rules_sha256"])

    # ── 4. --verify 负向篡改（必须因对应原因失败，而非目录名不符） ──────────
    def test_verify_fails_closed_on_tampered_k_clause_k3_and_hashes(self):
        cases = {}

        # (a) 快照与结果「一致地」删除 c09 的 k_clause 绑定（哈希同步更新）→ 必须由绑定校验拦住
        d = copy_release_for_tamper(self.tmp, "drop_binding")
        snap = yaml.safe_load((d / "snapshot.yaml").read_text(encoding="utf-8"))
        res = json.loads((d / "results.json").read_text(encoding="utf-8"))
        for car in snap["cars"]:
            if car["id"] == "c09":
                car.pop("k_clause", None)
        for row in res["results"]:
            if row["id"] == "c09":
                row["k_clause"] = None
        (d / "snapshot.yaml").write_text(yaml.safe_dump(snap, allow_unicode=True, sort_keys=False), encoding="utf-8")
        (d / "results.json").write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        sync_manifest_hashes(d)
        cases["drop_binding"] = (d, "k_clause")

        # (b) 停用被绑定的 active 条款 K1b（哈希同步更新）→ 必须由绑定校验拦住
        d = copy_release_for_tamper(self.tmp, "deactivate_clause")
        kr = yaml.safe_load((d / "k-rules.yaml").read_text(encoding="utf-8"))
        kr["clauses"]["K1b"]["status"] = "not_landed"
        (d / "k-rules.yaml").write_text(yaml.safe_dump(kr, allow_unicode=True, sort_keys=False), encoding="utf-8")
        sync_manifest_hashes(d)
        cases["deactivate_clause"] = (d, "状态不是 active")

        # (c) 把 K3 从 not_landed 改成 active（哈希同步更新）→ 必须由 K3 未落地约束拦住
        d = copy_release_for_tamper(self.tmp, "activate_k3")
        kr = yaml.safe_load((d / "k-rules.yaml").read_text(encoding="utf-8"))
        kr["clauses"]["K3"]["status"] = "active"
        (d / "k-rules.yaml").write_text(yaml.safe_dump(kr, allow_unicode=True, sort_keys=False), encoding="utf-8")
        sync_manifest_hashes(d)
        cases["activate_k3"] = (d, "K3 必须为 not_landed")

        # (d) 快照与结果一致注入非零 k3（哈希同步更新）→ 必须由 k3 恒 0 约束拦住
        d = copy_release_for_tamper(self.tmp, "inject_k3")
        snap = yaml.safe_load((d / "snapshot.yaml").read_text(encoding="utf-8"))
        res = json.loads((d / "results.json").read_text(encoding="utf-8"))
        for car in snap["cars"]:
            if car["id"] == "c09":
                car["k3"] = 0.42
        for row in res["results"]:
            if row["id"] == "c09":
                row["k3"] = 0.42
        (d / "snapshot.yaml").write_text(yaml.safe_dump(snap, allow_unicode=True, sort_keys=False), encoding="utf-8")
        (d / "results.json").write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        sync_manifest_hashes(d)
        cases["inject_k3"] = (d, "k3")

        # (e) 仅篡改 results.json 不改 manifest 哈希 → 必须由摘要校验拦住
        d = copy_release_for_tamper(self.tmp, "hash_tamper")
        raw = (d / "results.json").read_bytes()
        (d / "results.json").write_bytes(raw + b" ")
        cases["hash_tamper"] = (d, "哈希不一致")

        for name, (release_dir, needle) in cases.items():
            with self.subTest(case=name):
                proc = run_verify(release_dir)
                self.assertNotEqual(proc.returncode, 0, f"{name} 篡改后 --verify 仍通过：{proc.stdout[-300:]}")
                self.assertNotIn("release_id 与目录名不一致", proc.stderr, "失败原因不应是目录名不符")
                self.assertIn(needle, proc.stderr, f"{name} 未命中预期失败原因 {needle!r}：{proc.stderr[-400:]}")

    # ── 5. K3 注入不变性（逐车 + 全量 CLI 批算） ──────────────────────────
    def test_k3_engine_injection_invariant_across_full_353_population(self):
        checked = 0
        for car in self.snapshot["cars"]:
            base = engine_score.score_car(dict(car), self.engine_w)
            for injected in (-0.35, 0.25, 1.0, -1.0, 100.0):
                mutated = dict(car)
                mutated["k3"] = injected
                out = engine_score.score_car(mutated, self.engine_w)
                self.assertEqual(out["k3"], injected, "k3 仅应作为兼容字段透传")
                for key in ("k", "dims", "equivalent", "paper_density", "density", "r", "gate"):
                    self.assertEqual(out[key], base[key], f"{car['id']} 注入 k3={injected} 改变了 {key}")
                checked += 1
        self.assertEqual(checked, 353 * 5)

    def test_k3_cli_batch_invariance_including_r_band_and_percentile(self):
        base_in = self.tmp / "base.yaml"
        inj_in = self.tmp / "k3-injected.yaml"
        base_json = self.tmp / "base.json"
        inj_json = self.tmp / "k3-injected.json"
        base_in.write_text(SNAPSHOT_PATH.read_text(encoding="utf-8"), encoding="utf-8")
        doc = yaml.safe_load(SNAPSHOT_PATH.read_text(encoding="utf-8"))
        for car in doc["cars"]:
            car["k3"] = 0.42
        inj_in.write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
        for src, dst in ((base_in, base_json), (inj_in, inj_json)):
            proc = subprocess.run(
                [sys.executable, str(SCORE_CLI), "--input", str(src), "--weights", str(W37_PATH), "--json", str(dst)],
                cwd=str(ROOT), capture_output=True, text=True, timeout=180,
            )
            self.assertEqual(proc.returncode, 0, f"score.py CLI 失败：{proc.stderr[-400:]}")
        base_rows = json.loads(base_json.read_text(encoding="utf-8"))
        inj_rows = json.loads(inj_json.read_text(encoding="utf-8"))
        self.assertEqual(len(base_rows), 353)
        self.assertEqual(len(inj_rows), 353)
        for b, i in zip(base_rows, inj_rows):
            self.assertEqual(i["k3"], 0.42)
            b2 = {k: v for k, v in b.items() if k != "k3"}
            i2 = {k: v for k, v in i.items() if k != "k3"}
            self.assertEqual(b2, i2, f"{b['name']} k3 注入改变了批算输出（含 r_band / pct）")

    # ── 6. 权重与 K 规则摘要守恒 ───────────────────────────────────────────
    def test_weight_and_k_rule_summary_integrity(self):
        item_w = self.w37_raw["item_weights"]
        dim_w = self.w37_raw["dimension_weights"]
        self.assertEqual(sum(Decimal(str(v["weight"])) for v in item_w.values()), Decimal("100"))
        for dim, val in dim_w.items():
            sub = sum(Decimal(str(v["weight"])) for k, v in item_w.items() if k.startswith(dim))
            self.assertEqual(sub, Decimal(str(val)), f"{dim} 维内项权重合计 ≠ 维度权重")
        self.assertEqual(Decimal(str(self.w37_raw["anchor"])), Decimal("0.27"))
        self.assertEqual(self.k_rules["clauses"]["K3"]["status"], "not_landed")

        # release 内 weights/k-rules 与 manifest 哈希一致
        self.assertEqual(sha256_file(RELEASE_DIR / "weights.yaml"), self.manifest["weights_sha256"])
        self.assertEqual(sha256_file(RELEASE_DIR / "k-rules.yaml"), self.manifest["k_rules_sha256"])
        self.assertEqual(self.manifest["weights_sha256"], LOCK["weights_sha256"])
        self.assertEqual(self.manifest["k_rules_sha256"], LOCK["k_rules_sha256"])


if __name__ == "__main__":
    unittest.main()
