#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""发布流水线（实施票 02）验收测试。

唯一接缝：运行发布流水线 CLI → 读发布产物（manifest.json / results.json /
snapshot.yaml / weights.yaml / k-rules.yaml）。测试不 import 发布模块内部，
不锁定内部函数名或私有结构。
"""
import hashlib
import json
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
PUBLISH = ROOT / "scoring" / "release" / "publish.py"
SNAPSHOT = ROOT / "scoring" / "inputs" / "production-353.yaml"
WEIGHTS = ROOT / "scoring" / "config" / "weights" / "v3.7.yaml"
K_RULES = ROOT / "scoring" / "config" / "k-rules.yaml"

REQUIRED_FIELDS = [
    "release_id", "model_version", "baseline_version", "data_snapshot_version",
    "model_commit", "weights_sha256", "k_rules_sha256", "dataset_snapshot_sha256",
    "car_count", "series_count", "item_detail_car_count", "price_check_date",
    "generated_at", "generator_version", "k_effective",
]
ARTIFACTS = {
    "manifest.json": None,
    "results.json": "results_sha256",
    "snapshot.yaml": "dataset_snapshot_sha256",
    "weights.yaml": "weights_sha256",
    "k-rules.yaml": "k_rules_sha256",
}
BASE_CONFIG = {
    "release_id": "test-release-a",
    "baseline_version": "local-baseline-v1",
    "data_snapshot_version": "production-353-2026-12-05",
    "price_check_date": "2026-12-05",
}
MISSING = object()


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rmtree_readonly(path):
    for p in Path(path).rglob('*'):
        try:
            p.chmod(0o644 if p.is_file() else 0o755)
        except OSError:
            pass
    shutil.rmtree(path, ignore_errors=True)


class PublishPipelineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix='dp-release-test-'))
        cls.snapshot = yaml.safe_load(SNAPSHOT.read_text(encoding='utf-8'))

    @classmethod
    def tearDownClass(cls):
        rmtree_readonly(cls.tmp)

    # ── helpers ──
    def _config(self, name='release.yaml', **overrides):
        cfg = dict(BASE_CONFIG)
        for k, v in overrides.items():
            if v is MISSING:
                cfg.pop(k, None)
            else:
                cfg[k] = v
        p = self.tmp / name
        p.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding='utf-8')
        return p

    def _run(self, *args):
        return subprocess.run([sys.executable, str(PUBLISH), *map(str, args)], cwd=str(ROOT),
                              capture_output=True, text=True, timeout=180)

    def _publish(self, out, config, *extra):
        return self._run('--out', out, '--config', config, '--allow-dirty', *extra)

    def _publish_ok(self, out, config, *extra):
        proc = self._publish(out, config, *extra)
        self.assertEqual(proc.returncode, 0,
                         f'发布失败：\nSTDOUT:\n{proc.stdout[-1500:]}\nSTDERR:\n{proc.stderr[-1500:]}')
        rid = yaml.safe_load(Path(config).read_text(encoding='utf-8'))['release_id']
        return Path(out) / rid

    def _read(self, release_dir):
        return json.loads((release_dir / 'manifest.json').read_text(encoding='utf-8'))

    # ── ① 最小字段集齐全 + 哈希与产物一致 ──
    def test_publish_emits_complete_manifest_with_real_hashes(self):
        out = self.tmp / 'out-basic'
        rel = self._publish_ok(out, self._config())
        m = self._read(rel)
        for f in REQUIRED_FIELDS:
            self.assertIn(f, m, f'manifest 缺字段 {f}')
            self.assertNotIn(m[f], (None, '', [], {}), f'manifest 字段为空 {f}')
        self.assertEqual(m['release_id'], 'test-release-a')
        self.assertEqual(m['model_version'], 'v3.7')
        self.assertEqual(m['baseline_version'], 'local-baseline-v1')
        self.assertEqual(m['data_snapshot_version'], 'production-353-2026-12-05')
        self.assertEqual(m['price_check_date'], '2026-12-05')
        head = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=str(ROOT), capture_output=True,
                              text=True, check=True).stdout.strip()
        self.assertEqual(m['model_commit'], head)
        self.assertRegex(m['generator_version'], r'^\d+\.\d+\.\d+')
        dt = datetime.fromisoformat(m['generated_at'])
        self.assertIsNotNone(dt.tzinfo, 'generated_at 应带时区')
        # 哈希 = 源文件实际 SHA-256 = 发布目录内对应产物文件实际 SHA-256
        self.assertEqual(m['weights_sha256'], sha256_file(WEIGHTS))
        self.assertEqual(m['k_rules_sha256'], sha256_file(K_RULES))
        self.assertEqual(m['dataset_snapshot_sha256'], sha256_file(SNAPSHOT))
        for fname, key in ARTIFACTS.items():
            p = rel / fname
            self.assertTrue(p.is_file(), f'发布产物缺 {fname}')
            if key is not None:
                self.assertEqual(m[key], sha256_file(p), f'{key} 与 {fname} 实际哈希不一致')
        # 版本化拷贝与源文件逐字节一致
        self.assertEqual((rel / 'weights.yaml').read_bytes(), WEIGHTS.read_bytes())
        self.assertEqual((rel / 'k-rules.yaml').read_bytes(), K_RULES.read_bytes())
        self.assertEqual((rel / 'snapshot.yaml').read_bytes(), SNAPSHOT.read_bytes())
        # 逐车 k 生效值表与快照一致
        cars = self.snapshot['cars']
        self.assertEqual(len(m['k_effective']), len(cars))
        for row, car in zip(m['k_effective'], cars):
            self.assertEqual(row['name'], car['name'])
            self.assertAlmostEqual(float(row['k']), float(car['k']), places=12)
        # results.json：353 款 × 评分字段（生产口径五档价位 + R 档，官网无五星制）
        results = json.loads((rel / 'results.json').read_text(encoding='utf-8'))
        self.assertEqual(results['release_id'], 'test-release-a')
        self.assertEqual(results['model_version'], 'v3.7')
        rows = results['results']
        self.assertEqual(len(rows), len(cars))
        for f in ('id', 'name', 'p0', 'k', 'k3', 'gate', 'k_clause', 'dims', 'equivalent', 'paper_density',
                  'density', 'r', 'price_band', 'price_band_id', 'r_band_id', 'r_band', 'rank',
                  'pct', 'band_n', 'local_typical_density', 'vs_same_price'):
            self.assertIn(f, rows[0], f'results 缺字段 {f}')
        self.assertNotIn('stars', rows[0], '官网现行无五星制字段，旧 stars 已退役')
        self.assertNotIn('tier', rows[0], '官网现行无五星制字段，旧 tier 已退役')
        self.assertEqual(results['primary_sort'], 'vs_same_price')
        self.assertEqual(results['display_only'], ['pct', 'band_n'])
        # 发布产物只读
        for fname in ARTIFACTS:
            mode = stat.S_IMODE((rel / fname).stat().st_mode)
            self.assertEqual(mode & 0o222, 0, f'{fname} 应只读，mode={oct(mode)}')

    # ── ③ 计数写入 manifest 并与数据快照一致 ──
    def test_counts_written_match_snapshot(self):
        out = self.tmp / 'out-counts'
        rel = self._publish_ok(out, self._config(name='cfg-counts.yaml', release_id='test-release-counts'))
        m = self._read(rel)
        cars = self.snapshot['cars']
        self.assertEqual(m['car_count'], len(cars))
        self.assertEqual(m['car_count'], 353)
        self.assertEqual(m['series_count'], 84)
        self.assertEqual(m['item_detail_car_count'], 337)
        self.assertEqual(m['item_detail_car_count'], sum(1 for c in cars if c.get('items')))

    # ── ② 任一必需绑定缺失 → 非零退出，不产出可用产物 ──
    def test_missing_binding_fails_without_usable_artifact(self):
        for i, field in enumerate(('release_id', 'baseline_version', 'data_snapshot_version', 'price_check_date')):
            with self.subTest(field=field):
                out = self.tmp / f'out-missing-{i}'
                out.mkdir()
                cfg = self._config(name=f'cfg-missing-{i}.yaml', **{field: MISSING})
                proc = self._publish(out, cfg)
                self.assertNotEqual(proc.returncode, 0, f'缺少 {field} 仍发布成功')
                self.assertEqual(list(out.iterdir()), [], '失败时不应留下可用产物或暂存目录')

    def test_missing_source_file_fails_without_usable_artifact(self):
        out = self.tmp / 'out-missing-file'
        out.mkdir()
        cases = [
            ('--k-rules', self.tmp / 'no-such-k-rules.yaml'),
            ('--weights', self.tmp / 'no-such-weights.yaml'),
            ('--input', self.tmp / 'no-such-snapshot.yaml'),
        ]
        for i, (flag, bad) in enumerate(cases):
            with self.subTest(flag=flag):
                proc = self._publish(out, self._config(name=f'cfg-src-{i}.yaml', release_id=f'test-src-{i}'), flag, bad)
                self.assertNotEqual(proc.returncode, 0, f'{flag} 指向缺失文件仍发布成功')
                self.assertEqual(list(out.iterdir()), [])

    def test_invalid_binding_value_fails(self):
        out = self.tmp / 'out-invalid'
        out.mkdir()
        bad_values = [('price_check_date', '2026/12/05'), ('release_id', '../escape'), ('baseline_version', '   ')]
        for i, (field, value) in enumerate(bad_values):
            with self.subTest(field=field, value=value):
                proc = self._publish(out, self._config(name=f'cfg-bad-{i}.yaml', **{field: value}))
                self.assertNotEqual(proc.returncode, 0)
                self.assertEqual(list(out.iterdir()), [])

    # ── 哈希不一致 → 发布失败（--verify 重算并比对） ──
    def test_verify_accepts_fresh_release_and_rejects_tampering(self):
        out = self.tmp / 'out-verify'
        rel = self._publish_ok(out, self._config(name='cfg-verify.yaml', release_id='test-release-verify'))
        proc = self._run('--verify', rel)
        self.assertEqual(proc.returncode, 0, f'新发布校验应通过：{proc.stderr[-800:]}')
        # 缺失 manifest → 失败
        proc = self._run('--verify', self.tmp / 'no-such-release-dir')
        self.assertNotEqual(proc.returncode, 0)
        # 任一产物被改写 → 校验失败（哈希不一致）
        for i, (fname, _key) in enumerate(ARTIFACTS.items()):
            if fname == 'manifest.json':
                continue
            with self.subTest(tampered=fname):
                copy = self.tmp / f'tampered-{i}'
                shutil.copytree(rel, copy)
                target = copy / fname
                target.chmod(0o644)
                with open(target, 'ab') as f:
                    f.write(b'\n# tampered\n')
                proc = self._run('--verify', copy)
                self.assertNotEqual(proc.returncode, 0, f'{fname} 被改写后校验仍通过')
        # manifest 自身被改（哈希字段对不上产物） → 失败
        copy = self.tmp / 'tampered-manifest'
        shutil.copytree(rel, copy)
        mpath = copy / 'manifest.json'
        mpath.chmod(0o644)
        m = json.loads(mpath.read_text(encoding='utf-8'))
        m['weights_sha256'] = '0' * 64
        mpath.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding='utf-8')
        self.assertNotEqual(self._run('--verify', copy).returncode, 0)

    def test_dirty_code_tree_refused_without_flag(self):
        out = self.tmp / 'out-dirty'
        probe = ROOT / 'scoring' / 'release' / '.dirty-probe'
        try:
            probe.write_text('dirty\n', encoding='utf-8')
            proc = self._run('--out', out, '--config', self._config(name='cfg-dirty.yaml', release_id='test-dirty'))
            self.assertNotEqual(proc.returncode, 0, '代码路径有未提交改动时不应发布成功')
            self.assertFalse((out / 'test-dirty').exists())
        finally:
            probe.unlink(missing_ok=True)

    # ── ④ 只读归档：新版本不修改历史归档；同 release_id 拒绝覆盖 ──
    def test_archive_is_read_only_and_untouched_by_new_release(self):
        out = self.tmp / 'out-archive'
        rel1 = self._publish_ok(out, self._config(name='cfg-archive-1.yaml', release_id='test-archive-r1'))
        before = {p.name: p.read_bytes() for p in sorted(rel1.iterdir())}
        # 新版本（不同 release_id；快照版本由 snapshot_id 强绑定，r2 仍使用同一生产快照）
        rel2 = self._publish_ok(out, self._config(name='cfg-archive-2.yaml', release_id='test-archive-r2'))
        after = {p.name: p.read_bytes() for p in sorted(rel1.iterdir())}
        self.assertEqual(before, after, '发布新版本修改了历史归档')
        self.assertEqual(self._read(rel1)['release_id'], 'test-archive-r1')
        self.assertEqual(self._read(rel2)['release_id'], 'test-archive-r2')
        self.assertEqual(self._read(rel2)['data_snapshot_version'], 'production-353-2026-12-05')
        # snapshot_id 与 data_snapshot_version 不一致 → 发布失败（防版本错绑）
        proc_bad = self._publish(out, self._config(name='cfg-archive-3.yaml', release_id='test-archive-r3',
                                                   data_snapshot_version='production-353-2026-12-05-r2'))
        self.assertNotEqual(proc_bad.returncode, 0, '快照 snapshot_id 与配置版本不一致应发布失败')
        self.assertFalse((out / 'test-archive-r3').exists())
        # 同 release_id 重复发布被拒绝，且不改写已有归档
        proc = self._publish(out, self._config(name='cfg-archive-1b.yaml', release_id='test-archive-r1'))
        self.assertNotEqual(proc.returncode, 0, '同 release_id 重复发布应被拒绝')
        self.assertEqual({p.name: p.read_bytes() for p in sorted(rel1.iterdir())}, before)
        self.assertEqual(sorted(p.name for p in out.iterdir()), ['test-archive-r1', 'test-archive-r2'])

    def test_verify_checks_counts_and_k_table(self):
        out = self.tmp / 'out-verify-meta'
        rel = self._publish_ok(out, self._config(name='cfg-verify-meta.yaml', release_id='test-verify-meta'))
        copy = self.tmp / 'tampered-counts'
        shutil.copytree(rel, copy)
        mpath = copy / 'manifest.json'
        mpath.chmod(0o644)
        m = json.loads(mpath.read_text(encoding='utf-8'))
        m['item_detail_car_count'] = 353
        mpath.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding='utf-8')
        self.assertNotEqual(self._run('--verify', copy).returncode, 0, '计数与快照不符应校验失败')


if __name__ == '__main__':
    unittest.main()
