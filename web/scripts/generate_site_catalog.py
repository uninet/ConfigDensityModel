#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DensityPick 站点目录生成器（实施票 07：只消费公开仓库发布产物）。

输入：releases/<release_id>/（results.json + manifest.json + weights.yaml + k-rules.yaml
      + snapshot.yaml）与 scripts/seeds/catalog-meta.json（展示元数据：名称、备注、
      逐项分、证据文档、英文 slug、车系英文名等，不含任何评分数值）。
输出：src/data/site-catalog.json 与 src/data/catalog-slim.json（紧凑投影）。

本脚本不含任何评分实现：纸面密度、修正后密度、R、价位档、R 档、名次、门槛标注、
K 条款归属全部原样取发布结果；期望值 expected 只是展示元数据里的历史锚点。

用法（web/ 目录）：
    python3.11 scripts/generate_site_catalog.py [--release ../releases/dp-v3.7-freeze-r1] [--out src/data]

依赖：PyYAML（经 generate_data.read_release 读发布目录里的 yaml）。
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import generate_data as gd  # noqa: E402

WEB = Path(__file__).resolve().parent.parent
DEFAULT_OUT = WEB / "src" / "data"
GATE_LABELS = ("✅", "⚠️", "❌")


def gate_of(value):
    if value is None:
        return None
    if value not in GATE_LABELS:
        raise SystemExit(f"gate 标注非法：{value!r}")
    return value


def build_catalog(release: dict, seeds: dict) -> dict:
    manifest = release["manifest"]
    rows = {r["trim_slug"]: r for r in release["rows"]}
    if len(rows) != manifest["car_count"]:
        raise SystemExit("发布结果 trim_slug 不唯一")
    seed_meta = seeds["catalog"]
    seed_trims = seed_meta["trims"]
    seed_slugs = [t["slug"] for t in seed_trims]
    if len(seed_slugs) != len(set(seed_slugs)):
        raise SystemExit("catalog seed 的 trim slug 重复")
    if set(seed_slugs) != set(rows.keys()):
        missing = sorted(set(seed_slugs) - set(rows.keys()))[:5]
        extra = sorted(set(rows.keys()) - set(seed_slugs))[:5]
        raise SystemExit(f"catalog seed 与发布结果 trim 集合不一致：seed 多 {missing} / 发布多 {extra}")

    weights = gd.load_weights_payload(release)
    dim_weights = {d["id"]: d["weight"] for d in weights["dimensions"]}
    if len(weights["dimensions"]) != 7 or len(weights["items"]) != 30:
        raise SystemExit("权重结构不是 7 维 30 项")
    # seed 的维度/项展示元数据（含维度归属 dim）必须与发布权重同值
    for d in seed_meta["dims"]:
        if abs(float(d["weight"]) - float(dim_weights[d["id"]])) > 1e-12:
            raise SystemExit(f"seed 维度权重 {d['id']} 与发布权重不一致")
    for it in seed_meta["items"]:
        rel_item = next((x for x in weights["items"] if x["id"] == it["id"]), None)
        if rel_item is None or abs(float(it["weight"]) - float(rel_item["weight"])) > 1e-12:
            raise SystemExit(f"seed 逐项权重 {it['id']} 与发布权重不一致")

    # k 条款表：文案用 seed 的规范化版本（de-ai 排版），status 取发布 k-rules.yaml
    rule_status = {c["id"]: c.get("status", "active") for c in gd.load_k_rules_payload(release)["clauses"]}
    k_clauses = []
    for c in seed_meta["kClauses"]:
        item = dict(c)
        if c["id"] in rule_status:
            item["status"] = rule_status[c["id"]]
        k_clauses.append(item)
    k_by_id = {c["id"]: c for c in k_clauses}

    # 发布的逐车 k 条款归属（8 台）
    clause_by_slug = {}
    for r in release["rows"]:
        cid = r.get("k_clause")
        if cid:
            if cid not in k_by_id:
                raise SystemExit(f"{r['trim_slug']} 的 k_clause={cid} 不在 kClauses 表")
            clause_by_slug[r["trim_slug"]] = cid

    trims = []
    for st in seed_trims:
        row = rows[st["slug"]]
        cid = clause_by_slug.get(st["slug"])
        if cid:
            kc = k_by_id[cid]
            k_clause = {
                "id": kc["id"],
                "name": kc["name"],
                "factor": kc["factor"],
                "trigger": kc["trigger"],
                "relief": kc["relief"],
            }
        else:
            k_clause = None
        trim = {
            "slug": st["slug"],
            "series": st["series"],
            "name": st["name"],
            "energy": st["energy"],
            "rank": row["rank"],
            "ref": bool(st.get("ref", False)),
            "isNew": bool(st.get("isNew", False)),
            "isNewTrim": bool(st.get("isNewTrim", False)),
            "p0": row["p0"],
            "k": row["k"],
            "gateLabel": gate_of(row.get("gate")),
            "dims": {d: gd.rnd(float(row["dims"][d]), 4) for d in gd.DIM_ORDER},
            "equivalent": row["equivalent"],
            "paperDensity": row["paper_density"],
            "density": row["density"],
            "r": row["r"],
            "note": st.get("note", ""),
            "expected": st.get("expected", {}),
            "items": st.get("items", {}),
            "kClause": k_clause,
            "evidenceDocs": st.get("evidenceDocs", []),
            "pending": bool(st.get("pending", False)),
            "itemBasisSource": st.get("itemBasisSource"),
            "seriesSlug": st.get("seriesSlug"),
            "seriesEnglishName": st.get("seriesEnglishName"),
            "legacySlug": st.get("legacySlug"),
            "semanticSlug": st.get("semanticSlug"),
            "titleEn": st.get("titleEn"),
            "englishName": st.get("englishName"),
            "detailPath": st.get("detailPath"),
        }
        if st.get("p0_status") is not None:
            trim["p0_status"] = st["p0_status"]
        if st.get("sources") is not None:
            trim["sources"] = st["sources"]
        if st.get("v35Frozen") is not None:
            trim["v35Frozen"] = st["v35Frozen"]
        trims.append(trim)

    if len(trims) != manifest["car_count"]:
        raise SystemExit(f"trim 数 {len(trims)} != manifest.car_count {manifest['car_count']}")

    # 车系：身份字段（bestSlug/英文名/slug/顺序）来自 seed；bestDensity 取发布 density 的最大值
    by_series: dict[str, list[dict]] = {}
    for t in trims:
        by_series.setdefault(t["series"], []).append(t)
    series_out = []
    for s in seed_meta["series"]:
        own = by_series.get(s["key"], [])
        if not own:
            raise SystemExit(f"车系 {s['key']} 没有 trim")
        if s["bestSlug"] not in [t["slug"] for t in own]:
            raise SystemExit(f"车系 {s['key']} 的 bestSlug={s['bestSlug']} 不在自身 trim 中")
        best_density = gd.rnd(max(t["density"] for t in own), 6)
        series_out.append({
            "key": s["key"],
            "name": s["name"],
            "brand": s["brand"],
            "energy": s["energy"],
            "bands": [],
            "bestSlug": s["bestSlug"],
            "bestDensity": best_density,
            "trimSlugs": [t["slug"] for t in own],
            "pendingSlugs": [],
            "englishName": s.get("englishName"),
            "slug": s.get("slug"),
            "detailPath": s.get("detailPath"),
            "bestSemanticSlug": s.get("bestSemanticSlug"),
            "trimSemanticSlugs": [t["semanticSlug"] for t in own],
        })
    if len(series_out) != manifest["series_count"]:
        raise SystemExit(f"车系数 {len(series_out)} != manifest.series_count {manifest['series_count']}")

    gate_counts = {"✅": 0, "⚠️": 0, "❌": 0}
    for t in trims:
        if t["gateLabel"] in gate_counts:
            gate_counts[t["gateLabel"]] += 1
    snapshot_gate_counts = Counter(
        car.get("gate") for car in release["snapshot"]["cars"] if car.get("gate") in GATE_LABELS
    )
    expected_gate_counts = {label: snapshot_gate_counts.get(label, 0) for label in GATE_LABELS}
    if gate_counts != expected_gate_counts:
        raise SystemExit(f"gate 标注计数 {gate_counts} != 快照 {expected_gate_counts}")

    brands = list(seed_meta["brands"])
    if not brands or len(brands) != len(set(brands)):
        raise SystemExit(f"brand 清单为空或重复：{len(brands)} / {len(set(brands))}")

    meta = dict(seed_meta.get("meta") or {})
    meta.update({
        "modelVersion": manifest["model_version"],
        "sourceModelVersion": manifest["release_id"],
        "anchor": release["weights"]["anchor"],
        "dataPoint": release["snapshot"]["data_point"],
        "dataAsOf": seeds["cars"].get("dataAsOf", "2026-11"),
        "carCount": manifest["car_count"],
        "seriesCount": manifest["series_count"],
        "scoredTrimCount": len(trims),
        "pendingTrimCount": len(seed_meta.get("pendingTrims", [])),
        "trimCount": len(trims),
        # 9 个可索引静态入口（/、/rankings、/matrix、/search、/compare、
        # /method、/series、/model、/k-rules）+ 车系页 + 已评分车型页。
        # 待补版本页保持 noindex，不计入可索引页面数。
        "pageCount": 9 + len(series_out) + len(trims),
        "brandCount": len(brands),
        "dimCount": len(weights["dimensions"]),
        "itemCount": len(weights["items"]),
        "generatedBy": f"web/scripts/generate_site_catalog.py（消费发布 {manifest['release_id']}）",
        "baselineVersion": manifest["baseline_version"],
        "dataSnapshotVersion": manifest["data_snapshot_version"],
        "releaseId": manifest["release_id"],
        "generatorVersion": manifest["generator_version"],
    })
    item_basis = meta.get("itemBasis")
    if isinstance(item_basis, dict):
        missing_basis = [it["id"] for it in seed_meta["items"] if not item_basis.get(it["id"])]
        if missing_basis:
            raise SystemExit(f"meta.itemBasis 缺少逐项说明：{missing_basis[:5]}")
    catalog = {
        "meta": meta,
        "dims": seed_meta["dims"],
        "items": seed_meta["items"],
        "brands": brands,
        "kClauses": k_clauses,
        "evidenceBase": seed_meta["evidenceBase"],
        "series": series_out,
        "trims": trims,
        "pendingTrims": seed_meta.get("pendingTrims", []),
        "modelVersion": manifest["model_version"],
    }
    return catalog


def build_catalog_slim(catalog: dict, cars_doc: dict, weights_payload: dict) -> dict:
    """catalog 的紧凑投影（仅供前端装载期还原，不含任何评分列）。

    与旧版投影的差别：数值不再「从 dims 重算再存差量」——票 07 后运行时数值一律
    从发布产物来，投影只保留「展示元数据」：flags/energy/ibs/items/kc/ex/p0s/src/
    series/meta/dimsMeta/itemsMeta/kClauses/evidenceBase/brands/pendingTrims/pool。
    """
    cars = cars_doc["cars"]
    trims = catalog["trims"]
    series_list = catalog["series"]
    item_ids = [i["id"] for i in catalog["items"]]
    k_clause_ids = [k["id"] for k in catalog["kClauses"]]

    car_index = {}
    for i, c in enumerate(cars):
        if c.get("detailPath"):
            car_index[c["detailPath"]] = i
    perm = []
    for t in trims:
        hit = car_index.get(t.get("detailPath") or "")
        if hit is None:
            raise SystemExit(f"trim.detailPath 在 cars 里找不到：{t.get('slug')}")
        perm.append(hit)

    def car_of(i: int) -> dict:
        return cars[perm[i]]

    pool: list[str] = []
    pool_index: dict[str, int] = {}

    def intern(text):
        if text is None:
            return -1
        got = pool_index.get(text)
        if got is None:
            got = len(pool)
            pool_index[text] = got
            pool.append(text)
        return got

    out: dict = {
        "v": 3,
        "note": "由 web/scripts/generate_site_catalog.py 从发布产物生成，勿手改。全量站点目录在 site-catalog.json；评分数值在 release.results.json。",
    }
    out["perm"] = perm
    out["flags"] = [
        (1 if t.get("isNew") else 0)
        | (2 if t.get("isNewTrim") else 0)
        | (4 if t.get("pending") else 0)
        | (8 if t.get("ref") else 0)
        for t in trims
    ]
    out["energy"] = [intern(t.get("energy")) for t in trims]
    out["ibs"] = [intern(t.get("itemBasisSource")) for t in trims]
    # 票 07 后 dims 已是 round4 展示值；装载期直接取 CARS（发布结果）的 dims，无需例外表。
    out["dimsD"] = []
    out["nameD"] = [
        [i, intern(t["name"])] for i, t in enumerate(trims) if t.get("name") != car_of(i).get("name")
    ]
    out["noteD"] = [
        [i, intern(t["note"])] for i, t in enumerate(trims) if t.get("note") != car_of(i).get("note")
    ]

    item_values = sorted({v for t in trims for v in (t.get("items") or {}).values()})
    item_chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789+/"
    if len(item_values) > len(item_chars):
        raise SystemExit(f"items 取值 {len(item_values)} 种，超出单字符表 {len(item_chars)}")
    value_char = {v: item_chars[i] for i, v in enumerate(item_values)}
    out["ival"] = item_values
    empty_row = "." * len(item_ids)
    item_rows = []
    key_variants: list[list[str]] = []
    key_variant_index: dict[str, int] = {}
    item_order = []
    for t in trims:
        values = t.get("items") or {}
        keys = list(values.keys())
        signature = ",".join(keys)
        variant = key_variant_index.get(signature)
        if variant is None:
            variant = len(key_variants)
            key_variant_index[signature] = variant
            key_variants.append(keys)
        item_order.append(variant)
        if not keys:
            item_rows.append(empty_row)
        else:
            item_rows.append("".join(value_char.get(values.get(k), ".") for k in item_ids))
    out["items"] = item_rows
    out["itemsOrd"] = item_order
    out["itemsKeys"] = key_variants

    doc_pool: list[str] = []
    doc_index: dict[str, int] = {}
    prefix = "data/evidence/2026-11/"

    def intern_doc(doc: str) -> int:
        short = doc[len(prefix):] if doc.startswith(prefix) else doc
        stored = "~" + short if doc.startswith(prefix) else short
        got = doc_index.get(stored)
        if got is None:
            got = len(doc_pool)
            doc_index[stored] = got
            doc_pool.append(stored)
        return got

    doc_rows = [[intern_doc(d) for d in (t.get("evidenceDocs") or [])] for t in trims]
    combo_pool: list[list[int]] = []
    combo_index: dict[str, int] = {}
    combo_refs = []
    for row in doc_rows:
        signature = ",".join(str(x) for x in row)
        got = combo_index.get(signature)
        if got is None:
            got = len(combo_pool)
            combo_index[signature] = got
            combo_pool.append(row)
        combo_refs.append(got)
    out["evDocs"] = doc_pool
    out["evCombos"] = combo_pool
    out["ev"] = combo_refs

    kc_rows = []
    for t in trims:
        kc = t.get("kClause")
        if kc is None:
            kc_rows.append(-1)
            continue
        cid = kc.get("id") if isinstance(kc, dict) else kc
        if cid not in k_clause_ids:
            raise SystemExit(f"trim.kClause.id={cid!r} 不在 kClauses 表里")
        kc_rows.append(k_clause_ids.index(cid))
    out["kc"] = kc_rows

    expected_rows = []
    for i, t in enumerate(trims):
        exp = t.get("expected") or {}
        if exp:
            expected_rows.append([i, exp["equivalent"], exp["density"], exp["r"]])
    out["ex"] = expected_rows

    out["p0s"] = [
        [i, intern(t["p0_status"])] for i, t in enumerate(trims) if t.get("p0_status") is not None
    ]
    out["src"] = [
        [i, intern(json.dumps(t["sources"], ensure_ascii=False, separators=(",", ":")))]
        for i, t in enumerate(trims)
        if t.get("sources") is not None
    ]

    series_rows = []
    for s in series_list:
        own = [t for t in trims if t.get("series") == s["key"]]
        best_index = next((j for j, t in enumerate(own) if t["slug"] == s["bestSlug"]), -1)
        best_semantic = next(
            (j for j, t in enumerate(own) if t.get("semanticSlug") == s.get("bestSemanticSlug")), -1
        )
        if best_index < 0 or best_semantic < 0:
            raise SystemExit(f"series {s['key']!r} 的 bestSlug 不在自己的 trimSlugs 里")
        series_rows.append([
            intern(s["key"]), intern(s.get("slug")), intern(s.get("brand")),
            intern(s.get("energy")), intern(s.get("name")), intern(s.get("englishName")),
            s["bestDensity"], best_index, best_semantic,
        ])
    out["series"] = series_rows

    meta_pairs = []
    for key, value in catalog["meta"].items():
        if key == "itemBasis":
            meta_pairs.append([key, [value.get(iid) for iid in item_ids]])
        else:
            meta_pairs.append([key, value])
    out["meta"] = meta_pairs
    out["dimsMeta"] = catalog["dims"]
    out["itemsMeta"] = catalog["items"]
    out["kClauses"] = catalog["kClauses"]
    out["evidenceBase"] = catalog["evidenceBase"]
    out["brands"] = catalog["brands"]
    out["pendingTrims"] = catalog["pendingTrims"]
    out["pool"] = pool
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="从发布产物生成 site-catalog.json 与 catalog-slim.json")
    ap.add_argument("--release", default=str(gd.DEFAULT_RELEASE))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args(argv)
    out = Path(args.out).resolve()

    release = gd.read_release(Path(args.release))
    seeds = gd.read_seeds()
    catalog = build_catalog(release, seeds)
    cars_doc = gd.load_json(out / "cars.json")
    if len(cars_doc["cars"]) != release["manifest"]["car_count"]:
        raise SystemExit("cars.json 与发布车数不一致，先运行 generate_data.py")
    weights_payload = gd.load_weights_payload(release)
    slim = build_catalog_slim(catalog, cars_doc, weights_payload)

    h_cat = gd.atomic_write_pretty(out / "site-catalog.json", catalog)
    h_slim = gd.write_json(out / "catalog-slim.json", slim)
    m = catalog["meta"]
    print("✅ site-catalog.json（%s / %s 车系 / %s trim / %s 页）sha=%s" % (
        m["modelVersion"], m["seriesCount"], m["trimCount"], m["pageCount"], h_cat[:12]))
    print("   catalog-slim.json sha=%s（v=%s）" % (h_slim[:12], slim["v"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
