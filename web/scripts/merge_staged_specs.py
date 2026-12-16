#!/usr/bin/env python3
"""把 data-staging/specs-fill.json 里补到的参数并进 src/data/specs.json。

为什么要单独一步，而不是直接改 generate_specs.py：
上游 site_facts*.py 是「官方参数卡的结构化转录」，是 A 级证据；这次补的 47 款来自
汽车之家车系配置页，是二手转录。两者不能混在同一个 source 字段里，所以合并时
把 source 写成 "autohome-2026-12-04"，页面上的「判定依据」会显示这个来源。

规则：
1. 只填 specs.json 里没有的 slug，绝不覆盖已有值（已有的是上游 A 级转录）。
2. 字段名、取值词表与 CarSpec 完全一致；staging 里没有的字段留 null。
3. airbags 一律不填 —— staging 采集时已说明 autohome 气囊行缺失严重，会把 6 气囊
   数成 5，按「不推测」约束留空，页面上显示「待核」。
4. 重算 meta.covered / uncovered / coverage。

用法：python3 scripts/merge_staged_specs.py [--dry-run]
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
SPECS = APP / "src" / "data" / "specs.json"
CARS = APP / "src" / "data" / "cars.json"
STAGING = APP / "data-staging" / "specs-fill.json"

SOURCE_TAG = "autohome-2026-12-04"

# staging 里可能出现、但 CarSpec 没有的键（出现就报错，防止静默丢字段）
CARSPEC_KEYS = {
    "energy", "band", "gen", "source", "p0Note", "conf",
    "wheelbase", "suspension", "damping", "wheels", "chip", "screen",
    "speakers", "seats", "airbags", "trunkL", "frunkL", "v2lKw",
    "consumption", "winterRange", "curbWeight", "zeroTo100", "volts",
    "ambientLight", "driveIntegration", "rwd", "batterySupplier",
    "batteryChem", "bedMode", "range", "batteryKwh", "motorKw", "chargeMin",
}

# 采集时明确不可信的字段
BLOCKED = {"airbags"}


def main() -> int:
    dry = "--dry-run" in sys.argv
    doc = json.loads(SPECS.read_text(encoding="utf-8"))
    cars = {c["trimSlug"]: c for c in json.loads(CARS.read_text(encoding="utf-8"))["cars"]}
    staged = json.loads(STAGING.read_text(encoding="utf-8"))["items"]

    added, skipped_existing, skipped_empty = [], [], []
    for slug, entry in staged.items():
        spec = entry.get("specs") or {}
        unknown = set(spec) - CARSPEC_KEYS
        if unknown:
            print(f"ERROR {slug}: 未知字段 {sorted(unknown)}", file=sys.stderr)
            return 1

        values = {
            k: v for k, v in spec.items()
            if v is not None and k not in BLOCKED
        }
        if not values:
            skipped_empty.append(slug)
            continue
        if slug in doc["specs"]:
            skipped_existing.append(slug)
            continue

        row = {k: None for k in CARSPEC_KEYS}
        row.update(values)
        row["source"] = SOURCE_TAG
        row["band"] = None
        row["gen"] = None
        row["p0Note"] = None

        # 采集页的指导价与站内 p0 差超过 3% 时，把差异写进待核项：
        # 不擅自改 p0（那是评分口径），但要让人在参数卡上看到这个不一致。
        conf: list[str] = []
        price = entry.get("sourcePrice") or ""
        m = re.match(r"([\d.]+)\s*万", price)
        site_p0 = (cars.get(slug) or {}).get("p0")
        if m and site_p0:
            ah = float(m.group(1))
            if abs(ah - site_p0) / site_p0 > 0.03:
                conf.append(
                    f"采集页指导价 {ah:g} 万，站内 P0 {site_p0:g} 万，"
                    "版本或时点可能不同，参数按版本名取列"
                )
        row["conf"] = conf
        doc["specs"][slug] = row
        added.append(slug)

    # 重算 meta
    specs = doc["specs"]
    doc["meta"]["covered"] = len(specs)
    doc["meta"]["uncovered"] = doc["meta"]["carCount"] - len(specs)
    coverage = {}
    for key in CARSPEC_KEYS:
        if key in {"source", "conf", "band", "gen", "p0Note"}:
            continue
        coverage[key] = sum(1 for v in specs.values() if v.get(key) is not None)
    doc["meta"]["coverage"] = dict(
        sorted(coverage.items(), key=lambda kv: -kv[1])
    )
    doc["meta"]["stagedSources"] = [SOURCE_TAG]

    print(f"新增 {len(added)} 款：{', '.join(added[:6])}{' …' if len(added) > 6 else ''}")
    print(f"已有跳过 {len(skipped_existing)} 款；全空跳过 {len(skipped_empty)} 款")
    print(f"覆盖 {doc['meta']['covered']}/{doc['meta']['carCount']}，"
          f"缺 {doc['meta']['uncovered']}")

    if dry:
        print("--dry-run：未写盘")
        return 0

    SPECS.write_text(
        json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    print(f"已写入 {SPECS.relative_to(APP)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
