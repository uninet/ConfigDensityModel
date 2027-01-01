#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
全库覆盖审计 · 一次性审计脚本（340 款逐款核对）—— 《全库覆盖审计报告》(docs/coverage-audit-340.md) 与
机器可读矩阵 (scoring/verification/coverage-340.yaml) 的唯一生成源；扩库/补采落库后重跑即刷新全矩阵。
只读三份输入（site-batch / v3.5-pool / weights）+ 三套复算结果不在此处（用 score.py --verify 单独复跑）。
口径：
  covered     = 有证据赋分（证据级 A=官方/多源一致 或 B=单源/口碑）
  neutral_lack= 缺证据→中性档（证据级 △：未披露/待核/默认中性），分数有效但无实证
  no_data     = 无逐项数据（v3.4 池行沿用冻结七维，无逐项证据档案），计 0 覆盖
证据源优先级：site-batch 自带 ev > v3.5-pool 定版重估 ev（按名精确匹配）> 冻结无逐项
"""
import yaml, collections, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # scoring/generator/
from autofill import disclosure_of  # 信息披露度公式（与 sitegen 渲染口径一致，v3.6 §3.2）

REPO = Path(__file__).resolve().parents[3]
DIM_ORDER = ["S", "D", "A", "C", "T", "P", "F"]
DIM_NAMES = {"S": "安全", "D": "驾控底盘", "A": "智能驾驶", "C": "三电平台与补能",
             "T": "智能座舱", "P": "空间实用性", "F": "舒适做工"}
DIM_ITEM_N = {"S": 3, "D": 6, "A": 3, "C": 7, "T": 3, "P": 4, "F": 4}
ITEMS_ALL = ["S1","S2","S3","A1","A2","A3","D1","D2","D3","D4","D5","D6","C1","C2","C3","C4","C5","C6","C7",
             "T1","T2","T3","P1","P2","P3","P4","F1","F2","F3","F4"]

def load(p):
    return yaml.safe_load((REPO / p).read_text(encoding="utf-8"))

sb = load("archive/v3.7-340/site-batch-inputs.yaml")
pool = load("scoring/inputs/v3.5-pool-inputs.yaml")
cars = sb["cars"]

# ── 1. 权重表核验（全部 6 份） ─────────────────────────────
weight_check = {}
for ver in ["v3.0", "v3.1", "v3.2", "v3.3", "v3.4", "v3.5"]:
    w = load(f"scoring/config/weights/{ver}.yaml")
    dims = {k: float(v) for k, v in w["dimension_weights"].items()}
    tot = sum(dims.values())
    items = w.get("item_weights") or {}
    per_dim_ok, per_dim_detail = True, {}
    for d, dw in dims.items():
        s = sum(float(v["weight"] if isinstance(v, dict) else v) for k, v in items.items() if k.startswith(d))
        per_dim_detail[d] = round(s, 4)
        if items and abs(s - dw) > 1e-9: per_dim_ok = False
    weight_check[ver] = {"dims_sum": round(tot, 4), "ok": abs(tot - 100) < 1e-9 and per_dim_ok,
                         "per_dim_item_sum": per_dim_detail, "n_items": len(items)}

# ── 2. 逐款打分完整性与门槛/K 核验 ─────────────────────────
pool_ev = {c["name"]: c.get("ev") for c in pool["cars"] if c.get("ev")}
pool_items = {c["name"] for c in pool["cars"] if c.get("items")}

completeness, gate_cnt, k_rows = [], collections.Counter(), []
scoreable_fail = []
for c in cars:
    name = c["name"]
    has_items = isinstance(c.get("items"), dict) and len(c["items"]) >= 1
    has_dims = isinstance(c.get("dims"), dict) and len(c["dims"]) == 7
    items_full = has_items and set(c["items"].keys()) == set(ITEMS_ALL) and all(0 <= float(v) <= 5 for v in c["items"].values())
    dims_ok = has_dims and all(d in c["dims"] for d in DIM_ORDER)
    if not (items_full or dims_ok):
        completeness.append({"name": name, "issue": "items/dims 不完整"})
    gate = c.get("gate", "")
    gate_cnt[gate] += 1
    k = float(c.get("k", 1.0))
    if abs(k - 1.0) > 1e-9:
        exp = c.get("expected") or {}
        implied = (float(exp["density"]) * float(c["p0"]) / float(exp["equivalent"])) if exp.get("density") and exp.get("equivalent") else None
        k_rows.append({"name": name, "k": round(k, 4), "gate": gate, "rank": c.get("rank"),
                       "p0": float(c["p0"]), "implied_k": round(implied, 4) if implied else None})
    if gate == "❌" and c.get("rank") is not None:
        completeness.append({"name": name, "issue": "❌ 门槛外却带 rank"})

# ── 3. 覆盖矩阵（逐款 × 30 项） ────────────────────────────
def classify(ev_map, items_keys):
    """返回 (per_dim统计, lack清单, none清单, cov_n)"""
    per_dim = {d: {"cov": 0, "lack": 0, "none": 0, "tot": DIM_ITEM_N[d]} for d in DIM_ORDER}
    lack, none_l = [], []
    cov_n = 0
    for code in ITEMS_ALL:
        d = code[0]
        if ev_map and code in ev_map:
            g = str(ev_map[code])
            if g in ("A", "B"):
                per_dim[d]["cov"] += 1; cov_n += 1
            else:  # △ 等
                per_dim[d]["lack"] += 1; lack.append(code)
        else:
            per_dim[d]["none"] += 1; none_l.append(code)
    return per_dim, lack, none_l, cov_n

car_rows, ev_source_cnt = [], collections.Counter()
for c in cars:
    name = c["name"]; sl = c.get("source_line", "")
    if c.get("c_from_facts"):          # Lafa5 2026款 515Max：C 维事实落分有 ev，其余六维冻结
        ev_map = dict(c.get("c_ev") or {}); ev_source = "partial(c-only)"
    elif isinstance(c.get("ev"), dict):
        ev_map = c["ev"]; ev_source = "site-batch"
    elif name in pool_ev:
        ev_map = pool_ev[name]; ev_source = "v3.5-pool(定版重估)"
    else:
        ev_map = {}; ev_source = "frozen(无逐项)"
    ev_source_cnt[ev_source] += 1
    per_dim, lack, none_l, cov_n = classify(ev_map, ITEMS_ALL)
    cov_rate = round(cov_n / 30, 4)
    band = c.get("band") or ("池内" if not c.get("band") else c["band"])
    # v3.6 信息披露度（scoring-rules §3.2，autofill 落分产出）：yaml 预产值优先；
    # 逐项分行（items+ev）按 autofill.disclosure_of 同一公式实时补算（与 sitegen 渲染口径一致，
    # 2026-12-10 发布同步审计：定版 47 款逐项分同源入池后不再误标「定版冻结」）；
    # 仅 dims 直录行（无逐项证据底稿）标「定版冻结(无逐项)」
    disc = c.get("disclosure")
    if disc is None and isinstance(c.get("items"), dict) and isinstance(c.get("ev"), dict):
        disc = disclosure_of(c["items"], c["ev"])
    car_rows.append({
        "name": name, "source_line": sl or "池内", "band": band, "gate": c.get("gate", ""),
        "ev_source": ev_source, "cov_n": cov_n, "coverage": cov_rate,
        "dims": {d: per_dim[d] for d in DIM_ORDER},
        "lack_items": lack, "none_items": none_l,
        "disclosure": disc["label"] if disc else "定版冻结(无逐项)",
    })

# ── 4. 聚合统计 ────────────────────────────────────────────
def agg(rows):
    per = {d: {"cov": 0, "lack": 0, "none": 0, "tot": 0} for d in DIM_ORDER}
    for r in rows:
        for d in DIM_ORDER:
            pd = r["dims"][d]
            per[d]["cov"] += pd["cov"]; per[d]["lack"] += pd["lack"]; per[d]["none"] += pd["none"]
            per[d]["tot"] += pd["tot"]
    out = {}
    for d in DIM_ORDER:
        p = per[d]; n = p["tot"]
        scored = p["cov"] + p["lack"]
        out[d] = {"name": DIM_NAMES[d], "n_items_per_car": DIM_ITEM_N[d],
                  "cov": p["cov"], "lack": p["lack"], "none": p["none"], "tot": n,
                  "rate_all": round(p["cov"] / n, 4) if n else None,
                  "rate_scored": round(p["cov"] / scored, 4) if scored else None}
    return out

dim_global = agg(car_rows)
by_line = {}
for key in sorted({r["source_line"] for r in car_rows}):
    rows = [r for r in car_rows if r["source_line"] == key]
    by_line[key] = {"n_cars": len(rows), "avg_cov": round(sum(r["cov_n"] for r in rows) / len(rows) / 30, 4),
                    "dims": {d: {"rate_all": agg(rows)[d]["rate_all"], "rate_scored": agg(rows)[d]["rate_scored"]} for d in DIM_ORDER}}
by_band = {}
for key in sorted({r["band"] for r in car_rows}):
    rows = [r for r in car_rows if r["band"] == key]
    by_band[key] = {"n_cars": len(rows), "avg_cov": round(sum(r["cov_n"] for r in rows) / len(rows) / 30, 4)}

# ── 5. 重点补采清单 ────────────────────────────────────────
# 30 项逐项粒度统计
item_stat = {code: {"cov": 0, "lack": 0, "none": 0} for code in ITEMS_ALL}
for r, c in zip(car_rows, cars):
    src_ev = (c.get("c_ev") if c.get("c_from_facts") else c.get("ev")) or pool_ev.get(c["name"]) or {}
    for code in ITEMS_ALL:
        if code in src_ev:
            item_stat[code]["cov" if str(src_ev[code]) in ("A", "B") else "lack"] += 1
        else:
            item_stat[code]["none"] += 1
item_coverage = {}
W = load("scoring/config/weights/v3.5.yaml")
for code, st in item_stat.items():
    nm = W["item_weights"].get(code, {}).get("name", code)
    scored = st["cov"] + st["lack"]
    item_coverage[code] = {"name": nm, **st,
                           "rate_all": round(st["cov"] / 340, 4),
                           "rate_scored": round(st["cov"] / scored, 4) if scored else None}

def tier(r):
    if r["ev_source"] == "frozen(无逐项)": return "无逐项"
    if r["coverage"] >= 0.8: return "充分"
    if r["coverage"] >= 0.6: return "基本充分"
    if r["coverage"] >= 0.4: return "不足"
    return "严重不足"

for r in car_rows: r["tier"] = tier(r)
prio = sorted([r for r in car_rows if r["tier"] in ("不足", "严重不足", "无逐项")],
              key=lambda r: (r["tier"] != "无逐项", r["coverage"]))
tier_cnt = collections.Counter(r["tier"] for r in car_rows)

# ── 6. 输出 ────────────────────────────────────────────────
disc_cnt = collections.Counter(r["disclosure"] for r in car_rows)   # v3.6 信息披露度分布
result = {
    "generated": "2026-12-10",
    "scope": "archive/v3.7-340/site-batch-inputs.yaml 全量 340 款（2026-12-10 v3.6 条款治理后口径）",
    "model_version": "v3.6",
    "definitions": {
        "covered": "有证据赋分（证据级 A=官方/多源一致 或 B=单源/口碑），非中性档",
        "neutral_lack": "缺证据→中性档（证据级 △：未披露/待核/默认中性），分数有效但无实证",
        "no_data": "无逐项数据（v3.4 池行沿用冻结七维），计 0 覆盖",
        "rate_all": "有证据项 / 全部计分项（含无逐项数据行，全库口径）",
        "rate_scored": "有证据项 / (有证据项+缺证据项)（在有逐项数据的行内口径）",
        "disclosure": "信息披露度（v3.6，scoring-rules §3.2）：披露义务 8 项（S2/C1/C2/C3/C6/T1/D3/A2）沉默 0 项=全披露 / 1-3=部分披露 / ≥4=未披露；池内冻结行无逐项分标「定版冻结」",
    },
    "disclosure_distribution": dict(disc_cnt),
    "ev_source_distribution": dict(ev_source_cnt),
    "weight_check": weight_check,
    "gate_distribution": dict(gate_cnt),
    "k_check": {
        "n_k_eq_1": sum(1 for c in cars if abs(float(c.get("k", 1.0)) - 1.0) < 1e-9),
        "n_k_nontrivial": len(k_rows),
        "floor": 0.80,
        "rows": k_rows,
        "clause_family_map": {
            "MG4 437智趣": "K1b ×0.95 族（复合总乘 0.9491，k-rules in_use 登记）",
            "A06 630舒享": "K1a ×0.90 族（城市NOA期货 289 宗投诉）",
            "A06 630激光耀享": "K1a ×0.90 族",
            "MG07 610激光限时": "K1a ×0.90 族（MG07 道歉档）",
            "深蓝S05 520智行权益": "K1b ×0.95 族",
            "萤火虫420自在": "K2c ×0.98 族（v3.3 召回个案档；现行条款表 K2c=0.95，重估时对齐）",
            "深蓝S07 600智行AI激光限时（指导）": "K2b ×0.92 族",
            "银河E8 两驱龙腾（先享）": "K1b ×0.95 族（入门 800V 宣传 vs 400V 实况）",
            # v3.6（2026-12-10）：B10/H10 无条款补偿乘数已撤销、p0 按指导价口径重落（榜单值不变，分母×乘数补偿抵消），
            # 详见 CHANGELOG v3.6 与 k-rules「无条款号折扣一律不允许」纪律；两行不再出现于非平凡 K 清单。
        },
    },
    "dim_coverage": {"global": dim_global, "by_line": by_line, "by_band": by_band},
    "item_coverage": item_coverage,
    "tier_distribution": dict(tier_cnt),
    "priority_supplement": [{"name": r["name"], "tier": r["tier"], "coverage": r["coverage"],
                             "source_line": r["source_line"], "ev_source": r["ev_source"],
                             "lack_top_dims": sorted({i[0] for i in r["lack_items"]}),
                             "none_dims": sorted({i[0] for i in r["none_items"]})} for r in prio],
    "cars": car_rows,
}
out_yaml = REPO / "scoring/verification/coverage-340.yaml"
out_yaml.write_text(yaml.safe_dump(result, allow_unicode=True, sort_keys=False, width=110), encoding="utf-8")
print(f"✔ coverage-340.yaml → {out_yaml}")

# 控制台摘要
print("\n== 权重核验 ==", {k: v["ok"] for k, v in weight_check.items()})
print("== 打分完整性异常 ==", completeness if completeness else "0")
print("== 门槛分布 ==", dict(gate_cnt), "| ❌带rank:", sum(1 for c in cars if c.get('gate')=='❌' and c.get('rank') is not None))
print("== 证据源分布 ==", dict(ev_source_cnt))
print("\n== 维度覆盖率（全库口径 rate_all / 有数据口径 rate_scored）==")
for d in DIM_ORDER:
    g = dim_global[d]
    print(f"  {d} {g['name']:<8} cov={g['cov']:>5} lack={g['lack']:>5} none={g['none']:>4} tot={g['tot']:>5}  rate_all={g['rate_all']:.3f}  rate_scored={g['rate_scored']:.3f}")
low3 = sorted(DIM_ORDER, key=lambda d: dim_global[d]["rate_all"])[:3]
print("  最低覆盖维度 Top3:", [(d, dim_global[d]["rate_all"]) for d in low3])
print("\n== 30 项逐项覆盖率（升序，rate_scored）==")
for code, st in sorted(item_coverage.items(), key=lambda kv: (kv[1]["rate_scored"] if kv[1]["rate_scored"] is not None else 0)):
    rs = st["rate_scored"]
    print(f"  {code:<3} {st['name']:<14} cov={st['cov']:>4} lack={st['lack']:>4} none={st['none']:>3}  rate_all={st['rate_all']:.3f}  rate_scored={'-' if rs is None else format(rs, '.3f')}")
print("\n== 覆盖档位分布 ==", dict(tier_cnt))
print("== 全库整体：", sum(r["cov_n"] for r in car_rows), "/", 30*340,
      "=", round(sum(r["cov_n"] for r in car_rows)/(30*340), 4))
print("\n== 重点补采（前 25）==")
for r in prio[:25]:
    print(f"  [{r['tier']}] {r['coverage']:.0%} {r['name']}（{r['source_line']}）lack={r['lack_items'][:8]} none_dims={sorted({i[0] for i in r['none_items']})}")
