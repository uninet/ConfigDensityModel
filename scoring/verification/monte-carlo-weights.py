#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
蒙特卡洛权重扰动稳定性检验（P0-2，只诊断不改编排公式）
========================================
对 v3.5 定版权重表 30 项项权重做 ±15% 均匀扰动 ×1000 次全流程重算：
    w'_j = w_j × U(0.85, 1.15)，维内归一化（维度权重合计 19/21/6/27/7/11/9 定版不动，只检验项级配比）
    全流程重算：项分→维度分→当量→÷P0→×K→密度→R（score.py 同一公式链）
指标：Top10/Top50 席位稳定率（与基线席位重合比例）、星级翻转率（v3.6 同价位百分位映射）、逐款 R 均值±区间。

输出：
    scoring/verification/mc-weights.json（机器可读）

用法：
    python scoring/verification/monte-carlo-weights.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[2]
INPUT = ROOT / "scoring/inputs/site-batch-inputs.yaml"
WEIGHTS = ROOT / "scoring/config/weights/v3.5.yaml"
OUT_JSON = ROOT / "scoring/verification/mc-weights.json"

N_SIM = 1000
AMP = 0.15
SEED = 20261211
DIM_ORDER = ["S", "D", "A", "C", "T", "P", "F"]


def main() -> int:
    rng = np.random.default_rng(SEED)
    data = yaml.safe_load(open(INPUT, encoding="utf-8"))
    w = yaml.safe_load(open(WEIGHTS, encoding="utf-8"))
    dim_w = np.array([float(w["dimension_weights"][d]) for d in DIM_ORDER])
    anchor = float(w["anchor"])
    items_order = list(w["item_weights"].keys())
    base_item_w = np.array([float(w["item_weights"][k]["weight"]) for k in items_order])
    dim_of = np.array([k[0] for k in items_order])

    cars = data["cars"]
    idx_items = [i for i, c in enumerate(cars) if c.get("items")]
    idx_dims = [i for i, c in enumerate(cars) if not c.get("items")]
    X = np.array([[float(cars[i]["items"][k]) for k in items_order] for i in idx_items])
    p0 = np.array([float(c["p0"]) for c in cars])
    kfac = np.array([float(c.get("k", 1.0)) for c in cars])

    # 3 款 dims 直录冻结行：维度分固定，项级扰动不影响其维度分
    dims_frozen = np.array([[float(cars[i]["dims"][d]) for d in DIM_ORDER] for i in idx_dims])

    def compute(base_item_w_s):
        """base_item_w_s: (S,30) 未维内归一化的扰动项权重 → 返回 R (n_cars, S)"""
        # 维内归一化：每 sim、每维 sum 归 1（保持维度权重合计 = 定版不动）
        denom = np.zeros((base_item_w_s.shape[0],))
        norm_w = base_item_w_s.copy()
        for di, d in enumerate(DIM_ORDER):
            mask = dim_of == d
            s = norm_w[:, mask].sum(axis=1, keepdims=True)
            norm_w[:, mask] /= s
        G = np.zeros((len(items_order), len(DIM_ORDER)))
        for j, kk in enumerate(items_order):
            G[j, DIM_ORDER.index(kk[0])] = 1.0
        dims = np.einsum("ij,sj,jd->sid", X, norm_w, G)  # (S, n_items_cars, 7) 维度分
        equiv = dims @ (dim_w / 100.0)             # (S, n_items_cars) 当量
        density = equiv / p0[idx_items][None, :] * kfac[idx_items][None, :]
        r = density / anchor                       # (S, n_items_cars)
        # 冻结行维度分固定 → 当量固定
        eq_f = (dims_frozen @ (dim_w / 100.0))[:, None]  # (n_frozen,1)
        r_f = (eq_f / p0[idx_dims][:, None] * kfac[idx_dims][:, None]) / anchor
        return r, r_f, norm_w

    # 基线
    base_r, base_r_f, _ = compute(base_item_w[None, :].repeat(1, axis=0))
    base_r = base_r[0]  # (n_items_cars,) 基线 R（取第 0 个也是唯一一个 sim）
    n_all = len(cars)
    base_r_all = np.empty(n_all)
    base_r_all[idx_items] = base_r
    base_r_all[idx_dims] = base_r_f[:, 0]
    base_rank = (-base_r_all).argsort().argsort() + 1  # 1-based，按 R 降序（并列按索引序，扰动后并列概率≈0）

    def stars_from_pct(pct):
        if pct >= 90: return 5
        if pct >= 75: return 4
        if pct >= 50: return 3
        if pct >= 25: return 2
        return 1

    band_of = np.array(["10万以下" if p < 10 else "10-15万" if p < 15 else "15-20万" if p < 20 else "20万+" for p in p0])

    def pct_all(r_all):
        pct = np.zeros(n_all)
        for b in np.unique(band_of):
            m_ = band_of == b
            r_b = r_all[m_]
            n_b = m_.sum()
            # 秩（1-based 升序）→ pct=(更低价数+0.5×并列)/段内n×100
            order = r_b.argsort()
            ranks = np.empty(n_b)
            ranks[order] = np.arange(1, n_b + 1)
            # 并列修正：同值取平均秩
            for v in np.unique(r_b):
                tie = r_b == v
                if tie.sum() > 1:
                    ranks[tie] = ranks[tie].mean()
            pct[m_] = (ranks - 0.5) / n_b * 100  # (低于数+0.5×并列)=平均秩-0.5（无并列时成立）
        return pct

    base_pct = pct_all(base_r_all)
    base_stars = np.array([stars_from_pct(p) for p in base_pct])
    base_top10 = set(np.argsort(-base_r_all)[:10].tolist())
    base_top50 = set(np.argsort(-base_r_all)[:50].tolist())

    # 蒙特卡洛
    U = rng.uniform(1 - AMP, 1 + AMP, size=(N_SIM, len(items_order)))
    W_s = base_item_w[None, :] * U
    r_sim, r_f_sim, _ = compute(W_s)  # r_sim (337,S), r_f_sim (3,S)
    r_all_sim = np.empty((N_SIM, n_all))
    r_all_sim[:, idx_items] = r_sim
    r_all_sim[:, idx_dims] = np.broadcast_to(r_f_sim.ravel(), (N_SIM, len(idx_dims)))

    top10_hits = np.array([len(base_top10 & set(np.argsort(-r_all_sim[s])[:10].tolist())) for s in range(N_SIM)])
    top50_hits = np.array([len(base_top50 & set(np.argsort(-r_all_sim[s])[:50].tolist())) for s in range(N_SIM)])
    top10_stab = float(top10_hits.mean() / 10)
    top50_stab = float(top50_hits.mean() / 50)

    # 星级翻转
    flips = 0
    flip_rate_per_car = np.zeros(n_all)
    for s in range(N_SIM):
        pct_s = pct_all(r_all_sim[s])
        stars_s = np.array([stars_from_pct(p) for p in pct_s])
        diff = stars_s != base_stars
        flips += int(diff.sum())
        flip_rate_per_car += diff
    flip_rate = flips / (N_SIM * n_all)
    flip_rate_per_car /= N_SIM

    # 逐款 R 区间
    mean_r = r_all_sim.mean(axis=0)
    lo_r = np.percentile(r_all_sim, 2.5, axis=0)
    hi_r = np.percentile(r_all_sim, 97.5, axis=0)

    # Top10/Top50 席位级稳定概率（每款进 Top10/50 的频率）
    in_top10_freq = np.zeros(n_all)
    in_top50_freq = np.zeros(n_all)
    for s in range(N_SIM):
        o = np.argsort(-r_all_sim[s])
        in_top10_freq[o[:10]] += 1
        in_top50_freq[o[:50]] += 1
    in_top10_freq /= N_SIM
    in_top50_freq /= N_SIM

    out = {
        "method": f"项权重 ±{int(AMP*100)}% 均匀扰动（维内归一化，维度权重定版不动）× {N_SIM} 次全流程重算（seed={SEED}）",
        "model_version": data.get("model_version"), "weights_version": w.get("model_version"),
        "n_cars": n_all, "n_item_cars": len(idx_items), "n_dims_frozen": len(idx_dims),
        "top10_stability": round(top10_stab, 4), "top50_stability": round(top50_stab, 4),
        "star_flip_rate": round(flip_rate, 4),
        "star_flip_rate_by_band": {str(b): round(float(flip_rate_per_car[band_of == b].mean()), 4)
                                   for b in np.unique(band_of)},
        "per_car": [
            {"name": cars[i]["name"], "band": band_of[i], "base_r": round(float(base_r_all[i]), 4),
             "base_rank": int(base_rank[i]), "mean_r": round(float(mean_r[i]), 4),
             "r_lo95": round(float(lo_r[i]), 4), "r_hi95": round(float(hi_r[i]), 4),
             "p_top10": round(float(in_top10_freq[i]), 3), "p_top50": round(float(in_top50_freq[i]), 3),
             "flip_p": round(float(flip_rate_per_car[i]), 3)}
            for i in range(n_all)],
    }
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"扰动方案：{out['method']}")
    print(f"Top10 席位稳定率：{top10_stab:.1%}（1000 次平均重合 {top10_hits.mean():.1f}/10）")
    print(f"Top50 席位稳定率：{top50_stab:.1%}（1000 次平均重合 {top50_hits.mean():.1f}/50）")
    print(f"星级翻转率：{flip_rate:.2%}（按段：{out['star_flip_rate_by_band']}）")
    top1_name = cars[int(np.argsort(-base_r_all)[0])]["name"]
    print(f"基线 Top1：{top1_name}（R={base_r_all.max():.3f}）｜Top1 保持率：{in_top10_freq[int(np.argmax(base_r_all))]:.1%}")
    print(f"已写出 {OUT_JSON}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
