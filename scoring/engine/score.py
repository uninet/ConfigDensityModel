#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
配置密度模型 · 打分主脚本（v3.8：算法口径修复版；权重沿用 v3.7 70/30 混合权重）
========================================
流水线：逐项打分 → 维度分 → 当量 → ÷ P0 → × K → 修正后密度 → R 指数（÷基准锚）

── v3.8 算法与数据口径修复 ──
  1) K 收回条款制：K 必须等于 k-rules.yaml 已登记条款 factor 乘积，禁止 K>1；
     落地下限 0.80（未达下限取 0.80 并显式 soft-veto 告警）；K3 仅 0/-0.05/-0.15 且绑定 K3。
  2) ❌ 门槛外不参与百分位与星级（计算池与展示池分离）；展示为「— 门槛外」。
  3) 价格统一 P0 官方指导价；限时价仅展示列，结构化 p0_basis / promo_price / promo_until 并校验期限。
  4) 价位段临界带缓冲（display-rules.yaml，默认边界上移 0.15 万）。
  5) 锚点年度复核与漂移声明（display-rules.yaml anchor_review + docs/r-index.md）。
  6) 星级阈值单源化（display-rules.yaml star_mapping，随版本记录）。

── 展示层派生字段（只派生、不改公式链，--verify 校验的 equivalent/density/r 由公式链决定）──
    price_band：价位段（由 P0 派生，含临界带缓冲）：<10.15 → "10万以下"；[10.15,15.15) → "10-15万"；
        [15.15,20.15) → "15-20万"；≥20.15 → "20万+"。
    pct：同价位百分位＝段内有效池（排除 ❌）中（R 更低款数 + 0.5×并列款数）÷ 段内有效总款数 × 100。
    stars / tier：同价位百分位 → 5 星制 + 中文档位词（阈值唯一真源 display-rules.yaml）：
        pct ≥ 90% → ★★★★★ 超值；≥75% → ★★★★ 优秀；≥50% → ★★★ 良好；≥25% → ★★ 偏低；<25% → ★ 落后。
    R 指数保留为**绝对水平参考列**（÷基准锚），不参与星级映射。

用法：
    python scoring/engine/score.py --input scoring/inputs/cars.example.yaml
    python scoring/engine/score.py --input scoring/inputs/site-batch-inputs.yaml --verify
    python scoring/engine/score.py --input scoring/verification/v3.4-top50-inputs.yaml --weights scoring/config/weights/v3.4.yaml --legacy-k

输入格式（YAML）见 scoring/inputs/cars.example.yaml：
    cars:
      - name: 车款
        p0: 11.88        # 官方指导价（万元）
        p0_basis: guide  # 官方指导价口径（缺省 guide）
        promo_price: 11.39   # 可选：限时/权益价（仅展示）
        promo_until: "2026-12-31"  # 可选：限时价期限（ISO 日期）
        k: 0.95          # K 总（必须等于 k_clauses 乘积）
        k_clauses: [K1b] # 已登记条款（k-rules.yaml in_use 登记）
        k3: 0.0          # K3 分子扣减（仅 0 / -0.05 / -0.15）
        k3_clause: K3    # k3 非 0 时必填
        gate: "✅"       # 硬门槛（✅/⚠️/❌，❌ 不参与星级与百分位）
        items: {S1: 4.5, ...}   # 30 项逐项分（0-5）
        # 或 dims: {S: 4.39, ...}  # 直接给七维分（与 items 互斥）
        expected: {equivalent: 3.90, density: 0.328, r: 1.22}   # 可选，对齐校验

依赖：PyYAML（pip install -r scoring/requirements.txt）
"""
import argparse
import sys
from pathlib import Path

import yaml

from bands import (PRICE_BANDS, PRICE_BAND_SLUGS, STAR_RULE_VERSION,
                   BAND_RULE_VERSION, band_percentiles, price_band, r_stars,
                   stars_from_pct)
from derivation import derive, items_to_dims
from k_rules import load_k_rules

DEFAULT_WEIGHTS = Path(__file__).resolve().parents[1] / "config" / "weights" / "v3.8.yaml"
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
def score_car(car: dict, weights: dict, k_rules: dict | None = None,
              strict_k: bool = True) -> dict:
    """评分入口：委托 derivation.derive（公式链唯一实现）。"""
    return derive(car, weights, k_rules=k_rules, strict_k=strict_k)


def main() -> int:
    ap = argparse.ArgumentParser(description="配置密度模型打分脚本")
    ap.add_argument("--input", required=True, help="打分输入 YAML")
    ap.add_argument("--weights", default=str(DEFAULT_WEIGHTS), help="权重表 YAML（缺省 v3.8 定版）")
    ap.add_argument("--verify", action="store_true", help="对 expected 值做对齐校验")
    ap.add_argument("--json", default=None, help="额外导出机器可读结果 JSON 到指定路径"
                    "（批量多版本输入同样支持，供 sitegen 等下游管线使用）")
    ap.add_argument("--tol-density", type=float, default=0.001)
    ap.add_argument("--tol-r", type=float, default=0.01)
    ap.add_argument("--legacy-k", action="store_true",
                    help="历史版本复算：允许 K 不等于现行条款乘积（仍禁止 K>1 与 K3 越档）")
    args = ap.parse_args()

    weights = load_weights(Path(args.weights))
    k_rules = load_k_rules()
    with open(args.input, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    cars = data["cars"]
    print(f"权重表 {weights['version']}（维度合计 100% ✅，R 基准锚 {weights['anchor']:.2f}）"
          f"｜星级口径 {STAR_RULE_VERSION}｜价位段口径 {BAND_RULE_VERSION}｜输入 {len(cars)} 款\n")

    results = [score_car(car, weights, k_rules=k_rules, strict_k=not args.legacy_k)
               for car in cars]
    pct_list = band_percentiles(results)
    # 批内重名提示（不阻断：池输入允许同名；百分位已按索引独立计算，不受重名影响）
    dup_names = sorted({r["name"] for r in results
                        if sum(1 for x in results if x["name"] == r["name"]) > 1})
    if dup_names:
        print(f"⚠️ 批内存在 {len(dup_names)} 组重名车款（百分位已按款独立计算）：{dup_names}", file=sys.stderr)
    batch_note = "" if len(cars) >= 2 else "（⚠️ 批内仅 1 款，百分位为自指值、星级无意义，展示以全库批内为准）"
    print(f"{'#':>3}  {'车款':<26}{'P0':>7}  {'当量':>6}  {'密度':>7}  {'R':>6}  {'价位段':<7} {'同价位百分位':>8} {'星级':<6} 门槛")
    print("-" * 108)
    for i, res in enumerate(results):
        pct, band_n = pct_list[i]
        if pct is None:
            stars, tier, pct_text = "—", "门槛外", "—"
        else:
            stars, tier = stars_from_pct(pct)
            pct_text = f"{pct}%"
        res["pct"], res["band_n"], res["stars"], res["tier"] = pct, band_n, stars, tier
        print(f"{res['name']:<26}{res['p0']:>7.2f}  {res['equivalent']:>6.3f}  "
              f"{res['density']:>7.3f}  {res['r']:>6.2f}  {res['price_band']:<7} "
              f"{pct_text:>5}({band_n:>3})  {stars} {tier}  {res['gate']}{batch_note if len(cars) < 2 else ''}")

    # K soft-veto 与价格口径告警（汇总输出，不阻断复算）
    for r in results:
        for w in r.get("k_warnings", []):
            print(w, file=sys.stderr)
    price_warns = [w for r in results for w in r.get("price_warnings", [])]
    if price_warns:
        non_guide = [r["name"] for r in results if r.get("p0_basis", "guide") != "guide"]
        expired = [r["name"] for r in results if r.get("promo_expired")]
        no_until = [r["name"] for r in results
                    if r.get("promo_price") is not None and not r.get("promo_until")]
        print(f"⚠️ 价格口径告警 {len(price_warns)} 条：非指导价基准 {len(non_guide)} 款"
              f"{('（' + '、'.join(non_guide[:6]) + ('…' if len(non_guide) > 6 else '') + '）') if non_guide else ''}；"
              f"限时价过期 {len(expired)} 款；限时价缺期限戳 {len(no_until)} 款", file=sys.stderr)
        for name in expired:
            print(f"  ⚠️ 限时价已过期：{name}", file=sys.stderr)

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
        out = [{"name": r["name"], "p0": r["p0"], "k": r["k"], "k_raw": r["k_raw"],
                "k_clauses": r["k_clauses"], "k_soft_veto": r["k_soft_veto"],
                "k3": r["k3"], "k3_clause": r["k3_clause"], "gate": r["gate"],
                "dims": r["dims"], "equivalent": round(r["equivalent"], 4),
                "paper_density": round(r["paper_density"], 5),
                "density": round(r["density"], 5), "r": round(r["r"], 4),
                "price_band": r["price_band"], "pct": r["pct"], "band_n": r["band_n"],
                "stars": r["stars"], "tier": r["tier"],
                "p0_basis": r["p0_basis"], "promo_price": r["promo_price"],
                "promo_until": r["promo_until"], "promo_expired": r["promo_expired"],
                "star_rule_version": STAR_RULE_VERSION, "band_rule_version": BAND_RULE_VERSION}
               for r in results]
        Path(args.json).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"已导出 JSON → {args.json}")
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
