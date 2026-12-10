#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
官网全量落分引擎（autofill）—— 三线参数卡事实 → 30 项逐项分（7 维 30 项，v3.4 锚点规则）
====================================================================
流程：scoring/facts/line_*.py（事实库，仅事实不含分数）
  → 本脚本按 docs/model-spec.md §3 锚点规则逐项落分（每项带证据级 A/B/△）
  → 生成 scoring/inputs/site-batch-inputs.yaml（30项逐项分+证据级+P0价格+时间戳+优缺点备注）
  → scoring/generator/sitegen.py 消费生成全站页面。

落分纪律（与 docs/guides/evidence-grading.md 一致）：
  - 官方/多源一致（A）才给高档位；单源/推定标 △ 只取保守档；
  - 缺证据不臆造：缺证据项按中性档落分并标 △（叙事统一：scoring-rules §3「缺证据不赋证据档」，非「零分」）；
    「未披露」与「确认无配置」自 v3.5-P0 起区分（scoring-rules §3.1）；
  - **未披露分类治理（v3.6 起生效，scoring-rules §3.2）**：14 条未披露类条款分两类——
    「披露义务类」（官网配置表/工信部必载的客观参数：C1/C2/C3/C6/T1/D3/A2/S2 共 8 项 9 条）
    未披露一律按该锚阶梯**最低自证档保守推定并标 △**（沉默不得高于任何自证档）：
      C2 电压未标注/存疑 3.0△→1.5△｜D3 电控未披露 3.0△→1.2△｜A2 NOA 未披露 3.0△→1.8△｜
      T1 芯片未披露 2.8△→2.2△｜C6 V2L 未核实 3.0△→2.6△｜C3 未标注 2.8△ / S2 待确认 2.8△ / C1 未标注 −0.4△ 维持（均已低于最低自证档）；
    「时间性缺失类」（依赖时间积累的第三方实测/口碑：C4/D6/D4/F4/P3 共 5 条）保留中性档（新车爬坡期不算产品缺陷）；
  - 同步产出「信息披露度」标签（disclosure 字段）：披露义务 8 项中沉默项 0=全披露 / 1-3=部分披露 / ≥4=未披露；
  - 电池供应商四档口径（scoring-rules §7）：一线自研不罚不奖，混供 ×0.85 乘法折价（引擎已对齐乘法）；
  - 1000V/900V 按 800V 满分口径（v3.4 条款）；
  - 无第三方冬测 → C4=3.0△（时间性缺失类，不算产品缺陷）；
  - 冰箱/彩电等冗余项不计分（v3.4 冗余压缩条款）。

用法：python scoring/generator/autofill.py --line A     # 第1批：仅A线（20万+档12车系+Lafa5）并合并 v3.4 池内 50 款
      python scoring/generator/autofill.py --line B     # 第2批：追加B线（15-20万档6车系），A线事实库与515Max修正始终生效
      python scoring/generator/autofill.py --line ALL   # 第3批：三线全量收官（追加C线10-15万档32车系+A00参考区底账+池内标注）
"""
import argparse
import copy
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "facts"))   # 兼容垫片：facts/ 事实库
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))  # 兼容垫片：engine/ 打分引擎
import yaml

from score import DIM_ORDER, DIM_NAMES
import line_a as FA

REPO = Path(__file__).resolve().parents[2]
SERIES_NAMES = {  # site series slug → (车系名, 品牌)，与 sitegen.SERIES 同源
    "a05": "零跑A05", "a10": "零跑A10", "b10": "零跑B10", "c10": "零跑C10", "lafa5": "零跑Lafa5",
    "qinplus": "秦PLUS", "haibao06": "海豹06", "haishi05": "海狮05", "haishi06": "海狮06EV",
    "songpro": "宋Pro", "songultra": "宋Ultra", "yuanplus": "元PLUS", "hanev": "汉EV",
    "datangev": "大唐EV", "haitun": "海豚", "mg4": "MG4/MG4X", "mg07": "MG07", "lingke20": "领克20",
    "a06": "启源A06", "q06": "启源Q06", "shenlan-l06": "深蓝L06", "shenlan-l07": "深蓝L07",
    "shenlan-s05": "深蓝S05", "shenlan-s07": "深蓝S07", "galaxy-e5": "银河E5", "galaxy-e8": "银河E8",
    "galaxy-tt": "银河TT", "xingyuan": "星愿", "aion-i60": "AION i60", "firefly": "萤火虫",
    "id-aura": "ID.AURA T6", "zeekr-007": "极氪007", "p7plus": "小鹏P7+", "mona-m03": "MONA M03",
    "mona-l03": "MONA L03", "titan7": "钛7EV", "xiaomi-su7": "小米SU7", "xiaomi-yu7": "小米YU7",
    "n70": "小米澎程N70", "n90": "小米澎程N90", "lixiang-i6": "理想i6", "lixiang-l6": "理想L6",
    "model-3": "Model 3", "model-y": "Model Y", "gwm-h10": "长城H10",
    # D线 · 2026新车补充建库批（2026-12-09）
    "bozhi3x": "铂智3X", "miniev5": "宏光MINIEV五代", "qq3ev": "奇瑞QQ3 EV", "bentao": "奔腾小马五门版",
    "bingopro": "缤果Pro", "t03": "零跑T03", "aion-yplus": "AION Y Plus", "aion-ut": "AION UT Super",
    "aion-rt": "AION RT", "q05": "启源Q05", "xingguang730": "五菱星光730 EV", "alfa-t7": "极狐阿尔法T7",
    "betas3": "极狐贝塔S3", "nano01": "东风纳米01", "idera5x": "大众ID.ERA 5X", "id4crozz": "大众ID.4 CROZZ",
    "icar-v23": "iCAR超级V23", "lingke10": "领克10", "lingke10plus": "领克10+", "m8ev": "问界新M8纯电",
    "ix3": "宝马新世代iX3", "xp7": "小鹏P7", "g7": "小鹏G7", "zeekr-001": "极氪001", "zeekr-7x": "极氪7X",
    "bozhi7": "铂智7", "q6letron": "奥迪Q6L e-tron", "a6letron": "奥迪A6L e-tron", "z9s": "腾势Z9S",
    "ls8neo": "智己LS8 NEO", "nx8": "日产NX8", "glcev": "奔驰纯电GLC L", "es6": "蔚来ES6", "es8": "蔚来ES8",
    "l80": "乐道L80", "v8ev": "享界V8纯电", "taishan": "岚图泰山", "yjx9ev": "东风奕境X9纯电",
}
LINE_TAG = {"line_a": "A线", "line_b": "B线", "line_c1": "C线", "line_c2": "C线", "line_d": "D线"}
DATA_POINT = "2026-11-28 ~ 11-30"


# ───────────────────────────── 30 项锚点规则（v3.5-P0 对齐版） ─────────────────────────────
# 2026-12-05 v3.5 第1批·P0 合规修复：12 处文档↔引擎锚点漂移全部对齐（审查报告 §四总表）；
# C3 阶梯补洞（三合一/10合1/12-15合1/超集降档）；「未披露（3.0△）vs 确认无配置（低档）」
# 区分条款落地（scoring-rules §3.1）：字段显式缺省=确认无（A 级官方配置表全量核对），
# 结构性未采集（susp/adas 主体缺失）=未披露 3.0△。
def r_S1(f):
    b = f["bags"]
    if b is None: return 3.0, "△", "气囊数未披露"
    base = 4.8 if b >= 12 else 4.6 if b >= 9 else 4.2 if b >= 7 else 4.0 if b >= 6 else 3.2
    body = 0.2 if ("高强钢" in str(f.get("body_note", "")) or b and b >= 9) else 0.0
    sc = min(5.0, base + body)
    # 漂移#1 对齐：中保研/C-IASI 字段入模，G+全优+9气囊 5.0 可达（宪法锚 S1）
    ci = str(f.get("ciasi") or "")
    if b >= 9 and ("G+" in ci or "全优" in ci): sc = 5.0
    return sc, ("A" if b else "△"), (f"{b}气囊" + (f"·中保研{ci}" if ci else ""))


def r_S2(f):
    p = f.get("adas_profile") or {}
    if not p: return 2.8, "△", "AEB 口径未披露（智驾档案缺位；披露义务类维持 2.8△——已低于宣传口径档 3.5-4.1，沉默惩罚成立，§3.2）"
    if not p.get("aeb"):
        if p.get("aeb") is None and "aeb" in p: return 2.8, "△", "AEB 待确认（漂移#2 对齐：补待确认=2.8 档；§3.2 维持）"
        return 1.5, p.get("ev", "A"), "无AEB（确认无，低档）"
    note = str(p.get("note", "")) + str(f.get("adas_note", ""))
    return (4.0 if ("AES" in note or "130" in note or "全速" in note) else 3.6), p.get("ev", "B"), "宣传口径折价（无第三方实测）"


def r_S3(f):
    sup = f.get("supplier") or ""
    chem = str(f.get("chem") or "")
    if "半固态" in chem: return 3.8, "B", "半固态体系"
    if sup == "first": return 4.0, "A", "一线自研体系（刀片/金钟罩/神盾级）"
    if sup == "ningde": return 3.6, "A", "宁德LFP"
    if sup in ("mix", "unknown"): return 3.4, "△", "供应商未锁定/未标注"
    return 3.4, "B", "二线体系"


def r_D1(f):
    s = str(f.get("susp") or "")
    rwd = f.get("rwd")
    if not s: return 3.0, "△", "悬架结构未披露"
    sc = 3.0
    if "双叉臂" in s and "五连杆" in s: sc = 5.0 if rwd else 4.4
    elif "双叉臂" in s: sc = 4.6
    elif "五连杆" in s: sc = 4.5 if rwd else 3.6
    elif "多连杆" in s or "H臂" in s: sc = 4.2 if rwd else 3.4
    elif "四连杆" in s: sc = 3.4
    elif "扭力梁" in s: sc = 1.5
    if "全铝" in s: sc = min(5.0, sc + 0.2)
    ev = "A" if (f.get("ev") == "A") else "B"
    return sc, ev, s


def r_D2(f):
    w = str(f.get("wheel") or "")
    s = str(f.get("susp") or "")
    # 漂移#3 对齐：补组合键「全铝摆臂+五连杆/双叉臂=5.0」（宪法锚 D2 全铝摆臂+五连杆=5.0）
    if "全铝" in s and ("五连杆" in s or "双叉臂" in s): return 5.0, "A", (w or "全铝摆臂+五连杆（组合键）")
    if not w and "全铝" not in s: return 2.8, "△", "轮毂/摆臂材质未披露"
    sc = 4.5 if "锻造" in w else 4.2 if ("全铝" in s) else 3.5 if ("铝" in w) else 3.0 if ("16" in w or "17" in w) else 1.8 if "钢" in w else 3.3
    return sc, ("B" if "未明示" in w or not w else "A"), w or "材质未明示△"


def r_D3(f):
    d = str(f.get("damp") or "")
    if not d:
        # 缺证据区分条款（scoring-rules §3.1）：悬架结构本身也未采集=未披露；
        # A 级官方配置表已全量核对（susp 有值）而无电控悬架口径=确认无，低档 1.2。
        # v3.6 披露义务类改判（scoring-rules §3.2）：未披露不再取 3.0△，按最低自证档 1.2 保守推定标 △。
        if f.get("susp") is None: return 1.2, "△", "电控悬架未披露（披露义务类：按确认无1.2保守推定，v3.6改判，§3.2）"
        return 1.2, "A", "官方配置表无电控悬架口径（确认无）"
    ev = "B" if ("△" in d or "两说" in d or "单源" in d) else "A"
    # v3.5-P1 D3 悬挂电控新阶梯（扭力梁/机械→FSD/CDC→电磁→空悬单腔→双腔→全封闭→磁流变，逐档分明）
    if "磁流变" in d: sc = 4.8
    elif ("闭式" in d or "全封闭" in d) and ("空悬" in d or "空气" in d): sc = 4.7
    elif "双腔" in d: sc = 4.5
    elif "单腔" in d: sc = 4.3
    elif "mCDC" in d: sc = 4.1 if "预瞄" in d else 4.0        # 电磁阀CDC=CDC档（B线口径）
    elif ("CCD" in d or "电磁" in d or "EDC" in d): sc = 4.3 if "预瞄" in d else 4.2   # 电磁/电控可变阻尼档
    elif ("云辇-A" in d or "魔毯" in d or "空气悬架+CDC" in d or "空气弹簧+CDC" in d or "空悬+CDC" in d):
        sc = 4.3                                             # 腔数未标，保守按单腔档
    elif any(k in d for k in ("CDC", "云辇-C", "DCC", "连续可变阻尼")): sc = 4.1 if "预瞄" in d else 4.0
    elif "FSD" in d or "FSO" in d: sc = 3.4
    elif "液压" in d or "自适应" in d: sc = 3.0
    elif "空悬" in d or "空气悬架" in d or "空气弹簧" in d: sc = 4.0   # 裸空悬（无电控阻尼标注）
    else: sc = 3.0
    return sc, ev, d


def r_D4(f):
    conf = " ".join(f.get("conf") or []) + str(f.get("note") or "")
    if "风噪" in conf and ("大" in conf or "偏" in conf): return 2.8, "B", "高速风噪/胎噪口碑实锤"
    return 3.5, "△", "无实锤（默认中性档）"


def r_D5(f):
    z = f.get("zero100")
    if z is None: return 3.0, "△", "零百未披露"
    table = [(4.0, 4.6), (5.0, 4.4), (5.5, 4.2), (6.0, 4.0), (6.5, 3.9), (7.0, 3.7), (7.5, 3.4), (8.0, 3.3), (9.0, 3.0), (11.0, 2.7)]
    sc = 2.4
    for cap, v in table:
        if z <= cap: sc = v; break
    # 漂移#4 对齐：引擎补麋鹿/操控字段（宪法锚 D5「6.2s+麋鹿80+=4.4-4.5」可达；
    # elk 字段=官方麋鹿成绩 km/h，回溯底稿后生效）
    elk = f.get("elk")
    if elk is not None and elk >= 80 and z <= 6.5: sc = max(sc, 4.4)
    return sc, "A", (f"零百{z}s" + (f"+麋鹿{elk:g}" if elk is not None else ""))


def r_D6(f):
    if f.get("d6") is not None: return f["d6"], "B", "口碑口径"
    conf = " ".join(f.get("conf") or [])
    if "投诉" in conf or "吐槽" in conf: return 2.8, "B", "口碑负反馈项"
    return 3.0, "△", "新车口碑未放量（默认中性档）"


def _tops_of(hw):
    """从智驾硬件 chip 串提取算力 TOPS。"""
    m = re.search(r"(\d{3,4})\s*TOPS", str((hw or {}).get("chip") or ""))
    return int(m.group(1)) if m else None


def r_A(f):
    p = f.get("adas_profile") or {}
    hw = f.get("hw_adas")
    acc, bsd, noa, ev = p.get("acc"), p.get("bsd"), p.get("noa"), p.get("ev", "B")
    # A1 基础辅助·高速ACC+并线
    if acc == 0: a1 = (1.5, ev, "无ACC")
    elif acc and bsd == 1: a1 = ((5.0 if ev == "A" else 4.4), ev, "ACC+并线+AEB 三件套齐")  # 漂移#7 对齐：A 级三件套齐配补至 5.0（宪法锚）
    elif acc: a1 = (3.5, "△", "ACC✅并线待核")
    else: a1 = (2.5, "△", "辅助配置未标注")
    # A2 高阶智驾·NOA（漂移#8 对齐：期货 OTA=2.8 档，宪法锚「期货=2.8（K1a 联动）」；
    # adas 档位整体缺位=未披露：v3.6 披露义务类改判（§3.2）按确认无 1.8 保守推定标 △（原 3.0△ 沉默倒挂已修），
    # 档案在而 noa=none=确认无 1.8）
    if not p: a2 = (1.8, "△", "NOA 口径未披露（披露义务类：按确认无1.8保守推定，v3.6改判，§3.2）")
    elif noa == "future": a2 = (2.8, "B", "NOA 期货 OTA（K1a 联动）")
    elif noa == "city": a2 = (4.6, ev, "城区+高速NOA现货")
    elif noa == "hwy": a2 = (3.4, ev, "高速NOA")
    else: a2 = (1.8, ev, "无NOA（确认无）")
    # v3.5-P1 A2 智驾硬件接入引擎（hw_adas 激活）：现货 NOA ±硬件调节——
    # 激光雷达或 ≥200TOPS +0.2；≤128TOPS 纯视觉 −0.2；上限 4.8 封顶（审查报告 §3.4 建议口径）
    if hw and noa in ("city", "hwy"):
        tops = _tops_of(hw); lidar = hw.get("lidar")
        adj = 0.2 if (lidar or (tops is not None and tops >= 200)) else (-0.2 if (tops is not None and tops <= 128 and not lidar) else 0.0)
        if adj:
            hwtag = ("+激光×%s" % lidar if lidar else "") + (f"+{tops}TOPS" if tops else "")
            a2 = (min(4.8, round(a2[0] + adj, 2)), hw.get("ev") or a2[1],
                  a2[2] + ("｜硬件加成" if adj > 0 else "｜硬件折减") + hwtag)
    # A3 泊车辅助（未披露/确认无区分同 A2）
    note = str(p.get("note", "")) + str(f.get("adas_note", ""))
    if noa == "city": a3 = (4.0, ev, "记忆泊车/遥控泊车档" if "记忆泊车" in note else "自动泊车档")
    elif noa == "hwy": a3 = (3.4, ev, "自动泊车")
    elif not p: a3 = (3.0, "△", "泊车口径未披露（智驾档案缺位）")
    elif acc: a3 = (3.0, "△", "泊车口径未标注")
    else: a3 = (1.8, ev, "无泊车辅助（确认无）")
    return a1, a2, a3


def r_C1(f):
    ev_ok = f.get("energy") in ("插混", "增程")
    sup = f.get("supplier") or "unknown"
    adj = {"ningde": 0.2, "first": 0.0, "qingtao": 0.1, "mix": -0.3, "unknown": -0.4, "second": 0.0, "ruipu": -0.2}
    a = adj.get(sup, -0.2)
    if ev_ok:
        r = f.get("rng_elec")
        base = 3.6 if (r or 0) >= 300 else 3.0 if (r or 0) >= 200 else 2.4 if (r or 0) >= 100 else 2.0 if (r or 0) >= 80 else 1.5 if r is not None else 3.0
        txt = f"纯电{r}km（插混/增程折算口径）"
    else:
        r = f.get("rng")
        base = 4.3 if (r or 0) >= 800 else 4.1 if (r or 0) >= 700 else 3.8 if (r or 0) >= 600 else 3.5 if (r or 0) >= 500 else 3.2 if (r or 0) >= 450 else 2.7 if (r or 0) >= 420 else 2.2 if r is not None else 3.0
        txt = f"CLTC {r}km"
    ev = "A" if r is not None else "△"
    if sup == "mix":
        # 漂移#12 对齐：混装处罚引擎改乘法 ×0.85（成文口径 scoring-rules §7③，原线性 −0.3 处罚力度仅一半）
        return max(1.0, base * 0.85), ev, txt + "；混装×0.85折价（乘法口径）"
    if sup == "unknown": ev = "△"; txt += "；供应商未标注"
    return max(1.0, base + a), ev, txt


def r_C2(f):
    v = f.get("volts")
    cm = f.get("charge_min")
    cc = f.get("charge_c")
    conf = " ".join(f.get("conf") or []) + str(f.get("note") or "")
    # v3.5-P1 C2 电压代际阶梯（400/800/900/1000V + 充电倍率子档；900/1000V 独立代际档解除 limitations §9）
    if v is not None and v >= 1000:
        if cc is not None and cc >= 9.5: return 5.0, "A", f"1000V代际+{cc:g}C兆瓦闪充"
        return 5.0, ("B" if "△" in conf else "A"), "1000V代际" + (f"+{cc:g}C" if cc is not None else "（倍率未公布△）")
    if v is not None and 900 <= v < 1000:
        return 4.9, ("B" if "△" in conf else "A"), f"{v:g}V代际" + (f"+{cc:g}C" if cc is not None else "")
    if v == 800:
        if cc is not None:
            if cc >= 9.5: return 5.0, "A", f"800V+{cc:g}C兆瓦闪充"
            if cc >= 6: return 4.8, "A", f"800V+{cc:g}C级"
            if cc >= 4.5: return 4.6, "A", f"800V+{cc:g}C级"
            if cc >= 3.5: return 4.5, "A", f"800V+{cc:g}C级"
            return 4.4, "A", f"800V+{cc:g}C级"
        if cm is not None and cm <= 12: return 4.8, "A", "800V+6C级（≤12min）"
        if cm is not None and cm <= 16: return 4.4, "A", "800V+3C级"
        return 4.2, "A", "800V（倍率未标注）"
    if v == 400:
        # 换电对冲档（v3.1 恢复）
        if "换电" in conf: return 2.2, "B", "400V+换电体系对冲（BaaS）"
        return 1.5, "A", "400V平台"
    if "800V存疑" in conf: return 1.5, "△", "800V存疑（快充时长矛盾，按最低自证档400V保守推定，v3.6披露义务类改判）"
    return 1.5, "△", "电压平台未标注（披露义务类：按最低自证档400V保守推定，v3.6改判，scoring-rules §3.2）"


def r_C3(f):
    i = str(f.get("integration") or "")
    if not i: return 2.8, "△", "集成度未标注（披露义务类维持 2.8△——已低于最低自证档三合一 3.0，沉默惩罚成立，§3.2）"
    # P0-3 阶梯补洞（审查报告 §3.2）：12-15合1≥11合1>六合一 的洞补齐；
    # 三合一=3.0 A 级基线档（不再与「未标注」同档）；「超集」等未公布几合一的体系名降 3.8△
    # （不得高于六合一自证档，宪法锚「未标注=2.8」不再被捷径架空）；中英文数字键均按长键优先。
    ladder = [("十八合一", 5.0), ("16合1", 5.0), ("18合1", 5.0),
              ("十五合一", 4.5), ("十四合一", 4.5), ("十三合一", 4.5), ("十二合一", 4.5),
              ("15合1", 4.5), ("14合1", 4.5), ("13合1", 4.5), ("12合1", 4.5),
              ("十一合一", 4.2), ("11合1", 4.2), ("非晶合金", 4.2),
              ("十合一", 4.0), ("10合1", 4.0), ("九合一", 4.0), ("9合1", 4.0),
              ("八合一", 4.0), ("8合1", 4.0),
              ("七合一", 3.8), ("7合1", 3.8),
              ("六合一", 3.6), ("6合1", 3.6),
              ("三合一", 3.0), ("3合1", 3.0)]
    for k, sc in ladder:
        if k in i: return (sc, ("△" if "△" in i else "A"), i)
    if "SiC" in i: return 4.2, ("△" if "△" in i else "A"), i
    if "超集" in i or "体系" in i or "平台" in i or "电混" in i or "电驱" in i:
        return 3.8, "△", i + "（体系名未公布几合一→未披露档，待工信部/发布会逐字核）"
    return 2.8, "△", i + "（集成度未披露）"


def r_C4(f):
    w = f.get("winter")
    erel = f.get("erel")
    if w is not None:
        sc = 3.6 if w >= 60 else 2.6 if w >= 45 else 2.2
        return sc, "A", f"冬测达成{w:g}%口径"
    if f.get("energy") in ("插混", "增程"):
        return (3.3, "B", f"亏电{erel}L口径") if erel is not None else (3.0, "△", "无实测/亏电口径未披露")
    # 漂移#10 对齐：补单源档 3.1 B（官方单源电耗口径，宪法锚 C4「单源硬数据 3.1-3.2」可达；
    # 评分依据优先级见 scoring-rules §4：冬测达成率 > 官方低温口径 > 车主统计）
    if f.get("kwh") is not None:
        return 3.1, "B", "官方单源电耗口径（单源档）"
    return 3.0, "△", "无第三方实测（2026冬测未放榜）"


def r_C5(f):
    cm = f.get("charge_min")
    if cm is None: return 3.0, "△", "快充时长未标注"
    for cap, sc in ((6, 5.0), (10, 4.8), (13, 4.0), (17, 3.4), (21, 2.8), (25, 2.5), (30, 2.2)):
        if cm <= cap: return sc, "A", f"30-80%约{cm:g}分钟"
    return 1.8, "A", f"30-80%约{cm:g}分钟"


def r_C6(f):
    v = f.get("v2l")
    if v is None: return 2.6, "△", "V2L功率未标注（披露义务类：按最低自证档3.5kW=2.6保守推定，v3.6改判，§3.2）"
    if v == 0: return 1.0, "A", "无V2L（硬计1.0）"
    sc = 5.0 if v >= 6.6 else 4.6 if v >= 6.0 else 2.6
    return sc, "A", f"V2L {v:g}kW"


def r_C7(f):
    c = f.get("curb")
    if c is None: return 2.8, "△", "整备质量未披露"
    ln = f.get("length") or 0
    if ln and ln < 4400: return (4.2 if c <= 1400 else 3.2), "A", f"整备{c:g}kg（A0/小型）"
    if ln and ln < 4750: return (3.6 if c <= 1700 else 3.0 if c <= 1800 else 2.5), "A", f"整备{c:g}kg（紧凑）"
    return (3.8 if c <= 2000 else 3.2 if c <= 2200 else 2.8 if c <= 2450 else 2.4), "A", f"整备{c:g}kg（中大型）"


def r_T1(f):
    c = str(f.get("chip") or "")
    if not c: return 2.2, "△", "座舱芯片未披露（披露义务类：按最低自证档778G=2.2保守推定，v3.6改判，§3.2）"
    # v3.5-P1 T1 座舱芯片档：华为系单列（鸿蒙/麒麟旗舰=4.3△，审查报告 §3.5）
    if any(k in c for k in ("鸿蒙", "HarmonySpace", "麒麟")): return 4.3, "B", c + "（华为系座舱单列档△）"
    if any(k in c for k in ("8295", "MT8676", "龍鹰6P", "8 Gen3", "8797", "Thor-U", "图灵", "S1 Ultra",
                            "8678", "D9000", "第三代骁龙", "三代骁龙")):
        return 4.3, ("B" if "△" in c else "A"), c
    if "8155" in c: return 3.0, ("B" if "△" in c else "A"), c
    if "Ryzen" in c: return 3.0, "A", c
    if "778G" in c: return 2.2, ("B" if "△" in c else "A"), c
    return 2.8, "△", c


def r_T2(f):
    s = str(f.get("scr") or "")
    if not s: return 2.8, "△", "屏幕口径未披露"
    base = 4.4 if "17.3" in s else 4.2 if ("15.6" in s or "15.4" in s) else 4.0 if "14.6" in s else 3.5 if "12.8" in s else 3.2
    if "HUD" in s: base = min(4.8, base + 0.1)
    return base, "A", s


def r_T3(f):
    c = str(f.get("chip") or "") + str(f.get("scr") or "")
    return (3.9, "A", "大模型语音+生态互联") if any(k in c for k in ("DeepSeek", "千问", "Flyme", "澎湃", "OS 4")) else (3.5, "B", "生态口径未详△")


def r_P1(f):
    wb = f.get("wb")
    if wb is None: return 3.0, "△", "轴距未披露"
    for cap, sc in ((2919, 5.0), (2829, 4.6), (2789, 4.0), (2739, 3.7), (2689, 3.3), (2649, 2.9), (2599, 2.6)):
        if wb > cap: return sc, "A", f"轴距{wb:g}mm"
    return 2.2, "A", f"轴距{wb:g}mm"


def r_P2(f):
    fr = f.get("frunk")
    energy = f.get("energy")
    if fr is None: return 3.0, "△", "前备箱未披露"
    if fr >= 160: return 4.5, "A", f"前备箱{fr:g}L"
    if fr >= 90: return 4.0, "A", f"前备箱{fr:g}L"
    if fr >= 65: return 3.6, "A", f"前备箱{fr:g}L"
    if fr > 0: return 3.4, "A", f"前备箱{fr:g}L"
    return (2.6 if energy in ("插混", "增程") else 2.5), "A", "无前备箱"


def r_P3(f):
    bed = str(f.get("bed") or "")
    if not bed: return 3.0, "△", "放平口径未披露"
    if "无纯平" in bed or "未验证" in bed: return 3.0, "△", "无纯平验证（默认中性档）"
    if any(k in bed for k in ("纯平", "大床", "平躺", "平整", "纯地板")):
        # 漂移#5 对齐：纯平实锤 A 级证据升 5.0 可达（宪法锚「纯平实锤=5.0」）；B 级推定维持 4.6
        return (5.0, "A", bed) if f.get("ev") == "A" else (4.6, "B", bed)
    if "放倒" in bed or "放平" in bed: return 3.8, "B", bed
    return 3.0, "△", "无纯平验证"


def r_P4(f):
    bed = str(f.get("bed") or "")
    seats = f.get("seats") or 5
    if any(k in bed for k in ("零压", "零重力", "145°")): return 4.4, "B", bed
    if "躺椅" in bed: return 4.0, "B", bed
    if seats >= 6: return 3.6, "A", f"{seats}座布局"
    return 3.4, "A", "常规5座"


def r_F1(f):
    p = COMFORT_GET(f)
    if p is None: return 2.8, "△", "舒适配置未披露"
    m = {("zero_g_full"): (4.6, "A", "双零重力+通风加热按摩"), ("front_rear"): (4.4, "A", "前排三样+后排"),
         ("full_front"): (4.0, "A", "前排通风+加热+按摩"), ("heat_vent"): (3.6, "A", "前排通风+加热"),
         ("heat_only"): (3.0, "A", "前排加热"), ("none"): (2.0, "A", "无加热通风按摩")}
    return m.get(p, (2.8, "△", "舒适配置未详"))


def COMFORT_GET(f):
    c = f.get("comfort")
    return c


def r_F2(f):
    s = f.get("spk")
    if s is None: return 3.0, "△", "扬声器未披露"
    sc = 4.8 if s >= 20 else 3.4 if s >= 14 else 3.0 if s >= 12 else 2.4 if s >= 9 else 2.2
    return sc, "A", f"{s}扬声器"


def r_F3(f):
    a = f.get("atmo")
    if a is None: return 3.0, "△", "氛围灯口径未披露"
    return (4.0, "A", "256色氛围灯") if a else (2.0, "A", "无/单色氛围灯")


def r_F4(f):
    if f.get("f4") is not None: return f["f4"], "B", "做工口碑口径"
    return 3.5, "△", "无实锤（默认中性档）"


ITEM_RULES = {
    "S1": r_S1, "S2": r_S2, "S3": r_S3,
    "D1": r_D1, "D2": r_D2, "D3": r_D3, "D4": r_D4, "D5": r_D5, "D6": r_D6,
    "C1": r_C1, "C2": r_C2, "C3": r_C3, "C4": r_C4, "C5": r_C5, "C6": r_C6, "C7": r_C7,
    "T1": r_T1, "T2": r_T2, "T3": r_T3,
    "P1": r_P1, "P2": r_P2, "P3": r_P3, "P4": r_P4,
    "F1": r_F1, "F2": r_F2, "F3": r_F3, "F4": r_F4,
}


# ───────────────────────────── 事实合并与落分 ─────────────────────────────
def merged_facts(series_key, sdef, trim):
    f = dict(sdef["common"])
    for k, v in (trim.get("o") or {}).items():
        f[k] = v
    f.setdefault("energy", trim.get("energy") or sdef["energy"])
    f["conf"] = list(trim.get("conf") or []) + list(sdef.get("conf") or [])
    f["note"] = trim.get("note", "") + str(sdef.get("note", ""))
    f["ev"] = trim.get("ev") or sdef.get("ev", "B")
    # 智驾档位解析：trim.adas > common.adas → ADAS profiles
    akey = trim.get("adas") if trim.get("adas") is not None else f.get("adas")
    f["adas_profile"] = dict(FA.ADAS.get(akey) or {})
    if f.get("adas_note"):
        f["adas_profile"]["note"] = f["adas_note"]
    return f


def auto_note(name, f, items):
    """规则化生成优｜劣备注（源自事实库，不臆造）。"""
    pros = []
    if (f.get("volts") or 0) >= 800: pros.append(f"{f['volts']}V高压" + ("+快充%dmin" % f["charge_min"] if f.get("charge_min") else ""))
    if f.get("integration") and ("合1" in str(f["integration"])): pros.append(str(f["integration"]))
    if f.get("damp") and f["damp"] not in ("None",): pros.append(str(f["damp"]))
    p = f.get("adas_profile") or {}
    if p.get("noa") == "city": pros.append("城区+高速领航" + ("+激光雷达" if p.get("lidar") else ""))
    elif p.get("noa") == "hwy": pros.append("高速领航")
    if f.get("bed") and ("纯平" in str(f["bed"]) or "大床" in str(f["bed"])): pros.append("床车口径")
    cons = [c for c in (f.get("conf") or []) if not c.startswith("⚠️")]
    for k, label in (("bags", "气囊数未披露△"), ("curb", "整备未披露△"), ("kwh", "电耗未披露△")):
        if f.get(k) is None and k != "bags" or (k == "bags" and f.get("bags") is None):
            cons.append(label)
    # 去重
    cons = list(dict.fromkeys(cons))[:4]
    pros = pros[:4] or ["按锚点中性档落分"]
    return "｜".join(["、".join(pros)]) + "｜" + "、".join(cons) if cons else "｜".join(["、".join(pros)])


def band_of(p0):
    if p0 is None: return "待核"
    if p0 < 15: return "10-15万"
    if p0 < 20: return "15-20万"
    return "20万+"


# ── v3.6 信息披露度（scoring-rules §3.2）──
# 披露义务 8 项（官网配置表/工信部必载的客观参数）；沉默档位（改判后固定值，ev=△ 且分值匹配）：
# C1 特判：供应商未标注/续航未披露时 ev 强制 △（adj −0.4 或 base 3.0 默认档）
DISCLOSURE_ITEMS = ["S2", "C1", "C2", "C3", "C6", "T1", "D3", "A2"]
SILENT_PROFILE = {"S2": 2.8, "C2": 1.5, "C3": 2.8, "C6": 2.6, "T1": 2.2, "D3": 1.2, "A2": 1.8}  # C1 按 ev=△ 特判


def disclosure_of(items: dict, evs: dict) -> dict:
    """信息披露度：披露义务 8 项中沉默项 0=全披露 / 1-3=部分披露 / ≥4=未披露（三档写死，§3.2）。"""
    silent = []
    for k in DISCLOSURE_ITEMS:
        v, e = items.get(k), evs.get(k)
        if v is None:
            continue
        if k == "C1":
            if e == "△":
                silent.append(k)
        elif e == "△" and v == SILENT_PROFILE.get(k):
            silent.append(k)
    n = len(silent)
    label = "全披露" if n == 0 else ("部分披露" if n <= 3 else "未披露")
    return {"label": label, "silent": silent, "disclosed": len(DISCLOSURE_ITEMS) - n,
            "total": len(DISCLOSURE_ITEMS)}


def score_items(f):
    """返回 items / ev map；c_only=1 时只落 C 维。"""
    items, evs = {}, {}
    a1, a2, a3 = r_A(f)
    special = {"A1": a1, "A2": a2, "A3": a3}
    for code, val in special.items():
        if f.get("c_only") and not code.startswith("C"):
            continue
        items[code], evs[code], _ = val
    for code, rule in ITEM_RULES.items():
        if f.get("c_only") and not code.startswith("C"):
            continue
        items[code], evs[code], _ = rule(f)
    return items, evs


def compute_dims(items, weights):
    """项分 → 维度分（与 score.items_to_dims 同式，仅用已落分项归一）。"""
    import yaml as _y
    w = _y.safe_load((REPO / "scoring/config/weights/v3.4.yaml").read_text(encoding="utf-8"))
    out = {}
    for d in DIM_ORDER:
        members = [(k, float(v["weight"] if isinstance(v, dict) else v))
                   for k, v in w["item_weights"].items() if k.startswith(d)]
        got = [(k, wt) for k, wt in members if k in items]
        if not got: continue
        num = sum(items[k] * wt for k, wt in got)
        den = sum(wt for _, wt in got)
        out[d] = num / den
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="官网全量落分引擎（分线灌入）")
    ap.add_argument("--line", default="A", choices=["A", "B", "ALL"],
                    help="A=仅A线（第1批）；B=追加B线（第2批）；ALL=三线全量收官（第3批，追加C线）")
    args = ap.parse_args()
    line = args.line

    weights = yaml.safe_load((REPO / "scoring/config/weights/v3.4.yaml").read_text(encoding="utf-8"))
    cars, pendings = [], []
    all_series = {}

    # A线事实库始终加载（含 515Max 口径修正行，池内 rank4 替换逻辑无条件生效）
    mods = [(FA, "A线")]
    if line in ("B", "ALL"):
        import line_b as FB
        mods += [(FB, "B线")]
    if line == "ALL":
        import line_c1 as FC1
        import line_c2 as FC2
        import line_d as FD
        mods += [(FC1, "C线"), (FC2, "C线"), (FD, "D线")]
    for mod, tag in mods:
        for k, v in mod.SERIES.items():
            v = dict(v)
            v["_line"] = tag
            all_series[k] = v

    # v3.4 池内 50 款（推荐席47＋门槛外3）：原样并入总榜基座；分线新增版本追加其上
    pool_path = REPO / "scoring/verification/v3.4-top50-inputs.yaml"
    pool = yaml.safe_load(pool_path.read_text(encoding="utf-8"))["cars"]

    n = 0
    line_cars = []
    replaced_rank = None
    for skey, sdef in all_series.items():
        site_series = sdef["site_series"]
        sname = SERIES_NAMES.get(site_series, site_series)
        gen = sdef.get("gen", "")
        for t in sdef["trims"]:
            if t.get("pending_price"):
                pendings.append(dict(series=site_series, name=f"{sname} {t['name']}", slug=t["slug"],
                                     note=t.get("price_note", "逐款价格待回填"), source="C线参数卡（逐款价格未列示）"))
                continue
            f = merged_facts(skey, sdef, t)
            items, evs = score_items(f)
            # 515Max：C 维由事实落分，其余六维沿用 v3.4 冻结值
            extra = {}
            if f.get("c_only"):
                extra["c_from_facts"] = 1
                extra["c_items"] = {k: v for k, v in items.items() if k.startswith("C")}
                extra["c_ev"] = {k: v for k, v in evs.items() if k.startswith("C")}
            p0 = t["p0"]
            band = t.get("band") or sdef.get("band") or band_of(p0)
            full_name = f"{sname} {t['name']}" if t["name"][:2] in ("20", "19") else f"{sname}{' ' + gen if gen and gen not in t['name'] else ''} {t['name']}"
            car = dict(
                name=full_name, p0=p0, k=1.0, gate=t.get("gate", "⚠️"),
                series=site_series, trim_slug=t["slug"], energy=f.get("energy"), band=band,
                items={k: round(v, 2) for k, v in items.items()},
                ev=evs, price_note=t.get("price_note", ""), data_point=DATA_POINT,
                source_line=sdef.get("_line", "三线"),
                evidence=sdef.get("sources", []),
                note=auto_note(full_name, f, items),
                dims_rule=compute_dims(items, weights) if not f.get("c_only") else None,
                conf=f.get("conf"), ann=t.get("ann"), trim_note=t.get("note", ""),
                disclosure=disclosure_of(items, evs),   # v3.6 信息披露度（scoring-rules §3.2）
            )
            car.update(extra)
            line_cars.append(car)
            n += 1

    # 池内版本口径修正替换：A 线 515Max（c_only）→ 继承池内 rank4 席位，
    # P0/电压按 A 线证据修正（C2/C5 落 400V 口径），六维沿用 v3.4 冻结值，expected 清空（待 v3.5 重排）
    # 第2批·B线池内标注（行序/报告值均不动，只挂 ann 标注）：
    #   rank30 宋Ultra EV 605领先（BSD硬门槛待核）｜rank32 S07 600智行（P0分母按15.59修正）
    #   rank34 P7+ 长续航Max（已停产，2026款615 Max旗舰同价接棒）｜rank37 汉EV 506尊贵（2026款705闪充尊贵同价接棒）
    frozen515 = next((c for c in pool if c.get("trim_slug") == "lafa5-515max" or c.get("rank") == 4), None)
    pool_keep, pool_ann = [], 0
    for c in pool:
        if c.get("rank") == 4 and "Lafa5" in c["name"]:
            replaced_rank = 4
            continue
        if c.get("rank") == 32 and "S07" in c["name"]:
            c = dict(c)
            c["p0"] = 15.59  # B线口径修正：官方指导价15.59（汽车之家/深蓝官网/58车三源一致）；14.99系上市限时权益价
            c.pop("expected", None)  # P0 分母已修正（14.99→15.59），v3.4 报告值 expected 挂旧分母——清除冻结校验，待 v3.5 重排
            c["ann"] = ("价格口径修正待v3.5重估：官方指导价 15.59 万（汽车之家车系页/深蓝官网/58车三源一致，2026-11-30核实）；"
                        "v3.4 池内分母 14.99 万为上市限时权益价、行名『（指导）』误记 17.59 万（系 725智臻 AI激光版指导价）——"
                        "本车型页分母已按 15.59 万修正，密度 0.254→0.244（K2b×0.92 口径），总榜行序与 v3.4 报告值冻结，随 v3.5 全量重排")
            c["note"] = c["note"] + "｜⚠️ P0 分母已按官方指导价 15.59 万修正（原 14.99 限时价口径，v3.4 原榜密度 0.254 冻结待 v3.5 重估）"
            pool_ann += 1
        elif c.get("rank") == 30 and "宋Ultra" in c["name"]:
            c = dict(c)
            c["ann"] = ("硬门槛复核提示（B线）：605KM领先型智驾硬件仅 4摄像头+4超声波（基础 DiPilot），官网安全辅助栏含 BSD 但"
                        "未见逐款标注并线辅助——v3.4 按 ✅ 处理存疑，若实车无 BSD 应转 ⚠️；建议到店核实后于 v3.5 重估（行值不动）")
            pool_ann += 1
        elif c.get("rank") == 34 and "P7+" in c["name"]:
            c = dict(c)
            c["ann"] = ("版本切换口径更新（B线）：池内『长续航Max 18.68万』为 2024/2025 款已停产（汽车之家 2026-11-01 在售列表仅剩 2026 款 4 款）——"
                        "2026 款 615 Max旗舰版以同价 18.68 万接棒（全域 800V+5C+图灵芯片+DCC 全系升级），官网版本库已建页；"
                        "池行报告值冻结，切换重估随 v3.5")
            pool_ann += 1
        elif c.get("rank") == 37 and "汉EV" in c["name"]:
            c = dict(c)
            c["ann"] = ("版本切换口径更新（B线）：506KM尊贵型仍在售（指导 17.98 万，终端 15.98 起清库-2 万，车主之家 2026-11-25 戳）；"
                        "2026 款 705KM闪充尊贵型同指导价 17.98 万已上市（1000V 闪充+电耗 10.8+整备 1940kg，400V△条款对新版解除），"
                        "官网版本库已建页——v3.5 双版并行或直接切换")
            pool_ann += 1
        pool_keep.append(c)
    for car in line_cars:
        if car.get("trim_slug") == "lafa5-515max" and frozen515 is not None:
            c_items = car.get("c_items") or {}
            dims = dict(frozen515["dims"])
            dims["C"] = round(compute_dims(c_items, weights)["C"], 2)
            car["rank"] = 4
            car["k"] = frozen515.get("k", 1.0)
            car["gate"] = frozen515.get("gate", "✅")
            car["dims"] = dims
            car["expected"] = {}
            car["display"] = "Lafa5 515Max（2026款清库尾销）"
            car["note"] = ("400V平台（口径修正）+快充30min｜清库10.68万售罄即止、池内P0=9.78为515Plus起售价误记——"
                           "按A线证据并经C线勘误交叉确证（两线一致）修正为11.58万指导/10.68万清库，C2/C5已按400V重落分，v3.4原榜密度0.333待v3.5重排")
        else:
            car.setdefault("rank", None)

    # 第3批·C线池内标注（line_c2.POOL_ANNOTATIONS 注册表按 rank 定位注入；已有 ann 的行不覆盖、行序与报告值不动）
    if line == "ALL":
        pa = FC2.POOL_ANNOTATIONS
        rank_of = {v["rank"]: slug for slug, v in pa.items() if v.get("rank")}
        n_pa = 0
        for i, c in enumerate(pool_keep):
            slug = rank_of.get(c.get("rank"))
            if slug and c.get("rank") != 4 and not c.get("ann"):
                d = pa[slug]
                c = dict(c)
                c["ann"] = d["ann"]
                if d.get("trim_note") and not c.get("trim_note"):
                    c["trim_note"] = d["trim_note"]
                pool_keep[i] = c
                n_pa += 1
        print(f"✔ 池内 {n_pa} 行挂 C 线标注（TT640尊享无ACC冲突⚠️/海豹06EV三口径△/元PLUS540领先/L03 550Plus/L06 560Max/S05 520智行/i60 520宁德激光/E5 550激光；rank30/32/34/37 沿用B线标注、rank4 沿用A线修正行）")

    cars = pool_keep + line_cars

    if line == "ALL":
        pendings += list(FC2.PENDING_SITE)
        out = dict(
            model_version="v3.4-site-batch3",
            source="第3批·追加C线《10-15万档全在售版本_统一口径30项参数卡要点清单_搜索员C_20261130.md》"
                   "→ line_c1/c2.py → autofill.py --line ALL 锚点规则落分；三线全量收官，基座=v3.4池内50款"
                   "（515Max按A/C线交叉确证口径修正、S07 600智行按15.59修正、TT640尊享无ACC⚠️/海豹06EV三口径△/元PLUS540领先/"
                   "宋Ultra EV 605领先BSD/P7+停产/汉EV切换/L03 550Plus/L06 560Max/S05 520智行/i60 520宁德激光/E5 550激光挂池内标注）",
            weights="scoring/config/weights/v3.4.yaml", anchor=0.27, data_point=DATA_POINT,
            k_note="新增版本 K=1.0（无历史档案）；池内 K 口径不变；三线全量收官（A/B/C），重排随 v3.5",
            cars=cars, pending=pendings,
            reference_area=FC2.REFERENCE_AREA,
            pool_annotations=FC2.POOL_ANNOTATIONS,
        )
    else:
        batch = {"A": ("v3.4-site-batch1",
                       "第1批·仅A线《官网车系全在售版本参数卡_20万+档12车系与零跑Lafa5_并行搜索员A_20261130.md》"
                       "→ line_a.py → autofill.py --line A 锚点规则落分；基座=v3.4池内50款（515Max按A线口径修正）"),
                 "B": ("v3.4-site-batch2",
                       "第2批·追加B线《15-20万档6车系全在售版本统一口径参数卡_并行搜索员B_20261130.md》"
                       "→ line_b.py → autofill.py --line B 锚点规则落分；基座=v3.4池内50款"
                       "（515Max按A线口径修正、S07 600智行P0按15.59修正、宋Ultra 605领先BSD/P7+停产/汉EV切换挂标注）")}[line]
        out = dict(
            model_version=batch[0],
            source=batch[1],
            weights="scoring/config/weights/v3.4.yaml", anchor=0.27, data_point=DATA_POINT,
            k_note="新增版本 K=1.0（无历史档案）；池内 K 口径不变；" +
                   ("B/C 线数据留待下批灌入" if line == "A" else "C 线数据留待下批灌入"),
            cars=cars, pending=pendings,
        )
    op = REPO / "scoring/inputs/site-batch-inputs.yaml"
    op.write_text(yaml.safe_dump(out, allow_unicode=True, sort_keys=False, width=120), encoding="utf-8")
    print(f"✔ line={line} 落分 {n} 款（池内基座 {len(pool_keep)} 款＋分线 {len(line_cars)} 款）→ {op.name}"
          f"（另 {len(pendings)} 款待补占位）")
    # 结构校验
    bad = [(c["name"], k, v) for c in cars for k, v in (c.get("items") or {}).items() if not (0 <= v <= 5)]
    if bad:
        print(f"✗ 越界项分 {len(bad)} 处"); [print("  ", b) for b in bad[:10]]; return 1
    # 每款必须可被 score_car 消费（dims 全或 items 全）
    from score import load_weights
    W = load_weights(REPO / "scoring/config/weights/v3.4.yaml")
    import score as _sc
    for c in cars:
        try:
            _sc.score_car(c, W)
        except Exception as e:
            print(f"✗ score_car 失败：{c['name']} → {e}")
            return 1
    sample = line_cars[0]
    print("✔ 结构校验通过：项分均在 0-5，全部可复算；样例：", sample["name"],
          {k: sample["items"][k] for k in list(sample["items"])[:6]})
    if replaced_rank is not None:
        print("✔ 池内 rank4 Lafa5 515Max 已按 A 线口径替换（P0=11.58/C2·C5按400V），原榜值挂 v3.5 重排标注")
    if pool_ann:
        print(f"✔ 池内 {pool_ann} 行挂 B 线口径标注（rank30 BSD待核 / rank32 P0→15.59修正 / rank34 停产切换 / rank37 新版接棒；行序与报告值不动）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
