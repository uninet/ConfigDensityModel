#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""将汽车之家扩库元数据幂等合入站点 seed。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent
REPO = WEB.parent
sys.path.insert(0, str(REPO / "scoring" / "generator"))

import expand_autohome as expansion  # noqa: E402

CARS_META = WEB / "scripts" / "seeds" / "cars-meta.json"
CATALOG_META = WEB / "scripts" / "seeds" / "catalog-meta.json"


def highlights_for(trim: dict, provenance: dict) -> list[dict]:
    facts = provenance["facts"]
    source_url = provenance["sourceUrl"]
    source_note = f"汽车之家公开配置页（{provenance['fetchedAt']} 抓取）"
    out = []

    def add(dimension: str, value: str, condition: bool) -> None:
        if condition:
            out.append(
                {
                    "dimension": dimension,
                    "value": value,
                    "verified": True,
                    "sourceUrl": source_url,
                    "note": source_note,
                }
            )

    volts = facts.get("volts")
    add("800V", f"{volts}V 高压平台", bool(volts and volts >= 800))
    add("五连杆", "五连杆后悬架", "五连杆" in str(facts.get("susp") or ""))
    add("宁德电池", "宁德时代电芯", facts.get("supplier") == "ningde")
    add("热泵", "热泵空调", facts.get("heat_pump") is True)
    frunk = facts.get("frunk")
    add("前备箱", f"{frunk:g}L 前备箱" if frunk else "", bool(frunk))
    adas = facts.get("adas_profile") or {}
    add("激光雷达", f"{adas.get('lidar')} 颗激光雷达", bool(adas.get("lidar")))
    chip = str(facts.get("chip") or "")
    add("8295", chip, "8295" in chip)
    add("城市NOA", "城市导航辅助驾驶", adas.get("noa") == "city")
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="只检查 seed 是否已同步")
    args = parser.parse_args()

    snapshot, specs_and_provenance, _ = expansion.build()
    provenance = specs_and_provenance["provenance"]
    new_cars = [car for car in snapshot["cars"] if car.get("series_slug") in {cfg["slug"] for cfg in expansion.SERIES.values()}]
    by_slug = {car["trim_slug"]: car for car in new_cars}
    if len(by_slug) != 43:
        raise SystemExit(f"扩库车型数不是 43：{len(by_slug)}")

    cars_meta = json.loads(CARS_META.read_text(encoding="utf-8"))
    catalog_meta = json.loads(CATALOG_META.read_text(encoding="utf-8"))

    target_keys = {info["key"] for info in provenance["series"].values()}
    target_slugs = {info["slug"] for info in provenance["series"].values()}
    old_target_trims = {
        trim["slug"]
        for trim in catalog_meta["trims"]
        if trim.get("series") in target_keys or trim.get("seriesSlug") in target_slugs
    }
    catalog_meta["trims"] = [
        trim for trim in catalog_meta["trims"] if trim["slug"] not in old_target_trims
    ]
    catalog_meta["series"] = [
        series for series in catalog_meta["series"] if series["key"] not in target_keys
    ]
    cars = cars_meta["cars"]
    for trim_slug in list(cars):
        if trim_slug in old_target_trims or cars[trim_slug].get("trimSlug") in old_target_trims:
            cars.pop(trim_slug, None)

    for trim_slug, car in by_slug.items():
        info = provenance["trims"][trim_slug]
        source_url = info["sourceUrl"]
        series_id = next(
            series_id
            for series_id, value in provenance["series"].items()
            if value["slug"] == info["seriesSlug"]
        )
        series_info = provenance["series"][series_id]
        cars[car["id"]] = {
            "highlights": highlights_for(car, info),
            "note": car["note"],
            "reportRank": None,
            "series": series_info["key"],
            "trimSlug": car["trim_slug"],
            "englishName": car["name"],
            "detailPath": info["detailPath"],
            "legacyTrimSlug": car["trim_slug"],
            "semanticSlug": info["semanticSlug"],
            "bodyType": info["bodyType"],
            "liftbackFlag": "掀背" in str(info["bodyType"]),
            "bodyTypeConfidence": "verified",
        }
        catalog_meta["trims"].append(
            {
                "slug": car["trim_slug"],
                "series": cars[car["id"]]["series"],
                "name": car["name"],
                "energy": info["energy"],
                "ref": False,
                "isNew": True,
                "isNewTrim": False,
                "note": car["note"],
                "expected": {},
                "items": car["items"],
                "evidenceDocs": [
                    f"汽车之家公开配置页 · {source_url}",
                    f"原始配置响应 · {info['rawSourceFile']}",
                ],
                "pending": False,
                "itemBasisSource": "autohome-params",
                "seriesSlug": info["seriesSlug"],
                "seriesEnglishName": series_info["englishName"],
                "legacySlug": car["trim_slug"],
                "semanticSlug": info["semanticSlug"],
                "titleEn": info["titleEn"],
                "englishName": car["name"],
                "detailPath": info["detailPath"],
                "sources": [source_url, info["rawSourceFile"]],
            }
        )

    for series_id, info in provenance["series"].items():
        own = [
            car for car in new_cars if car["series_slug"] == info["slug"]
        ]
        own_sorted = sorted(own, key=lambda car: car["trim_slug"])
        if own_sorted:
            best = own_sorted[0]
            best_info = provenance["trims"][best["trim_slug"]]
            catalog_meta["series"].append(
                {
                    "key": info["key"],
                    "name": info["name"],
                    "brand": info["brand"],
                    "energy": best["energy"] if len({car["energy"] for car in own}) == 1 else "多能源",
                    "bestSlug": best["trim_slug"],
                    "englishName": info["englishName"],
                    "slug": info["slug"],
                    "detailPath": f"/series/{info['slug']}",
                    "bestSemanticSlug": best_info["semanticSlug"],
                    "trimSlugs": [car["trim_slug"] for car in own_sorted],
                    "trimSemanticSlugs": [
                        provenance["trims"][car["trim_slug"]]["semanticSlug"]
                        for car in own_sorted
                    ],
                    "pendingSlugs": [],
                    "bands": [],
                }
            )
        if info["brand"] not in catalog_meta["brands"]:
            catalog_meta["brands"].append(info["brand"])

    cars_meta["dataAsOf"] = "2027-01"
    cars_meta["note"] = (
        "车级展示元数据（亮点/备注/英文名/车身类别/URL 字段）。"
        "数值字段一律来自发布结果；新增 43 款展示元数据来自汽车之家公开配置页（2027-01-01）。"
    )
    catalog_meta["note"] = (
        (catalog_meta.get("note") or "")
        + " 2027-01-01 追加 9 个汽车之家公开配置车系、43 个在售版本。"
    ).strip()

    cars_text = json.dumps(cars_meta, ensure_ascii=False, indent=2) + "\n"
    catalog_text = json.dumps(catalog_meta, ensure_ascii=False, indent=2) + "\n"
    if args.check:
        current_cars = CARS_META.read_text(encoding="utf-8")
        current_catalog = CATALOG_META.read_text(encoding="utf-8")
        if current_cars != cars_text or current_catalog != catalog_text:
            raise SystemExit("seed 与 autohome 扩库结果不一致，请运行本脚本")
        print(f"✅ seed 已同步：{len(new_cars)} 款新增车型 / {len(provenance['series'])} 个车系")
        return 0
    CARS_META.write_text(cars_text, encoding="utf-8")
    CATALOG_META.write_text(catalog_text, encoding="utf-8")
    print(f"wrote {CARS_META.name} / {CATALOG_META.name}: +{len(new_cars)} trims / +{len(provenance['series'])} series")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
