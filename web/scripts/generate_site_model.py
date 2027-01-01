#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""站点数据模型唯一 orchestrator（实施票 07：构建链路从公开仓库发布产物出发）。

一次跑完全部站点数据装配步骤（都不含评分实现，只搬运 releases/<release_id>/）：

  1. generate_data.py            校验发布产物 → cars.json / weights.json / k-rules.json / cars-slim.json
  2. generate_site_catalog.py    校验发布产物 + 展示元数据 → site-catalog.json / catalog-slim.json
  3. generate_semantic_slugs.py  校验语义字段 → scripts/generated/slug-map.json / slug-redirects.tsv
  4. generate_score_intros.py    文案生成（链路数值直接读 cars.json ≡ 发布产物）
  5. gen-score-intros-runtime.mjs 投影运行时瘦身版 score-intros.runtime.json

build(release_dir) 保证 invariants：车数/车系数与 manifest 一致、逐车 11 个发布字段与
release.results.json 相等、语义字段完整、slug ASCII 唯一、页面数自洽。

先要在公开仓库生成发布产物（scoring/release/publish.py），本脚本只调用 Python 标准库 +
PyYAML（generate_data 需要）；系统 python3 无 PyYAML 时请用有 yaml 的解释器（如 python3.11）。

用法（web/ 目录）：
    python3.11 scripts/generate_site_model.py [--release ../releases/dp-v3.7-freeze-r1]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
REPO = APP.parent
LOCK_PATH = APP / "release-lock.json"
CARS_PATH = APP / "src" / "data" / "cars.json"
CATALOG_PATH = APP / "src" / "data" / "site-catalog.json"


def locked_release_id() -> str:
    if not LOCK_PATH.is_file():
        raise SystemExit(f"[siteModel] 缺少发布锁：{LOCK_PATH}")
    lock = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
    rid = lock.get("release_id")
    if not isinstance(rid, str) or not rid:
        raise SystemExit("[siteModel] 发布锁缺少 release_id")
    return rid


DEFAULT_RELEASE = REPO / "releases" / locked_release_id()

RELEASE_FIELD_MAP = (
    ("rank", "rank"),
    ("p0", "p0"),
    ("k", "k"),
    ("kEffective", "k_effective"),
    ("equivalent", "equivalent"),
    ("paperDensity", "paper_density"),
    ("density", "density"),
    ("r", "r"),
    ("localTypicalDensity", "local_typical_density"),
    ("vsSamePrice", "vs_same_price"),
    ("gateLabel", "gate"),
)


def _run(name: str, *args: str) -> None:
    """以子进程跑单步 generator（子进程最干净：各自有 sys.argv 与模块常量）。"""
    script = APP / "scripts" / name
    interpreter = "node" if name.endswith(".mjs") else sys.executable
    cmd = [interpreter, str(script), *args]
    print(f"[siteModel] {' '.join(cmd)}", flush=True)
    subprocess.run(cmd, cwd=APP, check=True)


def build(release_dir: Path = DEFAULT_RELEASE) -> dict:
    release_dir = Path(release_dir).resolve()
    if release_dir.name != locked_release_id():
        raise SystemExit(
            f"[siteModel] 发布目录 {release_dir} 与发布锁 {locked_release_id()} 不一致"
        )
    if not (release_dir / "manifest.json").is_file():
        raise SystemExit(f"[siteModel] 发布目录不存在或缺少 manifest.json：{release_dir}")
    _run("generate_data.py", "--release", str(release_dir))
    _run("generate_specs.py")
    _run("generate_site_catalog.py", "--release", str(release_dir))
    _run("generate_semantic_slugs.py")
    _run("build_item_evidence.py")
    _run("generate_score_intros.py")
    _run("gen-score-intros-runtime.mjs")

    manifest = json.loads((release_dir / "manifest.json").read_text(encoding="utf-8"))
    results = json.loads((release_dir / "results.json").read_text(encoding="utf-8"))
    cars = json.loads(CARS_PATH.read_text(encoding="utf-8"))
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    rel_by_id = {r["id"]: r for r in results["results"]}

    mismatched = []
    for c in cars["cars"]:
        r = rel_by_id.get(c["id"])
        if r is None:
            mismatched.append((c["id"], "missing"))
            continue
        for site_key, rel_key in RELEASE_FIELD_MAP:
            if c.get(site_key) != r.get(rel_key):
                mismatched.append((c["id"], site_key, c.get(site_key), r.get(rel_key)))
    if mismatched:
        raise SystemExit(f"[siteModel] 站点数据与发布产物不一致：{mismatched[:5]}")
    if len(cars["cars"]) != manifest["car_count"] or len(catalog["trims"]) != manifest["car_count"]:
        raise SystemExit("[siteModel] 车数与 manifest.car_count 不一致")
    if len(catalog["series"]) != manifest["series_count"]:
        raise SystemExit("[siteModel] 车系数与 manifest.series_count 不一致")

    semantic_fields = ("semanticSlug", "detailPath", "seriesSlug", "englishName")
    missing = {k: sum(1 for c in cars["cars"] if not c.get(k)) for k in semantic_fields}
    bad_slugs = [
        t["semanticSlug"]
        for t in catalog["trims"]
        if re.search(r"[\u4e00-\u9fff]", t.get("semanticSlug", ""))
    ]
    slugs = [t.get("semanticSlug") for t in catalog["trims"]]
    duplicates = len(slugs) - len(set(slugs))
    if any(missing.values()):
        raise SystemExit(f"[siteModel] 语义字段未回填：{missing}")
    if bad_slugs or duplicates:
        raise SystemExit(f"[siteModel] slug 非法/重复：bad={bad_slugs[:5]} dup={duplicates}")

    summary = {
        "releaseId": manifest["release_id"],
        "modelVersion": manifest["model_version"],
        "baselineVersion": manifest["baseline_version"],
        "dataSnapshotVersion": manifest["data_snapshot_version"],
        "carCount": len(cars["cars"]),
        "seriesCount": len(catalog["series"]),
        "trimCount": len(catalog["trims"]),
        "missingSemanticFields": missing,
        "invalidSlugs": len(bad_slugs),
        "duplicateSlugs": duplicates,
    }
    print(f"[siteModel] ✅ 站点模型完整：{summary}", flush=True)
    return summary


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="从公开仓库发布产物一次重建完整站点数据模型（并验证 invariants）")
    ap.add_argument("--release", default=str(DEFAULT_RELEASE), help="发布目录 releases/<release_id>")
    args = ap.parse_args(argv)
    build(Path(args.release))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
