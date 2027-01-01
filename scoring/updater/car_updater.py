#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""新车定期更新器：从公开新闻 RSS 与汽车之家公开目录发现新上市车系并增量更新本站快照。

原则：
1. 只访问公开、无需登录、无需绕过验证码的接口/页面；原始响应按日期固化。
2. 30 项评分复用 expand_autohome.parse_spec（底层 autofill.score_items），不手写评分公式。
3. 既有车型数值与权重完全不动；每次增量发布生成全新只读 release 目录。
4. 支持离线 --fixtures、--discover-only、--dry-run、--limit；无新车不写脏 lock、不产空 release。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scoring" / "generator"))
import expand_autohome as exp  # noqa: E402

UA = "Mozilla/5.0 (compatible; ValuemotoUpdater/1.0)"
BING_RSS = "https://www.bing.com/news/search?q=%E6%96%B0%E8%BD%A6%20%E6%AD%A3%E5%BC%8F%E4%B8%8A%E5%B8%82&format=rss&setlang=zh-Hans"
GOOGLE_RSS = "https://news.google.com/rss/search?q=%E6%96%B0%E8%BD%A6%20%E4%B8%8A%E5%B8%82%20%E5%94%AE%E4%BB%B7%20when:7d&hl=zh-CN&gl=CN&ceid=CN:zh-Hans"
NEWCAR_PAGE = "https://www.autohome.com.cn/newcar/"
BRAND_API = "https://car.autohome.com.cn/AsLeftMenu/As_LeftListNew.ashx?typeId=1&brandId=0&fctId=0&seriesId=0"
BRAND_SERIES_API = "https://car.autohome.com.cn/AsLeftMenu/As_LeftListNew.ashx?typeId=3&brandId={bid}&fctId=0&seriesId=0"
PARAM_API = "https://car-web-api.autohome.com.cn/car/param/getParamConf?mode=1&site=1&seriesid={sid}"

BRAND_EN = {
    "比亚迪": "BYD", "吉利": "Geely", "吉利汽车": "Geely", "吉利银河": "Geely Galaxy", "极氪": "Zeekr",
    "领克": "Lynk Co", "长安": "Changan", "长安汽车": "Changan", "深蓝": "Deepal", "长安启源": "Changan Qiyuan",
    "奇瑞": "Chery", "星途": "EXEED", "捷途": "Jetour", "方程豹": "Fangchengbao",
    "长城": "GWM", "长城汽车": "GWM", "哈弗": "Haval", "坦克": "Tank", "魏牌": "Wey", "欧拉": "Ora",
    "五菱": "Wuling", "宝骏": "Baojun", "上汽大众": "Volkswagen", "一汽-大众": "Volkswagen",
    "广汽丰田": "Toyota", "一汽丰田": "Toyota", "东风本田": "Honda", "广汽本田": "Honda", "东风日产": "Nissan",
    "别克": "Buick", "雪佛兰": "Chevrolet", "凯迪拉克": "Cadillac", "特斯拉": "Tesla",
    "蔚来": "NIO", "乐道": "ONVO", "小鹏": "XPeng", "理想": "Li Auto", "问界": "AITO", "智界": "Luxeed",
    "享界": "Stelato", "阿维塔": "AVATR", "岚图": "VOYAH", "东风": "Dongfeng", "红旗": "Hongqi",
    "一汽奔腾": "Bestune", "奔腾": "Bestune", "广汽埃安": "Aion", "埃安": "Aion", "昊铂": "Hyptec",
    "广汽传祺": "Trumpchi", "传祺": "Trumpchi", "荣威": "Roewe", "名爵": "MG", "MG": "MG", "智己": "IM",
    "北京汽车": "BAIC", "极狐": "ARCFOX", "宝马": "BMW", "奥迪": "Audi", "奔驰": "Mercedes-Benz",
    "小米": "Xiaomi", "小米汽车": "Xiaomi", "零跑": "Leapmotor", "仰望": "Yangwang", "腾势": "Denza",
    "星际汽车": "StarSpace", "iCAR": "iCAR", "起亚": "Kia", "现代": "Hyundai", "福特": "Ford",
    "大众": "Volkswagen", "大众汽车": "Volkswagen", "宝马": "BMW", "奥迪": "Audi", "奔驰": "Mercedes-Benz",
    "别克": "Buick", "林肯": "Lincoln", "丰田": "Toyota", "本田": "Honda", "日产": "Nissan", "马自达": "Mazda",
    "三菱": "Mitsubishi", "雷克萨斯": "Lexus", "沃尔沃": "Volvo", "路虎": "Land Rover", "捷豹": "Jaguar",
    "保时捷": "Porsche", "法拉利": "Ferrari", "兰博基尼": "Lamborghini", "宾利": "Bentley", "劳斯莱斯": "Rolls-Royce",
    "莲花": "Lotus", "路特斯": "Lotus", "名爵": "MG", "欧拉": "Ora", "智己": "IM", "飞凡": "Rising Auto",
    "合创": "Hycan", "哪吒": "Neta", "极狐": "ARCFOX", "北京汽车": "BAIC", "东风奕派": "Dongfeng eπ",
    "星途": "EXEED", "捷途": "Jetour", "哈弗": "Haval", "魏牌": "Wey", "坦克": "Tank", "江淮": "JAC",
    "瑞风": "JAC Refine", "思皓": "Sehol", "奇瑞风云": "Chery Fulwin", "风云": "Fulwin", "长安启源": "Changan Qiyuan",
}

CHAR_PINYIN = {
    "星": "Xing", "际": "Ji", "越": "Yue", "驰": "Chi", "豹": "Bao", "虎": "Hu", "龙": "Long",
    "鹏": "Peng", "天": "Tian", "云": "Yun", "海": "Hai", "风": "Feng", "雷": "Lei", "电": "Dian",
    "光": "Guang", "影": "Ying", "悦": "Yue", "享": "Xiang", "尊": "Zun", "智": "Zhi", "行": "Xing",
    "远": "Yuan", "途": "Tu", "界": "Jie", "境": "Jing", "源": "Yuan", "启": "Qi", "元": "Yuan",
    "至": "Zhi", "致": "Zhi", "臻": "Zhen", "尚": "Shang", "雅": "Ya", "领": "Ling", "航": "Hang",
    "峰": "Feng", "川": "Chuan", "岳": "Yue", "河": "River", "江": "Jiang", "湖": "Hu", "山": "Shan",
    "秦": "Qin", "汉": "Han", "唐": "Tang", "宋": "Song", "明": "Ming", "岚": "Lan", "骏": "Jun",
    "骁": "Xiao", "麒": "Qi", "麟": "Lin", "凤": "Feng", "凰": "Huang", "鹰": "Ying", "鲨": "Sha",
    "鲸": "Jing", "狮": "Shi", "狼": "Lang", "狐": "Hu", "猫": "Mao", "马": "Ma", "奔": "Ben",
    "腾": "Teng", "瑞": "Rui", "福": "Fu", "特": "Te", "达": "Da", "图": "Tu", "舰": "Jian", "银": "Yin", "L5": "L5", "驱": "Qu",
    "逐": "Zhu", "浪": "Lang", "章": "Zhang", "翼": "Yi", "飞": "Fei", "旋": "Xuan", "箭": "Jian",
}


def http_fetch(url: str, encoding: str | None = None, timeout: int = 20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    if encoding:
        return raw.decode(encoding, "ignore")
    return raw


def parse_rss_items(text: str) -> list[dict]:
    root = ET.fromstring(text)
    out = []
    for node in root.findall(".//item"):
        desc = re.sub(r"<[^>]+>", " ", node.findtext("description") or "")
        out.append({
            "title": (node.findtext("title") or "").strip(),
            "link": (node.findtext("link") or "").strip(),
            "pubDate": (node.findtext("pubDate") or "").strip(),
            "summary": re.sub(r"\s+", " ", desc).strip(),
        })
    return out


def parse_newcar_next_data(html: str) -> list[dict]:
    m = re.search(r'<script[^>]*id=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>', html, re.S)
    if not m:
        return []
    try:
        data = json.loads(m.group(1))
    except json.JSONDecodeError:
        return []
    found: dict[str, str] = {}

    def visit(node):
        if isinstance(node, dict):
            sid = node.get("seriesid") or node.get("seriesId")
            sname = node.get("seriesname") or node.get("seriesName")
            if sid and sname and str(sid).isdigit():
                found[str(sid)] = str(sname).strip()
            for value in node.values():
                visit(value)
        elif isinstance(node, list):
            for value in node:
                visit(value)

    visit(data)
    return [{"series_id": k, "name": v} for k, v in sorted(found.items(), key=lambda kv: int(kv[0]))]


def parse_brand_directory(text: str) -> dict[str, str]:
    brands = {}
    for m in re.finditer(r"id=['\"]b(\d+)['\"][^>]*>([^<]+)<", text):
        name = m.group(2).strip()
        if name:
            brands[m.group(1)] = name
    return brands


def parse_series_list(text: str, brand: str) -> list[dict]:
    out, seen = [], set()
    patterns = [
        r"series-(\d+)\.html[^>]*>([^<]{1,40})<",
        r"/(\d+)/[^>]*>([^<]{1,40})<",
        r"id=['\"]s(\d+)['\"][^>]*>([^<]{1,40})<",
    ]
    for pat in patterns:
        for m in re.finditer(pat, text):
            sid, name = m.group(1), m.group(2).strip()
            if sid and name and sid not in seen:
                seen.add(sid)
                out.append({"brand": brand, "series_id": sid, "name": name, "url": f"https://www.autohome.com.cn/{sid}/"})
    return out


def match_series_from_items(items: list[dict], directory: list[dict],
                            existing_series_ids: set[str] | None = None,
                            registry: dict | None = None) -> list[dict]:
    done = set((registry or {}).get("imported_series_ids", [])) | set((registry or {}).get("ignored_series_ids", [])) | (existing_series_ids or set())
    dir_sorted = sorted(directory, key=lambda d: (-len(d["name"]), d["series_id"]))
    matched: dict[str, dict] = {}
    for item in items:
        blob = f"{item.get('title', '')} {item.get('summary', '')}"
        spans: list[tuple[int, int]] = []
        for entry in dir_sorted:
            name, sid = entry["name"].strip(), str(entry["series_id"])
            if sid in done or len(name) < 2:
                continue
            m = re.search(re.escape(name), blob)
            if not m:
                continue
            s, e = m.span()
            if any(s >= us and e <= ue for us, ue in spans):
                continue
            spans.append((s, e))
            slot = matched.setdefault(sid, {**entry, "series_id": sid, "evidence": [], "score": 0})
            slot["score"] += 1
            slot["evidence"].append({"title": item.get("title", "")[:120], "url": item.get("link", "")})
    return sorted(matched.values(), key=lambda x: (-x["score"], x["name"]))


def slugify_ascii(text: str) -> str:
    s = text.lower().replace("dm-i", "dmi").replace("dm-p", "dmp").replace("id.", "id ")
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return re.sub(r"-+", "-", s) or "model"


def english_series_name(name: str, brand: str) -> tuple[str, str]:
    clean = re.sub(r"\s+", " ", name).strip()
    b_en = BRAND_EN.get(brand, brand if brand and not re.search(r"[\u4e00-\u9fff]", brand) else "")
    if not re.search(r"[\u4e00-\u9fff]", clean):
        eng = clean if (not b_en or not clean.lower().startswith(b_en.lower())) else clean
        if b_en and not eng.lower().startswith(b_en.lower().split(" ")[0]):
            eng = f"{b_en} {eng}"
        return eng, slugify_ascii(eng)
    stripped = clean
    candidates = [b for b in BRAND_EN.keys() if (b == brand or b in brand or brand in b) and stripped.startswith(b)]
    if not candidates and brand.startswith("吉利") and clean.startswith("银河"):
        candidates = ["银河"]
    for b in sorted(candidates, key=len, reverse=True):
        stripped = stripped[len(b):].strip()
        break
    if not stripped:
        stripped = clean
    latin = " ".join(re.findall(r"[A-Za-z0-9]+", stripped))
    han = re.sub(r"[A-Za-z0-9\s./+-]", "", stripped)
    tokens = [CHAR_PINYIN[c] for c in han if c in CHAR_PINYIN]
    parts = ([b_en] if b_en else []) + tokens + ([latin] if latin else [])
    eng = " ".join(p for p in parts if p).strip() or slugify_ascii(latin or "series")
    return eng, slugify_ascii(eng)


def build_snapshot_car(parsed: dict, date: str, raw_rel: str) -> dict:
    return {
        "id": parsed["id"], "trim_slug": parsed["trim_slug"], "series_slug": parsed["series_slug"],
        "name": parsed["name"], "p0": parsed["p0"], "k": 1.0, "gate": parsed["gate"],
        "items": parsed["items"], "ev": parsed["ev"], "energy": parsed["energy"],
        "price_note": f"汽车之家公开配置页指导价（{date} 核对）", "data_point": date,
        "source_line": "汽车之家公开配置页",
        "evidence": [parsed["source"]["source_url"], raw_rel],
        "note": (
            f"新车定期更新器自动收录；指导价 {parsed['p0']:.2f} 万元；"
            f"披露度 {parsed['disclosure']['label']}（{parsed['disclosure']['disclosed']}/{parsed['disclosure']['total']}）；"
            "单源公开参数，未经双源交叉核验。"
        ),
        "disclosure": parsed["disclosure"],
        "detail_path": parsed["detail_path"],
        "title_en": parsed.get("title_en", ""),
    }


def build_specs_and_params(parsed_list: list[dict], date: str) -> tuple[dict, dict]:
    specs_out, params_out = {}, {}
    for parsed in parsed_list:
        facts = parsed["facts"]
        specs_out[parsed["trim_slug"]] = {
            "energy": parsed["energy"], "band": exp.band_of(parsed["p0"]), "gen": None,
            "source": f"autohome-{date}", "p0Note": "汽车之家公开配置页指导价", "conf": [],
            "wheelbase": facts.get("wb"), "suspension": facts.get("susp"), "damping": facts.get("damp"),
            "wheels": facts.get("wheel"), "chip": facts.get("chip"), "screen": facts.get("scr"),
            "speakers": facts.get("spk"), "seats": facts.get("seats"), "airbags": facts.get("bags"),
            "trunkL": facts.get("trunk"), "frunkL": facts.get("frunk"), "v2lKw": facts.get("v2lKw") if "v2lKw" in facts else facts.get("v2l"),
            "consumption": facts.get("kwh"), "winterRange": None, "curbWeight": facts.get("curb"),
            "zeroTo100": facts.get("zero100"), "volts": facts.get("volts"),
            "ambientLight": None if facts.get("atmo") is None else (1 if facts.get("atmo") else 0),
            "driveIntegration": None, "rwd": facts.get("rwd"), "batterySupplier": facts.get("supplier"),
            "batteryChem": facts.get("chem"), "bedMode": facts.get("bed"),
            "range": facts.get("rng") if parsed["energy"] == "纯电" else facts.get("rng_elec"),
            "batteryKwh": facts.get("bwh"), "motorKw": facts.get("motor_kw"), "chargeMin": facts.get("charge_min"),
        }
        grouped = {gid: {"id": gid, "label": label, "subgroups": []} for gid, label in exp.GROUP_ORDER}
        by_sub: dict[tuple[str, str], list[dict]] = {}
        for row in parsed["source"]["parameters"]:
            by_sub.setdefault((row["group_id"], row["subgroup"]), []).append({"label": row["label"], "value": row["value"]})
        for (gid, sub), rows in by_sub.items():
            grouped[gid]["subgroups"].append({"label": sub, "items": rows})
        params_out[parsed["trim_slug"]] = {
            "name": parsed["name"], "source": parsed["source"]["source_url"],
            "sourceLabel": f"汽车之家公开配置页（{date}）", "fetchedAt": date,
            "parameterCount": len(parsed["source"]["parameters"]),
            "groups": [grouped[gid] for gid, _ in exp.GROUP_ORDER if grouped[gid]["subgroups"]],
        }
    return specs_out, params_out


def transform_series(*, series_id: str, raw: dict, brand: str, existing_cars_sample: list[dict],
                     next_numeric_id: int, used_keys: set[str], used_semantic: set[str],
                     used_series_slugs: set[str] | None = None, date: str) -> tuple[dict, list[dict], dict, dict]:
    exp.SOURCE_DATE = date
    result = raw.get("result") or {}
    bread = result.get("bread") or {}
    series_name = str(bread.get("seriesname") or f"车系{series_id}")
    english, key_base = english_series_name(series_name, brand)
    key = key_base
    n = 2
    while key in used_keys:
        key = f"{key_base}-{n}"
        n += 1
    slug = slugify_ascii(english)
    used_series_slugs = used_series_slugs if used_series_slugs is not None else set()
    while slug in used_series_slugs:
        slug = f"{slugify_ascii(english)}-s{series_id}"
        break
    used_keys.add(key)
    used_series_slugs.add(slug)
    series_cfg = {"key": key, "slug": slug, "brand": brand, "name": series_name, "english": english}

    used_detail = set(used_semantic)
    trims, parsed_ok = [], []
    for spec in result.get("datalist") or []:
        if str(spec.get("specstatus")) != "20":
            continue
        raw_energy = ""
        for tl in result.get("titlelist") or []:
            for it in tl.get("items") or []:
                if str(it.get("itemname") or "").strip() == "能源类型":
                    tid = str(it.get("titleid"))
                    for pc in spec.get("paramconflist") or []:
                        if str(pc.get("titleid")) == tid:
                            raw_energy = str(pc.get("itemname") or pc.get("value") or "")
        if not any(tag in raw_energy for tag in ("纯电", "插电", "增程")):
            continue
        parsed = exp.parse_spec(
            series_id=series_id, series_cfg=series_cfg,
            title_rows=result.get("titlelist") or [], spec=spec, numeric_id=next_numeric_id,
        )
        next_numeric_id += 1
        spec_name = str(spec.get("specname") or "")
        raw_tokens = re.findall(r"[A-Za-z0-9]+(?:\+)?", spec_name)
        clean_tokens = []
        for tok in raw_tokens:
            t = tok.replace("+", "Plus")
            clean_tokens.append(t.lower() if t.lower() in ("km", "kwh") else (t.capitalize() if t.isalpha() and t.lower() in ("max", "pro", "plus", "ultra", "lite", "air") else t))
        clean_tokens = [t for t in clean_tokens if t != str(spec.get("specid"))]
        has_lidar = "激光雷达" in spec_name
        base_sem = slugify_ascii("-".join([slug] + clean_tokens + [str(spec.get("specid"))]))
        title_en = " ".join(clean_tokens) + (" Laser Radar" if has_lidar and "laser" not in " ".join(clean_tokens).lower() else "")
        parsed["title_en"] = title_en.strip() or f"Trim {spec.get('specid')}"
        sem = base_sem
        suffix = 2
        while sem in used_detail:
            sem = f"{base_sem}-{spec.get('specid')}-{suffix}"
            suffix += 1
        parsed["semantic_slug"] = sem
        parsed["detail_path"] = f"/cars/{slug}/{sem}"
        used_detail.add(sem)
        used_semantic.add(sem)
        trims.append(build_snapshot_car(parsed, date, f"data/sources/autohome/{date}/{series_id}.json"))
        parsed_ok.append(parsed)
    specs_p, params_p = build_specs_and_params(parsed_ok, date)
    info = {"series_id": series_id, "key": key, "slug": slug, "name": series_name, "english": english, "brand": brand}
    return info, trims, specs_p, params_p


def merge_seeds_into(repo: Path, info: dict, additions: list[dict], date: str) -> None:
    seeds_dir = repo / "web" / "scripts" / "seeds"
    cars_path = seeds_dir / "cars-meta.json"
    cat_path = seeds_dir / "catalog-meta.json"
    cars_meta = json.loads(cars_path.read_text(encoding="utf-8"))
    cat_meta = json.loads(cat_path.read_text(encoding="utf-8"))
    key, slug = info["key"], info["slug"]
    old_slugs = {t["slug"] for t in cat_meta["trims"] if t.get("series") == key or t.get("seriesSlug") == slug}
    cat_meta["trims"] = [t for t in cat_meta["trims"] if t["slug"] not in old_slugs and t.get("series") != key and t.get("seriesSlug") != slug]
    cat_meta["series"] = [s for s in cat_meta["series"] if s["key"] != key and s.get("slug") != slug]
    for cid in list(cars_meta["cars"]):
        if cars_meta["cars"][cid].get("trimSlug") in old_slugs:
            cars_meta["cars"].pop(cid, None)

    for car in sorted(additions, key=lambda c: c["trim_slug"]):
        detail_path = car["detail_path"]
        sem = detail_path.split("/")[-1]
        src_url = f"https://car.autohome.com.cn/config/series/{info['series_id']}.html"
        cars_meta["cars"][car["id"]] = {
            "highlights": [], "note": car["note"], "reportRank": None, "series": key,
            "trimSlug": car["trim_slug"], "englishName": car["name"], "detailPath": detail_path,
            "legacyTrimSlug": car["trim_slug"], "semanticSlug": sem, "bodyType": "未分类",
            "liftbackFlag": False, "bodyTypeConfidence": "unverified",
        }
        cat_meta["trims"].append({
            "slug": car["trim_slug"], "series": key, "name": car["name"], "energy": car["energy"],
            "ref": False, "isNew": True, "isNewTrim": False, "note": car["note"],
            "expected": {}, "items": car["items"], "evidenceDocs": [f"汽车之家公开配置页 · {src_url}"],
            "pending": False, "itemBasisSource": "autohome-params", "seriesSlug": slug,
            "seriesEnglishName": info["english"], "legacySlug": car["trim_slug"],
            "semanticSlug": sem, "titleEn": car.get("title_en") or sem.replace("-", " ").title(),
            "englishName": car["name"], "detailPath": detail_path, "sources": [src_url],
        })
    own = sorted([t for t in cat_meta["trims"] if t["series"] == key], key=lambda t: t["slug"])
    if own:
        cat_meta["series"].append({
            "key": key, "name": info["name"], "brand": info["brand"],
            "energy": own[0]["energy"] if len({t["energy"] for t in own}) == 1 else "多能源",
            "bestSlug": own[0]["slug"], "englishName": info["english"], "slug": slug,
            "detailPath": f"/series/{slug}", "bestSemanticSlug": own[0]["semanticSlug"],
            "trimSlugs": [t["slug"] for t in own], "trimSemanticSlugs": [t["semanticSlug"] for t in own],
            "pendingSlugs": [], "bands": [],
        })
    if info["brand"] not in cat_meta["brands"]:
        cat_meta["brands"].append(info["brand"])
    cars_meta["dataAsOf"] = date[:7]
    car_write(cars_path, cars_meta)
    car_write(cat_path, {k: v for k, v in cat_meta.items()})


def car_write(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def discover_online(cache_dir: Path, include_full_brands: bool = False) -> tuple[list[dict], list[dict]]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    items: list[dict] = []
    for fname, url in (("bing.xml", BING_RSS), ("google.xml", GOOGLE_RSS)):
        try:
            raw = http_fetch(url)
            (cache_dir / fname).write_bytes(raw)
            items.extend(parse_rss_items(raw.decode("utf-8", "ignore")))
        except Exception as exc:
            print(f"[updater] RSS {fname} 拉取失败: {exc}", file=sys.stderr)
    directory: dict[str, dict] = {}
    try:
        html = http_fetch_str(NEWCAR_PAGE)
        (cache_dir / "newcar.html").write_text(html, encoding="utf-8")
        for e in parse_newcar_next_data(html):
            directory[e["series_id"]] = {"series_id": e["series_id"], "name": e["name"], "brand": "", "source": "newcar"}
    except Exception as exc:
        print(f"[updater] 新车频道读取失败: {exc}", file=sys.stderr)

    try:
        btext = http_fetch(BRAND_API, encoding="gb18030")
        (cache_dir / "brands.js").write_text(btext, encoding="utf-8")
        brands = parse_brand_directory(btext)
        all_blob = " ".join(i["title"] + " " + i.get("summary", "") for i in items)
        for bid, bname in brands.items():
            if not include_full_brands and bname not in all_blob:
                continue
            try:
                stext = http_fetch(BRAND_SERIES_API.format(bid=bid), encoding="gb18030")
                for row in parse_series_list(stext, bname):
                    row["source"] = "brand"
                    directory[row["series_id"]] = row
            except Exception as exc:
                print(f"[updater] 品牌 {bname} 目录失败: {exc}", file=sys.stderr)
    except Exception as exc:
        print(f"[updater] 品牌总表失败: {exc}", file=sys.stderr)
    return items, list(directory.values())


def http_fetch_str(url: str) -> str:
    return http_fetch(url, encoding="utf-8")


def run_updater(*, repo: Path | None = None, fixtures_dir: Path | None = None,
                state_dir: Path | None = None, date: str | None = None,
                limit: int = 3, dry_run: bool = False, discover_only: bool = False,
                full_directory: bool = False, skip_frontend_build: bool = False,
                report_dir: Path | None = None) -> dict:
    repo = Path(repo or REPO).resolve()
    lock_path = repo / "web" / "release-lock.json"
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    cur_snapshot_path = repo / "releases" / lock["release_id"] / "snapshot.yaml"
    snapshot = yaml.safe_load(cur_snapshot_path.read_text(encoding="utf-8"))

    date = date or datetime.now().strftime("%Y-%m-%d")
    state_dir = Path(state_dir) if state_dir else repo / "data" / "updater"
    state_dir.mkdir(parents=True, exist_ok=True)
    reg_path = state_dir / "registry.json"
    registry = json.loads(reg_path.read_text(encoding="utf-8")) if reg_path.exists() else {"imported_series_ids": [], "runs": []}

    cached_path = state_dir / "series-directory.json"
    cached_dir = json.loads(cached_path.read_text(encoding="utf-8")) if cached_path.exists() else []

    if fixtures_dir:
        fx = Path(fixtures_dir)
        items = []
        directory = []
        for name in ("bing.xml", "google.xml"):
            if (fx / name).exists():
                items.extend(parse_rss_items((fx / name).read_text(encoding="utf-8")))
        if (fx / "newcar.html").exists():
            for e in parse_newcar_next_data((fx / "newcar.html").read_text(encoding="utf-8")):
                directory.append({**e, "brand": "", "source": "newcar"})
        if (fx / "brands.js").exists():
            brands = parse_brand_directory((fx / "brands.js").read_text(encoding="utf-8"))
            for bid, bname in brands.items():
                bp = fx / f"brand_{bid}.js"
                if bp.exists():
                    directory.extend(parse_series_list(bp.read_text(encoding="utf-8"), bname))
        directory.extend({**x, "source": "cache"} for x in cached_dir)
    else:
        items, online_dir = discover_online(repo / "data" / "updater" / "raw-cache", include_full_brands=full_directory)
        merged = {str(d["series_id"]): d for d in cached_dir}
        for d in online_dir:
            merged[str(d["series_id"])] = {**merged.get(str(d["series_id"]), {}), **d}
        directory = list(merged.values())
        if not dry_run and not discover_only:
            car_write(cached_path, directory)

    cat_meta = json.loads((repo / "web" / "scripts" / "seeds" / "catalog-meta.json").read_text(encoding="utf-8"))
    known_names = {re.sub(r"\s+", "", str(s.get("name", ""))) for s in cat_meta.get("series", [])}
    # 也从当前快照每个版本的中文全名中抽取车系词干，避免「凯美瑞」「宝马3系」因名字带版本尾缀漏判
    existing_series_ids = set(exp.SERIES.keys())
    for entry in directory:
        name_clean = re.sub(r"\s+", "", str(entry.get("name", "")))
        if not name_clean or name_clean in known_names:
            if name_clean:
                existing_series_ids.add(str(entry["series_id"]))
            continue
        hit_count = 0
        for c in snapshot["cars"]:
            full = re.sub(r"\s+", "", str(c.get("name", "")))
            if full.startswith(name_clean) and len(full) > len(name_clean):
                # 全名直接以该车系名开头，排除“宝马3系”被“宝马3”匹配等短词误伤（>=3字或含数字）
                if len(name_clean) >= 3 or re.search(r"[A-Za-z0-9]", name_clean):
                    hit_count += 1
                    break
        if hit_count:
            existing_series_ids.add(str(entry["series_id"]))

    matched = match_series_from_items(items, directory, existing_series_ids=existing_series_ids, registry=registry)
    report = {
        "date": date, "dry_run": dry_run, "discover_only": discover_only,
        "source_item_count": len(items), "directory_count": len(directory),
        "matched_new_count": len(matched),
        "matched_new_series": [
            {"series_id": m["series_id"], "name": m["name"], "brand": m.get("brand", ""), "evidence_count": len(m.get("evidence", []))}
            for m in matched[:30]
        ],
        "directory_only_candidates": [
            {"series_id": e["series_id"], "name": e["name"]}
            for e in directory[:30]
            if str(e["series_id"]) not in existing_series_ids and str(e["series_id"]) not in registry["imported_series_ids"] and e.get("source") == "newcar"
        ][:30],
        "imported": [], "added_trims": 0,
    }

    rdir = Path(report_dir) if report_dir else (Path(state_dir) / "reports" if (state_dir and Path(state_dir) != repo / "data" / "updater") else repo / "reports" / "updater")
    rdir.mkdir(parents=True, exist_ok=True)
    report_file = rdir / f"{date}-{'discover' if discover_only else 'update'}.json"

    if discover_only:
        report_file.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return report

    to_fetch = matched[:limit] if limit and limit > 0 else matched
    next_numeric = max(int(m.group(1)) for c in snapshot["cars"] if (m := re.search(r"(\d+)$", str(c["id"])))) + 1
    used_keys = {str(s["key"]) for s in cat_meta["series"]}
    used_series_slugs = {s["series_slug"] for s in snapshot["cars"]}
    used_semantic = {t["semanticSlug"] for t in cat_meta["trims"] if t.get("semanticSlug")}

    all_additions: list[dict] = []
    new_series_info: list[dict] = []
    merged_specs: dict = {}
    merged_params: dict = {}

    for m in to_fetch:
        sid = str(m["series_id"])
        fx_raw = (Path(fixtures_dir) / f"series_{sid}.json") if fixtures_dir else None
        if fx_raw is not None and fx_raw.exists():
            raw = json.loads(fx_raw.read_text(encoding="utf-8"))
        else:
            raw = json.loads(http_fetch(PARAM_API.format(sid=sid)))
        real_brand = (raw.get("result", {}).get("bread", {}).get("brandname")) or ""
        brand = real_brand or m.get("brand") or "未分类"
        # 若首次传入的 brand 为空导致英文品牌前缀缺失，回滚本次占用的 used_keys 后重算干净命名
        key_before = set(used_keys)
        slug_before = set(used_series_slugs)
        sem_before = set(used_semantic)
        info, additions, specs_p, params_p = transform_series(
            series_id=sid, raw=raw, brand=brand, existing_cars_sample=snapshot["cars"],
            next_numeric_id=next_numeric, used_keys=used_keys, used_semantic=used_semantic,
            used_series_slugs=used_series_slugs, date=date,
        )
        next_numeric += len(additions)
        if not additions:
            report.setdefault("skipped_series", []).append({"series_id": sid, "name": info.get("name", sid), "reason": "no_in_sale_nev_trims"})
            used_keys.intersection_update(key_before)
            used_series_slugs.intersection_update(slug_before)
            continue
        if not dry_run:
            save_dir = repo / "data" / "sources" / "autohome" / date
            save_dir.mkdir(parents=True, exist_ok=True)
            (save_dir / f"{sid}.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        for car in additions:
            car["evidence"][1] = f"data/sources/autohome/{date}/{sid}.json"
        all_additions.extend(additions)
        new_series_info.append(info)
        merged_specs.update(specs_p)
        merged_params.update(params_p)
        report["imported"].append({"series_id": sid, "name": info["name"], "trim_count": len(additions)})
        registry["imported_series_ids"] = sorted(set(registry["imported_series_ids"]) | {sid})

    if not all_additions:
        report["summary"] = "no_new_models"
        report_file.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return report

    report["added_trims"] = len(all_additions)
    report["candidate_car_count"] = len(snapshot["cars"]) + len(all_additions)
    base_rid = f"production-{report['candidate_car_count']}-{date}"
    rid, suffix = base_rid, 0
    while (repo / "releases" / rid).exists():
        suffix += 1
        rid = f"{base_rid}-r{suffix + 1}"
    report["release_id"] = rid
    report_file.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if dry_run:
        return report

    new_snapshot = dict(snapshot)
    new_snapshot.update({
        "model_version": "v3.7",
        "snapshot_id": rid,
        "source": f"在 {lock['release_id']} 基础上由定期更新器追加 {len(all_additions)} 款新车（{date}）",
        "price_check_date": date,
        "cars": list(snapshot["cars"]) + strip_private_fields(all_additions),
    })
    input_yaml = repo / "scoring" / "inputs" / f"{rid}.yaml"
    input_yaml.write_text(yaml.safe_dump(new_snapshot, allow_unicode=True, sort_keys=False), encoding="utf-8")

    cfg = {
        "release_id": rid, "baseline_version": lock["baseline_version"],
        "data_snapshot_version": rid, "price_check_date": date,
    }
    with tempfile.TemporaryDirectory(prefix="vm-upd-cfg-") as td:
        cfg_path = Path(td) / "release.yaml"
        cfg_path.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
        subprocess.run([
            sys.executable, str(repo / "scoring" / "release" / "publish.py"),
            "--input", str(input_yaml), "--weights", str(repo / "scoring" / "config" / "weights" / "v3.7.yaml"),
            "--k-rules", str(repo / "scoring" / "config" / "k-rules.yaml"),
            "--out", str(repo / "releases"), "--allow-dirty", "--config", str(cfg_path),
        ], cwd=str(repo), check=True)

    sa_path = repo / "web" / "src" / "data" / "specs-autohome.json"
    sa_doc = json.loads(sa_path.read_text(encoding="utf-8"))
    sa_doc.setdefault("specs", {}).update(merged_specs)
    sa_doc.setdefault("meta", {})["updatedAt"] = date
    car_write(sa_path, sa_doc)

    vp_path = repo / "web" / "src" / "data" / "vehicle-params.json"
    vp_doc = json.loads(vp_path.read_text(encoding="utf-8"))
    vp_doc.setdefault("params", {}).update(merged_params)
    vp_meta = vp_doc.setdefault("meta", {})
    vp_meta["updatedAt"] = date
    vp_meta["trimCount"] = len(vp_doc["params"])
    sids_in_params = {m.group(1) for v in vp_doc["params"].values() if (m := re.search(r"/config/series/(\d+)", str(v.get("source", ""))))}
    vp_meta["seriesCount"] = len(sids_in_params) if sids_in_params else vp_meta.get("seriesCount", 0)
    car_write(vp_path, vp_doc)

    manifest = json.loads((repo / "releases" / rid / "manifest.json").read_text(encoding="utf-8"))
    for k in ("model_version", "baseline_version", "data_snapshot_version", "results_sha256", "weights_sha256", "k_rules_sha256", "dataset_snapshot_sha256"):
        lock[k] = manifest[k]
    lock["release_id"] = rid
    car_write(lock_path, lock)

    for info in new_series_info:
        merge_seeds_into(repo, info, [c for c in all_additions if c["series_slug"] == info["slug"]], date)

    env = {**os.environ, "PATH": ":".join(["/opt/homebrew/bin", str(Path(sys.executable).parent), "/usr/local/bin", "/usr/bin", "/bin"])}
    if not skip_frontend_build:
        subprocess.run([sys.executable, "scripts/generate_site_model.py"], cwd=str(repo / "web"), env=env, check=True)
        subprocess.run([sys.executable, "scripts/build_i18n_en.py"], cwd=str(repo / "web"), env=env, check=True)

    registry["last_release_id"] = rid
    registry["runs"] = (registry.get("runs") or [])[-29:] + [{"date": date, "release_id": rid, "added": len(all_additions)}]
    car_write(reg_path, registry)

    report_file.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def strip_private_fields(cars: list[dict]) -> list[dict]:
    return [{k: v for k, v in c.items() if k not in ("detail_path", "title_en")} for c in cars]


def main() -> int:
    ap = argparse.ArgumentParser(description="新车定期更新器（公开数据源，本地评分公式不变）")
    ap.add_argument("--fixtures", default=None, help="离线 fixture 目录（不访问网络）")
    ap.add_argument("--state-dir", default=None, help="registry 与目录缓存目录（默认 data/updater）")
    ap.add_argument("--date", default=None, help="抓取/核对日期 YYYY-MM-DD")
    ap.add_argument("--limit", type=int, default=3, help="单次最多导入的新车系数量（默认 3，0 表示不限）")
    ap.add_argument("--dry-run", action="store_true", help="完整解析与算分但不写 release/lock/registry")
    ap.add_argument("--discover-only", action="store_true", help="只发现候选并输出报告，不拉配置详情")
    ap.add_argument("--full-directory", action="store_true", help="在线模式拉取全部品牌车系目录（较慢）")
    args = ap.parse_args()
    result = run_updater(
        repo=REPO, fixtures_dir=Path(args.fixtures) if args.fixtures else None,
        state_dir=Path(args.state_dir) if args.state_dir else None,
        date=args.date, limit=args.limit, dry_run=args.dry_run,
        discover_only=args.discover_only, full_directory=args.full_directory,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
