#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
价位段 / 星级 / 同价位百分位 —— 本仓库唯一的派生定义（deep module）
====================================================================
所有价位段（band）与星级映射都由本模块拥有；engine、两个 generator 与验证脚本
只 consumer 这一组 interface，不再各自重实现。

阈值与缓冲参数的唯一真源：scoring/config/display-rules.yaml（随模型版本记录）。
改阈值只改该配置文件；本模块只负责加载与计算。

公开 interface：
    PRICE_BANDS / PRICE_BAND_SLUGS  价位段常量与 URL slug
    STAR_RULE_VERSION / STAR_THRESHOLDS / BAND_RULE_VERSION / BAND_BUFFER
    price_band(p0) -> str           官方指导价（万元）→ 价位段（含临界带缓冲）
    stars_from_pct(pct) -> tuple    同价位百分位 → (星级, 档位词)
    r_stars(r) -> tuple             [v3.6 已退役] 历史 R 锚点 → 星级（仅供历史页复现）
    band_percentiles(results)      批内同价位百分位（❌ 门槛外不参与计算与星级）

星级映射（v3.6-pct-v1，与 score.py 实现逐字一致）：
    pct ≥ 90 → ★★★★★ 超值
    pct ≥ 75 → ★★★★  优秀
    pct ≥ 50 → ★★★   良好
    pct ≥ 25 → ★★    偏低
    pct <  25 → ★     落后
价位段（v3.8-buffer-v1，默认边界上移 0.15 万）：
    p0 < 10.15 → 10万以下；< 15.15 → 10-15万；< 20.15 → 15-20万；否则 20万+。
"""
from __future__ import annotations

from pathlib import Path

import yaml

_RULES_PATH = Path(__file__).resolve().parents[1] / "config" / "display-rules.yaml"
_RULES = yaml.safe_load(_RULES_PATH.read_text(encoding="utf-8"))

PRICE_BANDS = ["10万以下", "10-15万", "15-20万", "20万+"]
PRICE_BAND_SLUGS = {
    "10万以下": "under-100k",
    "10-15万": "100k-150k",
    "15-20万": "150k-200k",
    "20万+": "200k-plus",
}

STAR_RULE_VERSION = _RULES["star_mapping"]["rule_version"]
STAR_THRESHOLDS = tuple(
    (int(x["min_pct"]), x["stars"], x["label"])
    for x in _RULES["star_mapping"]["thresholds"]
)
BAND_RULE_VERSION = _RULES["price_band"]["rule_version"]
BAND_BOUNDARIES = tuple(float(x) for x in _RULES["price_band"]["boundaries"])
BAND_BUFFER = float(_RULES["price_band"]["buffer"])
BAND_BUFFER_MODE = str(_RULES["price_band"].get("mode", "upper"))


def _effective_boundaries(buffer: float | None = None, mode: str | None = None) -> tuple:
    buf = BAND_BUFFER if buffer is None else float(buffer)
    m = BAND_BUFFER_MODE if mode is None else str(mode)
    if buf < 0:
        raise ValueError(f"价位段缓冲必须 ≥ 0，当前 {buf}")
    if m == "upper":
        return tuple(b + buf for b in BAND_BOUNDARIES)
    if m == "lower":
        return tuple(b - buf for b in BAND_BOUNDARIES)
    if m == "none":
        return tuple(BAND_BOUNDARIES)
    raise ValueError(f"未知价位段缓冲模式：{m}")


def price_band(p0: float, buffer: float | None = None, mode: str | None = None) -> str:
    """官方指导价 P0（万元）→ 价位段；默认应用 display-rules.yaml 的临界带缓冲。"""
    b1, b2, b3 = _effective_boundaries(buffer, mode)
    if p0 < b1: return "10万以下"
    if p0 < b2: return "10-15万"
    if p0 < b3: return "15-20万"
    return "20万+"


def stars_from_pct(pct: float | None) -> tuple:
    """同价位百分位 → (星级, 档位词)。展示派生，不参与公式链。
    pct=None（❌ 门槛外）返回 (None, None)，由调用方展示为「— 门槛外」。"""
    if pct is None:
        return None, None
    for min_pct, stars, label in STAR_THRESHOLDS:
        if pct >= min_pct:
            return stars, label
    return STAR_THRESHOLDS[-1][1], STAR_THRESHOLDS[-1][2]


def stars_from_pct_level(pct: float) -> int:
    """同价位百分位 → 星数（1-5），给需要数值结果的验证脚本用。"""
    stars = stars_from_pct(pct)[0]
    return 0 if not stars else len(stars)


def r_stars(r: float) -> tuple:
    """[v3.6 已退役] 旧版 R 锚点 → 星级映射，仅为历史报告复现保留。"""
    if r >= 1.25: return "★★★★★", "超值"
    if r >= 1.10: return "★★★★", "优秀"
    if r >= 0.95: return "★★★", "良好"
    if r >= 0.80: return "★★", "偏低"
    return "★", "低配感"


def is_gate_excluded(gate: str | None) -> bool:
    """门槛 ❌ 款不参与百分位与星级计算（计算池与展示池分离）。"""
    return str(gate or "").strip().startswith("❌")


def band_percentiles(results: list) -> list:
    """批内同价位百分位（展示层派生，与 sitegen ①′ 段同公式）：
    pct = (段内 R 严格更低款数 + 0.5×并列款数) ÷ 段内有效总款数 × 100，四舍五入取整。
    返回与 results 等长、按索引对齐的 [(pct, band_n), ...]。
    ❌ 门槛外款不进入计算池：其 pct 返回 None（不参与星级），band_n 仍返回该段有效款数。
    注意：不按车名建字典——批内同名车款会互相覆盖百分位，
    每款车必须用自身 R 独立计算（v3.6.1 修复）。"""
    eligible = [res for res in results if not is_gate_excluded(res.get("gate"))]
    band_members = {}
    for res in eligible:
        band_members.setdefault(res["price_band"], []).append(res)
    out = []
    for res in results:
        grp = band_members.get(res["price_band"], [])
        n = len(grp)
        if is_gate_excluded(res.get("gate")) or n == 0:
            out.append((None, n))
            continue
        below = sum(1 for x in grp if x["r"] < res["r"])
        ties = sum(1 for x in grp if x["r"] == res["r"])
        out.append((int(round((below + 0.5 * ties) / n * 100)), n))
    return out
