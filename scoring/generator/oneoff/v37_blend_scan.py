#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v3.7 混合权重敏感性扫描（oneoff，幂等）：
主主观权重(v3.5 定版) × CRITIC 客观权重(critic-collinearity.json) 逐项混合，
α 扫描 0→1，输出 Top10 翻动 / Top50 流动率 / 星级翻转 / 价位段榜首变化 曲线，
供选择「对 Top10 翻动最小的稳健混合点」。只做诊断，不改任何定版产物。"""
import json
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "scoring/engine"))
from score import load_weights, score_car, price_band  # noqa: E402
from bands import stars_from_pct  # noqa: E402

INPUT = REPO / "archive/v3.7-340/site-batch-inputs.yaml"
W35 = REPO / "scoring/config/weights/v3.5.yaml"
CRITIC = REPO / "scoring/verification/critic-collinearity.json"

w35 = load_weights(W35)
critic = json.loads(CRITIC.read_text(encoding="utf-8"))
data = yaml.safe_load(INPUT.read_text(encoding="utf-8"))
cars = data["cars"]

# 30 项主观权重（v3.5 item_weights，合计=100）与 CRITIC 客观权重（合计=1，×100 归一）
subj = {k: float(v["weight"]) for k, v in w35["items"].items()}
s_total = sum(subj.values())
obj = {k: v * 100.0 for k, v in critic["critic_weights"].items()}
o_total = sum(obj.values())
ITEMS = list(subj)
assert abs(s_total - 100) < 1e-6
# CRITIC 权重 JSON 存四位小数、合计 0.9998 —— 先重归一到 100 再混合，杜绝口径漂移
obj = {k: v / sum(obj.values()) * 100.0 for k, v in obj.items()}
o_total = sum(obj.values())
assert abs(o_total - 100) < 1e-6


def blend(alpha: float) -> dict:
    """逐项混合：w = (1-α)·主观 + α·CRITIC（两项均归一到 100）；维度权重=维内项合计。
    维内归一不变性保证维度分只受维内相对结构影响，混合后七维分→当量→R 自动重算。"""
    items = {k: (1 - alpha) * subj[k] + alpha * obj[k] for k in ITEMS}
    dims = {}
    for d in ["S", "D", "A", "C", "T", "P", "F"]:
        dims[d] = round(sum(v for k, v in items.items() if k.startswith(d)), 4)
    return {"dims": dims, "items": {k: round(v, 4) for k, v in items.items()}}


def run(alpha: float):
    wb = {"version": f"blend-a{alpha}", "dims": blend(alpha)["dims"],
          "anchor": w35["anchor"], "items": w35["items"]}  # items 结构仅占位（inputs 已给逐项分→dims 用混合维度权重）
    # 注意：inputs 全部带 30 项逐项分，items_to_dims 用 wb["items"] 的维内相对权重归一。
    # 混合需在「项权重」层生效，故这里直接用混合后的 items 覆盖。
    mixed = blend(alpha)
    wb["items"] = {k: {"name": w35["items"][k]["name"], "weight": mixed["items"][k]} for k in ITEMS}
    results = [score_car(c, wb) for c in cars]
    pcts = _band_pcts(results)
    for res, (pct, bn) in zip(results, pcts):
        res["pct"], res["stars"] = pct, stars_from_pct(pct)[0]
    return results


def _band_pcts(results):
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


def ranked(results):
    """历史扫描脚本口径（曾按 gate ❌ 不进榜排序）；现行口径已改为门槛只标注、不改分不改排序。"""
    rs = [r for r in results if r["gate"] != "❌"]
    rs.sort(key=lambda x: -x["r"])
    return rs


base = run(0.0)
base_rank = [r["name"] for r in ranked(base)]
base_top10 = set(base_rank[:10])
base_top50 = set(base_rank[:50])
base_stars = {r["name"]: r["stars"] for r in base}
base_leader = {}
for r in ranked(base):
    b = r["price_band"]
    if b not in base_leader:
        base_leader[b] = r["name"]

print(f"基线 α=0（v3.5 定版）：Top10 = {base_rank[:10]}\n")
print(f"{'α':>5} {'Top10留存':>9} {'Top10翻动':>9} {'Top50流动率':>10} {'星级翻转':>8} {'段榜首翻动':>9}  新Top10首名变化")
for a in [i / 20 for i in range(0, 21)]:
    res = run(a)
    rk = [r["name"] for r in ranked(res)]
    t10 = set(rk[:10])
    churn10 = len(base_top10 - t10)
    flow50 = len(base_top50 - set(rk[:50]))
    flips = sum(1 for r in res if base_stars.get(r["name"]) != r["stars"])
    leaders_new = {}
    for r in ranked(res):
        b = r["price_band"]
        if b not in leaders_new:
            leaders_new[b] = r["name"]
    lchurn = sum(1 for b in base_leader if leaders_new.get(b) != base_leader[b])
    first_change = "" if rk[0] == base_rank[0] else f"→ {rk[0]}"
    print(f"{a:>5.2f} {10-churn10:>7}/10 {churn10:>7}款 {flow50:>8}/50 {flips:>6}款 {lchurn:>7}/4段  {first_change}")

# 细看 α=0.30 的对照明细
res = run(0.30)
rk = [r["name"] for r in ranked(res)]
print("\n── α=0.30 Top10 新旧对照（旧→新）──")
base_pos = {n: i + 1 for i, n in enumerate(base_rank)}
for i, n in enumerate(rk[:10]):
    old = base_pos.get(n, "新进")
    print(f"  {i+1:>2}. {n}  (旧 #{old})")
print("\n── α=0.30 掉出旧 Top10 ──")
t10n = set(rk[:10])
for i, n in enumerate(base_rank[:10]):
    if n not in t10n:
        new = rk.index(n) + 1 if n in rk else "50外"
        print(f"  {n}  旧 #{i+1} → 新 #{new}")
