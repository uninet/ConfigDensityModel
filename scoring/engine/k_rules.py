#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""K 条款校验（deep module）—— k 必须等于 k-rules.yaml 已登记条款的乘积。

规则：
  - 禁止 k > 1；
  - k_clauses 必须全部在 k-rules.yaml clauses 中登记且带固定 factor，且与 in_use 登记一致；
  - strict 模式下 k 必须等于条款乘积（误差 <1e-9）；未登记条款的 k≠1 直接拒绝；
  - 乘积低于 synthesis.floor（0.80）时取 floor 并显式 soft-veto 告警；
  - k3 只允许 0 / -0.05 / -0.15，非 0 时必须绑定 k3_clause: K3。
"""
from __future__ import annotations

from pathlib import Path

import yaml

DEFAULT_K_RULES = Path(__file__).resolve().parents[1] / "config" / "k-rules.yaml"
_CACHE = {}


def load_k_rules(path: str | Path | None = None) -> dict:
    p = Path(path) if path else DEFAULT_K_RULES
    key = str(p.resolve())
    if key not in _CACHE:
        _CACHE[key] = yaml.safe_load(p.read_text(encoding="utf-8"))
    return _CACHE[key]


def _clause_list(entry: dict) -> list:
    if not entry:
        return []
    if entry.get("clauses"):
        return list(entry["clauses"])
    if entry.get("clause"):
        return [entry["clause"]]
    return []


def resolve_k(car: dict, k_rules: dict | None = None, strict: bool = True) -> dict:
    rules = k_rules or load_k_rules()
    name = car.get("name", "?")
    declared = float(car.get("k", 1.0))
    if declared > 1.0 + 1e-12:
        raise ValueError(f"{name}：K={declared} > 1，禁止 K>1（仅允许条款折价）")
    if declared <= 0:
        raise ValueError(f"{name}：K={declared} 必须为正数")

    # ── K3：分子扣减，限定档位并绑定条款号 ──
    k3_raw = car.get("k3", 0.0)
    k3 = 0.0 if k3_raw is None else float(k3_raw)
    synth = rules.get("synthesis", {}) or {}
    allowed_k3 = [float(x) for x in synth.get("k3_allowed", [0.0, -0.05, -0.15])]
    if not any(abs(k3 - a) < 1e-9 for a in allowed_k3):
        raise ValueError(f"{name}：K3={k3} 不在允许档位 {allowed_k3}")
    k3_clause = car.get("k3_clause")
    if abs(k3) > 1e-12:
        if k3_clause != "K3":
            raise ValueError(f"{name}：K3={k3} 非 0，必须绑定 k3_clause: K3")
    if k3_clause is not None and k3_clause != "K3":
        raise ValueError(f"{name}：k3_clause={k3_clause!r} 仅允许 K3")
    clauses_spec = rules.get("clauses", {}) or {}
    if k3_clause == "K3" and "K3" not in clauses_spec:
        raise ValueError(f"{name}：k3_clause=K3 未在 k-rules.yaml clauses 登记")

    # ── 乘法条款 ──
    in_use = rules.get("in_use", {}) or {}
    registered = in_use.get(name)
    reg_clauses = _clause_list(registered)
    car_clauses = car.get("k_clauses")
    if car_clauses is not None:
        if isinstance(car_clauses, str):
            car_clauses = [car_clauses]
        else:
            car_clauses = list(car_clauses)
        if registered is not None and car_clauses != reg_clauses:
            raise ValueError(
                f"{name}：k_clauses={car_clauses} 与 k-rules.yaml in_use 登记 {reg_clauses} 不一致")
        if registered is None and strict:
            raise ValueError(f"{name}：k_clauses={car_clauses} 未在 k-rules.yaml in_use 登记")
    else:
        car_clauses = reg_clauses

    expected = 1.0
    for code in car_clauses:
        if code not in clauses_spec:
            raise ValueError(f"{name}：条款 {code} 未在 k-rules.yaml clauses 登记")
        spec = clauses_spec[code]
        factor = spec.get("factor")
        if factor is None:
            raise ValueError(f"{name}：条款 {code} 无固定 factor（红线/否决类不得作为乘法条款）")
        factor = float(factor)
        if factor <= 0 or factor > 1.0:
            raise ValueError(f"{name}：条款 {code} factor={factor} 必须在 (0,1]")
        expected *= factor

    if registered is not None and registered.get("factor") is not None:
        if abs(float(registered["factor"]) - expected) > 1e-9:
            raise ValueError(
                f"{name}：k-rules.yaml in_use factor={registered['factor']} ≠ 条款乘积 {expected:.6f}")

    if strict:
        if not car_clauses and abs(declared - 1.0) > 1e-9:
            raise ValueError(f"{name}：K={declared} 但未登记任何乘法条款")
        if abs(declared - expected) > 1e-9:
            raise ValueError(
                f"{name}：K={declared} ≠ 已登记条款乘积 {expected:.6f}（条款 {car_clauses}）")
        k_raw = expected
    else:
        k_raw = declared

    floor = float(synth.get("floor", 0.80))
    soft_veto = k_raw < floor - 1e-12
    k_eff = floor if soft_veto else k_raw
    warnings = []
    if soft_veto:
        warnings.append(
            f"⚠️ soft-veto {name}：K 条款乘积 {k_raw:.4f} < 落地下限 {floor:.2f}，已按 {floor:.2f} 计并转人工复核")
    return {
        "k": k_eff,
        "k_raw": k_raw,
        "k_clauses": list(car_clauses),
        "k_soft_veto": soft_veto,
        "k3": k3,
        "k3_clause": k3_clause,
        "k_warnings": warnings,
    }
