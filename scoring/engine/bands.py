#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
价位档 / R 档（星级替代口径）/ 同价位百分位 —— 本仓库唯一的展示派生定义（deep module）
=========================================================================================
生产口径（2026-12-16 对齐官网现行 353 款输出）：
    五档价位 PRICE_BUCKETS（id/label/区间）与线上 app/src/lib/model.ts 的 PRICE_BUCKETS 逐字一致：
        lt10    10 万以下    [0, 10)
        10to15  10 – 15 万   [10, 15)
        15to20  15 – 20 万   [15, 20)
        20to30  20 – 30 万   [20, 30)
        gte30   30 万以上    [30, ∞)
    R 档 R_BANDS（id/label/阈值）与线上 R_BANDS/rBandOf 一致：
        super 超值区 R≥1.25 / excellent 优秀 1.10≤R<1.25 / normal 正常 0.95≤R<1.10 /
        low 偏低 0.80≤R<0.95 / floor 低配感 R<0.80
    官网现行没有「五星制」字段：线上唯一的分级展示是 R 档（BandBadge 展示 rBandOf(r)）；
    旧「同价位百分位 → 五星 stars/tier」口径已退役，仅保留函数 stars_from_pct / r_stars 给历史报告复现。
    pct / band_n 仍作为五档价位的批内百分位纯展示派生（不参与任何排序；主排序见发布流水线）。
"""
from __future__ import annotations

PRICE_BANDS = ["10 万以下", "10 – 15 万", "15 – 20 万", "20 – 30 万", "30 万以上"]
PRICE_BAND_IDS = {
    "10 万以下": "lt10",
    "10 – 15 万": "10to15",
    "15 – 20 万": "15to20",
    "20 – 30 万": "20to30",
    "30 万以上": "gte30",
}
PRICE_BAND_SLUGS = {
    "10 万以下": "under-100k",
    "10 – 15 万": "100k-150k",
    "15 – 20 万": "150k-200k",
    "20 – 30 万": "200k-300k",
    "30 万以上": "over-300k",
}

# R 档阈值与线上 src/lib/model.ts R_BANDS（按 min 从高到低匹配，rBandOf 语义）
R_BANDS = [
    {"id": "super", "label": "超值区", "min": 1.25},
    {"id": "excellent", "label": "优秀", "min": 1.10},
    {"id": "normal", "label": "正常", "min": 0.95},
    {"id": "low", "label": "偏低", "min": 0.80},
    {"id": "floor", "label": "低配感", "min": float("-inf")},
]


def price_band(p0: float) -> str:
    """官方指导价 P0（万元）→ 五档价位标签（与官网 PRICE_BUCKETS label 逐字一致）。"""
    p0 = float(p0)
    if p0 < 10:
        return "10 万以下"
    if p0 < 15:
        return "10 – 15 万"
    if p0 < 20:
        return "15 – 20 万"
    if p0 < 30:
        return "20 – 30 万"
    return "30 万以上"


def price_band_id(p0: float) -> str:
    """→ 线上 bucket id（lt10 / 10to15 / 15to20 / 20to30 / gte30）。"""
    return PRICE_BAND_IDS[price_band(p0)]


def r_band(r: float) -> dict:
    """R 指数（未舍入）→ R 档 {id, label, min}，逐条等于线上 rBandOf(r)。"""
    for band in R_BANDS:
        if float(r) >= band["min"]:
            return band
    return R_BANDS[-1]


def r_stars(r: float) -> tuple:
    """[v3.6 已退役，仅历史报告复现] 旧版 R 锚点 → 五星映射；生产口径改用 r_band。"""
    if r >= 1.25: return "★★★★★", "超值"
    if r >= 1.10: return "★★★★", "优秀"
    if r >= 0.95: return "★★★", "良好"
    if r >= 0.80: return "★★", "偏低"
    return "★", "低配感"


def stars_from_pct(pct: float) -> tuple:
    """[已退役，仅历史报告复现] 同价位百分位 → (五星, 档位词)。生产口径不再输出五星。"""
    if pct >= 90: return "★★★★★", "超值"
    if pct >= 75: return "★★★★", "优秀"
    if pct >= 50: return "★★★", "良好"
    if pct >= 25: return "★★", "偏低"
    return "★", "落后"


def stars_from_pct_level(pct: float) -> int:
    """[已退役] 同价位百分位 → 星数（1-5），仅历史脚本用。"""
    return len(stars_from_pct(pct)[0])


def band_percentiles(results: list) -> list:
    """批内同价位百分位（纯展示派生，不参与排序）：
    pct = (段内 R 严格更低款数 + 0.5×并列款数) ÷ 段内总款数 × 100，四舍五入取整。
    返回与 results 等长、按索引对齐的 [(pct, band_n), ...]。"""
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
