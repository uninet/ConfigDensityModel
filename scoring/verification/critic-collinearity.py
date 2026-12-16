#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CRITIC 共线诊断（P0-1，只诊断不改编排公式）
========================================
对全库 340 款 × 30 项打分矩阵运行 CRITIC 法（Diakoulaki et al. 1995）：
    信息量 C_j = σ_j × Σ_k(1 − ρ_jk)          （σ_j 为 min-max 归一化后列标准差，ρ_jk 为项间 Pearson 相关）
    客观权重参考 w_j = C_j / ΣC
用途：量化 C/A/T 技术栈三重计分（共线）程度、输出项间相关矩阵与冗余度排名。
**只产出诊断披露素材，不改动 weights/v3.5.yaml 与 score.py 公式链。**

输出：
    scoring/verification/critic-collinearity.json（机器可读：相关矩阵 + CRITIC 权重 + 共线组摘要）

用法：
    python scoring/verification/critic-collinearity.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[2]
INPUT = ROOT / "archive/v3.7-340/site-batch-inputs.yaml"
WEIGHTS = ROOT / "scoring/config/weights/v3.5.yaml"
OUT_JSON = ROOT / "scoring/verification/critic-collinearity.json"


def main() -> int:
    data = yaml.safe_load(open(INPUT, encoding="utf-8"))
    w = yaml.safe_load(open(WEIGHTS, encoding="utf-8"))
    item_w = {k: float(v["weight"]) for k, v in w["item_weights"].items()}
    items_order = list(item_w.keys())  # 30 项定序

    cars = [c for c in data["cars"] if c.get("items")]
    X = np.array([[float(c["items"][k]) for k in items_order] for c in cars], dtype=float)
    n, m = X.shape
    print(f"矩阵：{n} 款 × {m} 项（无逐项分冻结行 {len(data['cars']) - n} 款不计入）")

    # min-max 归一化（全为效益型 0-5 项分）
    Xn = (X - X.min(axis=0)) / (X.max(axis=0) - X.min(axis=0))
    sigma = Xn.std(axis=0, ddof=1)

    corr = np.corrcoef(Xn, rowvar=False)
    np.fill_diagonal(corr, 1.0)
    conflict = (1.0 - corr).sum(axis=1)
    critic_c = sigma * conflict
    critic_w = critic_c / critic_c.sum()

    cur_share = np.array([item_w[k] for k in items_order])
    cur_share = cur_share / cur_share.sum()

    # 共线组：C/A/T 维内两两相关 vs 跨组
    groups = {"C": [i for i, k in enumerate(items_order) if k.startswith("C")],
              "A": [i for i, k in enumerate(items_order) if k.startswith("A")],
              "T": [i for i, k in enumerate(items_order) if k.startswith("T")]}
    def group_corr(idx):
        ps = [corr[i, j] for ii, i in enumerate(idx) for j in idx[ii + 1:]]
        return ps
    cat_pairs = []
    for g, idx in groups.items():
        ps = group_corr(idx)
        cat_pairs.append({"group": g, "n_pairs": len(ps),
                          "mean_r": float(np.mean(ps)), "max_r": float(np.max(ps)),
                          "min_r": float(np.min(ps))})
    # 全库对比基线：随机跨组对
    others = [i for i in range(m) if i not in sum(groups.values(), [])]
    cross_ps = [corr[i, j] for ii, i in enumerate(others) for j in others[ii + 1:]]
    cat_pairs.append({"group": "非C/A/T组", "n_pairs": len(cross_ps),
                      "mean_r": float(np.mean(cross_ps)), "max_r": float(np.max(cross_ps)),
                      "min_r": float(np.min(cross_ps))})

    # 高相关对清单（|ρ|≥0.6）
    pairs = []
    for i in range(m):
        for j in range(i + 1, m):
            if abs(corr[i, j]) >= 0.6:
                pairs.append({"a": items_order[i], "b": items_order[j],
                              "r": round(float(corr[i, j]), 3)})
    pairs.sort(key=lambda p: -abs(p["r"]))

    # 冗余度排名：与其它项平均 |ρ|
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

    out = {
        "model_version": data.get("model_version"),
        "weights_version": w.get("model_version"),
        "n_cars": n, "n_items": m,
        "method": "CRITIC (Diakoulaki et al. 1995): C_j = sigma_j * sum_k(1-rho_jk), min-max 归一化",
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
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"\n── C/A/T 维内共线 vs 基线 ──")
    for g in cat_pairs:
        print(f"  {g['group']:<8} 对数 {g['n_pairs']:>3}  平均ρ={g['mean_r']:+.3f}  最大ρ={g['max_r']:+.3f}")
    print(f"\nC/A/T 合计权重占比：现行 {cat_share_cur:.1%} → CRITIC 客观参考 {cat_share_critic:.1%}")
    print(f"|ρ|≥0.6 高相关对：{len(pairs)} 对；Top8：")
    for p in pairs[:8]:
        print(f"  {p['a']}↔{p['b']}  ρ={p['r']:+.3f}")
    print(f"\n冗余度 Top5（与其它项平均|ρ|）：")
    for d in redundancy[:5]:
        print(f"  {d['item']} {d['name']}  mean|ρ|={d['mean_abs_r']:.3f}  CRITIC权重={d['critic_w']:.3f} vs 现行={d['cur_w']:.3f}")
    print(f"\n已写出 {OUT_JSON}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
