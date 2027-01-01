#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v3.7 发版生成器（oneoff，幂等）：
1) 由 v3.5 主观权重 × CRITIC 客观权重按 α=0.30 逐项混合，用 Decimal 精确算术
   生成 scoring/config/weights/v3.7.yaml（维度合计精确 100%）；
2) 全量重算 340 款产出新旧对照：Top10 变化表 / Top50 流动率 / 星级翻转数 / 各价位段榜首变化，
   导出 scoring/verification/v37-compare.json。
"""
import json
import sys
from decimal import Decimal
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "scoring/engine"))
from score import load_weights, score_car  # noqa: E402
from bands import stars_from_pct  # noqa: E402

INPUT = REPO / "archive/v3.7-340/site-batch-inputs.yaml"
W35 = REPO / "scoring/config/weights/v3.5.yaml"
CRITIC = REPO / "scoring/verification/critic-collinearity.json"
OUT_W = REPO / "scoring/config/weights/v3.7.yaml"
OUT_CMP = REPO / "scoring/verification/v37-compare.json"

ALPHA = Decimal("0.30")  # 70/30：敏感性扫描证实 Top10 十款全保留、Top50 流动 1/50、段榜首 0 翻动

w35 = load_weights(W35)
critic = json.loads(CRITIC.read_text(encoding="utf-8"))
data = yaml.safe_load(INPUT.read_text(encoding="utf-8"))
cars = data["cars"]

subj = {k: Decimal(str(v["weight"])) for k, v in w35["items"].items()}
obj_raw = {k: Decimal(str(v)) for k, v in critic["critic_weights"].items()}
obj = {k: v / sum(obj_raw.values()) * 100 for k, v in obj_raw.items()}  # 重归一到 100
DIMS = ["S", "D", "A", "C", "T", "P", "F"]

# 逐项精确混合（4 位小数），并校验合计恰为 100
items = {k: ((1 - ALPHA) * subj[k] + ALPHA * obj[k]).quantize(Decimal("0.0001")) for k in subj}
diff = Decimal("100") - sum(items.values())
if diff:
    items["S1"] = (items["S1"] + diff).quantize(Decimal("0.0001"))  # 尾差并入最大项，量级 ≤1e-3
assert sum(items.values()) == Decimal("100"), sum(items.values())
dims = {d: sum(v for k, v in items.items() if k.startswith(d)) for d in DIMS}
assert sum(dims.values()) == Decimal("100")

HEADER = f"""# 配置密度模型 v3.7 加权层定版权重（7 维 30 项，主用）
# ══ v3.7 混合权重定案（加权层升级，打分公式链不变）══
# 构造：逐项混合 w = (1-α)·主观(v3.5 定版) + α·CRITIC 客观，α=0.30（即 70/30 主客观混合）。
#   主观源：weights/v3.5.yaml item_weights（30 项合计 100，用户价值排序定案）；
#   客观源：verification/critic-collinearity.json CRITIC 权重（Diakoulaki 1995，σ×冲突性，
#           340 款×30 项打分矩阵实测；JSON 存 4 位小数合计 0.9998，已重归一到 100 再混合）。
#   α 选择：0.05→1.00 全程 21 点敏感性扫描（oneoff/v37_blend_scan.py），α=0.30 处
#           Top10 留存 10/10、Top50 流动 1/50、星级翻转 28/340、四价位段榜首 0 翻动——
#           即管理员建议的 70/30 起步点本身就是对 Top10 翻动最小的稳健点，按定案收编。
#   推导过程与新旧口径差异：docs/weighting-basis.md §v3.7 / docs/model-spec.md。
#   维度权重=维内项权重合计（Decimal 精确算术，合计恰为 100）；R 基准锚沿用 0.27 冻结不重标，
#   R 跨版本可比性声明见 docs/r-index.md §v3.7。

model_version: v3.7
anchor: 0.27          # R 基准锚（冻结沿用，不随加权层升级重标）
dimension_weights:
"""
lines = [HEADER]
for d in DIMS:
    names = {"S": "安全", "D": "驾控底盘", "A": "智能驾驶", "C": "三电平台与补能",
             "T": "智能座舱", "P": "空间实用性", "F": "舒适做工"}
    lines.append(f"  {d}: {dims[d]}   # {names[d]}\n")
lines.append("item_weights:\n")
for k, meta in w35["items"].items():
    tag = "" if Decimal(str(meta["weight"])) == items[k] else "  # 🆕 v3.7 混合调整"
    lines.append(f"  {k}: {{name: {meta['name']}, weight: {items[k]}}}{tag}\n")
OUT_W.write_text("".join(lines), encoding="utf-8")
print(f"✔ 权重表已生成 → {OUT_W.name}（维度合计 {sum(dims.values())}%）")

# ── 全量重算 340 款：新旧对照 ──
w37 = load_weights(OUT_W)
base = [score_car(c, w35) for c in cars]
new = [score_car(c, w37) for c in cars]


def band_pcts(results):
    bands = {}
    for r in results:
        bands.setdefault(r["price_band"], []).append(r)
    out = []
    for r in results:
        g = bands[r["price_band"]]
        below = sum(1 for x in g if x["r"] < r["r"])
        ties = sum(1 for x in g if x["r"] == r["r"])
        out.append((int(round((below + 0.5 * ties) / len(g) * 100)), len(g)))
    return out


for res, (pct, bn) in zip(base, band_pcts(base)):
    res["pct"], res["stars"], res["tier"] = pct, *stars_from_pct(pct)
for res, (pct, bn) in zip(new, band_pcts(new)):
    res["pct"], res["stars"], res["tier"] = pct, *stars_from_pct(pct)


def ranked(results):
    rs = [r for r in results if r["gate"] != "❌"]
    rs.sort(key=lambda x: -x["r"])
    return rs


base_rank, new_rank = ranked(base), ranked(new)
base_pos = {r["name"]: i + 1 for i, r in enumerate(base_rank)}
new_pos = {r["name"]: i + 1 for i, r in enumerate(new_rank)}
base_names = [r["name"] for r in base_rank]
new_names = [r["name"] for r in new_rank]

top10_table = [{"new_rank": i + 1, "old_rank": base_pos.get(r["name"]),
                "name": r["name"], "r_new": round(r["r"], 2),
                "r_old": round(next(b["r"] for b in base if b["name"] == r["name"]), 2)}
               for i, r in enumerate(new_rank[:10])]
top10_out = [n for n in base_names[:10] if n not in set(new_names[:10])]
top50_flow = [n for n in base_names[:50] if n not in set(new_names[:50])]
star_flips = [{"name": n["name"], "old": b["stars"] + " " + b["tier"], "new": n["stars"] + " " + n["tier"],
               "pct_old": b["pct"], "pct_new": n["pct"]}
              for b, n in zip(base, new) if b["stars"] != n["stars"]]
leaders_old, leaders_new = {}, {}
for r in base_rank:
    leaders_old.setdefault(r["price_band"], r["name"])
for r in new_rank:
    leaders_new.setdefault(r["price_band"], r["name"])

# R 值漂移幅度（可比性声明的定量依据）
drift = max(abs(n["r"] - b["r"]) / b["r"] for b, n in zip(base, new))

compare = {
    "alpha": float(ALPHA), "blend": "70% subjective (v3.5) + 30% CRITIC",
    "weights_old": "v3.5", "weights_new": "v3.7", "n_cars": len(cars),
    "top10_table": top10_table,
    "top10_retained": 10 - len(top10_out), "top10_out": top10_out,
    "top50_flow_count": len(top50_flow), "top50_flow": top50_flow,
    "star_flip_count": len(star_flips), "star_flips": star_flips,
    "band_leaders_old": leaders_old, "band_leaders_new": leaders_new,
    "band_leader_changes": {b: [leaders_old[b], leaders_new[b]]
                            for b in leaders_old if leaders_old[b] != leaders_new[b]},
    "r_max_rel_drift": round(float(drift), 6),
    "stars_dist_new": {s: sum(1 for r in new if r["stars"] == s) for s in ["★★★★★", "★★★★", "★★★", "★★", "★"]},
}
OUT_CMP.write_text(json.dumps(compare, ensure_ascii=False, indent=1), encoding="utf-8")

print(f"\n── v3.7 Top10（新←旧）──")
for t in top10_table:
    print(f"  {t['new_rank']:>2}. {t['name']}  R {t['r_old']}→{t['r_new']}  (旧 #{t['old_rank']})")
print(f"\nTop10 留存 {compare['top10_retained']}/10｜掉出：{top10_out or '无'}")
print(f"Top50 流动 {len(top50_flow)}/50：{top50_flow or '无'}")
print(f"星级翻转 {len(star_flips)}/340；段榜首翻动 {compare['band_leader_changes'] or '无'}")
print(f"R 最大相对漂移 {float(drift)*100:.2f}%（锚 0.27 冻结下）")
print(f"新星级分布 {compare['stars_dist_new']}")
print(f"✔ 对照已导出 → {OUT_CMP.name}")
