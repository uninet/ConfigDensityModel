#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从上游官网事实库生成车型参数卡数据。

PRD-v4 §5.3 档 1：`ConfigDensityModel/scoring/site_facts*.py` 是 A/B/C 三线
官网参数卡的**结构化转录**（只转录事实，不含分数），字段含义见该文件头部
「字段速查」。本脚本把它转成前端可直接消费的 `app/src/data/specs.json`。

设计原则（对应用户要求「结果显示可信度高」）：
1. **只搬事实，不推算**。缺字段就留 null，前端显示「待核」或不显示该行，
   绝不用车型级别或车系均值填充。
2. **保留冲突标注**。上游 `conf` 里的「存疑△」「未披露△」原样带到 `conf` 字段，
   前端在参数卡下方列出，让用户知道哪个数字不硬。
3. **可追溯**。每个版本记 `source`（哪个 facts 文件）与 `p0Note`（限时价说明）。

用法：
    python3 scripts/generate_specs.py
输出：
    src/data/specs.json
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO = ROOT.parent
FACTS_DIR = REPO / "scoring" / "facts"
MODULES = ("line_a", "line_b", "line_c1", "line_c2", "line_d")

CARS_JSON = ROOT / "src" / "data" / "cars.json"
OUT_JSON = ROOT / "src" / "data" / "specs.json"
AUTOHOME_SPECS = ROOT / "src" / "data" / "specs-autohome.json"

# 直接取值的车系级公共字段 → 输出键名
COMMON_FIELDS = {
    "wb": "wheelbase",
    "susp": "suspension",
    "damp": "damping",
    "wheel": "wheels",
    "chip": "chip",
    "scr": "screen",
    "spk": "speakers",
    "seats": "seats",
    "bags": "airbags",
    "trunk": "trunkL",
    "frunk": "frunkL",
    "v2l": "v2lKw",
    "kwh": "consumption",
    "winter": "winterRange",
    "curb": "curbWeight",
    "zero100": "zeroTo100",
    "volts": "volts",
    "atmo": "ambientLight",
    "integration": "driveIntegration",
    "rwd": "rwd",
    "supplier": "batterySupplier",
    "chem": "batteryChem",
    "bed": "bedMode",
}

# 版本级字段（trims[].o 优先，缺失回落到 common）→ 输出键名
TRIM_FIELDS = {
    "rng": "range",
    "bwh": "batteryKwh",
    "motor_kw": "motorKw",
    "charge_min": "chargeMin",
}


def load_facts() -> dict[str, tuple[str, dict, dict]]:
    """返回 slug → (来源模块, 车系 dict, 版本 dict)。"""
    # site_facts_b/c1/c2 里有 `from site_facts import ...`，需把 scoring 目录放进 sys.path
    if str(FACTS_DIR) not in sys.path:
        sys.path.insert(0, str(FACTS_DIR))

    series: dict[str, dict] = {}
    origin: dict[str, str] = {}
    for name in MODULES:
        path = FACTS_DIR / f"{name}.py"
        if not path.exists():
            print(f"warn: missing {path}", file=sys.stderr)
            continue
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        for key, val in getattr(mod, "SERIES", {}).items():
            if key not in series and isinstance(val, dict):
                series[key] = val
                origin[key] = name

    out: dict[str, tuple[str, dict, dict]] = {}
    for key, val in series.items():
        for trim in val.get("trims") or []:
            if isinstance(trim, dict) and trim.get("slug"):
                out[trim["slug"]] = (origin.get(key, "site_facts"), val, trim)
    return out


def build_spec(origin: str, series: dict, trim: dict) -> dict:
    common = series.get("common") or {}
    override = trim.get("o") or {}

    spec: dict = {
        "energy": series.get("energy"),
        "band": series.get("band"),
        "gen": series.get("gen"),
        "source": origin,
        "p0Note": trim.get("price_note"),
        "conf": list(trim.get("conf") or []),
    }

    for src_key, out_key in COMMON_FIELDS.items():
        spec[out_key] = common.get(src_key)

    for src_key, out_key in TRIM_FIELDS.items():
        value = override.get(src_key)
        if value is None:
            value = common.get(src_key)
        spec[out_key] = value

    # 悬架/芯片等是文本，空串按缺失处理
    for key, value in list(spec.items()):
        if isinstance(value, str) and not value.strip():
            spec[key] = None

    return spec


def main() -> int:
    facts = load_facts()
    if not facts:
        print("error: no facts loaded", file=sys.stderr)
        return 1

    cars = json.loads(CARS_JSON.read_text(encoding="utf-8"))["cars"]
    car_slugs = {c["trimSlug"] for c in cars if c.get("trimSlug")}

    specs: dict[str, dict] = {}
    for slug in sorted(car_slugs & facts.keys()):
        specs[slug] = build_spec(*facts[slug])

    external_meta = {"seriesCount": 0, "trimCount": 0, "fetchedAt": None}
    if AUTOHOME_SPECS.is_file():
        external = json.loads(AUTOHOME_SPECS.read_text(encoding="utf-8"))
        external_specs = external.get("specs") or {}
        for slug, spec in external_specs.items():
            if slug in car_slugs and slug not in specs:
                specs[slug] = spec
        external_meta = external.get("meta") or external_meta

    missing = sorted(car_slugs - specs.keys())

    # 统计每个字段的覆盖数，供文档与断言使用
    keys = [k for k in COMMON_FIELDS.values()] + [k for k in TRIM_FIELDS.values()]
    coverage = {
        key: sum(1 for s in specs.values() if s.get(key) not in (None, "", []))
        for key in keys
    }

    doc = {
        "meta": {
            "generatedBy": "scripts/generate_specs.py",
            "sourceModules": list(MODULES) + ["autohome-2027-01-01"],
            "externalSource": external_meta,
            "carCount": len(car_slugs),
            "covered": len(specs),
            "uncovered": len(missing),
            "coverage": dict(sorted(coverage.items(), key=lambda kv: -kv[1])),
        },
        "specs": specs,
    }
    OUT_JSON.write_text(
        json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    print(f"wrote {OUT_JSON}")
    print(f"covered {len(specs)}/{len(car_slugs)} cars, uncovered {len(missing)}")
    top = ", ".join(f"{k}={v}" for k, v in list(doc["meta"]["coverage"].items())[:8])
    print(f"field coverage: {top}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
