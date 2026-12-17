#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""锚点年度复核校验（v3.8）—— 按 docs/r-index.md 自订规则校验漂移声明与复核时效。

规则：
  - 每年至少复核一次（interval_days=365）；
  - 复核样本 = 8-12 万（含边界）在售车款密度中位数；
  - 若 |中位数/当前锚 - 1| > drift_threshold（0.01），必须存在漂移声明：
      decision=drift_declared_new_anchor 且 weights.anchor == effective_anchor；
  - 若未超阈值，decision=no_drift。
退出码：0 通过；1 校验失败。
"""
from __future__ import annotations

import argparse
import statistics
import sys
from datetime import date, datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scoring" / "engine"))
import score  # noqa: E402
from k_rules import load_k_rules  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="锚点年度复核校验")
    ap.add_argument("--input", default=str(ROOT / "scoring/inputs/site-batch-inputs.yaml"))
    ap.add_argument("--weights", default=str(ROOT / "scoring/config/weights/v3.8.yaml"))
    ap.add_argument("--rules", default=str(ROOT / "scoring/config/display-rules.yaml"))
    ap.add_argument("--as-of", default=None, help="校验日 YYYY-MM-DD（缺省取系统日期）")
    args = ap.parse_args()

    rules = yaml.safe_load(Path(args.rules).read_text(encoding="utf-8"))
    rev = rules["anchor_review"]
    weights = score.load_weights(Path(args.weights))
    k_rules = load_k_rules()
    cars = yaml.safe_load(Path(args.input).read_text(encoding="utf-8"))["cars"]
    results = [score.score_car(c, weights, k_rules=k_rules, strict_k=True) for c in cars]
    lo, hi = rev["reference_band"]
    vals = [r["density"] for r in results if lo <= r["p0"] <= hi]
    if not vals:
        print("✗ 复核样本为空", file=sys.stderr)
        return 1
    median = statistics.median(vals)
    anchor = float(weights["anchor"])
    drift = median / anchor - 1.0
    threshold = float(rev["drift_threshold"])
    as_of = date.fromisoformat(args.as_of) if args.as_of else date.today()
    reviewed_on = date.fromisoformat(str(rev["reviewed_on"]))
    age = (as_of - reviewed_on).days

    errors = []
    if age < 0:
        errors.append(f"复核日期 {reviewed_on} 晚于校验日 {as_of}")
    if age > int(rev["interval_days"]):
        errors.append(f"年度复核已过期：复核日 {reviewed_on}，距校验日 {age} 天 > {rev['interval_days']} 天")

    decision = str(rev.get("decision", ""))
    eff = rev.get("effective_anchor")
    prev_anchor = rev.get("previous_anchor")
    drift_prev = (median / float(prev_anchor) - 1.0) if prev_anchor else None

    def _check_declaration():
        if not decision.startswith("drift_declared"):
            errors.append(f"漂移 {drift:+.2%} 超过阈值 {threshold:.2%}，缺少漂移声明（decision={decision}）")
        if eff is None or abs(float(eff) - anchor) > 1e-9:
            errors.append(f"漂移声明 effective_anchor={eff} 与 weights.anchor={anchor} 不一致")
        declared = rev.get("observed_median")
        if declared is None or abs(float(declared) - median) > 0.005:
            errors.append(f"声明中位密度 {declared} 与复核实测 {median:.4f} 不一致")
        decl_path = ROOT / str(rev.get("declaration_ref", "docs/r-index.md")).split("#")[0]
        if not decl_path.exists():
            errors.append(f"漂移声明文档不存在：{decl_path}")
        elif "漂移声明" not in decl_path.read_text(encoding="utf-8"):
            errors.append(f"漂移声明文档未包含「漂移声明」章节：{decl_path}")

    if abs(drift) > threshold:
        _check_declaration()
    elif decision.startswith("no_drift"):
        pass
    elif decision.startswith("drift_declared"):
        # 已按漂移声明换锚：需确认相对旧锚确已超阈值，且声明与当前权重锚一致
        if drift_prev is None or abs(drift_prev) <= threshold:
            errors.append(f"decision={decision} 但相对旧锚漂移 {drift_prev} 未超阈值")
        _check_declaration()
    else:
        errors.append(f"漂移 {drift:+.2%} 未超阈值，但 decision={decision} 非 no_drift / drift_declared")

    print(f"锚点年度复核：样本 {lo:g}-{hi:g} 万 n={len(vals)}，中位密度 {median:.4f}，"
          f"当前锚 {anchor:g}，漂移 {drift:+.2%}（阈值 ±{threshold:.0%}），"
          f"复核日 {reviewed_on}（{age} 天前），decision={rev.get('decision')}")
    if errors:
        for e in errors:
            print(f"✗ {e}", file=sys.stderr)
        return 1
    print("✅ 年度复核与漂移声明校验通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
