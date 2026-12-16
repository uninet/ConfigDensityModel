#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""发布门禁与 golden 全量对账（实施票 06）验收测试。

唯一接缝：运行发布流水线 CLI → 读发布产物；对账门禁通过 scoring/release/reconcile.py CLI（发布/对账入口）断言。
不 import publish / reconcile / engine 内部函数；期望值取自官网 golden 夹具 online-production-353.json。
"""
import copy
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
PUBLISH = ROOT / "scoring" / "release" / "publish.py"
RECONCILE = ROOT / "scoring" / "release" / "reconcile.py"
GOLDEN = ROOT / "scoring" / "tests" / "fixtures" / "online-production-353.json"
SNAPSHOT = ROOT / "scoring" / "inputs" / "production-353.yaml"


def _rmtree_readonly(path):
    for p in Path(path).rglob("*"):
        try:
            p.chmod(0o644 if p.is_file() else 0o755)
        except OSError:
            pass
    shutil.rmtree(path, ignore_errors=True)


class ReconcileGateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="dp-reconcile-test-"))
        cls.golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
        cls.snapshot = yaml.safe_load(SNAPSHOT.read_text(encoding="utf-8"))
        cls._n = 0
        out = cls.tmp / "base-out"
        cfg = cls.tmp / "base-release.yaml"
        cfg.write_text(yaml.safe_dump({
            "release_id": "test-gate-base",
            "baseline_version": "local-baseline-v1",
            "data_snapshot_version": "production-353-2026-12-05",
            "price_check_date": "2026-12-05",
        }, allow_unicode=True, sort_keys=False), encoding="utf-8")
        cls.base_proc = subprocess.run([sys.executable, str(PUBLISH), "--out", str(out), "--config", str(cfg),
                                        "--allow-dirty"], cwd=str(ROOT), capture_output=True, text=True, timeout=300)
        cls.rel = out / "test-gate-base"

    @classmethod
    def tearDownClass(cls):
        _rmtree_readonly(cls.tmp)

    def setUp(self):
        self.assertEqual(self.base_proc.returncode, 0,
                         f"基线发布失败：\n{self.base_proc.stdout[-1500:]}\n{self.base_proc.stderr[-1500:]}")

    # ── helpers ──
    def _run(self, *args):
        return subprocess.run([sys.executable, str(*args[:1]), *map(str, args[1:])], cwd=str(ROOT),
                              capture_output=True, text=True, timeout=300)

    def _reconcile(self, target, golden=None):
        args = [RECONCILE, "--release", target]
        if golden is not None:
            args += ["--golden", golden]
        return self._run(*args)

    def _publish(self, golden=None, input_path=None, extra=()):
        type(self)._n += 1
        tag = f"{self._testMethodName[:26]}-{self._n}"
        cfg = self.tmp / f"{tag}-release.yaml"
        cfg.write_text(yaml.safe_dump({
            "release_id": f"test-gate-{tag}",
            "baseline_version": "local-baseline-v1",
            "data_snapshot_version": "production-353-2026-12-05",
            "price_check_date": "2026-12-05",
        }, allow_unicode=True, sort_keys=False), encoding="utf-8")
        out = self.tmp / f"{tag}-out"
        args = [PUBLISH, "--out", out, "--config", cfg, "--allow-dirty"]
        if input_path is not None:
            args += ["--input", input_path]
        if golden is not None:
            args += ["--golden", golden]
        args += list(extra)
        proc = self._run(*args)
        return proc, out, out / f"test-gate-{tag}"

    def _tampered_results(self, mutate, tag):
        '复制基线 results.json 到临时目录并施加 mutate(doc)；返回 results.json 路径（仅文件，不带 manifest → 走逐字段对账）。'
        type(self)._n += 1
        d = self.tmp / f"tamper-{tag}-{self._n}"
        d.mkdir()
        doc = json.loads((self.rel / "results.json").read_text(encoding="utf-8"))
        mutate(doc)
        rp = d / "results.json"
        rp.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        # 同步同目录 manifest 的 results_sha256（完整性校验通过）→ 继续走逐字段对账断言
        m = json.loads((self.rel / "manifest.json").read_text(encoding="utf-8"))
        m["results_sha256"] = hashlib.sha256(rp.read_bytes()).hexdigest()
        (d / "manifest.json").write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
        return rp

    def _assert_gate_fails_naming(self, proc, *needles):
        self.assertNotEqual(proc.returncode, 0, f"gate 应失败：\nSTDOUT:{proc.stdout[-800:]}\nSTDERR:{proc.stderr[-800:]}")
        for needle in needles:
            self.assertIn(needle, proc.stderr, f"失败信息应包含 {needle!r}：\n{proc.stderr[-1200:]}")

    # ── ① 官网 353 全量 golden 逐车比对全部通过 ──
    def test_golden_353_full_reconcile_passes(self):
        self.assertEqual(self.golden["online_car_count"], 353)
        self.assertEqual(len(self.golden["rows"]), 353)
        # 对账入口接受发布目录
        proc = self._reconcile(self.rel)
        self.assertEqual(proc.returncode, 0, f"对账应通过：{proc.stderr[-1500:]}")
        self.assertIn("353", proc.stdout)
        # 对账入口也接受 results.json 文件路径
        proc2 = self._reconcile(self.rel / "results.json")
        self.assertEqual(proc2.returncode, 0, proc2.stderr[-1500:])
        # 发布产物行数/车型与 golden 一一对应（353 款）
        doc = json.loads((self.rel / "results.json").read_text(encoding="utf-8"))
        self.assertEqual(len(doc["results"]), 353)
        self.assertEqual([r["id"] for r in doc["results"]], [g["id"] for g in self.golden["rows"]])

    # ── ② 数值容差取 1e-6 与页面显示精度更严者 ──
    def test_tolerance_is_1e_6_or_tighter_than_display_precision(self):
        numeric = ("paper_density", "density", "local_typical_density", "vs_same_price", "r", "equivalent")
        # 发布产物保存未舍入原值：与 golden 未舍入值的逐车最大差远小于 1e-6
        doc = json.loads((self.rel / "results.json").read_text(encoding="utf-8"))
        by = {r["id"]: r for r in doc["results"]}
        for key in numeric:
            worst = max(abs(by[g["id"]][key] - g[key]) for g in self.golden["rows"])
            self.assertLessEqual(worst, 1e-6, f"{key} 与官网最大差 {worst} 超出 1e-6")
        fx = self.golden["rows"]
        # 超出 1e-6 → 不一致
        for key in numeric:
            def mutate(d, key=key):
                d["results"][0][key] = fx[0][key] + 1.1e-6
            rp = self._tampered_results(mutate, f"over-{key}")
            proc = self._reconcile(rp)
            self._assert_gate_fails_naming(proc, fx[0]["id"], key)
        # 容差边界内（+0.9e-6 < 1e-6）→ 通过；每个数值字段都验证边界两侧
        for key in numeric:
            def within(d, key=key):
                d["results"][0][key] = fx[0][key] + 0.9e-6
            proc = self._reconcile(self._tampered_results(within, f"within-{key}"))
            self.assertEqual(proc.returncode, 0, f"{key} +0.9e-6 应通过：" + proc.stderr[-1200:])
        # 贴近边界（+0.999999e-6）通过；刚越过 +1.000001e-6 失败（避免浮点加法误差）
        def at_edge(d):
            d["results"][2]["density"] = fx[2]["density"] + 0.999999e-6
        proc = self._reconcile(self._tampered_results(at_edge, "edge"))
        self.assertEqual(proc.returncode, 0, proc.stderr[-1200:])
        def past_edge(d):
            d["results"][2]["density"] = fx[2]["density"] + 1.000001e-6
        proc = self._reconcile(self._tampered_results(past_edge, "past-edge"))
        self._assert_gate_fails_naming(proc, fx[2]["id"], "density")

    # ── ② 精确字段与名次逐车比对：任一不一致 → 非零 ──
    def test_exact_fields_and_rank_are_compared_per_car(self):
        fx = self.golden["rows"]
        cases = [
            ("price_band_id", lambda d: d["results"][0].__setitem__("price_band_id", "20to30")),
            ("price_band", lambda d: d["results"][0].__setitem__("price_band", "20 – 30 万")),
            ("r_band_id", lambda d: d["results"][0].__setitem__("r_band_id", "floor")),
            ("r_band", lambda d: d["results"][0].__setitem__("r_band", "低配感")),
            ("gate", lambda d: d["results"][0].__setitem__("gate", "✅")),
            ("rank", lambda d: d["results"][0].__setitem__("rank", 2)),
        ]
        for field, mutate in cases:
            with self.subTest(field=field):
                proc = self._reconcile(self._tampered_results(mutate, field))
                self._assert_gate_fails_naming(proc, fx[0]["id"], field)
        # 名次互换（两车 rank 对调）→ 逐车名次比对捕获
        def swap(d):
            a, b = d["results"][10], d["results"][11]
            a["rank"], b["rank"] = b["rank"], a["rank"]
        proc = self._reconcile(self._tampered_results(swap, "swap"))
        self._assert_gate_fails_naming(proc, fx[10]["id"], "rank")

    # ── ②③ 任一字段不一致 / 缺车 / 多车 → 阻断（非零） ──
    def test_missing_or_extra_car_blocks(self):
        fx = self.golden["rows"]
        def drop(d):
            d["results"].pop(5)
        proc = self._reconcile(self._tampered_results(drop, "drop"))
        self._assert_gate_fails_naming(proc, fx[5]["id"])
        def dup(d):
            d["results"][1]["id"] = d["results"][0]["id"]
        proc = self._reconcile(self._tampered_results(dup, "dup"))
        self._assert_gate_fails_naming(proc, "id 重复", fx[0]["id"])

    # ── ③ 发布流水线：golden 对账不通过 → 阻断发布、非零、不产出可用产物 ──
    def test_publish_blocked_when_golden_mismatches(self):
        fx = self.golden["rows"]
        bad = copy.deepcopy(self.golden)
        bad["rows"][0]["density"] = fx[0]["density"] + 1e-5
        bad_path = self.tmp / "golden-bad-density.json"
        bad_path.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
        proc, out, rel = self._publish(golden=bad_path)
        self.assertNotEqual(proc.returncode, 0, "golden 夹具与官方摘要不一致仍发布成功")
        self.assertFalse(out.exists() and any(out.iterdir()), "门禁失败不应留下可用产物或暂存目录")
        self.assertIn("夹具", proc.stderr)
        # 名次不一致（互换两车 rank）同样阻断
        bad2 = copy.deepcopy(self.golden)
        bad2["rows"][10]["rank"], bad2["rows"][11]["rank"] = bad2["rows"][11]["rank"], bad2["rows"][10]["rank"]
        bad2_path = self.tmp / "golden-bad-rank.json"
        bad2_path.write_text(json.dumps(bad2, ensure_ascii=False), encoding="utf-8")
        proc2, out2, _ = self._publish(golden=bad2_path)
        self.assertNotEqual(proc2.returncode, 0, "改过的 golden 夹具（无论数值还是名次）都应被摘要绑定拦截")
        self.assertFalse(out2.exists() and any(out2.iterdir()))
        # 伪造夹具路径即使内容完整也会被摘要绑定拦截
        forged = copy.deepcopy(self.golden)
        forged_path = self.tmp / "golden-forged-but-unchanged.json"
        forged_path.write_text(json.dumps(forged, ensure_ascii=False), encoding="utf-8")
        proc3, out3, _ = self._publish(golden=forged_path)
        self.assertNotEqual(proc3.returncode, 0, "非官方摘要的夹具不得作为 oracle")

    def test_publish_blocked_when_golden_file_missing(self):
        proc, out, rel = self._publish(golden=self.tmp / "no-such-golden.json")
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse(out.exists() and any(out.iterdir()), "golden 缺失不应留下可用产物")

    # ── ①③ 生产快照的默认发布自动带上 golden 门禁（无需传 --golden） ──
    def test_default_production_publish_runs_golden_gate(self):
        self.assertEqual(self.snapshot["snapshot_id"], "production-353-2026-12-05")
        # 默认发布成功（置顶 golden 全量通过）
        proc, out, rel = self._publish()
        self.assertEqual(proc.returncode, 0, f"默认发布应通过对账：{proc.stderr[-1500:]}")
        self.assertEqual(self._reconcile(rel).returncode, 0)
        # 篡改发布产物（目录模式）：哈希与 manifest 不一致 → 对账失败
        copy_dir = self.tmp / "tampered-dir-hash"
        if copy_dir.exists():
            _rmtree_readonly(copy_dir)
        shutil.copytree(self.rel, copy_dir)
        rp = copy_dir / "results.json"
        copy_dir.chmod(0o755)
        rp.chmod(0o644)
        doc = json.loads(rp.read_text(encoding="utf-8"))
        doc["results"][3]["density"] = doc["results"][3]["density"] + 1e-6
        rp.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        proc_t = self._reconcile(copy_dir)
        self._assert_gate_fails_naming(proc_t, "哈希")

    # ── ③ 非生产快照只在开发期 --allow-dirty 下发布；显式 --golden 时仍受门禁约束 ──
    def test_non_production_snapshot_requires_dev_flag_and_explicit_golden_still_gates(self):
        cars = [copy.deepcopy(self.snapshot["cars"][0]), copy.deepcopy(self.snapshot["cars"][1])]
        snap = self.tmp / "tiny-snapshot.yaml"
        snap.write_text(yaml.safe_dump({"cars": cars}, allow_unicode=True, sort_keys=False), encoding="utf-8")
        # 无 --allow-dirty：非生产快照被拒绝，不产出产物
        type(self)._n += 1
        cfg = self.tmp / f"tiny-cfg-{self._n}.yaml"
        cfg.write_text(yaml.safe_dump({
            "release_id": f"test-tiny-{self._n}",
            "baseline_version": "local-baseline-v1",
            "data_snapshot_version": "test-snapshot-2026-12-16",
            "price_check_date": "2026-12-05",
        }, allow_unicode=True, sort_keys=False), encoding="utf-8")
        out = self.tmp / f"tiny-out-{self._n}"
        proc = self._run(PUBLISH, "--out", out, "--config", cfg, "--input", snap)
        self.assertNotEqual(proc.returncode, 0, "非生产快照不得在无 --allow-dirty 时发布")
        self.assertFalse(out.exists() and any(out.iterdir()))
        # 开发期 --allow-dirty 但显式 --golden：两车快照对不上 353 款 golden → 阻断
        proc2 = self._run(PUBLISH, "--out", out, "--config", cfg, "--input", snap, "--allow-dirty", "--golden", GOLDEN)
        self.assertNotEqual(proc2.returncode, 0, "显式 --golden 时对账不通过应阻断")
        self.assertFalse(out.exists() and any(out.iterdir()))
        # 开发期 --allow-dirty 且不传 --golden：合成快照可发布（不误伤开发期小快照测试）
        proc3 = self._run(PUBLISH, "--out", out, "--config", cfg, "--input", snap, "--allow-dirty")
        self.assertEqual(proc3.returncode, 0, f"开发期合成快照应可发布：{proc3.stderr[-1200:]}")


    # ── 评审加固：完整性校验缺失不可绕过、身份/元数据字段纳入对账、生产判定按配置 ──
    def test_reconcile_requires_manifest_and_hash_for_dir_and_file(self):
        # 干净发布：目录模式与文件模式均通过
        self.assertEqual(self._reconcile(self.rel).returncode, 0)
        self.assertEqual(self._reconcile(self.rel / 'results.json').returncode, 0)
        # 篡改 results.json 且不更新 manifest：目录模式失败（哈希）
        copy_dir = self.tmp / 'tamper-dir-no-manifest-update'
        if copy_dir.exists():
            _rmtree_readonly(copy_dir)
        shutil.copytree(self.rel, copy_dir)
        copy_dir.chmod(0o755)
        rp = copy_dir / 'results.json'
        rp.chmod(0o644)
        doc = json.loads(rp.read_text(encoding='utf-8'))
        doc['results'][0]['name'] = 'TAMPERED'
        doc['results'][0]['pct'] = 999
        rp.write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
        proc_dir = self._reconcile(copy_dir)
        self._assert_gate_fails_naming(proc_dir, '哈希')
        proc_file = self._reconcile(copy_dir / 'results.json')
        self._assert_gate_fails_naming(proc_file, '哈希')
        # 只有 results.json、没有 manifest.json 的目录或文件路径：完整性不可验证 → 失败
        lonely = self.tmp / 'lonely-results'
        lonely.mkdir()
        shutil.copy2(self.rel / 'results.json', lonely / 'results.json')
        (lonely / 'results.json').chmod(0o644)
        proc_lonely_dir = self._reconcile(lonely)
        self._assert_gate_fails_naming(proc_lonely_dir, 'manifest')
        proc_lonely_file = self._reconcile(lonely / 'results.json')
        self._assert_gate_fails_naming(proc_lonely_file, 'manifest')

    def test_identity_and_metadata_fields_are_compared(self):
        fx = self.golden['rows']
        def bad_name(d):
            d['results'][0]['name'] = 'TAMPERED'
        proc = self._reconcile(self._tampered_results(bad_name, 'name'))
        self._assert_gate_fails_naming(proc, fx[0]['id'], 'name')
        for key, delta in (('p0', 1.1e-6), ('k', 1.1e-6)):
            def mutate(d, key=key, delta=delta):
                d['results'][0][key] = fx[0][key] + delta
            proc = self._reconcile(self._tampered_results(mutate, f'meta-{key}'))
            self._assert_gate_fails_naming(proc, fx[0]['id'], key)
        # rank 必须是 JSON 整数：bool/float 不放行
        for bad in (True, 1.0):
            def bad_rank(d, bad=bad):
                d['results'][0]['rank'] = bad
            proc = self._reconcile(self._tampered_results(bad_rank, f'rank-type-{type(bad).__name__}'))
            self._assert_gate_fails_naming(proc, 'rank')

    def test_production_rule_by_config_and_snapshot_id_required(self):
        # 按配置 data_snapshot_version 判定生产：删掉生产快照的 snapshot_id 不能绕过门禁（必须失败）
        snap = yaml.safe_load(SNAPSHOT.read_text(encoding='utf-8'))
        snap.pop('snapshot_id', None)
        no_id = self.tmp / 'production-no-snapshot-id.yaml'
        no_id.write_text(yaml.safe_dump(snap, allow_unicode=True, sort_keys=False), encoding='utf-8')
        type(self)._n += 1
        tag = f'prod-no-id-{self._n}'
        cfg = self.tmp / f'{tag}-release.yaml'
        cfg.write_text(yaml.safe_dump({
            'release_id': f'test-{tag}',
            'baseline_version': 'local-baseline-v1',
            'data_snapshot_version': 'production-353-2026-12-05',
            'price_check_date': '2026-12-05',
        }, allow_unicode=True, sort_keys=False), encoding='utf-8')
        out = self.tmp / f'{tag}-out'
        proc = self._run(PUBLISH, '--out', out, '--config', cfg, '--input', no_id, '--allow-dirty')
        self._assert_gate_fails_naming(proc, 'snapshot_id')
        self.assertFalse(out.exists() and any(out.iterdir()))
        # 生产快照内容被改但 snapshot_id 与配置一致 → 门禁对账失败阻断
        snap2 = yaml.safe_load(SNAPSHOT.read_text(encoding='utf-8'))
        snap2['cars'][0]['p0'] = 4.5
        bad_snap = self.tmp / 'production-tampered.yaml'
        bad_snap.write_text(yaml.safe_dump(snap2, allow_unicode=True, sort_keys=False), encoding='utf-8')
        type(self)._n += 1
        tag2 = f'prod-tampered-{self._n}'
        cfg2 = self.tmp / f'{tag2}-release.yaml'
        cfg2.write_text(yaml.safe_dump({
            'release_id': f'test-{tag2}',
            'baseline_version': 'local-baseline-v1',
            'data_snapshot_version': 'production-353-2026-12-05',
            'price_check_date': '2026-12-05',
        }, allow_unicode=True, sort_keys=False), encoding='utf-8')
        out2 = self.tmp / f'{tag2}-out'
        proc2 = self._run(PUBLISH, '--out', out2, '--config', cfg2, '--input', bad_snap, '--allow-dirty')
        self._assert_gate_fails_naming(proc2, '对账')
        self.assertFalse(out2.exists() and any(out2.iterdir()))
        # 官方夹具的逐字节副本（摘要一致）：可用于对账，不因路径不同被误杀
        copy_golden = self.tmp / 'official-copy-golden.json'
        copy_golden.write_bytes(GOLDEN.read_bytes())
        proc3, out3, rel3 = self._publish(golden=copy_golden)
        self.assertEqual(proc3.returncode, 0, proc3.stderr[-1200:])
        m = json.loads((rel3 / 'manifest.json').read_text(encoding='utf-8'))
        expect_sha = hashlib.sha256(GOLDEN.read_bytes()).hexdigest()
        self.assertEqual(m['golden_sha256'], expect_sha)
        self.assertEqual(self._reconcile(rel3).returncode, 0)


if __name__ == "__main__":
    unittest.main()