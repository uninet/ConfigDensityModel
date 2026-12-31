#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CRITIC 共线诊断与 v3.7 权重溯源产物（只诊断，不改编排公式）
========================================================
对 337 款 × 30 项打分矩阵运行 CRITIC 法（Diakoulaki et al. 1995）：
    信息量 C_j = σ_j × Σ_k(1 − ρ_jk)          （σ_j 为 min-max 归一化后列标准差，ρ_jk 为项间 Pearson 相关）
    客观权重参考 w_j = C_j / ΣC

冻结口径（docs/implementation-architecture.md 附录 A.3）：
- 输入源：archive/v3.7-340/site-batch-inputs.yaml 中带 items 的 337 行；
- 规范名归一（依次执行）：
    1) "MG4/MG4X MG4X " → "MG4X "
    2) "MG4/MG4X " → "MG4 "
    3) 删除名称末尾重复的 "（舒享）" / "（悦享）"
  归一后的 337 行必须与 production-353 快照的 337 款逐车、逐项完全相等；
- 规范矩阵：按行 id 升序，每行 [id, [30 项值（v3.7 item 顺序）]] 的紧凑 JSON，
  SHA-256 冻结为 e0e6dc218b3ef6142003ae2d93107bc7b6bb513b07f9a51da9a65ad2549b1903；
- 新产物必须携带：model_version=v3.7、weights_version=v3.5、输入/权重/生产快照/生成器
  文件哈希、337 行矩阵哈希，供 CI 校验。

用法：
    python scoring/verification/critic-collinearity.py \
      --input archive/v3.7-340/site-batch-inputs.yaml \
      --weights scoring/config/weights/v3.5.yaml \
      --production scoring/inputs/production-353.yaml \
      --out scoring/verification/critic-v37-provenance.json

失败关闭约定：
- 默认强制要求输入文件 SHA-256 == FROZEN_INPUT_SHA256，且规范矩阵 SHA-256 == FROZEN_MATRIX_SHA256；
  也可显式传 --expect-input-sha256 / --expect-matrix-sha256 指定其它固定期望摘要。
- 仅离线实验可在显式提供 --allow-unverified 时跳过哈希期望校验（仍执行 337×30、逐车逐项与有限值校验）；
  任何校验失败均在写文件之前以非零状态退出，不会生成或覆盖目标产物。
"""
import argparse
import hashlib
import json
import math
import os
import sys
import tempfile
from pathlib import Path
from typing import Optional

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = ROOT / "archive/v3.7-340/site-batch-inputs.yaml"
DEFAULT_WEIGHTS = ROOT / "scoring/config/weights/v3.5.yaml"
DEFAULT_PRODUCTION = ROOT / "scoring/inputs/production-353.yaml"
DEFAULT_OUT = ROOT / "scoring/verification/critic-v37-provenance.json"

TARGET_MODEL_VERSION = "v3.7"
FROZEN_INPUT_SHA256 = "3ca0da74f70dc999c1a1b0d384b95695bf8ad107f3741c619491a1ea07c825ef"
FROZEN_MATRIX_SHA256 = "e0e6dc218b3ef6142003ae2d93107bc7b6bb513b07f9a51da9a65ad2549b1903"
FROZEN_WEIGHTS_SHA256 = "7bbd54c264c7d031e656c1bc6d048b8d2c92d0abda7845b8884587b274d2e120"
FROZEN_PRODUCTION_SHA256 = "2525e60f46b1a06bbf629c9e024dc4e9fd3f170206dbd963b10f4f3d49e06308"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(Path(path).read_bytes())


def relpath(path: Path) -> str:
    try:
        return Path(path).resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return Path(path).name


def normalize_name(name: str) -> str:
    """冻结的规范名归一：两次 MG4 前缀替换 + 删除末尾重复的（舒享）/（悦享）。"""
    out = name.replace("MG4/MG4X MG4X ", "MG4X ")
    out = out.replace("MG4/MG4X ", "MG4 ")
    changed = True
    while changed:
        changed = False
        for suffix in ("（舒享）", "（悦享）"):
            if out.endswith(suffix):
                out = out[: -len(suffix)]
                changed = True
    return out


def load_yaml(path: Path):
    if not Path(path).is_file():
        raise SystemExit(f"❌ 文件不存在：{path}")
    try:
        return yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise SystemExit(f"❌ YAML 无法解析：{path}：{exc}") from exc


def canonical_matrix(production_cars: list, items_order: list) -> tuple[list, str]:
    """337 行规范矩阵：按 id 升序，每行 [id, [item 值...]]，紧凑 JSON 的 SHA-256。"""
    rows = []
    for car in sorted(production_cars, key=lambda c: str(c.get("id") or c.get("trim_slug") or c["name"])):
        if not car.get("items"):
            continue
        missing = [k for k in items_order if k not in car["items"]]
        if missing:
            raise SystemExit(f"❌ {car.get('id') or car['name']} 缺少项：{missing}")
        rows.append([str(car.get("id") or car.get("trim_slug") or car["name"]),
                    [float(car["items"][k]) for k in items_order]])
        values = rows[-1][1]
        if not all(math.isfinite(v) and 1.0 <= v <= 5.0 for v in values):
            raise SystemExit(f"❌ {car.get('id') or car['name']} 逐项值超出 [1, 5] 或为非有限数：{values}")
    payload = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return rows, sha256_bytes(payload)


def build_output(input_path: Path, weights_path: Path, production_path: Path,
                 expect_input_sha256: Optional[str] = None,
                 expect_matrix_sha256: Optional[str] = None,
                 expect_weights_sha256: Optional[str] = None,
                 expect_production_sha256: Optional[str] = None) -> dict:
    data = load_yaml(input_path)
    w = load_yaml(weights_path)
    production = load_yaml(production_path)
    input_sha = sha256_file(input_path)
    if expect_input_sha256 and input_sha != expect_input_sha256:
        raise SystemExit(f"❌ 输入文件摘要不符：{input_sha} ≠ {expect_input_sha256}")
    weights_sha = sha256_file(weights_path)
    if expect_weights_sha256 and weights_sha != expect_weights_sha256:
        raise SystemExit(f"❌ 权重文件摘要不符：{weights_sha} ≠ {expect_weights_sha256}")
    production_sha = sha256_file(production_path)
    if expect_production_sha256 and production_sha != expect_production_sha256:
        raise SystemExit(f"❌ 生产快照摘要不符：{production_sha} ≠ {expect_production_sha256}")

    item_w = {k: float(v["weight"]) for k, v in w["item_weights"].items()}
    items_order = list(item_w.keys())
    if len(items_order) != 30:
        raise SystemExit(f"❌ 权重表项数应为 30，实际 {len(items_order)}")

    cars = [c for c in data["cars"] if c.get("items")]
    missing_items = []
    for c in cars:
        items = c.get("items")
        if not isinstance(items, dict):
            missing_items.append(f"{c.get('name', '?')} 的 items 不是映射")
            continue
        missing = [k for k in items_order if k not in items]
        if missing:
            missing_items.append(f"{c.get('name', '?')} 缺少项：{missing}")
        if len(missing_items) >= 10:
            break
    if missing_items:
        raise SystemExit("❌ CRITIC 输入缺项：\n" + "\n".join(missing_items))
    X = np.array([[float(c["items"][k]) for k in items_order] for c in cars], dtype=float)
    if not np.all(np.isfinite(X)) or np.any((X < 1.0) | (X > 5.0)):
        raise SystemExit("❌ CRITIC 输入矩阵含非有限数或超出 [1, 5] 的值")
    n, m = X.shape
    if n != 337:
        raise SystemExit(f"❌ CRITIC 输入应为 337 款带逐项分车型，实际 {n}")

    # 规范名归一后与 production-353 的 337 款逐车、逐项完全相等（不等即失败关闭）
    prod_cars = production.get("cars") or []
    prod_by_name = {c["name"]: c for c in prod_cars}
    prod_items_rows = {c["name"]: c for c in prod_cars if c.get("items")}
    mismatches = []
    seen = set()
    for c in cars:
        norm = normalize_name(c["name"])
        if norm in seen:
            mismatches.append(f"归一后重名：{norm}")
            break
        seen.add(norm)
        target = prod_by_name.get(norm)
        if not target:
            mismatches.append(f"production-353 缺车：{norm}（原 {c['name']}）")
            continue
        if not target.get("items"):
            mismatches.append(f"production-353 中 {norm} 没有逐项分")
            continue
        for k in items_order:
            a = float(c["items"].get(k))
            b = float(target["items"].get(k))
            if a != b:
                mismatches.append(f"{norm} 的 {k} 不一致：archive={a} production={b}")
                break
        if len(mismatches) >= 10:
            break
    if len(prod_items_rows) != n:
        mismatches.append(f"production-353 带逐项分车型数 {len(prod_items_rows)} ≠ {n}")
    if mismatches:
        raise SystemExit("❌ CRITIC 输入与 production-353 不一致：\n" + "\n".join(mismatches))

    rows, matrix_sha = canonical_matrix(prod_cars, items_order)
    if len(rows) != n:
        raise SystemExit(f"❌ 规范矩阵行数 {len(rows)} ≠ {n}")
    if expect_matrix_sha256 and matrix_sha != expect_matrix_sha256:
        raise SystemExit(f"❌ 规范矩阵摘要不符：{matrix_sha} ≠ {expect_matrix_sha256}")

    Xn = (X - X.min(axis=0)) / (X.max(axis=0) - X.min(axis=0))
    sigma = Xn.std(axis=0, ddof=1)
    corr = np.corrcoef(Xn, rowvar=False)
    np.fill_diagonal(corr, 1.0)
    conflict = (1.0 - corr).sum(axis=1)
    critic_c = sigma * conflict
    critic_w = critic_c / critic_c.sum()

    cur_share = np.array([item_w[k] for k in items_order])
    cur_share = cur_share / cur_share.sum()

    groups = {"C": [i for i, k in enumerate(items_order) if k.startswith("C")],
              "A": [i for i, k in enumerate(items_order) if k.startswith("A")],
              "T": [i for i, k in enumerate(items_order) if k.startswith("T")]}

    def group_corr(idx):
        return [corr[i, j] for ii, i in enumerate(idx) for j in idx[ii + 1:]]

    cat_pairs = []
    for g, idx in groups.items():
        ps = group_corr(idx)
        cat_pairs.append({"group": g, "n_pairs": len(ps), "mean_r": round(float(np.mean(ps)), 6),
                          "max_r": round(float(np.max(ps)), 6), "min_r": round(float(np.min(ps)), 6)})
    others = [i for i in range(m) if i not in sum(groups.values(), [])]
    cross_ps = [corr[i, j] for ii, i in enumerate(others) for j in others[ii + 1:]]
    cat_pairs.append({"group": "非C/A/T组", "n_pairs": len(cross_ps),
                      "mean_r": round(float(np.mean(cross_ps)), 6), "max_r": round(float(np.max(cross_ps)), 6),
                      "min_r": round(float(np.min(cross_ps)), 6)})

    pairs = []
    for i in range(m):
        for j in range(i + 1, m):
            if abs(corr[i, j]) >= 0.6:
                pairs.append({"a": items_order[i], "b": items_order[j],
                              "r": round(float(corr[i, j]), 3)})
    pairs.sort(key=lambda p: -abs(p["r"]))

    abs_corr = np.abs(corr) - np.eye(m)
    redundancy = sorted(
        [{"item": items_order[i], "name": w["item_weights"][items_order[i]]["name"],
          "mean_abs_r": round(float(abs_corr[i].mean()), 3),
          "critic_w": round(float(critic_w[i]), 4),
          "cur_w": round(float(cur_share[i]), 4),
          "sigma": round(float(sigma[i]), 3)} for i in range(m)],
        key=lambda d: -d["mean_abs_r"])

    cat_share_critic = float(sum(critic_w[i] for g in ("C", "A", "T") for i in groups[g]))
    cat_share_cur = float(sum(cur_share[i] for g in ("C", "A", "T") for i in groups[g]))

    generator = Path(__file__).resolve()
    return {
        "model_version": TARGET_MODEL_VERSION,
        "input_model_version": data.get("model_version"),
        "weights_version": w.get("model_version"),
        "n_cars": n,
        "n_items": m,
        "method": "CRITIC (Diakoulaki et al. 1995): C_j = sigma_j * sum_k(1-rho_jk), min-max 归一化",
        "provenance": {
            "model_version": TARGET_MODEL_VERSION,
            "weights_version": w.get("model_version"),
            "input_model_version": data.get("model_version"),
            "input_path": relpath(input_path),
            "input_sha256": input_sha,
            "weights_path": relpath(weights_path),
            "weights_sha256": weights_sha,
            "production_path": relpath(production_path),
            "production_sha256": production_sha,
            "matrix_rows": n,
            "matrix_items": m,
            "matrix_sha256": matrix_sha,
            "name_normalization": [
                "MG4/MG4X MG4X  -> MG4X ",
                "MG4/MG4X  -> MG4 ",
                "strip trailing （舒享）/（悦享）",
            ],
            "archive_normalized_matches_production": True,
            "generator_path": relpath(generator),
            "generator_sha256": sha256_file(generator),
        },
        "items_order": items_order,
        "sigma": {k: round(float(v), 4) for k, v in zip(items_order, sigma)},
        "correlation_matrix": [[round(float(v), 3) for v in row] for row in corr],
        "critic_weights": {k: round(float(v), 4) for k, v in zip(items_order, critic_w)},
        "current_weight_share": {k: round(float(v), 4) for k, v in zip(items_order, cur_share)},
        "high_corr_pairs_ge_060": pairs,
        "group_summary": cat_pairs,
        "CAT_share": {"critic": round(cat_share_critic, 4), "current": round(cat_share_cur, 4)},
        "redundancy_ranking": redundancy,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="CRITIC 共线诊断 + v3.7 权重溯源产物")
    ap.add_argument("--input", default=str(DEFAULT_INPUT), help="CRITIC 打分矩阵输入 YAML（带 items 的 337 行）")
    ap.add_argument("--weights", default=str(DEFAULT_WEIGHTS), help="主观权重表（v3.5 定版）")
    ap.add_argument("--production", default=str(DEFAULT_PRODUCTION), help="生产快照（用于规范名交叉校验与规范矩阵哈希）")
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="溯源产物 JSON 输出路径")
    ap.add_argument("--expect-input-sha256", default=None,
                    help="要求输入文件摘要等于指定值（缺省：冻结输入 SHA-256）")
    ap.add_argument("--expect-matrix-sha256", default=None,
                    help="要求规范矩阵摘要等于指定值（缺省：冻结 337×30 矩阵 SHA-256）")
    ap.add_argument("--expect-weights-sha256", default=None,
                    help="要求主观权重文件摘要等于指定值（缺省：冻结 v3.5 权重 SHA-256）")
    ap.add_argument("--expect-production-sha256", default=None,
                    help="要求生产快照摘要等于指定值（缺省：冻结 production-353 SHA-256）")
    ap.add_argument("--allow-unverified", action="store_true",
                    help="仅离线实验：忽略未显式指定的默认冻结摘要（显式传入的期望摘要仍强制校验）")
    ap.add_argument("--check", action="store_true",
                    help="只读校验模式：不写文件，仅验证 --out 与本次重算结果字节一致（CI 防漂移用）")
    args = ap.parse_args(argv)

    frozen_defaults = {
        "expect_input_sha256": FROZEN_INPUT_SHA256,
        "expect_matrix_sha256": FROZEN_MATRIX_SHA256,
        "expect_weights_sha256": FROZEN_WEIGHTS_SHA256,
        "expect_production_sha256": FROZEN_PRODUCTION_SHA256,
    }
    if args.allow_unverified:
        # 仅隐式缺省（None）跳过校验；显式传入的期望摘要（即使等于冻结值）仍强制校验。
        pass
    else:
        for attr, frozen in frozen_defaults.items():
            if getattr(args, attr) is None:
                setattr(args, attr, frozen)
        if not all((args.expect_input_sha256, args.expect_matrix_sha256,
                    args.expect_weights_sha256, args.expect_production_sha256)):
            raise SystemExit("❌ 未开启 --allow-unverified 时，期望输入/矩阵/权重/快照摘要均不得为空")

    out = build_output(Path(args.input), Path(args.weights), Path(args.production),
                       args.expect_input_sha256, args.expect_matrix_sha256,
                       args.expect_weights_sha256, args.expect_production_sha256)
    text = json.dumps(out, ensure_ascii=False, indent=1) + "\n"
    out_path = Path(args.out)
    if args.check:
        if not out_path.is_file() or out_path.read_text(encoding="utf-8") != text:
            print(f"❌ 溯源产物缺失或与当前输入/脚本不一致：{out_path}（请重跑生成并提交）", file=sys.stderr)
            return 1
        print(f"✅ 溯源产物校验一致：{out_path}")
        return 0
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{out_path.name}.", dir=str(out_path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.chmod(tmp_name, 0o644)
        os.replace(tmp_name, out_path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise

    print(f"矩阵：{out['n_cars']} 款 × {out['n_items']} 项（无逐项分冻结行不计入）")
    for g in out["group_summary"]:
        print(f"  {g['group']:<8} 对数 {g['n_pairs']:>3}  平均ρ={g['mean_r']:+.3f}  最大ρ={g['max_r']:+.3f}")
    print(f"规范矩阵 SHA-256：{out['provenance']['matrix_sha256']}")
    print(f"已写出 {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
