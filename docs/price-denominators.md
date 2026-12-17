# 价格分母口径（Price Denominators）

## P0（主分母）—— 主榜排序唯一依据

- **定义（v3.8 起统一）**：**P0 = 官方指导价**（万元）；限时价/权益价/先享价**降为展示列**，不进入密度分母；
- 结构化字段（输入 YAML 每款必填/可空）：
  - `p0`：官方指导价；
  - `p0_basis`：`guide`（官方指导价，默认）/ `guide_range_low`（指导价区间下限）/ `preorder`（预售权益价，正式指导价待官宣）/ `promo_pending_guide`（限时价，官方指导价待补）——后三类显式告警，不得静默混用；
  - `promo_price`：限时/权益/先享/一口价（仅展示，不计入密度）；
  - `promo_until`：限时价期限（ISO 日期 `YYYY-MM-DD`）；期限早于校验日（`display-rules.yaml` `price_structure.promo_expiry_check_as_of`）标记 `promo_expired: true` 并告警，展示为「已过期」；限时价缺期限戳同样告警；
- 口径永久稳定、人人可查；校验由 `scoring/engine/prices.py` 执行；
- 过期限时价仅作历史展示（阅读时按清库/过期行理解），不得回写 P0。

## v3.8 价格口径修正（P0 统一官方指导价）

以下 10 款原输入 P0 实为限时/权益/先享/清库价或起售价，v3.8 按仓库证据改为官方指导价，限时价降为 `promo_price` 展示列：

| 车款 | 原 P0 | v3.8 P0（指导价） | 限时/权益展示价 | 证据 |
|---|---|---|---|---|
| Lafa5 515Max（2027款已上市） | 9.78 | 11.58 | 10.68（清库） | `docs/coverage-audit-340.md` / pool_annotations（9.78 为 515Plus 起售价） |
| 领克20 545Pro | 11.88 | 12.38 | 11.88（至 2026-12-31） | `data/evidence/2026-11/best-in-family-13cars-spec-price.md`、`lingke20-unified-spec.md` |
| 深蓝L06 560Max权益 | 11.49 | 11.79 | 11.49 | `data/evidence/2026-11/line-c-supplement-mg07-galaxye5-c10-shenlanl06.md` |
| 银河E5 550激光先享 | 12.78 | 13.78 | 12.78 | 同上 |
| 深蓝S05 520智行权益 | 11.39 | 11.99 | 11.39（至 2026-11-30） | `pool_annotations`、`best-in-family-13cars-spec-price.md` |
| AION i60 520宁德激光 | 11.88 | 12.68 | 11.88 | `pool_annotations`（官网统一指导价 12.68） |
| 银河TT 640尊享先享 | 13.99 | 14.99 | 13.99 | `best-in-family-13cars-spec-price.md`、`line-c-supplement...md` |
| 深蓝L07 670智行AI激光限时（指导） | 14.99 | 15.59 | 14.99 | `data/evidence/2026-11/unified-spec-v32-150k-250k-supplement.md` |
| MG07 610激光限时 | 12.39 | 12.69 | 12.39 | `line-c-supplement-mg07-galaxye5-c10-shenlanl06.md` |
| 东风纳米01 2026款 430 Ultra | 8.88 | 9.28 | 8.88 | 输入 `price_note`（限时焕新价，指导 9.28） |

保留的显式例外（`p0_basis != guide`，均告警，不臆造指导价）：宋Pro DM-i 133进取限时（`promo_pending_guide`）、奇瑞QQ3 EV 310/420 热爱版（`promo_pending_guide`）、东风奕境X9 两款（`promo_pending_guide`）、智己LS8 NEO 两款（`preorder`）、铂智3X 430 Air 等 3 款指导价区间下限（`guide_range_low`）。

## P1（辅助列）—— 终端入手价，永不参与排序

P1 必须同时满足**三重检验**，否则只入「观察行」：

1. **时点戳**：[YYYY-MM-DD] 格式；
2. **地区范围**：注明成交价格的地域口径；
3. **可复制性检验**：上市 ≥ 90 天或官方限时价，且 ≥ 3 家经销商可达成。

检验不过关的个案价**永不入主榜**。

## 双口径的意义

- P0 保证「人人可复算」：密度分子分母完全公开可查；
- P1 / 限时价只作参考，回答「实际入手大概多少钱」；
- 行情类素材（降价验证、竞品对标）单独归档于 [data/market/price-checks/](../data/market/price-checks/)，因其时效性强、按季清理。

## 清库行

当 P0 为清库尾期价格（如 2027 款已上市、旧款清库），该行标注「清库行」：密度数字仍可计算，但阅读时须理解为「清库尾期数字」，不可作为长期参考。
