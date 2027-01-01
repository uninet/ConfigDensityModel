#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
配置密度模型 · 打分主脚本（v3.7 加权层定版：主客观 70/30 混合权重；公式链与展示层沿用 v3.6 定版）
========================================
流水线：逐项打分 → 维度分 → 当量 → ÷ P0 → × K → 修正后密度 → R 指数（÷0.27 基准锚）

── 展示层派生字段（对齐官网现行 353 款生产口径，只派生、不改公式链）──
    price_band：五档价位（由 P0 派生，与官网 PRICE_BUCKETS 逐字一致）：
        <10 → "10 万以下"；[10,15) → "10 – 15 万"；[15,20) → "15 – 20 万"；[20,30) → "20 – 30 万"；≥30 → "30 万以上"。
    r_band_id / r_band：R 档（与官网 rBandOf 一致）：super 超值区 R≥1.25；excellent 优秀 1.10≤R<1.25；
        normal 正常 0.95≤R<1.10；low 偏低 0.80≤R<0.95；floor 低配感 R<0.80。官网现行没有五星制字段，旧 stars/tier 已退役。
    pct / band_n：批内同价位百分位（按五档价位分组，纯展示派生，不参与排序；主排序是「比同价位」）。
    全榜名次 rank 与主排序在发布流水线（scoring/release/publish.py）产出，score.py 不负责。

用法：
    python scoring/engine/score.py --input scoring/inputs/cars.example.yaml
    python scoring/engine/score.py --input scoring/verification/v3.4-top50-inputs.yaml   # v3.4 终榜复算验证
    python scoring/engine/score.py --input my.yaml --weights scoring/config/weights/v3.1.yaml   # 历史口径复现

输入格式（YAML）见 scoring/inputs/cars.example.yaml：
    cars:
      - name: 车款
        p0: 11.88        # 官方指导价（万元）
        k: 1.0           # K 总（缺省 1.0；条款见 scoring/config/k-rules.yaml）
        gate: "✅"       # 智驾门槛标注（✅/⚠️/❌，只标注透传：不改分、不改排序、不影响名次）
        # k3: 0.0        # K3 技术代差在规则表中标 not_landed，不参与计算；此字段仅为输出兼容保留
        items: {S1: 4.5, ...}   # 30 项逐项分（0-5）
        # 或 dims: {S: 4.39, ...}  # 直接给七维分（与 items 互斥）
        expected: {equivalent: 3.90, density: 0.328, r: 1.22}   # 可选，对齐校验

依赖：PyYAML（pip install -r scoring/requirements.txt）
"""
import argparse
import sys
from pathlib import Path

import yaml

from bands import (PRICE_BANDS, PRICE_BAND_SLUGS, band_percentiles,
                   price_band, price_band_id, r_band)
from derivation import derive, items_to_dims

DEFAULT_WEIGHTS = Path(__file__).resolve().parents[1] / "config" / "weights" / "v3.7.yaml"
DIM_ORDER = ["S", "D", "A", "C", "T", "P", "F"]
DIM_NAMES = {
    "S": "安全", "D": "驾控底盘", "A": "智能驾驶", "C": "三电平台与补能",
    "T": "智能座舱", "P": "空间实用性", "F": "舒适做工",
}


def load_weights(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        w = yaml.safe_load(f)
    dims = {k: float(v) for k, v in w["dimension_weights"].items()}
    total = sum(dims.values())
    # 显式校验（不使用 assert：python -O 优化模式下 assert 会被剥除，校验静默失效）
    if abs(total - 100.0) >= 1e-9:
        raise ValueError(f"权重表 {path.name}：维度权重合计 {total}% ≠ 100%")
    return {"version": w.get("model_version", "?"), "dims": dims,
            "anchor": float(w.get("anchor", 0.27)), "items": w.get("item_weights", {})}


# 公式链统一由 derivation.py 实现；以下名称仅为兼容 re-export。
# 展示派生（band/star/percentile）统一由 bands.py 拥有；以下名称仅为兼容 re-export。
def score_car(car: dict, weights: dict) -> dict:
    """评分入口：委托 derivation.derive（公式链唯一实现）。"""
    return derive(car, weights)


def main() -> int:
    ap = argparse.ArgumentParser(description="配置密度模型打分脚本")
    ap.add_argument("--input", required=True, help="打分输入 YAML")
    ap.add_argument("--weights", default=str(DEFAULT_WEIGHTS), help="权重表 YAML（缺省 v3.7 定版）")
    ap.add_argument("--verify", action="store_true", help="对 expected 值做对齐校验")
    ap.add_argument("--json", default=None, help="额外导出机器可读结果 JSON 到指定路径"
                    "（批量多版本输入同样支持，供 sitegen 等下游管线使用）")
    ap.add_argument("--tol-density", type=float, default=0.001)
    ap.add_argument("--tol-r", type=float, default=0.01)
    args = ap.parse_args()

    weights = load_weights(Path(args.weights))
    with open(args.input, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    cars = data["cars"]
    print(f"权重表 {weights['version']}（维度合计 100% ✅，R 基准锚 {weights['anchor']}）"
          f"｜输入 {len(cars)} 款\n")

    results = [score_car(car, weights) for car in cars]
    pct_list = band_percentiles(results)
    # 批内重名提示（不阻断：池输入允许同名；百分位已按索引独立计算，不受重名影响）
    dup_names = sorted({r["name"] for r in results
                        if sum(1 for x in results if x["name"] == r["name"]) > 1})
    if dup_names:
        print(f"⚠️ 批内存在 {len(dup_names)} 组重名车款（百分位已按款独立计算）：{dup_names}", file=sys.stderr)
    batch_note = "" if len(cars) >= 2 else "（⚠️ 批内仅 1 款，百分位为自指值，展示以全库批内为准）"
    print(f"{'#':>3}  {'车款':<26}{'P0':>7}  {'当量':>6}  {'密度':>7}  {'R':>6}  {'价位档':<10} {'R 档':<6} {'同价位百分位':>8} 门槛")
    print("-" * 112)
    for i, res in enumerate(results):
        pct, band_n = pct_list[i]
        rb = r_band(res["r"])
        res["pct"], res["band_n"], res["r_band_id"], res["r_band"] = pct, band_n, rb["id"], rb["label"]
        print(f"{res['name']:<26}{res['p0']:>7.2f}  {res['equivalent']:>6.3f}  "
              f"{res['density']:>7.3f}  {res['r']:>6.2f}  {res['price_band']:<10} {rb['label']:<6} "
              f"{pct:>5}%({band_n:>3})  {res['gate']}{batch_note if len(cars) < 2 else ''}")

    n_fail = 0
    if args.verify or any(r["expected"] for r in results):
        print("\n── 对齐校验（与报告值比对）──")
        for res in results:
            exp = res["expected"]
            if not exp:
                continue
            checks = []
            if "equivalent" in exp:
                d = abs(res["equivalent"] - float(exp["equivalent"]))
                checks.append(("当量", d, 0.01))
            if "density" in exp:
                d = abs(res["density"] - float(exp["density"]))
                checks.append(("密度", d, args.tol_density))
            if "r" in exp:
                d = abs(res["r"] - float(exp["r"]))
                checks.append(("R", d, args.tol_r))
            for label, diff, tol in checks:
                ok = diff <= tol
                if not ok:
                    n_fail += 1
                flag = "✅" if ok else "❌"
                print(f"  {flag} {res['name']} {label}: 计算 {diff:.4f} 容差内对齐"
                      if ok else
                      f"  {flag} {res['name']} {label}: 偏差 {diff:.4f} 超容差 {tol}")
    print(f"\n复算 {len(results)} 款" + (f"，对齐校验失败 {n_fail} 项" if (args.verify or any(r['expected'] for r in results)) else ""))
    if args.json:
        import json
        out = [{"name": r["name"], "p0": r["p0"], "k": r["k"], "k3": r["k3"], "gate": r["gate"],
                "dims": r["dims"], "equivalent": round(r["equivalent"], 4),
                "paper_density": round(r["paper_density"], 5),
                "density": round(r["density"], 5), "r": round(r["r"], 4),
                "price_band": r["price_band"], "price_band_id": price_band_id(r["p0"]),
                "r_band_id": r["r_band_id"], "r_band": r["r_band"],
                "pct": r["pct"], "band_n": r["band_n"]}
               for r in results]
        Path(args.json).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"已导出 JSON → {args.json}")
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
