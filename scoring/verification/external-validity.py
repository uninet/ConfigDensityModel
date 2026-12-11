#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Spearman 外部效度检验（P0-3，只诊断不改编排公式）
========================================
问题：配置密度分数能否预测现实市场结果（月度零售销量）？
方法：懂车帝 2026-10 零售榜 TOP50（data/sales-ranking/dongchedi-top50-2026-10.md，含榜外 i6 专项）中，
    与全库 340 款池可匹配的车系，取「车系聚合密度」（车系内逐款密度的均值为主口径、最大值为稳健口径）
    × 10 月零售销量做 Spearman 秩相关；并按价位段分层（段内控制，防「低价车销量高」的价格混杂——
    密度=每万元买到多少配置，与价格天然负相关，不分层会得伪相关）。

诚实边界（结论无论正负都如实披露）：
    1) 样本量小（可匹配车系 ~27 个、段内更少），置信区间宽，结论只作方向性参考；
    2) 销量受价格、品牌、渠道、产能、生命周期等大量非配置因素影响，密度只衡量「每万元买到什么」；
    3) 单一月份截面（2026-10），部分车型为合榜口径（MONA L03 / 宋Ultra）；
    4) 本检验不是「评分正确性」证明，评分与销量本就允许不同（评分含前瞻性配置代际）。

输出：
    scoring/verification/validity.json（机器可读）

用法：
    python scoring/verification/external-validity.py
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
import yaml
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
INPUT = ROOT / "scoring/inputs/site-batch-inputs.yaml"
WEIGHTS = ROOT / "scoring/config/weights/v3.5.yaml"
OUT_JSON = ROOT / "scoring/verification/validity.json"

# 销量底稿：懂车帝 2026-10 零售榜 TOP50 + 榜外专项（理想i6 1952）
# 销量车系名 → 池内车系匹配正则（对 site-batch-inputs 车款名逐一匹配）
SALES = [
    ("吉利星愿", 50190, r"星愿"),
    ("比亚迪元UP", 28514, r"元UP"),
    ("零跑A10", 27247, r"零跑A10"),
    ("五菱宏光MINIEV", 24518, r"宏光MINIEV"),
    ("方程豹钛7", 23663, r"钛7"),
    ("比亚迪海豚", 17160, r"海豚"),
    ("比亚迪海狮06", 16902, r"海狮06EV"),   # 合榜，池内仅 EV 口径
    ("比亚迪宋Ultra", 16844, r"宋Ultra"),   # 合榜，池内 EV+DM-i
    ("小鹏MONA L03", 16563, r"MONA L03"),   # 合榜，池内仅纯电口径
    ("MG4", 15503, r"^MG4 "),               # 不含 MG4X
    ("小米澎程N70", 14545, r"澎程N70"),
    ("广汽AION i60", 14158, r"AION i60"),
    ("比亚迪宋Pro新能源", 13928, r"宋Pro"),  # 插混，池内宋Pro DM-i
    ("小米SU7", 12954, r"SU7"),
    ("小米澎程N90", 12587, r"澎程N90"),
    ("MG 07", 12393, r"MG07"),
    ("大众ID.AURA T6", 12032, r"ID.AURA"),
    ("比亚迪元PLUS", 11954, r"元PLUS"),
    ("比亚迪大唐", 11658, r"大唐EV"),
    ("深蓝S05", 11411, r"深蓝S05"),
    ("比亚迪海豹06 DM-i", 11338, r"海豹06 DM-i"),  # 仅 DM-i 口径
    ("长城H10", 11006, r"H10"),
    ("零跑C10", 10802, r"^零跑C10"),         # 含 C10增程行（车系口径）
    ("吉利银河TT", 10483, r"银河TT"),
    ("长安启源Q06", 10105, r"Q06"),
    ("小米YU7", 10037, r"YU7"),
    ("理想L6", 9727, r"理想L6"),
    ("比亚迪秦PLUS", 9546, r"秦PLUS"),
    ("零跑B10", 9399, r"零跑B10"),
    ("比亚迪海狮05 DM-i", 9281, r"海狮05 DM-i"),
    ("零跑A05", 9249, r"零跑A05"),
    ("理想i6", 1952, r"理想i6"),             # 榜外专项（sales-ranking 底稿 §三）
]


def band(p: float) -> str:
    if p < 10: return "10万以下"
    if p < 15: return "10-15万"
    if p < 20: return "15-20万"
    return "20万+"


def main() -> int:
    data = yaml.safe_load(open(INPUT, encoding="utf-8"))
    w = yaml.safe_load(open(WEIGHTS, encoding="utf-8"))
    anchor = float(w["anchor"])
    items_order = list(w["item_weights"].keys())
    base_w = {k: float(v["weight"]) for k, v in w["item_weights"].items()}
    DIM_ORDER = ["S", "D", "A", "C", "T", "P", "F"]
    dim_w = {d: float(w["dimension_weights"][d]) for d in DIM_ORDER}

    cars = data["cars"]
    rows = []
    for c in cars:
        if c.get("items"):
            dims = {}
            for d in DIM_ORDER:
                mem = [(k, base_w[k]) for k in items_order if k.startswith(d)]
                dims[d] = sum(float(c["items"][k]) * wt for k, wt in mem) / sum(wt for _, wt in mem)
            equiv = sum(dims[d] * dim_w[d] for d in DIM_ORDER) / 100.0
        else:
            equiv = sum(float(c["dims"][d]) * dim_w[d] for d in DIM_ORDER) / 100.0
        density = equiv / float(c["p0"]) * float(c.get("k", 1.0))
        rows.append({"name": c["name"], "p0": float(c["p0"]), "density": density})

    matched = []
    for label, sales, pat in SALES:
        trims = [r for r in rows if re.search(pat, r["name"])]
        if not trims:
            print(f"⚠️ 未匹配到池内车款：{label}")
            continue
        dens_mean = float(np.mean([r["density"] for r in trims]))
        dens_max = float(np.max([r["density"] for r in trims]))
        p0_med = float(np.median([r["p0"] for r in trims]))
        matched.append({"sales_label": label, "monthly_sales": sales, "n_trims": len(trims),
                        "density_mean": round(dens_mean, 4), "density_max": round(dens_max, 4),
                        "p0_median": p0_med, "band": band(p0_med)})
    n = len(matched)
    sales_v = np.array([m["monthly_sales"] for m in matched])
    dens_v = np.array([m["density_mean"] for m in matched])
    dens_max_v = np.array([m["density_max"] for m in matched])

    rho, p = stats.spearmanr(dens_v, sales_v)
    rho_max, p_max = stats.spearmanr(dens_max_v, sales_v)

    strat = {}
    for b in ["10万以下", "10-15万", "15-20万", "20万+"]:
        idx = [i for i, m in enumerate(matched) if m["band"] == b]
        if len(idx) >= 4:
            r_b, p_b = stats.spearmanr(dens_v[idx], sales_v[idx])
            strat[b] = {"n": len(idx), "rho": round(float(r_b), 3), "p_value": round(float(p_b), 4)}

    out = {
        "sales_source": "data/sales-ranking/dongchedi-top50-2026-10.md（懂车帝 2026-10 零售榜 TOP50 + 理想i6 榜外专项）",
        "method": "车系聚合密度（逐款密度均值为主 / 最大值稳健口径）× 月度零售销量 Spearman 秩相关 + 价位段分层",
        "n_series": n,
        "matched": matched,
        "overall": {"rho_mean_aggregation": round(float(rho), 3), "p_value": round(float(p), 4),
                    "rho_max_aggregation": round(float(rho_max), 3), "p_value_max": round(float(p_max), 4)},
        "stratified": strat,
        "boundaries": [
            "样本量小（%d 车系），置信区间宽，只作方向性参考" % n,
            "销量受价格/品牌/渠道/产能/生命周期等非配置因素影响；密度只衡量「每万元买到什么」",
            "单一月份截面（2026-10），MONA L03 / 宋Ultra / 海狮06 为合榜口径（已在匹配层对齐池内可用口径）",
            "段内分层后样本更小（部分段 n<4 不报告），层内结论脆弱性更高",
        ],
    }
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"可匹配车系：{n} 个（销量 TOP50 + 榜外 i6）")
    print(f"总体 Spearman ρ（均值聚合口径）= {rho:+.3f}（p={p:.4f}）｜最大值稳健口径 ρ={rho_max:+.3f}（p={p_max:.4f}）")
    print("价位段分层（段内控制）：")
    for b, s in strat.items():
        print(f"  {b}: n={s['n']}  ρ={s['rho']:+.3f}（p={s['p_value']}）")
    print(f"\n已写出 {OUT_JSON}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
