#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
配置密度模型 · 打分主脚本（v3.5 公式链）
========================================
流水线：逐项打分 → 维度分 → 当量 → ÷ P0 → × K → 修正后密度 → R 指数（÷0.27 基准锚）

用法：
    python scoring/engine/score.py --input scoring/inputs/cars.example.yaml
    python scoring/engine/score.py --input scoring/verification/v3.4-top50-inputs.yaml   # v3.4 终榜复算验证
    python scoring/engine/score.py --input my.yaml --weights scoring/config/weights/v3.1.yaml   # 历史口径复现

输入格式（YAML）见 scoring/inputs/cars.example.yaml：
    cars:
      - name: 车款
        p0: 11.88        # 官方指导价（万元）
        k: 1.0           # K 总（缺省 1.0；条款见 scoring/config/k-rules.yaml）
        gate: "✅"       # 硬门槛（✅/⚠️/❌，❌ 不计推荐席）
        items: {S1: 4.5, ...}   # 30 项逐项分（0-5）
        # 或 dims: {S: 4.39, ...}  # 直接给七维分（与 items 互斥）
        expected: {equivalent: 3.90, density: 0.328, r: 1.22}   # 可选，对齐校验

依赖：PyYAML（pip install -r scoring/requirements.txt）
"""
import argparse
import sys
from pathlib import Path

import yaml

DEFAULT_WEIGHTS = Path(__file__).resolve().parents[1] / "config" / "weights" / "v3.5.yaml"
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
    assert abs(total - 100.0) < 1e-9, f"维度权重合计 {total}% ≠ 100%"
    return {"version": w.get("model_version", "?"), "dims": dims,
            "anchor": float(w.get("anchor", 0.27)), "items": w.get("item_weights", {})}


def items_to_dims(items: dict, weights: dict) -> dict:
    """项分 → 维度分：维度分 = Σ(项分×项权重) ÷ 维度权重（归一化 0-5）"""
    dim_w = weights["dims"]
    out = {}
    for d in DIM_ORDER:
        members = [(k, float(v["weight"] if isinstance(v, dict) else v))
                   for k, v in weights["items"].items() if k.startswith(d)]
        num = sum(float(items[k]) * w for k, w in members)
        den = sum(w for _, w in members)
        out[d] = num / den
    return out


def score_car(car: dict, weights: dict) -> dict:
    dims = car.get("dims") or items_to_dims(car["items"], weights)
    dims = {d: float(dims[d]) for d in DIM_ORDER}
    equivalent = sum(dims[d] * weights["dims"][d] for d in DIM_ORDER) / 100.0
    p0 = float(car["p0"])
    k = float(car.get("k", 1.0))
    paper = equivalent / p0
    density = paper * k
    r = density / weights["anchor"]
    return {"name": car.get("name", "?"), "p0": p0, "k": k,
            "gate": car.get("gate", ""), "dims": dims,
            "equivalent": equivalent, "paper_density": paper,
            "density": density, "r": r, "expected": car.get("expected") or {}}


def main() -> int:
    ap = argparse.ArgumentParser(description="配置密度模型打分脚本")
    ap.add_argument("--input", required=True, help="打分输入 YAML")
    ap.add_argument("--weights", default=str(DEFAULT_WEIGHTS), help="权重表 YAML（缺省 v3.5 定版）")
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

    print(f"{'#':>3}  {'车款':<26}{'P0':>7}  {'当量':>6}  {'密度':>7}  {'R':>6}  门槛")
    print("-" * 66)
    results = []
    for car in cars:
        res = score_car(car, weights)
        results.append(res)
        print(f"{res['name']:<26}{res['p0']:>7.2f}  {res['equivalent']:>6.3f}  "
              f"{res['density']:>7.3f}  {res['r']:>6.2f}  {res['gate']}")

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
        out = [{"name": r["name"], "p0": r["p0"], "k": r["k"], "gate": r["gate"],
                "dims": r["dims"], "equivalent": round(r["equivalent"], 4),
                "paper_density": round(r["paper_density"], 5),
                "density": round(r["density"], 5), "r": round(r["r"], 4)}
               for r in results]
        Path(args.json).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"已导出 JSON → {args.json}")
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
