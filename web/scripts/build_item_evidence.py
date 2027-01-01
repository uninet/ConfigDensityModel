#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成逐项证据等级展示数据（web/src/data/item-evidence.json）。

来源：archive/v3.7-340/site-batch-inputs.yaml 中每辆车的 ev（逐项 A / B / △）。
生产快照 scoring/inputs/production-353.yaml 的 340 款来自同一份 v3.7-340 打分输入，
另外 13 款待补版本没有逐项分。脚本只用「名称规范化 + 30 项分值逐一相等 + p0 相等」
建立一一对应；任一条不满足就报错退出，不猜测、不补造。

只影响展示：证据等级不进入任何评分数值、排序或发布产物。

用法（web/ 目录）：
    python3.11 scripts/build_item_evidence.py [--check]
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import yaml

WEB = Path(__file__).resolve().parent.parent
REPO = WEB.parent
PRODUCTION = REPO / "scoring" / "inputs" / "production-353.yaml"
ARCHIVE = REPO / "archive" / "v3.7-340" / "site-batch-inputs.yaml"
LOCK = WEB / "release-lock.json"
OUT = WEB / "src" / "data" / "item-evidence.json"
CATALOG = WEB / "src" / "data" / "site-catalog.json"

VALID_GRADES = ("A", "B", "△")


def normalize_name(name: str) -> str:
    text = name.strip()
    text = re.sub(r"^MG4/MG4X (MG4X )?", "", text)
    text = re.sub(r"^(MG4X? )", "", text)
    text = re.sub(r"（[^（）]*）$", "", text).strip()
    return re.sub(r"\s+", " ", text)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="只比对已生成文件，不写入")
    args = parser.parse_args()

    release_id = json.loads(LOCK.read_text(encoding="utf-8"))["release_id"]
    release_snapshot = REPO / "releases" / release_id / "snapshot.yaml"
    production = yaml.safe_load(release_snapshot.read_text(encoding="utf-8"))
    archive = yaml.safe_load(ARCHIVE.read_text(encoding="utf-8"))

    by_name: dict[str, list[dict]] = {}
    for car in archive["cars"]:
        by_name.setdefault(normalize_name(car["name"]), []).append(car)

    grades: dict[str, str] = {}
    matched = 0
    for car in production["cars"]:
        items = car.get("items")
        if not items:
            continue
        direct_ev = car.get("ev")
        if isinstance(direct_ev, dict) and set(direct_ev) == set(items):
            bad = sorted({value for value in direct_ev.values() if value not in VALID_GRADES})
            if bad:
                raise SystemExit(f"快照证据等级非法 {bad}：{car['trim_slug']}")
            grades[car["trim_slug"]] = direct_ev
            matched += 1
            continue
        candidates = [
            candidate
            for candidate in by_name.get(normalize_name(car["name"]), [])
            if candidate.get("items") == items and abs(float(candidate["p0"]) - float(car["p0"])) < 1e-9
        ]
        if len(candidates) != 1:
            raise SystemExit(
                f"无法唯一匹配逐项证据等级：{car['trim_slug']} {car['name']}（候选 {len(candidates)}）"
            )
        ev = candidates[0].get("ev")
        if not isinstance(ev, dict) or set(ev) != set(items):
            raise SystemExit(f"证据等级字段不完整：{car['trim_slug']} {car['name']}")
        bad = sorted({value for value in ev.values() if value not in VALID_GRADES})
        if bad:
            raise SystemExit(f"未知证据等级 {bad}：{car['trim_slug']}")
        grades[car["trim_slug"]] = ev
        matched += 1

    expected_with_items = sum(
        1 for car in production["cars"] if isinstance(car.get("items"), dict) and car["items"]
    )
    if matched != expected_with_items:
        raise SystemExit(f"带逐项分的车型数 {matched} != {expected_with_items}")

    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    item_order = [item["id"] for item in catalog["items"]]
    for trim_slug, ev in grades.items():
        if sorted(ev) != sorted(item_order):
            raise SystemExit(f"证据等级项集不一致：{trim_slug}")

    # 与 src/lib/item-evidence.ts 的读取顺序一致：SITE_CATALOG.trims 中「30 项齐全」的顺序。
    trim_order = [
        trim["slug"]
        for trim in catalog["trims"]
        if isinstance(trim.get("items"), dict)
        and all(isinstance(trim["items"].get(item_id), (int, float)) for item_id in item_order)
    ]
    if len(trim_order) != len(grades) or set(trim_order) != set(grades):
        raise SystemExit(f"目录顺序与证据等级键不一致：{len(trim_order)} vs {len(grades)}")

    out = {
        "version": 1,
        "note": "逐项证据等级：按 SITE_CATALOG 中有逐项分的车型顺序拼接，每款 30 项按目录项顺序；A 强 / B 中等 / △ 弱或未披露。只展示，不参与评分。",
        "grades": "".join(
            grades[slug][item_id] for slug in trim_order for item_id in item_order
        ),
    }
    text = json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n"

    if args.check:
        current = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        if current != text:
            print(f"❌ {OUT} 与生成器输出不一致，请运行 python3.11 scripts/build_item_evidence.py")
            return 1
        print(f"✅ item-evidence.json 一致：{len(grades)} 款逐项证据等级")
        return 0

    OUT.write_text(text, encoding="utf-8")
    print(f"写入 {OUT}：{len(grades)} 款 × {len(item_order)} 项")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
