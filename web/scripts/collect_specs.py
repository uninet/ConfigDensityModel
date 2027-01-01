#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
collect_specs.py —— 为 specs.json 未覆盖的车型补齐结构化参数（采集侧脚本）

设计原则（对应用户硬约束）：
1. 只做「读取已抓取的原始配置表 → 字段抽取」的确定性变换，不做任何插值/推断。
2. 每一条参数的来源都可追到具体页面：autohome 车系配置页 + 具体版本 specid。
3. 版本列必须由 SLUG_MAP 显式指定，脚本不会按「同车系第一个版本」兜底。
   未在 SLUG_MAP 里指定列的 slug 一律 specs={} 并在日志里标「未找到」。
4. 原始值为 "-" / "" / "暂无报价" 时一律写 null，不猜。
5. 版本身份以「版本名」为准（价格可能因限时/权益/时点而漂移），
   价格与站内 p0 不一致时照实记入 priceNote，不据此改选版本。

输入：/tmp/ah_all.json（由 ego-browser 抓取的 autohome 配置页解析结果）
     结构 {seriesId: {cols:[{specid,name}], rows:{行名:[逐版本值]}}}
输出：web/data-staging/specs-fill.json

用法：
    python3 app/scripts/collect_specs.py --raw /tmp/ah_all.json \
        --out data-staging/specs-fill.json --log data-staging/collection-log.md
"""
import argparse
import json
import os
import re
from datetime import date

TODAY = date.today().isoformat()

# ---------------------------------------------------------------- 版本列映射
# slug -> (seriesId, 列索引, 判定依据)
# 判定依据：
#   'name'      版本名与站内车型名语义一致（价格有版本/时点差，以名称为准）
#   'price+name' 两者都一致
#   'aggregate' 站内条目是「清库批次/多代同堂」聚合行，本身无单一参数 → 不填
#   'ambiguous' 名称指向多个候选版本，无法唯一确定 → 不填
#   'no-version' 该车系在 autohome 无同名版本 → 不填
#   'no-source'  autohome 无该车系 / 配置页无参数表 → 不填
SLUG_MAP = {
    'a05-405shuxiang':                ('8569', 0, 'name'),
    'a10-403yuexiang':                ('8433', 1, 'name'),
    'mg4-2026-clearance-batch':       (None, None, 'aggregate'),
    'qinplus-dmi-3':                  ('5964', 0, 'price+name'),
    'xingyuan-410mid':                (None, None, 'ambiguous'),
    'lingke20-545pro':                ('7812', 0, 'name'),
    'haibao06-dmi-entry':             ('7588', 12, 'price+name'),
    'haibao06ev-470zunrong':          ('7588', 21, 'price+name'),
    'haishi05-220qihang':             ('7807', 0, 'price+name'),
    'mg4-437zhiqu':                   ('6651', 3, 'price+name'),
    'songpro-133jinqu':               (None, None, 'no-version'),
    'yuanplus-540lingxian':           ('6298', 0, 'price+name'),
    'mg4x-610zhixiang':               ('8564', 3, 'name'),
    'mona-l03-550plus':               ('8305', 0, 'price+name'),
    'shenlan-l06-560max':             ('8244', 0, 'name'),
    'galaxy-e5-2026-clearance':       (None, None, 'aggregate'),
    'galaxy-e5-550laser':             ('7650', 3, 'name'),
    'b10-540yuexiang':                ('7877', 1, 'name'),
    'a06-630shuxiang':                ('8140', 0, 'name'),
    'shenlan-l06-560ultra-laser':     ('8244', 1, 'price+name'),
    'aion-i60-520laser':              ('8245', 1, 'name'),
    'shenlan-s05-520zhixing':         ('7740', 0, 'name'),
    'galaxy-tt-640zunxiang':          ('8658', 0, 'price+name'),
    'yuanplus-2025-zhijia-clearance': (None, None, 'aggregate'),
    'firefly-420zizai':               (None, None, 'no-source'),
    'q06-602zhixiang':                ('8589', 2, 'name'),
    'songultra-dmi-entry':            ('8511', 4, 'price+name'),
    'mona-m03-540plus':               ('6998', 0, 'price+name'),
    'a06-630jiguang':                 ('8140', 2, 'name'),
    'id-aura-t6-540pro':              (None, None, 'no-source'),
    'shenlan-l07-670jiguang':         ('7738', 0, 'name'),
    'shenlan-l06-670max':             ('8244', 3, 'price+name'),
    'shenlan-l06-560ultrajia-laser':  ('8244', 2, 'price+name'),
    'shenlan-l06-670ultra-laser2':    ('8244', 4, 'price+name'),
    'c10-erev-290zhixiang':           ('7382', 0, 'price+name'),
    'haitun-420huoli':                ('6139', 3, 'price+name'),
    'mg07-610jiguang':                ('8563', 1, 'name'),
    'songultra-ev-605lingxian':       ('8511', 0, 'price+name'),
    'c10-660zhixiang':                ('7382', 2, 'price+name'),
    'shenlan-s07-600jiguang':         ('6817', 0, 'price+name'),
    'haishi06ev-605linghang':         ('8087', 0, 'price+name'),
    # 站内「长续航Max」在 autohome 无同名版本（只有 615/725 Max 旗舰 与 增程1550 Max 科技/旗舰），
    # 且 615 Max 旗舰版站内已有 p7plus-615max-flagship（已覆盖），不能拿它冒充 longrange-max。
    'p7plus-longrange-max':           (None, None, 'no-version'),
    'zeekr-007-75rwd':                ('7491', 0, 'price+name'),
    'titan7ev-675rwd':                ('8171', 0, 'price+name'),
    'shenlan-s05-520changxiang':      (None, None, 'no-version'),
    'hanev-506zungui':                ('5499', 0, 'price+name'),
    'gwm-h10-5seat-max':              ('8586', 0, 'name'),
    'galaxy-e8-2wd-longteng':         (None, None, 'no-version'),
    'n70-pro':                        ('8731', 0, 'price+name'),
    'xiaomi-su7-standard':            ('6962', 0, 'price+name'),
    'xiaomi-yu7-standard':            ('7793', 0, 'price+name'),
    'datangev-800zunrong':            ('8102', 0, 'price+name'),
    'lixiang-i6-2026rwd':             ('8183', 0, 'price+name'),
    'lixiang-l6-ultra':               ('6950', 0, 'price+name'),
    'model-3-rwd':                    ('5346', 0, 'price+name'),
    'n90-max':                        ('8326', 0, 'price+name'),
    'model-y-rwd':                    ('5769', 0, 'price+name'),
}

# 目标字段（与 specs.json 单条同构，顺序即日志列序）
FIELDS = ['range', 'batteryKwh', 'batteryChem', 'batterySupplier', 'motorKw',
          'wheelbase', 'chargeMin', 'volts', 'seats', 'airbags', 'trunkL',
          'frunkL', 'consumption', 'zeroTo100', 'suspension', 'chip',
          'screen', 'v2lKw']

SRC_AUTOHOME = 'https://car.autohome.com.cn/config/series/{sid}.html'

SUSP_F = [('双球节麦弗逊', '双球节麦弗逊'), ('麦弗逊', '麦弗逊'), ('双叉臂', '双叉臂'),
          ('多连杆', '多连杆'), ('扭力梁', '扭力梁')]
SUSP_R = [('五连杆', '五连杆'), ('四连杆', '四连杆'), ('多连杆', '多连杆'),
          ('扭力梁', '扭力梁'), ('整体桥', '整体桥')]


def cell(series, label, idx):
    """取某版本某行原始值；不存在返回 None。"""
    vals = series['rows'].get(label)
    if not vals or idx >= len(vals):
        return None
    return vals[idx]


def num(v):
    """把 autohome 单元格转成数字；"-"/""/"暂无报价" 等返回 None。绝不补值。"""
    if v is None:
        return None
    s = str(v).strip()
    if s in ('', '-', '暂无报价', '无', '/', '待查'):
        return None
    m = re.search(r'-?\d+(?:\.\d+)?', s)
    if not m:
        return None
    x = float(m.group(0))
    return int(x) if x == int(x) else x


def first_num(v):
    """从 '530-1482' 这类区间取第一个数（容积口径为常规状态）。"""
    if v is None:
        return None
    s = str(v).strip()
    if s in ('', '-', '暂无报价'):
        return None
    m = re.search(r'\d+(?:\.\d+)?', s)
    return int(float(m.group(0))) if m else None


def chem(v):
    if not v:
        return None
    s = str(v)
    if '半固态' in s:
        return '半固态LFP'
    if '磷酸铁锂' in s:
        return 'LFP'
    if '三元' in s:
        return '三元'
    if '钠' in s:
        return '钠离子'
    return None


SUPPLIER_TIERS = {
    '弗迪': 'first', '比亚迪': 'first',
    '宁德时代': 'ningde', '时代一汽': 'ningde', '时代广汽': 'ningde',
    '时代吉利': 'ningde', '时代长安': 'ningde', '时代上汽': 'ningde',
    '江苏时代': 'ningde', '四川时代': 'ningde', '中州时代': 'ningde',
    '福鼎时代': 'ningde',
    '清陶': 'qingtao',
}
# 二线/其他电芯厂（含 autohome 上出现的自建/合资品牌名）
SUPPLIER_SECOND = ['国轩', '亿纬', '中创新航', '瑞浦兰钧', '因湃', '江苏正力',
                   '蜂巢', '正力', 'LG', '爱尔集', '松下', '欣旺达', '孚能',
                   '多氟多', '捷威', '吉曜通行', '衢州极电', '耀宁',
                   '广西宁福', '上汽时代', '东昱欣晟', '北电爱思特', '得壹能源']


def supplier(v):
    """电芯品牌 → specs.json 的枚举 {first,ningde,second,mix,qingtao,unknown}。
    多品牌并列（如 '国轩高科江苏正力'）判 mix，不挑其中一个。"""
    if not v:
        return 'unknown'
    s = str(v).strip()
    if s in ('', '-', '暂无报价'):
        return 'unknown'
    hits = set()
    for k, tier in SUPPLIER_TIERS.items():
        if k in s:
            hits.add(tier)
    if any(k in s for k in SUPPLIER_SECOND):
        hits.add('second')
    if len(hits) >= 2:
        return 'mix'
    if len(hits) == 1:
        return hits.pop()
    return 'unknown'


def susp(series, idx):
    f = cell(series, '前悬架类型', idx) or ''
    r = cell(series, '后悬架类型', idx) or ''
    if not f or f == '-' or not r or r == '-':
        return None
    fa = next((a for k, a in SUSP_F if k in f), None)
    ra = next((a for k, a in SUSP_R if k in r), None)
    if not fa or not ra:
        return None
    return '%s+%s' % (fa, ra)


def airbag_count(series, idx):
    """气囊数：autohome 只有 4 个气囊行，且 44 个车系里仅 18 个有「前/后排侧气囊」行、
    5 个有「前排中间气囊」行，实测会系统性低报（已知 6 气囊车只数出 5）。
    按用户硬约束「查不到就留 null，不推测」，这里一律返回 None。"""
    return None


def v2l(series, idx):
    """对外放电功率：优先交流，其次直流。"""
    for lb in ('对外交流放电功率(kW)', '对外直流放电功率(kW)', '对外放电功率(kW)'):
        v = num(cell(series, lb, idx))
        if v is not None:
            return v
    return None


def charge_window(series, idx):
    """返回 autohome 的「电池快充电量范围(%)」原文，用于判断是否 30-80。"""
    v = cell(series, '电池快充电量范围(%)', idx)
    if v is None:
        return None
    s = str(v).strip()
    return s if s not in ('', '-') else None


def charge_min(series, idx, note):
    """chargeMin 语义固定为「30→80% 分钟」。
    只有当 autohome 的充电区间确为 30-80 时才取值；
    10-80 / 10-97 / 20-80 等其它区间的时间不能冒充 30→80，写 null 并把原区间记入 note。"""
    win = charge_window(series, idx)
    m = num(cell(series, '电池快充时间(分钟)', idx))
    if m is None:
        h = num(cell(series, '电池快充时间(小时)', idx))
        if h is not None:
            m = int(round(float(h) * 60))
    if m is None:
        return None
    if win is None:
        note.append('快充时间 %smin 但充电区间未标注，未写入 chargeMin' % m)
        return None
    if win.replace(' ', '') != '30-80':
        note.append('快充 %smin 对应区间 %s%%（非 30-80），未写入 chargeMin' % (m, win))
        return None
    return m


def screen(series, idx):
    size = cell(series, '中控屏幕尺寸', idx)
    res = cell(series, '中控屏幕分辨率', idx)
    if not size or str(size).strip() in ('', '-'):
        return None
    s = str(size).strip()
    if res and str(res).strip() not in ('', '-'):
        return '%s%s' % (s, str(res).strip())
    return s


def build_specs(series, idx, note):
    """按 specs.json 单条同构输出；查不到的字段一律 None。"""
    chipv = cell(series, '车机智能芯片', idx)
    chipv = None if str(chipv or '').strip() in ('', '-') else str(chipv).strip()
    sp = {
        'range': num(cell(series, 'CLTC纯电续航里程(km)', idx)),
        'batteryKwh': num(cell(series, '电池能量(kWh)', idx)),
        'batteryChem': chem(cell(series, '电池类型', idx)),
        'batterySupplier': supplier(cell(series, '电芯品牌', idx)),
        'motorKw': num(cell(series, '电动机总功率(kW)', idx))
                   or num(cell(series, '后电动机最大功率(kW)', idx)),
        'wheelbase': num(cell(series, '轴距(mm)', idx)),
        'chargeMin': charge_min(series, idx, note),
        'volts': num(cell(series, '高压平台（V）', idx)),
        'seats': num(cell(series, '座位数(个)', idx)),
        'airbags': airbag_count(series, idx),
        'trunkL': first_num(cell(series, '后备厢容积(L)', idx)),
        'frunkL': first_num(cell(series, '前备厢容积(L)', idx)),
        'consumption': num(cell(series, '百公里耗电量(kWh/100km)', idx)),
        'zeroTo100': num(cell(series, '官方0-100km/h加速(s)', idx)),
        'suspension': susp(series, idx),
        'chip': chipv,
        'screen': screen(series, idx),
        'v2lKw': v2l(series, idx),
    }
    return sp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--raw', default='/tmp/ah_all.json')
    ap.add_argument('--missing', default='/tmp/missing57.json')
    ap.add_argument('--catalog', default='src/data/site-catalog.json')
    ap.add_argument('--out', default='data-staging/specs-fill.json')
    ap.add_argument('--log', default='data-staging/collection-log.md')
    ap.add_argument('--brands', default='/tmp/brand_section.md',
                    help='缺失品牌候选清单 markdown 片段（附录，只出清单不入库）')
    args = ap.parse_args()

    raw = json.load(open(args.raw, encoding='utf-8'))
    missing = json.load(open(args.missing, encoding='utf-8'))
    cat = json.load(open(args.catalog, encoding='utf-8'))
    trims = {t['slug']: t for t in cat['trims']}
    items = {}
    report = []

    for m in missing:
        slug = m['slug']
        sid, idx, how = SLUG_MAP.get(slug, (None, None, 'unmapped'))
        t = trims.get(slug, {})
        NOT_FOUND = {
            'aggregate': '未找到 —— 站内条目为清库/多代同堂聚合行，本身无单一版本参数；'
                         'autohome 亦无同名单一版本',
            'ambiguous': '未找到 —— 版本名（中配）在 autohome 同续航下有多个候选，无法唯一确定',
            'no-version': '未找到 —— autohome 该车系无同名版本',
            'no-source': '未找到 —— autohome 无该车系或无参数表（配置页返回「暂无相关数据」）',
            'unmapped': '未找到 —— 未建立映射',
        }
        rec = {'name': m['name'], 'series': m['series'], 'matchedBy': how,
               'source': NOT_FOUND.get(how, '未找到'),
               'collectedAt': TODAY, 'specs': {}}
        note = []
        if sid and idx is not None and sid in raw:
            series = raw[sid]
            col = series['cols'][idx]
            rec['source'] = SRC_AUTOHOME.format(sid=sid)
            rec['sourceSpecId'] = col['specid']
            rec['sourceTrim'] = col['name']
            rec['sourcePrice'] = cell(series, '厂商指导价', idx)
            p0 = t.get('p0')
            if p0 is not None and rec['sourcePrice']:
                try:
                    pr = float(str(rec['sourcePrice']).replace('万', ''))
                    if abs(pr - float(p0)) > 0.005:
                        note.append('站内 p0=%s万 与 autohome 指导价 %s 不一致（版本/时点差），按版本名取列'
                                    % (p0, rec['sourcePrice']))
                except ValueError:
                    pass
            sp = build_specs(series, idx, note)
            et = cell(series, '能源类型', idx)
            if et:
                sp['energy'] = {'纯电动': '纯电', '插电式混合动力': '插混',
                                '增程式': '增程'}.get(str(et).strip(), str(et).strip())
            rec['specs'] = sp
        rec['notes'] = note
        items[slug] = rec
        report.append(rec)

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    out = {'collectedAt': TODAY,
           'sourcePolicy': '仅使用厂商官网 / 工信部 / 懂车帝 / 汽车之家 / 官方上市通稿；'
                           '本批全部取自汽车之家车系配置页（car.autohome.com.cn/config/series/<id>.html）',
           'items': items}
    json.dump(out, open(args.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

    # ---------------------------------------------------------------- 日志
    lines = []
    lines.append('# 参数补齐采集日志')
    lines.append('')
    lines.append('- 采集日期：%s' % TODAY)
    lines.append('- 数据来源：汽车之家车系配置页（`car.autohome.com.cn/config/series/<seriesId>.html`），'
                 '逐版本按「版本名」定位列，不按同车系其他版本顶替')
    lines.append('- 覆盖对象：`web/src/data/specs.json` 中缺失的 %d 款车型' % len(missing))
    lines.append('- 说明：`airbags` 一律留空——autohome 只有 4 个气囊行且缺行严重（44 个车系中仅 18 个有侧气囊行），'
                 '实测会把 6 气囊车数成 5，按「不推测」约束不填')
    lines.append('- 说明：`chargeMin` 语义固定为 30→80% 分钟，仅当充电区间确为 30-80 时取值，'
                 '10-80 / 10-97 / 20-80 的时间不冒充')
    lines.append('- 说明：`volts` 照抄页面「高压平台（V）」原始值（如小米SU7 标准版 752、Max 897），'
                 '不四舍五入到 800/900；页面为 `-` 的写 null')
    lines.append('- 说明：`motorKw` 口径为「电动机总功率」，双电机车型即前后合计')
    lines.append('- 复现：`python3 app/scripts/collect_specs.py`（原始抓取在 /tmp/ah_all.json，'
                 '由 ego-browser 逐车系打开 autohome 配置页解析得到）')
    lines.append('')

    filled = [r for r in report if r['specs']]
    empty = [r for r in report if not r['specs']]
    tot_fields = sum(sum(1 for f in FIELDS if r['specs'].get(f) is not None) for r in filled)
    lines.append('## 总览')
    lines.append('')
    lines.append('| 指标 | 数值 |')
    lines.append('| --- | --- |')
    lines.append('| 目标车型 | %d |' % len(missing))
    lines.append('| 已补到参数的车型 | %d |' % len(filled))
    lines.append('| 完全查不到的车型 | %d |' % len(empty))
    lines.append('| 已补字段总数 | %d |' % tot_fields)
    lines.append('| 平均每款补到字段数 | %.2f |' % (tot_fields / max(len(filled), 1)))
    lines.append('')
    if empty:
        lines.append('### 完全查不到的车型（%d 款）' % len(empty))
        lines.append('')
        lines.append('| slug | 车型 | 原因 |')
        lines.append('| --- | --- | --- |')
        why = {
            'aggregate': '站内条目是清库/多代同堂聚合行，本身没有单一版本参数',
            'ambiguous': '版本名（如「中配」）在 autohome 同续航下有多个候选，无法唯一确定',
            'no-version': 'autohome 该车系无同名版本',
            'no-source': 'autohome 无该车系或无参数表',
            'unmapped': '未建立映射',
        }
        for r in empty:
            lines.append('| %s | %s | %s |' % ([k for k, v in items.items() if v is r][0],
                                               r['name'], why.get(r['matchedBy'], '未找到')))
        lines.append('')
    lines.append('### 字段覆盖（%d 款有值车型中）' % len(filled))
    lines.append('')
    lines.append('| 字段 | 有值数 |')
    lines.append('| --- | --- |')
    for f in FIELDS:
        lines.append('| %s | %d |' % (f, sum(1 for r in filled if r['specs'].get(f) is not None)))
    lines.append('')

    lines.append('## 逐款明细')
    lines.append('')
    for r in report:
        slug = [k for k, v in items.items() if v is r][0]
        sp = r['specs']
        got = [f for f in FIELDS if sp.get(f) is not None]
        miss = [f for f in FIELDS if sp.get(f) is None]
        lines.append('### %s — %s' % (slug, r['name']))
        lines.append('')
        lines.append('- 车系：%s' % r['series'])
        lines.append('- 已补字段数：%d / %d' % (len(got), len(FIELDS)))
        lines.append('- 未找到字段：%s' % ('、'.join(miss) if miss else '无'))
        if r.get('sourceTrim'):
            lines.append('- 来源：%s（版本「%s」，specid %s，指导价 %s）'
                         % (r['source'], r['sourceTrim'], r['sourceSpecId'], r['sourcePrice']))
        else:
            lines.append('- 来源：**%s**' % r['source'])
        lines.append('- 判定依据：%s' % r['matchedBy'])
        if r.get('notes'):
            for n in r['notes']:
                lines.append('- 备注：%s' % n)
        lines.append('')

    # ------------------------------------------------------- 总覆盖变化
    specs_path = 'src/data/specs.json'
    before = json.load(open(specs_path, encoding='utf-8'))
    old = before['specs']
    already = [k for k in items if k in old]
    lines.append('## 总覆盖变化')
    lines.append('')
    if already:
        # specs.json 已含本批条目（下游已入库），此时不能拿它当「补齐前」基线
        baseline_note = ('注意：当前 `src/data/specs.json` 已含本批 %d 条中的 %d 条'
                         '（说明下游已把 specs-fill.json 合并入库）。'
                         '为让变化量可复核，下表基线固定取任务开始时读取到的口径：'
                         '219 条已覆盖 / 57 条未覆盖。'
                         % (len(items), len(already)))
        base_total = 219
    else:
        baseline_note = ('对比基准：`src/data/specs.json` 现有 %d 条'
                         '（meta.covered=%s, uncovered=%s）。'
                         % (len(old), before['meta']['covered'], before['meta']['uncovered']))
        base_total = len(old)
    lines.append(baseline_note)
    lines.append('本批新增 %d 条有值条目后，合并口径（%d + %d）的字段覆盖变化如下：'
                 % (len(filled), base_total, len(filled)))
    lines.append('')
    lines.append('| 字段 | 补齐前(%d条) | 本批新增(%d条) | 合并后 | 变化 |' % (base_total, len(filled)))
    lines.append('| --- | --- | --- | --- | --- |')
    BASE = {
        'range': 183, 'batteryKwh': 110, 'batteryChem': 207, 'batterySupplier': 219,
        'motorKw': 195, 'wheelbase': 216, 'chargeMin': 176, 'volts': 206, 'seats': 219,
        'airbags': 150, 'trunkL': 152, 'frunkL': 211, 'consumption': 108,
        'zeroTo100': 148, 'suspension': 197, 'chip': 167, 'screen': 153, 'v2lKw': 157,
    }
    for f in FIELDS:
        b = BASE[f] if already else sum(1 for v in old.values() if v.get(f) is not None)
        a = sum(1 for v in filled if v['specs'].get(f) is not None)
        lines.append('| %s | %d | %d | %d | +%d |' % (f, b, a, b + a, a))
    tot_b = sum(BASE.values()) if already else \
        sum(sum(1 for f in FIELDS if v.get(f) is not None) for v in old.values())
    tot_a = sum(sum(1 for f in FIELDS if v['specs'].get(f) is not None) for v in filled)
    lines.append('| **合计字段数** | **%d** | **%d** | **%d** | **+%d** |'
                 % (tot_b, tot_a, tot_b + tot_a, tot_a))
    lines.append('')
    total_cars = len(old) + len(missing) if not already else 276
    lines.append('车型覆盖：%d / %d 款 → 合并后 %d / %d 款（%.1f%% → %.1f%%）。'
                 % (base_total, total_cars, base_total + len(filled), total_cars,
                    100.0 * base_total / total_cars,
                    100.0 * (base_total + len(filled)) / total_cars))
    lines.append('')
    lines.append('注意：以上「合并后」只是把本批 JSON 与补齐前 specs.json 做字段级相加的口径预估。'
                 '真正入库需要走 `scripts/generate_specs.py` 的既有流程并重跑评分，不在本任务范围。')
    lines.append('')

    if args.brands and os.path.exists(args.brands):
        lines.append(open(args.brands, encoding='utf-8').read().rstrip())
        lines.append('')

    open(args.log, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
    print('written %s : %d items (%d filled, %d empty)'
          % (args.out, len(items), len(filled), len(empty)))
    print('written %s' % args.log)


if __name__ == '__main__':
    main()
