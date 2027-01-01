#!/usr/bin/env python3.11
# -*- coding: utf-8 -*-
"""得分介绍数据链生成器（backend-dev / A 项）。

只读 cars.json + weights.json + site-catalog.json + leaderboard.json（这些文件本身由
generate_data.py / generate_site_catalog.py 从公开仓库 releases/<release_id>/ 装配），
派生生成 web/src/data/score-intros.json：为全量在售版本按 dimContributions
七维得分/权重/贡献，以及当量→纸面密度→K→修正密度→R 链路与已核实亮点，
生成文字化说明。

硬约束：
- 全部数值取自数据字段，禁止编造；文字由字段值格式化而来。
- 绝不修改 cars.json 的 20 个不可变字段；生成前后 cars.json sha256 必须一致。
- 缺关键数据时附汽车之家车型链接：优先取 site-catalog/leaderboard 的
  autohome 字段；确实没有时只允许「品牌+车型名」的汽车之家搜索页，
  禁止编造具体车型 ID。
- 一律 python3.11（3.15 有 1ulp 浮点假漂移）。
"""
import hashlib
import json
import sys
from pathlib import Path
from urllib.parse import quote

APP = Path(__file__).resolve().parents[1]
DATA = APP / "src" / "data"
CARS = DATA / "cars.json"
WEIGHTS = DATA / "weights.json"
CATALOG = DATA / "site-catalog.json"
LEADERBOARD = DATA / "leaderboard.json"
OUT = DATA / "score-intros.json"

DIM_ORDER = ["S", "D", "A", "C", "T", "P", "F"]
KEY_FIELDS = ("p0", "k", "equivalent", "paperDensity", "density", "r", "rank", "highlights")
AUTOHOME_SEARCH = "https://www.autohome.com.cn/search/?q="


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fnum(x, digits: int) -> str:
    return ("%." + str(digits) + "f") % float(x)


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def is_complete(car: dict) -> bool:
    """关键字段完整性判定：缺任一字段即判为不完整，触发汽车之家链接兜底。"""
    try:
        for f in KEY_FIELDS:
            v = car.get(f)
            if v is None or v == "":
                return False
        if not car.get("p0"):
            return False
        dc = car.get("dimContributions")
        if not isinstance(dc, dict) or len(dc) != 7:
            return False
        for d in DIM_ORDER:
            row = dc.get(d)
            if not isinstance(row, dict):
                return False
            for f in ("score", "weight", "contribution"):
                if row.get(f) is None:
                    return False
        return True
    except Exception:
        return False


def find_autohome(series_name: str, catalog: dict, leaderboard: dict):
    """优先取 site-catalog / leaderboard 已有的 autohome 字段；全仓目前无此类字段。"""
    sources = [
        (catalog.get("series", []), "name"),
        (leaderboard.get("entries", []), "series"),
    ]
    for rows, name_key in sources:
        for row in rows:
            if not isinstance(row, dict) or str(row.get(name_key)) != series_name:
                continue
            for field in ("autohome", "autohomeUrl", "autohome_url"):
                value = row.get(field)
                if isinstance(value, str) and value.startswith(("http://", "https://")):
                    return value
    return None


def build_intro(car: dict, anchor: float, brand: str, override: str) -> dict:
    complete = is_complete(car)
    dc = car["dimContributions"] if complete else {}
    rows = []
    if complete:
        for d in DIM_ORDER:
            r = dc[d]
            rows.append({
                "dim": d,
                "name": str(r.get("name") or d),
                "score": float(r["score"]),
                "weight": float(r["weight"]),
                "contribution": float(r["contribution"]),
            })
        top = max(rows, key=lambda r: r["contribution"])
        low = min(rows, key=lambda r: r["contribution"])
    else:
        top = low = None

    p0 = float(car["p0"]) if complete else None
    k = float(car["k"]) if complete else None
    equivalent = float(car["equivalent"]) if complete else None
    paper = float(car["paperDensity"]) if complete else None
    density = float(car["density"]) if complete else None
    r_index = float(car["r"]) if complete else None

    if complete:
        dim_text = "；".join(
            "%s（%s）得分 %s、权重 %s%%、贡献 %s" % (
                row["name"], row["dim"], fnum(row["score"], 2),
                fnum(row["weight"], 1), fnum(row["contribution"], 3),
            )
            for row in rows
        )
        dim_text += "。七维中贡献最高的是%s（%s），最低的是%s（%s）" % (
            top["name"], fnum(top["contribution"], 3),
            low["name"], fnum(low["contribution"], 3),
        )
        chain_text = (
            "配置当量 %s（七维得分×权重求和÷100）；"
            "纸面密度 %s（当量÷指导价 P0 %s 万）；"
            "K 系数 %s，修正后密度 %s（纸面密度×K）；"
            "R 指数 %s（修正后密度÷锚点 %s）"
        ) % (
            fnum(equivalent, 3), fnum(paper, 4), fnum(p0, 2),
            fnum(k, 3), fnum(density, 4), fnum(r_index, 2), fnum(anchor, 2),
        )
        verified = [h for h in (car.get("highlights") or []) if h.get("verified")]
        highlight_text = "全量榜名次第 %s 名；%s" % (
            car["rank"],
            ("已核实亮点：" + "、".join(str(h.get("value")) for h in verified)) if verified else "暂无已核实亮点",
        )
        body = "%s 的得分介绍。七维构成：%s。评分链路：%s。%s。" % (
            car["name"], dim_text, chain_text, highlight_text,
        )
    else:
        dim_text = chain_text = highlight_text = ""
        body = (
            "%s 的得分介绍：该车型关键评分字段缺失，本页不作完整七维与四步链路解读；"
            "可前往汽车之家车型页核对公开参数。" % car["name"]
        )

    autohome_url = override
    if not autohome_url:
        query = " ".join(x for x in (brand, car["name"]) if x)
        autohome_url = AUTOHOME_SEARCH + quote(query)

    return {
        "id": car["id"],
        "name": car["name"],
        "slug": car.get("trimSlug"),
        "rank": car.get("rank"),
        "hasCompleteData": complete,
        "text": body,
        "segments": {"dims": dim_text, "chain": chain_text, "highlights": highlight_text},
        "chain": {
            "p0": p0,
            "k": k,
            "equivalent": equivalent,
            "paperDensity": paper,
            "density": density,
            "r": r_index,
        },
        "topDimension": (
            {"dim": top["dim"], "name": top["name"], "contribution": top["contribution"]}
            if top else None
        ),
        "dimensions": rows,
        "autohomeUrl": autohome_url,
    }


def main() -> int:
    before = sha256(CARS)
    carsdoc = load_json(CARS)
    catalog = load_json(CATALOG)
    leaderboard = load_json(LEADERBOARD)
    anchor = float(carsdoc["anchor"])
    cars = carsdoc["cars"]

    brand_by_series = {s["key"]: s.get("brand") for s in catalog.get("series", [])}
    intros = []
    for car in cars:
        brand = brand_by_series.get(car.get("series")) or ""
        override = find_autohome(str(car.get("name") or ""), catalog, leaderboard)
        intros.append(build_intro(car, anchor, brand, override))

    out = {
        "modelVersion": carsdoc["modelVersion"],
        "anchor": anchor,
        "count": len(intros),
        "source": (
            "derived from releases/<release_id>/results.json via cars.json + weights.json + site-catalog.json + leaderboard.json; "
            "no scoring field in cars.json was modified"
        ),
        "intros": intros,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    after = sha256(CARS)
    by_id = {c["id"]: c for c in cars}
    # 票 07：站点不再复算任何评分。这里只核对「cars.json 的链路字段 ≡ 发布结果」，读取
    # 发布产物（src/data/release.results.json），不重跑公式、不从 dims 反推密度。
    release = load_json(DATA / "release.results.json") if (DATA / "release.results.json").is_file() else None
    rel_by_id = {r["id"]: r for r in release["results"]} if release else {}
    bad_chain = []
    bad_text = []
    merged_hits = 0
    for it in intros:
        c = by_id[it["id"]]
        r = rel_by_id.get(c["id"])
        if r is None:
            bad_chain.append((c["id"], "不在发布产物"))
        else:
            pairs = (
                ("p0", c["p0"], r["p0"]),
                ("k", c["k"], r["k"]),
                ("kEffective", c["kEffective"], r["k_effective"]),
                ("equivalent", c["equivalent"], r["equivalent"]),
                ("paperDensity", c["paperDensity"], r["paper_density"]),
                ("density", c["density"], r["density"]),
                ("r", c["r"], r["r"]),
                ("localTypicalDensity", c["localTypicalDensity"], r["local_typical_density"]),
                ("vsSamePrice", c["vsSamePrice"], r["vs_same_price"]),
                ("rank", c["rank"], r["rank"]),
                ("gateLabel", c["gateLabel"], r["gate"]),
            )
            for field, got, want in pairs:
                if got != want:
                    bad_chain.append((c["id"], field, got, want))
        t = it["text"]
        if not t or not all(x in t for x in ("得分介绍", "当量", "纸面密度", "K 系数", "R 指数", "已核实亮点", "全量榜名次")):
            bad_text.append(c["id"])
        merged_hits += t.count("MG4/MG4X") + t.count("MG4 / MG4X")

    checks = [
        ("cars.json 生成前后 sha256 不变", before == after, before),
        ("得分介绍与 cars.json 逐车 1:1 且 id 唯一", len(intros) == len(cars) and len({i["id"] for i in intros}) == len(cars), f"{len(intros)}/{len(cars)}"),
        ("每条 text 含完整链路关键词", not bad_text, "bad=%s" % bad_text[:5]),
        ("链路字段与发布产物 release.results.json 逐项相等（站点不复算）", not bad_chain if release else False, "bad=%s" % (bad_chain[:5] if release else "未找到 release.results.json")),
        ("得分介绍正文无合并名残留", merged_hits == 0, "hits=%d" % merged_hits),
        ("汽车之家链接均为搜索页（无编造车型 ID）",
         all("/search/?q=" in i["autohomeUrl"] for i in intros if i["autohomeUrl"]), "ok"),
    ]
    print("=== generate_score_intros.py (python3.11) ===")
    failed = 0
    for name, ok, detail in checks:
        print("[%s] %s — %s" % ("PASS" if ok else "FAIL", name, detail))
        if not ok:
            failed += 1
    print("生成文件：%s（count=%d）" % (OUT.relative_to(APP.parent), len(intros)))
    print("cars.json sha256 = %s" % after)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
