#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v3.5 定版收官脚本：
1) 池内 50 款按新阶梯 + v3.5 权重全量重落分（site_facts_pool.POOL_TRIMS 映射车系事实库；
   宋Pro/银河E8 无事实库 → 沿用 v3.4 冻结值）；S07 P0=15.59 正式生效。
2) 合并分线 214 款 → scoring/inputs/v3.5-pool-inputs.yaml（weights=v3.5.yaml，263 款）；
   scoring/verification/v3.5-inputs.yaml（50 款含 expected，供复算与官网总榜）。
3) 输出 v3.4 → v3.5 对比数据（升降位/分数变化）供报告页生成。"""
import sys, json
from pathlib import Path
import yaml

REPO = Path(__file__).resolve().parents[3]
for _sub in ("generator", "facts", "engine"):
    sys.path.insert(0, str(REPO / "scoring" / _sub))  # 兼容垫片：分层后跨目录导入
import autofill as A
import site_facts, site_facts_b, site_facts_c1, site_facts_c2, site_facts_pool as FP
from score import load_weights

W35 = load_weights(REPO / "scoring/config/weights/v3.4.yaml")  # 结构占位，实际用 v3.5 raw
import yaml as _y
W35RAW = _y.safe_load((REPO / "scoring/config/weights/v3.5.yaml").read_text(encoding="utf-8"))
IW = {k: float(v["weight"] if isinstance(v, dict) else v) for k, v in W35RAW["item_weights"].items()}
DW = {k: float(v) for k, v in W35RAW["dimension_weights"].items()}


def dims_from_items(items):
    out = {}
    for d in DW:
        got = [(k, wt) for k, wt in IW.items() if k.startswith(d) and k in items]
        if got:
            out[d] = round(sum(items[k] * wt for k, wt in got) / sum(wt for _, wt in got), 4)
    return out


def equivalent(dims):
    return round(sum(dims[d] * DW[d] for d in DW) / 100, 4)


def main():
    all_series = dict(site_facts.SERIES)
    for mod in (site_facts_b, site_facts_c1, site_facts_c2):
        for k, v in mod.SERIES.items():
            all_series[k] = v
    pool = yaml.safe_load((REPO / "scoring/verification/v3.4-top50-inputs.yaml").read_text(encoding="utf-8"))["cars"]
    batch = yaml.safe_load((REPO / "scoring/inputs/site-batch-inputs.yaml").read_text(encoding="utf-8"))
    line_cars = [c for c in batch["cars"] if not c.get("rank")]
    batch_by_slug = {c.get("trim_slug"): c for c in batch["cars"]}
    line_by_slug = {c.get("trim_slug"): c for c in line_cars}
    pmap = {p["pool"]: p for p in FP.POOL_TRIMS}

    v35_pool, cmp_rows = [], []
    for c in pool:
        name = c["name"]
        m = pmap.get(name)
        old_eq, old_den, old_r = (c.get("expected") or {}).get("equivalent"), (c.get("expected") or {}).get("density"), (c.get("expected") or {}).get("r")
        base = dict(rank=c.get("rank"), gate=c.get("gate"), k=c.get("k", 1.0), p0=c["p0"])
        old_note = c.get("note", "")

        # rank4 Lafa5 515Max（c_only）：五维沿用 v3.4 冻结值，C 维按事实+新权重重落
        if c.get("rank") == 4 and "Lafa5" in name:
            lc = batch_by_slug.get("lafa5-515max")
            dims = dict(lc["dims"])
            c_items = lc.get("c_items") or {}
            c_dims = dims_from_items(c_items)
            dims["C"] = c_dims.get("C", dims["C"])
            dims = {k: round(v, 2) for k, v in dims.items()}
            eq = equivalent(dims)
            den = round(eq / base["p0"] * base["k"], 5)
            row = dict(name=name, p0=base["p0"], k=base["k"], gate=base["gate"], dims=dims,
                       expected=dict(equivalent=round(eq, 2), density=round(den, 3), r=round(den / 0.27, 2)),
                       rank=4,
                       note="v3.5 定版重估：五维沿用 v3.4 冻结值（无逐项分底稿）+ C 维按 LEAP3.5 七合一/400V 口径重落（2026款清库尾销 P0=11.58）；"
                            f"v3.4 原值 当量{old_eq}/密度{old_den}/R{old_r}；权重 v3.5（维内腾挪）")
            cmp_rows.append(dict(name=name, rank=4, old=dict(e=old_eq, d=old_den, r=old_r), new=dict(e=round(eq, 2), d=round(den, 3), r=round(den / 0.27, 2)), p0=base["p0"]))
            v35_pool.append(row)
            continue

        if not m or not m.get("skey"):
            # 冻结行：维度权重未变 → 聚合值不变
            row = dict(c)
            row["note"] = (old_note + "｜v3.5 定版：无逐项分事实底稿（车系未入三线事实库），维度权重未变（仅项层维内腾挪），"
                           "聚合值与 v3.4 一致；新阶梯细项待补采后重估")
            v35_pool.append(row)
            cmp_rows.append(dict(name=name, rank=base["rank"], old=dict(e=old_eq, d=old_den, r=old_r), new=dict(e=old_eq, d=old_den, r=old_r), p0=base["p0"], frozen=1))
            continue

        sdef = all_series[m["skey"]]
        # 优先按子串匹配车系既有 trim；否则合成卡
        trim = None
        if m.get("tname"):
            for t in sdef["trims"]:
                if m["tname"] in t["name"]:
                    trim = t
                    break
        synthetic = trim is None
        if trim is None:
            o = dict(m.get("o") or {})
            trim = dict(name=name, slug="pool-" + str(abs(hash(name)) % 10**8), p0=base["p0"],
                        price_note="v3.5 定版池行（P0 沿用 v3.4 榜口径）", gate=base["gate"],
                        o=o, conf=m.get("conf"))
            if m.get("adas"):
                trim["adas"] = m["adas"]
        f = A.merged_facts(m["skey"], sdef, trim)
        items, evs = A.score_items(f)
        items = {k: round(v, 2) for k, v in items.items()}
        dims = dims_from_items(items)
        eq = equivalent(dims)
        den = round(eq / base["p0"] * base["k"], 5)
        r35 = round(den / 0.27, 2)
        # S07 正式生效：撤临时标注
        note_extra = ""
        ann = None
        if "S07" in name and base["rank"] == 32:
            base["p0"] = 15.59
            den = round(eq / 15.59 * base["k"], 5)
            r35 = round(den / 0.27, 2)
            ann = None
            note_extra = "｜P0=15.59 正式生效（官方指导价三源一致，v3.4 临时标注撤销）"
        elif "宋Ultra EV" in name:
            ann = ("硬门槛复核提示：605KM领先型 BSD/并线逐款标注待到店核实——v3.5 按 ✅ 口径保留，"
                   "若实车无并线辅助应转 ⚠️（继续跟踪）")
        elif "P7+" in name:
            ann = "2024/2025款已停产，按 2026 款 615 Max旗舰（同价 18.68）接棒重估"
        elif "汉EV 506" in name:
            ann = "2025款口径（400V八合一）重估；2026款 705闪充尊贵同指导价已在版本库建卡，双版并行"
        else:
            ann = c.get("ann")
        row = dict(name=name, p0=base["p0"], k=base["k"], gate=base["gate"],
                   items=items, ev=evs,
                   expected=dict(equivalent=round(eq, 2), density=round(den, 3), r=r35),
                   rank=base["rank"], note=("v3.5 定版重估（新阶梯+新权重）：" + (old_note.split("｜")[0] if old_note else "") + note_extra +
                                            f"；v3.4 原值 当量{old_eq}/密度{old_den}/R{old_r}" + ("；合成卡按车系事实+版本覆盖" if synthetic else "；按车系既有版本卡重估")))
        if ann:
            row["ann"] = ann
        if trim.get("conf"):
            row["conf"] = trim["conf"]
        v35_pool.append(row)
        cmp_rows.append(dict(name=name, rank=base["rank"], old=dict(e=old_eq, d=old_den, r=old_r), new=dict(e=round(eq, 2), d=round(den, 3), r=r35), p0=base["p0"]))

    # 合并全量输入（v3.5）
    out = dict(
        model_version="v3.5",
        source="v3.5 定版：池内 50 款按新阶梯（D3/C3/C2/A2/T1）+ v3.5 权重全量重落分（site_facts_pool 映射车系事实库；"
               "宋Pro/银河E8 无事实库沿用冻结值）＋三线分线 214 款（v3.5-P1 引擎重落分）；数据时点 2026-11-10 ~ 12-05",
        weights="scoring/config/weights/v3.5.yaml", anchor=0.27, data_point="2026-11-10 ~ 12-05",
        k_note="池内 K 口径沿用 v3.4（条款见 k-rules.yaml）；新增版本 K=1.0",
        cars=v35_pool + line_cars,
        pending=batch.get("pending", []),
        reference_area=batch.get("reference_area"),
    )
    (REPO / "scoring/inputs/v3.5-pool-inputs.yaml").write_text(yaml.safe_dump(out, allow_unicode=True, sort_keys=False, width=120), encoding="utf-8")
    # 池 50 复算/总榜输入
    ver = dict(model_version="v3.5", source="v3.5 定版总榜 50 款（新阶梯+新权重重估；S07 按 15.59 正式生效）",
               weights="scoring/config/weights/v3.5.yaml", anchor=0.27, cars=v35_pool)
    (REPO / "scoring/verification/v3.5-inputs.yaml").write_text(yaml.safe_dump(ver, allow_unicode=True, sort_keys=False, width=120), encoding="utf-8")
    (REPO / "scoring/verification/v3.5-compare.json").write_text(json.dumps(cmp_rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"✔ v3.5 定版：池 50 款重估完成（重估 {sum(1 for r in cmp_rows if not r.get('frozen'))} / 冻结 {sum(1 for r in cmp_rows if r.get('frozen'))}）→ inputs/v3.5-pool-inputs.yaml（{len(out['cars'])} 款）+ verification/v3.5-inputs.yaml")
    moved = [r for r in cmp_rows if r["old"]["d"] and r["new"]["d"] and abs(r["new"]["d"] - r["old"]["d"]) > 1e-9]
    print(f"✔ 榜值变动 {len(moved)} 款；Top 上行：", sorted(moved, key=lambda x: x['new']['d']-x['old']['d'], reverse=True)[:3])
    print("Top 下行：", sorted(moved, key=lambda x: x['new']['d']-x['old']['d'])[:3])


if __name__ == "__main__":
    sys.exit(main())
