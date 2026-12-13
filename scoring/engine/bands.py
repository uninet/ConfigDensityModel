#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
价位段 / 星级 / 同价位百分位 —— 本仓库唯一的派生定义（deep module）
====================================================================
所有价位段（band）与星级映射都由本模块拥有；engine、两个 generator 与验证脚本
只 consumer 这一组 interface，不再各自重实现。改阈值只改这里。

公开 interface：
    PRICE_BANDS / PRICE_BAND_SLUGS  价位段常量与 URL slug
    price_band(p0) -> str           官方指导价（万元）→ 价位段
    stars_from_pct(pct) -> tuple    同价位百分位 → (星级, 档位词)
    r_stars(r) -> tuple             [v3.6 已退役] 历史 R 锚点 → 星级（仅供历史页复现）
    band_percentiles(results)      批内同价位百分位（与 results 索引对齐）

星级映射锚点：全库 340 款实际分布校准后写死（见 docs/r-index.md）。
pct：<10 → ★ 落后；[10,25) → ★★ 偏低；[25,50) → ★★★ 良好；[50,75) → ★★★★ 优秀；≥75 → ★★★★★ 超值。
注意：阈值是 ≥75/≥50/≥25/≥10（int round 后的百分位），与 score.py 历史实现逐字一致。
"""
from __future__ import annotations

PRICE_BANDS = ["10万以下", "10-15万", "15-20万", "20万+"]
PRICE_BAND_SLUGS = {
    "10万以下": "under-100k",
    "10-15万": "100k-150k",
    "15-20万": "150k-200k",
    "20万+": "200k-plus",
}


def price_band(p0: float) -> str:
    """官方指导价 P0（万元）→ 价位段。含 <10 的「10万以下」分支（autofill 曾漏掉此分支）。"""
    if p0 < 10: return "10万以下"
    if p0 < 15: return "10-15万"
    if p0 < 20: return "15-20万"
    return "20万+"


def stars_from_pct(pct: float) -> tuple:
    """同价位百分位 → (星级, 档位词)。展示派生，不参与公式链。"""
    if pct >= 90: return "★★★★★", "超值"
    if pct >= 75: return "★★★★", "优秀"
    if pct >= 50: return "★★★", "良好"
    if pct >= 25: return "★★", "偏低"
    return "★", "落后"


def stars_from_pct_level(pct: float) -> int:
    """同价位百分位 → 星数（1-5），给需要数值结果的验证脚本用。"""
    return len(stars_from_pct(pct)[0])


def r_stars(r: float) -> tuple:
    """[v3.6 已退役] 旧版 R 锚点 → 星级映射，仅为历史报告复现保留。"""
    if r >= 1.25: return "★★★★★", "超值"
    if r >= 1.10: return "★★★★", "优秀"
    if r >= 0.95: return "★★★", "良好"
    if r >= 0.80: return "★★", "偏低"
    return "★", "低配感"


def band_percentiles(results: list) -> list:
    """批内同价位百分位（展示层派生，与 sitegen ①′ 段同公式）：
    pct = (段内 R 严格更低款数 + 0.5×并列款数) ÷ 段内总款数 × 100，四舍五入取整。
    返回与 results 等长、按索引对齐的 [(pct, band_n), ...]。
    注意：不按车名建字典——批内同名车款会互相覆盖百分位，
    每款车必须用自身 R 独立计算（v3.6.1 修复）。"""
    band_members = {}
    for res in results:
        band_members.setdefault(res["price_band"], []).append(res)
    out = []
    for res in results:
        grp = band_members[res["price_band"]]
        n = len(grp)
        below = sum(1 for x in grp if x["r"] < res["r"])
        ties = sum(1 for x in grp if x["r"] == res["r"])
        out.append((int(round((below + 0.5 * ties) / n * 100)), n))
    return out
