#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DensityPick 站点数据生成器（实施票 07：只消费公开仓库发布产物）。

数据真源 = 公开仓库 releases/<release_id>/（results.json + manifest.json + weights.yaml
+ k-rules.yaml + snapshot.yaml）。本脚本不含任何评分实现：四步公式、局部基准、价位档、
R 档、名次与门槛标注全部原样搬运发布结果里的数值。

本脚本只做两件事：
  1. 校验发布产物：manifest 必需字段、results_sha256 与实际字节一致、版本字段一致、
     逐行 id/trim_slug 唯一、行数 == manifest.car_count；
  2. 把发布结果 + scripts/seeds/ 里的展示元数据（亮点、备注、英文名、slug、车身类别）
     装配成前端数据文件：cars.json / weights.json / k-rules.json / cars-slim.json，
     并把发布产物原字节拷入 src/data/release.results.json / release.manifest.json。

用法（web/ 目录）：
    python3.11 scripts/generate_data.py [--release ../releases/dp-v3.7-freeze-r1] [--out src/data]

依赖：PyYAML（读发布目录里的 weights.yaml / k-rules.yaml / snapshot.yaml）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent
REPO = WEB.parent
LOCK_PATH = WEB / "release-lock.json"
DEFAULT_OUT = WEB / "src" / "data"
SEEDS = Path(__file__).resolve().parent / "seeds"


def locked_release_id() -> str:
    """发布锁是站点消费 release 的唯一绑定来源，不允许静默回退到硬编码 ID。"""
    if not LOCK_PATH.is_file():
        raise SystemExit(f"缺少发布锁：{LOCK_PATH}")
    lock = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
    rid = lock.get("release_id")
    if not isinstance(rid, str) or not rid:
        raise SystemExit("发布锁缺少 release_id")
    return rid


def ensure_locked_release(release_dir: Path) -> None:
    expected = locked_release_id()
    if Path(release_dir).resolve().name != expected:
        raise SystemExit(f"发布目录 {release_dir} 与发布锁 {expected} 不一致")


DEFAULT_RELEASE = REPO / "releases" / locked_release_id()

DIM_ORDER = ["S", "D", "A", "C", "T", "P", "F"]
DIM_NAMES = {
    "S": "安全",
    "D": "驾控底盘",
    "A": "智能驾驶",
    "C": "三电平台与补能",
    "T": "智能座舱",
    "P": "空间实用性",
    "F": "舒适做工",
}
DIMS = list(DIM_ORDER)
GATE_LABELS = ("✅", "⚠️", "❌")
EXPECTED_DIM_COUNT = 7
EXPECTED_ITEM_COUNT = 30
# 免责声明逐字门禁（PD-P1-03）：4 条正文按换行拼接的 SHA256（seed 与前端先字一致）。
DISCLAIMER_SHA256 = "56edcb9a3ee7e458f120a9d22c60af118f761b51d0e42bf550b4957bca38629d"

CAR_FIELDS = [
    "id",
    "rank",
    "name",
    "p0",
    "k",
    "dims",
    "note",
    "reportRank",
    "series",
    "trimSlug",
    "englishName",
    "detailPath",
    "highlights",
    "bodyType",
    "liftbackFlag",
]
HIGHLIGHT_FIELDS = ["dimension", "value", "verified", "sourceUrl", "note"]
CAR_META_FIELDS = [
    "highlights", "note", "reportRank", "series", "trimSlug", "englishName", "detailPath",
    "legacyTrimSlug", "semanticSlug", "bodyType", "liftbackFlag", "bodyTypeConfidence",
]

REQUIRED_MANIFEST = (
    "release_id", "model_version", "baseline_version", "data_snapshot_version", "model_commit",
    "weights_sha256", "k_rules_sha256", "dataset_snapshot_sha256", "results_sha256",
    "car_count", "series_count", "item_detail_car_count", "price_check_date", "generated_at",
    "generator_version", "k_effective",
)


def _yaml():
    try:
        import yaml
    except ModuleNotFoundError:
        print("缺少 PyYAML：需在有 PyYAML 的解释器下运行（如 python3.11）", file=sys.stderr)
        raise SystemExit(2)
    return yaml


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def rnd(value: float, digits: int) -> float:
    """与 JS Math.round(v*10**n)/10**n 一致（先乘再四舍五入再除）。"""
    scale = 10.0 ** digits
    return math.floor(value * scale + 0.5) / scale


def write_json(path: Path, payload) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
    return sha256_bytes(text.encode("utf-8"))


def atomic_write_pretty(path: Path, payload) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
    return sha256_bytes(text.encode("utf-8"))


def read_release(release_dir: Path) -> dict:
    """读取并校验发布产物；任何绑定不一致直接失败。"""
    ensure_locked_release(release_dir)
    release_dir = Path(release_dir).resolve()
    mpath = release_dir / "manifest.json"
    rpath = release_dir / "results.json"
    if not mpath.is_file() or not rpath.is_file():
        raise SystemExit(f"发布产物缺失：{release_dir}（需要 manifest.json 与 results.json）")
    manifest = load_json(mpath)
    for field in REQUIRED_MANIFEST:
        if manifest.get(field) in (None, "", [], {}):
            raise SystemExit(f"manifest 缺必需字段：{field}")
    results_bytes = rpath.read_bytes()
    if sha256_bytes(results_bytes) != manifest["results_sha256"]:
        raise SystemExit("results.json 的 SHA-256 与 manifest.results_sha256 不一致，拒绝消费")
    doc = json.loads(results_bytes.decode("utf-8"))
    if doc.get("release_id") != manifest["release_id"]:
        raise SystemExit("results.release_id 与 manifest 不一致")
    for key in ("model_version", "baseline_version", "data_snapshot_version"):
        if doc.get(key) != manifest[key]:
            raise SystemExit(f"results.{key} 与 manifest 不一致")
    rows = doc.get("results")
    if not isinstance(rows, list) or len(rows) != manifest["car_count"]:
        raise SystemExit("results 车型数与 manifest.car_count 不一致")
    ids = [r.get("id") for r in rows]
    slugs = [r.get("trim_slug") for r in rows]
    if len(set(ids)) != len(rows) or len(set(slugs)) != len(rows) or None in ids or None in slugs:
        raise SystemExit("results 的 id / trim_slug 存在重复或缺失")
    yaml = _yaml()
    weights = yaml.safe_load((release_dir / "weights.yaml").read_text(encoding="utf-8"))
    k_rules = yaml.safe_load((release_dir / "k-rules.yaml").read_text(encoding="utf-8"))
    snapshot = yaml.safe_load((release_dir / "snapshot.yaml").read_text(encoding="utf-8"))
    if sha256_bytes((release_dir / "weights.yaml").read_bytes()) != manifest["weights_sha256"]:
        raise SystemExit("weights.yaml 的 SHA-256 与 manifest.weights_sha256 不一致")
    if sha256_bytes((release_dir / "k-rules.yaml").read_bytes()) != manifest["k_rules_sha256"]:
        raise SystemExit("k-rules.yaml 的 SHA-256 与 manifest.k_rules_sha256 不一致")
    if sha256_bytes((release_dir / "snapshot.yaml").read_bytes()) != manifest["dataset_snapshot_sha256"]:
        raise SystemExit("snapshot.yaml 的 SHA-256 与 manifest.dataset_snapshot_sha256 不一致")
    return {
        "dir": release_dir,
        "manifest": manifest,
        "doc": doc,
        "rows": rows,
        "weights": weights,
        "k_rules": k_rules,
        "snapshot": snapshot,
        "results_bytes": results_bytes,
        "manifest_bytes": mpath.read_bytes(),
    }


def read_seeds() -> dict:
    cars_seed = load_json(SEEDS / "cars-meta.json")
    catalog_seed = load_json(SEEDS / "catalog-meta.json")
    return {"cars": cars_seed, "catalog": catalog_seed}


def load_weights_payload(release: dict) -> dict:
    w = release["weights"]
    dim_w = w.get("dimension_weights") or {}
    if list(dim_w.keys()) != DIM_ORDER:
        raise SystemExit(f"发布 weights.yaml 的维度顺序异常：{list(dim_w.keys())}")
    if len(dim_w) != EXPECTED_DIM_COUNT or len(w.get("item_weights") or {}) != EXPECTED_ITEM_COUNT:
        raise SystemExit("发布 weights.yaml 维度/项数不符合 7 维 30 项结构契约")
    items = [{"id": code, "name": info.get("name", code), "weight": float(info["weight"])}
             for code, info in w["item_weights"].items()]
    return {
        "modelVersion": w["model_version"],
        "anchor": w["anchor"],
        "dimensions": [{"id": d, "name": DIM_NAMES[d], "weight": dim_w[d]} for d in DIM_ORDER],
        "items": items,
    }


def load_k_rules_payload(release: dict) -> dict:
    raw = release["k_rules"]
    clauses = []
    for cid, c in (raw.get("clauses") or {}).items():
        clauses.append({
            "id": cid,
            "name": c.get("name", cid),
            "status": c.get("status", "active"),
            "factor": c.get("factor"),
            "molecularDeduction": c.get("molecular_deduction"),
            "trigger": c.get("trigger", ""),
            "relief": c.get("relief", ""),
            "cases": c.get("cases", []) or [],
        })
    in_use = [{"car": car, "clause": c.get("clause"), "factor": c.get("factor"), "reason": c.get("reason", "")}
              for car, c in (raw.get("in_use") or {}).items()]
    probation = [{"car": p.get("car"), "clause": p.get("clause"), "pending": p.get("pending", "")}
                 for p in (raw.get("on_probation") or [])]
    return {"clauses": clauses, "inUse": in_use, "onProbation": probation}


def build_cars(release: dict, seeds: dict) -> dict:
    manifest = release["manifest"]
    rows = sorted(release["rows"], key=lambda r: r["rank"])
    seed_cars = seeds["cars"].get("cars") or {}
    # seriesSlug 属展示元数据：取 seeds/catalog-meta.json 同 detailPath 的 trim（与旧
    # generate_semantic_slugs.py 的 car.seriesSlug = SERIES[series][1] 口径同值）。
    seed_trims = seeds["catalog"]["trims"]
    series_slug_by_detail = {t.get("detailPath"): t.get("seriesSlug") for t in seed_trims if t.get("detailPath")}
    series_slug_by_trim = {(t.get("series"), t.get("slug")): t.get("seriesSlug") for t in seed_trims}
    weights = release["weights"]
    dim_w = weights["dimension_weights"]
    anchor = weights["anchor"]

    cars = []
    for row in rows:
        rid = row["id"]
        meta = seed_cars.get(rid)
        if meta is None:
            raise SystemExit(f"cars-meta seed 缺少发布车型 {rid} 的展示元数据")
        dims = {d: float(row["dims"][d]) for d in DIM_ORDER}
        contributions = {
            d: {
                "dim": d,
                "name": DIM_NAMES[d],
                "score": dims[d],
                "weight": float(dim_w[d]),
                "contribution": dims[d] * float(dim_w[d]) / 100.0,
            }
            for d in DIM_ORDER
        }
        gate = row.get("gate")
        if gate is not None and gate not in GATE_LABELS:
            raise SystemExit(f"{rid} 的 gate={gate!r} 不在合法三档 {GATE_LABELS}")
        crown = {}
        for k in CAR_META_FIELDS:
            if k in meta:
                crown[k] = meta[k]
        series_slug = (
            meta.get("seriesSlug")
            or series_slug_by_detail.get(meta.get("detailPath"))
            or series_slug_by_trim.get((meta.get("series"), meta.get("trimSlug")))
            or next((t.get("seriesSlug") for t in seed_trims if t.get("slug") == row["trim_slug"]), None)
        )
        if not series_slug:
            raise SystemExit(f"{rid} 的 seriesSlug 无法从 seeds 解析")
        crown.update({
            "id": rid,
            "rank": row["rank"],
            "name": row["name"],
            "p0": row["p0"],
            "k": row["k"],
            "kEffective": row["k_effective"],
            "dims": dims,
            "dimContributions": contributions,
            "equivalent": row["equivalent"],
            "paperDensity": row["paper_density"],
            "density": row["density"],
            "r": row["r"],
            "trimSlug": row["trim_slug"],
            "gateLabel": gate,
            "localTypicalDensity": row["local_typical_density"],
            "vsSamePrice": row["vs_same_price"],
            "priceBand": row["price_band"],
            "priceBandId": row["price_band_id"],
            "rBand": row["r_band"],
            "rBandId": row["r_band_id"],
        })
        # 保持旧字段顺序展示惯例（不重要，但便于 diff）
        ordered = {
            "id": crown["id"], "rank": crown["rank"], "name": crown["name"],
            "p0": crown["p0"], "k": crown["k"], "kEffective": crown["kEffective"],
            "highlights": crown.get("highlights", []), "dims": crown["dims"],
            "dimContributions": crown["dimContributions"], "equivalent": crown["equivalent"],
            "paperDensity": crown["paperDensity"], "density": crown["density"], "r": crown["r"],
            "localTypicalDensity": crown["localTypicalDensity"], "vsSamePrice": crown["vsSamePrice"],
            "priceBand": crown["priceBand"], "priceBandId": crown["priceBandId"],
            "rBand": crown["rBand"], "rBandId": crown["rBandId"],
            "note": crown.get("note", ""), "reportRank": crown.get("reportRank"),
            "series": crown.get("series"), "trimSlug": crown["trimSlug"],
            "gateLabel": crown["gateLabel"], "bodyType": crown.get("bodyType", "未核实"),
            "liftbackFlag": bool(crown.get("liftbackFlag")), "bodyTypeConfidence": crown.get("bodyTypeConfidence"),
            "seriesSlug": series_slug, "englishName": crown.get("englishName"),
            "detailPath": crown.get("detailPath"), "legacyTrimSlug": crown.get("legacyTrimSlug"),
            "semanticSlug": crown.get("semanticSlug"),
        }
        cars.append(ordered)

    red = seeds["cars"]["redlines"]
    disclaimer = red.get("disclaimer") or []
    if hashlib.sha256("\n".join(disclaimer).encode("utf-8")).hexdigest() != DISCLAIMER_SHA256:
        raise SystemExit("seed 的免责声明与钉住的 SHA-256 不一致")
    snapshot = release["snapshot"]
    data_point = snapshot.get("data_point", red.get("dataPoint", ""))
    redlines = {
        "dimensionWeights": {d["id"]: d["weight"] for d in load_weights_payload(release)["dimensions"]},
        "itemWeights": {i["id"]: i["weight"] for i in load_weights_payload(release)["items"]},
        "dimensionCount": EXPECTED_DIM_COUNT,
        "itemCount": EXPECTED_ITEM_COUNT,
        "fullRankCount": len(cars),
        "seatCount": len(cars),
        "seatRankAsc": list(range(1, len(cars) + 1)),
        "seatIds": [c["id"] for c in cars],
        "disclaimer": disclaimer,
        "source": f"releases/{manifest['release_id']}/results.json",
        "dataPoint": data_point,
    }
    doc = {
        "modelVersion": manifest["model_version"],
        "anchor": anchor,
        "dataAsOf": seeds["cars"].get("dataAsOf", "2026-11"),
        "count": len(cars),
        "cars": cars,
        "redlines": redlines,
        "provenance": {
            "source": f"releases/{manifest['release_id']}/results.json",
            "modelVersion": manifest["model_version"],
            "dataPoint": data_point,
            "baseCars": sum(1 for c in snapshot["cars"] if c.get("items")),
            "itemsDerivedCars": sum(1 for c in snapshot["cars"] if c.get("items")),
            "dimsKeptCars": sum(1 for c in snapshot["cars"] if not c.get("items")),
        },
        "baselineVersion": manifest["baseline_version"],
        "dataSnapshotVersion": manifest["data_snapshot_version"],
        "releaseId": manifest["release_id"],
        "generatorVersion": manifest["generator_version"],
        "priceCheckDate": manifest["price_check_date"],
    }
    return doc


def build_cars_slim(cars_doc: dict, data_point: str) -> dict:
    """首屏元数据投影：只搬运展示字段，评分数值由 data.ts 直读发布结果。"""
    cars = cars_doc["cars"]

    def pool_builder():
        index: dict[str, int] = {}
        values: list[str] = []

        def add(value: str) -> int:
            got = index.get(value)
            if got is None:
                got = len(values)
                index[value] = got
                values.append(value)
            return got

        return add, values

    add_dv, dv_values = pool_builder()
    add_url, url_values = pool_builder()
    add_note, note_values = pool_builder()

    rows = []
    for car in cars:
        hl_rows = []
        for h in car.get("highlights") or []:
            hl_rows.append([
                add_dv(f"{h['dimension']}|{h['value']}"),
                1 if h.get("verified") else 0,
                add_url(h.get("sourceUrl") or ""),
                add_note(h.get("note") or ""),
            ])
        rows.append([
            car["id"],
            car["rank"],
            car["name"],
            car["p0"],
            car["k"],
            [car["dims"][d] for d in DIMS],
            car.get("note", ""),
            car.get("reportRank"),
            car.get("series"),
            car.get("trimSlug"),
            car.get("englishName"),
            car.get("detailPath"),
            hl_rows,
            car.get("bodyType", "未核实"),
            1 if car.get("liftbackFlag") else 0,
        ])
    redlines = dict(cars_doc["redlines"])
    redlines.pop("seatRankAsc", None)
    redlines.pop("seatIds", None)
    return {
        "v": 1,
        "note": "由 web/scripts/generate_data.py 从发布产物生成，勿手改：数值一律来自 release.results.json（见 data.ts）。",
        "modelVersion": cars_doc["modelVersion"],
        "baselineVersion": cars_doc["baselineVersion"],
        "dataSnapshotVersion": cars_doc["dataSnapshotVersion"],
        "releaseId": cars_doc["releaseId"],
        "anchor": cars_doc["anchor"],
        "dataAsOf": cars_doc["dataAsOf"],
        "redlines": redlines,
        "provenance": cars_doc.get("provenance"),
        "fields": CAR_FIELDS,
        "dims": DIMS,
        "highlightFields": HIGHLIGHT_FIELDS,
        "pools": {"dv": dv_values, "url": url_values, "note": note_values},
        "fixR": [],
        "rows": rows,
        "dataPoint": data_point,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="从公开仓库发布产物生成站点数据（cars.json / weights.json / k-rules.json / cars-slim.json）")
    ap.add_argument("--release", default=str(DEFAULT_RELEASE), help="发布目录 releases/<release_id>")
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="输出目录（默认 web/src/data）")
    ap.add_argument("--slim-only", action="store_true", help="兼容旧用法：只从当前数据重建 cars-slim.json（不重算评分）")
    args = ap.parse_args(argv)
    out = Path(args.out).resolve()

    if args.slim_only:
        cars_doc = load_json(out / "cars.json")
        catalog = load_json(out / "site-catalog.json")
        write_json(out / "cars-slim.json", build_cars_slim(cars_doc, catalog["meta"].get("dataPoint", "")))
        print("✅ cars-slim.json 已从当前数据重建（仅元数据投影）")
        return 0

    release = read_release(Path(args.release))
    seeds = read_seeds()
    cars_doc = build_cars(release, seeds)
    if len(cars_doc["cars"]) != release["manifest"]["car_count"]:
        raise SystemExit("车数与发布 manifest 不一致")
    ranks = sorted(c["rank"] for c in cars_doc["cars"])
    if ranks != list(range(1, len(ranks) + 1)):
        raise SystemExit("发布名次不是 1..N 连续唯一")
    weights_payload = load_weights_payload(release)
    k_rules_payload = load_k_rules_payload(release)
    slim = build_cars_slim(cars_doc, release["snapshot"].get("data_point", ""))
    if len(slim["rows"]) != release["manifest"]["car_count"]:
        raise SystemExit("slim 行数与发布 manifest 不一致")

    out.mkdir(parents=True, exist_ok=True)
    h_cars = atomic_write_pretty(out / "cars.json", cars_doc)
    h_weights = atomic_write_pretty(out / "weights.json", weights_payload)
    h_krules = atomic_write_pretty(out / "k-rules.json", k_rules_payload)
    h_slim = write_json(out / "cars-slim.json", slim)
    for fname, payload in (("release.results.json", release["results_bytes"]),
                           ("release.manifest.json", release["manifest_bytes"])):
        target = out / fname
        if target.exists():
            target.chmod(0o644)  # 发布产物是只读 0444，复制到站点后覆盖前先恢复写权限
        target.write_bytes(payload)
    manifest = release["manifest"]
    print(f"✅ 消费发布 {manifest['release_id']}（模型 {manifest['model_version']} / 基准 {manifest['baseline_version']} / 快照 {manifest['data_snapshot_version']}）")
    print(f"   {len(cars_doc['cars'])} 款 → cars.json（{h_cars[:12]}）weights.json（{h_weights[:12]}）k-rules.json（{h_krules[:12]}）cars-slim.json（{h_slim[:12]}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
