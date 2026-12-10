#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
配置密度模型 · 打分主脚本（v3.6 展示层与条款治理；打分内核公式链与 v3.5 定版一致）
========================================
流水线：逐项打分 → 维度分 → 当量 → ÷ P0 → × K → 修正后密度 → R 指数（÷0.27 基准锚）

── 展示层派生字段（v3.6，只派生、不改公式链，--verify 校验的 equivalent/density/r 零改动）──
    price_band：价位段（由 P0 派生）：<10 → "10万以下"；[10,15) → "10-15万"；[15,20) → "15-20万"；≥20 → "20万+"。
    pct：同价位百分位＝段内（R 更低款数 + 0.5×并列款数）÷ 段内总款数 × 100（批内计算）。
    stars / tier：**同价位百分位 → 5 星制 + 中文档位词**（v3.6 起映射源由 R 绝对锚改为同价位相对表现，
        修复「超同价位 53% 拿五星、超 87% 只拿四星」的价格偏置；锚点全库 340 款实际分布校准后写死，见 docs/r-index.md）：
        pct ≥ 90% → ★★★★★ 超值
        pct ≥ 75% → ★★★★  优秀
        pct ≥ 50% → ★★★   良好
        pct ≥ 25% → ★★    偏低
        pct <  25% → ★     落后
    R 指数保留为**绝对水平参考列**（÷0.27 冻结锚），不再参与星级映射。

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


def stars_from_pct(pct: float) -> tuple:
    """同价位百分位 → (星级, 档位词)。v3.6 起星级映射源＝比同价位百分位（段内相对表现），
    锚点全库 340 款实际分布校准后写死（分布校准记录见 docs/r-index.md），只作展示派生，不参与公式链。"""
    if pct >= 90: return "★★★★★", "超值"
    if pct >= 75: return "★★★★", "优秀"
    if pct >= 50: return "★★★", "良好"
    if pct >= 25: return "★★", "偏低"
    return "★", "落后"


def r_stars(r: float) -> tuple:
    """[v3.6 已退役] 旧版 R 锚点 → 星级映射，仅为历史报告复现保留（v3.5.1 及更早口径）。
    现行星级一律用 stars_from_pct(同价位百分位)；R 保留为绝对水平参考列，不再参与星级。"""
    if r >= 1.25: return "★★★★★", "超值"
    if r >= 1.10: return "★★★★", "优秀"
    if r >= 0.95: return "★★★", "良好"
    if r >= 0.80: return "★★", "偏低"
    return "★", "低配感"


def price_band(p0: float) -> str:
    """官方指导价 P0 → 价位段（万元）。展示派生字段，与 sitegen 价位段分榜页口径一致。"""
    if p0 < 10: return "10万以下"
    if p0 < 15: return "10-15万"
    if p0 < 20: return "15-20万"
    return "20万+"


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
            "density": density, "r": r, "expected": car.get("expected") or {},
            "price_band": price_band(p0)}


def band_percentiles(results: list) -> dict:
    """批内同价位百分位（展示层派生，与 sitegen ①′ 段同公式）：
    pct = (段内 R 严格更低款数 + 0.5×并列款数) ÷ 段内总款数 × 100，四舍五入取整。
    返回 {name: (pct, band_n)}。星级/tier 由 stars_from_pct(pct) 派生（v3.6 映射源）。"""
    band_members = {}
    for res in results:
        band_members.setdefault(res["price_band"], []).append(res)
    out = {}
    for res in results:
        grp = band_members[res["price_band"]]
        n = len(grp)
        below = sum(1 for x in grp if x["r"] < res["r"])
        ties = sum(1 for x in grp if x["r"] == res["r"])
        out[res["name"]] = (int(round((below + 0.5 * ties) / n * 100)), n)
    return out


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

    results = [score_car(car, weights) for car in cars]
    pct_map = band_percentiles(results)
    batch_note = "" if len(cars) >= 2 else "（⚠️ 批内仅 1 款，百分位为自指值、星级无意义，展示以全库批内为准）"
    print(f"{'#':>3}  {'车款':<26}{'P0':>7}  {'当量':>6}  {'密度':>7}  {'R':>6}  {'价位段':<7} {'同价位百分位':>8} {'星级':<6} 门槛")
    print("-" * 108)
    for res in results:
        pct, band_n = pct_map[res["name"]]
        stars, tier = stars_from_pct(pct)
        res["pct"], res["band_n"], res["stars"], res["tier"] = pct, band_n, stars, tier
        print(f"{res['name']:<26}{res['p0']:>7.2f}  {res['equivalent']:>6.3f}  "
              f"{res['density']:>7.3f}  {res['r']:>6.2f}  {res['price_band']:<7} "
              f"{pct:>5}%({band_n:>3})  {stars} {tier}  {res['gate']}{batch_note if len(cars) < 2 else ''}")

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
                "density": round(r["density"], 5), "r": round(r["r"], 4),
                "price_band": r["price_band"], "pct": r["pct"], "band_n": r["band_n"],
                "stars": r["stars"], "tier": r["tier"]}
               for r in results]
        Path(args.json).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"已导出 JSON → {args.json}")
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
