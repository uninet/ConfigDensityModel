#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""局部基准 v1 参考实现（独立版本号 local-baseline-v1）。

位置与职责：
    本模块独立于 CDM 核心（scoring/engine/）：只吃「P0 + 修正后密度」两列，
    不 import 引擎、不参与 当量/密度/R 公式链；发布流水线（scoring/release/）
    调用它并把结果写入发布产物。CDM 核心不吸收局部基准实现。

冻结口径（与官网现行行为逐车一致，首版不改进）：
    - 对每台目标车，取全库每台车（含目标车自身）的 lp = ln(P0)、
      ld = ln(max(修正后密度, 1e-9))；自身参与拟合，权重 1（无 leave-one-out）。
    - 近邻数 15：按 |lp − e| 排序取第 15 个近邻的距离 n（不足 15 取最远者）。
    - 带宽 t = min(max(n, ln(1.15)), ln(1.6))。
    - 邻域 |lp − e| ≤ t；tricube 核 w = (1 − (|lp − e| / t)^3)^3。
    - 加权线性回归：sw=Σw, sr=Σw·lp, si=Σw·ld, so=Σw·lp², ss=Σw·lp·ld；
      斜率 = (sw·ss − sr·si) / (sw·so − sr²)，截距 = (si − 斜率·sr) / sw；
      局部典型密度 = exp(截距 + 斜率·e)。
    - 退化回退：空邻域（sw ≤ 0）→ exp(首条记录 ld)（缺省 exp(0)）；
      |sw·so − sr²| < 1e-14 → exp(si / sw)（加权均值）；
      无固定价位段回退；无显式最小样本门槛。
    - 「比同价位」= 修正后密度 ÷ 局部典型密度 − 1。

注：自身参与且权重为 1 时 sw ≥ 1，空邻域回退在 v1 的正常输入下不可达，
    保留为防御性分支（与线上 peer.js 的 if(n<=0) 分支对应）。
"""
from __future__ import annotations

import math

BASELINE_VERSION = "local-baseline-v1"
NEIGHBORS = 15
BANDWIDTH_MIN = math.log(1.15)
BANDWIDTH_MAX = math.log(1.6)
DENSITY_FLOOR = 1e-9
COLLINEAR_EPS = 1e-14


def _fit(e: float, ordered: list, fallback_ld: float) -> float:
    "对目标 lp=e 做局部加权线性回归，返回局部典型密度。"
    nearest = sorted(ordered, key=lambda p: abs(p[0] - e))
    n = abs(nearest[min(NEIGHBORS, len(nearest)) - 1][0] - e)
    t = min(max(n, BANDWIDTH_MIN), BANDWIDTH_MAX)
    sw = sr = si = so = ss = 0.0
    for lp, ld, _density in ordered:
        c = abs(lp - e)
        if c > t:
            continue
        u = 1.0 - (c / t) ** 3
        w = u ** 3
        if w <= 0.0:
            continue
        sw += w
        sr += w * lp
        si += w * ld
        so += w * lp * lp
        ss += w * lp * ld
    if sw <= 0.0:
        return math.exp(fallback_ld)
    det = sw * so - sr * sr
    if abs(det) < COLLINEAR_EPS:
        return math.exp(si / sw)
    slope = (sw * ss - sr * si) / det
    intercept = (si - slope * sr) / sw
    return math.exp(intercept + slope * e)


def local_baseline(points: list) -> list:
    """局部基准 v1 入口。

    points: [(p0, corrected_density), ...]，按快照原始顺序（首条记录的回退取其 ld）。
    返回与输入等长、按索引对齐的 [{"local_typical_density": float, "vs_same_price": float}, ...]。
    """
    original = []
    for i, (p0, density) in enumerate(points):
        p0 = float(p0)
        density = float(density)
        if not p0 > 0.0:
            raise ValueError(f"第 {i} 条记录 P0={p0} 必须为正数，无法取 log")
        if not (math.isfinite(p0) and math.isfinite(density)):
            raise ValueError(f"第 {i} 条记录 P0/密度 不是有限数（P0={p0}, density={density}）")
        original.append((math.log(p0), math.log(max(density, DENSITY_FLOOR)), density))
    if not original:
        return []
    ordered = sorted(original, key=lambda p: p[0])
    fallback_ld = original[0][1]
    out = []
    for e, _ld, density in original:
        typical = _fit(e, ordered, fallback_ld)
        vs = density / typical - 1.0 if typical > 0.0 else 0.0
        out.append({"local_typical_density": typical, "vs_same_price": vs})
    return out
