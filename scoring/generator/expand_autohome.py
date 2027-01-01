#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把汽车之家公开配置快照转换为现有 v3.7 评分输入与站点参数数据。

原始响应固化在 data/sources/autohome/2027-01-01/。本脚本只做字段解析、
单位规范化和既有锚点规则调用，不复制或修改 30 项评分公式。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
GENERATOR = Path(__file__).resolve().parent
sys.path.insert(0, str(GENERATOR))

from autofill import band_of, disclosure_of, score_items  # noqa: E402

RAW_DIR = REPO / "data" / "sources" / "autohome" / "2027-01-01"
BASE_SNAPSHOT = REPO / "scoring" / "inputs" / "production-353.yaml"
OUT_SNAPSHOT = REPO / "scoring" / "inputs" / "production-396-2027-01-01.yaml"
OUT_SPECS = REPO / "web" / "src" / "data" / "specs-autohome.json"
OUT_PARAMS = REPO / "web" / "src" / "data" / "vehicle-params.json"
OUT_PARAM_INDEX = REPO / "web" / "src" / "data" / "vehicle-params-index.json"
SOURCE_DATE = "2027-01-01"

SERIES = {
    "6674": {
        "key": "lumin",
        "slug": "changan-lumin",
        "brand": "长安",
        "name": "长安Lumin",
        "english": "Changan Lumin",
    },
    "6762": {
        "key": "seagull",
        "slug": "byd-seagull",
        "brand": "比亚迪",
        "name": "海鸥",
        "english": "BYD Seagull",
    },
    "7162": {
        "key": "xpeng-g6",
        "slug": "xpeng-g6",
        "brand": "小鹏",
        "name": "小鹏G6",
        "english": "XPeng G6",
    },
    "7538": {
        "key": "yuan-up",
        "slug": "byd-yuan-up",
        "brand": "比亚迪",
        "name": "元UP",
        "english": "BYD Yuan UP",
    },
    "7652": {
        "key": "avatr-07",
        "slug": "avatr-07",
        "brand": "阿维塔",
        "name": "阿维塔07",
        "english": "AVATR 07",
    },
    "7687": {
        "key": "onvo-l60",
        "slug": "onvo-l60",
        "brand": "乐道",
        "name": "乐道L60",
        "english": "ONVO L60",
    },
    "7815": {
        "key": "song-l-dmi",
        "slug": "byd-song-l-dmi",
        "brand": "比亚迪",
        "name": "宋L DM-i",
        "english": "BYD Song L DM-i",
    },
    "7822": {
        "key": "seal-07",
        "slug": "byd-seal-07",
        "brand": "比亚迪",
        "name": "海豹07",
        "english": "BYD Seal 07",
    },
    "7864": {
        "key": "galaxy-starship-7",
        "slug": "geely-galaxy-starship-7",
        "brand": "吉利银河",
        "name": "银河星舰7",
        "english": "Geely Galaxy Starship 7",
    },
}

GROUP_MAP = {
    "基本参数": ("basic", "基本信息"),
    "车身": ("dimensions", "尺寸"),
    "电动机": ("powertrain", "动力"),
    "变速箱": ("powertrain", "动力"),
    "底盘转向": ("powertrain", "动力"),
    "电池/充电": ("energy", "电池 / 续航 / 能耗"),
    "车轮制动": ("chassis-safety", "底盘 / 安全"),
    "被动安全": ("chassis-safety", "底盘 / 安全"),
    "主动安全": ("chassis-safety", "底盘 / 安全"),
    "驾驶操控": ("chassis-safety", "底盘 / 安全"),
    "驾驶硬件": ("chassis-safety", "底盘 / 安全"),
    "驾驶功能": ("chassis-safety", "底盘 / 安全"),
    "外观/防盗": ("comfort-tech", "舒适 / 智能"),
    "车外灯光": ("comfort-tech", "舒适 / 智能"),
    "天窗/玻璃": ("comfort-tech", "舒适 / 智能"),
    "外后视镜": ("comfort-tech", "舒适 / 智能"),
    "互联/智能化": ("comfort-tech", "舒适 / 智能"),
    "方向盘/内后视镜": ("comfort-tech", "舒适 / 智能"),
    "车内充电": ("comfort-tech", "舒适 / 智能"),
    "座椅配置": ("comfort-tech", "舒适 / 智能"),
    "音响/车内灯光": ("comfort-tech", "舒适 / 智能"),
    "空调/冰箱": ("comfort-tech", "舒适 / 智能"),
    "颜色": ("basic", "基本信息"),
}
GROUP_ORDER = [
    ("basic", "基本信息"),
    ("dimensions", "尺寸"),
    ("powertrain", "动力"),
    ("energy", "电池 / 续航 / 能耗"),
    ("chassis-safety", "底盘 / 安全"),
    ("comfort-tech", "舒适 / 智能"),
]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def text_value(entry: dict) -> str | None:
    itemname = str(entry.get("itemname") or "").strip()
    if itemname and itemname not in ("-", "--"):
        return itemname.replace("●", "").replace("○", "").strip() or itemname
    chosen = [
        str(sub.get("name") or "").strip()
        for sub in entry.get("sublist") or []
        if str(sub.get("value") or "").strip() == "●"
    ]
    return "、".join(chosen) if chosen else None


def display_value(entry: dict) -> str:
    chosen = [
        str(sub.get("name") or "").strip()
        for sub in entry.get("sublist") or []
        if str(sub.get("value") or "").strip() == "●"
    ]
    if chosen:
        return "、".join(chosen)
    optional = [
        str(sub.get("name") or "").strip()
        for sub in entry.get("sublist") or []
        if str(sub.get("value") or "").strip() == "○"
    ]
    itemname = str(entry.get("itemname") or "").strip()
    if itemname == "-":
        return "无"
    if itemname == "●":
        return "标配"
    if itemname == "○":
        return "选装"
    if itemname:
        return (
            itemname.replace("●", "标配")
            .replace("○", "选装")
            .replace("/-", "/无")
            .replace("-/", "无/")
        )
    if optional:
        return "选装：" + "、".join(optional)
    return "未标注"


def presence(entry: dict | None) -> bool | None:
    if entry is None:
        return None
    chosen = [
        sub for sub in entry.get("sublist") or []
        if str(sub.get("value") or "").strip() == "●"
    ]
    if chosen:
        return True
    text = str(entry.get("itemname") or "").strip()
    if not text:
        return None
    if text in ("-", "--", "○", "选装"):
        return False
    if "●" in text or text in ("标配", "支持"):
        return True
    return True


def parse_number(text: str | None) -> float | None:
    if not text:
        return None
    match = re.search(r"-?\d+(?:\.\d+)?", text.replace(",", ""))
    return float(match.group(0)) if match else None


def parse_int(text: str | None) -> int | None:
    value = parse_number(text)
    return int(round(value)) if value is not None else None


def selected_or_text(entries: list[dict], label: str) -> tuple[dict | None, str | None]:
    candidates = [entry for entry in entries if entry["label"] == label]
    for entry in candidates:
        value = text_value(entry["raw"])
        if value:
            return entry, value
    return (candidates[0], None) if candidates else (None, None)


def count_marks(entry: dict | None) -> int | None:
    if entry is None:
        return None
    chosen = [
        sub for sub in entry.get("sublist") or []
        if str(sub.get("value") or "").strip() == "●"
    ]
    if chosen:
        return len(chosen)
    text = str(entry.get("itemname") or "")
    if not text.strip():
        return None
    return text.count("●")


def energy_code(text: str | None) -> str:
    text = text or ""
    if "增程" in text:
        return "增程"
    if "插电" in text or "混动" in text:
        return "插混"
    return "纯电"


def supplier_code(text: str | None) -> str | None:
    if not text:
        return None
    if "宁德" in text or "时代" in text and "弗迪" not in text:
        return "ningde"
    if "弗迪" in text or "比亚迪" in text:
        return "first"
    if "瑞浦" in text:
        return "ruipu"
    if "中创新航" in text or "国轩" in text or "亿纬" in text or "蜂巢" in text or "欣旺达" in text:
        return "second"
    if "/" in text or "、" in text:
        return "mix"
    return "unknown"


def body_type_of(text: str | None) -> str:
    text = (text or "").strip()
    if "SUV" in text.upper():
        return text
    if "MPV" in text.upper():
        return text
    if any(key in text for key in ("微型车", "小型车", "紧凑型车", "中型车", "中大型车", "大型车")):
        return text
    return "未核实"


def slug_tokens(spec_name: str, spec_id: str) -> tuple[str, str]:
    tokens = re.findall(r"[A-Za-z0-9]+(?:\+)?", spec_name)
    clean = []
    for token in tokens:
        token = token.strip("+").replace("+", "plus")
        if token and token.lower() not in ("km", "kwh"):
            clean.append(token)
        elif token:
            clean.append(token.lower())
    if spec_id not in clean:
        clean.append(spec_id)
    semantic = "-".join(clean).lower()
    semantic = re.sub(r"-+", "-", semantic).strip("-")
    title = " ".join(clean[:-1]) if clean else f"Trim {spec_id}"
    return semantic or f"trim-{spec_id}", title or f"Trim {spec_id}"


def parse_spec(
    *,
    series_id: str,
    series_cfg: dict,
    title_rows: list[dict],
    spec: dict,
    numeric_id: int,
) -> dict:
    entries = []
    for group in title_rows:
        group_name = str(group.get("itemtype") or "").strip()
        for item in group.get("items") or []:
            entries.append(
                {
                    "id": str(item.get("titleid")),
                    "group": group_name,
                    "label": str(item.get("itemname") or "").strip(),
                }
            )
    raw_by_id = {
        str(item.get("titleid")): item
        for item in spec.get("paramconflist") or []
    }
    for entry in entries:
        entry["raw"] = raw_by_id.get(entry["id"], {})

    def entry_for(label: str) -> dict | None:
        matched = selected_or_text(entries, label)[0]
        return matched["raw"] if matched else None

    def value_for(label: str) -> str | None:
        return selected_or_text(entries, label)[1]

    spec_name = str(spec.get("specname") or "").strip()
    full_name = f"{series_cfg['name']} {spec_name}"
    price_text = value_for("厂商指导价(元)") or str(spec.get("minprice") or "")
    price = parse_number(price_text)
    if price is None:
        raise ValueError(f"{series_id} {spec_name}: 缺少指导价")
    energy_raw = value_for("能源类型")
    energy = energy_code(energy_raw)

    front_susp = value_for("前悬架类型") or ""
    rear_susp = value_for("后悬架类型") or ""
    suspension = " / ".join(part for part in (front_susp, rear_susp) if part) or None
    drive_text = value_for("驱动方式") or ""
    drive_rwd = (
        None
        if not drive_text
        else int("后" in drive_text and ("驱" in drive_text) or "四驱" in drive_text)
    )

    bag_fields = [
        "主/副驾驶座安全气囊",
        "前/后排侧气囊",
        "前/后排头部气囊(气帘)",
        "膝部气囊",
        "前排中间气囊",
    ]
    bag_counts = [count_marks(entry_for(label)) for label in bag_fields]
    known_bags = [count for count in bag_counts if count is not None]
    bags = sum(known_bags) if known_bags else None

    aeb = presence(entry_for("主动刹车/主动安全系统"))
    bsd = presence(entry_for("并线辅助"))
    cruise_text = value_for("巡航系统") or ""
    acc = None if entry_for("巡航系统") is None else int("巡航" in cruise_text)
    road_text = " ".join(
        filter(
            None,
            [
                value_for("辅助驾驶路段"),
                value_for("巡航系统"),
                value_for("辅助驾驶系统"),
            ],
        )
    )
    if "城市" in road_text or "城区" in road_text:
        noa = "city"
    elif "高速" in road_text or any(
        token in road_text for token in ("导航辅助", "NOA", "NOP", "NGP", "XNGP")
    ):
        noa = "hwy"
    else:
        noa = "none"
    lidar_entry = entry_for("激光雷达数量")
    lidar = parse_int(value_for("激光雷达数量"))
    if lidar is None and lidar_entry is not None:
        lidar = count_marks(lidar_entry)
    driver_chip = value_for("辅助驾驶芯片") or ""
    tops = parse_number(value_for("芯片总算力"))
    adas_profile = {
        "acc": acc,
        "bsd": bsd,
        "aeb": aeb,
        "noa": noa,
        "lidar": lidar or 0,
        "ev": "B",
        "note": road_text,
    }
    hw_adas = None
    if driver_chip or tops is not None or lidar:
        chips = [part for part in (driver_chip, f"{tops:g} TOPS" if tops is not None else "") if part]
        hw_adas = {"chip": " · ".join(chips), "lidar": lidar or 0, "ev": "B"}

    charge_min = parse_number(value_for("电池快充时间(分钟)"))
    if charge_min is None:
        hours = parse_number(value_for("电池快充时间(小时)"))
        if hours is not None:
            charge_min = hours * 60
    if charge_min is not None:
        charge_min = round(charge_min, 2)

    damp_fields = ["可变悬架功能", "空气悬架", "电磁感应悬架", "魔毯智能悬架"]
    damp_values = [value_for(label) for label in damp_fields]
    damp = "；".join(dict.fromkeys(value for value in damp_values if value)) or None

    front_seat = value_for("前排座椅功能") or ""
    rear_seat = value_for("第二排座椅功能") or ""
    zero_g = presence(entry_for("零重力座椅")) is True or "零重力" in front_seat + rear_seat
    front_heat = "加热" in front_seat
    front_vent = "通风" in front_seat
    front_massage = "按摩" in front_seat
    rear_any = any(token in rear_seat for token in ("加热", "通风", "按摩"))
    seat_entries = [entry_for(label) for label in ("前排座椅功能", "第二排座椅功能")]
    if zero_g and front_heat and front_vent and front_massage:
        comfort = "zero_g_full"
    elif front_heat and front_vent and front_massage and rear_any:
        comfort = "front_rear"
    elif front_heat and front_vent and front_massage:
        comfort = "full_front"
    elif front_heat and front_vent:
        comfort = "heat_vent"
    elif front_heat:
        comfort = "heat_only"
    elif all(entry is not None and presence(entry) is False for entry in seat_entries):
        comfort = "none"
    else:
        comfort = None

    atmo_entry = entry_for("车内环境氛围灯")
    atmo_present = presence(atmo_entry)
    atmo = None if atmo_present is None else bool(atmo_present)
    atmo_text = value_for("车内环境氛围灯") or ""
    atmo_count = parse_int(atmo_text)
    if atmo_count is None:
        atmo_count = 1 if atmo else 0 if atmo is not None else None

    frunk_entry = entry_for("前备厢容积(L)")
    frunk = parse_number(value_for("前备厢容积(L)"))
    if frunk is None and frunk_entry is not None and presence(frunk_entry) is False:
        frunk = 0

    v2l_entry = entry_for("对外交流放电功率(kW)")
    v2l = parse_number(value_for("对外交流放电功率(kW)"))
    if v2l is None and v2l_entry is not None and presence(v2l_entry) is False:
        v2l = 0

    chip = value_for("车机智能芯片")
    screen = value_for("中控屏幕尺寸")
    heat_pump = presence(entry_for("热泵空调"))
    if screen and presence(entry_for("HUD抬头数字显示")) is True:
        screen += " + HUD"
    bed = value_for("后排座椅放倒形式")
    if bed in ("-", "无"):
        bed = None

    facts = {
        "energy": energy,
        "ev": "B",
        "bags": bags,
        "susp": suspension,
        "rwd": drive_rwd,
        "wheel": value_for("轮圈材质"),
        "damp": damp,
        "zero100": parse_number(value_for("官方0-100km/h加速(s)")),
        "wb": parse_int(value_for("轴距(mm)")),
        "wb_raw_unit": "mm",
        "seats": parse_int(value_for("座位数(个)")),
        "trunk": parse_int(value_for("后备厢容积(L)")),
        "frunk": frunk,
        "v2l": v2l,
        "bwh": parse_number(value_for("电池能量(kWh)")),
        "motor_kw": parse_number(value_for("电动机总功率(kW)") or value_for("最大功率(kW)")),
        "kwh": parse_number(value_for("百公里耗电量(kWh/100km)")),
        "curb": parse_int(value_for("整备质量(kg)")),
        "length": parse_int(value_for("长度(mm)")),
        "volts": parse_int(value_for("高压平台（V）")),
        "charge_min": charge_min,
        "supplier": supplier_code(value_for("电芯品牌")),
        "chem": value_for("电池类型"),
        "chip": chip,
        "scr": screen,
        "spk": parse_int(value_for("扬声器数量")),
        "atmo": atmo,
        "heat_pump": heat_pump,
        "bed": bed,
        "comfort": comfort,
        "adas_profile": adas_profile,
        "hw_adas": hw_adas,
    }
    if energy in ("插混", "增程"):
        facts["rng_elec"] = parse_int(value_for("CLTC纯电续航里程(km)")) or parse_int(
            value_for("WLTC纯电续航里程(km)")
        )
        facts["rng"] = None
    else:
        facts["rng"] = parse_int(value_for("CLTC纯电续航里程(km)"))
        facts["rng_elec"] = None
    erel = parse_number(value_for("最低荷电状态油耗(L/100km)WLTC")) or parse_number(
        value_for("最低荷电状态油耗(L/100km)CLTC")
    )
    if erel is not None:
        facts["erel"] = erel
    items, evs = score_items(facts)
    if set(items) != set(evs) or len(items) != 30:
        raise ValueError(f"{full_name}: 30 项落分失败（得到 {len(items)} 项）")

    source_url = f"https://car.autohome.com.cn/config/series/{series_id}.html"
    api_url = (
        "https://www.autohome.com.cn/web-main/car/param/getParamConf"
        f"?mode=1&site=1&seriesid={series_id}"
    )
    semantic_slug, title_en = slug_tokens(spec_name, str(spec.get("specid")))
    trim_slug = f"ah-{series_cfg['key']}-{spec.get('specid')}"
    body_type = body_type_of(value_for("级别"))
    source_record = {
        "source_url": source_url,
        "api_url": api_url,
        "fetched_at": SOURCE_DATE,
        "spec_id": str(spec.get("specid")),
        "spec_name": spec_name,
        "spec_status": spec.get("specstatus"),
        "raw_source_file": f"data/sources/autohome/{SOURCE_DATE}/{series_id}.json",
        "raw_units": {
            "price": "万元（页面展示）",
            "range": "km",
            "wheelbase": "mm",
            "length": "mm",
            "curb_weight": "kg",
            "power": "kW",
            "battery": "kWh",
            "consumption": "kWh/100km",
            "fast_charge_time": "分钟（小时字段已×60）",
            "v2l": "kW",
            "speakers": "个",
            "seats": "个",
        },
        "facts": facts,
        "parameters": [
            {
                "group": GROUP_MAP.get(entry["group"], ("comfort-tech", "舒适 / 智能"))[1],
                "group_id": GROUP_MAP.get(entry["group"], ("comfort-tech", "舒适 / 智能"))[0],
                "subgroup": entry["group"],
                "label": entry["label"],
                "value": display_value(entry["raw"]),
                "raw_value": entry["raw"].get("itemname") or "",
                "raw_options": entry["raw"].get("sublist") or [],
            }
            for entry in entries
            if entry["raw"]
        ],
    }

    gate_fields = [
        "巡航系统",
        "主动刹车/主动安全系统",
        "并线辅助",
        "车道保持辅助系统",
        "驾驶辅助影像",
        "摄像头数量",
        "超声波雷达数量",
        "毫米波雷达数量",
        "辅助驾驶等级",
    ]
    gate_values = [presence(entry_for(label)) for label in gate_fields]
    if aeb is False and acc == 0:
        gate = "❌"
    elif all(value is not None for value in gate_values):
        gate = "✅"
    else:
        gate = "⚠️"

    spec_id = int(spec["specid"])
    return {
        "id": f"c{numeric_id}",
        "trim_slug": trim_slug,
        "semantic_slug": semantic_slug,
        "title_en": title_en,
        "series_slug": series_cfg["slug"],
        "series_key": series_cfg["key"],
        "series_name": series_cfg["name"],
        "series_english": series_cfg["english"],
        "brand": series_cfg["brand"],
        "name": full_name,
        "spec_name": spec_name,
        "p0": round(price, 2),
        "energy": energy,
        "energy_raw": energy_raw,
        "body_type": body_type,
        "gate": gate,
        "items": {key: round(float(value), 2) for key, value in items.items()},
        "ev": evs,
        "facts": facts,
        "disclosure": disclosure_of(items, evs),
        "source": source_record,
        "detail_path": f"/cars/{series_cfg['slug']}/{semantic_slug}",
    }


def load_series(series_id: str) -> dict:
    path = RAW_DIR / f"{series_id}.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    result = payload.get("result") or {}
    bread = result.get("bread") or {}
    series_cfg = dict(SERIES[series_id])
    series_cfg["source_sha256"] = sha256(path.read_bytes())
    specs = [
        spec for spec in result.get("datalist") or []
        if str(spec.get("specstatus")) == "20"
    ]
    return {
        "series_id": series_id,
        "autohome_name": bread.get("seriesname"),
        "titlelist": result.get("titlelist") or [],
        "specs": specs,
        "config": series_cfg,
    }


def build() -> tuple[dict, dict, dict]:
    base = yaml.safe_load(BASE_SNAPSHOT.read_text(encoding="utf-8"))
    existing = base["cars"]
    max_numeric = max(
        [
            int(match.group(1))
            for car in existing
            if (match := re.search(r"(\d+)$", str(car.get("id") or "")))
        ],
        default=340,
    )
    next_id = max(401, max_numeric + 1)
    imported = []
    for series_id, series_cfg in SERIES.items():
        raw = load_series(series_id)
        for spec in raw["specs"]:
            parsed = parse_spec(
                series_id=series_id,
                series_cfg=series_cfg,
                title_rows=raw["titlelist"],
                spec=spec,
                numeric_id=next_id,
            )
            next_id += 1
            imported.append(parsed)
    if len(imported) != 43:
        raise ValueError(f"期望导入 43 个在售版本，实际 {len(imported)}")

    additions = []
    for parsed in imported:
        additions.append(
            {
                "id": parsed["id"],
                "trim_slug": parsed["trim_slug"],
                "series_slug": parsed["series_slug"],
                "name": parsed["name"],
                "p0": parsed["p0"],
                "k": 1.0,
                "gate": parsed["gate"],
                "items": parsed["items"],
                "ev": parsed["ev"],
                "energy": parsed["energy"],
                "price_note": "汽车之家公开配置页指导价（2027-01-01）",
                "data_point": SOURCE_DATE,
                "source_line": "汽车之家公开配置页",
                "evidence": [parsed["source"]["source_url"], parsed["source"]["raw_source_file"]],
                "note": (
                    f"公开配置页逐款转录；指导价 {parsed['p0']:.2f} 万元；"
                    f"披露度 {parsed['disclosure']['label']}（{parsed['disclosure']['disclosed']}/"
                    f"{parsed['disclosure']['total']}）；未披露项按既有中性/披露义务规则处理"
                ),
                "disclosure": parsed["disclosure"],
            }
        )
    snapshot = dict(base)
    snapshot.update(
        {
            "model_version": "v3.7",
            "snapshot_id": "production-396-2027-01-01",
            "source": (
                "在 production-353 基础上追加 9 个公开车系 43 个在售版本；"
                "原始汽车之家配置响应、单位与抓取日期见 data/sources/autohome/2027-01-01/；"
                "30 项分值由 scoring/generator/autofill.py 既有规则函数生成"
            ),
            "weights": "scoring/config/weights/v3.7.yaml",
            "data_point": "2026-11-10 ~ 2027-01-01",
            "price_check_date": SOURCE_DATE,
            "gate_note": "原 353 款标注不变；新增 43 款按公开配置页字段完整度标注，仅展示、不改分不改排序。",
            "cars": existing + additions,
        }
    )

    specs_payload = {}
    params_payload = {}
    for parsed in imported:
        facts = parsed["facts"]
        spec = {
            "energy": parsed["energy"],
            "band": band_of(parsed["p0"]),
            "gen": None,
            "source": "autohome-2027-01-01",
            "p0Note": "汽车之家公开配置页指导价",
            "conf": [],
            "wheelbase": facts.get("wb"),
            "suspension": facts.get("susp"),
            "damping": facts.get("damp"),
            "wheels": facts.get("wheel"),
            "chip": facts.get("chip"),
            "screen": facts.get("scr"),
            "speakers": facts.get("spk"),
            "seats": facts.get("seats"),
            "airbags": facts.get("bags"),
            "trunkL": facts.get("trunk"),
            "frunkL": facts.get("frunk"),
            "v2lKw": facts.get("v2l"),
            "consumption": facts.get("kwh"),
            "winterRange": None,
            "curbWeight": facts.get("curb"),
            "zeroTo100": facts.get("zero100"),
            "volts": facts.get("volts"),
            "ambientLight": None if facts.get("atmo") is None else (1 if facts.get("atmo") else 0),
            "driveIntegration": None,
            "rwd": facts.get("rwd"),
            "batterySupplier": facts.get("supplier"),
            "batteryChem": facts.get("chem"),
            "bedMode": facts.get("bed"),
            "range": facts.get("rng") if parsed["energy"] == "纯电" else facts.get("rng_elec"),
            "batteryKwh": facts.get("bwh"),
            "motorKw": facts.get("motor_kw"),
            "chargeMin": facts.get("charge_min"),
        }
        specs_payload[parsed["trim_slug"]] = spec

        grouped = {group_id: {"id": group_id, "label": label, "subgroups": []} for group_id, label in GROUP_ORDER}
        by_subgroup: dict[tuple[str, str], list[dict]] = {}
        for row in parsed["source"]["parameters"]:
            key = (row["group_id"], row["subgroup"])
            by_subgroup.setdefault(key, []).append({"label": row["label"], "value": row["value"]})
        for (group_id, subgroup), rows in by_subgroup.items():
            grouped[group_id]["subgroups"].append({"label": subgroup, "items": rows})
        params_payload[parsed["trim_slug"]] = {
            "name": parsed["name"],
            "source": parsed["source"]["source_url"],
            "sourceLabel": "汽车之家公开配置页（2027-01-01）",
            "fetchedAt": SOURCE_DATE,
            "parameterCount": len(parsed["source"]["parameters"]),
            "groups": [
                grouped[group_id]
                for group_id, _ in GROUP_ORDER
                if grouped[group_id]["subgroups"]
            ],
        }

    provenance = {
        "meta": {
            "generatedBy": "scoring/generator/expand_autohome.py",
            "source": "汽车之家公开配置响应",
            "fetchedAt": SOURCE_DATE,
            "seriesCount": len(SERIES),
            "trimCount": len(imported),
            "reusedScoringRules": "scoring/generator/autofill.py:score_items",
        },
        "series": {
            series_id: {
                "key": cfg["key"],
                "slug": cfg["slug"],
                "name": cfg["name"],
                "englishName": cfg["english"],
                "brand": cfg["brand"],
                "rawFile": f"data/sources/autohome/{SOURCE_DATE}/{series_id}.json",
                "rawSha256": load_series(series_id)["config"]["source_sha256"],
                "sourceUrl": f"https://car.autohome.com.cn/config/series/{series_id}.html",
                "apiUrl": (
                    "https://www.autohome.com.cn/web-main/car/param/getParamConf"
                    f"?mode=1&site=1&seriesid={series_id}"
                ),
            }
            for series_id, cfg in SERIES.items()
        },
        "trims": {
            item["trim_slug"]: {
                "id": item["id"],
                "name": item["name"],
                "specName": item["spec_name"],
                "specId": item["source"]["spec_id"],
                "seriesSlug": item["series_slug"],
                "semanticSlug": item["semantic_slug"],
                "titleEn": item["title_en"],
                "detailPath": item["detail_path"],
                "bodyType": item["body_type"],
                "p0": item["p0"],
                "gate": item["gate"],
                "energy": item["energy"],
                "sourceUrl": item["source"]["source_url"],
                "rawSourceFile": item["source"]["raw_source_file"],
                "rawUnits": item["source"]["raw_units"],
                "fetchedAt": SOURCE_DATE,
                "facts": item["facts"],
                "disclosure": item["disclosure"],
            }
            for item in imported
        },
    }
    return snapshot, {"specs": specs_payload, "provenance": provenance}, params_payload


def write_outputs() -> None:
    snapshot, specs_and_provenance, params = build()
    OUT_SNAPSHOT.write_text(
        yaml.safe_dump(snapshot, allow_unicode=True, sort_keys=False, width=120),
        encoding="utf-8",
    )
    OUT_SPECS.write_text(
        json.dumps(
            {
                "meta": specs_and_provenance["provenance"]["meta"],
                "provenance": specs_and_provenance["provenance"],
                "specs": specs_and_provenance["specs"],
            },
            ensure_ascii=False,
            indent=1,
        )
        + "\n",
        encoding="utf-8",
    )
    OUT_PARAMS.write_text(
        json.dumps(
            {
                "meta": specs_and_provenance["provenance"]["meta"],
                "params": params,
            },
            ensure_ascii=False,
            indent=1,
        )
        + "\n",
        encoding="utf-8",
    )
    OUT_PARAM_INDEX.write_text(
        json.dumps(sorted(params), ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )
    print(
        f"wrote {OUT_SNAPSHOT.name}: {len(snapshot['cars'])} cars; "
        f"{OUT_SPECS.name}: {len(specs_and_provenance['specs'])} specs; "
        f"{OUT_PARAMS.name}: {len(params)} parameter sheets"
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true", help="写入快照、参数卡与来源映射")
    args = parser.parse_args(argv)
    if not args.write:
        snapshot, specs_and_provenance, params = build()
        print(
            json.dumps(
                {
                    "cars": len(snapshot["cars"]),
                    "specs": len(specs_and_provenance["specs"]),
                    "params": len(params),
                },
                ensure_ascii=False,
            )
        )
        return 0
    write_outputs()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
