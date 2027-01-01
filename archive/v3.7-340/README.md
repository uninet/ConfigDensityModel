# v3.7 旧口径只读归档（340 款 / 83 车系 / 四段价位）

本目录保存 2026-12-05 旧生产快照及其旧展示口径，**只读归档，不参与任何生产计算**。

## 文件

- `site-batch-inputs.yaml` —— 旧快照（340 条打分输入：items 337 + dims-only 3；gate ✅233/⚠️89/❌18；8 台小数 k 已绑 k_clause）。
  字节与归档前 `scoring/inputs/site-batch-inputs.yaml` 完全一致（SHA-256 见 `legacy-manifest.json`）。
- `legacy-manifest.json` —— 归档清单：旧快照 SHA-256、旧口径计数与旧四段价位定义、归档原因与替代品。

## 旧口径（已退役）

- 车型 340 款 / 车系 83 个（现行生产口径：353 款 / 84 车系，见 `scoring/inputs/production-353.yaml`）。
- 四段价位 `10万以下 / 10-15万 / 15-20万 / 20万+`；现行五档 `10 万以下 / 10 – 15 万 / 15 – 20 万 / 20 – 30 万 / 30 万以上`。
- 旧同价位百分位星级 stars/tier（按 R 段内百分位映射五星）；现行以 R 档 r_band_id/r_band（super 超值区 / excellent 优秀 / normal 正常 / low 偏低 / floor 低配感）为唯一分级展示。

## 使用边界

- 发布流水线默认输入已改为 `scoring/inputs/production-353.yaml`，不会读取本归档。
- 现行生产计算、对账门禁与巡检只认 `releases/<release_id>/` 的生产产物；本目录仅供历史复现与审计参照，不得混用。
- 历史脚本（`scoring/generator/oneoff/` 等）如需复现旧口径请显式传入本归档路径；它们不是生产入口。
