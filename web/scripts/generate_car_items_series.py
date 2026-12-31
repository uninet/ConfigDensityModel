#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R5 车系罗列数据生成器：向 car-items.json 幂等写入 MG4 / MG4X 两个 series 条目。

设计约束（01-rerank-architecture.md §3.2-7 / §6）：
  - car-items.json 属数据层写域，必须由生成器产出，不手改；
  - 保留人工校对的 lafa5 series 原样（含其逐项证据 itemBasis 文案），只 upsert mg4/mg4x；
  - MG4/MG4X 的 series 归类以 cars.json 的 series/trimSlug 一等字段为唯一依据
    （禁止按显示名前缀猜测——上游 9 款拼接名 series 全标 mg4，3 款 MG4X 靠 slug 归位）；
  - 每个 trim 的 items 取上游 YAML 逐项证据，dims/rank/highlights 由 buildTrim 从 cars.json 读取。

用法：cd web && python3.11 scripts/generate_car_items_series.py --release ../releases/dp-v3.7-freeze-r1 --out src/data
"""
import argparse
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

try:
    import yaml
except ImportError:
    sys.exit("需要 PyYAML：python3.11 -m pip install pyyaml")

# MG4 / MG4X 用户可见名清理（t19 / t4 §8 D2 闭环）。
# 与 generate_data.py / generate_site_catalog.py 同款规则：重跑本生成器时
# cars.json 的 name 已是清理后的独立车系名，此函数对已清名幂等（原样返回），
# 同时兼容旧的 "MG4/MG4X …" 合并名（升级前重跑也能清）。series 归类仍以
# cars.json 的 series/trimSlug 一等字段为唯一依据，本规则只作用于 name 字符串。
MERGED_NAME_PREFIX = "MG4/MG4X "


def clean_item_basis(text: str) -> str:
    """round3：证据文案去门槛三分档字样（门槛✅/待核⚠️），改为中性证据描述。"""
    if not isinstance(text, str):
        return text
    return (
        text.replace("(门槛✅)", "")
        .replace("（门槛✅）", "")
        .replace("并线待核=3.5⚠️", "并线证据不足=3.5")
        .replace("并线待核", "并线证据不足")
    )


def clean_display_name(name: str, series_slug: str | None) -> str:
    """按车系清理上游拼接展示名前缀；非 MG4/MG4X 版本名原样返回。"""
    if not isinstance(name, str) or not name.startswith(MERGED_NAME_PREFIX):
        return name
    if series_slug == "mg4":
        return "MG4 " + name[len(MERGED_NAME_PREFIX):]
    if series_slug == "mg4x":
        return name[len(MERGED_NAME_PREFIX):]  # 余串已含 "MG4X …"
    return name


# 车系元信息：key → (展示名, 基准车 id)。基准车是 v3.4 报告车（c09/c11），
# 其余 9 款为补充版本（c168-c176），全部来自 cars.json 的 series 字段。
SERIES_META = {
    "mg4": ("MG4", "c09"),
    "mg4x": ("MG4X", "c11"),
}


def atomic_write_json(path: Path, payload: dict) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description="幂等写入 car-items.json 的 MG4/MG4X series 条目")
    ap.add_argument("--release", default=None,
                    help="公开仓库的发布产物目录（读 snapshot.yaml 的逐项证据，票 07 起不再读已归档的 site-batch-inputs.yaml）")
    ap.add_argument("--out", default="src/data")
    args = ap.parse_args()

    lock_path = Path(__file__).resolve().parent.parent / "release-lock.json"
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    locked_id = lock.get("release_id")
    if not isinstance(locked_id, str) or not locked_id:
        sys.exit("发布锁缺少 release_id")
    release_dir = Path(args.release).resolve() if args.release else (Path(__file__).resolve().parents[2] / "releases" / locked_id)
    if release_dir.name != locked_id:
        sys.exit(f"发布目录 {release_dir} 与发布锁 {locked_id} 不一致")
    out = Path(args.out).resolve()
    cars_doc = json.loads((out / "cars.json").read_text(encoding="utf-8"))
    items_doc = json.loads((out / "car-items.json").read_text(encoding="utf-8"))

    # 逐项证据（items）来自发布产物的只读快照 snapshot.yaml（随发布绑定哈希，不再读已归档的 site-batch-inputs.yaml）
    snap = yaml.safe_load((release_dir / "snapshot.yaml").read_text(encoding="utf-8"))
    cars_rows = snap["cars"]
    items_by_slug = {
        c["trim_slug"]: c.get("items") for c in cars_rows
        if isinstance(c.get("trim_slug"), str) and c.get("items")
    }

    new_series = []
    for key, (display_name, base_car_id) in SERIES_META.items():
        members = [c for c in cars_doc["cars"] if c.get("series") == key]
        if not members:
            sys.exit(f"R5 失败：cars.json 无 series={key} 的车型，拒绝写入空 series")
        trims = []
        for c in sorted(members, key=lambda c: c["rank"]):
            slug = c.get("trimSlug")
            raw_items = items_by_slug.get(slug) if slug else None
            note = c.get("note", "")
            trims.append({
                "id": c["id"],
                "name": clean_display_name(c["name"], c.get("series")),
                "p0": c["p0"],
                "k": c["k"],
                "highlights": c.get("highlights", []),
                "isBase": c["id"] == base_car_id,
                "note": note,
                "items": raw_items,  # None 时 buildTrim 走 proportional breakdown
            })
        new_series.append({
            "key": key,
            "name": display_name,
            "baseCarId": base_car_id,
            "trims": trims,
        })

    # 幂等 upsert：删除已有 mg4/mg4x，追加新版；lafa5 等其他 series 的评分数据原样保留
    existing = items_doc.get("series", [])
    kept = [s for s in existing if s.get("key") not in SERIES_META]
    by_key = {s["key"]: s for s in new_series}
    # 保持顺序：原 series 顺序在前，新增 mg4/mg4x 按 SERIES_META 顺序追加
    merged = kept + [by_key[k] for k in SERIES_META if k in by_key]

    # 门槛字段全站删除：所有 series（含保留的 lafa5）的 trim 去掉 gate/gateLabel，
    # 并从 cars.json 真源补 highlights（按 trim id → car id 关联，缺则空数组）。
    car_by_id = {c["id"]: c for c in cars_doc["cars"]}
    # itemBasis 证据文案去门槛字样（原文案含「门槛✅/并线待核」旧口径）
    if isinstance(items_doc.get("itemBasis"), dict):
        for k, v in items_doc["itemBasis"].items():
            items_doc["itemBasis"][k] = clean_item_basis(v)
    for s in merged:
        for t in s.get("trims", []):
            t.pop("gate", None)
            t.pop("gateLabel", None)
            car = car_by_id.get(t.get("id"))
            t["highlights"] = car.get("highlights", []) if car else []
    items_doc["series"] = merged

    h = atomic_write_json(out / "car-items.json", items_doc)
    print(f"✅ car-items.json series upsert：{[s['key'] for s in merged]} "
          f"(mg4={len(by_key['mg4']['trims'])} trims, mg4x={len(by_key['mg4x']['trims'])} trims)")
    print(f"   437从容归位：{[c['id'] for c in cars_doc['cars'] if '437从容' in c['name'] and c.get('series') == 'mg4']}")
    print(f"   sha256 car-items={h[:12]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
