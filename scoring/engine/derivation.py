#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
评分公式链 —— Python 侧唯一纯实现（deep module，与 JS derivation.mjs 对齐）
==============================================================================
score.py 的 score_car 与两个 verification 脚本、JS 侧 derivation.mjs 共用同一组
公式：equiv=Σ(dims×W)/100；paper=equiv/p0；density=equiv/p0×k；r=density/anchor。
K3 在 K 规则表中标 not_landed（未落地）：不扣减当量、不入乘法链，仅登记为潜在风险条款。
验证脚本的向量化实现只需断言与本模块的纯结果逐位一致，避免公式漂移。
"""
from __future__ import annotations

from bands import price_band

DIM_ORDER = ["S", "D", "A", "C", "T", "P", "F"]


def round_to(v: float, digits: int) -> float:
    return round(v, digits)


def items_to_dims(items: dict, weights: dict, strict: bool = True) -> dict:
    """项分→维度分：Σ(项分×项权重)÷维度权重。strict=False 时忽略未知键、跳过缺项。"""
    known = set(weights["items"])
    if strict:
        unknown = set(items) - known
        if unknown:
            raise ValueError(f"未知配置项键 {sorted(unknown)}")
        missing = known - set(items)
        if missing:
            raise ValueError(f"缺少 {len(missing)} 项配置分：{sorted(missing)}")
    dim_w = weights["dims"]
    out = {}
    for d in DIM_ORDER:
        members = [(k, float(v.get("weight", v) if isinstance(v, dict) else v))
                   for k, v in weights["items"].items() if k.startswith(d)]
        num = sum(float(items[k]) * w for k, w in members if k in items)
        den = sum(w for _, w in members)
        out[d] = num / den if den else 0.0
    return out


def derive(car: dict, weights: dict, strict: bool = True) -> dict:
    """输入 car（dims 或 items + p0/k）→ {dims, equivalent, paper_density, density, r, ...}。

    与 score.py score_car 同源；validation/external 脚本直接消费本函数，
    不再各自重复 (Σ dims×W)/100 与 density 公式。
    输入若带 k3 字段仅为历史兼容而透传，不参与任何计算（K3 not_landed）。
    """
    if car.get("dims"):
        dims = {d: float(car["dims"][d]) for d in DIM_ORDER}
    else:
        dims = items_to_dims(car["items"], weights, strict=strict)
        dims = {d: float(dims[d]) for d in DIM_ORDER}
    for d, v in dims.items():
        if not (0.0 <= v <= 5.0):
            raise ValueError(f"{car.get('name', '?')}：维度 {d} 分值 {v} 超出 0-5 分制")
    equivalent = sum(dims[d] * weights["dims"][d] for d in DIM_ORDER) / 100.0
    p0 = float(car["p0"])
    if p0 <= 0:
        raise ValueError(f"{car.get('name', '?')}：P0={p0} 必须为正数")
    k = float(car.get("k", 1.0))
    if not (0.5 <= k <= 1.2):
        raise ValueError(f"{car.get('name', '?')}：K 总系数 {k} 超出 [0.5,1.2]")
    k3 = float(car.get("k3", 0.0) or 0.0)
    paper = equivalent / p0
    # K3 not_landed：修正后密度 = 纸面密度 × k，k3 不进入公式
    density = paper * k
    r = density / float(weights["anchor"])
    return {"name": car.get("name", "?"), "p0": p0, "k": k, "k3": k3,
            "gate": car.get("gate", ""), "dims": dims, "equivalent": equivalent,
            "paper_density": paper, "density": density, "r": r,
            "expected": car.get("expected") or {}, "price_band": price_band(p0)}
