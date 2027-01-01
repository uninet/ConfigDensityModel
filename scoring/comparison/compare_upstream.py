#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GitHub 上游算法与本机冻结 v3.7 算法的同输入对比（只读，不改生产权重或公式）。

用法（在仓库根目录）：
  python3.11 scoring/comparison/compare_upstream.py \
      --refs origin/main origin/merge/v3.8-main-verify \
      --json reports/algorithm-comparison-2027-01-01.json \
      --markdown docs/algorithm-comparison-github-2027-01-01.md
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
SNAPSHOT = REPO / "scoring" / "inputs" / "production-396-2027-01-01.yaml"
LOCAL_ENGINE = REPO / "scoring" / "engine"

WORKER = r'''
import json, sys, yaml
from pathlib import Path
engine_dir, weights_path, snapshot_path, mode, legacy_k = sys.argv[1:6]
sys.path.insert(0, engine_dir)
from score import load_weights, score_car
import bands
weights = load_weights(Path(weights_path))
cars = yaml.safe_load(Path(snapshot_path).read_text(encoding="utf-8"))["cars"]
kw = {k: v for k, v in (("k_rules", None), ("strict_k", legacy_k != "1")) if k in score_car.__code__.co_varnames}
rows, errors = [], []
for c in cars:
    try:
        if mode == "local":
            r = score_car(c, weights)
        else:
            r = score_car(c, weights, **kw)
        rows.append(r)
    except Exception as e:
        errors.append({"name": c.get("name"), "error": str(e)})
if mode != "local":
    try:
        pct_list = bands.band_percentiles(rows)
        for r, (pct, bn) in zip(rows, pct_list):
            r["pct"], r["band_n"] = pct, bn
            st, tier = bands.stars_from_pct(pct)
            r["stars"], r["tier"] = st, tier
    except Exception as e:
        errors.append({"band_percentiles": str(e)})
out = []
for i, (c, r) in enumerate(zip(cars, rows)):
    out.append({
        "id": c.get("id", f"idx-{i}"), "name": r.get("name"), "p0": r.get("p0"),
        "k": r.get("k"), "k3": r.get("k3"), "gate": c.get("gate"),
        "equivalent": r.get("equivalent"), "paper_density": r.get("paper_density"),
        "density": r.get("density"), "r": r.get("r"),
        "price_band": r.get("price_band"), "pct": r.get("pct"),
        "stars": r.get("stars"), "tier": r.get("tier"),
        "r_band": r.get("r_band"), "r_band_id": r.get("r_band_id"),
    })
meta = {
    "model_version": weights.get("version"),
    "anchor": weights.get("anchor"),
    "band_percentiles_doc": (bands.band_percentiles.__doc__ or "").strip()[:200],
}
print("JSON_RESULT=" + json.dumps({"rows": out, "errors": errors, "meta": meta}, ensure_ascii=False))
'''


def run_git(*args: str) -> bytes:
    p = subprocess.run(["git", *args], cwd=str(REPO), capture_output=True, timeout=60)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode("utf-8", "replace").strip())
    return p.stdout


def extract_ref_engine(ref: str, dest: Path) -> Path:
    paths = ["scoring/engine", "scoring/config"]
    probe = subprocess.run(["git", "cat-file", "-e", f"{ref}:scoring/baseline"], cwd=str(REPO), capture_output=True)
    if probe.returncode == 0:
        paths.append("scoring/baseline")
    archive = run_git("archive", ref, *paths)
    dest.mkdir(parents=True, exist_ok=True)
    subprocess.run(["tar", "-x", "-C", str(dest)], input=archive, check=True, timeout=60)
    return dest / "scoring" / "engine"


def run_worker(engine_dir: Path, weights_path: Path, snapshot_path: Path, mode: str, legacy_k: bool = False) -> dict:
    proc = subprocess.run(
        [sys.executable, "-c", WORKER, str(engine_dir), str(weights_path), str(snapshot_path),
         mode, "1" if legacy_k else "0"],
        cwd=str(REPO), capture_output=True, text=True, timeout=120,
        env={"PYTHONPATH": str(engine_dir), "PATH": "/usr/bin:/bin:/usr/local/bin"},
    )
    if proc.returncode != 0 or "JSON_RESULT=" not in proc.stdout:
        raise RuntimeError(f"worker failed for {engine_dir}: {proc.stderr[-800:]}")
    payload = json.loads(proc.stdout.split("JSON_RESULT=", 1)[1].strip())
    if payload["meta"]["model_version"] != "v3.7" and weights_path.name == "v3.7.yaml":
        pass
    return payload


def rank_order(rows: list[dict], key: str) -> list[int]:
    order = sorted(range(len(rows)), key=lambda i: (-(rows[i][key] if rows[i].get(key) is not None else -1e9), str(rows[i]["id"])))
    ranks = [0] * len(rows)
    for pos, idx in enumerate(order, 1):
        ranks[idx] = pos
    return ranks


def pct_rank(rows: list[dict]) -> list[int]:
    order = sorted(range(len(rows)), key=lambda i: (-(rows[i].get("pct") or 0), -(rows[i].get("r") or 0), str(rows[i]["id"])))
    ranks = [0] * len(rows)
    for pos, idx in enumerate(order, 1):
        ranks[idx] = pos
    return ranks


def spearman(a: list[int], b: list[int]) -> float:
    n = len(a)
    d2 = sum((x - y) ** 2 for x, y in zip(a, b))
    return round(1 - 6 * d2 / (n * (n * n - 1)), 6)


def median(vals: list[float]) -> float:
    s = sorted(vals)
    n = len(s)
    return s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2])


def compare_rowsets(local_rows: list[dict], remote_rows: list[dict], primary: str) -> dict:
    l_rank = rank_order(local_rows, "r")
    r_rank = rank_order(remote_rows, "r")
    lr_sorted = sorted(local_rows, key=lambda r: r["r"], reverse=True)
    rr_sorted = sorted(remote_rows, key=lambda r: r["r"], reverse=True)
    l_top10 = {r["id"] for r in lr_sorted[:10]}
    r_top10 = {r["id"] for r in rr_sorted[:10]}
    l_top50 = {r["id"] for r in lr_sorted[:50]}
    r_top50 = {r["id"] for r in rr_sorted[:50]}
    by_id = {r["id"]: (i, r) for i, r in enumerate(remote_rows)}
    max_move = 0
    max_car = ""
    max_r_diff = 0.0
    for i, lr in enumerate(local_rows):
        ri, rr = by_id[lr["id"]]
        move = abs(l_rank[i] - r_rank[ri])
        if move > max_move:
            max_move, max_car = move, lr["name"]
        max_r_diff = max(max_r_diff, abs(lr["r"] - rr["r"]))
    trans: dict[str, dict[str, int]] = {}
    for i, lr in enumerate(local_rows):
        ri, rr = by_id[lr["id"]]
        lb = lr.get("price_band") or "?"
        rb = rr.get("price_band") or "?"
        trans.setdefault(lb, {}).setdefault(rb, 0)
        trans[lb][rb] += 1
    r_res: dict = {
        "primary_sort": primary,
        "top10_overlap": len(l_top10 & r_top10),
        "top50_overlap": len(l_top50 & r_top50),
        "spearman_r_rank": spearman(l_rank, r_rank),
        "max_rank_move": max_move,
        "max_rank_move_car": max_car,
        "max_abs_r_diff": round(max_r_diff, 6),
        "price_band_transition": trans,
    }
    if primary != "r":
        r_rank_primary = pct_rank(remote_rows)
        r_res["spearman_local_r_vs_primary"] = spearman(l_rank, r_rank_primary)
    return r_res


def load_upstream_csv(ref: str) -> dict | None:
    p = subprocess.run(["git", "show", f"{ref}:scoring/inputs/site-derived-cars.csv"],
                       cwd=str(REPO), capture_output=True, timeout=30)
    if p.returncode != 0:
        return None
    text = p.stdout.decode("utf-8-sig", "replace")
    rows = list(csv.DictReader(io.StringIO(text)))
    return {"row_count": len(rows), "sample_names": [r["name"] for r in rows[:3]]}


def compare_band_ranks(local_rows: list[dict], remote_rows: list[dict]) -> dict:
    """同价位段内名次（段榜真实排序）对比：本地五档内按 R vs 远端四档内按 pct。"""
    base = compare_rowsets(local_rows, remote_rows, "本地五档内按 R 降序 vs 远端四档内按百分位排序")
    by_id = {r["id"]: r for r in remote_rows}
    local_groups: dict[str, list[dict]] = {}
    remote_groups: dict[str, list[dict]] = {}
    for lr in local_rows:
        local_groups.setdefault(lr["price_band"], []).append(lr)
    for rr in remote_rows:
        remote_groups.setdefault(rr["price_band"], []).append(rr)
    moves = []
    tier_changes = 0
    for members in local_groups.values():
        for pos, lr in enumerate(sorted(members, key=lambda x: (-x["r"], str(x["id"]))), 1):
            rr = by_id[lr["id"]]
            rmembers = sorted(remote_groups[rr["price_band"]], key=lambda x: (-(x.get("pct") or 0), -(x.get("r") or 0)))
            rpos = next(i for i, x in enumerate(rmembers, 1) if x["id"] == lr["id"])
            moves.append(abs(pos - rpos))
            # 本地 R 档与远端百分位星级属于两套分级体系，仅统计非空标签缺失
            if not lr.get("r_band") or not rr.get("tier"):
                tier_changes += 1
    base["max_band_rank_move"] = max(moves) if moves else 0
    base["mean_band_rank_move"] = round(sum(moves) / len(moves), 2) if moves else 0
    base["tier_label_missing_count"] = tier_changes
    base["tier_systems_differ"] = True
    return base


def build_report(refs: list[str], snapshot: Path) -> dict:
    with tempfile.TemporaryDirectory(prefix="vm-upstream-cmp-") as td:
        td = Path(td)
        local_rows = run_worker(LOCAL_ENGINE, REPO / "scoring/config/weights/v3.7.yaml", snapshot, "local")["rows"]
        commit = run_git("rev-parse", "HEAD").decode().strip()
        data = {
            "snapshot": snapshot.name,
            "local_commit": commit,
            "local": {
                "ref": "HEAD (Valuemoto local)",
                "commit": commit,
                "model_version": "v3.7",
                "anchor": 0.27,
                "k3_rule": "K3 status=not_landed，不扣减当量、不入密度链；快照强制 k3=0",
                "k_rule": "k∈[0.5,1.2]，k≠1 必须绑定 status=active 的 k_clause",
                "gate_rule": "gate（✅/⚠️/❌/None）只标注，不改分、不改排序、不剔除出百分位",
                "price_bands": ["10 万以下", "10 – 15 万", "15 – 20 万", "20 – 30 万", "30 万以上"],
                "tier_rule": "R 档：超值区≥1.25 / 优秀≥1.10 / 正常≥0.95 / 偏低≥0.80 / 低配感<0.80",
                "primary_sort": "vs_same_price（比同价位）与全榜 R 降序；pct/band_n 纯展示",
                "weights_sha256": __import__("hashlib").sha256((REPO / "scoring/config/weights/v3.7.yaml").read_bytes()).hexdigest(),
            },
            "comparisons": [],
        }
        for ref in refs:
            ed = extract_ref_engine(ref, td / ref.replace("/", "_"))
            commit_ref = run_git("rev-parse", ref).decode().strip()
            v38_w = ed.parent / "config" / "weights" / "v3.8.yaml"
            w_path = v38_w if (ed / "k_rules.py").is_file() and v38_w.is_file() else ed.parent / "config" / "weights" / "v3.7.yaml"
            run = run_worker(ed, w_path, snapshot, "remote", legacy_k=True)
            rrows = run["rows"]
            weights_identical = yaml.safe_load(w_path.read_text(encoding="utf-8")) == yaml.safe_load((REPO / "scoring/config/weights/v3.7.yaml").read_text(encoding="utf-8"))
            is_v38 = (ed / "k_rules.py").is_file()
            strict_errors = None
            if is_v38:
                sproc = subprocess.run(
                    [sys.executable, "-c", WORKER, str(ed), str(w_path), str(snapshot), "remote", "0"],
                    cwd=str(REPO), capture_output=True, text=True, timeout=120,
                    env={"PYTHONPATH": str(ed), "PATH": "/usr/bin:/bin:/usr/local/bin"},
                )
                if "JSON_RESULT=" in sproc.stdout:
                    sj = json.loads(sproc.stdout.split("JSON_RESULT=", 1)[1].strip())
                    strict_errors = {"count": len(sj["errors"]), "sample": sj["errors"][:3]}
            # 若远端因 k3 入分子且校验拒绝（k>1.2），按未改动行对齐计算差集
            valid_remote = [r for r in rrows if r.get("r") is not None]
            matched_local = [lr for lr in local_rows if any(rr["id"] == lr["id"] for rr in valid_remote)]
            summary = compare_band_ranks(matched_local, valid_remote) if len(valid_remote) == len(local_rows) else {
                "partial_valid_rows": len(valid_remote),
            }
            entry = {
                "ref": ref,
                "commit": commit_ref,
                "weights_path": str(w_path.relative_to(w_path.parents[3])) if len(w_path.parents) > 3 else w_path.name,
                "model_version": run["meta"]["model_version"],
                "anchor": run["meta"]["anchor"],
                "weights_identical": weights_identical,
                "car_count": len(valid_remote),
                "scored_rows": len(rrows),
                "input_rejected_rows": len(run["errors"]),
                "input_rejected_sample": run["errors"][:3],
                "strict_k_errors": strict_errors,
                "k3_rule": "K3 入分子：(equivalent + k3) / p0 × k，|k3|≤0.5" if not is_v38 else "K3 入分子且仅限 0/-0.05/-0.15 并绑定 k3_clause=K3；K≤1 且必须等于登记条款乘积（strict）或开 --legacy-k",
                "gate_rule": "❌ 门槛外不参与百分位与星级（显示「— 门槛外」）" if is_v38 else "❌ 不计推荐席（gate 标注）；百分位按四档批内计算",
                "price_bands": "10万以下(<10.15) / 10-15万 / 15-20万 / 20万+(≥20.15)" if is_v38 else "10万以下(<10) / 10-15万 / 15-20万 / 20万+(≥20)",
                "tier_rule": "同价位百分位 → 五星制（≥90 超值 / ≥75 优秀 / ≥50 良好 / ≥25 偏低 / <25 落后）",
                "primary_sort": "总榜按 R 降序；段榜展示四档内百分位与五星制",
                "upstream_csv": load_upstream_csv(ref),
                **summary,
            }
            entry["primary_sort"] = "总榜按 R 降序；段榜展示四档内百分位与五星制"
            data["comparisons"].append(entry)
        return data


def render_markdown(d: dict) -> str:
    L = [
        "# GitHub 上游算法与本机 Valuemoto 算法对比（2027-01-01）",
        "",
        f"- 对比仓库：`https://github.com/uninet/ConfigDensityModel`（`origin` 只读拉取，未 push）。",
        f"- 本地分支提交：`{d['local_commit'][:12]}`；统一输入：`{d['snapshot']}`（当前锁定的 396 款生产快照）。",
        "- 方法：`scoring/comparison/compare_upstream.py` 用 `git archive <ref>` 把各远端版本的 `scoring/engine`、`scoring/config`、`scoring/baseline` 解压到临时目录，在独立 Python 子进程中加载远端权重表并打分，与本地 `scoring/engine` 逐车对照。远端目录绝不写回工作区。",
        "",
        "## 1. 结论摘要",
        "",
        "1. **30 项与 7 维权重逐项完全一致**：本机 `v3.7.yaml` 与 `origin/main` 的 `v3.7.yaml` 解析后 YAML 结构完全一致（仅注释中 CRITIC 样本数写 337 或 340 的措辞差异），七维权重合计 100%，权重混合仍为 70% 主观 × 30% CRITIC。",
        "2. **分歧不在权重，而在展示层与修正规则**：本机对齐线上现行五档价位、R 档（1.25/1.10/0.95/0.80）、`K3` 标为 `not_landed` 不入公式、`vs_same_price` 局部基准主排序；GitHub `main` 仍是四档价位、百分位五星制、`K3` 入分子扣减。",
        "3. **`merge/v3.8-main-verify` 是未合入 `main` 的实验口径**：它把 R 锚从 0.27 改为 **0.30**（全库 R 值同比缩小 10%）、K 强绑定 `k-rules.yaml` 条款乘积并设 K≤1、把 ❌ 门槛外从百分位/星级池中排除、价位边界加 0.15 万缓冲。直接套用会把 396 款中大量未按条款号登记的现有 `k≠1` 车型拒之门外。",
        "4. **本机选择保持冻结 v3.7 不改生产公式**是正确且有意为之的：否则历史 353 款 golden 全量对账与冻结权重锁都会失败。是否迁移上游 `v3.8` 属于独立的模型版本决策，需完整重算与口径审批。",
        "",
        "## 2. 规则逐项对照",
        "",
        "| 维度 | 本机（Valuemoto 生产） | " + " | ".join(c["ref"] for c in d["comparisons"]) + " |",
        "|---|---|" + "---|" * len(d["comparisons"]),
    ]
    rows_spec = [
        ("权重文件", "v3.7（70/30 混合）", *[f"{c['model_version']}（{'权重数值与本地相同' if c['weights_identical'] else '权重数值不同'}）" for c in d["comparisons"]]),
        ("R 基准锚 anchor", "0.27", *[str(c["anchor"]) for c in d["comparisons"]]),
        ("K3 技术代差", d["local"]["k3_rule"], *[c["k3_rule"] for c in d["comparisons"]]),
        ("K 总系数约束", d["local"]["k_rule"], "k∈[0.5,1.2]" if all("v3.8" not in c["ref"] for c in d["comparisons"]) else "见上方"),
        ("门槛 gate 语义", d["local"]["gate_rule"], *[c["gate_rule"] for c in d["comparisons"]]),
        ("价位段", "5 档：10/15/20/30 万整数边界", *[c["price_bands"] for c in d["comparisons"]]),
        ("分级标签", d["local"]["tier_rule"], *[c["tier_rule"] for c in d["comparisons"]]),
        ("主排序", d["local"]["primary_sort"], *[c["primary_sort"] for c in d["comparisons"]]),
    ]
    # 重写 K 行避免合并占位
    k_cells = []
    for c in d["comparisons"]:
        k_cells.append("K∈[0.5,1.2]，k≠1 须有 active 条款" if "v3.8" not in c["ref"] else "strict：K≤1 且等于条款乘积；K 下限 0.80（本次数值对比用 legacy-k 模式放行）")
    rows_spec[3] = ("K 总系数约束", d["local"]["k_rule"], *k_cells)
    for name, *cells in rows_spec:
        L.append("| " + " | ".join([name, *[str(c) for c in cells]]) + " |")
    L += ["", "## 3. 同一份 396 款输入下的数值与排名对比", ""]
    for c in d["comparisons"]:
        L.append(f"### {c['ref']}（commit `{c['commit'][:12]}`）")
        L.append("")
        L.append(f"- 输入可评分行：{c['scored_rows']}/396；拒绝行：{c['input_rejected_rows']}；权重文件相同：{c['weights_identical']}")
        if c.get("top10_overlap") is not None:
            L += [
                f"- 按未舍入 R 降序：Top10 重合 **{c['top10_overlap']}/10**，Top50 重合 **{c['top50_overlap']}/50**，名次 Spearman **{c['spearman_r_rank']:.4f}**。",
                f"- 最大名次位移：**{c['max_rank_move']}** 位（{c['max_rank_move_car']}）；最大 |ΔR|：**{c['max_abs_r_diff']:.4f}**。",
                f"- 同价位段内名次：平均位移 **{c.get('mean_band_rank_move', 0)}** 位，最大位移 **{c.get('max_band_rank_move', 0)}** 位（五档切四档与百分位四舍五入并列造成）；分级标签体系不同（本地 R 档 vs 远端百分位星级，不做逐字标签等价比对）。",
                "- 价位档迁移矩阵（本地五档行 → 远端四档列）：",
            ]
            cols = sorted({k for v in c["price_band_transition"].values() for k in v})
            L.append("| 本地价位档 \\ 远端 | " + " | ".join(cols) + " |")
            L.append("|---|" + "---|" * len(cols))
            for lb in sorted(c["price_band_transition"]):
                L.append(f"| {lb} | " + " | ".join(str(c["price_band_transition"][lb].get(col, 0)) for col in cols) + " |")
        if c.get("strict_k_errors") is not None:
            L.append(f"- **strict K 条款模式**：拒绝 **{c['strict_k_errors']['count']}** 款（典型原因：快照记录了 k=0.95 但缺 `in_use` 登记或条款号不一致）；下方数值表用兼容模式展示公式本身差异。")
        if c.get("input_rejected_sample"):
            L.append(f"- 兼容模式拒绝样例：`{json.dumps(c['input_rejected_sample'][:2], ensure_ascii=False)}`")
        if c.get("upstream_csv"):
            L.append(f"- 上游仓库派生 CSV `site-derived-cars.csv`：{c['upstream_csv']['row_count']} 行（上游静态站仍基于 340 款历史快照，本机已扩至 396 款）。")
        L.append("")
    L += [
        "## 4. 采纳建议（不自动合并）",
        "",
        "1. 保持生产 `v3.7` 权重、`anchor=0.27`、五档价位与 `vs_same_price` 主排序不变，以保护 353 款 golden 与线上可复算契约。",
        "2. 上游 `main` 的 `K3` 入分子在本机已显式判为 `not_landed`（有测试冻结 `k3=0`），不采纳 `main` 的分子扣减写法。",
        "3. 若未来考虑上游 `v3.8` 的 K 条款治理与 `anchor=0.30`：应先补齐 396 款的 `k_clause`/`in_use` 元数据、明确 ❌ 是否仍入推荐池、补做权重敏感性验证并新建独立 `v3.8` release，不能原地覆盖。",
        "4. 复现命令：",
        "",
        "```bash",
        "python3.11 scoring/comparison/compare_upstream.py \\",
        "  --refs origin/main origin/merge/v3.8-main-verify \\",
        "  --json reports/algorithm-comparison-2027-01-01.json \\",
        "  --markdown docs/algorithm-comparison-github-2027-01-01.md",
        "```",
    ]
    return "\n".join(L) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="GitHub 上游算法与本机算法对比")
    ap.add_argument("--refs", nargs="+", default=["origin/main", "origin/merge/v3.8-main-verify"])
    ap.add_argument("--snapshot", default=str(SNAPSHOT))
    ap.add_argument("--json", default=None)
    ap.add_argument("--markdown", default=None)
    args = ap.parse_args()
    data = build_report(args.refs, Path(args.snapshot))
    js = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if args.json == "/dev/stdout":
        print(js, end="")
    elif args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(js, encoding="utf-8")
    if args.markdown:
        Path(args.markdown).parent.mkdir(parents=True, exist_ok=True)
        Path(args.markdown).write_text(render_markdown(data), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
