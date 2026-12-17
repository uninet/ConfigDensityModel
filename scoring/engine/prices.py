#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""价格口径校验（v3.8）：P0 统一为官方指导价；限时价只作展示列并校验期限。"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import yaml

_RULES_PATH = Path(__file__).resolve().parents[1] / "config" / "display-rules.yaml"
_RULES = yaml.safe_load(_RULES_PATH.read_text(encoding="utf-8"))
_ALLOWED_BASIS = set(_RULES["price_structure"]["p0_basis_allowed"])
_DEFAULT_AS_OF = date.fromisoformat(_RULES["price_structure"]["promo_expiry_check_as_of"])


def validate_price(car: dict, as_of: date | None = None) -> dict:
    """校验并派生价格结构字段；返回 {p0_basis, promo_price, promo_until, promo_expired, warnings}。"""
    name = car.get("name", "?")
    basis = car.get("p0_basis", "guide")
    if basis not in _ALLOWED_BASIS:
        raise ValueError(f"{name}：p0_basis={basis!r} 不在允许集合 {sorted(_ALLOWED_BASIS)}")
    p0 = float(car["p0"])
    promo_price = car.get("promo_price")
    promo_until_raw = car.get("promo_until")
    warnings = []
    if basis != "guide":
        warnings.append(f"{name}：P0 基准为 {basis}（非官方指导价，需补指导价后重算）")

    promo_until = None
    if promo_until_raw is not None:
        try:
            promo_until = date.fromisoformat(str(promo_until_raw))
        except ValueError as exc:
            raise ValueError(f"{name}：promo_until={promo_until_raw!r} 非 ISO 日期") from exc
    promo_price_f = None
    if promo_price is not None:
        promo_price_f = float(promo_price)
        if promo_price_f <= 0:
            raise ValueError(f"{name}：promo_price={promo_price} 必须为正数")
        if promo_price_f >= p0:
            warnings.append(f"{name}：promo_price={promo_price_f} 未低于 P0={p0}")
        if promo_until is None:
            warnings.append(f"{name}：限时价 {promo_price_f} 缺少 promo_until 期限戳")
    if promo_until is not None and promo_price_f is None:
        warnings.append(f"{name}：有 promo_until 但无 promo_price")

    ref = as_of or _DEFAULT_AS_OF
    promo_expired = bool(promo_until is not None and promo_until < ref)
    if promo_expired:
        warnings.append(f"{name}：限时价已于 {promo_until.isoformat()} 过期（校验日 {ref.isoformat()}）")
    return {
        "p0_basis": basis,
        "promo_price": promo_price_f,
        "promo_until": promo_until.isoformat() if promo_until else None,
        "promo_expired": promo_expired,
        "price_warnings": warnings,
    }
