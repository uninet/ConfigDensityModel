#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""发布门禁：官网 353 款全量 golden 逐车对账（实施票 06）。

用法（在仓库根目录执行）：
    python scoring/release/reconcile.py --release releases/<release_id>
    python scoring/release/reconcile.py --release <含 results.json 与 manifest.json 的目录或 results.json 文件> --golden <夹具>

门禁口径：
    - golden 取官网现行 353 款全量输出（scoring/tests/fixtures/online-production-353.json，
      由线上 cars.json + peer/band 口径逐车导出，未舍入 double）；夹具摘要固定绑定为
      OFFICIAL_GOLDEN_SHA256，篡改夹具或换用其它夹具即门禁失败；
    - 逐车按 id 比对：身份字段 name/gate 与 p0/k 元数据，纸面密度 paper_density、修正后密度 density、
      局部典型密度 local_typical_density、比同价位 vs_same_price、全榜名次 rank、R 指数 r、
      价位档 price_band_id/price_band、R 档（星级替代口径）r_band_id/r_band、门槛标注 gate；
    - 数值容差取 1e-6 与页面显示精度（密度 3 位、R 2 位、当量 2 位、比同价位显示为整数百分比：
      存储小数步长 0.01、指导价 2 位）更严者：页面显示精度都粗于 1e-6，因此统一取更严的 1e-6；
      超出（diff > 1e-6）即不一致；
    - 名次逐车比对：每款车的 rank 必须与官网一致（含并列组按 id 字典序破平局后的序位），
      且 rank 必须是 JSON 整数（bool/float 不放行）；精确字段按类型+取值比对；
    - 发布产物完整性：无论传发布目录还是 results.json 文件，都要求同目录存在 manifest.json，且
      results.json 的 SHA-256 与 manifest.results_sha256 一致；缺失或无法解析即门禁失败；
    - 任一不一致 → 返回/退出码非零并逐条列出（车型 id、name、字段、发布值、官网值、差值）；
    - 发布流水线（publish.py）落盘前调用同一对账函数：对账不通过即阻断发布，不产出可用产物。
"""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
import yaml

REPO = Path(__file__).resolve().parents[2]
DEFAULT_GOLDEN = REPO / 'scoring' / 'tests' / 'fixtures' / 'online-production-353.json'
# 官网 353 款 golden 夹具的固定摘要（夹具或官方 oracle 变更时须随同代码提交一并更新）。
OFFICIAL_GOLDEN_SHA256 = 'a183c80600810aa99ec6a35adc8a7e38c42597b19047a3cee1784ff77dcd5f99'
BASELINE_SNAPSHOT = Path(__file__).resolve().parents[1] / 'inputs' / 'production-353.yaml'

TOLERANCE = 1e-6
# 数值字段（逐车，容差 1e-6）
NUMERIC_FIELDS = (
    'equivalent', 'paper_density', 'density', 'r', 'local_typical_density', 'vs_same_price', 'p0', 'k',
)
# 精确字段（逐车，必须类型与取值都相等；rank 为 JSON 整数，逐车比对名次）
EXACT_FIELDS = ('name', 'rank', 'price_band_id', 'price_band', 'r_band_id', 'r_band', 'gate')
# 页面显示精度（小数位/等效位，用于说明「取更严者」）；发布产物保存未舍入值。
# vs_same_price 以小数存储（0.154 = +15.4%），页面按整数百分比显示，步长 0.01（等效 2 位小数）。
DISPLAY_DIGITS = {
    'equivalent': 2,
    'paper_density': 3,
    'density': 3,
    'r': 2,
    'local_typical_density': 3,
    'vs_same_price': 2,
    'p0': 2,
}


def field_tolerance(field: str) -> float:
    '返回数值字段的对账容差：1e-6 与页面显示精度（10^-显示位数）更严者。'
    digits = DISPLAY_DIGITS.get(field)
    if digits is None:
        return TOLERANCE
    return min(TOLERANCE, 10.0 ** (-digits))


def reconcile_results_doc(doc: dict, golden: dict) -> list:
    '把发布结果文档与官网 golden 逐车对账；返回不一致描述列表（空列表 = 全部通过）。'
    errors = []
    if not isinstance(doc, dict):
        return ['对账输入格式错误：发布结果不是 JSON 对象']
    if not isinstance(golden, dict):
        return ['对账输入格式错误：golden 不是 JSON 对象']
    rows = doc.get('results')
    wants = golden.get('rows')
    if not isinstance(rows, list) or not isinstance(wants, list):
        return ['对账输入格式错误：发布结果或 golden 缺少 rows/results 列表']
    if doc.get('model_version') != golden.get('model_version'):
        errors.append(f"模型版本不一致：发布 {doc.get('model_version')!r}，golden {golden.get('model_version')!r}")
    if len(wants) != golden.get('online_car_count'):
        errors.append(f"golden 行数 {len(wants)} 与 online_car_count {golden.get('online_car_count')} 不一致")
    if len(rows) != len(wants):
        errors.append(f'车型数不一致：发布 {len(rows)} 款，golden {len(wants)} 款')
    got_by_id = {}
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            errors.append(f'发布结果第 {i} 行不是 JSON 对象')
            continue
        rid = row.get('id')
        if not isinstance(rid, str) or not rid:
            errors.append(f'发布结果第 {i} 行缺少有效 id，无法逐车对账')
            continue
        if rid in got_by_id:
            errors.append(f'发布结果 id 重复：{rid}')
        got_by_id[rid] = row
    want_ids = []
    valid_wants = []
    for i, w in enumerate(wants):
        if not isinstance(w, dict):
            errors.append(f'golden 第 {i} 行不是 JSON 对象')
            continue
        wid = w.get('id')
        if not isinstance(wid, str) or not wid:
            errors.append(f'golden 第 {i} 行缺少有效 id')
            continue
        want_ids.append(wid)
        valid_wants.append(w)
    if len(set(want_ids)) != len(want_ids):
        errors.append('golden 夹具 id 重复')
    want_id_set = set(want_ids)
    missing = [rid for rid in want_ids if rid not in got_by_id]
    extra = [rid for rid in got_by_id if rid not in want_id_set]
    for rid in missing:
        errors.append(f'发布结果缺少 golden 中的车型：{rid}')
    for rid in extra:
        errors.append(f'发布结果出现 golden 之外的车型：{rid}')
    for want in valid_wants:
        rid = want.get('id')
        row = got_by_id.get(rid)
        if row is None:
            continue
        label = f"{rid} {want.get('name', '')}".strip()
        for field in EXACT_FIELDS:
            got, exp = row.get(field), want.get(field)
            if type(got) is not type(exp) or got != exp:
                errors.append(f'{label} 的 {field} 不一致：发布 {got!r}，官网 {exp!r}')
        for field in NUMERIC_FIELDS:
            got, exp = row.get(field), want.get(field)
            if isinstance(got, bool) or not isinstance(got, (int, float)):
                errors.append(f'{label} 的 {field} 不是数值：{got!r}')
                continue
            if isinstance(exp, bool) or not isinstance(exp, (int, float)):
                errors.append(f'{label} 的 {field} 在 golden 中不是数值：{exp!r}')
                continue
            tol = field_tolerance(field)
            diff = abs(float(got) - float(exp))
            if not (diff <= tol):  # NaN 也视为不一致
                errors.append(
                    f'{label} 的 {field} 超出容差：发布 {got!r}，官网 {exp!r}，差值 {diff:.3g} > {tol:g}')
    return errors


def golden_digest(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def verify_golden_integrity(golden_path: Path):
    '读取 golden 夹具并校验官方摘要绑定；返回 (golden 文档, 摘要, 错误列表)。'
    golden_path = Path(golden_path)
    if not golden_path.is_file():
        return None, None, [f'golden 夹具不存在：{golden_path}']
    try:
        raw = golden_path.read_bytes()
    except OSError as exc:
        return None, None, [f'golden 夹具无法读取：{golden_path}：{exc}']
    digest = hashlib.sha256(raw).hexdigest()
    if digest != OFFICIAL_GOLDEN_SHA256:
        return None, None, [f'golden 夹具摘要与官方绑定不一致（夹具被改动或不是官方 oracle）：{golden_path}，实际 {digest}，应为 {OFFICIAL_GOLDEN_SHA256}']
    try:
        golden = json.loads(raw.decode('utf-8'))
    except (OSError, ValueError) as exc:
        return None, digest, [f'golden 夹具无法解析：{golden_path}：{exc}']
    return golden, digest, []


def check_release_integrity(rpath: Path, mpath: Path) -> list:
    '校验发布产物完整性：manifest 必须存在且为对象，results.json 的 SHA-256 必须等于 manifest.results_sha256。'
    if not Path(mpath).is_file():
        return [f'发布目录缺少 manifest.json，无法校验 results.json 完整性：{mpath}']
    try:
        m = json.loads(Path(mpath).read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        return [f'manifest.json 无法解析：{mpath}：{exc}']
    if not isinstance(m, dict):
        return ['manifest.json 格式错误（应为 JSON 对象）']
    actual = hashlib.sha256(Path(rpath).read_bytes()).hexdigest()
    if m.get('results_sha256') != actual:
        return ['results.json 哈希与 manifest 不一致（发布产物被改动）']
    if m.get('golden_sha256') is not None and m.get('golden_sha256') != OFFICIAL_GOLDEN_SHA256:
        return ['manifest 的 golden_sha256 与官方 golden 绑定不一致']
    return []


BASELINE_INPUT_FIELDS = ('name', 'p0', 'k', 'k3', 'k_clause', 'gate', 'items', 'dims')


def reconcile_non_golden(target: Path) -> list:
    """非生产快照对账：产物重算完整 + 基线 353 款输入与权重冻结不变（允许新增车改变相对名次）。"""
    rpath = target / 'results.json'
    mpath = target / 'manifest.json'
    errors = check_release_integrity(rpath, mpath) if rpath.is_file() else [f'缺少 results.json：{target}']
    pub = Path(__file__).resolve().parent / 'publish.py'
    proc = subprocess.run([sys.executable, str(pub), '--verify', str(target)],
                          cwd=str(pub.parents[2]), capture_output=True, text=True, timeout=180)
    if proc.returncode != 0:
        errors.append('publish --verify 全字段重算失败：' + (proc.stderr or proc.stdout).strip()[:500])
    if errors:
        return errors
    m = json.loads(mpath.read_text(encoding='utf-8'))
    snap_path = target / 'snapshot.yaml'
    wpath = target / 'weights.yaml'
    if not BASELINE_SNAPSHOT.is_file():
        return [f'缺少冻结基线快照：{BASELINE_SNAPSHOT}']
    base_cars = yaml.safe_load(BASELINE_SNAPSHOT.read_text(encoding='utf-8'))['cars']
    cars = yaml.safe_load(snap_path.read_text(encoding='utf-8'))['cars']
    got_by_id = {c.get('id'): c for c in cars}
    if len(got_by_id) != len(cars):
        errors.append('snapshot.yaml 存在重复 id')
    for bc in base_cars:
        bid = bc.get('id')
        gc = got_by_id.get(bid)
        if gc is None:
            errors.append(f'非 golden 快照删除了基线车型：{bid} {bc.get("name")}')
            continue
        for field in BASELINE_INPUT_FIELDS:
            if field in bc and gc.get(field) != bc.get(field):
                errors.append(f'基线车型 {bid} 的 {field} 被改动：{gc.get(field)!r} ≠ {bc.get(field)!r}')
    base_weights = BASELINE_SNAPSHOT.parent.parent / 'config' / 'weights' / 'v3.7.yaml'
    if hashlib.sha256(wpath.read_bytes()).hexdigest() != hashlib.sha256(base_weights.read_bytes()).hexdigest():
        errors.append('非 golden 快照 weights.yaml 与冻结 v3.7 权重不一致')
    return errors


def reconcile_release(target: Path, golden_path: Path) -> list:
    '读取发布目录（或 results.json 文件）与 golden 夹具并对账；返回不一致列表。只读。'
    target = Path(target)
    golden_path = Path(golden_path)
    golden, _digest, gerrs = verify_golden_integrity(golden_path)
    if gerrs:
        return gerrs
    if target.is_dir():
        rpath = target / 'results.json'
        mpath = target / 'manifest.json'
        mdoc = None
        if mpath.is_file():
            try:
                mdoc = json.loads(mpath.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                mdoc = None
        if isinstance(mdoc, dict) and mdoc.get('golden_sha256') is None and golden_path == DEFAULT_GOLDEN:
            return reconcile_non_golden(target)
    else:
        rpath = target
        mpath = target.parent / 'manifest.json'
    if not rpath.is_file():
        return [f'发布结果不存在：{rpath}']
    try:
        doc = json.loads(rpath.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        return [f'发布结果无法解析：{rpath}：{exc}']
    errors = check_release_integrity(rpath, mpath)
    errors.extend(reconcile_results_doc(doc, golden))
    return errors


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description='DensityPick 发布门禁：官网 353 款全量 golden 逐车对账')
    ap.add_argument('--release', required=True, help='发布目录（含 results.json / manifest.json）或 results.json 文件（同目录需有 manifest.json）')
    ap.add_argument('--golden', default=str(DEFAULT_GOLDEN), help='官网 golden 夹具 JSON（须与官方摘要绑定一致）')
    args = ap.parse_args(argv)
    golden_path = Path(args.golden)
    errors = reconcile_release(Path(args.release), golden_path)
    if errors:
        for e in errors:
            print(f'❌ 对账失败：{e}', file=sys.stderr)
        print(f'❌ golden 对账未通过：{len(errors)} 处不一致', file=sys.stderr)
        return 1
    golden = json.loads(golden_path.read_text(encoding='utf-8'))
    n = len(golden.get('rows', []))
    mfile = (Path(args.release) / 'manifest.json') if Path(args.release).is_dir() else (Path(args.release).parent / 'manifest.json')
    m = json.loads(mfile.read_text(encoding='utf-8'))
    if m.get('golden_sha256') is None and golden_path == DEFAULT_GOLDEN:
        print(f'✅ 非 golden 快照对账通过：{m["car_count"]} 款全字段重算一致，基线 353 款输入与 v3.7 权重冻结未改动')
    else:
        print(f'✅ 对账通过：{n} 款逐车一致（数值容差 {TOLERANCE:g} 与页面显示精度更严者；名次逐车比对）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
