#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""站点语义 URL 投影（实施票 07：只读站点数据，不再依赖外部 audit/runs 文件）。

旧实现从宿主机 audit/05-series-slug-map.md 与 runs/2026-12-10/sync-v36/series-bodytype.json
重算 semanticSlug / detailPath / bodyType；这些文件不在公开仓库里，链路不可重建。
票 07 把这些展示元数据固化进 web/scripts/seeds/catalog-meta.json 与 cars-meta.json，
由 generate_data.py / generate_site_catalog.py 装配进 cars.json 与 site-catalog.json。
本脚本只做「校验 + 派生 slug 映射文件」，不含任何评分逻辑：

输入：web/src/data/{cars.json,site-catalog.json}
输出：web/scripts/generated/{slug-map.json,slug-redirects.tsv}

用法（web/ 目录）：python3.11 scripts/generate_semantic_slugs.py [--data src/data]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
DATA = APP / "src" / "data"
OUT_DIR = Path(__file__).resolve().parent / "generated"
REQUIRED_TRIM = ("semanticSlug", "detailPath", "seriesSlug", "englishName", "legacySlug", "titleEn")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="校验语义字段并派生 slug 映射 / 301 重定向表")
    ap.add_argument("--data", default=str(DATA), help="数据目录（默认 web/src/data）")
    args = ap.parse_args(argv)
    data = Path(args.data).resolve()
    cars_file = json.loads((data / "cars.json").read_text(encoding="utf-8"))
    catalog = json.loads((data / "site-catalog.json").read_text(encoding="utf-8"))

    trims = catalog["trims"]
    cars = cars_file["cars"]
    missing_trim = [
        (t.get("slug"), k) for t in trims for k in REQUIRED_TRIM if not t.get(k)
    ]
    if missing_trim:
        raise SystemExit(f"trim 语义字段缺失（只跑 generate_data.py 没跑 generate_site_catalog.py？）：{missing_trim[:5]}")
    missing_car = [
        (c.get("id"), k)
        for c in cars
        for k in ("semanticSlug", "detailPath", "seriesSlug", "englishName", "trimSlug")
        if not c.get(k)
    ]
    if missing_car:
        raise SystemExit(f"car 语义字段缺失：{missing_car[:5]}")
    bad_slugs = [t["semanticSlug"] for t in trims if re.search(r"[一-鿿]", t["semanticSlug"])]
    if bad_slugs:
        raise SystemExit(f"semanticSlug 含中文：{bad_slugs[:5]}")
    slugs = [t["semanticSlug"] for t in trims]
    if len(slugs) != len(set(slugs)):
        raise SystemExit("duplicate semanticSlug")
    detail_paths = [t["detailPath"] for t in trims]
    if len(detail_paths) != len(set(detail_paths)):
        raise SystemExit("duplicate trim detailPath")
    for s in catalog["series"]:
        if not s.get("slug") or not s.get("detailPath") or not s.get("bestSemanticSlug"):
            raise SystemExit(f"series {s.get('key')!r} 语义字段缺失")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    slug_map = {
        "series": [
            {"key": s["key"], "englishName": s["englishName"], "slug": s["slug"], "detailPath": s["detailPath"]}
            for s in catalog["series"]
        ],
        "trims": [
            {
                "legacySlug": t["legacySlug"],
                "series": t["series"],
                "seriesSlug": t["seriesSlug"],
                "englishName": t["englishName"],
                "slug": t["semanticSlug"],
                "detailPath": t["detailPath"],
            }
            for t in trims
        ],
        "cars": [
            {
                "id": c["id"],
                "series": c["series"],
                "seriesSlug": c["seriesSlug"],
                "trimSlug": c["semanticSlug"],
                "detailPath": c["detailPath"],
            }
            for c in cars
        ],
    }
    (OUT_DIR / "slug-map.json").write_text(
        json.dumps(slug_map, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    redirects = []
    for car in cars:
        redirects.append(f"/cars/{car['id']}\t{car['detailPath']}\t301")
    for t in trims:
        redirects.append(f"/trim/{t['legacySlug']}\t{t['detailPath']}\t301")
    for s in catalog["series"]:
        redirects.append(f"/series/{s['key']}\t{s['detailPath']}\t301")
    for t in trims:
        redirects.append(f"/cars/{t['seriesSlug']}/{t['legacySlug']}\t{t['detailPath']}\t301")
    (OUT_DIR / "slug-redirects.tsv").write_text("\n".join(redirects) + "\n", encoding="utf-8")

    print(
        f"series={len(catalog['series'])} trims={len(trims)} cars={len(cars)} redirects={len(redirects)}"
    )
    print("all trim slugs are ASCII and unique")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
