#!/usr/bin/env python3
"""生成懂车帝/乘联会 2026-10 新能源销量榜 leaderboard.json。

数据源（只读）：repo/data/sales-ranking/dongchedi-oct2026-ev-candidates.md
  - 口径B表：乘联会零售口径·新能源主力车型逐车标注（50 行，程序化解析）
  - 口径C补充（增程/插混 4 款）与其他纯电补充（4 款）：散句硬编码，逐条注明来源行

口径红线：
  - 榜单覆盖以证据为界（58 款），不凑 100；11月全月榜截至 2026-11-28 尚未发布。
  - 分桶按「起售指导价」：<10万 / [10,15) / [15,25) / ≥25万。
  - 评估池匹配按车系；动力合榜车系匹配其纯电/主销评估条目并在 note 说明。
  - 缺价格数据的补充款若已匹配评估池，用评估池 P0 作分桶价并在 priceText 注明。
"""
import argparse
import json
import re
import sys
from pathlib import Path

BUCKETS = [
    ("under10", "10万内", lambda p: p < 10),
    ("p10_15", "10~15万", lambda p: 10 <= p < 15),
    ("p15_25", "15~25万", lambda p: 15 <= p < 25),
    ("above25", "25万以上", lambda p: p >= 25),
]

# 口径B 表 50 行：车系 → (评估池id 或 None, 匹配说明)
EVAL_MATCH_B = {
    "吉利星愿": ("c50", "池内为星愿410中配（v3.4 报告原基准值）"),
    "元UP": (None, None),
    "零跑A10": ("c02", None),
    "宏光MINIEV": (None, None),
    "方程豹钛7": ("c36", "池内为钛7EV 675后驱；榜单为EV+PHEV合榜"),
    "启源Q05": (None, "池内Q06为另一款车系，勿混淆"),
    "奔腾小马": (None, None),
    "海豚": ("c49", "池内为海豚420活力（v3.4 报告原基准值）"),
    "宋Ultra": ("c30", "懂车帝EV单口径8,436辆对应池内宋Ultra EV；DM-i另有c23"),
    "小鹏MONA L03": ("c13", None),
    "MG4": ("c09", None),
    "五菱缤果Pro": (None, None),
    "AION i60": ("c19", None),
    "奇瑞QQ3 EV": (None, None),
    "宋Pro新能源": ("c10", "池内为宋Pro DM-i 133进取限时；榜单疑似DM+EV合榜"),
    "小米SU7": ("c40", None),
    "MG 07": ("c29", None),
    "大众ID.AURA T6": ("c26", None),
    "元PLUS": ("c12", None),
    "比亚迪大唐EV": ("c42", None),
    "深蓝S05": ("c18", "池内520智行权益；榜单为EV+增程合榜"),
    "海豹06": ("c07", "EV部分对应池内海豹06EV；DM-i另有c06"),
    "海狮06EV": ("c33", None),
    "零跑C10": ("c31", "池内另有增程版c28；榜单为EV+增程合榜"),
    "银河TT": ("c20", None),
    "海鸥": (None, None),
    "启源Q06": ("c22", None),
    "小米YU7": ("c41", None),
    "秦PLUS": ("c03", "池内为秦PLUS DM-i三代（限时）"),
    "零跑A05": ("c01", None),
    "问界M6": (None, None),
    "丰田铂智3X": (None, None),
    "海狮05EV": (None, "池内海狮05为DM-i版(c08)，EV版未评"),
    "蔚来ES8": (None, None),
    "问界M9": (None, None),
    "极狐贝塔T1": (None, None),
    "极狐阿尔法T7": (None, None),
    "特斯拉Model Y": ("c47", None),
    "五菱缤果S": (None, None),
    "零跑B10": ("c16", None),
    "firefly萤火虫": ("c21", None),
    "小鹏MONA M03": ("c24", None),
    "秦MAX": (None, None),
    "零跑C16": (None, None),
    "极狐贝塔S3": (None, None),
    "蔚来ES9": (None, None),
    "银河E5": ("c15", None),
    "AION RT": (None, None),
    "零跑C11": (None, None),
    "奇瑞风云A9": (None, None),
}

# 补充款（懂车帝20万+榜口径C + 其他纯电补充）：车系 → 条目
SUPPLEMENTS = [
    # source, series, sales, powerType, priceText, priceStart/End(None=用评估池P0), evalId, note
    ("口径C补充", "小米澎程N70", 14545, "增程", None, None, None, "增程，不满足纯电候选条件但属新能源"),
    ("口径C补充", "小米澎程N90", 12587, "增程", None, None, None, "增程"),
    ("口径C补充", "长城H10", 11006, "插混", None, None, None, "Hi4插混，非纯电"),
    ("口径C补充", "理想L6", 9727, "增程", None, None, None, "增程"),
    ("纯电补充", "极氪7X", 4515, "纯电", "22.98-26.98万", 22.98, 26.98, None),
    ("纯电补充", "乐道L60", 3395, "纯电", "19.28-25.59万", 19.28, 25.59, None),
    ("纯电补充", "小鹏P7+", 2247, "纯电", "18.68-20.88万", 18.68, 20.88, None),
    ("纯电补充", "Model 3", 1010, "纯电", "23.55万", 23.55, 23.55, "国内零售1,010辆；批发29,262含出口"),
]
SUPPLEMENT_EVAL = {
    "小米澎程N70": ("c39", None),
    "小米澎程N90": ("c46", None),
    "长城H10": ("c38", None),
    "理想L6": ("c44", None),
    "极氪7X": (None, None),
    "乐道L60": (None, None),
    "小鹏P7+": ("c34", None),
    "Model 3": ("c45", None),
}

RANGE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*[-–]\s*(\d+(?:\.\d+)?)\s*万")
SINGLE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*万")
SALES_RE = re.compile(r"(\d[\d,]*)")


def parse_price(text: str):
    m = RANGE_RE.search(text)
    if m:
        return float(m.group(1)), float(m.group(2)), m.group(0)
    m = SINGLE_RE.search(text)
    if m:
        v = float(m.group(1))
        return v, v, m.group(0)
    return None


def power_type(note: str) -> str:
    if "⚠️" in note:
        return "待核"
    if "增程" in note:
        return "含增程"
    if "合榜" in note or "EV+" in note or "插混" in note or "PHEV" in note:
        return "合榜"
    return "纯电"


def bucket_of(p: float):
    for key, label, pred in BUCKETS:
        if pred(p):
            return key, label
    raise ValueError(f"no bucket for {p}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default="..")
    ap.add_argument("--out", default="src/data")
    args = ap.parse_args()

    repo = Path(args.repo)
    md = (repo / "data/sales-ranking/dongchedi-oct2026-ev-candidates.md").read_text(encoding="utf-8")

    cars_doc = json.loads((Path(args.out) / "cars.json").read_text(encoding="utf-8"))
    pool = {c["id"]: c for c in cars_doc["cars"]}

    # --- 解析口径B表：仅取「## 二」到「## 三」之间的表格行 ---
    section = md.split("## 二、")[1].split("## 三、")[0]
    rows = []
    for line in section.splitlines():
        line = line.strip()
        if not (line.startswith("|") and line.endswith("|")):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) != 6 or not cells[0].isdigit():
            continue
        idx, series, sales_raw, power_note, level, price_raw = cells
        pr = parse_price(price_raw)
        if pr is None:
            sys.exit(f"FATAL: 口径B 第{idx}行 {series} 价格无法解析: {price_raw!r}")
        p_start, p_end, p_text = pr
        sales = int(SALES_RE.match(sales_raw.replace(",", "")).group(1))
        eval_id, match_note = EVAL_MATCH_B.get(series, (None, None))
        rows.append({
            "series": series,
            "sales": sales,
            "powerNote": power_note,
            "powerType": power_type(power_note),
            "level": level,
            "priceStart": p_start,
            "priceEnd": p_end,
            "priceText": p_text,
            "bucket": bucket_of(p_start)[0],
            "evalId": eval_id,
            "evalName": pool[eval_id]["name"] if eval_id else None,
            "note": match_note or (power_note if "⚠️" in power_note or "合榜" in power_note else None),
            "source": "口径B",
        })
    if len(rows) != 50:
        sys.exit(f"FATAL: 口径B 解析出 {len(rows)} 行，预期 50")

    # --- 补充款 ---
    for source, series, sales, ptype, p_text, p_start, p_end, note in SUPPLEMENTS:
        eval_id, match_note = SUPPLEMENT_EVAL[series]
        if p_start is None:
            if not eval_id:
                sys.exit(f"FATAL: 补充款 {series} 无价格且未匹配评估池")
            p0 = pool[eval_id]["p0"]
            p_start = p_end = p0
            p_text = f"评估池P0 {p0}万"
        if match_note:
            note = f"{note}；{match_note}" if note else match_note
        rows.append({
            "series": series,
            "sales": sales,
            "powerNote": ptype,
            "powerType": ptype,
            "level": None,
            "priceStart": p_start,
            "priceEnd": p_end,
            "priceText": p_text,
            "bucket": bucket_of(p_start)[0],
            "evalId": eval_id,
            "evalName": pool[eval_id]["name"] if eval_id else None,
            "note": note,
            "source": source,
        })

    # --- 校验 ---
    total = len(rows)
    matched = [r for r in rows if r["evalId"]]
    for r in matched:
        if r["evalId"] not in pool:
            sys.exit(f"FATAL: {r['series']} 匹配到不存在的 {r['evalId']}")
    seen = {}
    for r in rows:
        seen.setdefault(r["series"], 0)
        seen[r["series"]] += 1
    dupes = {k: v for k, v in seen.items() if v > 1}
    if dupes:
        sys.exit(f"FATAL: 车系重复 {dupes}")

    counts = {key: sum(1 for r in rows if r["bucket"] == key) for key, _, _ in BUCKETS}
    top10_counts = {key: min(10, counts[key]) for key, _, _ in BUCKETS}

    out = {
        "meta": {
            "title": "懂车帝/乘联会 新能源销量榜（2026年10月）",
            "month": "2026-10",
            "published": "2026-11-10",
            "retrieved": "2026-11-28",
            "coverage": f"新能源主力{len(rows) - len(SUPPLEMENTS)}款（口径B，乘联会零售逐车标注）+ 补充{len(SUPPLEMENTS)}款（懂车帝20万+榜口径C与其他纯电补充），共{total}款",
            "coverageNote": "用户预期「前100」受证据边界限制：仓库底稿仅覆盖58款可核数据；11月全月榜截至2026-11-28尚未发布（乘联会仅11月1-22日周度），故以10月完整月榜为准。宁缺毋滥，缺证据不上榜。",
            "bucketRule": "按起售指导价分桶：<10万 / 10~15万 / 15~25万 / ≥25万；桶内按10月零售销量降序，每桶展示前10",
            "sources": [
                "懂车帝10月乘用车零售榜（第一财经/央广网/新浪科技 2026-11-10 转引，口径A交叉核对）",
                "乘联会10月零售口径TOP50（太平洋汽车网 2026-11-18 整理 + 鸥维数据双源核对，口径B主源）",
                "懂车帝「20万以上新能源零售榜」10月版（雷军 2026-11-10 微博晒图，新浪报道，口径C补充）",
                "车型价格/在售版本：汽车之家/易车经销商/chinacarindex（2026-11月检索）",
            ],
            "disclaimer": "个人研究开源模型，不构成购车或投资建议；销量与价格为2026年10月时点数据，可能滞后；评估密度只衡量「买到什么」，不代表质量、可靠性或综合产品力。",
        },
        "buckets": [{"key": k, "label": l, "count": counts[k], "top10": top10_counts[k]} for k, l, _ in BUCKETS],
        "entries": sorted(rows, key=lambda r: -r["sales"]),
    }
    out_path = Path(args.out) / "leaderboard.json"
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"✅ 榜单 {total} 款（口径B {len(rows)-len(SUPPLEMENTS)} + 补充 {len(SUPPLEMENTS)}）")
    print(f"   评估池匹配 {len(matched)} 款: {[r['series']+'→'+r['evalId'] for r in matched]}")
    print(f"   分桶计数: {counts}  每桶展示: {top10_counts}")
    print(f"✅ 写出 {out_path} ({out_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
