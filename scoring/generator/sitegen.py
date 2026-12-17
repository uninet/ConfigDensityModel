#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
配置密度模型 · 静态官网生成器（site/）
====================================
从「打分输入 YAML（批量多版本）+ 权重表 + 报告备注（--report 可选）」一键生成纯静态官网：

    首页 index.html（项目简介 + v3.8 现行全量池 + 定版 50 席）
      └─ 车系详情页 /series/<slug>/   （车系概览 + 该系全部版本列表与分数）
           └─ 车型详情页 /trim/<slug>/ （七维分 + 当量/密度/R + 30 项参数卡 + 备注分段 + 证据引用 + 复算对齐）

特性：
  - 批量多版本打分：同一车系多版本在同一输入 YAML 内并行落分，逐款独立计算、自动归组；
  - 纯静态输出：HTML + 内联 CSS，零 JS、零构建依赖；
  - CNAME 自动写入 cdm.lessgo.top；
  - 待补占位：site-trims-pending.yaml 中登记的未打分版本，自动生成占位页并在车系页挂「⏳」；
  - 数据同源：分数一律由 score.py 公式链复算；备注/档位/价格展示优先取自打分输入 YAML
    （site-batch-inputs.yaml 等），--report 指定的报告 HTML 为可选补充（报告原件已归档至
    Git Tag / Release 资产，缺失时自动跳过、不影响从事实库重建）。

用法（在仓库根目录执行）：
    python scoring/generator/sitegen.py                          # 默认：v3.8 现行全量池 → site/
    python scoring/generator/sitegen.py --input my.yaml          # 追加/替换车系版本后再生成
    python scoring/generator/sitegen.py --check-only             # 只校验链接完整性，不写文件

新增一个版本页的标准流程：
  1) 在输入 YAML 的 cars: 下追加一款（items 30 项逐项分 或 dims 七维分，格式见 cars.example.yaml），
     可选字段：series: <车系slug> / trim_slug: <版本slug> / evidence: [证据文件路径...]；
  2) 若为新车系，在 scoring/engine/series_registry.py 的 SERIES 表登记 slug/名称/品牌；
  3) 运行 python scoring/generator/sitegen.py，首页/车系页/版本页自动重排；
  4) git commit（站点页全量再生成，diff 可审）。
"""
import argparse
import html
import json
import re
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))  # 兼容垫片：engine/ 打分引擎
from score import load_weights, score_car, DIM_ORDER, DIM_NAMES  # noqa: E402
from bands import (PRICE_BANDS, PRICE_BAND_SLUGS, STAR_RULE_VERSION, BAND_RULE_VERSION,
                   band_percentiles, price_band, r_stars, stars_from_pct)  # noqa: E402
from series_registry import SERIES, BRAND_ORDER  # noqa: E402
from autofill import disclosure_of  # 信息披露度（v3.6 §3.2）：定版 50 款逐项分入池后按同一公式实时计算

# ─────────────── 站点级常量（版本标识单一真源） ───────────────
MODEL_VERSION = "v3.8"
MODEL_VERSION_TAG = MODEL_VERSION.upper()
SITE_DEFAULT = REPO / "site"
DOMAIN = "cdm.lessgo.top"
REPO_URL = "https://github.com/uninet/config-density-model"
DATA_POINT = "2026-11-10 ~ 12-05"  # 与 README 数据口径区声明一致


# ─────────────── 进榜资格与分榜挑选（❌ 门槛外 + A00 参考区不进榜） ───────────────
def rank_eligible(t: dict) -> bool:
    """进榜资格：排除 ❌ 门槛外与 reference_area（A00 参考区）车型。"""
    gate = str(t.get("gate") or "").strip()
    return not gate.startswith("❌") and not bool(t.get("reference_area"))


def pick_band_top(trims, n: int = 10) -> list:
    """价位段 TopN：先按进榜资格过滤，再按 R（并列看密度）降序。"""
    pool = [t for t in trims if rank_eligible(t)]
    return sorted(pool, key=lambda t: (-float(t["r"]), -float(t["density"])))[:n]


def pick_band_best(trims):
    """段内密度王：仅在有进榜资格的车型中按 R（并列看密度）取最高。"""
    pool = [t for t in trims if rank_eligible(t)]
    if not pool:
        return None
    return max(pool, key=lambda t: (float(t["r"]), float(t["density"])))


def pick_series_best(trims):
    """车系密度王：仅在有进榜资格的版本中按密度（并列看 R）取最高；全为参考区则返回 None。"""
    pool = [t for t in trims if rank_eligible(t)]
    if not pool:
        return None
    return max(pool, key=lambda t: (float(t["density"]), float(t["r"])))


def derive_home_highlights(trims, band_info: dict) -> dict:
    """首页亮点实时派生（禁止硬编码）：全场密度王 / 插混最高 / 10-15万段王 / 20万+段王。"""
    eligible = [t for t in trims if rank_eligible(t)]
    if not eligible:
        raise ValueError("无具备进榜资格的车型，无法派生首页亮点")
    overall = max(eligible, key=lambda t: (float(t["density"]), float(t["r"])))
    phev_pool = [t for t in eligible if t.get("energy") == "插混"]
    phev_best = max(phev_pool, key=lambda t: (float(t["density"]), float(t["r"]))) if phev_pool else None
    band_15 = (band_info.get("10-15万") or {}).get("best")
    band_20 = (band_info.get("20万+") or {}).get("best")
    for t in (overall, phev_best, band_15, band_20):
        assert t is None or rank_eligible(t), "首页亮点不得包含 ❌ 门槛外或 A00 参考区车型"
    return {"overall": overall, "phev": phev_best, "band_15": band_15, "band_20": band_20}


def fmt_weight(v) -> str:
    return f"{float(v):.2f}"


def dim_header_cells(weights: dict) -> str:
    return "".join(f'<th>{d}<br>{fmt_weight(weights["dims"][d])}%</th>' for d in DIM_ORDER)


def dim_weight_summary(weights: dict) -> str:
    return " / ".join(f"{d}{fmt_weight(weights['dims'][d])}" for d in DIM_ORDER)


# ─────────────────────── 版本登记表（推荐席按名次键，门槛外按车名键） ───────────────────────
# slug 命名沿用 /trim/<车系slug>-<版本>/ 约定（如 lafa5-515max）
TRIMS = {
    1:  ("a05-405shuxiang",      "a05",         "纯电"),
    2:  ("a10-403yuexiang",      "a10",         "纯电"),
    3:  ("qinplus-dmi-3",        "qinplus",     "插混"),
    4:  ("lafa5-515max",         "lafa5",       "纯电"),
    5:  ("lingke20-545pro",      "lingke20",    "纯电"),
    6:  ("haibao06-dmi-entry",   "haibao06",    "插混"),
    7:  ("haibao06ev-470zunrong", "haibao06",   "纯电"),
    8:  ("haishi05-220qihang",   "haishi05",    "插混"),
    9:  ("mg4-437zhiqu",         "mg4",         "纯电"),
    10: ("songpro-133jinqu",     "songpro",     "插混"),
    11: ("mg4x-610zhixiang",     "mg4",         "纯电"),
    12: ("yuanplus-540lingxian", "yuanplus",    "纯电"),
    13: ("mona-l03-550plus",     "mona-l03",    "纯电"),
    14: ("shenlan-l06-560max",   "shenlan-l06", "纯电"),
    15: ("galaxy-e5-550laser",   "galaxy-e5",   "纯电"),
    16: ("b10-540yuexiang",      "b10",         "纯电"),
    17: ("a06-630shuxiang",      "a06",         "纯电"),
    18: ("shenlan-s05-520zhixing", "shenlan-s05", "纯电"),
    19: ("aion-i60-520laser",    "aion-i60",    "纯电"),
    20: ("galaxy-tt-640zunxiang", "galaxy-tt",  "纯电"),
    21: ("firefly-420zizai",     "firefly",     "纯电"),
    22: ("q06-602zhixiang",      "q06",         "纯电"),
    23: ("songultra-dmi-entry",  "songultra",   "插混"),
    24: ("mona-m03-540plus",     "mona-m03",    "纯电"),
    25: ("a06-630jiguang",       "a06",         "纯电"),
    26: ("id-aura-t6-540pro",    "id-aura",     "纯电"),
    27: ("shenlan-l07-670jiguang", "shenlan-l07", "纯电"),
    28: ("c10-erev-290zhixiang", "c10",         "增程"),
    29: ("mg07-610jiguang",      "mg07",        "纯电"),
    30: ("songultra-ev-605lingxian", "songultra", "纯电"),
    31: ("c10-660zhixiang",      "c10",         "纯电"),
    32: ("shenlan-s07-600jiguang", "shenlan-s07", "纯电"),
    33: ("haishi06ev-605linghang", "haishi06",  "纯电"),
    34: ("p7plus-longrange-max", "p7plus",      "纯电"),
    35: ("zeekr-007-75rwd",      "zeekr-007",   "纯电"),
    36: ("titan7ev-675rwd",      "titan7",      "纯电"),
    37: ("hanev-506zungui",      "hanev",       "纯电"),
    38: ("gwm-h10-5seat-max",    "gwm-h10",     "插混"),
    39: ("n70-pro",              "n70",         "增程"),
    40: ("xiaomi-su7-standard",  "xiaomi-su7",  "纯电"),
    41: ("xiaomi-yu7-standard",  "xiaomi-yu7",  "纯电"),
    42: ("datangev-800zunrong",  "datangev",    "纯电"),
    43: ("lixiang-i6-2026rwd",   "lixiang-i6",  "纯电"),
    44: ("lixiang-l6-ultra",     "lixiang-l6",  "增程"),
    45: ("model-3-rwd",          "model-3",     "纯电"),
    46: ("n90-max",              "n90",         "增程"),
    47: ("model-y-rwd",          "model-y",     "纯电"),
    # 门槛外参考行（键 = 规范化车名，norm_name 会去空格与尾注）
    "银河E8两驱龙腾": ("galaxy-e8-2wd-longteng", "galaxy-e8", "纯电"),
    "海豚420活力":     ("haitun-420huoli",         "haitun",    "纯电"),
    "星愿410中配":     ("xingyuan-410mid",         "xingyuan",  "纯电"),
}

# ───────────────────────── 车系级证据底稿（保守收录，逐系可查） ─────────────────────────
LINE_A_FILE = "shared/官网车系全在售版本参数卡_20万+档12车系与零跑Lafa5_并行搜索员A_20261130.md（A线第1批参数卡）"
LINE_A_SERIES = ["lafa5", "zeekr-007", "titan7", "gwm-h10", "n70", "xiaomi-su7", "xiaomi-yu7",
                 "datangev", "lixiang-i6", "lixiang-l6", "model-3", "n90", "model-y"]
LINE_B_FILE = "shared/15-20万档6车系全在售版本统一口径参数卡_并行搜索员B_20261130.md（B线第2批参数卡）"
LINE_B_SERIES = ["shenlan-l07", "shenlan-s07", "songultra", "haishi06", "p7plus", "hanev"]
LINE_C_FILE = "shared/10-15万档全在售版本_统一口径30项参数卡要点清单_搜索员C_20261130.md（C线第3批参数卡）"
LINE_C_SERIES = ["a05", "a10", "qinplus", "lafa5", "lingke20", "haibao06", "haishi05", "mg4",
                 "yuanplus", "mona-l03", "shenlan-l06", "galaxy-e5", "b10", "a06", "shenlan-s05",
                 "aion-i60", "galaxy-tt", "firefly", "q06", "songultra", "mona-m03", "id-aura",
                 "c10", "mg07", "haitun", "xingyuan"]
EVIDENCE_SERIES = {
    "lingke20": ["scoring/inputs/cars.example.yaml（30 项逐项分底稿）",
                 "data/evidence/2026-11/lingke20-unified-spec.md",
                 "data/evidence/2026-11/lingke20-vs-qiyuan-a06-research-notes.md",
                 "data/evidence/2026-11/lingke20-seal06gt-alfas5-b01-7items-20261110.md"],
    "lafa5": ["data/evidence/2026-11/leaptmotor-4cars-7items-c11-c10-b10-lafa5.md",
              "data/evidence/2026-11/mg4x-vs-lafa5-unified-evidence.md"],
    "a05": ["data/evidence/2026-11/100k-ev-4cars-leaptmotor-a10-trim-price-20261113.md"],
    "a10": ["data/evidence/2026-11/100k-ev-4cars-leaptmotor-a10-trim-price-20261113.md"],
    "b10": ["data/evidence/2026-11/leaptmotor-4cars-7items-c11-c10-b10-lafa5.md"],
    "c10": ["data/evidence/2026-11/leaptmotor-4cars-7items-c11-c10-b10-lafa5.md",
            "data/evidence/2026-11/line-c-supplement-mg07-galaxye5-c10-shenlanl06.md"],
    "mg4": ["data/evidence/2026-11/mg4-all-trims-price.md",
            "data/evidence/2026-11/mg4x-vs-lafa5-unified-evidence.md",
            "data/evidence/2026-11/line-c-mg07-mg4-reputation-value-20261108.md"],
    "mg07": ["data/evidence/2026-11/mg07-product-file-2026.md",
             "data/evidence/2026-11/line-c-mg07-mg4-reputation-value-20261108.md",
             "data/evidence/2026-11/line-c-supplement-mg07-galaxye5-c10-shenlanl06.md"],
    "a06": ["data/evidence/2026-11/lingke20-vs-qiyuan-a06-research-notes.md",
            "data/evidence/2026-11/bed-car-scenario-a06-q06-notes.md",
            "data/market/price-checks/line-c-qiyuan-a06-2027-market-competitors-20261114.md"],
    "q06": ["data/evidence/2026-11/qiyuan-q06-full-info-entry-trim.md",
            "data/evidence/2026-11/qiyuan-q06-602-density-supplement-2026-11-17.md",
            "data/evidence/2026-11/bed-car-scenario-a06-q06-notes.md"],
    "shenlan-s05": ["data/evidence/2026-11/shenlan-s05-file-check-20261127.md",
                    "data/market/price-checks/line-c-s05-upgrade-market-context-20261114.md"],
    "shenlan-s07": ["data/evidence/2026-11/shenlan-s07-entry-trim-full-config-2026-11-17.md",
                    "data/evidence/2026-11/line-b-shenlan-family-upgrade-cadence-20261114.md"],
    "shenlan-l06": ["data/evidence/2026-11/line-c-supplement-mg07-galaxye5-c10-shenlanl06.md"],
    "shenlan-l07": ["data/evidence/2026-11/line-b-shenlan-family-upgrade-cadence-20261114.md"],
    "galaxy-e5": ["data/evidence/2026-11/galaxy-e5-trim-price-800v-2026-11-18.md",
                  "data/evidence/2026-11/galaxy-e5-reputation-risk.md"],
    "galaxy-tt": ["data/evidence/2026-11/line-b-new-car-config-check-rwd-suspension-20261114.md",
                  "data/evidence/2026-11/unified-spec-v32-10cars.md"],
    "galaxy-e8": ["data/evidence/2026-11/unified-spec-v32-10cars.md"],
    "titan7": ["data/evidence/2026-11/unified-spec-v32-10cars.md"],
    "datangev": ["data/evidence/2026-11/unified-spec-v32-10cars.md"],
    "id-aura": ["data/evidence/2026-11/unified-spec-v32-10cars.md"],
    "mona-l03": ["data/evidence/2026-11/unified-spec-v32-10cars.md"],
    "haishi06": ["data/evidence/2026-11/unified-spec-v32-10cars.md"],
    "songultra": ["data/evidence/2026-11/unified-spec-v32-10cars.md"],
    "yuanplus": ["data/evidence/2026-11/unified-spec-v32-10cars.md"],
    "xiaomi-su7": ["data/evidence/2026-11/unified-spec-v32-10cars.md"],
    "xiaomi-yu7": ["data/evidence/2026-11/unified-spec-v32-10cars.md"],
    "lixiang-i6": ["data/evidence/2026-11/lixiang-i6-l6-scoring-spec.md"],
    "lixiang-l6": ["data/evidence/2026-11/lixiang-i6-l6-scoring-spec.md",
                   "data/evidence/2026-11/dongchedi-top50-phev-erev-spec.md"],
    # firefly 租电案例 HTML 已归档至 Git 历史 / Release 资产（仓库瘦身移出工作区）
    "qinplus": ["data/evidence/2026-11/dongchedi-top50-phev-erev-spec.md"],
    "haibao06": ["data/evidence/2026-11/dongchedi-top50-phev-erev-spec.md"],
    "haishi05": ["data/evidence/2026-11/dongchedi-top50-phev-erev-spec.md"],
    "songpro": ["data/evidence/2026-11/dongchedi-top50-phev-erev-spec.md"],
    "n70": ["data/evidence/2026-11/dongchedi-top50-phev-erev-spec.md"],
    "n90": ["data/evidence/2026-11/dongchedi-top50-phev-erev-spec.md"],
    "gwm-h10": ["data/evidence/2026-11/dongchedi-top50-phev-erev-spec.md"],
}

# ───────────────────── 待补版本占位（三路搜索员补齐后转为正式页） ─────────────────────
# 第1批（A线）已转正：Lafa5 2027款×5、N70 Max、N90 探索版；
# 第3批（C线）已转正：银河TT 640尊贵、640旗舰（三线收官，默认占位清空——
# 在售未打分版本一律经 autofill pending / site-trims-pending.yaml 登记，由 sitegen 合并生成占位页）
PENDING_DEFAULT = []

# ─────────────────────────────────── 共享样式 ───────────────────────────────────
CSS = """
  :root{
    --navy1:#0f2027;--navy2:#203a43;--navy3:#2c5364;
    --blue:#2563eb;--green:#059669;--amber:#d97706;--red:#dc2626;--gray:#64748b;
    --ink:#1e293b;--muted:#64748b;--line:#e2e8f0;--bg:#f5f7fa;
  }
  *{box-sizing:border-box;margin:0;padding:0}
  body{font-family:"PingFang SC","Microsoft YaHei","Helvetica Neue",Arial,sans-serif;background:var(--bg);color:var(--ink);line-height:1.6;font-size:15px}
  .topnav{position:sticky;top:0;z-index:50;background:rgba(15,32,39,.96);backdrop-filter:blur(6px);color:#fff;display:flex;align-items:center;gap:18px;padding:10px 20px;font-size:13px}
  .topnav .brand{font-weight:900;letter-spacing:.03em}
  .topnav a{color:#cbd5e1;text-decoration:none}
  .topnav a:hover{color:#fff}
  .topnav .dom{margin-left:auto;font-size:11px;color:#94a3b8;background:rgba(255,255,255,.08);border-radius:999px;padding:2px 10px}
  .hero{background:linear-gradient(135deg,var(--navy1),var(--navy2) 55%,var(--navy3));color:#fff;border-radius:0 0 22px 22px;padding:34px 36px 28px;position:relative;overflow:hidden}
  .hero::after{content:"";position:absolute;right:-60px;top:-60px;width:260px;height:260px;border-radius:50%;background:rgba(255,255,255,.06)}
  .hero .kicker{letter-spacing:.35em;font-size:12px;opacity:.75;text-transform:uppercase}
  .hero h1{font-size:26px;font-weight:800;margin:10px 0 6px}
  .hero .sub{font-size:14px;opacity:.88;max-width:980px}
  .hero .meta{display:flex;flex-wrap:wrap;gap:8px;margin-top:16px}
  .hero .meta span{background:rgba(255,255,255,.13);border:1px solid rgba(255,255,255,.22);padding:4px 12px;border-radius:999px;font-size:12px}
  .wrap{max-width:1240px;margin:0 auto;padding:0 14px 56px}
  .card{background:#fff;border:1px solid var(--line);border-radius:14px;padding:22px 24px;margin-top:22px;box-shadow:0 1px 3px rgba(15,32,39,.06)}
  h2{font-size:20px;font-weight:800;padding-left:14px;border-left:5px solid var(--blue);margin-bottom:6px}
  h2 .no{color:var(--blue);font-size:12px;font-weight:700;letter-spacing:.15em;display:block;margin-bottom:2px}
  h3.dimh{font-size:14px;color:var(--navy2);margin:14px 0 6px;padding-left:10px;border-left:4px solid var(--navy3)}
  p.lead{color:var(--muted);font-size:13px;margin-bottom:12px}
  .crumbs{font-size:12px;color:var(--muted);margin:14px 0 0}
  .crumbs a{color:var(--blue);text-decoration:none}
  .tbl-wrap{overflow:auto;max-height:80vh;border:1px solid var(--line);border-radius:12px;background:#fff}
  table.rank{width:100%;border-collapse:separate;border-spacing:0;font-size:12.5px;min-width:1040px}
  table.rank th{background:var(--navy2);color:#fff;font-weight:700;padding:8px;text-align:center;white-space:nowrap;position:sticky;top:0;z-index:5}
  table.rank th.lft{text-align:left}
  table.rank td{padding:6px 8px;border-bottom:1px solid var(--line);vertical-align:middle;background:#fff}
  table.rank tr:nth-child(even) td{background:#fafcfe}
  table.rank tr:hover td{background:#f0f6ff}
  td.num{font-variant-numeric:tabular-nums;text-align:center;white-space:nowrap}
  td.ctr{text-align:center;white-space:nowrap}
  td.carmodel{position:sticky;left:44px;min-width:200px;max-width:240px;z-index:2;white-space:normal;line-height:1.35}
  td.rank{position:sticky;left:0;z-index:2;font-weight:800;color:var(--navy2);background:#fff !important;width:44px;text-align:center}
  tr:nth-child(even) td.carmodel{background:#fafcfe}
  tr:hover td.carmodel{background:#f0f6ff}
  td.carmodel .price{font-size:11px;color:var(--muted)}
  td.carmodel a{color:var(--ink);text-decoration:none}
  td.carmodel a:hover{color:var(--blue)}
  td.note{font-size:11.5px;color:#475569;min-width:240px;max-width:320px;line-height:1.45}
  tr.failrow td{background:#fef7f7 !important}
  tr.refrow td{background:#f8fafc !important;color:var(--muted)}
  tr.newrow td{background:#f4faff !important}
  .ok,.warn,.no{display:inline-block;font-weight:800;font-size:12px;padding:1px 7px;border-radius:6px}
  .ok{background:#ecfdf5;color:var(--green)} .warn{background:#fffbeb;color:var(--amber)} .no{background:#fef2f2;color:var(--red)}
  .R1{color:var(--green);font-weight:800}.R2{color:var(--blue);font-weight:800}.R3{color:var(--gray);font-weight:800}
  .R4{color:var(--amber);font-weight:800}.R5{color:var(--red);font-weight:800}
  .band{display:inline-block;background:#eef2ff;color:#4338ca;font-size:10.5px;font-weight:700;padding:1px 8px;border-radius:999px;white-space:nowrap}
  .mini{display:block;height:5px;background:#e8eef5;border-radius:3px;margin-top:4px;overflow:hidden}
  .mini i{display:block;height:5px;border-radius:3px;background:linear-gradient(90deg,#3b82f6,#2563eb)}
  .chip{display:inline-block;font-size:11px;font-weight:800;padding:2px 10px;border-radius:999px;margin-right:6px}
  .chip.ev{background:#eff6ff;color:var(--blue)} .chip.phev{background:#fffbeb;color:var(--amber)} .chip.erev{background:#f5f3ff;color:#7c3aed}
  .chip.brand{background:#f1f5f9;color:var(--navy2)}
  .statgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:12px 0}
  .stat{background:linear-gradient(160deg,#f8faff,#eef4ff);border:1px solid #dbe7f8;border-radius:12px;padding:14px 16px}
  .stat .t{font-size:11.5px;color:var(--muted);font-weight:700}
  .stat .v{font-size:20px;font-weight:900;color:var(--navy2);margin-top:2px}
  .stat .d{font-size:11.5px;color:var(--muted);margin-top:2px}
  /* 维度条 */
  .dimrow{display:flex;align-items:center;gap:10px;margin:7px 0}
  .dimrow .lbl{width:170px;min-width:170px;font-size:12.5px;font-weight:700;color:#334155;text-align:right;white-space:nowrap}
  .dimrow .lbl small{color:var(--muted);font-weight:600}
  .dimrow .track{flex:1;position:relative;height:20px;background:#eef2f7;border-radius:6px;min-width:0}
  .dimrow .bar{position:absolute;left:0;top:0;height:20px;border-radius:6px;background:linear-gradient(90deg,#3b82f6,#2563eb)}
  .dimrow .bar.hot{background:linear-gradient(90deg,#10b981,#059669)}
  .dimrow .bar .inval{color:#fff;font-size:10.5px;font-weight:800;padding-left:8px;line-height:20px;white-space:nowrap}
  .dimrow .val{width:44px;min-width:44px;font-size:12px;font-weight:800;color:var(--navy2);text-align:left}
  /* 30 项参数卡 */
  .icards{display:grid;grid-template-columns:repeat(auto-fill,minmax(158px,1fr));gap:10px;margin:8px 0}
  .icard{border:1px solid var(--line);border-radius:10px;padding:10px 12px;background:#fbfdff;position:relative}
  .icard .code{font-size:11px;font-weight:900;color:var(--blue)}
  .icard .nm{font-size:12px;font-weight:700;color:var(--ink);margin-top:1px;line-height:1.35}
  .icard .w{font-size:10.5px;color:var(--muted);margin-top:2px}
  .icard .sc{font-size:17px;font-weight:900;color:var(--navy2);margin-top:4px}
  .icard .ibar{display:block;height:4px;background:#e8eef5;border-radius:2px;margin-top:4px;overflow:hidden}
  .icard .ibar i{display:block;height:4px;border-radius:2px;background:linear-gradient(90deg,#34d399,#059669)}
  .icard.todo{border-style:dashed;border-color:#fcd34d;background:#fffdf5}
  .icard.todo .sc{color:var(--amber);font-size:12px;letter-spacing:.05em}
  .todo-tag{display:inline-block;background:#fffbeb;border:1px dashed #fcd34d;color:var(--amber);font-size:11.5px;font-weight:700;border-radius:8px;padding:6px 12px;margin:6px 0}
  /* 备注两段 */
  .seg2{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:10px}
  @media(max-width:860px){.seg2{grid-template-columns:1fr}}
  .seg{border-radius:12px;padding:12px 15px;font-size:13px;line-height:1.7}
  .seg.pro{background:#f0fdf4;border:1px solid #bbf7d0}
  .seg.con{background:#fffbeb;border:1px solid #fde68a}
  .seg b.ttl{display:block;font-size:12px;margin-bottom:4px}
  .seg.pro b.ttl{color:var(--green)} .seg.con b.ttl{color:var(--amber)}
  blockquote{border-left:4px solid var(--blue);background:#f8faff;padding:11px 15px;border-radius:0 10px 10px 0;color:#334155;font-size:13.5px;margin:10px 0}
  details{margin-top:14px;border:1px solid var(--line);border-radius:12px;background:#fff;overflow:hidden}
  details summary{cursor:pointer;padding:12px 18px;font-weight:800;font-size:14px;color:var(--navy2);background:#f8fafc;list-style:none;display:flex;align-items:center;gap:8px}
  details summary::before{content:"▸";color:var(--blue);transition:.2s}
  details[open] summary::before{content:"▾"}
  details .inner{padding:6px 20px 18px;font-size:13px}
  details table{width:100%;border-collapse:collapse;font-size:12.5px;margin:8px 0}
  details th{background:#f1f5f9;color:var(--navy2);padding:7px 9px;text-align:left;border-bottom:2px solid var(--line)}
  details td{padding:6px 9px;border-bottom:1px solid var(--line);vertical-align:top}
  .pill{display:inline-block;background:#eef2ff;color:#4338ca;font-size:11.5px;font-weight:700;padding:2px 10px;border-radius:999px;margin:2px 6px 2px 0}
  .evlist{list-style:none;font-size:12.5px;margin-top:6px}
  .evlist li{padding:5px 0 5px 2px;border-bottom:1px dashed #eef2f7;color:#334155}
  .evlist li::before{content:"📄 ";opacity:.7}
  .evlist code{background:#f1f5f9;border-radius:5px;padding:1px 6px;font-size:11.5px;color:#0f172a}
  .pendingbox{border:1.5px dashed #fcd34d;background:#fffdf5;border-radius:12px;padding:14px 16px;margin-top:12px}
  .pendingbox h4{color:var(--amber);font-size:14px;margin-bottom:6px}
  .pendingbox ul{margin:4px 0 0 18px;font-size:13px}
  .pendingbox li{margin:3px 0}
  .pendingbox .src{color:var(--muted);font-size:11.5px}
  .brandsec{margin-top:18px}
  .brandsec h3{font-size:15px;color:var(--navy2);padding-left:10px;border-left:4px solid var(--navy3);margin-bottom:8px}
  .segrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:10px}
  .secard{border:1px solid var(--line);border-radius:12px;padding:12px 14px;background:#fbfdff;display:block;text-decoration:none;color:var(--ink)}
  .secard:hover{border-color:var(--blue);background:#f0f6ff}
  .secard .nm{font-weight:800;font-size:14px}
  .secard .ct{font-size:11.5px;color:var(--muted);margin-top:3px}
  .segrid2{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:8px;margin-top:8px}
  .segrid2 a{display:block;text-align:center;border:1px solid var(--line);border-radius:10px;padding:8px 6px;font-size:12.5px;font-weight:700;color:var(--navy2);text-decoration:none;background:#fbfdff}
  .segrid2 a:hover{border-color:var(--blue);color:var(--blue)}
  pre{background:#0f172a;color:#e2e8f0;border-radius:10px;padding:12px 14px;font-size:12px;line-height:1.7;overflow:auto;margin:8px 0}
  footer{margin-top:30px;color:var(--muted);font-size:11.5px;text-align:center;line-height:1.8}
  footer a{color:var(--blue);text-decoration:none}
"""

TIMEBAR = ("⏳ 数据时点 " + DATA_POINT + "：价格与配置请以官方渠道实时信息为准；"
           "限时/清库价过期自动转「清库行」阅读。")


# ─────────────────────────────────── 工具函数 ───────────────────────────────────
def esc(s) -> str:
    return html.escape(str(s), quote=False)


def norm_name(s: str) -> str:
    """车名规范化：去 △、空白、尾注（...），用于报告行与 YAML 输入的对齐。"""
    s = re.sub(r"（[^）]*）", "", str(s))
    s = re.sub(r"[△\s]+", "", s)
    return s


def f2(x) -> str:
    return f"{float(x):.2f}"


def f3(x) -> str:
    return f"{float(x):.3f}"


def r_class(r: float) -> str:
    if r >= 1.25: return "R1"
    if r >= 1.10: return "R2"
    if r >= 0.95: return "R3"
    if r >= 0.80: return "R4"
    return "R5"


def _price_display(res: dict, note: str = "") -> str:
    """列表价格展示：P0 官方指导价为主；限时/权益价作为展示列单列（不计入密度分母）。"""
    basis_label = {
        "guide": "官方指导价", "guide_range_low": "指导价区间下限",
        "preorder": "预售权益价", "promo_pending_guide": "限时价（指导价待补）",
    }.get(res.get("p0_basis", "guide"), res.get("p0_basis", "guide"))
    parts = [f"P0 {f2(res['p0'])} 万（{basis_label}）"]
    if res.get("promo_price") is not None:
        promo = f"限时/权益 {f2(res['promo_price'])} 万"
        if res.get("promo_until"):
            promo += f"（至 {res['promo_until']}" + ("，已过期" if res.get("promo_expired") else "") + "）"
        else:
            promo += "（期限待核）"
        parts.append(promo)
    elif note:
        parts.append(note)
    return " · ".join(parts)


def star_span(r: float, stars: str = None, tier: str = None, pct: int = None) -> str:
    """展示层派生：星级+档位词（v3.6 起映射源＝同价位百分位 stars_from_pct，阈值唯一真源
    scoring/config/display-rules.yaml；❌ 门槛外不参与星级与百分位，展示「— 门槛外」）；
    传入 stars/tier（批内派生值）时直接使用，否则回退旧 R 锚点映射（仅历史页兼容）。"""
    if stars is None or tier is None:
        if pct is None:
            stars, tier = "—", "门槛外"
        else:
            stars, tier = r_stars(r)
    tip = "门槛外·不参与星级与百分位" if pct is None else f"超过同价位 {pct}%"
    return f'<span class="{r_class(r)}" title="{tip}">{stars} {tier}</span>'


def gate_badge(gate: str) -> str:
    g = (gate or "").strip()
    if g.startswith("✅"): return '<span class="ok">✅</span>'
    if g.startswith("⚠"): return '<span class="warn">⚠️</span>'
    if g.startswith("❌"): return '<span class="no">❌</span>'
    return esc(g)


def energy_chip(kind: str) -> str:
    cls = {"纯电": "ev", "插混": "phev", "增程": "erev"}.get(kind, "ev")
    return f'<span class="chip {cls}">{esc(kind)}</span>'


def rel(depth: int, target: str) -> str:
    return "../" * depth + target


def page_shell(title: str, depth: int, body: str, kicker: str = "CONFIG DENSITY MODEL") -> str:
    """统一页面外壳：导航 + 内容 + 页脚。"""
    nav = f"""
  <nav class="topnav">
    <span class="brand">⚙️ 配置密度模型</span>
    <a href="{rel(depth, '')}">首页</a>
    <a href="{rel(depth, 'series/')}">车系目录</a>
    <a href="{rel(depth, 'bands/')}">价位段榜</a>
    <a href="{REPO_URL}" target="_blank" rel="noopener">GitHub 仓库</a>
    <span class="dom">{DOMAIN}</span>
  </nav>"""
    footer = f"""
  <footer>
    配置密度模型 {MODEL_VERSION} · 现行口径（权重沿用 v3.7 70/30 混合；{MODEL_VERSION} 算法口径修复：K 条款制/❌退出星级/价格结构化/段边界缓冲/锚点复核） · 数据时点 {DATA_POINT}｜本站由 <code>scoring/generator/sitegen.py</code> 自动生成（纯静态 HTML，可复算、可申诉）<br>
    模型为个人研究性质的开源评价项目，不构成任何购车建议；密度只衡量「买到什么」，不代表整车质量与综合产品力。<br>
    方法论与全部证据底稿见 <a href="{REPO_URL}" target="_blank" rel="noopener">GitHub 仓库</a>；第三方数据版权归原平台所有。域名 {DOMAIN}（CNAME）。
  </footer>"""
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{esc(title)}</title>
<style>{CSS}</style>
</head>
<body>
{nav}
  <div style="background:#fff7e6;border-bottom:1px solid #f0c36d;padding:8px 16px;font-size:13px;color:#8a5a00;text-align:center">{TIMEBAR}</div>
{body}
{footer}
</body>
</html>
"""


def parse_report(path: Path) -> dict:
    """从 v3.4 报告提取每行的展示信息：名次键 → {name, price, band, note, is_new, ref}。"""
    text = path.read_text(encoding="utf-8")
    out = {}
    for chunk in text.split("<tr")[1:]:
        cls_m = re.match(r'[^>]*class="([^"]*)"', chunk)
        cls = cls_m.group(1) if cls_m else ""
        is_ref = "refrow" in cls
        is_new = "newrow" in cls
        rank_m = re.search(r'<td class="ctr rank">(\d+)</td>', chunk)
        car_m = re.search(r'<td class="carmodel">(.*?)</td>', chunk, re.S)
        note_m = re.search(r'<td class="note">(.*?)</td>', chunk, re.S)
        band_m = re.search(r'<span class="band">(.*?)</span>', chunk)
        if not car_m or not note_m:
            continue
        car_html = car_m.group(1)
        name_m = re.search(r"<b>(.*?)</b>", car_html)
        price_m = re.search(r'<span class="price">(.*?)</span>', car_html)
        if not name_m:
            continue
        name = re.sub(r"<[^>]+>", "", name_m.group(1))
        key = int(rank_m.group(1)) if rank_m else norm_name(name)
        out[key] = {
            "name": name,
            "price": re.sub(r"<[^>]+>", "", price_m.group(1)) if price_m else "",
            "band": re.sub(r"<[^>]+>", "", band_m.group(1)) if band_m else "",
            "note": re.sub(r"<[^>]+>", "", note_m.group(1)),
            "is_new": is_new, "ref": is_ref,
        }
    return out


def load_k_clauses(path: Path) -> dict:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        return data.get("clauses", {}) or {}
    except Exception:
        return {}


def load_example_items(path: Path) -> dict:
    """领克20 545Pro 的 30 项逐项分底稿（本池唯一有 items 粒度的车款）。"""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        for car in data.get("cars", []):
            if "领克20" in car.get("name", "") and car.get("items"):
                return car["items"]
    except Exception:
        pass
    return {}


def split_note(note: str):
    """备注分段：沿用报告「优｜劣」约定——前段/后段机械拆分，不做语义改写。"""
    segs = [s.strip() for s in str(note).split("｜") if s.strip()]
    if len(segs) >= 2:
        return segs[0], "｜".join(segs[1:])
    return None, None


def find_k_code(text: str):
    m = re.search(r"K[1-4][a-c]", str(text))
    return m.group(0) if m else None


# ─────────────────────────────────── 组件渲染 ───────────────────────────────────
def dim_bars_html(dims, weights) -> str:
    rows = []
    for d in DIM_ORDER:
        v = float(dims[d]); w = fmt_weight(weights["dims"][d])
        bar_cls = "bar hot" if v >= 4.0 else "bar"
        rows.append(
            f'<div class="dimrow"><div class="lbl">{d} {DIM_NAMES[d]} <small>{w}%</small></div>'
            f'<div class="track"><div class="{bar_cls}" style="width:{v / 5 * 100:.1f}%">'
            f'<span class="inval">{v:.2f}</span></div></div>'
            f'<div class="val">{v:.2f}</div></div>')
    return "".join(rows)


def items_section_html(weights, items: dict, depth: int) -> str:
    """逐项参数卡：有逐项分则点亮数值+进度条，否则渲染「待补△」占位卡。"""
    parts = []
    dim_members = {}
    for code, meta in weights["items"].items():
        dim_members.setdefault(code[0], []).append((code, meta))
    filled = 0
    for d in DIM_ORDER:
        members = dim_members.get(d, [])
        dw = fmt_weight(weights["dims"][d])
        cards = []
        for code, meta in members:
            name = meta["name"] if isinstance(meta, dict) else meta
            w = float(meta["weight"]) if isinstance(meta, dict) else float(meta)
            if code in items:
                sc = float(items[code]); filled += 1
                cards.append(
                    f'<div class="icard"><div class="code">{code}</div><div class="nm">{esc(name)}</div>'
                    f'<div class="w">权重 {w:g}%</div><div class="sc">{sc:.1f}</div>'
                    f'<span class="ibar"><i style="width:{sc / 5 * 100:.0f}%"></i></span></div>')
            else:
                cards.append(
                    f'<div class="icard todo"><div class="code">{code}</div><div class="nm">{esc(name)}</div>'
                    f'<div class="w">权重 {w:g}%</div><div class="sc">待补△</div></div>')
        parts.append(f'<h3 class="dimh">{d} · {DIM_NAMES[d]}（维度权重 {dw}%）</h3>'
                     f'<div class="icards">{"".join(cards)}</div>')
    n_total = len(weights["items"])
    if filled == 0:
        tip = ('<span class="todo-tag">⏳ 逐项分待证据补齐——三路搜索员按 <code>scoring/inputs/cars.example.yaml</code> '
               '格式回填后，本卡自动点亮</span>')
    elif filled < n_total:
        tip = f'<span class="todo-tag">△ 已有 {filled}/{n_total} 项逐项分，其余待证据补齐</span>'
    else:
        tip = f'<span class="todo-tag" style="background:#f0fdf4;border-color:#bbf7d0;color:#059669">✅ {n_total} 项逐项分齐全（证据底稿同源）</span>'
    return f"<div>{tip}{''.join(parts)}</div>"


def evidence_html(series_slug: str, depth: int, ev_lines=None) -> str:
    lis = [
        "<li><code>git tag v3.5 / Release 资产</code>　v3.5 定版报告原件（口径沿革存档）</li>",
        "<li><code>scoring/verification/v3.5-inputs.yaml</code>　总榜 50 款复算输入（本页分数同源）</li>",
        "<li><code>scoring/inputs/site-batch-inputs.yaml</code>　官网版本库打分输入（逐项分＋证据级＋P0＋时间戳）</li>",
        f"<li><code>scoring/config/weights/{MODEL_VERSION}.yaml</code>　7 维 30 项逐项权重表（权重沿用 v3.7：主观 70% × CRITIC 客观 30% 逐项混合；{MODEL_VERSION} 锚点 0.30）</li>",
        "<li><code>scoring/config/display-rules.yaml</code>　星级阈值 / 价位段缓冲 / 锚点复核唯一真源（随版本记录）</li>",
        "<li><code>docs/model-spec.md</code>　模型规格 / 打分锚点 / 价格口径</li>",
        "<li><code>scoring/config/k-rules.yaml</code>　K 系数条款（可申诉可解除）</li>",
    ]
    if series_slug in LINE_A_SERIES:
        lis.append(f"<li><code>{esc(LINE_A_FILE)}</code></li>")
    if series_slug in LINE_B_SERIES:
        lis.append(f"<li><code>{esc(LINE_B_FILE)}</code></li>")
    if series_slug in LINE_C_SERIES:
        lis.append(f"<li><code>{esc(LINE_C_FILE)}</code></li>")
    for p in EVIDENCE_SERIES.get(series_slug, []):
        lis.append(f"<li><code>{esc(p)}</code>　车系级证据底稿</li>")
    for p in (ev_lines or []):
        lis.append(f"<li>{esc(p)}　版本级检索来源（带时间戳）</li>")
    return ('<ul class="evlist">' + "".join(lis) + "</ul>"
            f'<p class="lead" style="margin-top:8px">路径均为仓库内相对路径，可于 '
            f'<a href="{REPO_URL}" target="_blank" rel="noopener">GitHub 仓库</a> 逐份核对。</p>')


# ─────────────────────────────────── 页面生成 ───────────────────────────────────
def render_trim_page(ctx: dict) -> str:
    """车型详情页：七维分 + 当量/密度/R + 30 项参数卡 + 备注分段 + K 卡 + 复算对齐 + 证据引用。"""
    t = ctx
    depth = 2
    name = t["display"]
    series_slug = t["series"]
    series_name, brand = SERIES[series_slug]
    if t.get("reference_area"):
        rank_badge = "A00 参考区（不进榜、不占推荐席）"
    elif t["rank"]:
        rank_badge = f'定版总榜第 {t["rank"]} 名'
    elif str(t.get("gate") or "").startswith("❌"):
        # 门槛硬判优先：定版门槛外参考行（银河E8龙腾/海豚420活力/星愿410中配等 rank=None 行）
        # 与分线 ❌ 行统一按「门槛外参考行」标注，不再误挂「新增版本」徽标；新增标识由 🆕 前缀保留
        rank_badge = "门槛外参考行（❌ 不计推荐席）"
    elif t.get("is_new_trim"):
        rank_badge = '官网版本库新增版本（不占定版推荐席名次，全量重排待下一版定版）'
    else:
        rank_badge = "门槛外参考行（❌ 不计推荐席）"
    newtag = "🆕 " if t.get("is_new_trim") else ""
    dens_w = min(100.0, t["density"] / 0.489 * 100)

    # 信息披露度（v3.6，scoring-rules §3.2）：披露义务 8 项沉默计数三档
    _DISC_COLOR = {"全披露": "#059669", "部分披露": "#d97706", "未披露": "#dc2626"}
    disc = t.get("disclosure")
    if disc:
        _c = _DISC_COLOR[disc["label"]]
        disc_label_html = f'<span style="color:{_c};font-weight:800">{esc(disc["label"])}（{disc["disclosed"]}/{disc["total"]}）</span>'
        disc_detail = ("披露义务 8 项（S2/C1/C2/C3/C6/T1/D3/A2）沉默 " + str(len(disc["silent"])) + " 项"
                       + (f'：{esc("、".join(disc["silent"]))}' if disc["silent"] else "")
                       + "（口径见 scoring-rules §3.2）")
    else:
        disc_label_html = '<span style="color:var(--muted);font-weight:700">—</span>'
        disc_detail = "无逐项分底稿（dims 直录行），信息披露度待逐项证据底稿补齐"

    # K 系数卡（v3.8：条款来自 k-rules.yaml 登记，展示条款号×factor）
    k = float(t["k"])
    k_clause_codes = list(t.get("k_clauses") or [])
    clause_pills = []
    for code in k_clause_codes:
        cl = t["clauses"].get(code, {})
        factor = cl.get("factor")
        clause_pills.append(
            f'<span class="pill">K 条款 {code} · {esc(cl.get("name", ""))}'
            + (f" ×{float(factor):g}" if factor is not None else "") + "</span>")
    if t.get("k3_clause") and abs(float(t.get("k3", 0.0) or 0.0)) > 1e-12:
        clause_pills.append(
            f'<span class="pill">K3 条款 {esc(t["k3_clause"])} · 当量扣减 {float(t["k3"]):+g}</span>')
    kcode = ",".join(k_clause_codes) or find_k_code(t["note"]) or find_k_code(t.get("note_raw", ""))
    if clause_pills:
        kline = ("".join(clause_pills)
                 + f'<span class="lead" style="display:block;margin-top:6px">触发/解除条款见 <code>scoring/config/k-rules.yaml</code>；'
                   f'K 总按已登记条款乘积计算并设落地下限 0.80（未达下限显式 soft-veto 告警）。</span>')
        if t.get("k_soft_veto"):
            kline += ('<span class="lead" style="display:block;margin-top:6px;color:#b45309">'
                      f'⚠️ soft-veto：条款乘积 K={float(t.get("k_raw", k)):.4f} 低于 0.80，已落地下限并转人工复核。</span>')
    elif abs(k - 1.0) > 1e-9:
        kline = (f'<span class="pill">K 总 ×{k:.4f}（条款明细见 <code>scoring/config/k-rules.yaml</code>）</span>')
    else:
        kline = '<span class="pill">K 总 = 1.000（无修正）</span>'

    # 价格口径展示（v3.8：P0 官方指导价；限时/权益价降为展示列）
    _BASIS_LABEL = {
        "guide": "官方指导价",
        "guide_range_low": "官方指导价区间下限",
        "preorder": "预售权益价（正式指导价待官宣）",
        "promo_pending_guide": "限时价（官方指导价待补）",
    }
    basis_label = _BASIS_LABEL.get(t.get("p0_basis", "guide"), t.get("p0_basis", "guide"))
    if t.get("promo_price") is not None:
        promo_txt = f"{f2(t['promo_price'])} 万"
        if t.get("promo_until"):
            promo_txt += f"（至 {t['promo_until']}" + ("，已过期" if t.get("promo_expired") else "") + "）"
        else:
            promo_txt += "（期限待核）"
    else:
        promo_txt = "—"

    # 备注分段
    seg_html = ""
    pro, con = split_note(t["note"])
    if pro is not None:
        seg_html = (f'<div class="seg2">'
                    f'<div class="seg pro"><b class="ttl">▲ 备注前段（报告「优」段）</b>{esc(pro)}</div>'
                    f'<div class="seg con"><b class="ttl">▼ 备注后段（报告「劣」段）</b>{esc(con)}</div></div>')

    # 复算对齐表
    exp = t.get("expected") or {}
    has_calib = bool(t.get("ann")) and "v3.5" in str(t.get("ann", ""))
    align_rows = []
    for label, key, calc, tol in (("当量", "equivalent", t["equivalent"], 0.01),
                                  ("修正密度", "density", t["density"], 0.001),
                                  ("R 指数", "r", t["r"], 0.01)):
        ev = exp.get(key)
        if ev is None:
            align_rows.append(f"<tr><td>{label}</td><td>{f3(calc) if key != 'r' else f2(calc)}</td><td>—</td><td>—</td></tr>")
        else:
            dev = abs(calc - float(ev))
            if dev <= tol:
                ok = "✅"
            elif has_calib:
                ok = '⚠️ <small>口径修正已并入现行复算口径（非计算错误，见上方口径警示）</small>'
            else:
                ok = "❌"
            align_rows.append(f"<tr><td>{label}</td><td>{f3(calc) if key != 'r' else f2(calc)}</td>"
                              f"<td>{f3(float(ev)) if key != 'r' else f2(float(ev))}</td>"
                              f"<td>{dev:.4f} {ok}</td></tr>")

    # 口径警示与冲突标注（conf/ann，来自搜索员交叉核验）
    warn_html = ""
    if t.get("conf") or t.get("ann"):
        items_w = "".join(f"<li>⚠️ {esc(c)}</li>" for c in (t.get("conf") or []))
        ann_html = (f'<blockquote style="border-left-color:#d97706;background:#fffbeb">{esc(t["ann"])}</blockquote>'
                    if t.get("ann") else "")
        warn_html = (f'<div class="card" style="border-color:#fcd34d;background:#fffdf5">'
                     f'<h2 style="border-left-color:#d97706"><span class="no" style="color:#d97706">CALIBRATION ⚠</span>'
                     f'口径警示 · 冲突项取径与待核标注（均标△，不静默改口径）</h2>'
                     f'{ann_html}<ul style="margin:6px 0 0 20px;font-size:13px;color:#78350f">{items_w}</ul>'
                     f'<p class="lead" style="margin-top:8px">冲突项按证据等级取口径：官方/多源一致（A）＞单源（B）＞推定（△）；'
                     f'正式重估口径以现行 {MODEL_VERSION} 口径重算为准（权重沿用 v3.7 70/30 混合，公式链沿用定版）。</p></div>')

    new_line = f'<span>🆕 {esc(t["line"])}新增版本</span>' if (t.get("is_new_trim") and t.get("line")) else ""

    body = f"""
<div class="wrap">
  <div class="crumbs"><a href="{rel(depth, '')}">首页</a> › <a href="{rel(depth, 'series/')}">车系目录</a> ›
    <a href="{rel(depth, 'series/' + series_slug + '/')}">{esc(series_name)}</a> › <b>{esc(name)}</b></div>

  <div class="hero" style="margin-top:12px;padding:26px 30px 22px">
    <div class="kicker">TRIM DETAIL · {MODEL_VERSION_TAG}</div>
    <h1>{newtag}{esc(name)}</h1>
    <div class="sub">{rank_badge}｜{esc(brand)} · <a href="{rel(depth, 'series/' + series_slug + '/')}" style="color:#bfdbfe">{esc(series_name)} 车系</a></div>
    <div class="meta">
      <span>{energy_chip(t['energy'])}</span><span>档位 {esc(t['price_band'])}</span>
      <span>{star_span(t['r'], t.get('stars'), t.get('tier'), t.get('pct'))}</span><span>{t['price_band']} 段 · {'不参与百分位（❌ 门槛外）' if t.get('pct') is None else f"超过同价位 {t['pct']}%"}</span>
      <span>门槛 {gate_badge(t['gate'])}</span><span>P0 {esc(basis_label)}口径</span>
      <span>分数由 score.py 公式链复算</span>{new_line}
    </div>
  </div>

  <div class="card">
    <h2><span class="no">SCORECARD</span>核心分数 · 当量 → 密度 → R</h2>
    <div class="statgrid">
      <div class="stat"><div class="t">P0 {esc(basis_label)}</div><div class="v">{f2(t['p0'])} 万</div><div class="d">{esc(t['price'] or "")}</div></div>
      <div class="stat"><div class="t">限时/权益价（展示列）</div><div class="v" style="font-size:15px">{esc(promo_txt)}</div><div class="d">不计入密度分母；结构化 promo_price / promo_until</div></div>
      <div class="stat"><div class="t">K 系数总乘</div><div class="v">×{k:.3f}</div><div class="d">{esc(kcode) or "无修正"}（条款乘积，下限 0.80）</div></div>
      <div class="stat"><div class="t">配置当量（Σ维×权）</div><div class="v">{f3(t['equivalent'])}</div><div class="d">0–5 分制加权</div></div>
      <div class="stat"><div class="t">修正后密度</div><div class="v">{f3(t['density'])}</div><div class="d">当量÷P0×K（每万元当量）</div>
        <span class="mini"><i style="width:{dens_w:.1f}%"></i></span></div>
      <div class="stat"><div class="t">R 指数（÷{t['weights']['anchor']:.2f} 锚）</div><div class="v {r_class(t['r'])}">{f2(t['r'])}</div><div class="d">绝对水平参考列（全库横比，不参与星级）</div></div>
      <div class="stat"><div class="t">星级 / 档位词</div><div class="v {r_class(t['r'])}" style="font-size:15px">{t['stars']} {t['tier']}</div><div class="d">同价位百分位 5 星制映射（{esc(t.get('star_rule_version', STAR_RULE_VERSION))}，阈值唯一真源 display-rules.yaml）</div></div>
      <div class="stat"><div class="t">同价位百分位</div><div class="v">{'—' if t.get('pct') is None else str(t['pct']) + '%'}</div><div class="d">{'❌ 门槛外不参与百分位与星级（计算池与展示池分离）' if t.get('pct') is None else f"超过{t['price_band']}段 {t['band_n']} 款中的 {t['pct']}%（按 R，星级映射源）"}</div></div>
      <div class="stat"><div class="t">信息披露度</div><div class="v">{disc_label_html}</div><div class="d">{disc_detail}</div></div>
    </div>
    <p class="lead">门槛 {gate_badge(t['gate'])}：✅ 达标（高速 ACC＋并线辅助标配）／⚠️ 半达标（一项未证实，核实前不进前排推荐席）／❌ 不达标（不计推荐席，仅参考行）。</p>
    {kline}
  </div>

  <div class="card">
    <h2><span class="no">SEVEN DIMENSIONS</span>七维分 · S/D/A/C/T/P/F</h2>
    <p class="lead">维度分＝Σ(项分×项权重)÷维度权重（归一化 0–5）；权重 {dim_weight_summary(t['weights'])}＝100%（v3.7 混合定案，{MODEL_VERSION} 沿用）。</p>
    {dim_bars_html(t['dims'], t['weights'])}
  </div>

  <div class="card">
    <h2><span class="no">ITEM BREAKDOWN</span>全项参数卡 · 逐项打分明细</h2>
    <p class="lead">逐项分 0–5（锚点见 docs/model-spec.md）；推定项标 △，缺证据不赋分。</p>
    {items_section_html(t['weights'], t.get('items') or {}, depth)}
  </div>

  {warn_html}

  <div class="card">
    <h2><span class="no">VERDICT NOTES</span>优缺点备注 · 定版报告与分线证据口径</h2>
    <blockquote>{esc(t['note'])}</blockquote>
    {f'<blockquote style="border-left-color:#10b981;background:#f0fdf4"><b style="color:#059669">版本专属亮点：</b>{esc(t["trim_note"])}</blockquote>' if t.get("trim_note") else ''}
    {seg_html}
    <p class="lead" style="margin-top:8px">分段沿用报告「一句备注（优｜劣）」列口径机械拆分，未做语义改写；完整口径警示见报告折叠区。</p>
  </div>

  <details>
    <summary>复算对齐（本页分数与报告值逐项核对）</summary>
    <div class="inner">
      <p>公式链：<code>当量＝Σ(七维分×权重)</code> → <code>密度＝当量÷P0×K</code> → <code>R＝密度÷{t['weights']['anchor']:.2f}</code>；价位段口径 {esc(t.get('band_rule_version', BAND_RULE_VERSION))}（临界带缓冲 0.15 万）；输入底稿 <code>scoring/inputs/site-batch-inputs.yaml</code>（定版 50 款与 <code>scoring/verification/v3.5-inputs.yaml</code> 同源对齐）。</p>
      <table><tr><th>指标</th><th>复算值</th><th>报告值</th><th>偏差（容差内对齐）</th></tr>{''.join(align_rows)}</table>
    </div>
  </details>

  <div class="card">
    <h2><span class="no">EVIDENCE</span>证据引用 · 可查可申诉</h2>
    {evidence_html(series_slug, depth, t.get("ev_lines"))}
  </div>

  <div class="card" style="background:#fbfdff">
    <b>同车系其他版本：</b>
    <div class="segrid2">{''.join(f'<a href="{rel(depth, "trim/" + s + "/")}">{esc(n)}</a>' for s, n in t['siblings'] if s != t['slug']) or '<span class="lead">本车系暂无其他已打分版本</span>'}</div>
  </div>
</div>"""
    return page_shell(f"{name} · 密度选车 {MODEL_VERSION}", depth, body)


def render_pending_page(ctx: dict) -> str:
    """待补版本占位页：预留 URL 与骨架，数据到位后由 sitegen 重生成。"""
    t = ctx
    depth = 2
    series_name, brand = SERIES[t["series"]]
    body = f"""
<div class="wrap">
  <div class="crumbs"><a href="{rel(depth, '')}">首页</a> › <a href="{rel(depth, 'series/')}">车系目录</a> ›
    <a href="{rel(depth, 'series/' + t['series'] + '/')}">{esc(series_name)}</a> › <b>{esc(t['name'])}</b></div>
  <div class="hero" style="margin-top:12px;padding:26px 30px 22px">
    <div class="kicker">TRIM PLACEHOLDER · PENDING · {MODEL_VERSION_TAG}</div>
    <h1>⏳ {esc(t['name'])}</h1>
    <div class="sub">{esc(brand)} · <a href="{rel(depth, 'series/' + t['series'] + '/')}" style="color:#bfdbfe">{esc(series_name)} 车系</a> · 版本页占位（数据收集中）</div>
    <div class="meta"><span>{energy_chip(t.get('energy', '纯电'))}</span><span>⏳ 未打分</span><span>URL 已预留：/trim/{t['slug']}/</span></div>
  </div>
  <div class="card">
    <h2><span class="no">PENDING</span>该版本尚未入池打分</h2>
    <div class="pendingbox">
      <h4>待补信息（三路搜索员收集后自动生成本页完整参数卡与评分）</h4>
      <ul>
        <li>{esc(t.get('note', '官方指导价 / 在售状态'))}</li>
        <li>30 项逐项分（格式见 <code>scoring/inputs/cars.example.yaml</code>）＋ A 级证据底稿</li>
        <li>硬门槛核实（高速 ACC＋并线辅助是否标配）</li>
      </ul>
      <p class="src">线索来源：<code>{esc(t.get('source', ''))}</code></p>
    </div>
    <p class="lead" style="margin-top:10px">登记于 <code>scoring/inputs/site-trims-pending.yaml</code>；补齐后把该条目迁入打分输入 YAML 并重跑 <code>python scoring/generator/sitegen.py</code>。</p>
  </div>
</div>"""
    return page_shell(f"{t['name']}（待补）· 密度选车 {MODEL_VERSION}", depth, body)


def render_series_page(ctx: dict) -> str:
    """车系详情页：概览 + 该系全部版本列表与分数 + 待补占位 + 同品牌车系。"""
    s = ctx
    depth = 2
    name, brand = SERIES[s["slug"]]
    best = pick_series_best(s["trims"])
    gates = {"✅": 0, "⚠️": 0, "❌": 0}
    for t in s["trims"]:
        g = (t["gate"] or "").strip()
        for k in gates:
            if g.startswith(k):
                gates[k] += 1
    band_str = " / ".join(s["bands"]) if s["bands"] else "—"
    gate_txt = f'{gates["✅"]}✅ / {gates["⚠️"]}⚠️ / {gates["❌"]}❌'

    rows = []
    for t in s["trims"]:
        row_cls = ' class="refrow"' if (t["ref"] or t.get("reference_area")) else (' class="newrow"' if t.get("is_new_trim") else "")
        rank_cell = t["rank"] or ("参" if t.get("reference_area") else ("＋" if t.get("is_new_trim") else "参"))
        rows.append(
            f'<tr{row_cls}><td class="ctr rank">{rank_cell}</td>'
            f'<td class="carmodel"><b><a href="{rel(depth, "trim/" + t["slug"] + "/")}">{esc(t["display"])}</a></b>'
            f'<br><span class="price">{esc(t.get("price_display") or (t["price"] or f2(t["p0"]) + "万"))}</span></td>'
            f'<td class="num">{f2(t["dims"]["S"])}</td><td class="num">{f2(t["dims"]["D"])}</td>'
            f'<td class="num">{f2(t["dims"]["A"])}</td><td class="num">{f2(t["dims"]["C"])}</td>'
            f'<td class="num">{f2(t["dims"]["T"])}</td><td class="num">{f2(t["dims"]["P"])}</td>'
            f'<td class="num">{f2(t["dims"]["F"])}</td>'
            f'<td class="num">{f3(t["equivalent"])}</td><td class="num"><b>{f3(t["density"])}</b></td>'
            f'<td class="num">{star_span(t["r"], t.get("stars"), t.get("tier"), t.get("pct"))}<br><small style="color:var(--muted)">R {f2(t["r"])}</small></td>'
            f'<td class="ctr">{gate_badge(t["gate"])}</td>'
            f'<td class="note">{esc(t["note"])}</td></tr>')

    pending_html = ""
    if s["pending"]:
        items = "".join(
            f'<li>⏳ <a href="{rel(depth, "trim/" + p["slug"] + "/")}">{esc(p["name"])}</a>'
            f'<span class="src">　{esc(p.get("note", ""))}（来源：<code>{esc(p.get("source", ""))}</code>）</span></li>'
            for p in s["pending"])
        pending_html = (f'<div class="pendingbox"><h4>⏳ 其余在售版本 · 数据收集中（已预留版本页占位）</h4>'
                        f'<ul>{items}</ul>'
                        f'<p class="src">三路搜索员补齐后迁入打分输入 YAML，重跑 <code>scoring/generator/sitegen.py</code> 自动转正。</p></div>')

    sibling_brands = "".join(
        f'<a href="{rel(depth, "series/" + slug + "/")}">{esc(SERIES[slug][0])}</a>'
        for slug in s["brand_siblings"])

    body = f"""
<div class="wrap">
  <div class="crumbs"><a href="{rel(depth, '')}">首页</a> › <a href="{rel(depth, 'series/')}">车系目录</a> › <b>{esc(name)}</b></div>
  <div class="hero" style="margin-top:12px;padding:26px 30px 22px">
    <div class="kicker">SERIES · {MODEL_VERSION_TAG}</div>
    <h1>{esc(name)}</h1>
    <div class="sub">{esc(brand)} 车系 · 已入池 {len(s['trims'])} 款在打分版本（{MODEL_VERSION} 现行口径）</div>
    <div class="meta"><span>{energy_chip(s['energy'])}</span><span>档位 {esc(band_str)}</span>
      <span>门槛 {gate_txt}</span><span>{f"车系密度王 {esc(best['display'])} {f3(best['density'])}" if best else "A00 参考区（不进榜）"}</span></div>
  </div>

  <div class="card">
    <h2><span class="no">TRIMS · 全版本</span>该系全部已打分版本 · 分数列表</h2>
    <p class="lead">点击车款名进入版本详情页（七维分 + 全项参数卡 + 备注与证据）；「参」＝门槛外或 A00 参考区参考行（❌/参考区不占推荐席位次、不进分榜）；「＋」＝分线检索新增在售版本（官网版本库，全量重排待下一版定版）。</p>
    <div class="tbl-wrap" style="max-height:none">
      <table class="rank">
        <tr><th>#</th><th class="lft">车款 / 版本 / P0</th>{dim_header_cells(s["weights"])}
            <th>当量</th><th>密度</th><th>R</th><th>门槛</th><th class="lft">一句备注（优｜劣）</th></tr>
        {''.join(rows)}
      </table>
    </div>
    {pending_html}
  </div>

  <div class="card">
    <h2><span class="no">SERIES OVERVIEW</span>车系概览</h2>
    <div class="statgrid">
      <div class="stat"><div class="t">已打分版本</div><div class="v">{len(s['trims'])} 款</div><div class="d">＋{len(s['pending'])} 款待补占位</div></div>
      <div class="stat"><div class="t">车系密度王</div><div class="v">{f3(best['density']) if best else "—"}</div><div class="d">{f"{esc(best['display'])} · R {f2(best['r'])}" if best else "A00 参考区（不进榜、不占推荐席）"}</div></div>
      <div class="stat"><div class="t">门槛构成</div><div class="v">{gate_txt}</div><div class="d">硬门槛：高速 ACC＋并线辅助</div></div>
      <div class="stat"><div class="t">能量形式</div><div class="v">{esc(s['energy'])}</div><div class="d">{esc(band_str)}</div></div>
    </div>
    {'<h3 class="dimh">同品牌其他车系</h3><div class="segrid2">' + sibling_brands + '</div>' if sibling_brands else ''}
  </div>
</div>"""
    return page_shell(f"{name} 车系 · 密度选车 {MODEL_VERSION}", depth, body)


def render_series_index(ctx: dict) -> str:
    depth = 1
    secs = []
    for brand in BRAND_ORDER:
        slugs = ctx["by_brand"].get(brand, [])
        if not slugs:
            continue
        cards = []
        for slug in slugs:
            info = ctx["series_info"][slug]
            pending_n = len(ctx["pending_by_series"].get(slug, []))
            pend = f"＋{pending_n} 待补" if pending_n else ""
            best_txt = (f'密度王 {f3(info["best"]["density"])} · R {f2(info["best"]["r"])}'
                        if info.get("best") else "A00 参考区（不进榜）")
            cards.append(f'<a class="secard" href="{"../" * depth}series/{slug}/">'
                         f'<div class="nm">{esc(SERIES[slug][0])}{" ⏳" if pending_n else ""}</div>'
                         f'<div class="ct">{info["n"]} 款已打分{pend}｜{best_txt}</div></a>')
        secs.append(f'<div class="brandsec"><h3>{esc(brand)}</h3><div class="segrid">{"".join(cards)}</div></div>')
    # A00 小车参考区（C线底账：不占榜位、不评分，仅版本/价格/状态底账）
    ref = ctx.get("reference_area") or []
    ref_html = ""
    if ref:
        ref_cards = "".join(
            f'<div style="border:1px solid var(--line);border-radius:10px;padding:12px 14px;background:#fbfdff">'
            f'<b style="color:var(--navy2);font-size:14px">{esc(r["name"])}</b>'
            f'<span style="font-size:11.5px;color:var(--muted)">　{esc(r.get("brand", ""))}｜{esc(r.get("sales", ""))}</span>'
            f'<ul style="margin:6px 0 4px 16px;font-size:12.5px">'
            f'{"".join(f"<li>{esc(v)}</li>" for v in r.get("versions", []))}</ul>'
            f'<div style="font-size:12px;color:var(--ink)">{esc(r.get("points", ""))}</div>'
            f'<div style="font-size:11.5px;color:var(--muted);margin-top:4px">来源：{esc(r.get("source", ""))}</div></div>'
            for r in ref)
        ref_html = (f'<div class="card" style="border-color:#fde68a;background:#fffdf5">'
                    f'<h2 style="border-left-color:#d97706"><span class="no" style="color:#d97706">REFERENCE · A00 小车参考区</span>'
                    f'10万以下微型代步 · {len(ref)} 车系（版本/价格/状态底账）</h2>'
                    f'<p class="lead">A00/A0 参考区<b>不占榜位、不评分</b>，仅登记全在售版本与价格底账（C线第3批口径，密度模型不对该档赋分比价）。</p>'
                    f'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(430px,1fr));gap:12px">{ref_cards}</div></div>')
    body = f"""
<div class="wrap">
  <div class="crumbs"><a href="{rel(depth, '')}">首页</a> › <b>车系目录</b></div>
  <div class="hero" style="margin-top:12px;padding:26px 30px 22px">
    <div class="kicker">SERIES INDEX · {MODEL_VERSION_TAG}</div>
    <h1>全部车系目录 · {len(ctx['series_info'])} 车系 / {ctx['n_trims']} 款版本</h1>
    <div class="sub">按品牌分组；点入车系查看「该系全部版本列表与分数」，再点入版本查看 30 项参数卡与七维分详情。</div>
    <div class="meta"><span>现行 {MODEL_VERSION} · 权重沿用 v3.7 主客观 70/30 混合</span><span>覆盖纯电 / 插混 / 增程</span><span>数据时点 {DATA_POINT}</span></div>
  </div>
  <div class="card">{''.join(secs)}</div>
  {ref_html}
</div>"""
    return page_shell(f"车系目录 · 配置密度模型（{MODEL_VERSION}）", depth, body)


def render_home(ctx: dict) -> str:
    depth = 0
    w = ctx["weights"]
    weight_cells = "".join(
        f'<td class="num"><b>{fmt_weight(w["dims"][d])}%</b><br><small style="color:var(--muted)">{DIM_NAMES[d]}</small></td>'
        for d in DIM_ORDER)
    dim_headers = dim_header_cells(w)

    hl = derive_home_highlights(ctx["trims"], ctx.get("band_info") or {})
    assert hl["overall"] is not None and rank_eligible(hl["overall"])

    def _stat(title: str, value: str, detail: str) -> str:
        return (f'<div class="stat"><div class="t">{esc(title)}</div>'
                f'<div class="v">{esc(value)}</div><div class="d">{esc(detail)}</div></div>')

    def _pct_stars(t: dict) -> str:
        pct = "—" if t.get("pct") is None else f"{t['pct']}%"
        return f"超同价位 {pct} · {t.get('stars', '—')}"

    overall = hl["overall"]
    band15 = hl["band_15"]
    band20 = hl["band_20"]
    phev = hl["phev"]
    highlight_cards = [
        _stat("全场密度王", overall["display"],
              f"{f3(overall['density'])} 当量/万 · P0 {f2(overall['p0'])}万 · R{f2(overall['r'])} · {_pct_stars(overall)}"),
    ]
    if band15 is not None:
        highlight_cards.append(_stat("10-15万段王", band15["display"],
                                     f"R{f2(band15['r'])} · {_pct_stars(band15)}"))
    if phev is not None:
        highlight_cards.append(_stat("插混最高密度", phev["display"],
                                     f"{f3(phev['density'])} 当量/万 · P0 {f2(phev['p0'])}万 · R{f2(phev['r'])} · {_pct_stars(phev)}"))
    if band20 is not None:
        highlight_cards.append(_stat("20万+段王", band20["display"],
                                     f"R{f2(band20['r'])} · {_pct_stars(band20)}"))
    band_counts = " / ".join(
        f"{b} {ctx['band_info'][b]['n']} 款" for b in PRICE_BANDS if b in ctx.get("band_info", {}))
    highlight_cards.append(_stat("四段价位分榜", "每段 Top10",
                                 f"有效进榜 {sum(1 for t in ctx['trims'] if rank_eligible(t))} 款 · {band_counts}"))
    highlight_cards.append(_stat(f"星级五档（同价位百分位 · {STAR_RULE_VERSION}）", "≥90% ★★★★★超值",
                                 "≥75%优秀 / ≥50%良好 / ≥25%偏低 / <25%落后（R 为绝对参考列）"))
    highlights_html = "".join(highlight_cards)

    rows = []
    new_rows = []
    for t in ctx["trims"]:
        if t.get("is_new_trim"):
            row_cls = ' class="refrow"' if t.get("reference_area") else ""
            ref_tag = ' <span class="pill">A00 参考区</span>' if t.get("reference_area") else ""
            new_rows.append(
                f'<tr{row_cls}><td class="carmodel"><b><a href="trim/{t["slug"]}/">{esc(t["display"])}</a></b>{ref_tag}'
                f'<br><span class="price">{esc(t.get("price_display") or (t["price"] or f2(t["p0"]) + "万"))}</span></td>'
                f'<td class="num">{f2(t["dims"]["S"])}</td><td class="num">{f2(t["dims"]["D"])}</td>'
                f'<td class="num">{f2(t["dims"]["A"])}</td><td class="num">{f2(t["dims"]["C"])}</td>'
                f'<td class="num">{f2(t["dims"]["T"])}</td><td class="num">{f2(t["dims"]["P"])}</td>'
                f'<td class="num">{f2(t["dims"]["F"])}</td>'
                f'<td class="num">{f3(t["equivalent"])}</td>'
                f'<td class="num"><b>{f3(t["density"])}</b><span class="mini"><i style="width:{min(100.0, t["density"] / 0.489 * 100):.1f}%"></i></span></td>'
                f'<td class="num">{star_span(t["r"], t.get("stars"), t.get("tier"), t.get("pct"))}<br><small style="color:var(--muted)">R {f2(t["r"])}</small></td>'
                f'<td class="ctr">{gate_badge(t["gate"])}</td><td class="ctr"><span class="band">{esc(t["band"] or "—")}</span></td>'
                f'<td class="note">{esc(t["note"])}</td></tr>')
            continue
        row_cls = ' class="refrow"' if t["ref"] else ""
        dens_w = min(100.0, t["density"] / 0.489 * 100)
        newtag = "🆕 " if t["is_new"] else ""
        rows.append(
            f'<tr{row_cls}><td class="ctr rank">{t["rank"] or "参"}</td>'
            f'<td class="carmodel">{newtag}<b><a href="{rel(depth, "trim/" + t["slug"] + "/")}">{esc(t["display"])}</a></b>'
            f'<br><span class="price">{esc(t.get("price_display") or (t["price"] or f2(t["p0"]) + "万"))}</span></td>'
            f'<td class="num">{f2(t["dims"]["S"])}</td><td class="num">{f2(t["dims"]["D"])}</td>'
            f'<td class="num">{f2(t["dims"]["A"])}</td><td class="num">{f2(t["dims"]["C"])}</td>'
            f'<td class="num">{f2(t["dims"]["T"])}</td><td class="num">{f2(t["dims"]["P"])}</td>'
            f'<td class="num">{f2(t["dims"]["F"])}</td>'
            f'<td class="num">{f3(t["equivalent"])}</td>'
            f'<td class="num"><b>{f3(t["density"])}</b><span class="mini"><i style="width:{dens_w:.1f}%"></i></span></td>'
            f'<td class="num">{star_span(t["r"], t.get("stars"), t.get("tier"), t.get("pct"))}<br><small style="color:var(--muted)">R {f2(t["r"])}</small></td>'
            f'<td class="ctr">{gate_badge(t["gate"])}</td><td class="ctr"><span class="band">{esc(t["band"] or "—")}</span></td>'
            f'<td class="note">{esc(t["note"])}</td></tr>')

    brand_secs = []
    for brand in BRAND_ORDER:
        slugs = ctx["by_brand"].get(brand, [])
        if not slugs:
            continue
        chips = "".join(f'<a href="{"series/" + slug + "/"}" style="display:inline-block;margin:3px 6px 3px 0;padding:4px 12px;border:1px solid var(--line);border-radius:999px;font-size:12.5px;font-weight:700;color:var(--navy2);text-decoration:none;background:#fbfdff">{esc(SERIES[slug][0])}</a>'
                        for slug in slugs)
        brand_secs.append(f'<div style="margin:8px 0"><b style="color:var(--navy2);font-size:13px">{esc(brand)}</b>　{chips}</div>')

    body = f"""
<div class="wrap">
  <div class="hero" style="margin-top:12px">
    <div class="kicker">CONFIG DENSITY MODEL · OFFICIAL SITE · {MODEL_VERSION_TAG}</div>
    <h1>密度选车 DensityPick · 一把尺子横评在售车</h1>
    <div class="sub">每万元官方指导价买到多少配置当量？我们把它算成 R 指数——口径完全公开、证据逐项可查、可申诉、任何人 30 秒可复算。
      现行 {MODEL_VERSION} 覆盖<b>懂车帝热销榜 TOP50 全量扩池（纯电＋插混＋增程）＋ 2026 新车补充批</b>，数据时点 {DATA_POINT}。</div>
    <div class="meta">
      <span>现行 {MODEL_VERSION}</span><span>{len(ctx['trims'])} 款 / {len(ctx['series_info'])} 车系</span>
      <span>同价位百分位星级 · 信息披露度 · 四段价位 Top10 分榜</span>
      <span>复算 0 失败</span><span>域名 {DOMAIN}</span>
    </div>
  </div>

  <div class="card">
    <h2><span class="no">WHAT IS THIS</span>这是什么 · 模型原理速览</h2>
    <pre>逐项打分(0-5锚点) → 维度分 → 配置当量 → ÷ 官方指导价 P0 → × K系数 → 修正后密度 → R指数(÷{ctx['weights']['anchor']:.2f}基准锚)</pre>
    <table class="rank" style="min-width:640px;max-width:760px">
      <tr><th class="lft">七维 30 项权重（{MODEL_VERSION}：沿用 v3.7 70/30 混合定案）</th>{weight_cells}</tr>
    </table>
    <ul style="margin:10px 0 0 20px;font-size:13.5px">
      <li><b>7 维 30 项权重体系</b>：安全 / 驾控底盘 / 智驾 / 三电 / 座舱 / 空间 / 舒适，权重源自消费者调研 × 权威评测体系 × 用户画像三源交叉；</li>
      <li><b>K 系数条款化修正</b>：宣传兑现、质量口碑、技术代差、持有结构四类折扣，每个折扣有条款号、可查询、可申诉、可解除；</li>
      <li><b>硬门槛前置过滤</b>：高速 ACC＋并线辅助为推荐席准入线，密度再高门槛不过不进榜；</li>
      <li><b>证据分级纪律</b>：官方实锤 &gt; 车主口碑 &gt; 推定（标 △），缺证据不赋分。</li>
    </ul>
    <blockquote><b>一句话结论：</b>低价位买密度（每万元含金量），高价位买体验（绝对配置当量）——扩池 50 款口径下继续成立。</blockquote>
  </div>

  <div class="card">
    <h2><span class="no">HIGHLIGHTS</span>{MODEL_VERSION} 现行口径速览</h2>
    <div class="statgrid">{highlights_html}</div>
  </div>

  <div class="card" style="border-color:#bbf7d0;background:#f0fdf4">
    <h2 style="border-left-color:#16a34a"><span class="no" style="color:#16a34a">VERIFICATION · 敏感性与外部效度自检</span>排名不是拍出来的（2026-12-11 验证层披露）</h2>
    <div class="statgrid">
      <div class="stat"><div class="t">权重 ±15% × 1000 次（v3.5 项级口径）</div><div class="v">Top10 稳定率 99.8%</div><div class="d">Top50 99.6% · 星级翻转率仅 2.71% · Top1 保持率 100%；仅覆盖 v3.5 项级，不覆盖维度层与 v3.7 混合层，不作为 v3.7/v3.8 加权层背书</div></div>
      <div class="stat"><div class="t">CRITIC 共线诊断</div><div class="v">「三重计分」仅在 A 维智驾成立</div><div class="d">A 维内均 ρ=+0.83；C/T 维接近全库基线（+0.11），CRITIC 客观权重给 C/A/T 分 45.3%＞现行 40%</div></div>
      <div class="stat"><div class="t">外部效度（销量 × 密度）</div><div class="v">Spearman ρ=+0.183</div><div class="d">31 车系 · 不显著；段内 −0.20~+0.30 弱正相关——密度分不是销量预测器，也未观察到背离</div></div>
    </div>
    <p class="lead">方法与全部数字（含诚实边界声明）见仓库 <a href="{REPO_URL}/blob/main/docs/sensitivity.md" target="_blank" rel="noopener">docs/sensitivity.md</a>（蒙特卡洛 ±15%×1000 次为 v3.5 主观权重项级口径，不覆盖维度权重层与 v3.7 混合层，不作为 v3.7/v3.8 加权层背书；v3.7 验证为 α 21 点扫描 + CRITIC 共线诊断，可复算、seed 固定）与 <a href="{REPO_URL}/blob/main/docs/validity.md" target="_blank" rel="noopener">docs/validity.md</a>（懂车帝 2026-10 销量 × 密度 Spearman 分层检验）；脚本落 <a href="{REPO_URL}/tree/main/scoring/verification" target="_blank" rel="noopener">scoring/verification/</a>，只诊断、不改打分公式链；v3.8 回归以全量冻结基线 v3.8-baseline-340.yaml 为准。</p>
  </div>

  <div class="card">
    <h2><span class="no">RANKING · 50</span>{MODEL_VERSION} 现行总榜 · 定版 50 席 · {len(rows)} 款（点车款名进版本详情页）</h2>
    <p class="lead">七维分（S安全/D驾控/A智驾/C三电/T座舱/P空间/F舒适）→ 当量 → ×K → 修正密度 → R指数。「参」＝门槛外参考行（❌），不占推荐席位次。</p>
    <div class="legend" style="display:flex;gap:14px;font-size:12px;color:var(--muted);margin:6px 0 10px;flex-wrap:wrap">
      <b>门槛：</b><span class="ok">✅</span>达标　<span class="warn">⚠️</span>半达标　<span class="no">❌</span>不达标
      <span>R分色（绝对水平参考列）：≥1.25高｜1.10~1.25偏高｜0.95~1.10正常｜0.80~0.95偏低｜&lt;0.80垫底；星级按同价位百分位另列</span>
    </div>
    <div class="tbl-wrap">
      <table class="rank">
        <tr><th>#</th><th class="lft">车款 / 版本 / P0价格</th>
          {dim_headers}
          <th>当量</th><th>修正密度</th><th>R</th><th>门槛</th><th>档位</th><th class="lft">一句备注（优｜劣）</th></tr>
        {''.join(rows)}
      </table>
    </div>
  </div>

  <div class="card" style="border-color:#bfdbfe;background:#fbfdff">
    <h2 style="border-left-color:#10b981"><span class="no" style="color:#059669">NEW TRIMS · 官网版本库</span>分线检索新增在售版本 · {len(new_rows)} 款（点车款名进版本详情页）</h2>
    <p class="lead">全库 {len(ctx['trims'])} 款在售版本中，定版推荐席 50 款之外的全部版本均在此列（分线检索灌入，分数由锚点规则逐项落分，K=1.0；证据级与冲突项标△见各版本页；全量重排待下一版定版）。标注「A00 参考区」的版本仅作底账展示，不进分榜/段王/首页亮点。</p>
    <div class="tbl-wrap">
      <table class="rank">
        <tr><th class="lft">车款 / 版本 / P0价格</th>
          {dim_headers}
          <th>当量</th><th>修正密度</th><th>R</th><th>门槛</th><th>档位</th><th class="lft">一句备注（优｜劣）</th></tr>
        {''.join(new_rows)}
      </table>
    </div>
  </div>

  <div class="card">
    <h2><span class="no">SERIES</span>车系目录 · 按品牌</h2>
    <p class="lead">进入车系页查看「该系全部版本列表与分数」；⏳ 表示该系尚有在售版本数据收集中（版本页已预留占位）。</p>
    {''.join(brand_secs)}
    <p style="margin-top:10px"><a href="series/" style="color:var(--blue);font-weight:700;font-size:13.5px">→ 查看完整车系目录（含各系密度王与待补统计）</a></p>
  </div>

  <div class="card" style="border-color:#bfdbfe;background:#fbfdff">
    <h2 style="border-left-color:#2563eb"><span class="no">PRICE BANDS</span>价位段分榜 · 每段 Top10</h2>
    <p class="lead">同价位才公平：按官方指导价分四段（10万以下 / 10-15万 / 15-20万 / 20万+；{MODEL_VERSION} 起临界带缓冲 0.15 万），每段在具备进榜资格的车型中（排除 ❌ 门槛外与 A00 参考区）按 R 指数取 Top10；每款展示星级＋档位词＋「超过同价位 XX%」——星级由同价位百分位映射（阈值唯一真源 display-rules.yaml；❌ 门槛外不参与百分位与星级）（≥90% ★★★★★超值 / ≥75% ★★★★优秀 / ≥50% ★★★良好 / ≥25% ★★偏低 / <25% ★落后），R 保留为绝对水平参考列（展示层派生，不改公式链）。</p>
    <div class="segrid" style="grid-template-columns:repeat(auto-fit,minmax(180px,1fr))">
      {''.join(f'<a class="secard" href="bands/{PRICE_BAND_SLUGS[b]}/"><div class="nm">{esc(b)}</div><div class="ct">{ctx["band_info"][b]["n"]} 款可进榜 · Top10</div></a>' for b in PRICE_BANDS if b in ctx.get("band_info", {}))}
    </div>
  </div>

  <div class="card">
    <h2><span class="no">PIPELINE</span>数据管线 · 可复算可扩展</h2>
    <p class="lead">本站全部页面由 <code>scoring/generator/sitegen.py</code> 从打分输入 YAML 自动生成；新增版本只需追加输入行，无需手写 HTML。</p>
    <pre># 复算 v3.5 定版总榜 50 款（历史口径用 --legacy-k）
python scoring/engine/score.py --input scoring/verification/v3.5-inputs.yaml --weights scoring/config/weights/v3.5.yaml --legacy-k --verify  # v3.5 定版 50 款历史复现
python scoring/engine/score.py --input scoring/inputs/site-batch-inputs.yaml --verify  # {MODEL_VERSION} 现行 340 款全量复算（冻结基线 scoring/verification/{MODEL_VERSION}-baseline-340.yaml）

# 重新生成官网（含批量多版本打分与占位页）
python scoring/generator/sitegen.py</pre>
    <ul style="margin:6px 0 0 20px;font-size:13.5px">
      <li>批量多版本：同一车系多版本在同一输入 YAML 内并行落分，自动归组到车系页；</li>
      <li>待补占位：<code>scoring/inputs/site-trims-pending.yaml</code> 登记在售未打分版本，自动生成 <code>/trim/&lt;slug&gt;/</code> 占位页；</li>
      <li>新增车系：在 <code>scoring/engine/series_registry.py</code> 的 SERIES 表登记 slug / 名称 / 品牌即可。</li>
    </ul>
  </div>
</div>"""
    return page_shell(f"密度选车 DensityPick · 配置密度模型官网（{MODEL_VERSION} 现行口径）", depth, body)


def render_bands_index(ctx: dict) -> str:
    """价位段分榜目录页：四个价位段入口卡片。"""
    depth = 1
    cards = []
    for band in PRICE_BANDS:
        info = ctx["band_info"].get(band)
        if not info:
            continue
        slug = PRICE_BAND_SLUGS[band]
        cards.append(f'<a class="secard" href="{"../" * depth}bands/{slug}/">'
                     f'<div class="nm">{esc(band)} 段 Top10</div>'
                     f'<div class="ct">{info["n"]} 款可进榜（同段共 {info.get("n_all", info["n"])} 款）｜段内密度王 {esc(info["best"]["display"])} · R {f2(info["best"]["r"])}</div></a>')
    body = f"""
<div class="wrap">
  <div class="crumbs"><a href="{rel(depth, '')}">首页</a> › <b>价位段分榜</b></div>
  <div class="hero" style="margin-top:12px;padding:26px 30px 22px">
    <div class="kicker">PRICE BAND LEADERBOARDS · {MODEL_VERSION_TAG}</div>
    <h1>价位段分榜 · 同价位才公平</h1>
    <div class="sub">按官方指导价 P0 划分四个价位段（10万以下 / 10-15万 / 15-20万 / 20万+），每段在具备进榜资格的车型中按 R 指数取 Top10
      （排除 ❌ 门槛外与 A00 参考区）；星级与档位词为展示层派生（阈值唯一真源 <code>scoring/config/display-rules.yaml</code>），不改公式链。</div>
    <div class="meta"><span>四段 Top10</span><span>{ctx['n_trims']} 款全池</span><span>现行 {MODEL_VERSION}</span><span>数据时点 {DATA_POINT}</span></div>
  </div>
  <div class="card"><div class="segrid">{''.join(cards)}</div></div>
</div>"""
    return page_shell(f"价位段分榜 · 配置密度模型（{MODEL_VERSION}）", depth, body)


def render_band_page(ctx: dict) -> str:
    """价位段分榜页：该段 Top10（按 R 指数降序）。"""
    b = ctx
    depth = 2
    rows = []
    for i, t in enumerate(b["top"], 1):
        rows.append(
            f'<tr><td class="ctr rank">{i}</td>'
            f'<td class="carmodel"><b><a href="{rel(depth, "trim/" + t["slug"] + "/")}">{esc(t["display"])}</a></b>'
            f'<br><span class="price">{esc(t.get("price_display") or (t["price"] or f2(t["p0"]) + "万"))}</span></td>'
            f'<td class="ctr"><span class="band">{esc(t["price_band"])}</span></td>'
            f'<td class="num"><b>{f3(t["equivalent"])}</b></td>'
            f'<td class="num"><b>{f3(t["density"])}</b></td>'
            f'<td class="num">{star_span(t["r"], t.get("stars"), t.get("tier"), t.get("pct"))}<br><small style="color:var(--muted)">R {f2(t["r"])}</small></td>'
            f'<td class="num">{"—" if t.get("pct") is None else str(t["pct"]) + "%"}</td>'
            f'<td class="ctr">{gate_badge(t["gate"])}</td>'
            f'<td class="ctr">{energy_chip(t["energy"])}</td></tr>')
    body = f"""
<div class="wrap">
  <div class="crumbs"><a href="{rel(depth, '')}">首页</a> › <a href="{rel(depth, 'bands/')}">价位段分榜</a> › <b>{esc(b['band'])}</b></div>
  <div class="hero" style="margin-top:12px;padding:26px 30px 22px">
    <div class="kicker">PRICE BAND · TOP 10 · {MODEL_VERSION_TAG}</div>
    <h1>{esc(b['band'])} 段 Top10</h1>
    <div class="sub">该价位段共 {b.get('n_all', b['n'])} 款已打分版本，其中 {b['n']} 款具备进榜资格（排除 ❌ 门槛外与 A00 参考区），按 R 指数降序取前 10；
      「超过同价位」＝段内 R 排名百分位（段内 R 更低款数＋0.5×并列款数）÷ 段内有效总款数（排除 ❌ 门槛外）× 100。</div>
    <div class="meta"><span>{b['n']} 款可进榜 / 同段 {b.get('n_all', b['n'])} 款</span><span>段内密度王 {esc(b['best']['display'])} R {f2(b['best']['r'])}</span><span>数据时点 {DATA_POINT}</span></div>
  </div>
  <div class="card">
    <h2><span class="no">TOP 10 · {esc(b['band'])}</span>同价位密度榜 · 点车款名进版本详情页</h2>
    <div class="tbl-wrap" style="max-height:none">
      <table class="rank" style="min-width:900px">
        <tr><th>#</th><th class="lft">车款 / 版本 / P0</th><th>价位段</th><th>当量</th><th>修正密度</th><th>R · 星级</th><th>超过同价位</th><th>门槛</th><th>能量</th></tr>
        {''.join(rows)}
      </table>
    </div>
    <p class="lead" style="margin-top:8px">星级映射口径 {esc(STAR_RULE_VERSION)}（唯一真源 scoring/config/display-rules.yaml）：≥90% ★★★★★ 超值｜≥75% ★★★★ 优秀｜≥50% ★★★ 良好｜≥25% ★★ 偏低｜&lt;25% ★ 落后；❌ 门槛外不参与百分位与星级；R 为绝对水平参考列（锚点见 docs/r-index.md）。</p>
  </div>
</div>"""
    return page_shell(f"{b['band']} 段 Top10 · 配置密度模型（{MODEL_VERSION}）", depth, body)


def render_site_readme(ctx: dict) -> str:
    return f"""# site/ · 配置密度模型官网（纯静态）

> 本目录由 `scoring/generator/sitegen.py` 自动生成，**请勿手改页面**（重新生成会覆盖）。
> 域名：`{DOMAIN}`（`CNAME` 已内置，适配 GitHub Pages）。

## 结构

```
site/
├── index.html                  首页：项目简介 + {MODEL_VERSION} 现行全量池（{len(ctx['trims'])} 款）
├── CNAME                       GitHub Pages 自定义域名
├── series/index.html           车系总目录（{len(ctx['series_info'])} 车系，按品牌分组）
├── series/<slug>/index.html    车系详情页：车系概览 + 该系全部版本列表与分数 + 待补占位
├── bands/index.html            价位段分榜目录（10万以下 / 10-15万 / 15-20万 / 20万+）
├── bands/<slug>/index.html     价位段 Top10 分榜（按 R 指数降序）
└── trim/<slug>/index.html      车型详情页：七维分 + 当量/密度/R + 星级/档位词 + 同价位百分位 + 30 项参数卡 + 备注分段 + 证据引用 + 复算对齐
```

URL 约定：`/series/lafa5/`、`/trim/lafa5-515max/`、`/bands/100k-150k/`（车系 slug 见 `scoring/engine/series_registry.py` 的 SERIES 表）。

## 重新生成

```bash
python scoring/generator/sitegen.py                # 默认读 scoring/inputs/site-batch-inputs.yaml（autofill 全量产物）
python scoring/generator/sitegen.py --check-only   # 只校验站内链接完整性
```

## 新增一个版本页

1. 在打分输入 YAML 的 `cars:` 下追加一款（`items` 30 项逐项分或 `dims` 七维分，格式见 `scoring/inputs/cars.example.yaml`）；
   可选字段：`series:`（车系 slug）、`trim_slug:`（版本 slug）、`evidence:`（车系级证据路径列表）；
2. 新车系先在 `scoring/engine/series_registry.py` 的 `SERIES` 表登记；
3. 运行 `python scoring/generator/sitegen.py`，首页 / 车系页 / 版本页自动重排；
4. `git commit`（站点页全量再生成，diff 可审）。

## 待补占位机制

`scoring/inputs/site-trims-pending.yaml` 登记在售但未打分的版本 → 生成 `/trim/<slug>/` 占位页并在车系页挂 ⏳；
数据补齐后把该条目迁入打分输入 YAML 并重跑生成器，占位页自动转为正式页。

## 部署（GitHub Pages）

仓库 Settings → Pages → Build and deployment → Deploy from a branch，
分支选 `gh-pages`（或 main 的 `/site` 目录），自定义域填 `{DOMAIN}` 并保持强制 HTTPS。
"""


# ─────────────────────────────────── 主流程 ───────────────────────────────────
def main() -> int:
    ap = argparse.ArgumentParser(description="配置密度模型 · 静态官网生成器")
    ap.add_argument("--input", default=str(REPO / "scoring/inputs/site-batch-inputs.yaml"),
                    help="打分输入 YAML（默认 autofill 全量产物 site-batch-inputs.yaml；v3.5-pool-inputs.yaml 为定版50款口径）")
    ap.add_argument("--weights", default=str(REPO / f"scoring/config/weights/{MODEL_VERSION}.yaml"))
    ap.add_argument("--report", default="",
                    help="可选：报告 HTML 路径（展示信息补充源；默认空＝纯事实库重建，历史报告见 Tag/Release）")
    ap.add_argument("--pending", default=str(REPO / "scoring/inputs/site-trims-pending.yaml"))
    ap.add_argument("--out", default=str(SITE_DEFAULT))
    ap.add_argument("--check-only", action="store_true", help="只校验站内链接，不写文件")
    args = ap.parse_args()

    out_dir = Path(args.out)
    if args.check_only:
        return check_links(out_dir)

    weights = load_weights(Path(args.weights))
    data = yaml.safe_load(Path(args.input).read_text(encoding="utf-8"))
    report = parse_report(Path(args.report)) if args.report and Path(args.report).exists() else {}
    clauses = load_k_clauses(REPO / "scoring/config/k-rules.yaml")
    example_items = load_example_items(REPO / "scoring/inputs/cars.example.yaml")

    # 待补占位登记表：注册文件 ∪ 打分输入 YAML pending（slug 去重）；
    # slug 已进入正式版本库（cars 存在同名 trim_slug）→ 视为已转正，自动剔除，防止占位页覆盖正式页
    pending = list(PENDING_DEFAULT)
    ppath = Path(args.pending)
    if ppath.exists():
        pdata = yaml.safe_load(ppath.read_text(encoding="utf-8")) or {}
        pending = list(pdata.get("pending") or PENDING_DEFAULT)
    scored_slugs = {c.get("trim_slug") for c in data["cars"] if c.get("trim_slug")}
    seen_pending = set()
    merged = []
    for p in list(pending) + list(data.get("pending") or []):
        s = p.get("slug")
        if not s or s in scored_slugs or s in seen_pending:
            continue
        seen_pending.add(s)
        merged.append(p)
    pending = merged

    # ① 批量多版本打分：同一车系多版本并行落分（逐款独立计算）
    trims = []
    n_skip = 0
    for car in data["cars"]:
        res = score_car(car, weights)
        key = car.get("rank") if car.get("rank") is not None else norm_name(car["name"])
        meta = TRIMS.get(key)
        if meta is None:
            # 分线新增版本：输入自带 series + trim_slug 即接受（slug/energy 来自输入行）
            if car.get("series") and car.get("trim_slug"):
                if car["series"] not in SERIES:
                    print(f"  ⚠️ 未登记车系，跳过站点页：{car['name']}（series={car['series']}）", file=sys.stderr)
                    n_skip += 1
                    continue
                slug, series_slug, energy = car["trim_slug"], car["series"], (car.get("energy") or "纯电")
            else:
                print(f"  ⚠️ 未登记版本元数据，跳过站点页：{car['name']}（key={key}）", file=sys.stderr)
                n_skip += 1
                continue
        else:
            slug, series_slug, energy = meta
            if car.get("series"):
                series_slug = car["series"]
            if car.get("trim_slug"):
                slug = car["trim_slug"]
        rep = report.get(key) or {}
        # 定版 50 款已随 v3.6 发布同步回归携带逐项分（items 优先取输入行真实值）；
        # example 仅作无逐项分输入的历史兜底，避免空参数卡
        items = car.get("items") or (example_items if "领克20" in car["name"] else {})
        is_new_trim = not rep and car.get("rank") is None  # 分线新增版本（报告 v3.4 榜外）
        trims.append({
            "slug": slug, "series": series_slug, "energy": car.get("energy") or energy,
            "rank": car.get("rank"), "ref": bool(rep.get("ref")) and not is_new_trim,
            "reference_area": bool(car.get("reference_area")),
            "display": car.get("display") or rep.get("name") or car["name"],
            "price": car.get("price_note") or rep.get("price", ""),
            "price_display": _price_display(res, car.get("price_note") or rep.get("price", "")),
            "band": rep.get("band", "") or car.get("band", ""),
            "note": (car.get("note") if car.get("display") else None) or rep.get("note") or car.get("note", ""),
            "trim_note": car.get("trim_note", ""),
            "is_new": rep.get("is_new", False),      # v3.4 报告 newrow（11月新车上榜标记）
            "is_new_trim": is_new_trim,               # 分线检索新增在售版本（官网版本库）
            "line": car.get("source_line", ""),
            "ev_lines": car.get("evidence") or [],
            "conf": car.get("conf") or [], "ann": car.get("ann", ""),
            "p0": res["p0"], "k": res["k"], "gate": res["gate"],
            "k_raw": res.get("k_raw", res["k"]), "k_clauses": res.get("k_clauses", []),
            "k_soft_veto": res.get("k_soft_veto", False), "k3_clause": res.get("k3_clause"),
            "p0_basis": res.get("p0_basis", "guide"), "promo_price": res.get("promo_price"),
            "promo_until": res.get("promo_until"), "promo_expired": res.get("promo_expired", False),
            "dims": res["dims"], "equivalent": res["equivalent"],
            "density": res["density"], "paper_density": res["paper_density"], "r": res["r"],
            "expected": car.get("expected") or {}, "items": items,
            "weights": weights, "clauses": clauses,
            "star_rule_version": STAR_RULE_VERSION, "band_rule_version": BAND_RULE_VERSION,
            # 展示层派生字段（不改公式链）：价位段 / 信息披露度（v3.6，scoring-rules §3.2）
            "price_band": res["price_band"],
            # 信息披露度（v3.6 §3.2）：yaml 预产值优先（分线 autofill 落分行）；
            # 定版逐项分行按 autofill 同一公式实时补算；dims 直录行（无逐项分底稿）保持 None
            "disclosure": car.get("disclosure")
                          or (disclosure_of(car["items"], car.get("ev") or {})
                              if (car.get("items") and car.get("ev")) else None),
        })
    if n_skip:
        print(f"  ⚠️ {n_skip} 款因缺登记被跳过", file=sys.stderr)
    print(f"✔ 批量落分 {len(trims)} 款（权重 {weights['version']}，同车系多版本并行；"
          f"其中分线新增版本 {sum(1 for t in trims if t.get('is_new_trim'))} 款）")

    # ①′ 同价位百分位（展示层派生）：本价位段内按 R 排名的超过比例，公式
    #    pct = (段内 R 严格更低款数 + 0.5×并列款数) ÷ 段内总款数 × 100，四舍五入取整
    # 统一由 engine/bands.py 的 band_percentiles 派生（与 score.py 同公式，消除重复实现）
    for t, (pct, band_n) in zip(trims, band_percentiles(trims)):
        t["pct"], t["band_n"] = pct, band_n
        if pct is None:
            t["stars"], t["tier"] = "—", "门槛外"
        else:
            t["stars"], t["tier"] = stars_from_pct(pct)
    band_members = {}
    for t in trims:
        band_members.setdefault(t["price_band"], []).append(t)
    # 价位段 Top10 与段内密度王（供首页卡片与分榜页使用）：先排除 ❌ 门槛外与 A00 参考区
    band_info = {}
    for band in PRICE_BANDS:
        grp = band_members.get(band) or []
        if not grp:
            continue
        top = pick_band_top(grp, 10)
        best = pick_band_best(grp)
        assert best is not None and rank_eligible(best), f"{band} 段无可进榜车型或段王资格异常"
        assert all(rank_eligible(t) for t in top), f"{band} 段 Top10 混入 ❌/参考区车型"
        band_info[band] = {"n": sum(1 for t in grp if rank_eligible(t)), "n_all": len(grp),
                           "best": best, "top": top}

    # ② 版本页（全量再生成）
    for t in trims:
        t["siblings"] = [(x["slug"], x["display"]) for x in trims if x["series"] == t["series"]]
    pending_by_series = {}
    for p in pending:
        pending_by_series.setdefault(p["series"], []).append(p)

    n_pages = 0
    for t in trims:
        (out_dir / "trim" / t["slug"]).mkdir(parents=True, exist_ok=True)
        (out_dir / "trim" / t["slug"] / "index.html").write_text(render_trim_page(t), encoding="utf-8")
        n_pages += 1
    # 待补占位页（能量类型沿用该车系已打分版本的口径）
    series_energy = {}
    for t2 in trims:
        series_energy.setdefault(t2["series"], t2["energy"])
    for series_slug, plist in pending_by_series.items():
        for p in plist:
            p = dict(p, energy=series_energy.get(series_slug, "纯电"))
            (out_dir / "trim" / p["slug"]).mkdir(parents=True, exist_ok=True)
            (out_dir / "trim" / p["slug"] / "index.html").write_text(render_pending_page(p), encoding="utf-8")
            n_pages += 1

    # ③ 车系页
    by_series = {}
    for t in trims:
        by_series.setdefault(t["series"], []).append(t)
    series_info, by_brand = {}, {}
    for slug, trims_s in by_series.items():
        if slug not in SERIES:
            print(f"  ⚠️ 未登记车系：{slug}", file=sys.stderr)
            continue
        bands = sorted({t["band"] for t in trims_s if t["band"]},
                       key=lambda b: ["10万以下", "10-15万", "15-20万", "20万+"].index(b) if b in ["10万以下", "10-15万", "15-20万", "20万+"] else 9)
        energies = {t["energy"] for t in trims_s}
        energy = "纯电" if energies == {"纯电"} else ("插混" if energies == {"插混"} else ("增程" if energies == {"增程"} else "/".join(sorted(energies))))
        info = {"n": len(trims_s), "best": pick_series_best(trims_s), "bands": bands, "energy": energy}
        series_info[slug] = info
        by_brand.setdefault(SERIES[slug][1], []).append(slug)

    for slug, trims_s in by_series.items():
        if slug not in SERIES:
            continue
        brand = SERIES[slug][1]
        brand_siblings = [s for s in by_brand.get(brand, []) if s != slug]
        ctx_s = {"slug": slug, "trims": trims_s, "pending": pending_by_series.get(slug, []),
                 "bands": series_info[slug]["bands"], "energy": series_info[slug]["energy"],
                 "weights": weights, "brand_siblings": brand_siblings}
        (out_dir / "series" / slug).mkdir(parents=True, exist_ok=True)
        (out_dir / "series" / slug / "index.html").write_text(render_series_page(ctx_s), encoding="utf-8")
        n_pages += 1

    # ④ 车系目录 + 首页（车系目录附 A00 小车参考区底账）
    idx_ctx = {"by_brand": by_brand, "series_info": series_info,
               "pending_by_series": pending_by_series, "n_trims": len(trims),
               "reference_area": data.get("reference_area") or []}
    (out_dir / "series").mkdir(parents=True, exist_ok=True)
    (out_dir / "series" / "index.html").write_text(render_series_index(idx_ctx), encoding="utf-8")
    n_pages += 1

    home_ctx = {"trims": trims, "weights": weights, "series_info": series_info,
                "by_brand": by_brand, "band_info": band_info}
    (out_dir / "index.html").write_text(render_home(home_ctx), encoding="utf-8")
    n_pages += 1

    # ④′ 价位段分榜页落盘（band_info 已在 ①′ 计算）
    (out_dir / "bands").mkdir(parents=True, exist_ok=True)
    (out_dir / "bands" / "index.html").write_text(
        render_bands_index({"band_info": band_info, "n_trims": len(trims)}), encoding="utf-8")
    n_pages += 1
    for band, info in band_info.items():
        slug = PRICE_BAND_SLUGS[band]
        (out_dir / "bands" / slug).mkdir(parents=True, exist_ok=True)
        (out_dir / "bands" / slug / "index.html").write_text(
            render_band_page({"band": band, "n": info["n"], "n_all": info.get("n_all", info["n"]),
                              "best": info["best"], "top": info["top"]}),
            encoding="utf-8")
        n_pages += 1

    # ⑤ CNAME + README
    (out_dir / "CNAME").write_text(DOMAIN + "\n", encoding="utf-8")
    (out_dir / "README.md").write_text(render_site_readme({"trims": trims, "series_info": series_info}), encoding="utf-8")
    n_pages += 2

    # ⑥ 待补登记表落盘（自动同步合并后清单：注册文件 ∪ 输入 pending，已转正自动剔除）
    ppath.parent.mkdir(parents=True, exist_ok=True)
    with open(ppath, "w", encoding="utf-8") as f:
        f.write("# site 待补版本登记表（sitegen 自动同步：注册文件 ∪ 打分输入 pending，slug 去重，"
                "已转正条目自动剔除，请勿手改已转正行）\n"
                "# 三路搜索员补齐 30 项逐项分 + 证据后，迁入打分输入 YAML（cars:）并重跑 "
                "python scoring/generator/sitegen.py，占位页自动转正。\n")
        if not pending:
            f.write("pending: []\n")
        else:
            f.write("pending:\n")
            for p in pending:
                f.write(f"  - series: {p['series']}\n    name: {p['name']}\n    slug: {p['slug']}\n"
                        f"    note: {p['note']}\n    source: {p['source']}\n")

    print(f"✔ 生成 {n_pages} 个文件 → {out_dir}/（首页 {1} + 车系目录 1 + 车系页 {len(by_series)} + 版本页 {len(trims)} + 占位页 {sum(len(v) for v in pending_by_series.values())} + CNAME/README）")
    return check_links(out_dir)


def check_links(out_dir: Path) -> int:
    """站内链接完整性自检：所有相对 href 必须能落到实际文件。"""
    out_dir = Path(out_dir)
    broken = []
    pages = list(out_dir.rglob("*.html"))
    for page in pages:
        text = page.read_text(encoding="utf-8")
        for m in re.finditer(r'href="([^"]+)"', text):
            href = m.group(1)
            if href.startswith(("http://", "https://", "#", "mailto:")):
                continue
            target = (page.parent / href).resolve()
            if not (target.exists() and (target.is_dir() or target.suffix == ".html")):
                broken.append(f"{page.relative_to(out_dir)} → {href}")
    if broken:
        print(f"✗ 站内链接断裂 {len(broken)} 处：", file=sys.stderr)
        for b in broken[:20]:
            print("   " + b, file=sys.stderr)
        return 1
    print(f"✔ 链接自检通过：{len(pages)} 个页面，站内链接全部可落地")
    return 0


if __name__ == "__main__":
    sys.exit(main())
