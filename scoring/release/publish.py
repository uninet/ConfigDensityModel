#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""发布流水线（实施票 02/03/04/05/06/07）：一次运行产出版本化发布产物与发布清单（manifest）。

用法（在仓库根目录执行）：
    python scoring/release/publish.py                 # 按 scoring/release/release.yaml 发布
    python scoring/release/publish.py --out releases  # 指定发布根目录（缺省 releases/）
    python scoring/release/publish.py --verify releases/<release_id>   # 重算哈希并校验已有发布

发布产物（releases/<release_id>/，全部只读）：
    manifest.json   发布清单（强制绑定版本、commit、哈希、计数、逐车 k 生效值表）
    results.json    版本化评分结果（生产口径 353 款 / 84 车系 / 五档价位；含全榜名次 rank、R 档 r_band_id/r_band、
                    price_band_id，以及局部基准 v1 的 local_typical_density / vs_same_price；主排序 vs_same_price）
                    数值字段保存未舍入原值（展示层按页面显示精度取舍：密度 3 位、R 2 位等），供 golden 对账按 1e-6 比对
    snapshot.yaml   数据快照原始字节拷贝
    weights.yaml    权重表原始字节拷贝
    k-rules.yaml    K 规则表原始字节拷贝

设计约束：
    - 任一必需绑定缺失 / 值非法 / 哈希不一致 → 退出码非零，不留下可用产物；
    - 先写同目录暂存区，全部写完后原子改名；同名 release_id 已存在则拒绝覆盖；
    - 旧发布目录只读归档，发布新版本不触碰历史归档；
    - --verify 只重算并比对，不写任何文件；
    - 发布前强制 golden 全量对账门禁（reconcile.py）：官网 353 款全量 golden 逐车比对，任一字段不一致即
      阻断发布、退出码非零、不留下可用产物；数值容差取 1e-6 与页面显示精度更严者，名次逐车比对；
      生产发布按配置 data_snapshot_version 判定（== production-353-2026-12-05），不依赖快照自报字段；
      生产快照必须显式带 snapshot_id 且与配置一致；非生产快照只能在开发期 --allow-dirty 下发布，不绕过门禁；
      golden 夹具摘要固定绑定为官方摘要（manifest 记 golden_sha256），任何 --golden 覆盖也必须与该摘要一致；
    - 局部基准 v1 是独立参考模块（scoring/baseline/local_baseline_v1.py，独立版本号），CDM 核心不吸收它；
      manifest / results 的 baseline_version 取自基准模块，与 release.yaml 配置不一致即发布失败。
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
SCORING = REPO / 'scoring'
ENGINE = SCORING / 'engine'
BASELINE = SCORING / 'baseline'
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))
if str(BASELINE) not in sys.path:
    sys.path.insert(0, str(BASELINE))
from score import load_weights, score_car  # noqa: E402
from bands import band_percentiles, price_band_id, r_band  # noqa: E402
from local_baseline_v1 import BASELINE_VERSION, local_baseline  # noqa: E402

_RELEASE_DIR = Path(__file__).resolve().parent
if str(_RELEASE_DIR) not in sys.path:
    sys.path.insert(0, str(_RELEASE_DIR))
from reconcile import (DEFAULT_GOLDEN, OFFICIAL_GOLDEN_SHA256, reconcile_results_doc,
                       verify_golden_integrity, golden_digest)  # noqa: E402

GENERATOR_VERSION = '0.6.0'
VALID_K_STATUSES = ('active', 'not_landed')
DEFAULT_CONFIG = SCORING / 'release' / 'release.yaml'
DEFAULT_INPUT = SCORING / 'inputs' / 'production-353.yaml'
DEFAULT_WEIGHTS = SCORING / 'config' / 'weights' / 'v3.7.yaml'
DEFAULT_K_RULES = SCORING / 'config' / 'k-rules.yaml'
DEFAULT_OUT = REPO / 'releases'
PRIMARY_SORT = 'vs_same_price'
DISPLAY_ONLY_FIELDS = ('pct', 'band_n')
PRODUCTION_SNAPSHOT_ID = 'production-353-2026-12-05'

REQUIRED_CONFIG = ('release_id', 'baseline_version', 'data_snapshot_version', 'price_check_date')
REQUIRED_MANIFEST = (
    'release_id', 'model_version', 'baseline_version', 'data_snapshot_version',
    'model_commit', 'weights_sha256', 'k_rules_sha256', 'dataset_snapshot_sha256',
    'results_sha256', 'car_count', 'series_count', 'item_detail_car_count', 'price_check_date',
    'generated_at', 'generator_version', 'k_effective',
)
ARTIFACT_HASH_FIELDS = {
    'results.json': 'results_sha256',
    'snapshot.yaml': 'dataset_snapshot_sha256',
    'weights.yaml': 'weights_sha256',
    'k-rules.yaml': 'k_rules_sha256',
}
RELEASE_ID_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]*$')
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')


class ReleaseError(Exception):
    '发布绑定缺失或不满足发布条件。'


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(Path(path).read_bytes())


def _require_text(cfg: dict, key: str) -> str:
    val = cfg.get(key)
    if val is None or (isinstance(val, str) and not val.strip()):
        raise ReleaseError(f'缺少必需绑定：{key}')
    if not isinstance(val, str):
        raise ReleaseError(f'绑定 {key} 必须是字符串，实际 {type(val).__name__}')
    return val.strip()


def load_release_config(path: Path) -> dict:
    if not Path(path).is_file():
        raise ReleaseError(f'发布配置不存在：{path}')
    try:
        cfg = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
    except yaml.YAMLError as exc:
        raise ReleaseError(f'发布配置无法解析：{path}：{exc}') from exc
    if not isinstance(cfg, dict):
        raise ReleaseError(f'发布配置格式错误（应为映射）：{path}')
    out = {k: _require_text(cfg, k) for k in REQUIRED_CONFIG}
    if not RELEASE_ID_RE.match(out['release_id']):
        raise ReleaseError(f"release_id 非法（只允许字母数字与 ._-）：{out['release_id']!r}")
    if not DATE_RE.match(out['price_check_date']):
        raise ReleaseError(f"price_check_date 必须是 YYYY-MM-DD：{out['price_check_date']!r}")
    try:
        date.fromisoformat(out['price_check_date'])
    except ValueError as exc:
        raise ReleaseError(f"price_check_date 不是合法日期：{out['price_check_date']!r}") from exc
    return out


def _load_yaml(path: Path, label: str):
    if not Path(path).is_file():
        raise ReleaseError(f'{label}文件不存在：{path}')
    try:
        return yaml.safe_load(Path(path).read_text(encoding='utf-8'))
    except yaml.YAMLError as exc:
        raise ReleaseError(f'{label}无法解析：{path}：{exc}') from exc


def resolve_series_slugs(cars: list) -> list:
    '按快照 series_slug（生产快照）/ series 字段 / 登记表 TRIMS 解析每款车的车系 slug；解析不到即失败。'
    gen_dir = str(SCORING / 'generator')
    if gen_dir not in sys.path:
        sys.path.insert(0, gen_dir)
    import sitegen  # 版本元数据登记表（rank / norm_name → (trim_slug, series_slug, energy)）
    slugs = []
    for car in cars:
        slug = car.get('series_slug') or car.get('series')
        if not slug:
            key = car.get('rank') if car.get('rank') is not None else sitegen.norm_name(car['name'])
            meta = sitegen.TRIMS.get(key)
            if meta is None:
                raise ReleaseError(f"无法解析车系（series 字段与 TRIMS 登记均缺失）：{car.get('name')}")
            slug = meta[1]
        slugs.append(slug)
    return slugs


def snapshot_counts(cars: list) -> dict:
    slugs = resolve_series_slugs(cars)
    return {
        'car_count': len(cars),
        'series_count': len(set(slugs)),
        'item_detail_car_count': sum(1 for c in cars if c.get('items')),
    }


def _git(*args):
    try:
        proc = subprocess.run(['git', *args], cwd=str(REPO), capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ReleaseError(f'无法调用 git 读取代码版本：{exc}') from exc
    if proc.returncode != 0:
        raise ReleaseError(f"git {' '.join(args)} 失败：{proc.stderr.strip()}")
    return proc.stdout


def resolve_model_commit(allow_dirty: bool) -> str:
    commit = _git('rev-parse', 'HEAD').strip()
    if not re.fullmatch(r'[0-9a-f]{40}', commit):
        raise ReleaseError(f'无法确定 model_commit：{commit!r}')
    if not allow_dirty:
        # 代码路径（引擎 / 生成器 / 配置 / 发布脚本）有未提交改动或未跟踪文件 → 代码版本不可绑定
        dirty = _git('status', '--porcelain', '--untracked-files=all', '--',
                     'scoring/engine', 'scoring/baseline', 'scoring/generator', 'scoring/config',
                     'scoring/release', 'scoring/tests/fixtures').strip()
        if dirty:
            raise ReleaseError('代码路径有未提交改动或未跟踪文件，代码版本不可作为发布绑定（开发期请加 --allow-dirty）：\n' + dirty)
    return commit


def score_rows(snapshot_cars: list, weights: dict) -> list:
    results = [score_car(car, weights) for car in snapshot_cars]
    pct_list = band_percentiles(results)
    # 局部基准 v1 是独立参考模块：只吃「P0 + 未舍入的修正后密度」，CDM 核心不吸收它
    baseline = local_baseline([(res['p0'], res['density']) for res in results])
    ranks = rank_results(results, snapshot_cars)
    rows = []
    for i, res in enumerate(results):
        pct, band_n = pct_list[i]
        rb = r_band(res['r'])
        res['pct'], res['band_n'] = pct, band_n
        rows.append({
            'id': snapshot_cars[i].get('id'),
            # 站点消费身份字段（票07）：官网按 trim_slug / series_slug 关联目录与详情页，不再自行分配 id
            'trim_slug': snapshot_cars[i].get('trim_slug'),
            'series_slug': snapshot_cars[i].get('series_slug'),
            'name': res['name'], 'p0': res['p0'], 'k': res['k'], 'k3': res['k3'], 'gate': res['gate'],
            'k_clause': snapshot_cars[i].get('k_clause'),
            # 逐车 K 生效值单独给显式字段：k 是引擎生效值，k_effective 是给站点消费的唯一生效口径
            'k_effective': res['k'],
            # 数值字段保存未舍入原值：golden 对账按 1e-6 比对，舍入只在展示层（页面密度 3 位、R 2 位）
            'dims': res['dims'], 'equivalent': res['equivalent'],
            'paper_density': res['paper_density'],
            'density': res['density'], 'r': res['r'],
            'price_band': res['price_band'], 'price_band_id': price_band_id(res['p0']),
            'r_band_id': rb['id'], 'r_band': rb['label'],
            'rank': ranks[i], 'pct': res['pct'], 'band_n': res['band_n'],
            'local_typical_density': baseline[i]['local_typical_density'],
            'vs_same_price': baseline[i]['vs_same_price'],
        })
    return rows


def _row_sort_id(car: dict) -> str:
    return str(car.get('id') or car.get('trim_slug') or car['name'])


def rank_results(raw_results: list, cars: list) -> list:
    '全榜名次：按未舍入 R 降序；R 完全相等按 id 字典序破平局（对齐官网 cars.sort(key=(-r, id))）。'
    order = sorted(range(len(raw_results)), key=lambda i: (-raw_results[i]['r'], _row_sort_id(cars[i])))
    ranks = [0] * len(raw_results)
    for rank, i in enumerate(order, start=1):
        ranks[i] = rank
    return ranks


def validate_k_rules(k_rules, source='K 规则表') -> None:
    '校验 K 规则表：每条条款必须有显式 status（active / not_landed）。'
    clauses = k_rules.get('clauses') if isinstance(k_rules, dict) else None
    if not isinstance(clauses, dict) or not clauses:
        raise ReleaseError(f'{source}缺少 clauses 条款表')
    for cid, spec in clauses.items():
        if not isinstance(spec, dict):
            raise ReleaseError(f'{source}条款 {cid} 格式错误：{spec!r}')
        status = spec.get('status')
        if status not in VALID_K_STATUSES:
            raise ReleaseError(f"{source}条款 {cid} 缺少合法 status（{'/'.join(VALID_K_STATUSES)}）：{status!r}")


def validate_k_bindings(cars: list, k_rules: dict) -> None:
    '校验快照逐车 k 绑定：k≠1 的车必须带已落地条款（k_clause 存在且 status=active）。'
    clauses = k_rules.get('clauses', {})
    for car in cars:
        k = float(car.get('k', 1.0) or 1.0)
        clause = car.get('k_clause')
        if clause is not None and clause not in clauses:
            raise ReleaseError(f"{car.get('name', '?')}：k_clause {clause!r} 不在 K 规则表 clauses 中")
        if abs(k - 1.0) > 1e-12:
            if not clause:
                raise ReleaseError(f"{car.get('name', '?')}：k={k} 不是 1.0，但快照缺少 k_clause 条款绑定")
            if clauses[clause].get('status') != 'active':
                raise ReleaseError(f"{car.get('name', '?')}：k 条款 {clause} 状态不是 active（{clauses[clause].get('status')!r}），不得生效")


def publish(config_path: Path, out_root: Path, input_path: Path, weights_path: Path,
            k_rules_path: Path, allow_dirty: bool, golden_path=None) -> Path:
    # ① 绑定与源文件：全部通过后才落盘
    cfg = load_release_config(config_path)
    release_id = cfg['release_id']
    if cfg['baseline_version'] != BASELINE_VERSION:
        raise ReleaseError(f"baseline_version 与局部基准模块版本不一致：配置 {cfg['baseline_version']!r}，基准模块 {BASELINE_VERSION!r}")
    for path, label in ((input_path, '数据快照'), (weights_path, '权重表'), (k_rules_path, 'K 规则表')):
        if not Path(path).is_file():
            raise ReleaseError(f'{label}文件不存在：{path}')
    resolved_input = Path(input_path).resolve()
    archive_root = (REPO / 'archive').resolve()
    if resolved_input == archive_root or archive_root in resolved_input.parents:
        raise ReleaseError(f'归档快照只读、不参与生产计算，不得作为发布输入：{input_path}')
    snapshot = _load_yaml(input_path, '数据快照')
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get('cars'), list) or not snapshot['cars']:
        raise ReleaseError(f'数据快照缺少非空 cars 列表：{input_path}')
    # 生产发布按配置中的 data_snapshot_version 判定（发布配置是受信任绑定），不依赖快照自己声明的 snapshot_id。
    is_production = cfg['data_snapshot_version'] == PRODUCTION_SNAPSHOT_ID
    snap_id = snapshot.get('snapshot_id')
    if is_production:
        if snap_id != cfg['data_snapshot_version']:
            raise ReleaseError(f"生产快照必须带 snapshot_id 且与 data_snapshot_version 一致：快照 {snap_id!r}，配置 {cfg['data_snapshot_version']!r}")
    elif snap_id is not None and snap_id != cfg['data_snapshot_version']:
        raise ReleaseError(f"数据快照 snapshot_id 与 data_snapshot_version 不一致：快照 {snap_id!r}，配置 {cfg['data_snapshot_version']!r}")
    if not is_production and not allow_dirty:
        raise ReleaseError(f'非生产快照（data_snapshot_version={cfg["data_snapshot_version"]!r}，生产快照为 {PRODUCTION_SNAPSHOT_ID!r}）'
                           '只能在开发期 --allow-dirty 下发布，不得绕过 golden 全量对账门禁')
    weights_raw = _load_yaml(weights_path, '权重表')
    if not isinstance(weights_raw, dict) or not weights_raw.get('model_version'):
        raise ReleaseError(f'权重表缺少 model_version：{weights_path}')
    k_rules = _load_yaml(k_rules_path, 'K 规则表')
    if not isinstance(k_rules, dict) or not k_rules:
        raise ReleaseError(f'K 规则表为空或格式错误：{k_rules_path}')
    validate_k_rules(k_rules, 'K 规则表')
    try:
        weights = load_weights(Path(weights_path))
    except (ValueError, KeyError, TypeError) as exc:
        raise ReleaseError(f'权重表不合法：{weights_path}：{exc}') from exc
    commit = resolve_model_commit(allow_dirty)
    cars = snapshot['cars']
    counts = snapshot_counts(cars)
    validate_k_bindings(cars, k_rules)

    # ② 计算并序列化产物（哈希取自即将落盘的确切字节）
    try:
        rows = score_rows(cars, weights)
    except (ValueError, KeyError, TypeError) as exc:
        raise ReleaseError(f'评分输入不合法（快照/权重）：{exc}') from exc
    results_doc = {
        'release_id': release_id,
        'model_version': weights['version'],
        'baseline_version': BASELINE_VERSION,
        'data_snapshot_version': cfg['data_snapshot_version'],
        'generator_version': GENERATOR_VERSION,
        'primary_sort': PRIMARY_SORT,
        'display_only': list(DISPLAY_ONLY_FIELDS),
        'r_band_version': 'online-r-bands-v3.7',
        'price_band_version': 'online-price-buckets-5',
        'results': rows,
    }
    # ③ golden 全量对账门禁（实施票 06）：生产发布（按 data_snapshot_version 判定）强制对账；
    # 显式传入 --golden 时任何快照都强制对账。夹具摘要必须等于官方绑定摘要，不能用伪造夹具绕过。
    # 在落盘之前执行：对账不通过 → raise → 不进入 staging，不留下任何可用产物。
    gate_required = is_production or golden_path is not None
    gate_golden = Path(golden_path) if golden_path is not None else DEFAULT_GOLDEN
    golden_sha256 = None
    if gate_required or is_production:
        golden, golden_sha256, gerrs = verify_golden_integrity(gate_golden)
        if gerrs:
            raise ReleaseError('golden 夹具绑定校验失败，阻断发布：\n' + '\n'.join(gerrs[:20]))
    if gate_required:
        gate_errors = reconcile_results_doc(results_doc, golden)
        if gate_errors:
            shown = '\n'.join(gate_errors[:20])
            more = f'\n…（其余 {len(gate_errors) - 20} 处见 reconcile.py 复跑）' if len(gate_errors) > 20 else ''
            raise ReleaseError(f'golden 全量对账未通过（{len(gate_errors)} 处），阻断发布：\n{shown}{more}')
    results_bytes = (json.dumps(results_doc, ensure_ascii=False, indent=1) + '\n').encode('utf-8')
    snapshot_bytes = Path(input_path).read_bytes()
    weights_bytes = Path(weights_path).read_bytes()
    k_rules_bytes = Path(k_rules_path).read_bytes()
    manifest = {
        'release_id': release_id,
        'model_version': weights['version'],
        'baseline_version': BASELINE_VERSION,
        'data_snapshot_version': cfg['data_snapshot_version'],
        'model_commit': commit,
        'weights_sha256': sha256_bytes(weights_bytes),
        'k_rules_sha256': sha256_bytes(k_rules_bytes),
        'dataset_snapshot_sha256': sha256_bytes(snapshot_bytes),
        'results_sha256': sha256_bytes(results_bytes),
        'car_count': counts['car_count'],
        'series_count': counts['series_count'],
        'item_detail_car_count': counts['item_detail_car_count'],
        'price_check_date': cfg['price_check_date'],
        'generated_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'generator_version': GENERATOR_VERSION,
        'golden_sha256': golden_sha256 if gate_required else None,
        'k_effective': [{'id': c.get('id'), 'name': c['name'], 'k': float(c.get('k', 1.0)),
                         'k_clause': c.get('k_clause')} for c in cars],
    }
    manifest_bytes = (json.dumps(manifest, ensure_ascii=False, indent=2) + '\n').encode('utf-8')

    # ④ 落盘：暂存区 → 只读 → 原子改名；已存在同名发布则拒绝覆盖
    out_root = Path(out_root)
    target = out_root / release_id
    if target.exists():
        raise ReleaseError(f'发布已存在，拒绝覆盖历史归档：{target}')
    out_root.mkdir(parents=True, exist_ok=True)
    staging = out_root / f'.staging-{release_id}-{os.getpid()}'
    if staging.exists():
        shutil.rmtree(staging)
    try:
        staging.mkdir()
        payload = {
            'results.json': results_bytes,
            'snapshot.yaml': snapshot_bytes,
            'weights.yaml': weights_bytes,
            'k-rules.yaml': k_rules_bytes,
            'manifest.json': manifest_bytes,
        }
        for name, data in payload.items():
            p = staging / name
            p.write_bytes(data)
            p.chmod(0o444)
        if target.exists():
            raise ReleaseError(f'发布已存在，拒绝覆盖历史归档：{target}')
        staging.chmod(0o555)
        staging.rename(target)
    except BaseException:
        # 失败清理：不留任何可用产物或暂存目录
        try:
            if staging.exists():
                for p in staging.iterdir():
                    p.chmod(0o644)
                staging.chmod(0o755)
                shutil.rmtree(staging)
        except OSError:
            pass
        raise
    return target


def verify(release_dir: Path) -> int:
    '重算哈希与计数并校验发布清单；返回退出码（0 通过 / 1 失败）。只读，不写文件。'
    release_dir = Path(release_dir)
    errors = []
    mpath = release_dir / 'manifest.json'
    if not mpath.is_file():
        print(f'❌ 校验失败：发布目录缺少 manifest.json：{release_dir}', file=sys.stderr)
        return 1
    try:
        m = json.loads(mpath.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        print(f'❌ 校验失败：manifest.json 无法解析：{exc}', file=sys.stderr)
        return 1
    if not isinstance(m, dict):
        print('❌ 校验失败：manifest.json 格式错误', file=sys.stderr)
        return 1
    for f in REQUIRED_MANIFEST:
        v = m.get(f)
        if v is None or v == '' or v == [] or v == {}:
            errors.append(f'manifest 缺必需字段或为空：{f}')
    if m.get('release_id') and m['release_id'] != release_dir.name:
        errors.append(f"release_id 与目录名不一致：{m['release_id']} ≠ {release_dir.name}")
    if m.get('data_snapshot_version') == PRODUCTION_SNAPSHOT_ID and m.get('golden_sha256') != OFFICIAL_GOLDEN_SHA256:
        errors.append('生产发布的 manifest.golden_sha256 缺失或与官方 golden 绑定摘要不一致')
    if m.get('golden_sha256') is not None and m.get('golden_sha256') != OFFICIAL_GOLDEN_SHA256:
        errors.append('manifest.golden_sha256 与官方 golden 绑定摘要不一致')
    for fname, key in ARTIFACT_HASH_FIELDS.items():
        p = release_dir / fname
        if not p.is_file():
            errors.append(f'发布产物缺失：{fname}')
            continue
        actual = sha256_file(p)
        if m.get(key) and m[key] != actual:
            errors.append(f'{fname} 哈希不一致：manifest {key}={m[key]}，实际 {actual}')
    # 快照计数与逐车 k 生效值表重算比对
    snap = release_dir / 'snapshot.yaml'
    snap_cars = None
    if snap.is_file():
        try:
            cars = yaml.safe_load(snap.read_text(encoding='utf-8'))['cars']
            snap_cars = cars
            counts = snapshot_counts(cars)
            for k, v in counts.items():
                if m.get(k) != v:
                    errors.append(f'{k} 与快照不一致：manifest {m.get(k)}，快照 {v}')
            if any(abs(float(car.get('k3', 0.0) or 0.0)) > 1e-12 for car in cars):
                errors.append('快照含非零 k3：K3 为 not_landed，k3 必须恒为 0 且不得进入乘法链')
            k_eff = m.get('k_effective')
            if not isinstance(k_eff, list) or len(k_eff) != len(cars):
                errors.append(f'k_effective 条数与快照不一致：manifest {len(k_eff) if isinstance(k_eff, list) else k_eff}，快照 {len(cars)}')
            else:
                for row, car in zip(k_eff, cars):
                    if row.get('name') != car['name'] or abs(float(row.get('k')) - float(car.get('k', 1.0))) > 1e-12 \
                            or row.get('k_clause') != car.get('k_clause'):
                        errors.append(f"k_effective 与快照不一致：{row.get('name')}")
                        break
        except Exception as exc:  # noqa: BLE001
            errors.append(f'快照无法重算计数：{exc}')
    # 结果与版本绑定一致性
    rpath = release_dir / 'results.json'
    wpath = release_dir / 'weights.yaml'
    if rpath.is_file():
        try:
            doc = json.loads(rpath.read_text(encoding='utf-8'))
            if doc.get('release_id') != m.get('release_id'):
                errors.append('results.json 的 release_id 与 manifest 不一致')
            if doc.get('model_version') != m.get('model_version'):
                errors.append('results.json 的 model_version 与 manifest 不一致')
            for key in ('baseline_version', 'data_snapshot_version'):
                if doc.get(key) != m.get(key):
                    errors.append(f'results.json 的 {key} 与 manifest 不一致')
            if doc.get('primary_sort') != PRIMARY_SORT:
                errors.append(f"results.json 的主排序字段应为 {PRIMARY_SORT}：{doc.get('primary_sort')!r}")
            if doc.get('display_only') != list(DISPLAY_ONLY_FIELDS):
                errors.append(f"results.json 的展示专用字段应为 {list(DISPLAY_ONLY_FIELDS)}：{doc.get('display_only')!r}")
            rows = doc.get('results')
            if not isinstance(rows, list) or len(rows) != m.get('car_count'):
                errors.append('results.json 车型数与 manifest car_count 不一致')
            elif any(abs(float(row.get('k3', 0.0) or 0.0)) > 1e-12 for row in rows if isinstance(row, dict)):
                errors.append('results.json 含非零 k3：K3 为 not_landed，k3 必须恒为 0')
            elif m.get('baseline_version') != BASELINE_VERSION:
                errors.append(f"manifest baseline_version 与局部基准模块不一致：{m.get('baseline_version')} ≠ {BASELINE_VERSION}")
            elif snap.is_file() and wpath.is_file():
                # 重算局部基准 v1 并与发布产物逐车比对（只读，不写文件）
                try:
                    cars = yaml.safe_load(snap.read_text(encoding='utf-8'))['cars']
                    rel_weights = load_weights(wpath)
                    # 全字段重算（票05）：与发布流水线同一算式重算整张结果，逐车逐字段比对
                    expected_rows = score_rows(cars, rel_weights)
                    for i, (row, exp) in enumerate(zip(rows, expected_rows)):
                        for key, want in exp.items():
                            got = row.get(key)
                            if isinstance(want, float):
                                if not isinstance(got, (int, float)) or abs(float(got) - want) > 1e-9:
                                    errors.append(f"results.json 第 {i} 款 {row.get('name')} 的 {key} 与重算不一致：{got} ≠ {want}")
                                    break
                            elif isinstance(want, dict):
                                if not isinstance(got, dict) or set(got) != set(want) or any(
                                        abs(float(got[k]) - float(want[k])) > 1e-9 for k in want):
                                    errors.append(f"results.json 第 {i} 款 {row.get('name')} 的 {key} 与重算不一致")
                                    break
                            elif got != want:
                                errors.append(f"results.json 第 {i} 款 {row.get('name')} 的 {key} 与重算不一致：{got} ≠ {want}")
                                break
                    for i, row in enumerate(rows):
                        if not isinstance(row.get('rank'), int) or not (1 <= row['rank'] <= len(rows)):
                            errors.append(f"results.json 第 {i} 款 {row.get('name')} 的 rank 缺失或越界")
                            break
                    if sorted(r['rank'] for r in rows if isinstance(r.get('rank'), int)) != list(range(1, len(rows) + 1)):
                        errors.append('results.json 的全榜名次不是 1..N 的排列')
                except Exception as exc:  # noqa: BLE001
                    errors.append(f'局部基准无法重算校验：{exc}')
        except Exception as exc:  # noqa: BLE001
            errors.append(f'results.json 无法解析：{exc}')
    if wpath.is_file():
        try:
            w = yaml.safe_load(wpath.read_text(encoding='utf-8'))
            if w.get('model_version') != m.get('model_version'):
                errors.append('weights.yaml 的 model_version 与 manifest 不一致')
        except Exception as exc:  # noqa: BLE001
            errors.append(f'weights.yaml 无法解析：{exc}')
    kpath = release_dir / 'k-rules.yaml'
    if kpath.is_file():
        try:
            kr = yaml.safe_load(kpath.read_text(encoding='utf-8'))
            validate_k_rules(kr, '发布产物 k-rules.yaml ')
            clauses = kr.get('clauses') if isinstance(kr, dict) else None
            k3_clause = clauses.get('K3') if isinstance(clauses, dict) else None
            if isinstance(k3_clause, dict) and k3_clause.get('status') != 'not_landed':
                errors.append('发布产物 k-rules.yaml 的 K3 必须为 not_landed（未落地条款不得生效）')
            if snap_cars is not None:
                validate_k_bindings(snap_cars, kr)
        except ReleaseError as exc:
            errors.append(str(exc))
        except Exception as exc:  # noqa: BLE001
            errors.append(f'k-rules.yaml 无法解析：{exc}')
    if errors:
        for e in errors:
            print(f'❌ 校验失败：{e}', file=sys.stderr)
        return 1
    print(f"✅ 校验通过：{m['release_id']}（{m['car_count']} 款 / {m['series_count']} 车系 / 逐项明细 {m['item_detail_car_count']} 款，model_commit {m['model_commit'][:12]}）")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description='DensityPick 发布流水线：版本化结果 JSON + 发布清单（manifest）')
    ap.add_argument('--config', default=str(DEFAULT_CONFIG), help='发布配置 YAML（release.yaml）')
    ap.add_argument('--out', default=str(DEFAULT_OUT), help='发布根目录（缺省 releases/）')
    ap.add_argument('--input', default=str(DEFAULT_INPUT), help='数据快照 YAML')
    ap.add_argument('--weights', default=str(DEFAULT_WEIGHTS), help='权重表 YAML')
    ap.add_argument('--k-rules', default=str(DEFAULT_K_RULES), help='K 规则表 YAML')
    ap.add_argument('--golden', default=None, help='官网 golden 夹具 JSON（生产发布强制对账，缺省 scoring/tests/fixtures/online-production-353.json；显式指定时任何快照都强制对账；夹具摘要须与官方绑定一致，不能伪造）')
    ap.add_argument('--allow-dirty', action='store_true', help='允许工作树有未提交改动（仅开发期）')
    ap.add_argument('--verify', default=None, metavar='RELEASE_DIR', help='校验已有发布目录（重算哈希，不写入）')
    args = ap.parse_args(argv)
    if args.verify:
        return verify(Path(args.verify))
    try:
        target = publish(Path(args.config), Path(args.out), Path(args.input),
                         Path(args.weights), Path(args.k_rules), args.allow_dirty,
                         Path(args.golden) if args.golden else None)
    except ReleaseError as exc:
        print(f'❌ 发布失败：{exc}', file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f'❌ 发布失败：{exc}', file=sys.stderr)
        return 1
    m = json.loads((target / 'manifest.json').read_text(encoding='utf-8'))
    print(f"✅ 已发布 {target}（{m['car_count']} 款 / {m['series_count']} 车系 / 逐项明细 {m['item_detail_car_count']} 款）")
    return 0


if __name__ == '__main__':
    sys.exit(main())
